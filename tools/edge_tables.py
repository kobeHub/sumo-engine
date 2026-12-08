"""Edge output of a SUMO run (edgeData per interval) as arrays [edge, interval].

Usage:  python -I tools/edge_tables.py <edgedata.xml[.gz]> <out.npz> [period_s]
Works on a file that is still being written (an incomplete last interval is dropped).
Only edges of the network tables (edges cars may use) are kept.
SUMO 1.22.0 does not write the 'distance' field. Where it is missing it is filled with
speed x sampledSeconds of the same edge and interval, and the number of values filled is printed.
"""
import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cell_trial_common import Net, open_maybe_gz  # noqa: E402

FIELDS = ["sampledSeconds", "timeLoss", "waitingTime", "distance", "departed", "arrived", "entered", "left"]
ATTR = re.compile(rb'(\w+)="([^"]*)"')


def read_edge_data(xml_file, net_index, n_edges, fields=None):
    """`fields` names other attributes than FIELDS (the version comparison reads 'speed', because
    SUMO 1.22.0 does not write 'distance')."""
    fields = fields or FIELDS
    k_dist = fields.index("distance") if "distance" in fields else None
    read_edge_data.distance_filled = 0
    intervals, rows = [], []          # rows: per interval dict of field -> array
    cur = None
    with open_maybe_gz(xml_file, "rb") as f:
        for line in f:
            s = line.lstrip()
            if s.startswith(b"<edge "):
                a = dict(ATTR.findall(s))
                i = net_index.get(a[b"id"].decode())
                if i is None:
                    continue
                for k, name in enumerate(fields):
                    v = a.get(name.encode())
                    if v is not None:
                        cur[k, i] = float(v)
                    elif k == k_dist and b"speed" in a and b"sampledSeconds" in a:
                        cur[k, i] = float(a[b"speed"]) * float(a[b"sampledSeconds"])
                        read_edge_data.distance_filled += 1
            elif s.startswith(b"<interval "):
                a = dict(ATTR.findall(s))
                intervals.append((float(a[b"begin"]), float(a[b"end"])))
                cur = np.zeros((len(fields), n_edges), dtype=np.float32)
            elif s.startswith(b"</interval>"):
                rows.append(cur)
                cur = None
    intervals = intervals[:len(rows)]
    data = np.stack(rows, axis=2) if rows else np.zeros((len(fields), n_edges, 0), dtype=np.float32)
    return np.array(intervals), data


def load(npz_file):
    z = np.load(npz_file)
    return z["intervals"], {name: z["data"][k] for k, name in enumerate(FIELDS)}


if __name__ == "__main__":
    net = Net()
    intervals, data = read_edge_data(sys.argv[1], net.index, net.n)
    np.savez_compressed(sys.argv[2], intervals=intervals, data=data)
    print("intervals:", len(intervals), "last end:", intervals[-1][1] if len(intervals) else None,
          "edges with samples:", int((data[0].sum(axis=1) > 0).sum()),
          "| distance values filled from speed x sampledSeconds:", read_edge_data.distance_filled)
