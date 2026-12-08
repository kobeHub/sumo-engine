"""Second check of the brief's Section 6: does the travel time to the edge rise when askers are sent
to the way that was best at request time?

Each run is the cut scenario under libsumo with a query of every edge at every step
(tools/cell_closed_loop.py). A share of the askers, drawn by a hash of (seed, id), gets at departure
the way that is fastest in the state of request time (departure minus the answer delay):
  A. same edge road, way inside the cell        B. same place just outside, any edge road
Shares, answer delays, seeds and the cases (demand factor, asker multiplier) come from [follower_check]
of the scenario file. The asker multiplier adds copies of the askers; it is a parameter of this check.
A last block repeats the scenario as built with every asker following, for other pictures of the state
(STATE_VARIANTS below): the first check found that the picture decides whether a route from the state is good.
Run:  .venv-sumo-<version>/bin/python -I reports/2026-12-06-check-follower-share.py <scenario.toml> [--reuse-runs]
"""
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from cell_trial_common import Tee, path  # noqa: E402
from cell_model import CellModel  # noqa: E402

scn_file = os.path.abspath(sys.argv[1])
reuse = "--reuse-runs" in sys.argv
m = CellModel(scn_file)
scn = m.scn
fc = scn["follower_check"]
out = Tee(os.path.join(HERE, os.path.basename(__file__).replace(".py", scn["paths"].get("output_tag", "") + ".py")))
runs = os.path.join(path(scn["paths"]["runs"]), "follower-share")
PY = sys.executable                           # the environment this script is run in decides the SUMO version


def folder(job):
    scale, askers, target, delay, share, seed = job
    scale, mult = scale
    return os.path.join(runs, f"factor{scale}-askers-x{mult}-{askers}-{target}-delay{delay}-share{share}-seed{seed}")


def one(job):
    scale, askers, target, delay, share, seed = job
    scale, mult = scale
    d = folder(job)
    if not (reuse and os.path.exists(os.path.join(d, "summary.json"))):
        r = subprocess.run([PY, "-I", path("tools", "cell_closed_loop.py"), scn_file, "--out", d, "--backend", "libsumo",
                            "--share", str(share), "--target", target, "--delay", str(delay), "--askers", askers,
                            "--seed", str(seed), "--scale", str(scale), "--asker-multiplier", str(mult)], capture_output=True, text=True)
        if r.returncode:
            return job, {"error": r.stderr[-300:]}
    s = json.load(open(os.path.join(d, "summary.json")))
    for f in ("vehroute.xml", "tripinfo.xml", "edgedata.xml"):        # keep the summaries, drop the bulk
        p = os.path.join(d, f)
        if os.path.exists(p) and not fc.get("keep_outputs", False):
            os.remove(p)
    return job, s


jobs = []
CASES = [(f, k) for f, k in fc["cases_demand_factor_and_asker_multiplier"]]
for scale in CASES:
    for askers in fc["askers"]:
        for seed in fc["seeds"]:
            jobs.append((scale, askers, "edge-road", 0, 0.0, seed))       # the run without followers, shared by all rows
            for target in ("edge-road", "just-outside"):
                for delay in fc["answer_delays_s"]:
                    for share in fc["shares"]:
                        if share > 0:
                            jobs.append((scale, askers, target, delay, share, seed))
with ThreadPoolExecutor(max_workers=fc.get("parallel_runs", 6)) as ex:
    res = dict(ex.map(one, jobs))
bad = [j for j, s in res.items() if "error" in s]
for j in bad:
    out("FAILED", j, res[j]["error"])
out(f"runs: {len(jobs)} ({len(bad)} failed) | {len(fc['seeds'])} seeds {fc['seeds']} | follower shares {fc['shares']} | answer delays {fc['answer_delays_s']} s")
out("times are means over the askers of the peak, then mean over the seeds, with the lowest and highest seed in brackets;")
out("an asker that has not reached the edge (or the place just outside) by the end of the run counts with the time spent until then;")
out("a difference is against the run of the same seed without followers: mean over the seeds +- its standard error")
out("(standard deviation over the seeds / square root of their number). A difference within two standard errors of zero is not told from noise here.")


def cell(vals):
    v = [x for x in vals if x is not None]
    return "-" if not v else f"{np.mean(v):.1f} [{min(v):.1f}, {max(v):.1f}]"


def plus_minus(vals):
    v = [x for x in vals if x is not None]
    if len(v) < 2:
        return "-"
    return f"{np.mean(v):+.1f} +- {np.std(v, ddof=1) / np.sqrt(len(v)):.1f}"


for scale in CASES:
    for askers in fc["askers"]:
        base = {seed: res[(scale, askers, "edge-road", 0, 0.0, seed)] for seed in fc["seeds"]}
        if any("error" in b for b in base.values()):
            continue
        b0 = next(iter(base.values()))
        out("")
        out(f"=== demand factor {scale[0]}, askers multiplied by {scale[1]}{' (the scenario as built)' if scale[1] == 1 else ' (a parameter of this check, not demand of the scenario)'};"
            f" askers: {'every car trip that starts inside the cell' if askers == 'cell' else 'car trips that start inside a small-cell footprint'}"
            f" ({b0['askers_in_window']} in the peak; {b0['vehicles_inserted']} vehicles in the run)")
        if b0["askers_in_window"] == 0:
            out("   no asker in this group: nothing to compare")
            continue
        out(f"   without followers: time to the cell's edge {cell([b['to_edge_s_all'][0] for b in base.values()])} s,"
            f" to the place just outside {cell([b['to_target_s_all'][0] for b in base.values()])} s, teleports {cell([b['teleports'] for b in base.values()])},"
            f" askers not at the edge by the end {cell([b['askers_not_at_edge_by_end'] for b in base.values()])}")
        for target, key, label in (("edge-road", "to_edge_s", "A. same edge road, way inside the cell: time to the cell's edge"),
                                   ("just-outside", "to_target_s", "B. same place just outside, any edge road: time to that place")):
            for delay in fc["answer_delays_s"]:
                out(f"   {label}; answer delay {delay} s")
                out("     share of followers | routes changed | all askers s | difference s | followers s | difference of the same askers s | other askers s | teleports | askers not there by the end")
                for share in fc["shares"]:
                    if share == 0:
                        continue
                    rows = {seed: res[(scale, askers, target, delay, share, seed)] for seed in fc["seeds"]}
                    if any("error" in r for r in rows.values()):
                        continue
                    # the same askers without following: read from the askers file of the run without followers
                    same = []
                    for seed, r in rows.items():
                        d0 = os.path.join(folder((scale, askers, "edge-road", 0, 0.0, seed)), "askers.json")
                        d1 = os.path.join(folder((scale, askers, target, delay, share, seed)), "askers.json")
                        a0 = {x["id"]: x[key] for x in json.load(open(d0))}
                        a1 = [(x["id"], x[key]) for x in json.load(open(d1)) if x["follower"]]
                        diff = [v - a0[i] for i, v in a1 if v is not None and a0.get(i) is not None]
                        same.append(float(np.mean(diff)) if diff else None)
                    out(f"     {share} | {cell([r['routes_changed'] for r in rows.values()])} | {cell([r[key + '_all'][0] for r in rows.values()])}"
                        f" | {plus_minus([r[key + '_all'][0] - base[s][key + '_all'][0] for s, r in rows.items()])}"
                        f" | {cell([r[key + '_followers'][0] for r in rows.values()])} | {plus_minus(same)}"
                        f" | {cell([r[key + '_others'][0] for r in rows.values()])} | {cell([r['teleports'] for r in rows.values()])}"
                        f" | {cell([r['askers_not_at_edge_by_end' if target == 'edge-road' else 'askers_not_at_target_by_end'] for r in rows.values()])}")


# ------------------------------------------------------------------ other pictures of the state
# (how the mean speed of an edge is taken, window in seconds); the rows above use ("step-mean", [loop] state_window_s)
STATE_VARIANTS = [("speed-limit", 0), ("step-mean", 180), ("vehicle-weighted", 90), ("vehicle-weighted", 180), ("vehicle-weighted", 600), ("vehicle-weighted", 1800)]


def variant_folder(factor, v, target, share, seed):
    return os.path.join(runs, f"state-{v[0]}-{v[1]}s-factor{factor}-askers-x1-cell-{target}-delay0-share{share}-seed{seed}")


def variant_run(job):
    factor, v, target, share, seed = job
    d = variant_folder(*job)
    if not (reuse and os.path.exists(os.path.join(d, "summary.json"))):
        r = subprocess.run([PY, "-I", path("tools", "cell_closed_loop.py"), scn_file, "--out", d, "--backend", "libsumo",
                            "--share", str(share), "--target", target, "--delay", "0", "--askers", "cell", "--seed", str(seed),
                            "--scale", str(factor), "--state", v[0], "--state-window-s", str(v[1] or scn["loop"]["state_window_s"])],
                           capture_output=True, text=True)
        if r.returncode:
            return job, {"error": r.stderr[-300:]}
    s = json.load(open(os.path.join(d, "summary.json")))
    for f in ("vehroute.xml", "tripinfo.xml", "edgedata.xml"):
        p = os.path.join(d, f)
        if os.path.exists(p) and not fc.get("keep_outputs", False):
            os.remove(p)
    return job, s


DEFAULT = ("step-mean", int(scn["loop"]["state_window_s"]))
FACTORS = fc.get("state_check_demand_factors", [1.0])
vjobs = []
for factor in FACTORS:
    for seed in fc["seeds"]:
        vjobs.append((factor, DEFAULT, "edge-road", 0.0, seed))               # without followers
        for v in [DEFAULT] + STATE_VARIANTS:
            for target in ("edge-road", "just-outside"):
                vjobs.append((factor, v, target, 1.0, seed))
with ThreadPoolExecutor(max_workers=fc.get("parallel_runs", 6)) as ex:
    vres = dict(ex.map(variant_run, vjobs))
for factor in FACTORS:
    base = {seed: vres[(factor, DEFAULT, "edge-road", 0.0, seed)] for seed in fc["seeds"]}
    out("")
    out(f"=== other pictures of the state: demand factor {factor}, askers as built, every asker of the cell follows, answer delay 0 s;")
    out("    difference against the run of the same seed without followers, mean over the seeds +- standard error")
    if any("error" in b for b in base.values()):
        out("FAILED: the runs without followers")
        continue
    out(f"    without followers: time to the cell's edge {cell([b['to_edge_s_all'][0] for b in base.values()])} s, to the place just outside {cell([b['to_target_s_all'][0] for b in base.values()])} s,"
        f" teleports {cell([b['teleports'] for b in base.values()])}, askers not at the edge by the end {cell([b['askers_not_at_edge_by_end'] for b in base.values()])}")
    out("    how the mean speed of an edge is taken | window s | A. time to the cell's edge: all askers s | difference s | routes changed | B. time to the place just outside: all askers s | difference s | routes changed | teleports (A, B)")
    for v in [DEFAULT] + STATE_VARIANTS:
        A = {seed: vres[(factor, v, "edge-road", 1.0, seed)] for seed in fc["seeds"]}
        Bt = {seed: vres[(factor, v, "just-outside", 1.0, seed)] for seed in fc["seeds"]}
        if any("error" in r for r in list(A.values()) + list(Bt.values())):
            out("FAILED", v)
            continue
        out(f"    {'the speed limits, no state (control)' if v[0] == 'speed-limit' else v[0]} | {v[1] or '-'} | {cell([r['to_edge_s_all'][0] for r in A.values()])}"
            f" | {plus_minus([r['to_edge_s_all'][0] - base[s]['to_edge_s_all'][0] for s, r in A.items()])}"
            f" | {cell([r['routes_changed'] for r in A.values()])} | {cell([r['to_target_s_all'][0] for r in Bt.values()])}"
            f" | {plus_minus([r['to_target_s_all'][0] - base[s]['to_target_s_all'][0] for s, r in Bt.items()])} | {cell([r['routes_changed'] for r in Bt.values()])}"
            f" | {cell([r['teleports'] for r in A.values()])}, {cell([r['teleports'] for r in Bt.values()])}")
