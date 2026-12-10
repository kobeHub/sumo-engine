# Decisions for the physical engine

Decisions belong to the researcher. Each row gives the researcher's own words, what they settle here, and the report with the evidence. The paper's decision list (D-numbers) lives in the DTSD-Journal folder and is not changed from here.

Reports and code named below that are no longer in the folder are in the git tag `archive/before-cleanup` (commit `8bc1f34`), for example `git show archive/before-cleanup:reports/2026-12-08-choice-of-the-first-cell.md`.

## Decided

| Date | Decision | The researcher's words | Evidence |
|---|---|---|---|
| 2026-12-06 | Base station positions come from OpenCelliD for now. They are estimates and are labelled so, with the credit line below. | "Use the opencelliD for now" | `reports/2026-12-06-congested-cell-on-best-first-trial.md`, Section 8 (in the tag) |
| 2026-12-07 | The engine of the trial is SUMO 1.22.0. | "Move to 1.22.0 and rerun the three checks" | same report, Section 4.1: only 1.22.0 gives the day of the BeST README; 1.28.0 and 1.29.0 break down after 18:00 |
| 2026-12-08 | The aim is a first workable physical environment with one MBS cell. A second cell may follow. Not everything has to be settled first. | "We might expand from one MBS-cell to two later, so there is no need to make everything perfect. We need the first workable physical environment." | - |
| 2026-12-08 | The simulator starts from the cell at Landsberger Allee and Storkower Straße, Berlin: centre 52.53054 N, 13.45366 E, radius 700 m, peak hour 14:00 to 15:00, on the BeST scenario. It becomes the engine's default scenario and the region of interest shown in the web page. | After the proposal of the same day: "Record these decision and commit. […] change the default scenario and let the frontend ui to display our region of interest." | `reports/2026-12-08-choice-of-the-first-cell.md` (in the tag) |
| 2026-12-08 | The Docker engine of this folder runs on SUMO 1.22.0 as well (`requirements.txt`; it was 1.29.0). | "confirm 1.22.0" | the default scenario was built and checked on 1.22.0 only (commits `2069351`, `b0b3129`) |
| 2026-12-10 | The folder keeps only what the current work uses: the Docker engine, the Berlin cell with one way to rebuild it, the test bench and the DT stub. The region search, the other cells, the engine trial, LuST, the demo grid and their reports are deleted; the report of 2026-12-09 and its checks stay. | "delete all unnecessary code and reports to make the repo minimal"; "The other scenarios not used can also be deleted"; on the build: chose "Keep build path" | rerun of 2026-12-10: the seven test bench runs equal those of 2026-12-09 apart from the names; the kept build path rebuilds the committed cell byte for byte apart from SUMO's header comments |
| 2026-12-10 | The test double is called the DT stub (`dt_stub/`), run as a module (`-m dt_stub`). | asked "should it be named as dummy_engine or other names?"; chose "dt_stub" | it stands in for our system (the DT side), not for the engine |
| 2026-12-10 | Deleted from disk as well (out of git): the Ingolstadt and Luxembourg site data and the runs of the region search and the engine trial. Kept on disk: BeST, the OpenCelliD copies, the Berlin OSM extract, the baseline day and plain-run-1. | chose "Other-place site data" and "Old runs" | - |
| 2026-12-10 | Python environments are managed with uv (`pyproject.toml`, `uv.lock`), locally and in the Docker image; `requirements.txt` and `requirements-local.txt` are gone. | "Manage the env with uv" | the seven test bench runs in the uv environment equal those of the pip environment; the image built from the lock serves the cell on SUMO 1.22.0 |
| 2026-12-10 | The scenario folder keeps its name `best-congested-cell-fourth-disc`, which the paper's records cite. | chose "Keep the name" | - |

Credit line for every use of the base station positions: Cell tower data from OpenCellID (https://opencellid.org), licensed under CC BY-SA 4.0.

## What is current

| What | Where |
|---|---|
| The scenario | `scenarios/best-congested-cell-fourth-disc/`, entry file `cell.sumocfg`; 13:15 to 15:20 of the simulated day, seed 251920, 22,112 vehicles |
| Its settings | `configs/congested-cell-scenario-fourth-disc.toml` (cell, cut, time window, MBS and SBS positions) |
| Cell, simulated area and base stations for a map | `scenarios/best-congested-cell-fourth-disc/region-of-interest.json`, written by `tools/write_region_of_interest.py` |
| The engine for people watching | `app/`, `Dockerfile`, `docker-compose.yml` (SUMO 1.22.0) |
| The test bench and the DT stub | `testbench/` (interface in `testbench/INTERFACE.md`), `dt_stub/`; report `reports/2026-12-09-test-bench-and-test-double.md` |
| Environments | uv: `pyproject.toml` and `uv.lock`; the local `.venv` has the groups bench and build, the Docker image the group engine |
| Rebuilding the scenario | `CLAUDE.md`, "Rebuilding the cell"; it needs the full-day run in `runs/best-baseline-day-sumo-1.22.0/` (out of git, 4.7 h to make) |

In the scenario the MBS stands at the estimated Telekom site 73 m from the cell centre, and the two SBS at estimated Telefónica sites 308 m and 688 m from it. These are other operators' macro sites, not small cells.

## Not decided

| Item | State |
|---|---|
| The levels that count as "a jam" | the researcher's to set; the test bench uses the band edges 0.6 and 0.3 of the speed limit as placeholders (D24) |
| The SUMO row of the paper's decision list (D8) | the DTSD-Journal folder at commit 406c9f5 still names 1.28.0 |
| The SBS footprint radius of 115 m | assumed, not fixed on record |
| Real small cells; true positions, heights and beam directions of the sites | no open source read here lists them; a person can read single sites on the regulator's map in a browser |
| How the map shows the cell | built on 2026-12-08 in `app/static/index.html` (the base map of the city, opened on the simulated area, the 700 m cell drawn as "cell (region of interest)", not as a computed coverage); the researcher has not confirmed the look |
| The second MBS cell | not chosen; `reports/2026-12-08-choice-of-the-first-cell.md`, Section 5 (in the tag), names the nearest candidate |
| Teleporting with closures, and the other proposed rows of the test bench | `reports/2026-12-09-test-bench-and-test-double.md`, Section 11 |

The open items of the deleted engine trial (what "way out" means in a task, the level at which "a loop acts") are in the tag with that trial.
