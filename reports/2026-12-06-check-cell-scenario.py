"""The cut scenario of the congested cell: does it run, does it repeat, is the cell in the cut as
congested as in the full run, is it fast enough with a query each step, are the street names there.

Run:  .venv-sumo-<version>/bin/python -I reports/2026-12-06-check-cell-scenario.py <scenario.toml> [--reuse-runs]
      (the SUMO version is the one of that environment; with another version than 1.28.0 also set
      CELL_TRIAL_CONFIG to the trial settings of that version, so the full day compared is the right one)
Writes its runs under [paths] runs of the scenario file and its output beside this script.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from collections import Counter

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from cell_trial_common import Net, Tee, derived, path  # noqa: E402
import edge_tables  # noqa: E402
from cell_model import CellModel, closure_candidates, write_closure  # noqa: E402

scn_file = os.path.abspath(sys.argv[1])
reuse = "--reuse-runs" in sys.argv
m = CellModel(scn_file)
scn = m.scn
tag = scn["paths"].get("output_tag", "")
out = Tee(os.path.join(HERE, os.path.basename(__file__).replace(".py", tag + ".py")))
runs = path(scn["paths"]["runs"])
os.makedirs(runs, exist_ok=True)
PY = sys.executable                           # the environment this script is run in decides the SUMO version
SUMO = os.path.join(sys.prefix, "bin", "sumo")
begin, end = scn["window"]["begin_s"], scn["window"]["end_s"]
pk0, pk1 = scn["window"]["peak_begin_s"], scn["window"]["peak_end_s"]
info = json.load(open(os.path.join(m.dir, "build-info.json")))

out("scenario:", os.path.relpath(m.dir, path()), "| built from", os.path.relpath(scn_file, path()))
out("SUMO:", subprocess.run([SUMO, "--version"], capture_output=True, text=True).stdout.splitlines()[0])
out(f"cell: centre net x,y {m.centre[0]:.1f},{m.centre[1]:.1f}, radius {m.radius:.0f} m | cut radius {info['cut_radius_m']:.0f} m"
    f" | window {begin} to {end} s | peak {pk0} to {pk1} s")
out(f"cut network: {m.n} car edges, {int(m.inside.sum())} inside the cell (point at half length), {info['detectors']} lane-area detectors")

# ------------------------------------------------------------------ street names
named = np.array([bool(x) for x in m.names])
out("")
out("street names in the cut network (attribute 'name' of the edge, from OpenStreetMap by way id):")
out(f"  all cut edges: {named.mean():.3f} of edges, {m.length[named].sum() / m.length.sum():.3f} of length")
out(f"  edges inside the cell: {named[m.inside].mean():.3f} of edges, {m.length[named & m.inside].sum() / m.length[m.inside].sum():.3f} of length")
kinds = Counter(m.types[i] for i in np.flatnonzero(~named & m.inside))
out("  edges inside the cell without a name, by road type of the network:", dict(kinds.most_common(6)))

# ------------------------------------------------------------------ two runs, one seed
def plain_run(name, extra=(), warnings=False):
    d = os.path.join(runs, name)
    os.makedirs(d, exist_ok=True)
    if reuse and os.path.exists(os.path.join(d, "statistics.xml")):
        return d, json.load(open(os.path.join(d, "wall.json")))["wall_s"], 0
    t = time.perf_counter()
    r = subprocess.run([SUMO, "-c", os.path.join(m.dir, "cell.sumocfg"), "--output-prefix", os.path.relpath(d, m.dir) + os.sep,
                        "--no-warnings", "false" if warnings else "true", *extra], capture_output=True, text=True)
    wall = time.perf_counter() - t
    open(os.path.join(d, "console.log"), "w").write(r.stdout + r.stderr)
    json.dump({"wall_s": wall, "exit": r.returncode}, open(os.path.join(d, "wall.json"), "w"))
    return d, wall, r.returncode


def digest(file):
    """sha256 of an output file without its header comment (which holds the date and the command line)."""
    data = open(file, "rb").read()
    data = re.sub(rb"<!--.*?-->", b"", data, count=1, flags=re.S)
    if file.endswith("statistics.xml"):
        data = re.sub(rb"<performance [^>]*/>", b"", data)
    return hashlib.sha256(data).hexdigest()


d1, w1, rc1 = plain_run("plain-run-1")
d2, w2, rc2 = plain_run("plain-run-2")
st = ET.parse(os.path.join(d1, "statistics.xml")).getroot()
veh, tel = st.find("vehicles"), st.find("teleports")
out("")
out("the cut runs (plain sumo, no TraCI):")
out(f"  exit status {rc1} and {rc2}; wall-clock {w1:.1f} s and {w2:.1f} s for {end - begin} simulated s"
    f" -> {(end - begin) / w1:.0f} and {(end - begin) / w2:.0f} simulated s per wall-clock s")
out(f"  vehicles loaded {veh.get('loaded')}, inserted {veh.get('inserted')}, running at the end {veh.get('running')}, waiting for insertion at the end {veh.get('waiting')};"
    f" teleports {tel.get('total')} (jam {tel.get('jam')}, yield {tel.get('yield')}, wrong lane {tel.get('wrongLane')})")
out("two runs with one seed, sha256 of each output without its header comment:")
same = True
for f in ("tripinfo.xml", "vehroute.xml", "edgedata.xml", "statistics.xml"):
    a, b = digest(os.path.join(d1, f)), digest(os.path.join(d2, f))
    same &= a == b
    out(f"  {f}: {a[:16]} | {b[:16]} | {'identical' if a == b else 'DIFFERENT'}")
out("  all four identical:", same)
# where the cut teleports, against the full run on the same roads (a third run of the same seed, with warnings logged)
d3, _, _ = plain_run("teleport-log-run", warnings=True)
tp = re.compile(r"Teleporting vehicle '[^']*'; .*?lane='([^']*)'.*?time=([0-9]+(?:\.[0-9]+)?)")
cut_tel = Counter()
for line in open(os.path.join(d3, "console.log"), errors="replace"):
    g = tp.search(line)
    if g:
        i = m.index.get(g.group(1).rsplit("_", 1)[0])
        where = "in a junction or on a road closed to cars" if i is None else ("inside the cell" if m.inside[i] else "in the strip around the cell")
        cut_tel[(int(float(g.group(2)) // 3600), where)] += 1
full_net = Net()
full_tel = np.load(derived("baseline-teleports.npz"))["counts"]
out("  teleports per hour of the day, cut (from its log) | full run on the roads of the cut:")
for h in sorted(set(range(begin // 3600, (end - 1) // 3600 + 1))):
    row = []
    for where, sel in (("inside the cell", m.inside), ("in the strip around the cell", ~m.inside)):
        fi = [full_net.index[m.ids[i]] for i in np.flatnonzero(sel) if m.ids[i] in full_net.index]
        row.append(f"{where}: {cut_tel[(h, where)]} | {int(full_tel[fi, h].sum())}")
    out(f"    {h:02d}:00  " + "; ".join(row) + f"; in a junction or on a road closed to cars (cut only): {cut_tel[(h, 'in a junction or on a road closed to cars')]}")
out(f"    (the cut runs from {begin} to {end} s, so its first and last hour are not whole)")
stray = [f for f in os.listdir(m.dir) + os.listdir(d1) if f.upper().startswith("NUL")]
out("  detector output files written (expected none, the detectors are read over TraCI):", stray if stray else "none")

# ------------------------------------------------------------------ cut against the full run
full = Net()
iv_full, ed_full = edge_tables.load(path(scn["paths"]["baseline_edge_tables"]) if "baseline_edge_tables" in scn["paths"] else derived("baseline-edge-tables.npz"))
iv_cut, data_cut = edge_tables.read_edge_data(os.path.join(d1, "edgedata.xml"), m.index, m.n)
ed_cut = {name: data_cut[k] for k, name in enumerate(edge_tables.FIELDS)}
ins = np.flatnonzero(m.inside)
to_full = np.array([full.index.get(m.ids[i], -1) for i in ins])
ok = to_full >= 0
ins, to_full = ins[ok], to_full[ok]
P = 900


def per_quarter(ed, iv, rows, speed, t0):
    k = np.flatnonzero((iv[:, 0] >= t0) & (iv[:, 1] <= t0 + P))
    s = ed["sampledSeconds"][rows][:, k].astype(float).sum(axis=1)
    return {"veh_s": s, "loss": ed["timeLoss"][rows][:, k].astype(float).sum(axis=1),
            "wait": ed["waitingTime"][rows][:, k].astype(float).sum(axis=1),
            "dist": ed["distance"][rows][:, k].astype(float).sum(axis=1),
            "departed": ed["departed"][rows][:, k].astype(float).sum(axis=1),
            "entered": ed["entered"][rows][:, k].astype(float).sum(axis=1), "limit": s * speed[rows]}


out("")
out("the cell in the cut against the same edges in the full run, per quarter hour:")
out("  quarter from | vehicle hours full, cut, cut/full | speed against the limit full, cut | share of time lost full, cut | share waiting full, cut | trips starting full, cut")
acc = {"full": Counter(), "cut": Counter()}
per_edge = {"full": 0, "cut": 0}
for t0 in range(int(begin), int(end), P):
    a = per_quarter(ed_full, iv_full, to_full, full.speed, t0)
    b = per_quarter(ed_cut, iv_cut, ins, m.speed, t0)
    if a["veh_s"].sum() == 0:
        continue
    in_peak = pk0 <= t0 < pk1
    out(f"  {t0 // 3600:02d}:{t0 % 3600 // 60:02d}{' peak' if in_peak else '     '} | {a['veh_s'].sum() / 3600:6.1f} {b['veh_s'].sum() / 3600:6.1f} {b['veh_s'].sum() / a['veh_s'].sum():5.2f}"
        f" | {a['dist'].sum() / a['limit'].sum():.3f} {b['dist'].sum() / max(b['limit'].sum(), 1):.3f}"
        f" | {a['loss'].sum() / a['veh_s'].sum():.3f} {b['loss'].sum() / max(b['veh_s'].sum(), 1):.3f}"
        f" | {a['wait'].sum() / a['veh_s'].sum():.3f} {b['wait'].sum() / max(b['veh_s'].sum(), 1):.3f}"
        f" | {a['departed'].sum():.0f} {b['departed'].sum():.0f}")
    if in_peak:
        for k in a:
            acc["full"][k] += a[k].sum(); acc["cut"][k] += b[k].sum()
        per_edge["full"] = per_edge["full"] + np.stack([a["veh_s"], a["loss"], a["entered"] + a["departed"]])
        per_edge["cut"] = per_edge["cut"] + np.stack([b["veh_s"], b["loss"], b["entered"] + b["departed"]])
f, c = acc["full"], acc["cut"]
out(f"  whole peak | vehicle hours {f['veh_s'] / 3600:.1f} {c['veh_s'] / 3600:.1f} ratio {c['veh_s'] / f['veh_s']:.3f}"
    f" | speed against the limit {f['dist'] / f['limit']:.3f} {c['dist'] / c['limit']:.3f}"
    f" | share of time lost {f['loss'] / f['veh_s']:.3f} {c['loss'] / c['veh_s']:.3f}"
    f" | share waiting {f['wait'] / f['veh_s']:.3f} {c['wait'] / c['veh_s']:.3f}"
    f" | vehicles entering edges {f['entered']:.0f} {c['entered']:.0f} ratio {c['entered'] / f['entered']:.3f}")
pf, pc = per_edge["full"], per_edge["cut"]
busy = pf[0] > np.percentile(pf[0], 50)
out(f"  edge by edge over the peak ({len(ins)} edges): correlation of vehicle seconds {np.corrcoef(pf[0], pc[0])[0, 1]:.3f},"
    f" of time lost {np.corrcoef(pf[1], pc[1])[0, 1]:.3f}, of vehicles entering {np.corrcoef(pf[2], pc[2])[0, 1]:.3f};"
    f" on the busier half of the edges the median of cut/full time lost is {np.median(pc[1][busy] / np.maximum(pf[1][busy], 1)):.2f}")

# ------------------------------------------------------------------ simulated against wall-clock time with a query each step
def loop_run(name, *args):
    d = os.path.join(runs, name)
    if not (reuse and os.path.exists(os.path.join(d, "summary.json"))):
        r = subprocess.run([PY, "-I", path("tools", "cell_closed_loop.py"), scn_file, "--out", d, *args], capture_output=True, text=True)
        if r.returncode:
            out("  FAILED:", name, r.stderr[-400:])
            return None
    return json.load(open(os.path.join(d, "summary.json")))


out("")
out("simulated against wall-clock time (step length %s s; the query reads mean speed and vehicle number of every edge at every step):" % scn["sim"]["step_length_s"])
out("  how the run is driven | edges queried | simulated s per wall-clock s | wall-clock per step: mean, 99th percentile, longest (ms)")
for label, name, args in (("TraCI over a socket, query each step", "loop-traci-socket", ["--backend", "traci"]),
                          ("libsumo in the same process, query each step", "loop-libsumo", ["--backend", "libsumo"]),
                          ("libsumo, stepping only", "loop-libsumo-no-query", ["--backend", "libsumo", "--no-query"])):
    s = loop_run(name, *args)
    if s:
        out(f"  {label} | {s['edges_queried']} | {s['simulated_per_wall']:.0f} | {s['step_wall_ms_mean']:.2f}, {s['step_wall_ms_p99']:.2f}, {s['step_wall_ms_max']:.1f}")
base = loop_run("loop-libsumo")
if base:
    out(f"  askers (car trips that start inside the cell in the peak and leave it): {base['askers_in_window']};"
        f" mean time to the cell's edge {base['to_edge_s_all'][0]:.0f} s, to the edge {scn['loop']['just_outside_m']:.0f} m beyond {base['to_target_s_all'][0]:.0f} s")
    out("  same results as the plain run:", digest(os.path.join(runs, "loop-libsumo", "tripinfo.xml")) == digest(os.path.join(d1, "tripinfo.xml")))

# ------------------------------------------------------------------ edge roads and askers
trips = m.car_trips()
used, origins = Counter(), Counter()
for vid, dep, e in trips:
    if pk0 <= dep < pk1:
        k, _ = m.way_out(e, scn["loop"]["just_outside_m"])
        if k is not None:
            used[m.edge_label(e[k + 1])] += 1
            origins[e[0]] += 1
out("")
out(f"edge roads of the cell (name of the first edge outside), by the askers of the peak that leave over them: {len(used)} roads, {sum(used.values())} askers")
for nm, n in used.most_common():
    out(f"  {nm} | {n}")
out("")
out("askers by small-cell footprint (assumed positions and radius, see the scenario file):")
for s in scn.get("sbs", {}).get("sites", []):
    d = np.hypot(m.mid[:, 0] - s["x"], m.mid[:, 1] - s["y"])
    fp = np.flatnonzero(d <= s["radius_m"])
    n = sum(origins.get(i, 0) for i in fp)
    out(f"  {s['name']}: {np.hypot(s['x'] - scn['mbs']['x'], s['y'] - scn['mbs']['y']):.0f} m from the MBS position, radius {s['radius_m']:.0f} m:"
        f" {len(fp)} edges, {sum(1 for i in fp if origins.get(i, 0))} of them origin of an asker, {n} askers in the peak of {pk1 - pk0} s")
    for i in sorted(fp, key=lambda i: -origins.get(i, 0)):
        if origins.get(i, 0):
            out(f"     {m.ids[i]} | {m.edge_label(i)} | {origins[i]}")
    out("     the same place with other radii (illustration; the SBS radius is not fixed on record): "
        + "; ".join(f"{r} m: {sum(origins.get(i, 0) for i in np.flatnonzero(d <= r))} askers" for r in (115, 150, 200, 250, 300)))

# ------------------------------------------------------------------ closure
out("")
out("closure inside the cell: candidates (edges at least 150 m inside, by passing car trips from 15 min before the peak to its end)")
out("  edge | name | m from centre | trips | start or end on it | share of the rest with a way round inside the cell | extra s at the limit: median, 90th")
for r in closure_candidates(m, trips, pk0, pk1)[:10]:
    out(f"  {r['edge']} | {r['name']} | {r['from_centre_m']:.0f} | {r['trips']} | {r['starts_or_ends_on_it']} | {r['share_with_detour']:.2f} | "
        + ("none" if r['extra_s_median'] is None else f"{r['extra_s_median']:.0f}, {r['extra_s_90th']:.0f}"))
cfile = write_closure(m)
if cfile and base:
    c = scn["closure"]
    s = loop_run("closure-run", "--backend", "libsumo", "--extra-additional", cfile)
    iv, dc = edge_tables.read_edge_data(os.path.join(runs, "closure-run", "edgedata.xml"), m.index, m.n)
    x = m.index[c["edge"]]
    k_in = (iv[:, 0] >= c["begin_s"] + 120) & (iv[:, 1] <= c["end_s"])
    ent = edge_tables.FIELDS.index("entered")
    before = data_cut[ent, x][(iv_cut[:, 0] >= c["begin_s"] + 120) & (iv_cut[:, 1] <= c["end_s"])].sum()
    rer = sum(1 for l in open(os.path.join(runs, "closure-run", "tripinfo.xml")) if 'rerouteNo="0"' not in l and "<tripinfo " in l)
    out(f"closure run: edge {c['edge']} ({m.edge_label(x)}) closed from {c['begin_s']} to {c['end_s']} s by a rerouter")
    out(f"  vehicles entering the edge from 120 s after the start to the end: {dc[ent, x][k_in].sum():.0f} (without the closure {before:.0f})")
    out(f"  vehicles with a changed route {rer}; teleports {s['teleports']} (without {base['teleports']});"
        f" mean time of askers to the cell's edge {s['to_edge_s_all'][0]:.0f} s (without {base['to_edge_s_all'][0]:.0f} s)")
