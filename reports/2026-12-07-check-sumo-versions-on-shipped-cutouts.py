"""Quick test of the SUMO version: the three district cut-outs that BeST ships, each run for its whole day
on SUMO 1.22.0, 1.28.0 and 1.29.0 with the shipped settings and seed.

Why: a full day of BeST takes 4.5 h per version. On the full day SUMO 1.22.0 gives the README's 2,332 teleports
and SUMO 1.28.0 gives 38,041 (2026-12-06-check-sumo-version-comparison-output.txt). If a cut-out shows the same
gap between 1.22.0 and 1.28.0, its result for 1.29.0 is a fast first answer to "does 1.29.0 give the README's day".
If the cut-outs show no gap, they say nothing about it and only the full day on 1.29.0 does.

Inputs: configs/best-shipped-cutouts/<name>.sumocfg (shipped inputs, processing and seed, unchanged)
Output: runs/best-shipped-cutouts/<name>-sumo-<version>/{stdout.txt, statistics.xml, summary.xml.gz}
Run:    .venv-sumo-<version>/bin/python -I reports/2026-12-07-check-sumo-versions-on-shipped-cutouts.py [--reuse-runs]
"""
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from cell_trial_common import Tee, path  # noqa: E402

out = Tee(__file__)
VERSIONS = ("1.22.0", "1.28.0", "1.29.0")
CUTOUTS = ("charlottenburg", "mitte", "reinickendorf")
reuse = "--reuse-runs" in sys.argv
TP = re.compile(r"Teleporting vehicle '[^']*'; .*?time=([0-9]+(?:\.[0-9]+)?)")

jobs = {}
for name in CUTOUTS:
    for v in VERSIONS:
        d = path("runs", "best-shipped-cutouts", f"{name}-sumo-{v}")
        os.makedirs(d, exist_ok=True)
        if reuse and os.path.exists(os.path.join(d, "statistics.xml")):
            jobs[(name, v)] = (d, None, None)
            continue
        log = open(os.path.join(d, "stdout.txt"), "w")
        p = subprocess.Popen([path(f".venv-sumo-{v}", "bin", "sumo"), "-c", path("configs", "best-shipped-cutouts", name + ".sumocfg"),
                              "--statistic-output", os.path.join(d, "statistics.xml"),
                              "--summary-output", os.path.join(d, "summary.xml.gz"), "--summary-output.period", "900"],
                             stdout=log, stderr=subprocess.STDOUT)
        jobs[(name, v)] = (d, p, time.perf_counter())

res = {}
pending = {k for k, (d, p, t) in jobs.items() if p is not None}
wall = {}
while pending:
    for k in list(pending):
        d, p, t = jobs[k]
        if p.poll() is not None:
            wall[k] = time.perf_counter() - t
            pending.discard(k)
    time.sleep(2)

for k, (d, p, t) in jobs.items():
    st = ET.parse(os.path.join(d, "statistics.xml")).getroot()
    veh, tel, trip = st.find("vehicles"), st.find("teleports"), st.find("vehicleTripStatistics")
    per_hour = np.zeros(24, dtype=int)
    with open(os.path.join(d, "stdout.txt"), errors="replace") as f:
        for line in f:
            g = TP.search(line)
            if g:
                per_hour[min(int(float(g.group(1)) // 3600), 23)] += 1
    res[k] = {"exit": None if p is None else p.returncode, "wall": wall.get(k), "inserted": int(veh.get("inserted")),
              "running": int(veh.get("running")), "teleports": int(tel.get("total")), "jam": int(tel.get("jam")),
              "yield": int(tel.get("yield")), "wrong lane": int(tel.get("wrongLane")),
              "duration": float(trip.get("duration")), "loss": float(trip.get("timeLoss")), "wait": float(trip.get("waitingTime")),
              "per_hour": per_hour}

out("full day of BeST, for reference (2026-12-06 outputs): teleports 2,332 on 1.22.0 and 38,041 on 1.28.0; mean trip duration 817.0 s and 881.1 s")
out("")
for name in CUTOUTS:
    out(f"cut-out {name}: SUMO " + " | ".join(VERSIONS))
    r = [res[(name, v)] for v in VERSIONS]
    out("  exit status " + " | ".join(str(x["exit"]) if x["exit"] is not None else "reused" for x in r)
        + "; wall-clock s " + " | ".join("%.0f" % x["wall"] if x["wall"] else "-" for x in r))
    out("  vehicles inserted " + " | ".join(str(x["inserted"]) for x in r) + "; running at the end " + " | ".join(str(x["running"]) for x in r))
    out("  teleports " + " | ".join(str(x["teleports"]) for x in r)
        + "  (jam " + " | ".join(str(x["jam"]) for x in r) + "; yield " + " | ".join(str(x["yield"]) for x in r)
        + "; wrong lane " + " | ".join(str(x["wrong lane"]) for x in r) + ")")
    out("  all finished vehicles: mean duration s " + " | ".join("%.1f" % x["duration"] for x in r)
        + "; mean time loss s " + " | ".join("%.1f" % x["loss"] for x in r) + "; mean waiting s " + " | ".join("%.1f" % x["wait"] for x in r))
    out("  teleports per span of the day (from the warnings): 00 to 16 h " + " | ".join(str(x["per_hour"][:16].sum()) for x in r)
        + "; 16 to 18 h " + " | ".join(str(x["per_hour"][16:18].sum()) for x in r)
        + "; 18 to 23 h " + " | ".join(str(x["per_hour"][18:23].sum()) for x in r))
    out("")
