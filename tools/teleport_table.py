"""Teleports of a SUMO run as an array [edge, hour of the day], from the warnings in its log.

Usage:  python -I tools/teleport_table.py <stdout.txt> <out.npz>
A teleport is counted on the edge of the lane the warning names (where the vehicle stood).
Warnings that name a lane inside a junction, or an edge cars may not use, are counted in `elsewhere`.
"""
import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cell_trial_common import Net  # noqa: E402

KINDS = ("jam", "yield", "wrong lane", "collision")
PAT = re.compile(r"Teleporting vehicle '[^']*'; (?:waited too long \((jam|yield|wrong lane)\)|(?:junction )?collision).*?lane='([^']*)'.*?time=([0-9]+(?:\.[0-9]+)?)")

if __name__ == "__main__":
    net = Net()
    counts = np.zeros((net.n, 24), dtype=np.int32)
    by_kind = np.zeros((net.n, len(KINDS)), dtype=np.int32)
    elsewhere = np.zeros(24, dtype=np.int32)
    with open(sys.argv[1], errors="replace") as f:
        for line in f:
            m = PAT.search(line)
            if not m:
                continue
            h = min(int(float(m.group(3)) // 3600), 23)
            i = net.index.get(m.group(2).rsplit("_", 1)[0])
            if i is None:
                elsewhere[h] += 1
            else:
                counts[i, h] += 1
                by_kind[i, KINDS.index(m.group(1) or "collision")] += 1
    np.savez_compressed(sys.argv[2], counts=counts, by_kind=by_kind, elsewhere=elsewhere)
    print("teleport warnings read:", int(counts.sum() + elsewhere.sum()), "| on edges cars may use:", int(counts.sum()),
          "| inside junctions or on other edges:", int(elsewhere.sum()), "| edges with at least one:", int((counts.sum(1) > 0).sum()))
