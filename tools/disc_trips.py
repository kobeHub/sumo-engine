"""Car trips of the baseline day that start inside given discs: where each one leaves the disc.

Usage:  python -I tools/disc_trips.py <vehroute.xml.gz> <shortlist.json> <out.json> [just_outside_m] [max_discs]
For every disc of the shortlist and every trip whose first edge is inside it (midpoint rule) the output
holds: departure time, first edge, last edge inside, first edge outside, the first edge farther than
radius + just_outside_m from the centre (None if the trip ends before), and the time each was reached.
"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cell_trial_common import Net, config  # noqa: E402
from disc_grid import Grid  # noqa: E402
from route_pass import vehicles  # noqa: E402


def main(vehroute, shortlist_file, out_file, just_outside=500.0, max_discs=3):
    net, grid = Net(), Grid()
    R = config()["disc"]["radius_m"]
    short = json.load(open(shortlist_file))[:max_discs]
    centres = np.array([[s["x"], s["y"]] for s in short])
    dist = np.hypot(grid.mid[:, None, 0] - centres[None, :, 0], grid.mid[:, None, 1] - centres[None, :, 1])  # edge x disc
    inside = dist <= R
    any_inside = inside.any(axis=1)
    rows = [[] for _ in short]
    for is_bus, dep, e, t in vehicles(vehroute, net.index):
        if is_bus or e[0] < 0 or not any_inside[e[0]]:
            continue
        for d in np.flatnonzero(inside[e[0]]):
            k = 0
            while k + 1 < len(e) and e[k + 1] >= 0 and inside[e[k + 1], d]:
                k += 1
            if k + 1 >= len(e):
                rows[d].append([dep, int(e[0]), None, None, None, None, None, float(t[-1])])
                continue
            m = k + 1
            lim = R + just_outside
            while m < len(e) - 1 and (e[m] < 0 or dist[e[m], d] <= lim):
                m += 1
            far = dist[e[m], d] > lim if e[m] >= 0 else False
            rows[d].append([dep, int(e[0]), int(e[k]), int(e[k + 1]), int(e[m]) if far else None,
                            float(t[k]), float(t[m - 1]) if far else None, float(t[-1])])
    json.dump({"just_outside_m": just_outside, "radius_m": R,
               "columns": ["depart", "first_edge", "last_edge_inside", "first_edge_outside", "edge_just_outside",
                           "time_left_cell", "time_reached_just_outside", "arrival"],
               "discs": [{"shortlist": s, "trips": r} for s, r in zip(short, rows)]}, open(out_file, "w"))
    print("trips starting inside:", [len(r) for r in rows])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3],
         float(sys.argv[4]) if len(sys.argv) > 4 else 500.0, int(sys.argv[5]) if len(sys.argv) > 5 else 3)
