"""Shortened test of the SUMO version: BeST as shipped from 14:00 to 20:00, starting with an empty network,
on SUMO 1.22.0, 1.28.0 and 1.29.0 with the shipped settings and seed.

Why: on the full day SUMO 1.28.0 breaks down from 16:00 on and SUMO 1.22.0 does not
(2026-12-06-check-sumo-version-comparison-output.txt). A full day takes 4.5 h; this window takes about 2 h.
The test is only valid if it shows the same gap between 1.22.0 and 1.28.0 as the full day does; the output prints
the full-day teleports per hour of both beside the window's. The first hour (14:00) is warm-up.

Inputs: configs/best-baseline-day/afternoon-window.sumocfg; runs/best-baseline-day*/stdout.txt for the reference
Output: runs/best-afternoon-window/sumo-<version>/{stdout.txt, statistics.xml, summary.xml.gz}
Run:    .venv-sumo-<version>/bin/python -I reports/2026-12-07-check-sumo-versions-on-afternoon-window.py [--reuse-runs]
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
CUTOUTS = ("afternoon-window",)
reuse = "--reuse-runs" in sys.argv
TP = re.compile(r"Teleporting vehicle '[^']*'; .*?time=([0-9]+(?:\.[0-9]+)?)")

jobs = {}
for name in CUTOUTS:
    for v in VERSIONS:
        d = path("runs", "best-afternoon-window", f"sumo-{v}")
        os.makedirs(d, exist_ok=True)
        if reuse and os.path.exists(os.path.join(d, "statistics.xml")):
            jobs[(name, v)] = (d, None, None)
            continue
        log = open(os.path.join(d, "stdout.txt"), "w")
        p = subprocess.Popen([path(f".venv-sumo-{v}", "bin", "sumo"), "-c", path("configs", "best-baseline-day", name + ".sumocfg"),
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


def full_day(run):
    c = np.zeros(24, dtype=int)
    p = path("runs", run, "stdout.txt")
    if not os.path.exists(p):
        return None
    with open(p, errors="replace") as f:
        for line in f:
            g = TP.search(line)
            if g:
                c[min(int(float(g.group(1)) // 3600), 23)] += 1
    return c


ref = {"1.22.0": full_day("best-baseline-day-sumo-1.22.0"), "1.28.0": full_day("best-baseline-day"), "1.29.0": full_day("best-baseline-day-sumo-1.29.0")}
name = CUTOUTS[0]
r = [res[(name, v)] for v in VERSIONS]
out("BeST from 14:00 to 20:00, empty network at 14:00: SUMO " + " | ".join(VERSIONS))
out("  exit status " + " | ".join(str(x["exit"]) if x["exit"] is not None else "reused" for x in r)
    + "; wall-clock s " + " | ".join("%.0f" % x["wall"] if x["wall"] else "-" for x in r))
out("  vehicles inserted " + " | ".join(str(x["inserted"]) for x in r) + "; running at the end " + " | ".join(str(x["running"]) for x in r))
out("  teleports " + " | ".join(str(x["teleports"]) for x in r)
    + "  (jam " + " | ".join(str(x["jam"]) for x in r) + "; yield " + " | ".join(str(x["yield"]) for x in r)
    + "; wrong lane " + " | ".join(str(x["wrong lane"]) for x in r) + ")")
out("  all finished vehicles: mean duration s " + " | ".join("%.1f" % x["duration"] for x in r)
    + "; mean time loss s " + " | ".join("%.1f" % x["loss"] for x in r) + "; mean waiting s " + " | ".join("%.1f" % x["wait"] for x in r))
out("")
out("teleports per hour: this window on " + " | ".join(VERSIONS) + " || the full day on " + " | ".join(VERSIONS) + " (the 1.29.0 day may still be running: hours it has not ended are not final)")
for h in range(14, 20):
    out(f"  {h:02d}:00  " + " | ".join("%5d" % x["per_hour"][h] for x in r) + " || "
        + " | ".join(("%5d" % ref[v][h]) if ref[v] is not None else "    -" for v in VERSIONS))
