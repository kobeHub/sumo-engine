#!/usr/bin/env python3
"""Build version 1 of the prompt dataset from the specifications in 02-scope/03-Prompt-specs/.

    python3 -I build_dataset.py [--config build.toml] [--out DIR]

Writes requests.jsonl, records.jsonl and manifest.json into DIR (default: this folder).
Every parameter comes from the config; the same config gives byte-identical files.
Python standard library only. The copied engine files are read as data; nothing in them is run.

What is built: one frozen set of requests on the baseline run (the plain run of the cell, no follower,
no event), for categories 1 and 3 (before departure and on the way) and 4 and 5 (before departure).
It is valid when no answer is adopted (D14). README.md gives every rule in words.
"""
import argparse
import bisect
import collections
import hashlib
import json
import math
import pathlib
import platform
import random
import re
import sys
import tomllib
import xml.etree.ElementTree as ET

HERE = pathlib.Path(__file__).resolve().parent

# The categories and request moments of version 1 (the scope of this version, not a parameter).
PAIRS = [(1, "before departure"), (1, "on the way"),
         (3, "before departure"), (3, "on the way"),
         (4, "before departure"), (5, "before departure")]
MOMENT_SLUG = {"before departure": "before-departure", "on the way": "on-the-way"}
# Road classes, most important first: used to pick one cross street at a corner (assumed, D34).
TYPE_RANK = {"highway.primary": 0, "highway.secondary": 1, "highway.tertiary": 2, "highway.residential": 3}


# ---------------------------------------------------------------- small helpers

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def clock(t):
    """Seconds of the simulated day as HH:MM:SS."""
    t = int(t)
    return f"{t // 3600:02d}:{t % 3600 // 60:02d}:{t % 60:02d}"


def clock_minute(t):
    """Seconds of the simulated day as HH:MM (the minute the second falls in)."""
    t = int(t)
    return f"{t // 3600:02d}:{t % 3600 // 60:02d}"


def pair_seed(draw_seed, category, moment):
    """One independent seed per category and moment, so that changing one count leaves the other pairs as they are."""
    digest = hashlib.sha256(f"{draw_seed}|{category}|{moment}".encode()).digest()
    return int.from_bytes(digest[:8], "big")


def dumps(obj):
    return json.dumps(obj, ensure_ascii=False)


def fill(text, fields):
    out = text
    for k, v in fields.items():
        out = out.replace("{" + k + "}", v)
    return out


def read_checksums(path):
    sums = {}
    for line in pathlib.Path(path).read_text(encoding="utf-8").splitlines():
        m = re.match(r"^([0-9a-f]{64})\s+(\S+)$", line.strip())
        if m:
            sums[m.group(2)] = m.group(1)
    return sums


# ---------------------------------------------------------------- inputs

def load_config(path):
    path = pathlib.Path(path).resolve()
    with open(path, "rb") as f:
        cfg = tomllib.load(f)
    return cfg, path.parent


def input_paths(cfg, base):
    folder = (base / cfg["inputs"]["folder"]).resolve()
    names = ["net", "net_tables", "inside", "baseline_run", "sumo_config", "build_info"]
    return folder, {k: folder / cfg["inputs"][k] for k in names}


def verify_inputs(cfg, base):
    """sha256 of every input against copied-at.txt; stops the build on any difference."""
    folder, paths = input_paths(cfg, base)
    listed = read_checksums((base / cfg["inputs"]["checksums"]).resolve())
    rows = []
    for key, p in paths.items():
        digest = sha256(p)
        if listed.get(p.name) != digest:
            sys.exit(f"input {p.name}: sha256 {digest} does not match copied-at.txt ({listed.get(p.name)})")
        rows.append({"file": p.name, "role": key, "sha256": digest, "matches_copied_at": True})
    return folder, paths, rows


def read_sumo_config(path):
    root = ET.parse(path).getroot()
    seed = int(root.find("random_number/seed").get("value"))
    begin = int(float(root.find("time/begin").get("value")))
    end = int(float(root.find("time/end").get("value")))
    return {"seed": seed, "begin_s": begin, "end_s": end}


class Cell:
    """The road network of the cell: car road pieces, junctions, connections, the inside rule."""

    def __init__(self, paths, cfg):
        tables = json.loads(paths["net_tables"].read_text(encoding="utf-8"))
        self.ids = list(tables["edge_ids"])
        self.car = set(self.ids)
        self.name = {e: (n or "") for e, n in zip(self.ids, tables["edge_names"])}
        self.type = dict(zip(self.ids, tables["edge_types"]))
        self.frm = dict(zip(self.ids, tables["edge_from"]))
        self.to = dict(zip(self.ids, tables["edge_to"]))
        self.inside = {ln.strip() for ln in paths["inside"].read_text(encoding="utf-8").splitlines() if ln.strip()}
        self.max_turn = float(cfg["fields"]["same_street_max_turn_deg"])
        self.length, self.speed, self.h_start, self.h_end = {}, {}, {}, {}
        passenger_lanes = set()
        connections = []
        for _, el in ET.iterparse(paths["net"]):
            if el.tag == "edge" and el.get("function") is None and el.get("id") in self.car:
                lanes = el.findall("lane")
                lane0 = min(lanes, key=lambda l: int(l.get("index")))
                e = el.get("id")
                self.length[e] = float(lane0.get("length"))
                self.speed[e] = float(lane0.get("speed"))
                pts = [tuple(map(float, p.split(","))) for p in lane0.get("shape").split()]
                self.h_start[e] = math.degrees(math.atan2(pts[1][1] - pts[0][1], pts[1][0] - pts[0][0]))
                self.h_end[e] = math.degrees(math.atan2(pts[-1][1] - pts[-2][1], pts[-1][0] - pts[-2][0]))
                for lane in lanes:
                    allow, disallow = lane.get("allow"), lane.get("disallow")
                    ok = ("passenger" in allow.split()) if allow is not None else \
                         ("passenger" not in disallow.split()) if disallow is not None else True
                    if ok:
                        passenger_lanes.add((e, lane.get("index")))
                el.clear()
            elif el.tag == "connection":
                f, g = el.get("from"), el.get("to")
                if f in self.car and g in self.car:
                    connections.append((f, el.get("fromLane"), g, el.get("toLane")))
                el.clear()
        succ = collections.defaultdict(set)
        for f, fl, g, gl in connections:
            if (f, fl) in passenger_lanes and (g, gl) in passenger_lanes:
                succ[f].add(g)
        self.succ = {e: sorted(v) for e, v in succ.items()}
        self.out_at, self.in_at = collections.defaultdict(list), collections.defaultdict(list)
        for e in sorted(self.ids):
            self.out_at[self.frm[e]].append(e)
            self.in_at[self.to[e]].append(e)
        self.pieces_of = collections.defaultdict(list)
        for e in sorted(self.ids):
            if self.name[e]:
                self.pieces_of[self.name[e]].append(e)

    def free_flow(self, e):
        return self.length[e] / self.speed[e]

    # Streets, corners and sections (assumed, D34) ------------------------------------------

    def turn(self, e, f):
        d = abs(self.h_end[e] - self.h_start[f]) % 360.0
        return min(d, 360.0 - d)

    def next_same(self, e):
        """The road piece that continues e's street ahead: same name, not a U-turn, the straightest within the limit."""
        n = self.name[e]
        if not n:
            return None
        c = [(self.turn(e, f), f) for f in self.out_at[self.to[e]]
             if self.name[f] == n and self.to[f] != self.frm[e] and self.turn(e, f) <= self.max_turn]
        return min(c)[1] if c else None

    def prev_same(self, e):
        n = self.name[e]
        if not n:
            return None
        c = [(self.turn(f, e), f) for f in self.in_at[self.frm[e]]
             if self.name[f] == n and self.frm[f] != self.to[e] and self.turn(f, e) <= self.max_turn]
        return min(c)[1] if c else None

    def walk(self, e, forward, keep=None):
        seen, cur = {e}, e
        while True:
            nxt = self.next_same(cur) if forward else self.prev_same(cur)
            if nxt is None or nxt in seen or (keep is not None and nxt not in keep):
                return
            seen.add(nxt)
            yield nxt
            cur = nxt

    def corner(self, j, street):
        """The cross street at junction j for a car on `street`: another named street meeting there,
        the most important road class first, then by name. None when no other named street meets there."""
        best = {}
        for f in self.out_at[j] + self.in_at[j]:
            n = self.name[f]
            if n and n != street:
                best[n] = min(best.get(n, 9), TYPE_RANK.get(self.type[f], 9))
        if not best:
            return None
        return min(best, key=lambda n: (best[n], n))

    def cross_ahead(self, e):
        street = self.name[e]
        for f in [e] + list(self.walk(e, True)):
            c = self.corner(self.to[f], street)
            if c:
                return c
        return None

    def cross_behind(self, e):
        street = self.name[e]
        for f in [e] + list(self.walk(e, False)):
            c = self.corner(self.frm[f], street)
            if c:
                return c
        return None

    def place(self, e):
        """A road piece named for a user: "street at cross street", with the corner nearest along the street
        (ahead on a tie). None when the piece has no name or no corner is found along its street."""
        street = self.name[e]
        if not street:
            return None
        found = []
        for forward in (True, False):
            dist = 0.0
            for k, f in enumerate([e] + list(self.walk(e, forward))):
                if k:
                    dist += self.length[f]
                j = self.to[f] if forward else self.frm[f]
                c = self.corner(j, street)
                if c:
                    found.append((round(dist, 2), 0 if forward else 1, c, j))
                    break
        if not found:
            return None
        dist, side, c, j = min(found)
        return {"name": f"{street} at {c}", "street": street, "cross_street": c, "junction": j,
                "metres_along_street": dist, "side": "ahead" if side == 0 else "behind"}

    def chain_inside(self, r):
        """The pieces of r's street in r's direction inside the cell, in order of travel."""
        back = list(self.walk(r, False, keep=self.inside))
        back.reverse()
        fwd = list(self.walk(r, True, keep=self.inside))
        out, seen = [], set()
        for p in back + [r] + fwd:
            if p not in seen:
                seen.add(p)
                out.append(p)
        return out

    def towards(self, chain):
        street = self.name[chain[0]]
        last = None
        for p in chain:
            c = self.corner(self.to[p], street)
            if c:
                last = c
        return last

    def sections(self, chain):
        """Sections along a chain: the pieces between two consecutive corners."""
        street = self.name[chain[0]]
        bounds = []
        for k in range(len(chain) + 1):
            j = self.frm[chain[0]] if k == 0 else self.to[chain[k - 1]]
            c = self.corner(j, street)
            if c:
                bounds.append((k, c, j))
        out = []
        for (a, ca, ja), (b, cb, jb) in zip(bounds, bounds[1:]):
            if ca != cb:
                out.append({"from_cross": ca, "to_cross": cb, "from_junction": ja, "to_junction": jb,
                            "road_pieces": chain[a:b]})
        return out

    def way_avoiding(self, start, goal, street):
        """Graph check: is there a path of car connections from start to goal that uses no piece of `street`?"""
        banned = set(self.pieces_of.get(street, []))
        if start in banned or goal in banned:
            return False
        seen, queue = {start}, collections.deque([start])
        while queue:
            e = queue.popleft()
            if e == goal:
                return True
            for f in self.succ.get(e, []):
                if f not in seen and f not in banned:
                    seen.add(f)
                    queue.append(f)
        return False

    def streets_in_order(self, pieces):
        out = []
        for p in pieces:
            n = self.name[p]
            if n and (not out or out[-1] != n):
                out.append(n)
        return out


class Trip:
    """One car of the baseline run: its route and the time it left each road piece."""

    def __init__(self, vid, depart, arrival, route, exits):
        self.id, self.depart, self.arrival, self.route, self.exits = vid, depart, arrival, route, exits

    def start(self, i):
        """From this second the car is on piece i, or on the junction just before it."""
        return self.depart if i == 0 else self.exits[i - 1]


def read_baseline(path, car_type):
    trips = []
    for _, el in ET.iterparse(path):
        if el.tag == "vehicle":
            if el.get("type") == car_type:
                r = el.find("route")
                trips.append(Trip(el.get("id"), int(float(el.get("depart"))), int(float(el.get("arrival"))),
                                  r.get("edges").split(), [int(float(x)) for x in r.get("exitTimes").split()]))
            el.clear()
    trips.sort(key=lambda t: t.id)
    return trips


# ---------------------------------------------------------------- rules on a trip

def block_end(cell, trip, i):
    """The last index of the run of inside pieces that holds index i."""
    k = i
    while k + 1 < len(trip.route) and trip.route[k + 1] in cell.inside:
        k += 1
    return k


def destination(cell, trip, i, beyond_m):
    """D21 as in the engine trial: the trip's last piece if it does not leave the cell after index i;
    else the piece on which the distance driven beyond the border reaches beyond_m (or the last piece)."""
    b = block_end(cell, trip, i)
    n = len(trip.route)
    if b == n - 1:
        return n - 1, None
    dist = 0.0
    for k in range(b + 1, n):
        dist += cell.length[trip.route[k]]
        if dist >= beyond_m:
            return k, round(dist, 1)
    return n - 1, round(dist, 1)


def leaving(trip, b):
    n = len(trip.route)
    return trip.exits[b], ("the car ends its trip" if b == n - 1 else "the car leaves the cell")


def plain_time(cell, pieces):
    return sum(cell.free_flow(p) for p in pieces)


def round_minute(t):
    return int(math.floor(t / 60.0 + 0.5)) * 60


# ---------------------------------------------------------------- the build

class Builder:
    def __init__(self, cfg, base):
        self.cfg, self.base = cfg, base
        self.folder, self.paths, self.input_rows = verify_inputs(cfg, base)
        self.sumo = read_sumo_config(self.paths["sumo_config"])
        self.cell = Cell(self.paths, cfg)
        self.trips = read_baseline(self.paths["baseline_run"], cfg["baseline"]["car_type"])
        self.templates = self.load_templates()
        r = cfg["requests"]
        self.w0, self.w1 = int(r["window_begin_s"]), int(r["window_end_s"])
        if not (self.sumo["begin_s"] <= self.w0 < self.w1 <= self.sumo["end_s"]):
            sys.exit("the request window must lie inside the simulated window")
        f = cfg["fields"]
        self.max_lead = int(f["max_lead_s"])
        self.own_share = float(f["own_way_share"])
        self.main_types = set(f["main_street_types"])
        self.beyond = float(f["beyond_border_m"])
        self.main_street_hour = self.count_main_streets()

    def load_templates(self):
        data = json.loads((self.base / self.cfg["static"]["templates"]).read_text(encoding="utf-8"))
        out = {}
        for c in data["categories"]:
            out[c["category"]] = [t for t in c["templates"] if t["in_version_1"]]
        return out

    def count_main_streets(self):
        """Per clock hour and main street: the cars that left one of its pieces inside the cell in that hour,
        and every such passage (car, piece), in the baseline run."""
        cars = collections.defaultdict(lambda: collections.defaultdict(set))
        passages = collections.defaultdict(lambda: collections.defaultdict(list))
        for trip in self.trips:
            for p, x in zip(trip.route, trip.exits):
                if p in self.cell.inside and self.cell.type[p] in self.main_types and self.cell.name[p]:
                    h = x // 3600
                    cars[h][self.cell.name[p]].add(trip.id)
                    passages[h][self.cell.name[p]].append((trip.id, p, x))
        return {h: {s: (len(cars[h][s]), sorted(passages[h][s])) for s in sorted(cars[h])} for h in sorted(cars)}

    # eligible askers -------------------------------------------------------------------------

    def eligible_before(self):
        """(trip, lowest lead, highest lead): trips whose first piece is inside, with request seconds in the window."""
        rows = []
        for trip in self.trips:
            if trip.route[0] not in self.cell.inside:
                continue
            lo = max(0, trip.depart - (self.w1 - 1))
            hi = min(self.max_lead, trip.depart - self.w0)
            if hi >= lo:
                rows.append((trip, lo, hi))
        return rows

    def eligible_on_way(self):
        """(trip, index, first second, seconds): the car is on inside piece `index`, not its last, in the window."""
        rows = []
        for trip in self.trips:
            for i in range(len(trip.route) - 1):
                if trip.route[i] not in self.cell.inside:
                    continue
                s = max(trip.start(i), self.w0)
                e = min(trip.exits[i], self.w1)
                if e > s:
                    rows.append((trip, i, s, e - s))
        return rows

    def draw_pair(self, category, moment, n):
        rng = random.Random(pair_seed(self.cfg["requests"]["draw_seed"], category, moment))
        if moment == "before departure":
            rows = self.eligible_before()
            weights = [hi - lo + 1 for _, lo, hi in rows]
        else:
            rows = self.eligible_on_way()
            weights = [cnt for *_, cnt in rows]
        cum, total = [], 0
        for w in weights:
            total += w
            cum.append(total)
        cars_eligible = len({r[0].id for r in rows})
        used, made, attempts, skipped = set(), [], 0, collections.Counter()
        while len(made) < n and attempts < 1000 * max(n, 1):
            attempts += 1
            u = rng.randrange(total)
            k = bisect.bisect_right(cum, u)
            offset = u - (cum[k - 1] if k else 0)
            if moment == "before departure":
                trip, lo, hi = rows[k]
                lead = lo + offset
                t, i = trip.depart - lead, 0
            else:
                trip, i, s, _ = rows[k]
                lead, t = None, s + offset
            if trip.id in used:
                skipped["car already asked in this category and moment"] += 1
                continue
            used.add(trip.id)
            asker_draw = {
                "field": "asker",
                "rule": ("uniform over the pairs (car trip, request second) with the trip's first road piece inside the "
                         "cell and the request second in the window at most max_lead_s before the departure "
                         "(assumed, D26 and D27)") if moment == "before departure" else
                        ("uniform over the pairs (car, second) with the car on a road piece inside the cell that is not "
                         "the last of its trip, the second in the window (assumed, D26); the car is on the piece, or on "
                         "the junction just before it, from the second it left the previous piece"),
                "from": "baseline run",
                "values": {"pair_seed": pair_seed(self.cfg["requests"]["draw_seed"], category, moment),
                           "attempt": attempts, "draw": u, "eligible_total": total,
                           "lead_s": lead, "one request per car in each category and moment": True},
                "recheck_by_engine": False}
            item = self.make(category, moment, trip, i, t, rng, asker_draw)
            if item is None:
                skipped["no template could be filled"] += 1
                continue
            made.append(item)
        stats = {"eligible_cars": cars_eligible,
                 "eligible_" + ("trip_seconds" if moment == "before departure" else "car_seconds"): total,
                 "attempts": attempts, "skipped": dict(sorted(skipped.items())), "made": len(made)}
        return made, stats

    # one request -------------------------------------------------------------------------------

    def context(self, trip, i, t, moment, navigation):
        e = trip.route[i]
        before = moment == "before departure"
        return {"time": clock(t),
                "user_state": "parked before a trip" if before else "driving",
                "position": {"street": self.cell.name[e] or None,
                             "towards": self.cell.cross_ahead(e),
                             "from": self.cell.cross_behind(e)},
                "planned_departure": clock(trip.depart) if before else None,
                "navigation": navigation}

    def make(self, category, moment, trip, i, t, rng, asker_draw):
        cell = self.cell
        d, beyond_m = destination(cell, trip, i, self.beyond)
        dest = cell.place(trip.route[d])
        b = block_end(cell, trip, i)
        draws = [asker_draw]
        if moment == "before departure":
            draws.append({"field": "planned departure",
                          "rule": "the car's departure in the baseline run stands in for its planned departure: the "
                                  "scenario's route file with the planned departures is not on this disk",
                          "from": "baseline run", "values": {"depart_s": trip.depart}, "recheck_by_engine": True})
        dest_draw = {"field": "destination",
                     "rule": ("the trip's last road piece if it does not leave the cell after the request; else the road "
                              f"piece on which the distance driven beyond the border reaches {self.beyond:g} m (D21, the "
                              "engine trial's rule), or the last piece; named \"street at cross street\" by the corner "
                              "nearest along its street (assumed, D34)"),
                     "from": "scenario files (cell net) and baseline run (route)",
                     "values": {"road_piece": trip.route[d], "route_index": d, "metres_beyond_border": beyond_m,
                                "place": dest},
                     "recheck_by_engine": False}
        common = {"trip": trip, "i": i, "t": t, "moment": moment, "d": d, "dest": dest, "b": b, "draws": draws,
                  "dest_draw": dest_draw, "rng": rng}
        if category == 1:
            return self.make_road_state(**common)
        if category == 3:
            return self.make_travel_time(**common)
        if category == 4:
            return self.make_way(**common)
        if category == 5:
            return self.make_constrained_way(**common)
        raise ValueError(category)

    def navigation(self, trip, i, d, dest):
        return {"destination": dest["name"] if dest else None,
                "streets": self.cell.streets_in_order(trip.route[i:d + 1])}

    def pick_template(self, category, usable, rng, draws):
        options = [t for t in self.templates[category] if t["id"] in usable]
        if not options:
            return None
        tpl = options[rng.randrange(len(options))]
        draws.append({"field": "template", "rule": "uniform over the templates of the category whose fields can be "
                      "filled for this asker at this moment (assumed, D25)", "from": "seeded draw",
                      "values": {"usable": [x["id"] for x in options], "drawn": tpl["id"]}, "recheck_by_engine": False})
        return tpl

    def finish(self, category, moment, trip, i, t, tpl, fields, intent, deadline, draws, navigation):
        text = fill(tpl["text"], fields)
        ctx = self.context(trip, i, t, moment, navigation)
        request = {"category": category, "mode": "user request", "request_time_s": t,
                   "request_text": text, "device_context": ctx}
        record = {"identity": {"dataset_version": self.cfg["dataset"]["version"],
                               "run_id": self.cfg["baseline"]["run_id"],
                               "simulation_seed": self.sumo["seed"],
                               "draw_seed": self.cfg["requests"]["draw_seed"],
                               "category": category, "mode": "user request", "request_moment": moment},
                  "wording": {"template_id": tpl["id"], "fields": fields, "text": text},
                  "asker": {"vehicle_id": trip.id,
                            "user_state": ctx["user_state"],
                            "request_time_s": t,
                            "road_piece": trip.route[i], "route_index": i,
                            "device_context": ctx},
                  "intent": intent,
                  "deadline": deadline,
                  "events": [],
                  "draw_record": draws}
        return request, record

    def deadline_before(self, trip):
        return {"rule": "planned departure", "junction": None, "road_piece": None,
                "moment_in_baseline_s": trip.depart}

    # category 1 ------------------------------------------------------------------------------

    def make_road_state(self, trip, i, t, moment, d, dest, b, draws, dest_draw, rng):
        cell = self.cell
        here = cell.name[trip.route[i]]
        first_ahead = {}
        for k in range(i + 1, b + 1):
            s = cell.name[trip.route[k]]
            if s and s != here and s not in first_ahead:
                first_ahead[s] = k
        own = sorted(first_ahead)
        wants_own = rng.random() < self.own_share
        if wants_own and own:
            road = own[rng.randrange(len(own))]
            ref = trip.route[first_ahead[road]]
            draws.append({"field": "road", "rule": "a street on the asker's own way ahead inside the cell, other than "
                          "the street it is on, uniform (share own_way_share, assumed, D26)",
                          "from": "baseline run (the asker's route)",
                          "values": {"own_way_drawn": True, "candidates": own, "drawn": road,
                                     "direction_from_road_piece": ref}, "recheck_by_engine": False})
        else:
            hour = t // 3600
            table = {s: v for s, v in self.main_street_hour.get(hour, {}).items() if s != here}
            if not table:
                return None
            names = sorted(table)
            weights = [table[s][0] for s in names]
            u = rng.randrange(sum(weights))
            acc = 0
            for s, w in zip(names, weights):
                acc += w
                if u < acc:
                    road = s
                    break
            passages = table[road][1]
            car, ref, x = passages[rng.randrange(len(passages))]
            draws.append({"field": "road", "rule": "a primary, secondary or tertiary street of the cell other than the "
                          "street the asker is on, weighted by the cars that drove one of its pieces inside the cell "
                          "in the clock hour of the request in the baseline run; its direction is that of one such "
                          "passage, drawn uniformly",
                          "from": "baseline run",
                          "values": {"own_way_drawn": wants_own and bool(own), "own_way_wanted": wants_own,
                                     "hour_begin_s": hour * 3600,
                                     "cars_per_street": {s: table[s][0] for s in names}, "drawn": road,
                                     "direction_from_passage": {"vehicle_id": car, "road_piece": ref, "left_at_s": x}},
                          "recheck_by_engine": False})
        chain = cell.chain_inside(ref)
        towards = cell.towards(chain)
        sections = cell.sections(chain)
        on_way = road in first_ahead
        usable = {"01-1", "01-3"}
        if towards:
            usable.add("01-2")
        if moment == "before departure":
            usable.add("01-4")
        if sections:
            usable.add("01-5")
        if moment == "on the way" and on_way:
            usable.add("01-6")
        tpl = self.pick_template(1, usable, rng, draws)
        fields = {"road": road}
        whole = sorted(p for p in cell.pieces_of[road] if p in cell.inside)
        if tpl["id"] in ("01-1", "01-3", "01-4"):
            asked = {"part": "the whole street inside the cell, both directions", "road_pieces": whole}
        elif tpl["id"] == "01-2":
            fields["towards"] = towards
            asked = {"part": "one direction of the street inside the cell", "towards": towards, "road_pieces": chain}
            draws.append({"field": "towards", "rule": "the last corner of the street inside the cell in the drawn "
                          "direction (assumed, D34)", "from": "scenario files (cell net)",
                          "values": {"chain": chain, "drawn": towards}, "recheck_by_engine": False})
        elif tpl["id"] == "01-5":
            sec = sections[rng.randrange(len(sections))]
            fields["from_cross"], fields["to_cross"] = sec["from_cross"], sec["to_cross"]
            asked = {"part": "one section of the street, in the drawn direction", **sec}
            draws.append({"field": "from_cross, to_cross", "rule": "a section of the street inside the cell in the "
                          "drawn direction, between two consecutive corners with different cross streets, uniform "
                          "(assumed, D34)", "from": "scenario files (cell net)",
                          "values": {"sections": [[s["from_cross"], s["to_cross"]] for s in sections],
                                     "drawn": [sec["from_cross"], sec["to_cross"]]}, "recheck_by_engine": False})
        else:  # 01-6
            ahead = [trip.route[k] for k in range(i + 1, b + 1) if cell.name[trip.route[k]] == road]
            asked = {"part": "the street ahead on the device's way inside the cell", "road_pieces": ahead}
        intent = {"street": road, "asked": asked, "street_on_the_way_ahead": on_way,
                  "way": trip.route[i:d + 1], "destination_road_piece": trip.route[d]}
        if moment == "before departure":
            deadline = self.deadline_before(trip)
        else:
            k = first_ahead.get(road)
            leave_t, leave_rule = leaving(trip, b)
            if k is not None:
                deadline = {"rule": "the car enters the named street", "junction": cell.frm[trip.route[k]],
                            "road_piece": trip.route[k - 1], "moment_in_baseline_s": trip.exits[k - 1]}
            else:
                deadline = {"rule": leave_rule, "junction": cell.to[trip.route[b]], "road_piece": trip.route[b],
                            "moment_in_baseline_s": leave_t}
        draws.append(dest_draw)
        return self.finish(1, moment, trip, i, t, tpl, fields, intent, deadline, draws,
                           self.navigation(trip, i, d, dest))

    # category 3 ------------------------------------------------------------------------------

    def by_time(self, lo_plain, hi_base, rng, draws, rule):
        lo, hi = sorted((lo_plain, hi_base))
        raw = rng.uniform(lo, hi)
        value = round_minute(raw)
        draws.append({"field": "by_time", "rule": rule, "from": "scenario files (speed limits) and baseline run",
                      "values": {"plain_map_arrival_s": round(lo_plain, 1), "baseline_arrival_s": hi_base,
                                 "drawn_s": round(raw, 1), "said_s": value},
                      "stand_in": "the asker's own route and its realised arrival in the baseline run stand in for "
                                  "the arrival under the baseline state at the request (and, in category 5, for the "
                                  "fastest and slowest of the k ways); the engine re-checks with its router",
                      "recheck_by_engine": True})
        return value

    def make_travel_time(self, trip, i, t, moment, d, dest, b, draws, dest_draw, rng):
        cell = self.cell
        points = []
        if moment == "on the way":
            for k in range(i + 1, b):
                s = cell.name[trip.route[k]]
                c = cell.corner(cell.to[trip.route[k]], s) if s else None
                if c:
                    points.append((k, f"{s} at {c}", cell.to[trip.route[k]]))
        usable = set()
        if dest:
            usable |= {"03-2", "03-4"} | ({"03-1", "03-6"} if moment == "before departure" else set())
        if moment == "on the way":
            usable.add("03-3")
            if points:
                usable.add("03-5")
        tpl = self.pick_template(3, usable, rng, draws)
        if tpl is None:
            return None
        fields = {}
        if "destination" in tpl["fields"]:
            fields["destination"] = dest["name"]
        if moment == "before departure":
            if tpl["id"] == "03-6":
                departure = {"rule": "now: the request time", "time_s": t}
            else:
                departure = {"rule": "planned departure", "time_s": trip.depart}
            if "depart_time" in tpl["fields"]:
                fields["depart_time"] = clock_minute(trip.depart)
        else:
            departure = {"rule": "now: the car is on its way", "time_s": t}
        target = {"kind": "destination", "road_piece": trip.route[d], "route_index": d,
                  "name": dest["name"] if dest else None}
        if tpl["id"] == "03-5":
            k, name, j = points[rng.randrange(len(points))]
            fields["point"] = name
            target = {"kind": "point", "junction": j, "road_piece": trip.route[k], "route_index": k, "name": name}
            draws.append({"field": "point", "rule": "a corner on the asker's way inside the cell, at the end of a road "
                          "piece after the one the car is on and before the last inside piece, uniform; named by the "
                          "street the car is on there and the cross street (assumed, D34)",
                          "from": "scenario files (cell net) and baseline run (route)",
                          "values": {"candidates": [p[1] for p in points], "drawn": name}, "recheck_by_engine": False})
        by_s = None
        if "by_time" in tpl["fields"]:
            if moment == "before departure":
                plain = trip.depart + plain_time(cell, trip.route[0:d + 1])
            else:
                plain = t + plain_time(cell, trip.route[i + 1:d + 1])
            by_s = self.by_time(plain, trip.exits[d], rng, draws,
                                "uniform between the arrival by the plain map on the asker's own way (sum of length over "
                                "speed limit of its road pieces; before departure from the planned departure over every "
                                "piece, on the way from the request over the pieces after the current one) and the "
                                "car's arrival in the baseline run; said to the minute")
            fields["by_time"] = clock_minute(by_s)
        intent = {"origin_road_piece": trip.route[i], "destination_road_piece": trip.route[d],
                  "way": trip.route[i:d + 1], "departure": departure, "target": target, "by_time_s": by_s}
        if moment == "before departure":
            deadline = self.deadline_before(trip)
        else:
            leave_t, leave_rule = leaving(trip, b)
            reach_k = target["route_index"]
            reach_t = trip.exits[reach_k]
            if reach_t <= leave_t:
                deadline = {"rule": "the car reaches the named point" if target["kind"] == "point"
                            else "the car reaches its destination",
                            "junction": cell.to[trip.route[reach_k]], "road_piece": trip.route[reach_k],
                            "moment_in_baseline_s": reach_t}
            else:
                deadline = {"rule": leave_rule, "junction": cell.to[trip.route[b]], "road_piece": trip.route[b],
                            "moment_in_baseline_s": leave_t}
        draws.append(dest_draw)
        return self.finish(3, moment, trip, i, t, tpl, fields, intent, deadline, draws,
                           self.navigation(trip, i, d, dest))

    # categories 4 and 5 ----------------------------------------------------------------------

    def make_way(self, trip, i, t, moment, d, dest, b, draws, dest_draw, rng):
        if not dest:
            return None
        tpl = self.pick_template(4, {x["id"] for x in self.templates[4]}, rng, draws)
        fields = {"destination": dest["name"]}
        if "depart_time" in tpl["fields"]:
            fields["depart_time"] = clock_minute(trip.depart)
        intent = {"origin_road_piece": trip.route[0], "destination_road_piece": trip.route[d],
                  "departure": {"rule": "planned departure", "time_s": trip.depart}}
        draws.append(dest_draw)
        return self.finish(4, moment, trip, i, t, tpl, fields, intent, self.deadline_before(trip), draws, None)

    def make_constrained_way(self, trip, i, t, moment, d, dest, b, draws, dest_draw, rng):
        cell = self.cell
        if not dest:
            return None
        origin, goal = trip.route[0], trip.route[d]
        names = sorted({cell.name[p] for p in trip.route[0:d + 1] if p in cell.inside and cell.name[p]}
                       - {cell.name[origin], cell.name[goal]})
        feasible = [s for s in names if cell.way_avoiding(origin, goal, s)]
        usable = {"05-5", "05-6"} | ({"05-1", "05-2"} if feasible else set())
        tpl = self.pick_template(5, usable, rng, draws)
        fields = {"destination": dest["name"]}
        if tpl["kind"] == "avoid":
            street = feasible[rng.randrange(len(feasible))]
            fields["avoid_road"] = street
            constraint = {"kind": "avoid", "street": street, "road_pieces": cell.pieces_of[street], "time_s": None}
            draws.append({"field": "avoid_road",
                          "rule": "a street on the asker's own route inside the cell, between origin and destination, "
                                  "other than the streets of the origin and the destination, for which a path of car "
                                  "connections to the destination avoids every piece of that street; uniform",
                          "from": "scenario files (cell net connections) and baseline run (route)",
                          "values": {"candidates": names, "with_a_way_round": feasible, "drawn": street},
                          "stand_in": "the asker's own route in the baseline run stands in for the fastest way by the "
                                      "plain map; the engine re-checks with its router that the street lies on that way",
                          "recheck_by_engine": True})
        else:
            by_s = self.by_time(trip.depart + plain_time(cell, trip.route[0:d + 1]), trip.exits[d], rng, draws,
                                "uniform between the arrival by the plain map on the asker's own route from the planned "
                                "departure (sum of length over speed limit of its road pieces) and the car's arrival "
                                "in the baseline run; said to the minute")
            fields["by_time"] = clock_minute(by_s)
            constraint = {"kind": "arrive by", "street": None, "road_pieces": [], "time_s": by_s}
        if "depart_time" in tpl["fields"]:
            fields["depart_time"] = clock_minute(trip.depart)
        intent = {"origin_road_piece": origin, "destination_road_piece": goal,
                  "departure": {"rule": "planned departure", "time_s": trip.depart}, "constraint": constraint}
        draws.append(dest_draw)
        return self.finish(5, moment, trip, i, t, tpl, fields, intent, self.deadline_before(trip), draws, None)

    # files -------------------------------------------------------------------------------------

    def naming_statistics(self):
        """How far the naming rule (assumed, D34) reaches in this cell."""
        cell = self.cell
        starts = [t for t in self.trips if t.route[0] in cell.inside]
        no_name = no_corner = 0
        for trip in starts:
            d, _ = destination(cell, trip, 0, self.beyond)
            e = trip.route[d]
            if not cell.name[e]:
                no_name += 1
            elif cell.place(e) is None:
                no_corner += 1
        inside = sorted(cell.inside)
        return {"car road pieces": len(cell.ids),
                "car road pieces with no name": sum(1 for e in cell.ids if not cell.name[e]),
                "road pieces inside the cell": len(inside),
                "inside pieces with no name": sum(1 for e in inside if not cell.name[e]),
                "inside pieces with no cross street found ahead": sum(1 for e in inside if cell.cross_ahead(e) is None),
                "inside pieces with no cross street found behind": sum(1 for e in inside if cell.cross_behind(e) is None),
                "car trips whose first piece is inside the cell": len(starts),
                "of these, destination piece with no name": no_name,
                "of these, destination piece named but no corner found along its street": no_corner}

    def build(self, out):
        out = pathlib.Path(out)
        out.mkdir(parents=True, exist_ok=True)
        n = int(self.cfg["requests"]["per_category_and_moment"])
        requests, records, stats, counts, by_template = [], [], {}, {}, collections.Counter()
        for category, moment in PAIRS:
            made, st = self.draw_pair(category, moment, n)
            key = f"{category:02d} {moment}"
            stats[key] = st
            counts[key] = len(made)
            for k, (req, rec) in enumerate(made, start=1):
                pid = f"{category:02d}-{MOMENT_SLUG[moment]}-{k:03d}"
                requests.append({"prompt_id": pid, **req})
                records.append({"prompt_id": pid, **rec})
                by_template[rec["wording"]["template_id"]] += 1
        (out / "requests.jsonl").write_text("".join(dumps(r) + "\n" for r in requests), encoding="utf-8")
        (out / "records.jsonl").write_text("".join(dumps(r) + "\n" for r in records), encoding="utf-8")
        static = [{"file": self.cfg["static"][k], "sha256": sha256(self.base / self.cfg["static"][k])}
                  for k in ("templates", "calls", "reply_fields")]
        manifest = {
            "dataset": self.cfg["dataset"]["name"], "version": self.cfg["dataset"]["version"],
            "date": self.cfg["dataset"]["date"],
            "built_by": "build_dataset.py", "python": platform.python_version(),
            "draw_seed": self.cfg["requests"]["draw_seed"],
            "baseline_run": {"run_id": self.cfg["baseline"]["run_id"], "simulation_seed": self.sumo["seed"],
                             "simulated_window_s": [self.sumo["begin_s"], self.sumo["end_s"]]},
            "config": self.cfg,
            "inputs": self.input_rows,
            "static_parts": static,
            "outputs": [{"file": f, "sha256": sha256(out / f), "lines": sum(1 for _ in open(out / f, encoding="utf-8"))}
                        for f in ("requests.jsonl", "records.jsonl")],
            "requests_per_category_and_moment": counts,
            "requests_per_template": dict(sorted(by_template.items())),
            "draw_statistics": stats,
            "naming_statistics": self.naming_statistics(),
            "categories_without_requests": {
                "2": "who stands in a queue, and for how long, needs the engine's state per second",
                "6": "eligibility needs events; the cell has none",
                "7": "needs an adopted plan and an event on it, or the DT's plan notice; only a run gives them",
                "8": "the watch and its trigger need the DT's state; only a run gives it"},
            "decisions": {
                "decided": {"D7": "the eight categories", "D14": "closed loop: this frozen set holds only while no "
                            "answer is adopted", "D22": "who may ask, and the deadline by the user's state",
                            "D8, D19": "SUMO 1.22.0, the cell in Berlin"},
                "assumed": {"D21": "destination 500 m beyond the border for a trip that leaves the cell",
                            "D24": "state words free, slow, jammed in reply_fields.json",
                            "D25": "the templates, drawn uniformly",
                            "D26": "the number per category and moment, the request window, the own-way share of "
                                   "category 1",
                            "D27": "max_lead_s",
                            "D29": "two modes of category 7 (templates.json note)",
                            "D30": "levels of category 8 (templates.json)",
                            "D31": "event kinds in reply_fields.json",
                            "D32": "the 251 road pieces inside the cell",
                            "D33": "typed reply fields",
                            "D34": "how road pieces, corners and sections are named for a user"}},
        }
        (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return counts


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--config", default=str(HERE / "build.toml"))
    ap.add_argument("--out", default=None, help="folder for the three generated files (default: beside the config)")
    a = ap.parse_args()
    cfg, base = load_config(a.config)
    counts = Builder(cfg, base).build(a.out or base)
    for k, v in counts.items():
        print(f"{k}: {v}")


if __name__ == "__main__":
    main()
