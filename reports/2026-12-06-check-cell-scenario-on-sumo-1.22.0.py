"""The cut scenario (built with the tools of SUMO 1.28.0) run once with the sumo binary of SUMO 1.22.0,
the release the BeST README names, beside the plain run on 1.28.0 of check-cell-scenario.

Question: does the cell behave the same under the release BeST was calibrated with?
Inputs: scenarios/best-congested-cell/ (through configs/congested-cell-scenario.toml),
        runs/best-congested-cell/plain-run-1/ (the 1.28.0 run of check-cell-scenario)
Output: runs/best-congested-cell/plain-run-sumo-1.22.0/ and the output file beside this script
Both runs are read the same way: speed from the 'speed' field of the edge output (1.22.0 writes no 'distance'),
time to the edge from the exit times of the route output.
Run:    .venv-sumo-<version>/bin/python -I reports/2026-12-06-check-cell-scenario-on-sumo-1.22.0.py [scenario toml]
"""
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from cell_trial_common import Tee, path  # noqa: E402
from cell_model import CellModel  # noqa: E402
import edge_tables  # noqa: E402

scn_file = sys.argv[1] if len(sys.argv) > 1 else path("configs", "congested-cell-scenario.toml")
m = CellModel(scn_file)
scn = m.scn
out = Tee(__file__, scn["paths"].get("output_tag", ""))
runs = path(scn["paths"]["runs"])
pk0, pk1 = scn["window"]["peak_begin_s"], scn["window"]["peak_end_s"]
SUMO_OLD = path(".venv-sumo-1.22.0", "bin", "sumo")
out("scenario:", os.path.relpath(m.dir, path()), "| peak", pk0, "to", pk1, "s")
out("binary of the second run:", subprocess.run([SUMO_OLD, "--version"], capture_output=True, text=True).stdout.splitlines()[0])

d_new = os.path.join(runs, "plain-run-1")
d_old = os.path.join(runs, "plain-run-sumo-1.22.0")
os.makedirs(d_old, exist_ok=True)
r = subprocess.run([SUMO_OLD, "-c", os.path.join(m.dir, "cell.sumocfg"), "--output-prefix", os.path.relpath(d_old, m.dir) + os.sep],
                   capture_output=True, text=True)
open(os.path.join(d_old, "console.log"), "w").write(r.stdout + r.stderr)
out("exit status of the run on 1.22.0:", r.returncode)
notes = sorted(set(re.sub(r"'[^']*'", "'...'", x)[:150] for x in (r.stdout + r.stderr).splitlines()
                   if x.startswith(("Warning", "Error")) and "Teleporting" not in x))
out("warnings and errors of that run other than teleports, by kind:", len(notes))
for x in notes[:8]:
    out("   ", x)
if r.returncode != 0:
    sys.exit(0)

FIELDS = ["sampledSeconds", "timeLoss", "waitingTime", "speed", "entered"]
VEH = re.compile(r'<vehicle id="([^"]*)" type="[^"]*" depart="([^"]*)"')
ROUTE = re.compile(r'<route edges="([^"]*)"(?: exitTimes="([^"]*)")?')
cars = set(t[0] for t in m.car_trips())
ins = np.flatnonzero(m.inside)


def read(d):
    st = ET.parse(os.path.join(d, "statistics.xml")).getroot()
    veh, tel, trip = st.find("vehicles"), st.find("teleports"), st.find("vehicleTripStatistics")
    iv, data = edge_tables.read_edge_data(os.path.join(d, "edgedata.xml"), m.index, m.n, FIELDS)
    ed = {name: data[k] for k, name in enumerate(FIELDS)}
    k = np.flatnonzero((iv[:, 0] >= pk0) & (iv[:, 1] <= pk1))
    sec = ed["sampledSeconds"][ins][:, k].astype(float)
    to_edge, head = {}, None
    with open(os.path.join(d, "vehroute.xml"), encoding="utf-8") as f:
        for line in f:
            g = VEH.search(line)
            if g:
                head = (g.group(1), float(g.group(2)))
                continue
            g = ROUTE.search(line)
            if g and head and head[0] in cars and pk0 <= head[1] < pk1 and g.group(2):
                edges, exits = g.group(1).split(), g.group(2).split()
                e = [m.index[x] for x in edges if x in m.index]
                if len(e) == len(edges):
                    last_inside, _ = m.way_out(e, scn["loop"]["just_outside_m"])
                    if last_inside is not None and float(exits[last_inside]) >= 0:
                        to_edge[head[0]] = float(exits[last_inside]) - head[1]
            if g:
                head = None
    return {"inserted": int(veh.get("inserted")), "running": int(veh.get("running")), "waiting": int(veh.get("waiting")),
            "teleports": int(tel.get("total")), "duration": float(trip.get("duration")), "time loss": float(trip.get("timeLoss")),
            "veh_h": sec.sum() / 3600, "lost": ed["timeLoss"][ins][:, k].astype(float).sum() / sec.sum(),
            "wait": ed["waitingTime"][ins][:, k].astype(float).sum() / sec.sum(),
            "speed": (ed["speed"][ins][:, k].astype(float) * sec).sum() / (sec.sum(axis=1) * m.speed[ins]).sum(),
            "entered": ed["entered"][ins][:, k].astype(float).sum(), "sec_edge": sec.sum(axis=1),
            "loss_edge": ed["timeLoss"][ins][:, k].astype(float).sum(axis=1), "to_edge": to_edge}


a, b = read(d_new), read(d_old)
out("")
out("the same cut, same seed: SUMO 1.28.0 | SUMO 1.22.0")
out(f"  vehicles inserted {a['inserted']} | {b['inserted']}; running at the end {a['running']} | {b['running']}; waiting to enter at the end {a['waiting']} | {b['waiting']}")
out(f"  teleports in the run {a['teleports']} | {b['teleports']}")
out(f"  all finished vehicles: mean duration s {a['duration']:.1f} | {b['duration']:.1f}; mean time loss s {a['time loss']:.1f} | {b['time loss']:.1f}")
out("  inside the cell, peak hour:")
out(f"    vehicle hours {a['veh_h']:.1f} | {b['veh_h']:.1f}")
out(f"    speed against the limit (from the 'speed' field) {a['speed']:.3f} | {b['speed']:.3f}")
out(f"    share of vehicle time lost {a['lost']:.3f} | {b['lost']:.3f}; share waiting {a['wait']:.3f} | {b['wait']:.3f}")
out(f"    vehicles entering roads {a['entered']:.0f} | {b['entered']:.0f}")
out(f"    road by road ({len(ins)} roads): correlation of vehicle seconds {np.corrcoef(a['sec_edge'], b['sec_edge'])[0, 1]:.3f}, of time lost {np.corrcoef(a['loss_edge'], b['loss_edge'])[0, 1]:.3f}")
ta, tb = a["to_edge"], b["to_edge"]
both = sorted(set(ta) & set(tb))
xa, xb = np.array([ta[v] for v in both]), np.array([tb[v] for v in both])
out("  askers (car trips that start inside the cell in the peak and leave it), time from departure to the cell's edge:")
out(f"    askers {len(ta)} | {len(tb)}; in both runs {len(both)}")
out(f"    mean s {np.mean(list(ta.values())):.1f} | {np.mean(list(tb.values())):.1f}; median s {np.median(list(ta.values())):.1f} | {np.median(list(tb.values())):.1f}")
out(f"    per asker, 1.22.0 minus 1.28.0: mean {np.mean(xb - xa):+.1f} s, mean absolute {np.mean(np.abs(xb - xa)):.1f} s, correlation {np.corrcoef(xa, xb)[0, 1]:.3f}")
