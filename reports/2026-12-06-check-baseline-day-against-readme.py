"""Baseline day of BeST as shipped on SUMO 1.28.0, against the figures of the BeST README.

Inputs: runs/best-baseline-day/{statistics.xml, tripinfo.xml.gz, time-v.txt, wallclock-*.txt},
        runs/derived/baseline-edge-tables.npz
Run:    .venv-sumo-<version>/bin/python -I reports/2026-12-06-check-baseline-day-against-readme.py
        the same for another run of the same day (used for the comparison day on SUMO 1.22.0):
        ... check-baseline-day-against-readme.py <run folder> <edge tables .npz> <tag for the output file name>
"""
import gzip
import os
import re
import sys
import xml.etree.ElementTree as ET

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from cell_trial_common import Net, Tee, config, derived, path  # noqa: E402
import edge_tables  # noqa: E402

if len(sys.argv) == 4:
    run, tables, tag = path(sys.argv[1]), path(sys.argv[2]), sys.argv[3]
else:
    run, tables, tag = path(config()["paths"]["baseline_run"]), derived("baseline-edge-tables.npz"), ""
out = Tee(__file__, tag)
out("run folder:", os.path.relpath(run, path()))

# figures copied from scenarios/best-scenario/README.md (commit 962052b), table "Characteristics"
README = {"car trips": 2246917, "bus trips": 25724, "mean trip duration s": 817, "mean trip distance km": 7.9,
          "mean speed against the limits": 0.71, "teleports": 2332, "run time h on a 3.4 GHz CPU": 7}

st = ET.parse(os.path.join(run, "statistics.xml")).getroot()
veh, tel, perf = st.find("vehicles"), st.find("teleports"), st.find("performance")
trip = st.find("vehicleTripStatistics")
out("statistics.xml:")
out("  vehicles loaded", veh.get("loaded"), "inserted", veh.get("inserted"), "running at the end", veh.get("running"),
    "waiting for insertion at the end", veh.get("waiting"))
out("  teleports total", tel.get("total"), "(jam", tel.get("jam"), "yield", tel.get("yield"), "wrong lane", tel.get("wrongLane") + ")")
out("  all finished vehicles: count", trip.get("count"), "mean route length m", trip.get("routeLength"),
    "mean duration s", trip.get("duration"), "mean speed m/s", trip.get("speed"),
    "mean waiting s", trip.get("waitingTime"), "mean time loss s", trip.get("timeLoss"),
    "mean depart delay s", trip.get("departDelay"))
out("  wall-clock duration s", perf.get("clockDuration"), "= h", round(float(perf.get("clockDuration")) / 3600, 2),
    "| simulated seconds per wall-clock second", perf.get("realTimeFactor"))

pat = re.compile(rb'<tripinfo id="[^"]*" depart="([^"]*)" .*? departDelay="([^"]*)" arrival="([^"]*)" .*? duration="([^"]*)" routeLength="([^"]*)" waitingTime="([^"]*)" .*? timeLoss="([^"]*)" .*? vType="([^"]*)"')
cars, buses = [], []
with gzip.open(os.path.join(run, "tripinfo.xml.gz"), "rb") as f:
    for line in f:
        m = pat.search(line)
        if m:
            row = (float(m.group(1)), float(m.group(2)), float(m.group(4)), float(m.group(5)), float(m.group(6)), float(m.group(7)))
            (buses if m.group(8) == b"bus" else cars).append(row)
cars, buses = np.array(cars), np.array(buses)
out("")
out("tripinfo.xml.gz (trips finished within the day):")
out("  car trips", len(cars), "bus trips", len(buses))
out("  car trips: mean duration s %.1f | mean distance km %.3f | door-to-door speed km/h %.1f"
    % (cars[:, 2].mean(), cars[:, 3].mean() / 1000, cars[:, 3].sum() / cars[:, 2].sum() * 3.6))
out("  car trips: mean waiting s %.1f | mean time loss s %.1f | share of trip time that is time loss %.3f | mean depart delay s %.1f"
    % (cars[:, 4].mean(), cars[:, 5].mean(), cars[:, 5].sum() / cars[:, 2].sum(), cars[:, 1].mean()))

net = Net()
intervals, ed = edge_tables.load(tables)
dist = ed["distance"].astype(np.float64).sum()
limit = (ed["sampledSeconds"].astype(np.float64) * net.speed[:, None]).sum()
out("")
out("edge output, whole day, edges that cars may use: distance driven / distance the same vehicle seconds give at the limit = %.3f" % (dist / limit))
out("  (the README does not say how its 0,71 was computed; this is one way to compute a speed against the limits)")

out("")
out("comparison | README | this run")
ours = {"car trips": len(cars), "bus trips": len(buses), "mean trip duration s": round(float(cars[:, 2].mean()), 1),
        "mean trip distance km": round(float(cars[:, 3].mean()) / 1000, 2),
        "mean speed against the limits": round(dist / limit, 3), "teleports": int(tel.get("total")),
        "run time h on a 3.4 GHz CPU": round(float(perf.get("clockDuration")) / 3600, 2)}
for k, v in README.items():
    o = ours[k]
    out(f"  {k} | {v} | {o} | difference {(o - v) / v * 100:+.1f}%")

# teleports per hour of the day, from the warnings in the log
kinds = ("jam", "yield", "wrong lane", "collision")
per_hour = np.zeros((24, len(kinds)), dtype=int)
tp = re.compile(r"Teleporting vehicle '[^']*'; (waited too long \((jam|yield|wrong lane)\)|(?:junction )?collision).*?time=([0-9]+(?:\.[0-9]+)?)")
with open(os.path.join(run, "stdout.txt"), errors="replace") as f:
    for line in f:
        m = tp.search(line)
        if m:
            per_hour[min(int(float(m.group(3)) // 3600), 23), kinds.index(m.group(2) or "collision")] += 1
out("")
out("teleports per hour of the day (from the warnings in stdout.txt): hour | " + " | ".join(kinds) + " | all")
for h in range(24):
    out("  %02d | " % h + " | ".join(str(v) for v in per_hour[h]) + " | %d" % per_hour[h].sum())
out("  day | " + " | ".join(str(v) for v in per_hour.sum(0)) + " | %d" % per_hour.sum())
out("")
for name in ("wallclock-start.txt", "wallclock-end.txt"):
    p = os.path.join(run, name)
    if os.path.exists(p):
        out(name, open(p).read().strip())
p = os.path.join(run, "time-v.txt")
if os.path.exists(p):
    for line in open(p):
        if "Maximum resident" in line or "Elapsed (wall clock)" in line:
            out("time -v:", line.strip())
