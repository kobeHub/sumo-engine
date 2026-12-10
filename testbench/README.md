# The test bench

The program around SUMO in the paper's experiments: it runs SUMO 1.22.0 on the chosen cell (D8, D19), owns the clock, plays the users, their phones and the events, writes into SUMO only what the world does, and judges the answers. It is the setup, not the contribution (`02-scope/02-Experimental-setup.md`, Section 7, of the paper repository). Our system talks to it over the interface in `INTERFACE.md` and nothing else.

## Run

From the folder root:

```
testbench/run_all.sh        # plain-run-1 if missing, then every run of the report of 2026-12-09 in parallel, about 100 s
.venv-sumo-1.22.0/bin/python -m testbench --config testbench/configs/<run>.toml \
    --system-cmd "python3 -m dt_stub --config dt_stub/configs/<x>.toml" [--out DIR]
```

Without `--system-cmd` the test bench prints its port and waits for our system to connect. Run folders go to `runs/test-bench/` (not in git). The closure runs read the route output of plain-run-1 (`runs/best-congested-cell-fourth-disc/plain-run-1/`, plain sumo on the cell), which `run_all.sh` makes first if it is missing.

## Checks

After `run_all.sh`, from the folder root (each writes its output beside itself in `reports/`):

```
.venv-sumo-1.22.0/bin/python -I reports/2026-12-09-check-null-run-against-plain-run-1.py runs/test-bench/null-run runs/test-bench/road-state-replay
.venv-sumo-1.22.0/bin/python -I reports/2026-12-09-check-test-bench-decoupling.py
.venv-sumo-1.22.0/bin/python -I reports/2026-12-09-check-test-bench-results.py
```

## Files

| File | What it does |
|---|---|
| `__main__.py`, `bench.py` | the entry point; the loop: SUMO, clock, requests, device updates, observations, replies, adoption, records |
| `cellmap.py` | the map of the cell and the map bundle; the routers for scoring (true state, plain map, old state) |
| `truth.py` | the true state each second, and the history for the reference 600 s before delivery |
| `closures.py` | the closure schedule and its rerouters (D31); the askers of category 6 drawn in the run (D26) |
| `scoring.py` | facts, references, labels and scores of categories 1 and 6 |
| `transport.py` | JSON lines over TCP, with a log of every line |
| `common.py` | clock strings, the one serialisation, seeds, a JSON Schema check |
| `configs/*.toml` | run configs: only values of the world and of the scoring |
| `vendor/prompt-dataset-v1/` | prompt dataset version 1, copied unchanged from the paper repository (`SOURCE.txt`): its naming rules and trip rules are imported, its requests replayed |
| `INTERFACE.md` | the interface |

## Run folder

| File | Content |
|---|---|
| `requests.jsonl`, `records.jsonl` | the requests as sent and their hidden records, completed with workflow, reply, references, labels, adoption and scores (formats of version 1) |
| `events.jsonl`, `closures.add.xml` | the closures with the record of their truth, and the rerouters loaded into SUMO |
| `observations.jsonl` | every observation delivered, with its size in bits |
| `messages-to-system.jsonl`, `messages-from-system.jsonl` | every line that crossed the interface |
| `teleports.jsonl`, `closure-queues.jsonl` | teleports, and the queue before each closure each second, with the check of its lane permissions |
| `skipped-moments.jsonl`, `protocol-problems.jsonl`, `dt-messages.jsonl` | moments with no eligible car; breaches of the protocol; messages the DT started |
| `summary.json` | counts and the sum of observation bits |
| `run-info.json`, `system-console.log` | wall time, process ids, commands; not part of the records |
| `vehroute.xml`, `tripinfo.xml`, `statistics.xml`, `edgedata.xml` | SUMO's outputs |
