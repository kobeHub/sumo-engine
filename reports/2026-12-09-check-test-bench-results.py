"""What the test bench runs of 2026-12-09 give: the replay of category 1, the closures of category 6, the
teleport finding, and the consistency of the replay with prompt dataset version 1.

Run:  .venv-sumo-1.22.0/bin/python -I reports/2026-12-09-check-test-bench-results.py   (after testbench/run_all.sh)
Reads runs/test-bench/ (testbench/run_all.sh writes them); writes its output beside this script.
"""
import json
import os
import statistics as st
import sys
import tomllib
import xml.etree.ElementTree as ET
from collections import Counter

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from testbench.cellmap import CellMap  # noqa: E402
from testbench.common import read_jsonl  # noqa: E402

RUNS = os.path.join(ROOT, "runs", "test-bench")
SCN = os.path.join(ROOT, "scenarios", "best-congested-cell-fourth-disc")
lines = []


def out(*a):
    s = " ".join(str(x) for x in a)
    print(s)
    lines.append(s)


def q(xs):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return "none"
    return f"n {len(xs)}, median {st.median(xs):g}, min {xs[0]:g}, max {xs[-1]:g}, mean {st.mean(xs):.1f}"


def stats(run):
    root = ET.parse(os.path.join(RUNS, run, "statistics.xml")).getroot()
    v, tp, ts = root.find("vehicles"), root.find("teleports"), root.find("vehicleTripStatistics")
    return {"inserted": int(v.get("inserted")), "running_at_end": int(v.get("running")), "waiting_at_end": int(v.get("waiting")),
            "teleports": int(tp.get("total")), "jam": int(tp.get("jam")), "yield": int(tp.get("yield")),
            "wrong_lane": int(tp.get("wrongLane")), "mean_duration_s": float(ts.get("duration")),
            "mean_time_loss_s": float(ts.get("timeLoss"))}


m = CellMap(SCN)
# ---------------------------------------------------------------- the inside rule
out("The rule for 'inside the cell'")
sys_path_inside = len(m.inside)
# The rule of the engine checks up to 2026-12-08 (tools/cell_model.py, in the tag archive/before-cleanup): a piece is
# inside when the point at half the length of its shape lies within the cell radius of the centre.
cell = tomllib.load(open(os.path.join(ROOT, "configs", "congested-cell-scenario-fourth-disc.toml"), "rb"))["cell"]
z, meta = np.load(os.path.join(SCN, "cell-net-tables.npz")), json.load(open(os.path.join(SCN, "cell-net-tables.json")))
half = set()
for i, e in enumerate(meta["edge_ids"]):
    sh = z["shape_pts"][z["shape_ptr"][i]:z["shape_ptr"][i + 1]]
    d = np.hypot(*(sh[1:] - sh[:-1]).T)
    c = np.concatenate([[0], np.cumsum(d)])
    k = min(np.searchsorted(c, c[-1] / 2, side="right") - 1, len(d) - 1)
    t = 0.0 if d[k] == 0 else (c[-1] / 2 - c[k]) / d[k]
    if np.hypot(*(sh[k] + t * (sh[k + 1] - sh[k]) - (cell["centre_x"], cell["centre_y"]))) <= cell["radius_m"]:
        half.add(e)
out(f"  test bench (edges-inside-cell.txt, any point within 700 m, assumed D32): {sys_path_inside} car road pieces")
out(f"  engine checks up to 2026-12-08 (point at half length): {len(half)} car road pieces;"
    f" in both {len(half & m.inside)}, only in the list {len(m.inside - half)}, only at half length {len(half - m.inside)}")

# ---------------------------------------------------------------- step 2: category 1 replayed
out("")
out("Step 2. State of a named road, replayed from prompt dataset version 1 (runs/test-bench/road-state-replay)")
R = read_jsonl(os.path.join(RUNS, "road-state-replay", "records.jsonl"))
by_moment = Counter(r["identity"]["request_moment"] for r in R)
out(f"  requests replayed: {len(R)} ({dict(by_moment)}); replies: {sum(r['reply'] is not None for r in R)};"
    f" replies not in the reply format: {sum(bool(r['reply'] and r['reply']['format_errors']) for r in R)}")
ctx = Counter("equal" if r["workflow"]["context_at_request"] == "equal" else "differs" for r in R)
out(f"  device context computed live at the request against the one sent in version 1: {dict(ctx)}")
base_exits = {}
want = {r["asker"]["vehicle_id"] for r in R}
for _, el in ET.iterparse(os.path.join(ROOT, "runs", "best-congested-cell-fourth-disc", "plain-run-1", "vehroute.xml")):
    if el.tag == "vehicle" and el.get("id") in want:
        base_exits[el.get("id")] = [int(float(x)) for x in el.find("route").get("exitTimes").split()]
    if el.tag == "vehicle":
        el.clear()
for r in R:
    if r["workflow"]["context_at_request"] != "equal":
        live = r["workflow"]["context_at_request"]["live"]["position"]
        i = r["asker"]["route_index"]
        ex = base_exits[r["asker"]["vehicle_id"]][i - 1]
        out(f"    {r['prompt_id']}: version 1 {r['asker']['device_context']['position']} (road piece {r['asker']['road_piece']}),"
            f" live {live}; request second {r['asker']['request_time_s']}, exit time of the previous piece in plain-run-1 {ex}")
same = sum(r["deadline"]["true_moment_s"] == r["deadline"]["moment_in_baseline_s"] for r in R if r["identity"]["request_moment"] == "on the way")
out(f"  deadlines on the way: true moment in this run equals moment_in_baseline_s of records.jsonl: {same} of {by_moment['on the way']}")
# planned departures against the route file
planned = {}
for _, el in ET.iterparse(os.path.join(SCN, "cell.cars.rou.xml")):
    if el.tag in ("vehicle", "trip"):
        planned[el.get("id")] = float(el.get("depart"))
    el.clear()
bd = [r for r in R if r["identity"]["request_moment"] == "before departure"]
diffs = [r["deadline"]["moment_in_baseline_s"] - planned[r["asker"]["vehicle_id"]] for r in bd]
flip = sum((r["workflow"]["delivery_s"] <= r["deadline"]["moment_in_baseline_s"]) != (r["workflow"]["delivery_s"] <= planned[r["asker"]["vehicle_id"]]) for r in bd)
out(f"  before departure: version 1's planned departure (the baseline departure) minus the route file's departure: "
    f"{Counter(int(d) for d in diffs)} (s: count); met or missed changes for {flip} of {len(bd)} with the route file's value")
met = Counter(r["deadline"]["met"] for r in R)
out(f"  deadlines met {met[True]}, missed {met[False]} (DT stub: answer {json.load(open(os.path.join(RUNS, 'road-state-replay', 'run-info.json')))['system_command'].split()[-1]})")
for mo in ("before departure", "on the way"):
    rr = [r for r in R if r["identity"]["request_moment"] == mo]
    out(f"    {mo}: met {sum(r['deadline']['met'] for r in rr)} of {len(rr)}; time from request to deadline: "
        + q([r["deadline"]["moment_in_baseline_s"] - r["asker"]["request_time_s"] for r in rr]))
scored = [r for r in R if r["scores"].get("f1") is not None]
out(f"  scored: {len(scored)} of {len(R)}; not scored: "
    f"{[(r['prompt_id'], r['scores'].get('note')) for r in R if r['scores'].get('f1') is None]}")
cov = []
for r in R:
    asked = set(r["intent"]["asked"]["road_pieces"])
    in_secs = {p for s in m.sections_of(asked) for p in s["road_pieces"]} if "from_cross" not in r["intent"]["asked"] else asked
    cov.append(len(in_secs & asked) / len(asked) if asked else None)
out(f"  share of the asked road pieces that lie in a section of D34 (the rest is not scored): {q(cov)}")
out(f"  F1 of the DT stub's facts: {q([r['scores']['f1'] for r in scored])}; F1 = 1: {sum(r['scores']['f1'] == 1 for r in scored)}")
out(f"  queue error, mean absolute per request (m): {q([r['scores']['queue_error_m']['mean_abs'] for r in scored])}")
out(f"  text agrees with the typed fields: {sum(r['scores']['text']['agrees'] for r in scored)} of {len(scored)}")
lab = Counter((r["labels"]["the state makes no difference"], r["labels"]["the age makes no difference"]) for r in scored)
out(f"  labels (state makes no difference, age makes no difference): {dict(lab)}")
for k in ("plain_map", "true_600s_before", "dt_knowledge"):
    out(f"  F1 of the reference '{k}' against the truth at delivery: {q([r['scores']['references_against_truth'][k] for r in scored])}")
words = Counter(s["state"] for r in scored for s in r["references"]["true_at_delivery"])
out(f"  true state words of the asked sections at delivery: {dict(words)}; with a queue: "
    f"{sum(s['queue'] for r in scored for s in r['references']['true_at_delivery'])} of {sum(len(r['references']['true_at_delivery']) for r in scored)}")
dt_words = Counter((s["state"], t["state"]) for r in scored for s, t in zip(r["references"]["dt_knowledge"] or [], r["references"]["true_at_delivery"]))
out(f"  state word of the DT-knowledge reference (the stub's one-second pull) against the truth (90 s mean): {dict(dt_words)}")


# ---------------------------------------------------------------- step 3: category 6
def closure_run(run):
    out("")
    info = json.load(open(os.path.join(RUNS, run, "run-info.json")))
    out(f"Step 3. A closure ahead on the way: runs/test-bench/{run} (DT stub: {info['system_command'].split()[-1]})")
    E = read_jsonl(os.path.join(RUNS, run, "events.jsonl"))
    R6 = read_jsonl(os.path.join(RUNS, run, "records.jsonl"))
    sk = read_jsonl(os.path.join(RUNS, run, "skipped-moments.jsonl"))
    ctrl = [r for r in R6 if r["draw_record"][0]["values"]["control"]]
    ev = [r for r in R6 if not r["draw_record"][0]["values"]["control"]]
    out(f"  closures: {len(E)}; durations (s): {q([e['end_s'] - e['start_s'] for e in E])}; streets: {dict(Counter(e['street'] for e in E))}")
    out(f"  requests drawn in the run: {len(R6)} = {len(ev)} with a closure on the way + {len(ctrl)} controls;"
        f" moments with no eligible car: {len(sk)} ({dict(Counter(s['closure'] for s in sk))})")
    out(f"  eligible cars at the drawn moments: {q([r['draw_record'][0]['values']['eligible'] for r in R6])}")
    out(f"  templates: {dict(sorted(Counter(r['wording']['template_id'] for r in R6).items()))}; claims true/false: "
        f"{dict(Counter(r['intent']['road_claim']['true'] for r in R6 if r['intent'].get('road_claim')))}")
    out(f"  deadline rules: {dict(Counter(r['deadline']['rule'] for r in R6))}")
    out(f"  time from request to the true deadline (s): {q([r['deadline']['true_moment_s'] - r['asker']['request_time_s'] for r in R6])}")
    out(f"  estimate at the request minus the true moment (s): {q([r['deadline']['estimate_at_request_s'] - r['deadline']['true_moment_s'] for r in R6])}")
    out(f"  deadlines met {sum(r['deadline']['met'] for r in R6)}, missed {sum(not r['deadline']['met'] for r in R6)}")
    out(f"  adoption outcomes: {dict(Counter(r['adoption']['outcome'].split(' (')[0] for r in R6))}")
    sc = [r["scores"] for r in R6]
    out(f"  joinable {sum(bool(s.get('joinable')) for s in sc)} of {len(sc)}; valid {sum(bool(s.get('valid')) for s in sc)};"
        f" failures: {dict(Counter(s.get('failure') for s in sc if s.get('failure')))}")
    out(f"  why not valid: {dict(Counter(w for s in sc for w in s.get('invalid_because', [])))}")
    out(f"  gap to the best way under the true state at delivery, valid ways (s): {q([s.get('gap_s') for s in sc])}")
    out(f"  facts F1: {q([(s.get('facts') or {}).get('f1') for s in sc])}; claims handled: "
        f"{dict(Counter(s['claim']['handled'] for s in sc if 'claim' in s))}")
    out(f"  labels (state, age makes no difference): {dict(Counter((r['labels'] or {}).get('the state makes no difference') for r in R6))},"
        f" {dict(Counter((r['labels'] or {}).get('the age makes no difference') for r in R6))}")
    rt = lambda sel: [r["adoption"]["realised"]["travel_time_from_request_s"] for r in R6 if sel(r) and r["adoption"].get("realised")]
    out(f"  realised time from the request to leaving the destination piece (s), adopted a new way: "
        f"{q(rt(lambda r: r['adoption']['outcome'].startswith('adopted: route')))}")
    out(f"    the others with a closure on the way: {q(rt(lambda r: not r['adoption']['outcome'].startswith('adopted: route') and r['events']))};"
        f" controls: {q(rt(lambda r: not r['events']))}")
    out(f"  destination piece not reached by the end of the run: "
        f"{sum(1 for r in R6 if r['adoption'].get('realised') and r['adoption']['realised']['travel_time_from_request_s'] is None)}")
    return E


E = closure_run("closure-ahead")
closure_run("closure-ahead-keep-my-way")

# ---------------------------------------------------------------- the teleport finding
out("")
out("Teleporting after 120 s (time-to-teleport of cell.sumocfg) and the queue before a closure")
rows = {"plain-run-1 (no closure)": None}
for run in ("null-run", "closure-ahead", "closure-ahead-teleport-off-diagnostic"):
    s = stats(run)
    out(f"  {run}: {s}")
for run in ("closure-ahead", "closure-ahead-teleport-off-diagnostic"):
    tele = read_jsonl(os.path.join(RUNS, run, "teleports.jsonl"))
    ql = read_jsonl(os.path.join(RUNS, run, "closure-queues.jsonl"))
    out(f"  {run}:")
    starts = [x for x in ql if "check" in x]
    out(f"    lane permissions in SUMO at start_s, start_s+1, end_s, end_s+1 as the schedule expects (closed for"
        f" start_s < t <= end_s): {sum(x['result'] for x in starts)} of {len(starts)} checks")
    for e in E:
        before = set(e["made_in_sumo"]["rerouter_on"])
        tp = [x for x in tele if x["road_piece"] in before and e["start_s"] < x["time_s"] <= e["end_s"] + 1]
        tp_closed = [x for x in tele if x["road_piece"] in e["road_pieces"]]
        qs = [x for x in ql if x.get("closure") == e["id"] and "before" in x]
        jam = [max([b["longest_jam_m"] or 0 for b in x["before"]]) for x in qs]
        halt = [sum(b["halting"] for b in x["before"]) for x in qs]
        out(f"    {e['id']} {e['street']} {e['start_s']}-{e['end_s']} ({e['end_s'] - e['start_s']} s): teleports from the pieces"
            f" before it {len(tp)}; longest jam before it max {max(jam):.0f} m, mean {st.mean(jam):.0f} m;"
            f" halting cars on them max {max(halt)}, mean {st.mean(halt):.1f}")
    out(f"    teleports in the run {len(tele)}: from a piece before an active closure "
        f"{sum(1 for x in tele if any(x['road_piece'] in e['made_in_sumo']['rerouter_on'] and e['start_s'] < x['time_s'] <= e['end_s'] + 1 for e in E))}")

open(os.path.join(HERE, os.path.basename(__file__).replace(".py", "-output.txt")), "w").write("\n".join(lines) + "\n")
