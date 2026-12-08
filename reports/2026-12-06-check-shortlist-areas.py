"""Where the shortlisted discs are and what kind of area each is, from OpenStreetMap (ODbL 1.0).

For each disc: the named places nearest to its centre, the car roads inside by road class, and the mapped
land use (closed ways whose centre lies inside; areas mapped as relations are missing, so shares are a floor).
Run:  .venv-sumo-<version>/bin/python -I reports/2026-12-06-check-shortlist-areas.py [shortlist.json] [number of discs]
"""
import csv
import json
import math
import os
import sys
from collections import Counter

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from cell_trial_common import Net, Tee, config, derived, path, way_id  # noqa: E402
from disc_grid import Grid  # noqa: E402

out = Tee(__file__)
net, grid = Net(), Grid()
R = config()["disc"]["radius_m"]
D = path("scenarios", "osm-berlin-street-names")
places = list(csv.DictReader(open(os.path.join(D, "place-names.tsv"), encoding="utf-8"), delimiter="\t"))
pxy = net.from_lonlat([[float(p["lon"]), float(p["lat"])] for p in places])
land = list(csv.DictReader(open(os.path.join(D, "land-use-areas.tsv"), encoding="utf-8"), delimiter="\t"))
lxy = net.from_lonlat([[float(p["lon"]), float(p["lat"])] for p in land])
larea = np.array([float(p["area_m2"]) for p in land])
kinds = {}
with open(os.path.join(D, "highway-way-tags.tsv"), encoding="utf-8") as f:
    for r in csv.DictReader(f, delimiter="\t"):
        kinds[int(r["way_id"])] = r["highway"]
shortlist = json.load(open(sys.argv[1] if len(sys.argv) > 1 else derived("shortlist.json")))[:int(sys.argv[2]) if len(sys.argv) > 2 else 3]
share = grid.share().tocsr()        # disc x edge: part of the edge's length inside the disc
for s in shortlist:
    c = np.array([s["x"], s["y"]])
    out(f"=== disc rank {s['rank']}: centre {s['lat']:.5f} N, {s['lon']:.5f} E, ranked hour {s['hour']:02d}:00")
    d = np.hypot(*(pxy - c).T)
    for kind in ("borough", "suburb", "quarter", "neighbourhood"):
        idx = [i for i in np.argsort(d) if places[i]["place"] == kind][:2]
        if idx:
            out(f"   nearest OpenStreetMap place of kind '{kind}': " + "; ".join(f"{places[i]['name']} ({d[i]:.0f} m from the centre)" for i in idx))
    row = share.getrow(s["disc"])
    by = Counter()
    for e, f in zip(row.indices, row.data):
        by[kinds.get(way_id(net.ids[e]), "not in today's OpenStreetMap")] += net.length[e] * f
    tot = sum(by.values())
    out(f"   car road inside (one count per direction): {tot / 1000:.1f} km; by OpenStreetMap road class: "
        + ", ".join(f"{k} {v / tot:.2f}" for k, v in by.most_common(7)))
    dl = np.hypot(*(lxy - c).T)
    inside = dl <= R
    lu = Counter()
    for i in np.flatnonzero(inside):
        lu[land[i]["kind"]] += larea[i]
    disc_area = math.pi * R * R
    out(f"   mapped land use with centre inside, as share of the disc's {disc_area / 1e4:.0f} ha: "
        + ", ".join(f"{k} {v / disc_area:.2f}" for k, v in lu.most_common(7)) + f"; mapped in all {sum(lu.values()) / disc_area:.2f}")
    out("")
