"""Shared helpers of the congested-cell trial (2026-12-06).

Run every script with the interpreter of the trial's environment and the flag -I. Since the decision of
2026-12-07 (DECISIONS.md) that is SUMO 1.22.0, together with its settings file:
    CELL_TRIAL_CONFIG=configs/congested-cell-trial-sumo-1.22.0.toml .venv-sumo-1.22.0/bin/python -I reports/<check>.py
Without CELL_TRIAL_CONFIG the settings of the first report are read (configs/congested-cell-trial.toml,
SUMO 1.28.0, to be run with .venv-sumo-1.28.0).
The scripts read scenario files as data only; nothing downloaded is executed.
"""
import gzip
import json
import os
import sys
import tomllib
import xml.etree.ElementTree as ET

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def config():
    """The trial's parameters. CELL_TRIAL_CONFIG names another file of the same form (used to repeat
    the search with another disc radius); its [paths] output_suffix is added to the output file names."""
    name = os.environ.get("CELL_TRIAL_CONFIG") or os.path.join(ROOT, "configs", "congested-cell-trial.toml")
    with open(name if os.path.isabs(name) else os.path.join(ROOT, name), "rb") as f:
        return tomllib.load(f)


def path(*parts):
    return os.path.join(ROOT, *parts)


def derived(name):
    d = path(config()["paths"]["derived"])
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, name)


def open_maybe_gz(p, mode="rb"):
    return gzip.open(p, mode) if p.endswith(".gz") else open(p, mode)


class Tee:
    """Print to the terminal and to the output file that is kept beside the report."""

    def __init__(self, script_file, tag=""):
        base = os.path.splitext(os.path.abspath(script_file))[0]
        self.f = open(base + "-output" + config()["paths"].get("output_suffix", "") + tag + ".txt", "w")

    def __call__(self, *a):
        s = " ".join(str(x) for x in a)
        print(s)
        self.f.write(s + "\n")
        self.f.flush()


# ---------------------------------------------------------------- network tables

PASSENGER = "passenger"


def _allows_passenger(lane):
    allow, disallow = lane.get("allow"), lane.get("disallow")
    if allow is not None:
        return PASSENGER in allow.split()
    if disallow is not None:
        return PASSENGER not in disallow.split()
    return True


def build_network_tables(net_file, out_npz, out_json):
    """One pass over the SUMO network: edges that cars may use, their geometry and their links."""
    edges, junctions, conns = [], {}, set()
    location = None
    for ev, el in ET.iterparse(net_file, events=("end",)):
        tag = el.tag
        if tag == "location":
            location = dict(el.attrib)
        elif tag == "junction":
            if el.get("type") != "internal":
                junctions[el.get("id")] = (float(el.get("x")), float(el.get("y")), el.get("type"))
            el.clear()
        elif tag == "edge":
            if el.get("function") in (None, "normal"):
                lanes = el.findall("lane")
                car_lanes = [l for l in lanes if _allows_passenger(l)]
                if car_lanes:
                    l0 = car_lanes[0]
                    shape = [tuple(map(float, p.split(","))) for p in l0.get("shape").split()]
                    edges.append({
                        "id": el.get("id"), "from": el.get("from"), "to": el.get("to"),
                        "type": el.get("type") or "", "priority": int(el.get("priority") or -1),
                        "name": el.get("name") or "",
                        "lanes": len(car_lanes),
                        "speed": max(float(l.get("speed")) for l in car_lanes),
                        "length": float(l0.get("length")),
                        "shape": shape,
                    })
            el.clear()
        elif tag == "connection":
            f, t = el.get("from"), el.get("to")
            if not f.startswith(":") and not t.startswith(":"):
                conns.add((f, t))
            el.clear()
        elif tag in ("tlLogic", "roundabout"):
            el.clear()
    idx = {e["id"]: i for i, e in enumerate(edges)}
    n = len(edges)
    shape_ptr = np.zeros(n + 1, dtype=np.int64)
    pts = []
    for i, e in enumerate(edges):
        pts.extend(e["shape"])
        shape_ptr[i + 1] = len(pts)
    pts = np.array(pts, dtype=np.float64)
    con = np.array(sorted((idx[f], idx[t]) for f, t in conns if f in idx and t in idx), dtype=np.int32)
    jx = {k: v for k, v in junctions.items()}
    np.savez_compressed(
        out_npz,
        length=np.array([e["length"] for e in edges]),
        speed=np.array([e["speed"] for e in edges]),
        lanes=np.array([e["lanes"] for e in edges], dtype=np.int16),
        priority=np.array([e["priority"] for e in edges], dtype=np.int16),
        from_xy=np.array([jx[e["from"]][:2] for e in edges]),
        to_xy=np.array([jx[e["to"]][:2] for e in edges]),
        shape_ptr=shape_ptr, shape_pts=pts, connections=con,
    )
    with open(out_json, "w") as f:
        json.dump({
            "location": location,
            "edge_ids": [e["id"] for e in edges],
            "edge_types": [e["type"] for e in edges],
            "edge_names": [e["name"] for e in edges],
            "edge_from": [e["from"] for e in edges],
            "edge_to": [e["to"] for e in edges],
            "junction_type": {k: v[2] for k, v in junctions.items()},
        }, f)
    return n


class Net:
    """The network tables, loaded from runs/derived."""

    def __init__(self):
        z = np.load(derived("best-net-tables.npz"))
        meta = json.load(open(derived("best-net-tables.json")))
        self.length, self.speed = z["length"], z["speed"]
        self.lanes, self.priority = z["lanes"], z["priority"]
        self.from_xy, self.to_xy = z["from_xy"], z["to_xy"]
        self.shape_ptr, self.shape_pts = z["shape_ptr"], z["shape_pts"]
        self.connections = z["connections"]
        self.ids = meta["edge_ids"]
        self.types = meta["edge_types"]
        self.names = meta["edge_names"]
        self.edge_from, self.edge_to = meta["edge_from"], meta["edge_to"]
        self.location = meta["location"]
        self.index = {e: i for i, e in enumerate(self.ids)}
        self.n = len(self.ids)
        off = [float(v) for v in self.location["netOffset"].split(",")]
        self.offset = (off[0], off[1])

    def shape(self, i):
        return self.shape_pts[self.shape_ptr[i]:self.shape_ptr[i + 1]]

    def midpoints(self):
        """Point at half the length of each edge shape."""
        out = np.zeros((self.n, 2))
        for i in range(self.n):
            s = self.shape(i)
            d = np.hypot(*(s[1:] - s[:-1]).T)
            c = np.concatenate([[0], np.cumsum(d)])
            h = c[-1] / 2
            k = min(np.searchsorted(c, h, side="right") - 1, len(d) - 1)
            t = 0.0 if d[k] == 0 else (h - c[k]) / d[k]
            out[i] = s[k] + t * (s[k + 1] - s[k])
        return out

    def samples(self, step):
        """Cut every edge shape into pieces of about `step` metres.
        Returns the piece midpoints, the edge index of each piece and its share of the edge length."""
        P, E, W = [], [], []
        for i in range(self.n):
            s = self.shape(i)
            d = np.hypot(*(s[1:] - s[:-1]).T)
            total = d.sum()
            if total <= 0:
                P.append(s[:1]); E.append([i]); W.append([1.0])
                continue
            k = max(1, int(np.ceil(total / step)))
            targets = (np.arange(k) + 0.5) * total / k
            c = np.concatenate([[0], np.cumsum(d)])
            seg = np.clip(np.searchsorted(c, targets, side="right") - 1, 0, len(d) - 1)
            t = np.where(d[seg] > 0, (targets - c[seg]) / np.where(d[seg] > 0, d[seg], 1), 0)
            P.append(s[seg] + t[:, None] * (s[seg + 1] - s[seg]))
            E.append(np.full(k, i)); W.append(np.full(k, 1.0 / k))
        return np.vstack(P), np.concatenate(E), np.concatenate(W)

    def to_lonlat(self, xy):
        from pyproj import Transformer
        tr = Transformer.from_crs(self.location["projParameter"], "EPSG:4326", always_xy=True)
        xy = np.atleast_2d(np.asarray(xy, dtype=float))
        lon, lat = tr.transform(xy[:, 0] - self.offset[0], xy[:, 1] - self.offset[1])
        return np.column_stack([lon, lat])

    def from_lonlat(self, lonlat):
        from pyproj import Transformer
        tr = Transformer.from_crs("EPSG:4326", self.location["projParameter"], always_xy=True)
        ll = np.atleast_2d(np.asarray(lonlat, dtype=float))
        x, y = tr.transform(ll[:, 0], ll[:, 1])
        return np.column_stack([np.asarray(x) + self.offset[0], np.asarray(y) + self.offset[1]])


def way_id(edge_id):
    """OSM way id behind a SUMO edge id such as '-4410470#2' (None for ids that are not numeric)."""
    s = edge_id.lstrip("-").split("#")[0].split(".")[0]
    return int(s) if s.isdigit() else None


if __name__ == "__main__":
    cfg = config()
    n = build_network_tables(path(cfg["paths"]["best_data"], "berlin.net.xml"),
                             derived("best-net-tables.npz"), derived("best-net-tables.json"))
    print("car edges written:", n)
