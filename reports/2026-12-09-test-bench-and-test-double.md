# The test bench, kept apart from our system: interface, test double, null run, categories 1 and 6

> **Note of 2026-12-10 (the report is otherwise as written on 2026-12-09).** The folder was cut down to what the current work uses; everything deleted is in the git tag `archive/before-cleanup`.
> - The test double is now the DT stub: `test_double/test_double.py` became the package `dt_stub/`, run with `python3 -m dt_stub`. The test bench is run with `python -m testbench`. Records and outputs say "DT stub".
> - All seven runs and the three checks were rerun after the rename. Every record and SUMO output is the same as on 2026-12-09, apart from the names, with one exception: each detector push is 16 bits smaller, because the stub's subscription id (`stub-detectors`) is 2 bytes shorter. The closure run now sums to 50,553,760 bits instead of 50,555,760, and its detector pushes to 46,048,024 bits instead of 46,050,024. The outputs beside the checks are those of the rerun.
> - The environment is now managed with uv (`pyproject.toml`, `uv.lock`). Commands below that start with `.venv-sumo-1.22.0/bin/python` are run as `uv run python`, and the stub as `uv run --isolated --no-project python -m dt_stub`. A rerun in the uv environment gave the same records and SUMO outputs.
> - Section 10 names `tools/cell_model.py` for the half-length rule. That file is deleted; the results check now computes the same rule itself and still finds 221 pieces.

**Date:** 2026-12-09. **Task:** the researcher's brief of 2026-12-09, "turn the program around SUMO into the paper's test bench, kept apart from our DT design". **Specifications read:** the paper repository, branch `prompt-specification`, commit 406c9f5 (`02-scope/02-Experimental-setup.md` Section 7; `02-scope/03-Prompt-specs/00-README.md`, `01-…`, `06-…`; `09-datasets/prompt-dataset-v1/`; `02-scope/decisions.md`). Nothing was written into the paper repository.

**Engine:** SUMO 1.22.0, the BeST cut at Landsberger Allee and Storkower Straße, seed 251920, unchanged (D8, D19). **Code:** `testbench/` (the test bench), `test_double/` (the test double), `testbench/INTERFACE.md` (the interface). **Runs:** `testbench/run_all.sh` writes all seven runs under `runs/test-bench/` (not in git). **Scripts and their outputs**, beside each other in `reports/`:

| Script | What it shows |
|---|---|
| `2026-12-09-check-null-run-against-plain-run-1.py` | check 2: the null run reproduces plain-run-1 |
| `2026-12-09-check-test-bench-decoupling.py` | checks 1, 3, 4, 5, 6 |
| `2026-12-09-check-test-bench-results.py` | the counts of steps 2 and 3, the teleport finding, the checks against version 1 |

Every number below comes from one of these three outputs, or from `summary.json` and `run-info.json` of a run.

## 1. Short answer

- **Step 1 (interface, test double, null run).** The test bench runs SUMO and talks to our system over one TCP connection, one JSON line per message. The test double runs in its own process on the Python standard library. The null run has a system that never replies, no event and seed 251920. Its route output equals plain-run-1 for all 21,422 vehicles and 284,056 exit times; route, trip and statistics outputs are identical without their header comments.
- **Step 2 (category 1, replayed).** All 40 requests of version 1 went out at their request seconds, with device updates and stand-in pulls, and got replies.
  - Deadlines: 37 met, 3 missed, with the test double answering 30 s after the request.
  - All 20 deadline moments on the way equal those of `records.jsonl`, and the run's route output again equals plain-run-1.
  - 38 of 40 requests are scored. The other two ask about a street with no section under the naming rule of D34.
- **Step 3 (category 6).** Eight closures from a seeded schedule, each closing one road piece in one direction, with rerouters on the pieces leading into it.
  - Requests drawn in the run: 32, of which 24 have a closure on the way and 8 are controls. 28 deadlines met, 4 missed.
  - With the test double's shortest-way policy, 6 routes were replaced in SUMO and 4 answers of "keep my way" were adopted.
- **The checks.** All six pass:
  - two repeat runs are byte-identical;
  - no hidden field or vehicle id crossed;
  - no test bench parameter belongs to our side, and no test double parameter to the world;
  - the double loads no SUMO module and runs in its own process;
  - every observation is logged with its bits.
- **Teleporting.** The 120 s time-to-teleport acts strongly once roads close:
  - 331 teleports in the closure run, against 3 with no closure;
  - 97 of them start on the road pieces just before an active closure, so those cars pass the closure without driving through it;
  - with teleporting switched off, as a diagnostic only, 1,234 cars are still running at the end instead of 1,037, and 219 wait to be inserted instead of 89.

  Changing the setting is the researcher's decision (Section 8).

## 2. Names, and where the line runs

From this report on, the **test bench** is the program around SUMO and **our system** is the DT, its calls, the LLM workflow and the serving. Earlier reports of this folder say "harness" and are left as they are.

The line of the brief holds in code:

- our system is a separate process with no TraCI and no import of the test bench;
- requests cross in the format of `requests.schema.json`;
- the test bench writes into SUMO only the closures of its schedule and the routes users adopt;
- the test bench's configs hold only values of the world and of the scoring.

`/api/state` of the web page stays a view of the true state for people.

## 3. The interface

`testbench/INTERFACE.md` gives the exact form. In short:

- **Start.** Our system says hello. The test bench names the map bundle and its sha256: pieces, names, corners and sections by D34 as coded in `build_dataset.py`, connections, detectors with positions. Our system may subscribe, then says ready with the same checksum.
- **Each second.** SUMO steps to t. The test bench sends one `step` message with the requests, device updates and pushed observations of t. Our system may pull (answered at once with the state of t), reply, log and send DT messages, all stamped t, and ends with `done`. Only then does SUMO step to t+1. Our system decides when its outputs are ready; the test bench assumes no inference time (the virtual clock of D11's proposal; D11 stays open).
- **Seconds.** SUMO stamps a move during the step from t to t+1 with t, the time in its route output. A reply sent at t therefore comes before that move, so a deadline is met when delivery is at or before the deadline second. A closure from `start_s` to `end_s` holds in the states `start_s < t <= end_s`; each run checks this against SUMO's lane permissions, 32 of 32 checks per closure run.
- **Observations.**
  - Sources: the stand-in, which is the true state of named road pieces (mean speed, vehicles, halting vehicles, jam per lane, open or closed), and the 344 lane-area detectors.
  - Each record carries `observed_at_s`; our system applies any delay itself.
  - The stand-in is labelled `stand-in: true state of road pieces, not a sensor` in every record.
  - What to subscribe to, and how often, is our system's choice.
- **Our system to the test bench.**
  - Reply: prompt id, delivery second, the typed fields of `reply_fields.json`, the text, and for a way its road pieces.
  - DT messages: logged.
  - Log: LLM calls and calls with their seconds and tokens, plus a snapshot of the DT's state at delivery. The snapshot fields are proposed in Section 6 of the interface; our side confirms them.
- **Cost.** Every observation delivered is logged with second, source, pieces or detectors, and size in bits (UTF-8 line × 8). The sum per run is the sync cost of D17 in this encoding.

## 4. What each step built

**Step 1.**
- `bench.py`: the loop.
- `transport.py`: TCP with a log of every line.
- `cellmap.py`: the map and its bundle, built with the classes of `build_dataset.py` imported unchanged from `testbench/vendor/prompt-dataset-v1/` with their sha256 in `SOURCE.txt`.
- `truth.py`: per second, speeds, vehicles and halting of the 847 car pieces and the jam of the 344 detectors, kept for 692 s so that the state 600 s before delivery is available.
- The test double, with a mode that never replies.
- A run of 7,500 simulated seconds with an exchange every second takes 75 to 95 s of wall time (`run-info.json`).

**Step 2.**
- The 40 requests of category 1 are replayed at their seconds. On the way, the device context is recomputed live by the rules of version 1 and compared with the one sent; it then goes out as a device update every second until the reply. Deadlines are taken from `records.jsonl`.
- The scoring program:
  - the facts per asked section by rule 4: the speed is the length over the sum of the pieces' travel times from a 90 s mean of SUMO's per-second speeds, and the queue is the longest detector jam on the section's lanes;
  - the state words by the D24 bands of the run config;
  - F1 over open, state word, queue present and event; the error of the queue in m;
  - the four references: the truth at delivery, the plain map, the truth 600 s before, and the DT's knowledge from the snapshot;
  - the two labels, the deadline, and the agreement of the text with the fields.

**Step 3.**
- `closures.py` draws the schedule as D31 assumes: inside pieces with a name, weighted by the cars that left them in the peak hour of the baseline run, starts seeded in 14:00 to 15:00, durations 600 to 1,200 s. Each closure is one rerouter with `closingReroute disallow="all"`, declared on the pieces that lead into the closed piece. Every closure gets a record of its truth (`events.jsonl`).
- Askers are drawn each second as specified. A car is eligible when it is on the way, on an inside piece that is not its last, with its way ahead up to its destination (D21 rule) crossing an active closure, and has not passed the last junction with a way round. Who asks is a seeded uniform draw at moments seeded after the closure starts: 4 per closure within 300 s, plus controls at a share of 0.2. The template, claim, destination, device context and hidden record use the rules and formats of version 1.
- The deadline is found by a graph check without the closed pieces: the last junction on the car's route before the closure from which a path to the destination exists, or leaving the cell if that comes first. The estimate at the request (travel times of that second) and the true moment are both recorded.
- Adoption is a seeded draw with probability 0.5 from the run config, only if the reply is on time and its way can be joined and written. The route is replaced from the car's current piece.
- Scoring: facts and the claim; whether the way can be joined; validity (connects, reaches the destination, avoids pieces closed at delivery); the gap to the best way under the true state at delivery; the stated time; the labels; and the realised time to leaving the destination piece.

**The test double** (`test_double/README.md`) answers category 1 from a stand-in pull of the asked street, 30 s after the request. For category 6 it answers either "keep my way" or the shortest way by length that avoids the pieces it saw closed.

## 5. The checks and their outputs

| Check | Result |
|---|---|
| 1. Repeat runs, same seeds | Byte-identical. Compared: requests, records, events, observations, teleports, closure queues, skipped moments, problems, DT messages, both message logs and the summary, plus SUMO's three outputs without their header comment. Pairs: `road-state-replay` against its repeat, and `closure-ahead` against its repeat |
| 2. Null run against plain-run-1 | Identical: 21,422 vehicles, 284,056 exit times, 0 differences; sha256 of the route output without its header 8a070d29d92f3355 in both. `road-state-replay` is identical as well |
| 3. Scan of every message to our system | 7 runs, 7,502 to 7,540 lines each: 0 requests outside the request format; 0 keys of the hidden record (31 names looked for); 0 strings equal to or containing one of the 35,446 vehicle ids; 0 integers equal to one. No vehicle id equals a map id, so the scan can tell them apart |
| 4. Parameters and owners | Test bench: 32 parameters in 4 configs, each of the world, the scoring or the plumbing; none of our side. Test double: 7 in 4 configs, 5 of our side and 2 shared definitions of the reply words (D24, its own copy); none of the world |
| 5. Test double imports and process | It imports argparse, hashlib, heapq, json, os, re, socket, sys and tomllib only; the test bench imports nothing of it. In every run the two process ids differ, the double exits 0, and the double reports no traci, libsumo or sumolib module loaded |
| 6. Observations and bits | In every run the observation messages sent equal the log lines, the recomputed sizes equal the logged ones, and the sum equals `summary.json`. Road-state replay: 38 pulls, 346,840 bits. Closure run: 32 pulls, 4,505,736 bits, plus 125 pushes of all 344 detectors, 46,050,024 bits; 50,555,760 bits in all (6.3 MB) |

## 6. Counts

| Run | Requests | Replied | Deadline met / missed | Adopted |
|---|---|---|---|---|
| `null-run` | 0 | — | — | — |
| `road-state-replay` (category 1) | 40 replayed (20 before departure, 20 on the way) | 40 | 37 / 3 (19/1 before departure, 18/2 on the way) | none (read-only) |
| `closure-ahead`, shortest-way double | 32 drawn: 24 with a closure, 8 controls; 8 moments had no eligible car (4 at closure-04, 4 at closure-06) | 32 | 28 / 4 | 6 routes replaced, 4 "keep my way" |
| `closure-ahead-keep-my-way` | 32 drawn: 24 + 8 | 32 | 27 / 5 | 14 "keep my way" |

**Category 1 with the test double.**
- Facts F1 median 0.975, 19 of 38 at 1; queue error median 0 m, worst request 32.5 m on average; the text agrees with the fields in 38 of 38.
- Labels: in 19 of 38 the state makes no difference (the true facts equal the plain map); in 21 of 38 the age makes no difference.
- F1 of the references against the truth: plain map, mean 0.9; truth 600 s before, median 1; the double's own state, median 0.975.
- True state words of the 151 scored sections at delivery: 139 free, 9 slow, 3 jammed; 32 have a queue.

**Category 6 with the shortest-way double.**
- Joinable 26 of 32, valid 16. Invalid because: the way crosses a piece closed at delivery (7), or does not end at the destination (3).
- Gap of the valid ways: median 0.15 s, largest 571 s.
- Labels: the state makes no difference in 9 of 32, the age in 7.
- The estimate of the deadline at the request is early by a median of 61.5 s (it uses the travel times of that second, before the queue grows).
- Realised time from the request to leaving the destination piece: median 1,309 s for the 3 adopted ways that got there, median 955 s for the 19 others with a closure, median 311 s for the 8 controls.

These numbers measure the test bench and its double, not any design.

## 7. The null run against plain-run-1

plain-run-1 is plain `sumo -c cell.sumocfg` with no TraCI (`reports/2026-12-06-check-cell-scenario.py`). The null run drives the same configuration through libsumo, with subscriptions on every piece, detector and vehicle and an exchange with the never-replying double every second. It ends after the step to 55,200. Every car's route, depart, arrival and exit times are equal, and so are the trip and statistics outputs. So the requests, positions and deadlines of version 1, drawn on plain-run-1, hold in the test bench. The replay run confirms it from the other side: its 20 deadline moments on the way, found in the run, equal `records.jsonl`.

## 8. Teleporting after 120 s and the queue before a closure

`cell.sumocfg` sets `time-to-teleport` to 120 s; it was not changed. For comparison only, `closure-ahead-teleport-off-diagnostic` reruns the closure run with `--time-to-teleport -1` (switched off).

| | No closure (null run) | Closures, 120 s | Closures, teleporting off |
|---|---|---|---|
| Teleports (jam / yield / wrong lane) | 3 (0/3/0) | 331 (122/115/93) | 0 |
| Of them from the pieces just before an active closure | — | 97 | 0 |
| Cars running at the end / waiting to be inserted | 690 / 12 | 1,037 / 89 | 1,234 / 219 |
| Mean trip duration / time loss (s) | 219.3 / 74.1 | 287.5 / 142.0 | 295.2 / 151.6 |

Per closure, with 120 s: the longest jam on the pieces before it reaches 5 to 276 m and up to 118 halting cars. With teleporting off the maxima are about the same (54 to 271 m), because a jam on those pieces cannot be longer than the pieces themselves. Its effect shows elsewhere:

- With 120 s, the cars that wait before a closure are teleported past it after 120 s; 97 did so. A closure therefore holds back a car for at most about two minutes and then lets it through without its driving the closed piece.
- Of the 331 teleports, 234 happen elsewhere, by yield and wrong lane in the spill-back.
- With teleporting off, nothing passes, and more cars are stuck at the end of the window.

Which one category 6 wants is the researcher's decision (proposed row below).

## 9. What the run found about version 1 and the specifications

- **One second in the device context.**
  - Version 1 counts a car as on piece i from the second it leaves piece i−1. In the state of that second, SUMO still has it on piece i−1.
  - 1 of the 20 contexts on the way differs: `01-on-the-way-007`, request second 51,699, exit second of the previous piece 51,699. Version 1 has the car on an unnamed piece towards Landsberger Allee; live, it is still on Petersburger Straße.
  - The request was sent as version 1 has it, and the device updates from the next second are live.
- **Planned departure.** Version 1 used the baseline departure in place of the planned one. The route file's departure differs for 4 of the 20 askers before departure, by 1, 3, 4 and 9 s. Met or missed is the same either way for all 20.
- **Sections.**
  - The share of asked road pieces that lie in some section of D34 has a median of 0.95 and a mean of 0.8; pieces outside every section are not scored.
  - Two requests ask about Petersburger Straße, whose two inside pieces form no section: `01-on-the-way-007` and `-012`. They are recorded as "no section by the naming rule (D34): nothing to score".
- **Category 6 needs the car's exact piece.**
  - The device context gives street, cross street ahead and behind. Within a section, our system cannot tell where the car is.
  - The double's ways start at the end of the section the phone reports. 6 of 32 could not be joined: they start on a piece the car had passed or does not drive. 3 more did not end on the destination piece; the double finds the destination only by its place name.
  - The specification (Section 3.2) lists coordinates in the device context; the version 1 schema leaves them out.

## 10. Values of open rows used here (assumed, not decided)

| Row | Value used |
|---|---|
| D24 | band edges free ≥ 0.6, slow ≥ 0.3 of the speed limit, as placeholders; queue and halting by the detectors' rule |
| D25 | template uniform; share of true claims 0.5 |
| D26 | category 1: version 1's 40. Category 6: 4 per closure at moments within 300 s of its start, controls 0.2 of the category |
| D31 | one kind (a road piece closed in one direction, every class); 8 closures in 14:00 to 15:00, 600 to 1,200 s, placed by traffic weight; rerouters on the pieces leading in |
| D32 | the 251 pieces of `edges-inside-cell.txt` |
| D14 | adoption probability 0.5, as a placeholder |
| D21 | destination 500 m beyond the border, the rule of `build_dataset.py` |
| D11 | the virtual clock of its proposal; the test double's 30 s is arbitrary |

**Which rule "inside the cell" each earlier number used.**
- Every number of the engine checks up to 2026-12-08 used the point at half length of the piece (`tools/cell_model.py`; 221 pieces). This covers the 710 askers, the 142 s to the border, the 8-seed results in D21, the 221 twinned pieces of D17 and the choice of the cell.
- Prompt dataset version 1 and this test bench use the 251 pieces of `edges-inside-cell.txt`. All 221 lie among them; 30 are only in the list.
- The faded roads of the web page use the middle vertex of the drawn shape, for display only; no reported number uses that rule.

## 11. Open questions, as proposed rows for the researcher

| Proposed row | Options | Meanwhile |
|---|---|---|
| Teleporting and closures: should a car before a closure be teleported past it after 120 s? | keep 120 s (closures leak; 97 cars passed in the closure run) / switch it off in runs with events (more cars stuck: 1,234 running, 219 waiting at the end) / a longer time | kept at 120 s, unchanged |
| The car's exact place in the device context | add the coordinates, as Section 3.2 of the specifications lists / add the road piece id (both sides hold the map) / leave it to the map matching of our system | the version 1 format, unchanged; 6 of 32 ways of the double could not be joined |
| Which second a request "on piece i" belongs to | the state of the request second (the test bench) / the exit-time reading of version 1 | version 1's text sent as built; 1 of 20 contexts differs |
| Planned departure in the dataset | the route file's departure (what D22 names) / the baseline departure (version 1) | version 1's value; 4 of 20 differ by 1 to 9 s; no deadline changes |
| Road pieces outside every section, and streets with no section | score them as a stretch to the border with no cross street / do not draw such streets / score per piece | not scored; 2 of 40 requests have nothing to score |
| The true speed for scoring | one second / a mean over a window | a 90 s mean of the per-second speed, as in the engine trial |
| A moment with no eligible car | skip it (fewer requests) / draw again later / place closures on chosen askers' ways (the fallback of D31) | skipped: 8 of 40 moments in the closure run |
| What our system may observe | the stand-in for now; later only detectors and reports (D17) | stand-in and detectors offered; the subscription is our side's |
| How the sync cost is counted | bits of the JSON lines (now) / a binary encoding per record | JSON lines |
| The snapshot of the DT's state at delivery | the fields of `INTERFACE.md`, Section 6 | the test double fills them |

## 12. Not done, and limits

- Categories 2, 3, 4, 5, 7 and 8 are not built. DT messages are accepted and logged but nothing sends them.
- The DT, its calls, its router and the LLM workflow are not built (out of scope); the test double is not a design.
- One seed; one schedule of closures. The numbers of Section 6 show that the test bench works, not how a system performs.
- The two band edges, the adoption probability, the double's 30 s and the counts of closures and askers are placeholders.
- Of the event kinds of D31, only the closed road is built. Lane closures and stopped vehicles are not.
- The test bench was run with libsumo only. The TraCI backend is in the code but was not run here.

## 13. State report for the scope session

```
Test bench of the paper, state on 2026-12-09 (sumo-engine folder, local git; specs read at paper commit 406c9f5)

Built. testbench/ (the program around SUMO) and test_double/ (a stand-in for our system, stdlib only, own
process). They share one interface, testbench/INTERFACE.md: TCP, one JSON line per message, a step message per
simulated second, our side ends each second with "done"; map bundle at the start (D34 names via build_dataset.py,
251 inside pieces per D32, 344 detectors); request lines exactly in requests.schema.json; device updates each
second; observations pulled (stand-in true state of named road pieces, labelled as such) or pushed (detectors, on
our side's subscription), each with its observation time; replies with typed fields and the way's road pieces;
logs with a proposed DT snapshot. SUMO 1.22.0, cell and seed 251920 unchanged.

Checks, all passed (reports/2026-12-09-check-*.py with outputs):
- null run (system never replies, no events) = plain-run-1: 21,422 vehicles, 284,056 exit times, 0 differences;
- repeat runs with the test double byte-identical (category 1 replay; closure run);
- no hidden-record key, no vehicle id in any message to our system (7 runs); all requests valid;
- config parameters: test bench 32, none of our side; test double 7, none of the world;
- test double loads no traci/libsumo/sumolib, own process;
- every observation logged with bits; closure run 50.6 Mbit (detector push 46.1, stand-in pulls 4.5).

Category 1 replayed: 40 requests, 40 replies (double answers after 30 s), deadlines 37 met / 3 missed; the 20
deadline moments on the way equal records.jsonl; 38 scored (2 ask a street with no D34 section).
Category 6: 8 seeded closures (one piece, one direction, rerouter on the pieces leading in, disallow all);
32 requests drawn in the run (24 with a closure, 8 controls; 8 moments had no eligible car); deadlines 28/4;
6 routes replaced, 4 "keep my way" adopted (adoption p = 0.5, placeholder).

Finding for the researcher: time-to-teleport 120 s lets cars pass a closure. 331 teleports with closures against 3
without; 97 from the pieces just before an active closure. With teleporting off (diagnostic only): 0 teleports,
1,234 cars running and 219 waiting at the end (against 1,037 and 89). Not changed.

Proposed rows (none decided): teleporting with closures; exact position (coordinates or piece id) in the device
context; the one-second reading of version 1's "on piece i" (1 of 20 contexts differs); planned departure from the
route file (4 of 20 differ by 1-9 s, no deadline changes); pieces and streets outside D34 sections; true speed
window for scoring (90 s used); moments with no eligible car; observable sources (D17); bit counting (JSON lines);
the DT snapshot fields. Values used for open rows: D24 bands 0.6/0.3, D25 claims 0.5, D26 4 per closure + 0.2
controls, D31 8 closures 600-1200 s by traffic weight, D14 p 0.5 - all placeholders.
Earlier engine numbers (710 askers, 142 s, D21's 8-seed results, D17's 221 pieces) used the half-length rule (221
pieces); version 1 and the test bench use the 251-piece list (all 221 among them).
Not built: categories 2, 3, 4, 5, 7, 8; lane closures and stopped vehicles; anything of our system.
```
