"""Checks that show the test bench is kept apart from our system (task of 2026-12-09, Section 7):

  1. two runs with the test double and the same seeds give byte-identical records;
  3. no message sent to our system holds a field of the hidden record or a SUMO vehicle id, and every request
     crosses exactly in the format of requests.schema.json;
  4. the parameters of the test bench's configs and of the test double's configs, each with its owner;
  5. the test double imports no TraCI, libsumo or sumolib (nor any code of the test bench) and runs in its own process;
  6. every observation delivered is in the log with its size in bits; the sum per run.
(Check 2, the null run against plain-run-1, is reports/2026-12-09-check-null-run-against-plain-run-1.py.)

Run:  .venv-sumo-1.22.0/bin/python -I reports/2026-12-09-check-test-bench-decoupling.py
Reads the runs under runs/test-bench/; writes its output beside this script.
"""
import ast
import glob
import hashlib
import json
import os
import re
import sys
import tomllib
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "testbench"))
from common import VENDOR, bits, validate  # noqa: E402

RUNS = os.path.join(ROOT, "runs", "test-bench")
lines, failures = [], []


def out(*a):
    s = " ".join(str(x) for x in a)
    print(s)
    lines.append(s)


def check(ok, what):
    if not ok:
        failures.append(what)
    return "yes" if ok else "NO"


def digest(f, strip_header=False):
    data = open(f, "rb").read()
    if strip_header:
        data = re.sub(rb"<!--.*?-->", b"", data, count=1, flags=re.S)
        data = re.sub(rb"<performance [^>]*/>", b"", data)
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------- 1. repeat runs
out("1. Two runs with the test double and the same seeds give byte-identical records")
RECORD_FILES = ["requests.jsonl", "records.jsonl", "events.jsonl", "observations.jsonl", "teleports.jsonl",
                "closure-queues.jsonl", "skipped-moments.jsonl", "protocol-problems.jsonl", "dt-messages.jsonl",
                "messages-to-system.jsonl", "messages-from-system.jsonl", "summary.json"]
SUMO_FILES = ["vehroute.xml", "tripinfo.xml", "statistics.xml"]
for a, b in (("road-state-replay", "road-state-replay-repeat"), ("closure-ahead", "closure-ahead-repeat")):
    out(f"  {a} against {b}:")
    for f in RECORD_FILES + SUMO_FILES:
        pa, pb = os.path.join(RUNS, a, f), os.path.join(RUNS, b, f)
        if not os.path.exists(pa):
            continue
        sumo = f in SUMO_FILES
        da, db = digest(pa, sumo), digest(pb, sumo)
        size = os.path.getsize(pa)
        out(f"    {f:28s} {size:>10d} bytes  {da[:16]}  {'identical' if da == db else 'DIFFERENT'}"
            + ("  (SUMO output without its header comment and wall-clock line)" if sumo else ""))
        check(da == db, f"check 1: {a}/{f} differs from the repeat")

# ---------------------------------------------------------------- 3. scan of what crossed to our system
out("")
out("3. Scan of every message sent to our system")
req_schema = json.load(open(os.path.join(VENDOR, "requests.schema.json"), encoding="utf-8"))
rec_schema = json.load(open(os.path.join(VENDOR, "records.schema.json"), encoding="utf-8"))
# names of the hidden record that never belong in a message to our system
hidden_keys = set(rec_schema["properties"]) - {"prompt_id"}
for part in ("identity", "wording", "asker", "deadline", "intent"):
    hidden_keys |= set(rec_schema["properties"][part].get("properties", {}))
hidden_keys |= {"control", "vehicle_id", "draw_record", "route_index", "true_facts_at_delivery"}
allowed_keys_shared = {"prompt_id", "category", "mode", "request_time_s", "request_text", "device_context", "time",
                       "user_state", "position", "street", "towards", "from", "planned_departure", "navigation",
                       "destination", "streets", "road_piece"}   # road pieces may be named by map ids
hidden_keys -= allowed_keys_shared
scenario = os.path.join(ROOT, "scenarios", "best-congested-cell-fourth-disc")
vehicle_ids = set()
for rf in ("cell.cars.rou.xml", "cell.buses.rou.xml"):
    for _, el in ET.iterparse(os.path.join(scenario, rf)):
        if el.tag in ("vehicle", "trip", "flow"):
            vehicle_ids.add(el.get("id"))
        el.clear()
mp = json.load(open(glob.glob(os.path.join(RUNS, "maps", "cell-map-*.json"))[0], encoding="utf-8"))
map_ids = {p["id"] for p in mp["road_pieces"]} | {ln["lane"] for p in mp["road_pieces"] for ln in p["lanes"]} \
    | {d["id"] for d in mp["detectors"]} | {p["from_junction"] for p in mp["road_pieces"]} | {p["to_junction"] for p in mp["road_pieces"]}
both = vehicle_ids & map_ids
out(f"  vehicle ids in the route files: {len(vehicle_ids)}; ids of the map (pieces, lanes, detectors, junctions): {len(map_ids)};"
    f" ids that are both: {len(both)}")
check(not both, "check 3: a vehicle id is also a map id; the scan cannot tell them apart")


def walk(o, keys, strings, numbers):
    if isinstance(o, dict):
        for k, v in o.items():
            keys.append(k)
            walk(v, keys, strings, numbers)
    elif isinstance(o, list):
        for v in o:
            walk(v, keys, strings, numbers)
    elif isinstance(o, str):
        strings.append(o)
    elif isinstance(o, (int, float)) and not isinstance(o, bool):
        numbers.append(o)


for run in sorted(os.listdir(RUNS)):
    f = os.path.join(RUNS, run, "messages-to-system.jsonl")
    if not os.path.exists(f):
        continue
    n_msg = n_req = bad_req = 0
    key_hits, id_hits, num_hits, substr_hits = {}, set(), set(), set()
    id_pattern = re.compile(r"(?<![\w#-])(\d{5,8}(?:\.x\d+)?)(?![\w#])")
    for line in open(f, encoding="utf-8"):
        m = json.loads(line)
        n_msg += 1
        inner = m.get("messages", []) if m.get("type") == "step" else [m]
        for x in inner:
            if x.get("type") == "request":
                n_req += 1
                if validate(x["request"], req_schema):
                    bad_req += 1
        keys, strings, numbers = [], [], []
        walk(m, keys, strings, numbers)
        for k in keys:
            if k in hidden_keys:
                key_hits[k] = key_hits.get(k, 0) + 1
        for s in strings:
            if s in vehicle_ids:
                id_hits.add(s)
            for tok in id_pattern.findall(s):
                if tok in vehicle_ids and tok not in map_ids:
                    substr_hits.add(tok)
        for v in numbers:
            if isinstance(v, int) and str(v) in vehicle_ids and v > 100000:
                num_hits.add(v)
    out(f"  {run}: {n_msg} lines sent; requests {n_req}, not in the request format {bad_req};"
        f" keys of the hidden record found {key_hits or 'none'}; strings equal to a vehicle id {len(id_hits)};"
        f" vehicle ids inside a string {len(substr_hits)}; integers above 100000 equal to a vehicle id {len(num_hits)}")
    check(bad_req == 0 and not key_hits and not id_hits and not substr_hits and not num_hits, f"check 3: {run}")
out(f"  keys of the hidden record looked for: {sorted(hidden_keys)}")

# ---------------------------------------------------------------- 4. parameters and their owners
out("")
out("4. Parameters of each config, with their owner")
BENCH_OWNER = {
    "run.scenario": "world: the scenario (D8, D19)", "run.simulation_seed": "world: the seed (checked against cell.sumocfg)",
    "run.car_type": "world: which trips are cars (who may ask)", "run.inside_file": "world: inside the cell (D32)",
    "run.backend": "test bench plumbing: how SUMO is driven", "run.out": "test bench plumbing: the run's name and folder",
    "run.port": "test bench plumbing: the TCP port", "run.extra_sumo_options": "world: a SUMO option (diagnostic only)",
    "scoring.free_min_ratio": "scoring: state words (D24)", "scoring.slow_min_ratio": "scoring: state words (D24)",
    "scoring.truth_window_s": "scoring: definition of the true speed", "scoring.min_speed_mps": "scoring: floor in a travel time",
    "scoring.old_state_age_s": "scoring: age of the old-state reference (Section 6)",
    "destination.beyond_border_m": "world: an asker's destination (D21)",
    "replay.enabled": "world: who asks (version 1 replayed)", "replay.categories": "world: who asks (version 1 replayed)",
    "closures.enabled": "world: events (D31)", "closures.baseline_vehroute": "world: placement weights (D31)",
    "closures.window_begin_s": "world: events (D31)", "closures.window_end_s": "world: events (D31)",
    "closures.count": "world: events (D31)", "closures.duration_min_s": "world: events (D31)",
    "closures.duration_max_s": "world: events (D31)", "closures.seed": "world: events (D31)",
    "closure_ahead.enabled": "world: who asks (D26)", "closure_ahead.requests_per_closure": "world: who asks (D26)",
    "closure_ahead.ask_window_s": "world: who asks (D26)", "closure_ahead.control_share": "world: who asks (D26)",
    "closure_ahead.claim_true_share": "world: what users claim (D25)", "closure_ahead.seed": "world: who asks (D26)",
    "adoption.probability": "world: what users do (D14)", "adoption.seed": "world: what users do (D14)"}
DOUBLE_OWNER = {
    "test_double.mode": "our side: the double replies or not", "test_double.answer_after_s": "our side: time its work takes",
    "test_double.closure_policy": "our side: how it answers", "test_double.subscription.detectors": "our side: what it observes",
    "test_double.subscription.period_s": "our side: how often it observes",
    "test_double.state_words.free_min_ratio": "shared definition of the reply words (D24), the double's own copy",
    "test_double.state_words.slow_min_ratio": "shared definition of the reply words (D24), the double's own copy"}
DT_WORDS = ("our side", "observe", "how often", "context", "router", "delay", "age of the DT")


def flat(d, pre=""):
    for k, v in d.items():
        if isinstance(v, dict):
            yield from flat(v, pre + k + ".")
        else:
            yield pre + k, v


for kind, pattern, owner in (("test bench", "testbench/configs/*.toml", BENCH_OWNER),
                             ("test double", "test_double/configs/*.toml", DOUBLE_OWNER)):
    keys = {}
    for cf in sorted(glob.glob(os.path.join(ROOT, pattern))):
        for k, v in flat(tomllib.load(open(cf, "rb"))):
            keys.setdefault(k, []).append(os.path.basename(cf))
    out(f"  {kind} configs ({len(glob.glob(os.path.join(ROOT, pattern)))} files), {len(keys)} distinct parameters:")
    for k in sorted(keys):
        o = owner.get(k, "UNCLASSIFIED")
        out(f"    {k:42s} {o}")
        check(k in owner, f"check 4: {kind} parameter {k} has no owner")
        if kind == "test bench":
            check(not o.startswith("our side"), f"check 4: test bench parameter {k} belongs to our side")
        else:
            check(not o.startswith("world"), f"check 4: test double parameter {k} belongs to the world")
out("  none of the test bench's parameters is of our side:", check(all(not BENCH_OWNER[k].startswith("our side") for k in BENCH_OWNER), "4a"))
out("  none of the test double's parameters is of the world:", check(all(not DOUBLE_OWNER[k].startswith("world") for k in DOUBLE_OWNER), "4b"))

# ---------------------------------------------------------------- 5. the test double's imports and process
out("")
out("5. The test double imports no TraCI, libsumo or sumolib, nor code of the test bench, and runs in its own process")
mods = set()
for f in glob.glob(os.path.join(ROOT, "test_double", "*.py")):
    tree = ast.parse(open(f, encoding="utf-8").read())
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            mods.add((node.module or "").split(".")[0])
bench_mods = {os.path.splitext(os.path.basename(f))[0] for f in glob.glob(os.path.join(ROOT, "testbench", "*.py"))}
bad = mods & ({"traci", "libsumo", "sumolib"} | bench_mods)
out(f"  modules imported by test_double/*.py: {sorted(mods)}")
out(f"  of which SUMO or test bench modules: {sorted(bad) or 'none'}:", check(not bad, "check 5: imports"))
bench_side = set()
for f in glob.glob(os.path.join(ROOT, "testbench", "*.py")):
    for node in ast.walk(ast.parse(open(f, encoding="utf-8").read())):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            bench_side |= {n.split(".")[0] for n in names}
out(f"  the test bench imports test_double: {'test_double' in bench_side}:", check("test_double" not in bench_side, "check 5: bench imports"))
for run in sorted(os.listdir(RUNS)):
    info_f = os.path.join(RUNS, run, "run-info.json")
    if not os.path.exists(info_f):
        continue
    info = json.load(open(info_f))
    cons = open(os.path.join(RUNS, run, "system-console.log")).read().strip().splitlines()
    rep = json.loads(cons[-1]) if cons else {}
    ok = info["system_pid"] and info["system_pid"] != info["test_bench_pid"] and rep.get("sumo_modules_loaded") == [] \
        and info["system_exit"] == 0
    out(f"  {run}: test bench pid {info['test_bench_pid']}, test double pid {info['system_pid']}, exit {info['system_exit']},"
        f" SUMO modules loaded in the double at its end: {rep.get('sumo_modules_loaded')}:", check(ok, f"check 5: {run}"))

# ---------------------------------------------------------------- 6. observations and their cost
out("")
out("6. Every observation delivered is in the log with its size in bits; the sum per run (sync cost, D17)")
for run in sorted(os.listdir(RUNS)):
    f = os.path.join(RUNS, run, "observations.jsonl")
    if not os.path.exists(f):
        continue
    log = [json.loads(x) for x in open(f, encoding="utf-8")]
    sent = []
    for line in open(os.path.join(RUNS, run, "messages-to-system.jsonl"), encoding="utf-8"):
        m = json.loads(line)
        for x in (m.get("messages", []) if m.get("type") == "step" else [m]):
            if x.get("type") == "observation":
                sent.append(x)
    same_n = len(sent) == len(log)
    same_bits = same_n and all(bits(x) == r["bits"] for x, r in zip(sent, log))
    summ = json.load(open(os.path.join(RUNS, run, "summary.json")))
    by = {}
    for r in log:
        k = (r["delivered"], r["source"])
        n, b = by.get(k, (0, 0))
        by[k] = (n + 1, b + r["bits"])
    total = sum(r["bits"] for r in log)
    out(f"  {run}: observation messages sent {len(sent)}, in the log {len(log)}, sizes recomputed equal: {same_bits};"
        f" total {total} bits ({total / 8 / 1e6:.3f} MB) = summary {summ['observation_bits_total']}:",
        check(same_n and same_bits and total == summ["observation_bits_total"], f"check 6: {run}"))
    for (how, src), (n, b) in sorted(by.items()):
        out(f"      {how:5s} {src}: {n} messages, {b} bits")

out("")
out("failures:", failures or "none")
open(os.path.join(HERE, os.path.basename(__file__).replace(".py", "-output.txt")), "w").write("\n".join(lines) + "\n")
sys.exit(1 if failures else 0)
