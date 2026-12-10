# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this folder is

The physical world of a research paper on a digital twin (DT) answering drivers' requests: SUMO 1.22.0 running one Berlin cell cut from the BeST scenario. The paper itself lives in `../DTSD-Journal` (branch `prompt-specification`); it holds the specifications and the decision list (rows D1, D2, …). **Read it, never write into it.** Decisions belong to the researcher: the ones settled here are in `DECISIONS.md`. Where a choice is open, take the assumption of the open D-row, say so, and propose a new row rather than deciding.

The folder has three parts:

| Part | Folder | Role |
|---|---|---|
| Engine | `app/`, `Dockerfile`, `docker-compose*.yml` | FastAPI + TraCI server that plays the cell live on a web map (`/api/state`, `/api/roi`); for people watching, not part of the experiment |
| Scenario | `scenarios/best-congested-cell-fourth-disc/`, `configs/`, `tools/` | the cell (tool-built, committed) and the one path that rebuilds it from BeST |
| Test bench | `testbench/`, `dt_stub/` | the experiment: the program around SUMO, and a stand-in for "our system" (the DT side) used only to test it |

"Our system" (the DT, its calls, the LLM workflow, the serving) is **not** built here.

Everything deleted on 2026-12-10 (region search, four other cells, the engine trial, LuST, the demo grid, older reports) is in the git tag `archive/before-cleanup`.

## Commands

All commands run from the folder root. Environments are managed with uv: `pyproject.toml` and `uv.lock`, Python 3.12.
- `uv sync` builds the local `.venv` with the default groups, `bench` (test bench, checks) and `build` (cell build).
- The Docker image installs only the shared SUMO pins and the group `engine` from the same lock.
- The SUMO pins (eclipse-sumo, traci, sumolib, libsumo) move together.
- uv re-links eclipse-sumo at every sync, because its 1.22.0 wheel is tagged cp38 inside while its file name says py3. This is harmless, but processes running in parallel must use `uv run --no-sync`, as `run_all.sh` does.
- The DT stub runs with `uv run --isolated --no-project`, a fresh environment without SUMO.

```sh
# every test bench run of the 2026-12-09 report, in parallel (about 100 s); makes plain-run-1 first if missing
testbench/run_all.sh

# one run; the bench starts the system command itself and passes the port as TEST_BENCH_PORT
uv run python -m testbench --config testbench/configs/closure-ahead.toml \
    --system-cmd "uv run --isolated --no-project python -m dt_stub --config dt_stub/configs/closure-ahead.toml" [--out runs/test-bench/x]
# without --system-cmd the bench prints its port and waits for a system to connect

# the checks (no unit tests or linter exist; these scripts are the verification)
uv run python -I reports/2026-12-09-check-null-run-against-plain-run-1.py runs/test-bench/null-run runs/test-bench/road-state-replay
uv run python -I reports/2026-12-09-check-test-bench-decoupling.py
uv run python -I reports/2026-12-09-check-test-bench-results.py

# engine (web map on :8090, bound to the Tailscale address by default; .env may set BIND_ADDR and CARTO_KEY)
docker compose up -d --build
```

### Rebuilding the cell

Only needed for a rebuild or a second cell. The steps, in order, each from the folder root with `uv run python -I`:

1. BeST data unpacked in `scenarios/best-scenario-data/unpacked` (pinned URL and sha256 in `configs/best.toml`).
2. The full baseline day, about 4.7 h: `uv run sumo -c configs/best-baseline-day/baseline-day.sumocfg`, which writes `runs/best-baseline-day-sumo-1.22.0/`.
3. `tools/common.py` writes the tables of the full network (`runs/derived-sumo-1.22.0/`).
4. `tools/osm_extract.py` writes the street names from the Berlin OSM extract. The tsv is committed, so this step is only needed after a new download.
5. `tools/build_cell_scenario.py configs/congested-cell-scenario-fourth-disc.toml`.
6. `tools/write_region_of_interest.py configs/congested-cell-scenario-fourth-disc.toml`.

On 2026-12-10 this path rebuilt the committed folder byte for byte, apart from SUMO's header comments. Files in the scenario folder say "do not edit by hand": change the config or the tool and rebuild instead.

## Test bench architecture

**Two processes, one TCP link.** The bench (`testbench/bench.py`) owns SUMO through libsumo and the clock. Our system (here `dt_stub/`) connects over TCP on 127.0.0.1 and exchanges JSON lines, specified exactly in `testbench/INTERFACE.md`.
- At the start, a map bundle (`cellmap.py`) gives both sides the same map; the bundle is checked by sha256.
- Then, for each simulated second t:
  1. SUMO steps to t.
  2. The bench sends one `step` message with that second's requests, device updates and pushed observations.
  3. The system may `pull`, `subscribe`, `reply`, `log` and send `dt_message`, and ends the second with `done`.
- The bench never assumes an inference time; the system decides when its outputs are ready.

**The line between the sides** is enforced by `reports/2026-12-09-check-test-bench-decoupling.py`. Keep it:
- the stub imports no traci/libsumo/sumolib and no bench code;
- no hidden-record field and no SUMO vehicle id is ever sent to the system (map ids are allowed);
- requests follow `testbench/vendor/prompt-dataset-v1/requests.schema.json` exactly;
- bench configs hold only world and scoring values, stub configs only our side's values;
- the bench writes into SUMO only scheduled events (closures as rerouters) and routes that users adopt. It never acts as an operator.

**Shared rules come from the paper's dataset builder.** `testbench/vendor/prompt-dataset-v1/` is an unchanged copy of prompt dataset version 1 (sha256s in `SOURCE.txt`). Its `build_dataset.py` is loaded by path (`common.load_build_dataset`), and its classes are called unbound for:
- street naming and sections (D34);
- destinations (500 m beyond the border, D21);
- request formats.

Do not edit the vendored files; re-copy them from the paper repository.

**The modules:**

| Module | What it does |
|---|---|
| `truth.py` | the true state each second, from SUMO subscriptions on every edge, detector and vehicle; keeps history for the "600 s before" reference |
| `closures.py` | draws the seeded closure schedule and the askers of category 6, live each second |
| `scoring.py` | the facts, references, labels and scores |
| `bench.py` | replays category 1 from `requests.jsonl` and `records.jsonl`; decides adoption (seeded draw, late answers never adopted) |

**Conventions that cost time to rediscover:**

- **Seconds.**
  - SUMO stamps a move made during the step t→t+1 with t (the exit times of the route output). So a car seen past a piece in state t left it at t−1, and a deadline is met iff `delivery_s <= deadline`.
  - A rerouter closure with `start_s`/`end_s` holds in states `start_s < t <= end_s`. The bench checks lane permissions at these transition seconds every closure run.
- **"Inside the cell"** is the 251 pieces of `edges-inside-cell.txt` (D32). Engine numbers before 2026-12-09 used the half-length-point rule, which gives 221 pieces.
- **True speed** is a 90 s mean of the per-second edge speeds, with a floor of 0.5 m/s.
- **Observation cost** is the UTF-8 bytes × 8 of each compact JSON line, so renaming an id changes the bits.
- **Determinism.**
  - Every draw uses `random.Random(common.seed_of(...))`. Repeat runs must be byte-identical; check 1 tests this.
  - The null run (a system that never replies, no events) must reproduce `runs/best-congested-cell-fourth-disc/plain-run-1` exactly (plain `sumo -c cell.sumocfg`).
  - The closure configs draw their schedule weights from plain-run-1's `vehroute.xml`.
- **Teleporting.** `time-to-teleport` is 120 s as BeST ships it. With closures it lets cars jump past them. Whether to change it is the researcher's open decision.

## Working conventions

- **Reports.** A dated report in `reports/YYYY-MM-DD-<topic>.md`, with every number taken from a run record or a check script kept beside it (`YYYY-MM-DD-check-<topic>.py`), which writes `…-output.txt` next to itself. Write in plain words, not letter codes. Do not rewrite dated reports; add a dated note at the top when something they name changes.
- **Out of git.** `runs/` and the large downloads under `scenarios/` are ignored (`.gitignore`). Never print `.env` values.
- **Git.** This machine has no git identity. Commit with `git -c user.name="$(git log -1 --format=%an main)" -c user.email="$(git log -1 --format=%ae main)" commit …` on a branch, and do not push unless asked.
- **Base station positions** are OpenCelliD estimates. Wherever they are used, include the credit line from `DECISIONS.md`.
