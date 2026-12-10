"""The map of the cell, as the test bench holds it, and the map bundle it hands to our system at the start.

Names follow the rule of D34 exactly as coded in build_dataset.py of prompt dataset version 1 (imported
unchanged from vendor/). "Inside the cell" is the list of edges-inside-cell.txt (251 road pieces, assumed, D32).
The routers here serve the scoring program only (true state, plain map, old true state); our system has its own.
"""
import collections
import heapq
import math
import os
import pathlib
import tomllib
import xml.etree.ElementTree as ET

from .common import VENDOR, dumps, load_build_dataset, sha256

BD = load_build_dataset()


class CellMap:
    def __init__(self, scenario_dir, inside_file="edges-inside-cell.txt"):
        self.dir = scenario_dir
        with open(os.path.join(VENDOR, "build.toml"), "rb") as f:
            build_cfg = tomllib.load(f)
        paths = {"net": pathlib.Path(scenario_dir, "cell.net.xml"),
                 "net_tables": pathlib.Path(scenario_dir, "cell-net-tables.json"),
                 "inside": pathlib.Path(scenario_dir, inside_file)}
        self.cell = BD.Cell(paths, build_cfg)
        self.build_cfg = build_cfg
        c = self.cell
        self.ids = sorted(c.ids)
        self.inside = c.inside
        self.length, self.speed, self.name = c.length, c.speed, c.name
        self.succ = c.succ
        self.pred = collections.defaultdict(list)
        for e, nxt in sorted(c.succ.items()):
            for f in nxt:
                self.pred[f].append(e)
        # lanes of the car road pieces: id, index, length, open to passenger cars, shape
        self.lanes = collections.defaultdict(list)
        self.lane_info = {}
        for _, el in ET.iterparse(paths["net"]):
            if el.tag == "edge" and el.get("function") is None and el.get("id") in c.car:
                for ln in el.findall("lane"):
                    allow, disallow = ln.get("allow"), ln.get("disallow")
                    ok = ("passenger" in allow.split()) if allow is not None else \
                         ("passenger" not in disallow.split()) if disallow is not None else True
                    info = {"lane": ln.get("id"), "index": int(ln.get("index")), "length_m": float(ln.get("length")),
                            "speed_limit_mps": float(ln.get("speed")), "cars_allowed": ok,
                            "shape": [[float(v) for v in p.split(",")] for p in ln.get("shape").split()]}
                    self.lanes[el.get("id")].append(info)
                    self.lane_info[info["lane"]] = info
                el.clear()
        self.detectors = []
        for _, el in ET.iterparse(os.path.join(scenario_dir, "cell.detectors.add.xml")):
            if el.tag == "laneAreaDetector":
                lane = el.get("lane")
                self.detectors.append({"id": el.get("id"), "lane": lane, "road_piece": lane.rsplit("_", 1)[0],
                                       "pos": float(el.get("pos")), "endPos": float(el.get("endPos"))})
        self.detector_of_lane = {d["lane"]: d["id"] for d in self.detectors}
        self._place, self._ahead, self._behind = {}, {}, {}

    # names (D34, build_dataset.py) ----------------------------------------------------------
    def place(self, e):
        if e not in self._place:
            self._place[e] = self.cell.place(e)
        return self._place[e]

    def cross_ahead(self, e):
        if e not in self._ahead:
            self._ahead[e] = self.cell.cross_ahead(e)
        return self._ahead[e]

    def cross_behind(self, e):
        if e not in self._behind:
            self._behind[e] = self.cell.cross_behind(e)
        return self._behind[e]

    def chains_of(self, pieces):
        """Split a set of road pieces of one street into chains in the direction of travel (walk of D34 kept
        inside the set), in a fixed order."""
        keep = set(pieces)
        out, used = [], set()
        for r in sorted(keep):
            if r in used:
                continue
            back = list(self.cell.walk(r, False, keep=keep))
            back.reverse()
            chain = []
            for p in back + [r] + list(self.cell.walk(r, True, keep=keep)):
                if p not in chain:
                    chain.append(p)
            used.update(chain)
            out.append(chain)
        return out

    def sections_of(self, pieces):
        """The sections (D34) of a set of pieces of one street: per chain, the parts between two corners."""
        secs = []
        for chain in self.chains_of(pieces):
            for s in self.cell.sections(chain):
                secs.append({"street": self.name[chain[0]], **s})
        return secs

    # graph ------------------------------------------------------------------------------------
    def free_tt(self, e):
        return self.length[e] / self.speed[e]

    def best_path(self, start, goal, cost, banned=frozenset()):
        """Dijkstra over road pieces; the cost of a path is the sum of cost(e) over all its pieces, the start
        included. Returns (cost, [pieces]) or (None, None)."""
        if goal in banned:
            return None, None
        dist = {start: cost(start)}
        prev = {}
        heap = [(dist[start], start)]
        while heap:
            d, e = heapq.heappop(heap)
            if e == goal:
                p = [e]
                while e in prev:
                    e = prev[e]
                    p.append(e)
                return d, p[::-1]
            if d > dist[e]:
                continue
            for f in self.succ.get(e, []):
                if f in banned:
                    continue
                nd = d + cost(f)
                if nd < dist.get(f, math.inf) - 1e-9:
                    dist[f] = nd
                    prev[f] = e
                    heapq.heappush(heap, (nd, f))
        return None, None

    def reachable(self, start, goal, banned):
        """Graph check: a path of car connections from the end of `start` to `goal` avoiding `banned`."""
        if goal in banned:
            return False
        seen, queue = {start}, collections.deque([start])
        while queue:
            e = queue.popleft()
            if e == goal and e != start:
                return True
            for f in self.succ.get(e, []):
                if f not in seen and f not in banned:
                    seen.add(f)
                    queue.append(f)
        return start == goal

    def connects(self, way):
        return all(b in self.succ.get(a, []) for a, b in zip(way, way[1:]))

    # the map bundle ---------------------------------------------------------------------------
    def bundle(self):
        """What both sides hold at the start: the road pieces with their names, the connections, the streets
        with their chains and sections inside the cell, the detectors and their positions. No traffic."""
        c = self.cell
        files = {f: sha256(os.path.join(self.dir, f)) for f in
                 ("cell.net.xml", "cell-net-tables.json", "edges-inside-cell.txt", "cell.detectors.add.xml")}
        pieces = []
        for e in self.ids:
            pieces.append({"id": e, "street": self.name[e] or None, "road_class": c.type[e],
                           "from_junction": c.frm[e], "to_junction": c.to[e],
                           "length_m": round(self.length[e], 2), "speed_limit_mps": round(self.speed[e], 2),
                           "inside_cell": e in self.inside,
                           "lanes": [{"lane": ln["lane"], "index": ln["index"], "cars_allowed": ln["cars_allowed"],
                                      "length_m": round(ln["length_m"], 2)} for ln in self.lanes[e]],
                           "place": self.place(e)["name"] if self.place(e) else None,
                           "cross_ahead": self.cross_ahead(e), "cross_behind": self.cross_behind(e),
                           "next": self.succ.get(e, [])})
        streets = {}
        for street in sorted(c.pieces_of):
            inside = [p for p in c.pieces_of[street] if p in self.inside]
            chains = []
            for chain in self.chains_of(inside):
                chains.append({"road_pieces": chain, "towards": c.towards(chain),
                               "sections": [{"from_cross": s["from_cross"], "to_cross": s["to_cross"],
                                             "road_pieces": s["road_pieces"]} for s in c.sections(chain)]})
            streets[street] = {"road_pieces": sorted(c.pieces_of[street]), "inside_cell": chains}
        dets = []
        for d in self.detectors:
            ln = self.lane_info[d["lane"]]
            end = d["endPos"] if d["endPos"] >= 0 else ln["length_m"] + d["endPos"]
            dets.append({"id": d["id"], "lane": d["lane"], "road_piece": d["road_piece"], "from_m": d["pos"],
                         "to_m": round(end, 2), "start_xy": ln["shape"][0], "end_xy": ln["shape"][-1]})
        return {"what": "the map of the cell, the same on both sides of the interface; no traffic in it",
                "naming_rule": "D34 as coded in build_dataset.py of prompt dataset version 1 "
                               "(testbench/vendor/prompt-dataset-v1, sha256 "
                               + sha256(os.path.join(VENDOR, "build_dataset.py")) + ")",
                "same_street_max_turn_deg": self.build_cfg["fields"]["same_street_max_turn_deg"],
                "inside_rule": "the road pieces of edges-inside-cell.txt (assumed, D32)",
                "scenario_files": files, "road_pieces": pieces, "streets": streets, "detectors": dets}

    def write_bundle(self, out_file):
        data = dumps(self.bundle())
        with open(out_file, "w", encoding="utf-8") as f:
            f.write(data + "\n")
        return sha256(out_file)
