"""Third check of the brief's Section 6: at which demand factor is the cell jammed?

The cut scenario is run with SUMO's option --scale at the factors of [demand_check] of the scenario
file, several seeds each. No level is named "a jam" here: the table gives the curve.
Limit: the factor scales the cut's own demand. Cars enter at the cut's border at the times of the
full run, so a jam upstream of the cut, which would hold them back in a scaled full city, is absent.
Run:  .venv-sumo-<version>/bin/python -I reports/2026-12-06-check-demand-factor.py <scenario.toml> [--reuse-runs]
"""
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from cell_trial_common import Tee, path  # noqa: E402
import edge_tables  # noqa: E402
from cell_model import CellModel  # noqa: E402

scn_file = os.path.abspath(sys.argv[1])
reuse = "--reuse-runs" in sys.argv
m = CellModel(scn_file)
scn = m.scn
dc = scn["demand_check"]
out = Tee(os.path.join(HERE, os.path.basename(__file__).replace(".py", scn["paths"].get("output_tag", "") + ".py")))
runs = os.path.join(path(scn["paths"]["runs"]), "demand-factor")
PY = sys.executable                           # the environment this script is run in decides the SUMO version
pk0, pk1 = scn["window"]["peak_begin_s"], scn["window"]["peak_end_s"]
F = edge_tables.FIELDS
ins = np.flatnonzero(m.inside)


def one(job):
    scale, seed = job
    d = os.path.join(runs, f"factor{scale}-seed{seed}")
    if not (reuse and os.path.exists(os.path.join(d, "cell.json"))):
        r = subprocess.run([PY, "-I", path("tools", "cell_closed_loop.py"), scn_file, "--out", d, "--backend", "libsumo",
                            "--share", "0", "--seed", str(seed), "--scale", str(scale)], capture_output=True, text=True)
        if r.returncode:
            return job, {"error": r.stderr[-300:]}
        iv, data = edge_tables.read_edge_data(os.path.join(d, "edgedata.xml"), m.index, m.n)
        k = (iv[:, 0] >= pk0) & (iv[:, 1] <= pk1)
        x = {f: float(data[F.index(f)][ins][:, k].astype(float).sum()) for f in F}
        x["limit_m"] = float((data[0][ins][:, k].astype(float).sum(axis=1) * m.speed[ins]).sum())
        st = ET.parse(os.path.join(d, "statistics.xml")).getroot()
        x["waiting_for_insertion_at_end"] = int(st.find("vehicles").get("waiting"))
        x["depart_delay_s"] = float(st.find("vehicleTripStatistics").get("departDelay"))
        json.dump(x, open(os.path.join(d, "cell.json"), "w"))
        for f in ("vehroute.xml", "tripinfo.xml", "edgedata.xml"):
            os.remove(os.path.join(d, f))
    s = json.load(open(os.path.join(d, "summary.json")))
    s.update(json.load(open(os.path.join(d, "cell.json"))))
    return job, s


jobs = [(f, s) for f in dc["demand_factors"] for s in dc["seeds"]]
with ThreadPoolExecutor(max_workers=dc.get("parallel_runs", 6)) as ex:
    res = dict(ex.map(one, jobs))
for j, s in res.items():
    if "error" in s:
        out("FAILED", j, s["error"])


def cell(vals, fmt="%.2f"):
    return (fmt + " [" + fmt + ", " + fmt + "]") % (np.mean(vals), min(vals), max(vals))


out(f"inside the cell during the peak ({pk0} to {pk1} s); mean over seeds {dc['seeds']} with the lowest and highest seed in brackets")
out("demand factor | vehicles inserted | vehicle hours in the cell | speed against the limit | share of time lost | share of time waiting"
    " | askers: s to the cell's edge | askers: s to the place just outside | askers not at the edge by the end | teleports in the run | waiting for insertion at the end | mean departure delay s")
out("(an asker that has not reached the edge by the end of the run counts with the time spent until then)")
for f in dc["demand_factors"]:
    r = [res[(f, s)] for s in dc["seeds"] if "error" not in res[(f, s)]]
    if not r:
        continue
    out(f"{f} | {cell([x['vehicles_inserted'] for x in r], '%.0f')} | {cell([x['sampledSeconds'] / 3600 for x in r], '%.0f')}"
        f" | {cell([x['distance'] / x['limit_m'] for x in r])} | {cell([x['timeLoss'] / x['sampledSeconds'] for x in r])}"
        f" | {cell([x['waitingTime'] / x['sampledSeconds'] for x in r])} | {cell([x['to_edge_s_all'][0] for x in r], '%.0f')}"
        f" | {cell([x['to_target_s_all'][0] for x in r], '%.0f')} | {cell([x['askers_not_at_edge_by_end'] for x in r], '%.0f')} | {cell([x['teleports'] for x in r], '%.0f')}"
        f" | {cell([x['waiting_for_insertion_at_end'] for x in r], '%.0f')} | {cell([x['depart_delay_s'] for x in r], '%.0f')}")
