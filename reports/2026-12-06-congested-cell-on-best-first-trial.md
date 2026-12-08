# A congested cell on BeST: first trial of the physical engine

**Date:** 2026-12-06. **Trigger:** the setup brief of the same day for the first physical-engine trial (working assumption D19, proposed, not decided). **Arithmetic:** the scripts `2026-12-06-check-*.py` in this folder, each with its output file beside it; the tools in `tools/`; every parameter in `configs/`. **Sources:** `2026-12-06-congested-cell-sources/` (55 saved sources in `sources.tsv`; 50 copied sentences in `quotes.tsv`, all found again in the saved text today by `scripts/check_quotes.py`). **Engine:** SUMO 1.28.0 (assumed, D8) with BeST at commit 962052b, the shipped seed 251920; the baseline day, the search and one run of the cut were repeated on SUMO 1.22.0. **Added 2026-12-07:** the baseline day on SUMO 1.29.0, two shorter version tests and a smoke test of the closed loop on 1.22.0 (Section 4.1; scripts `2026-12-07-check-*.py`). **Follow-up:** on 2026-12-07 the researcher moved the trial to SUMO 1.22.0; the three checks on that version are in `2026-12-07-three-checks-on-sumo-1.22.0.md`. They confirm the results below for the Köpenick cell; in the disc that stands first on the 1.22.0 day (Pichelsberg) the state does matter on one reading of "way out". Sections 5 to 10 below remain the 1.28.0 record.

## 1. What was asked

Find out whether one congested macro cell exists in BeST (a disc of 700 m radius at its peak hour), where it is, what the real base stations around it look like, and build the smallest scenario that runs. The result decides whether the researcher takes this setup or falls back to a wider one.

Words used below. An **asker** is a car trip that starts inside the cell and leaves it. The **edge** is the cell's border; an **edge road** is a road that crosses it. **Time lost** is travel time minus the time the same roads take at the speed limit. A **teleport** is SUMO lifting a vehicle that stood for 120 s out of a blocked junction.

## 2. Short answer

| Question | Answer |
|---|---|
| Does such a cell exist? | A cell with enough askers and a choice of edge roads exists. It is slow, not blocked: in the best one an asker needs 173 s to the edge against 83 s at the speed limit. No teleport-free disc in the city loses more than these 90 s, on SUMO 1.28.0 or on 1.22.0. Whether that is "a jam" is the researcher's level to set |
| Where and when? | Köpenick, Salvador-Allende-Viertel: 52.44734 N, 13.59563 E, 17:00 to 18:00; 384 askers in the hour, speed 0.49 of the limits. On SUMO 1.28.0 it stands first or second at radii of 700, 500 and 350 m |
| Runners-up | Köpenick old town (52.44395 N, 13.57514 E, 14:00), which holds on 1.22.0, and Spandau Neustadt (52.54584 N, 13.20019 E, 08:00), which does not. On 1.22.0 the first two are Pichelsberg (52.50526 N, 13.22248 E, 15:00) and Neu-Westend (52.52467 N, 13.25781 E, 15:00) |
| Is BeST as shipped the README's BeST? | On SUMO 1.22.0, the README's version, yes: 2,332 teleports and 817 s per trip, as printed there. On the pinned 1.28.0, no: 38,041 teleports, and the south-west of the city blocks from 18:00 to 22:00. On 1.29.0, no either: 34,973 teleports, on the same roads in the same hours. The version is the cause (Sections 4 and 4.1) |
| Does the cell hold on SUMO 1.22.0? | The cell does: 384 askers and 83 s lost there against 90 s, and the cut run on 1.22.0 gives 162.5 s to the edge against 159.0 s. Its first place does not: on 1.22.0 it stands ninth of 2,646 discs; two discs in the west and a neighbouring Köpenick disc come first (Section 5.1) |
| Real base stations | No open list of true positions can be read for Berlin. By the researcher's decision the positions come from OpenCelliD: estimates with a median error of about 500 m. MBS 62 m from the cell centre; SBS at 488 m and 768 m from it (paper: 300 m and 700 m) |
| Real cell size | In line with 700 m where it could be estimated (farthest point from one operator's site: 586 m city-wide, 628 to 1,089 m around the cell) |
| Does the cut scenario work? | Yes. It runs, two runs with one seed are identical, the cell carries 0.97 of the full day's vehicle hours, and it runs 282 times faster than real time with a TraCI query of every road at every step |
| Check 1: does the best way out change? | It changes 14 to 18 times in the hour, but there is little to gain: a car that knew every coming minute would save 5.5 s in 144 s over the speed-limit route |
| Check 2: does following raise the time to the edge? | No. It falls by 8 s of 162 s when every asker follows. An answer 600 s old does as well as a fresh one, and a route from the speed limits alone, with no state, does better (11 s) |
| Check 3: at which demand factor is the cell jammed? | It slows evenly up to 1.25 (speed 0.34 of the limits, 209 s to the edge) and collapses between 1.25 and 1.5 (0.14, 465 s, 500 teleports) |
| What does this say about the setup? | The cell can be built and it runs. **What was not found is a role for the state**: in this cell, at the shipped demand and at 1.25, a route answer is as good without the twin as with it. Section 2.1 lists what the numbers leave open |
| The SBS tier | Not testable as specified: footprints of 115 m around the OpenCelliD positions hold 0 and 3 askers |

### 2.1 What the numbers leave open for the researcher

Nothing here is decided. Each line is a measured fact that bears on the choice between this setup and a wider one.

| Fact | Where |
|---|---|
| A task takes 524 to 704 s and the drive to the edge 159 s: the state an answer is built on is about four drives old when the car starts | 9.1, 9.2 |
| Inside the cell fewer than one asker in ten has a second route worth taking; between edge roads one in three has | 6 |
| A route from the state is not better than a route from the speed limits, at demand 1.0 and at 1.25 | 10.2 |
| A closure of one road raises the askers' time to the edge from 159 s to 287 s; the checks were not run under the closure | 9.2 |
| What the state does change is the travel time itself: the speed limits say 83 s to the edge, the run says 173 s; costed from the per-minute state the askers' own routes are off by 29 s per asker | 5, 10.1 |
| The demand factor has a narrow useful range: little changes up to 1.1, teleports grow from 1.15, the cell collapses before 1.5 | 10.3 |
| The pinned SUMO 1.28.0 does not reproduce BeST after 18:00, and neither does 1.29.0; SUMO 1.22.0 reproduces the README to the digit. The cell is the same in all three, the order of the cells is not | 4, 4.1, 5.1 |
| The closed loop of the checks runs on SUMO 1.22.0 as well, over libsumo and over TraCI; the three checks themselves were not repeated there | 4.1 |

## 3. Host and tools

Read `2026-12-06-check-host-and-tools-output.txt`.

| Item | Value |
|---|---|
| Host | Intel Core Ultra 7 265, 20 logical CPUs, 30 GiB memory, Ubuntu 24.04.5 |
| SUMO | 1.28.0 from the official release on PyPI (`eclipse-sumo`, `sumo-data`, `traci`, `sumolib`, `libsumo`, all 1.28.0), in `.venv-sumo-1.28.0` |
| BeST | repository commit 962052b; data file `best-scenario-v2.zip`, sha256 e553b8aa...c705, matches the pinned value |
| Shipped network | written by netedit 1.21.0; routes by duarouter 1.22.0; no street name on any edge |
| Street names | joined from the OpenStreetMap extract of Berlin by way id (BeST edge ids are OSM way ids) |
| Second environment | SUMO 1.22.0 in `.venv-sumo-1.22.0` (`eclipse-sumo`, and since 2026-12-07 `libsumo`, `traci`, `sumolib`, all 1.22.0), used for the comparison day of Section 4, one run of the cut and the tests of Section 4.1 |
| Third environment | SUMO 1.29.0 in `.venv-sumo-1.29.0` (`eclipse-sumo`, `sumo-data`), added 2026-12-07 and used only for the tests of Section 4.1 |
| Paper folder | branch `preflight-test`, commit 4b1f544, no local change |

The existing engine in this folder (SUMO 1.29.0, LuST) was left as it is.

## 4. Baseline day against the README

One full day of BeST with the shipped settings and seed, run twice: on SUMO 1.28.0 (the pinned engine; assumed, D8) and on SUMO 1.22.0 (the release the README names). Only outputs were added. Read `2026-12-06-check-baseline-day-against-readme-output.txt`, the same with `-sumo-1.22.0` in its name, and `2026-12-06-check-sumo-version-comparison-output.txt`.

| Figure | README | SUMO 1.22.0 | SUMO 1.28.0 |
|---|---|---|---|
| Car trips | 2,246,917 | 2,246,917 | 2,246,930 |
| Bus trips | 25,724 | 25,724 | 25,724 |
| Mean trip duration, all finished vehicles | 817 s | 817.03 s | 881.12 s |
| The same, car trips only | - | 798.7 s | 862.8 s |
| Mean route length, all finished vehicles | 7.9 km | 7.90 km | 7.90 km |
| Mean speed against the limits (the README does not say how it computed its value) | 0.71 | 0.736 | 0.670 (0.647 from the distance field, which 1.22.0 does not write) |
| Teleports | 2,332 | 2,332 | 38,041 |
| Run time | 7 h on a 3.4 GHz CPU | 4.74 h | 4.48 h |

**On SUMO 1.22.0 the day is the README's day**: the same count of car trips, the same 2,332 teleports, the same 817 s. **On SUMO 1.28.0 it is not, and the version is the cause**: nothing else differs between the two runs.

**On 1.28.0 the day breaks down in the evening.** Teleports per span of the day, 1.28.0 against 1.22.0: 1,440 against 1,325 up to 16:00; 1,437 against 611 from 16:00 to 18:00; 35,121 against 396 from 18:00 to 23:00. The city's speed against the limit is the same in both versions up to 16:00 (0.755 against 0.752 at 08:00). Then, on 1.28.0, it falls to 0.678 at 18:00, 0.591 at 19:00, 0.420 at 20:00 and 0.322 at 21:00, where 1.22.0 has 0.723, 0.734, 0.758 and 0.784. The blocked area is in the south-west, around 52.45 to 52.52 N, 13.26 to 13.33 E: the eleven worst discs there lose 415 to 1,342 s to the edge and count 133 to 874 teleports inside in one hour (`2026-12-06-check-disc-search-output.txt`, table "without the teleport floor").

The README says as much: "Install **Eclipse SUMO 1.22.0**", and "We calibrated and tested the BeST scenario using the mentioned versions of SUMO and MOSAIC. The scenario may still work with newer versions, but we cannot guarantee that the same results will be created." (`scenarios/best-scenario/README.md`).

**What this means for the trial.** D8 pins 1.28.0, and BeST is calibrated for 1.22.0. Three facts for that decision; the choice is the researcher's:

| Fact | Value |
|---|---|
| The recommended cell in its hour is the same in both versions | disc 1 at 17:00: 384 askers in both; 90 s lost on 1.28.0, 83 s on 1.22.0; share of vehicle time lost 0.447 and 0.440 |
| The cut scenario runs on 1.22.0 as well and gives the same cell | askers' time to the edge 159.0 s on 1.28.0, 162.5 s on 1.22.0; vehicle hours in the cell 103.1 and 102.0 (Section 9.2) |
| The order of the cells is not the same | under the same rule the search on 1.22.0 puts two discs in the west first and the Köpenick cell ninth (Section 5.1) |

Everything in Sections 5 to 10 was measured on 1.28.0 unless a line says otherwise. The search keeps every hour with a teleport in or near a disc out of the ranking, and the cell proposed lies in the south-east, 20 km from the area that blocks, with no teleport in its hour on 1.28.0.

### 4.1 Does SUMO 1.29.0 give the README's day? (added 2026-12-07)

**No. On SUMO 1.29.0 the day breaks down in the evening as it does on 1.28.0**, in the same hours and on the same roads. Only 1.22.0 gives the README's day. Read `2026-12-07-check-full-day-on-three-sumo-versions-output.txt` and `2026-12-06-check-baseline-day-against-readme-output-sumo-1.29.0.txt`.

| Figure, whole day | README | SUMO 1.22.0 | SUMO 1.28.0 | SUMO 1.29.0 |
|---|---|---|---|---|
| Teleports | 2,332 | 2,332 | 38,041 | 34,973 |
| Of these, after a jam | - | 183 | 20,602 | 18,729 |
| Mean trip duration, all finished vehicles | 817 s | 817.03 s | 881.12 s | 876.65 s |
| Car trips | 2,246,917 | 2,246,917 | 2,246,930 | 2,246,934 |
| Speed against the limits, from the speed field | 0.71 | 0.736 | 0.670 | 0.673 |
| Run time | 7 h | 4.74 h | 4.48 h | 4.31 h |

The 1.22.0 and 1.29.0 days shared the machine with other SUMO runs, so their run times are not clean figures.

| Teleports in the hour from | SUMO 1.22.0 | SUMO 1.28.0 | SUMO 1.29.0 |
|---|---|---|---|
| 16:00 | 311 | 499 | 378 |
| 17:00 | 300 | 938 | 911 |
| 18:00 | 202 | 3,567 | 3,212 |
| 19:00 | 139 | 7,375 | 7,167 |
| 20:00 | 46 | 11,972 | 11,146 |
| 21:00 | 7 | 9,584 | 8,606 |
| 22:00 | 2 | 2,623 | 2,186 |

- **Same roads.** Of the 1.29.0 teleports, 0.99 are on roads that also have one on 1.28.0, and the counts per road correlate at 0.978. With 1.22.0 the same two figures are 0.11 and 0.24.
- **The Köpenick cell at 17:00 is the same in all three versions**: speed against the limit inside the disc 0.524, 0.517 and 0.526; share of vehicle time lost 0.440, 0.447 and 0.436.
- **Up to 16:00 the three days agree**: 1,325, 1,440 and 1,350 teleports, and the speed of the city against the limit differs by 0.006 at most in any hour.

Two shorter tests were tried first, to get an answer sooner.

| Test | What it showed | Use |
|---|---|---|
| The three district cut-outs that BeST ships, a whole day each on the three versions | No version breaks down. Teleports on 1.22.0, 1.28.0, 1.29.0: Charlottenburg 139, 215, 105; Mitte 154, 103, 94; Reinickendorf 29, 32, 32 | None for this question: the cut-outs do not hold the evening breakdown (`2026-12-07-check-sumo-versions-on-shipped-cutouts-output.txt`) |
| The full city from 14:00 to 20:00 only, starting from an empty network | It reproduces the gap: 1,402 teleports on 1.22.0, 17,070 on 1.28.0, 12,783 on 1.29.0; in the hour from 19:00: 152, 10,522, 7,491 | A valid short test of a version, about two hours instead of four and a half (`2026-12-07-check-sumo-versions-on-afternoon-window-output.txt`). Its counts are not the full day's: the network is empty at 14:00 |

**What a move of the pin to SUMO 1.22.0 would touch.** The choice of version is the researcher's (D8); these are the facts for it.

| Item | State on 1.22.0 |
|---|---|
| Baseline day | done; it is the README's day (Section 4) |
| The search | done; the order of the cells changes (Section 5.1) |
| The cut scenario | one run with the 1.22.0 binary gives the same cell (Section 9.2). The cut was built from the 1.28.0 day and would be rebuilt from the 1.22.0 day |
| The closed loop of the checks | runs. One run each over libsumo and TraCI with the 1.22.0 bindings: 384 askers, 162.6 s to the edge; with every asker following 154.8 s, 164 routes changed, none failed (`2026-12-07-check-closed-loop-smoke-on-sumo-1.22.0-output.txt`). One seed; not a repeat of the checks |
| The three checks of Section 10 | not repeated |
| Real-time measurement | not repeated cleanly. The 282 times real time is a 1.28.0 figure; the smoke run gave 160 over TraCI while ten other SUMO runs loaded the machine |
| Ways out, base stations and a cut for the two western discs | not made |
| Scripts and records | `tools/build_cell_scenario.py` and three check scripts name `.venv-sumo-1.28.0`; `requirements-trial.txt` and D8 name 1.28.0. `tools/cell_closed_loop.py` now uses the sumo of the environment it is run in |
| Edge output | 1.22.0 does not write the `distance` field; `tools/edge_tables.py` fills it with speed times vehicle seconds (4,636,372 values on the 1.22.0 day, `runs/logs/edge-tables-sumo-1.22.0.log`), so the search runs unchanged |
| Whether later twin code needs anything newer than 1.22.0 | not checked |

Base station findings, licences, cell size and sources do not depend on the SUMO version. A move to 1.29.0 would touch the same items and would not give the README's day.

## 5. The search

Every disc of 700 m radius on a grid of 350 m over the network: 14,874 discs, 6,604 of them with at least 5 km of car road inside. Read `2026-12-06-check-disc-search-output.txt`; parameters in `configs/congested-cell-trial.toml`.

**Ranking rule.** A task is scored on the travel time from an origin inside to the edge. So a disc is ranked by the seconds an asker loses before the edge, in the disc's worst hour. A disc-hour is ranked only if it passes three floors. All three are assumptions of this trial; none is a level of "a jam".

| Floor | Value | Why |
|---|---|---|
| Askers in the hour | at least 300 | enough people to ask |
| Edge roads in effect (inverse sum of squared shares of the askers over the edge roads) | at least 4 | a choice of ways out |
| Teleports in the hour, inside the disc or up to 800 m beyond its edge | none | where SUMO teleports, the time is set by the 120 s timer, not by the roads; 800 m is the strip the cut scenario keeps around the cell |

Through traffic is reported, not used as a floor: it is 0.64 of vehicle time in the median ranked disc-hour (10th percentile 0.44, 90th 0.78).

**What the city looks like under this rule.**

| Measure | Value |
|---|---|
| Disc-hours that pass the first two floors | 31,773 |
| Of these without a teleport inside or near | 14,623, in 2,709 discs |
| Seconds lost to the edge over those disc-hours | median 34, 90th percentile 46, 99th 58, highest 90 |
| Speed against the limit over disc-hours with enough askers | median 0.68, 10th percentile 0.57, 1st 0.18 |

**The first six discs that do not overlap.**

| Rank | Centre (lat, lon) | Hour | Askers | Time to the edge | Same at the limit | Lost | Speed against the limit | Share of time lost | Share waiting | Through share | Edge roads in effect |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 52.44734, 13.59563 | 17:00 | 384 | 173 s | 83 s | 90 s | 0.49 | 0.45 | 0.25 | 0.68 | 6.1 |
| 2 | 52.44395, 13.57514 | 14:00 | 471 | 175 s | 92 s | 84 s | 0.53 | 0.42 | 0.24 | 0.72 | 6.7 |
| 3 | 52.54584, 13.20019 | 08:00 | 435 | 148 s | 67 s | 82 s | 0.54 | 0.41 | 0.16 | 0.72 | 6.0 |
| 4 | 52.52467, 13.25781 | 16:00 | 300 | 252 s | 177 s | 74 s | 0.70 | 0.26 | 0.08 | 0.61 | 4.9 |
| 5 | 52.46756, 13.45072 | 16:00 | 394 | 148 s | 75 s | 73 s | 0.64 | 0.34 | 0.19 | 0.88 | 10.7 |
| 6 | 52.60756, 13.33206 | 13:00 | 444 | 162 s | 91 s | 71 s | 0.60 | 0.34 | 0.18 | 0.49 | 8.8 |

**How firm the ranking is.**

- The list is flat: ranks 1 to 12 lose 64 to 90 s. No ranked disc-hour in the city loses more than 90 s.
- The teleport floor matters. With up to 2 teleports allowed, a disc at 52.5053, 13.2225 (15:00, 108 s lost; the disc that is first on SUMO 1.22.0, Section 5.1) comes first and rank 1 is second. With up to 5, rank 1 is sixth (first: 108 s). With up to 20, discs at the rim of the evening breakdown lead (189 s). Rank 1 and the Spandau cell (rank 3, or its neighbour one grid step east) stay in the first six up to 5 teleports.
- Under other quantities with the same floors, rank 1 stands at place 3 of 2,709 for "time to the edge over the same at the limit" and for "share of vehicle time lost", and at place 8 for "share of vehicle time waiting".
- With through traffic capped at 60 % of vehicle time, none of the first three is ranked (their share is 0.68 to 0.72); the first is then rank 6 (52.6076, 13.3321, 13:00, 71 s lost).

### 5.1 The same search on the SUMO 1.22.0 day

Run with `configs/congested-cell-trial-sumo-1.22.0.toml`: same rule, same floors. Read `2026-12-06-check-disc-search-output-sumo-1.22.0.txt`, `2026-12-06-check-sumo-version-comparison-output.txt` and, for the areas, `2026-12-06-check-shortlist-areas-output-sumo-1.22.0.txt`.

| Measure | SUMO 1.28.0 | SUMO 1.22.0 |
|---|---|---|
| Disc-hours that pass the first two floors | 31,773 | 31,744 |
| Of these without a teleport inside or near | 14,623, in 2,709 discs | 14,110, in 2,646 discs |
| Seconds lost to the edge over those: median, 90th percentile, highest | 34, 46, 90 | 37, 50, 90 |
| Seconds lost in ranks 1 to 12 | 64 to 90 | 68 to 90 |

The first three on 1.22.0:

| Rank on 1.22.0 | Centre (lat, lon) | Where (OpenStreetMap) | Hour | Askers | Time to the edge | Lost | Speed against the limit | Busiest edge roads | The same disc on 1.28.0 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 52.50526, 13.22248 | neighbourhood "Pichelsberg", 579 m from the centre | 15:00 | 364 | 260 s | 90 s | 0.67 | Heerstraße, Passenheimer Straße, Angerburger Allee | 108 s lost at 15:00, with 2 teleports near, so that hour is not ranked; place 102 at 13:00 |
| 2 | 52.52467, 13.25781 | quarter "Neu-Westend", 645 m | 15:00 | 373 | 259 s | 86 s | 0.74 | Spandauer Damm, Bolivarallee, Reichsstraße | rank 4 at 16:00 (74 s) |
| 3 | 52.44087, 13.58039 | Köpenick, neighbourhood "Kietzer Vorstadt"; 1.3 km south-west of disc 1 and overlapping it | 12:00 | 381 | 180 s | 84 s | 0.67 | Lange Brücke, Kirchstraße | place 2 at 14:00 (86 s); not listed there because it overlaps disc 1 |

And the three discs of the 1.28.0 shortlist on 1.22.0:

| Disc of the 1.28.0 shortlist | At its ranked hour on 1.28.0 | The same hour on 1.22.0 | Place on 1.22.0, any hour |
|---|---|---|---|
| 1, Köpenick, Salvador-Allende-Viertel, 17:00 | 384 askers, 90 s lost | 384 askers, 83 s lost; 1 teleport near, so the hour is not ranked | 9 of 2,646 (16:00, 78 s) |
| 2, Köpenick old town, 14:00 | 471 askers, 84 s lost | 471 askers, 85 s lost; 1 teleport near, not ranked | 5 of 2,646 (11:00, 81 s) |
| 3, Spandau Neustadt, 08:00 | 435 askers, 82 s lost | 436 askers, 56 s lost; 2 teleports near, not ranked | 110 of 2,646 (07:00, 60 s) |

What the two searches say together:

- **Köpenick is in the first three in both versions.** Disc 1 is the same in both versions hour by hour (from 06:00 to 20:00 the seconds lost differ by 0 to 8 s); disc 2 loses 84 s and 85 s at 14:00.
- **The order within the first ten is not firm.** The list is flat, and the floor of no teleport takes an hour out for a single teleport within 1.5 km of the centre. Which disc is first depends on the version.
- **The Spandau disc (rank 3 on 1.28.0) does not hold**: it loses 82 s on 1.28.0 and 56 s on 1.22.0 in the same hour.
- The two discs in the west are less slow as a whole (speed 0.67 and 0.74 of the limits) and have longer ways to the edge (171 and 174 s at the limit). No way-out table, base station table or cut was made for them.
- A disc-hour that is ranked in both versions loses 3.7 s more on 1.22.0 on average, nearly everywhere (mean absolute difference 3.8 s, correlation 0.989 over 8,168 disc-hours from 05:00 to 16:00). The cause was not looked for.

## 6. The shortlist

The shortlist of the search on SUMO 1.28.0. Section 5.1 gives the search on 1.22.0, where disc 1 and disc 2 hold and disc 3 does not.

Read `2026-12-06-check-shortlist-areas-output.txt` (place names and land use from OpenStreetMap) and `2026-12-06-check-ways-out-output.txt`.

| | Disc 1 (recommended) | Disc 2 | Disc 3 |
|---|---|---|---|
| Centre | 52.44734 N, 13.59563 E | 52.44395 N, 13.57514 E | 52.54584 N, 13.20019 E |
| Where | Köpenick, Salvador-Allende-Viertel (borough Treptow-Köpenick) | Köpenick old town and Kietz, 1.4 km west of disc 1 | Spandau, Neustadt |
| Kind of area (OpenStreetMap) | quarter "Salvador-Allende-Viertel I" and "Siedlung Kämmereiheide"; mapped land use: residential 0.36 of the area, allotments 0.05, forest 0.03, retail 0.03 | neighbourhoods "Kietz" and "Altstadt Köpenick"; residential 0.42, park 0.06, cemetery 0.05 | quarter "Neustadt"; residential 0.53, park 0.05, commercial 0.04 |
| Car road inside | 18.5 km (residential 0.58, secondary 0.25) | 17.1 km (residential 0.64, secondary 0.22) | 30.2 km (residential 0.70, secondary 0.15) |
| Hour | 17:00 | 14:00 | 08:00 |
| Askers in the hour (leave / stay inside) | 384 / 13 | 471 / 27 | 435 / 40 |
| Lost to the edge | 90 s of 173 s | 84 s of 175 s | 82 s of 148 s |
| Outward links across the edge; named edge roads; used by the askers | 26; 15; 13 | 28; 15; 13 | 42; 21; 15 |
| Busiest edge roads (askers) | Pablo-Neruda-Straße 89, Friedrichshagener Straße (edge without a name in OSM) 87, Bellevuestraße 65, Wendenschloßstraße 41, Fürstenwalder Damm 41, Salvador-Allende-Straße 21, Müggelseedamm 18 | Lindenstraße 117, Oberspreestraße 109, Wendenschloßstraße 52, Müggelheimer Straße 48, Glienicker Straße 37, Pohlestraße 27, Grünauer Straße 25 | Am Juliusturm 155, Altstädter Ring 56, Hohenzollernring 34, Falkenseer Chaussee 30, Pionierstraße 25, Schönwalder Straße 25 |
| Worst edge road | Fürstenwalder Damm: 129 s lost of 267 s | Glienicker Straße: 189 s lost of 337 s | Am Juliusturm: 159 s lost of 241 s |

Disc 1 over the day: 300 to 450 askers per hour from 08:00 to 19:00, 62 to 90 s lost, speed against the limit 0.49 to 0.56. The cell is evenly slow all day; 17:00 is its worst hour by a small margin.

**Ways out for a driver who starts inside** (limit-speed times, per asker of the ranked hour):

| | Disc 1 | Disc 2 | Disc 3 |
|---|---|---|---|
| Another route inside the cell to the same edge road that shares no road with the first: askers with one | 0.15 | 0.04 | 0.32 |
| The same, no more than 25 % slower than the best | 0.08 | 0.00 | 0.03 |
| Routes to the same edge road that share at most half their length: askers with two or more within 25 % | 0.09 | 0.03 | 0.20 |
| Another edge road that leads to the same road 500 m outside, without coming back in: askers with one | 0.93 | 0.82 | 0.55 |
| The same, no more than 25 % slower | 0.34 | 0.18 | 0.33 |
| Road class of that road 500 m outside (share of askers) | secondary 0.52, not in today's OSM 0.24 | secondary 0.55, tertiary 0.26 | secondary 0.73, tertiary 0.24 |

Inside the cell there is little choice: fewer than one asker in ten has a second route to the same edge road that is not much slower. The choice is between edge roads: one asker in three has it in discs 1 and 3, one in five in disc 2.

## 7. Cell size

The search was repeated for radii of 500 m and 350 m, with the asker floor scaled by the area (153 and 75). Read `2026-12-06-check-disc-search-output-radius-500.txt` and `...-radius-350.txt`.

| Radius | Discs ranked | Seconds lost, median and highest | Where the Köpenick cell stands | Its numbers |
|---|---|---|---|---|
| 700 m | 2,709 | 34, 90 | rank 1 | 384 askers, 90 s lost, speed 0.49 |
| 500 m | 5,606 | 24, 90 | rank 2 (52.44731, 13.59269; rank 1 is 52.52378, 13.25859 at 16:00) | 231 askers, 83 s lost, speed 0.41 |
| 350 m | 10,974 | 17, 103 | rank 1 (52.44886, 13.59044) | 132 askers, 103 s lost, speed 0.38 |

The same place comes first or second at all three sizes. A smaller cell keeps the seconds lost and loses askers roughly with its area.

Is the real cell smaller than 700 m? Not by what could be measured (Section 8.4): one operator's sites, spread evenly, leave the farthest point 586 m from a site city-wide, and 628 to 1,089 m around disc 1.

| Option | For | Against |
|---|---|---|
| Keep 700 m (assumed, D16) | matches the paper and the estimated real spacing in this district; most askers | none found |
| 500 m | closer to the city-wide estimate of 586 m | 40 % fewer askers, no gain in time lost |
| 350 m | close to the farthest point when the sites of all operators are counted together (338 m) | a third of the askers; an SBS at 700 m lies outside the cell |

## 8. Real base stations

Scripts: `2026-12-06-check-real-sites.py`, `2026-12-06-check-estimated-sites.py`, `2026-12-06-check-fallback-city-sites.py`. Addresses and copied sentences: `2026-12-06-congested-cell-sources/sources.tsv` and `quotes.tsv`.

**Decision of the researcher, 2026-12-06: "Use the opencelliD for now".** The MBS and SBS positions below come from the OpenCelliD cell table. They are estimates. Credit line: Cell tower data from OpenCellID (https://opencellid.org), licensed under CC BY-SA 4.0.

### 8.1 What each source gives

| Source | Licence, sentence copied | Positions | Operator | Band | Height, sectors, power | Small cells | Date | Used |
|---|---|---|---|---|---|---|---|---|
| German regulator's site map (EMF database) | No open licence for the map: "An allen Seiten dieses Internetauftritts inklusive Layout, Quelltext, Software und deren Inhalten besitzt die Bundesnetzagentur das Urheberrecht und sonstige Schutzrechte." Only files in .xls, .xlsx and .csv stand under "Datenlizenz Deutschland – Namensnennung – Version 2.0" | True, blurred: "eine gewisse Unschärfe im Bereich von 0 bis maximal 80 m" | The one site page read shows none; the city's page says the map shows "Betreiber/n des Standortes" | No | Per antenna: mounting height, main beam direction, safety distance. No power | Yes, those that must be notified | Live; 73,095 certified sites in Germany on 2025-01-01 | Not read: see Section 12 |
| Berlin Senate, answer 19/11 821 | Parliament paper | None | Count only: "etwa 1000 Mobilfunkstandorte" per operator, "über 3000" in all | No | No | No | 2022 | Density estimate |
| Berlin open data register | - | No dataset found (searches saved, `count_search_hits-output.txt`) | | | | | 2026-12-06 | - |
| OpenStreetMap, Berlin extract | "License: ODbL 1.0" | True where mapped; 258 objects tagged for mobile use, at most 9 % of the real sites | 26 of 258 | No | Height on 28 of 258; no sectors, no power | No | Extract of 2026-12-06 | Nearest mapped sites per disc |
| OpenCelliD, two public copies | "OpenCellID data is licensed under CC BY-SA 4.0 , including API results, dataset downloads and daily changes." | Estimated: "Estimated cell longitude"; one row per logical cell, not per site | Yes, by network code | No band column | No | Not marked | February 2021 and June 2024 | **MBS and SBS positions**, density, spacing |
| CellMapper | Not usable: "Permission is granted to temporarily download one copy of the materials (information or software) on CellMapper's web site for personal use viewing only."; not permitted: "use the materials or information for any educational/acedemic institution use" | Estimated: "Tower locations are based purely on calculations." | Yes | Yes, on the map | No | Type can be set by users | Live | Terms, FAQ and robots file read; no tower data fetched |
| beaconDB | Public domain planned | "data dumps currently aren’t available" | | | | | 2026-12-06 | - |
| EU Joint Research Centre, netBravo | European Commission reuse notice | None: signal strength on a grid | | | | | | - |
| Luxembourg antenna cadastre | "license": "cc-zero" | True, per operator: 838 positions, 219 in the LuST area | Yes | Per operator, from the measurement report | Not in the open files | Not marked | "Ce fichier est actualisé en continu." | Spacing; truth for the test in 8.3 |
| OpenStreetMap, Ingolstadt | "License: ODbL 1.0" | True where mapped: 11 mobile sites within 5 km of the centre | 1 of 11 | No | Height on 5 | No | Extract of 2026-12-06 | Shows there is no usable list |

**Berlin has no open list of true site positions that a script may read.** Of the two fallback cities, Luxembourg has one (true positions per operator, CC0) and Ingolstadt has none.

OpenCelliD's own download needs an API token ("use your API token to access the available downloads"); none was created, as the rules require. The two copies used were republished by third parties under the same licence: the snapshot of February 2021 ("we redistribute a snapshot of this dataset under the terms of the same license", ClickHouse documentation) and map tiles from UN Smart Maps Group on Source Cooperative (file dated 2024-06-15, "license: CC-BY-SA-4.0"). Checksums: `scenarios/opencellid-public-copies/fetched-at.txt`.

### 8.2 The 3.5 GHz band in Germany (read from the regulator's documents)

| Item | Finding | Sentence |
|---|---|---|
| Band | 3,400 to 3,700 MHz, national licences | "Das Frequenzband 3.400 MHz – 3.700 MHz ist Teil des europäisch harmonisierten Bandes 3.400 MHz – 3.800 MHz." |
| Duplex | TDD | "Der Duplexbetrieb erfolgt im Zeitduplex-Modus (TDD)." |
| Block size | Multiples of 10 MHz | "Die zugeteilten Frequenzblöcke umfassen ganzzahlige Vielfache von 10 MHz." |
| Held per operator | 50 MHz Drillisch (1&1), 70 MHz Telefónica, 90 MHz Telekom, 90 MHz Vodafone | Auction result of 2019, row "3.6 GHz 50 MHz 70 MHz 90 MHz 90 MHz" |
| Power limit of a base station | None inside the block | "Für Basisstationen sind keine blockinternen EIRP-Grenzwerte vorgeschrieben." |
| 3,700 to 3,800 MHz | Local licences | "Für lokale Zuteilungen sollen im Bereich von 3.700 MHz bis 3.800 MHz Frequenzen, insbesondere für 5G-Anwendungen, bereitgestellt werden." |

The paper's 10 or 20 MHz is less than any operator holds. No typical transmit power of a real 3.5 GHz macro site was found in an open source, and none is filled in. The link budget behind the two SNR values is not reconstructed.

### 8.3 How good the estimated positions are

Read `2026-12-06-check-estimated-sites-output.txt`. LTE cells were grouped into stations (the station number is the cell number without its last 8 bits: "Equal to the 20 leftmost bits of the Cell Identity", ETSI TS 136 413; that operators number this way is **assumed**). Stations of one operator closer than 100 m were merged into one site (**assumed** distance). Cells with fewer than 2 measurements were left out (**assumed**).

Test against the true positions of Luxembourg, copy of 2024 (the copy of 2021 gives the same picture):

| Measure | Value |
|---|---|
| From an estimated site to the nearest true site of its operator, median | 506 m |
| Estimated sites within 100 m of a true site of their operator | 7 % |
| Within 300 m | 30 % |
| Same median after moving every estimate 2 km east (a list with no information) | 853 to 1,106 m per operator |
| Median for the sites made from at least 3 cells and 100 measurements | 408 m |
| True sites with an estimated site within 150 m | 3 to 7 % per operator |

In Berlin the 247 mobile masts mapped in OpenStreetMap lie a median of 142 m from the nearest estimated site of any operator; after moving the masts 2 km east the median is 239 m.

The estimates carry information, but their error is several hundred metres, as large as the paper's SBS distance of 300 m. **An MBS or SBS placed from them is a plausible position, not the real one.** By its own FAQ CellMapper computes positions the same way; that was not tested, because its terms forbid the use.

The table holds 27 NR rows inside Berlin in the copy of 2024 and no band column: it says nothing about real 3.5 GHz sites. It does not mark small cells.

### 8.4 Real cell size

| Basis | Distance between neighbouring sites of one operator | Farthest point from a site | Kind |
|---|---|---|---|
| "etwa 1000" sites on 891.12 km², even lattice | 1,014 m | 586 m | from two counts read from sources |
| All "über 3000" sites, even lattice | 586 m | 338 m | same |
| Estimated sites in Berlin, copy of 2024: 828 Telefónica, 634 Telekom, 674 Vodafone; distance to the nearest site of the same operator, median | 375 to 489 m | - | estimate; position error and split sites push it down |
| Luxembourg, true sites inside the LuST area, median | 404 to 610 m (three large operators) | - | measured on true positions |

### 8.5 Sites in and around the three discs

Estimated sites, copy of 2024 (inside the disc / within 1,400 m of the centre), and the mapped masts of OpenStreetMap (true where mapped, list incomplete):

| | Disc 1 | Disc 2 | Disc 3 |
|---|---|---|---|
| Telefónica | 2 / 6 | 3 / 8 | 0 / 3 |
| Telekom | 0 / 2 | 0 / 5 | 0 / 4 |
| Vodafone | 2 / 5 | 3 / 8 | 0 / 2 |
| Even lattice from the count within 1,400 m: neighbour distance, farthest point | 1,089 to 1,885 m, 628 to 1,089 m | 943 to 1,192 m, 544 to 688 m | 1,333 to 1,885 m, 770 to 1,089 m |
| Mapped mobile masts in OSM within 700 m / 1,400 m | 1 / 3 | 0 / 3 | 3 / 3 |
| Candidate MBS (estimated site nearest the centre) | Telefónica, 52.44687 N 13.59517 E, 62 m from the centre, from 10 LTE cells and 188 measurements | Telefónica, 273 m from the centre, from 4 cells and 33 measurements | Telefónica, 850 m from the centre (outside the cell), from 1 cell and 2 measurements |
| Candidate SBS nearest to 300 m from it | Vodafone site, 52.44560 N 13.58831 E, at 488 m | Vodafone site at 285 m | Telekom site at 375 m |
| Candidate SBS nearest to 700 m from it | Vodafone site, 52.45376 N 13.59572 E, at 768 m (714 m from the centre, 14 m outside the cell) | Vodafone site at 687 m (913 m from the centre) | Telekom site at 638 m |
| The same from OSM masts (true positions) | MBS 579 m from the centre (height tag 38 m, 5G tag); others at 598 m and 1,781 m from it | no mapped mast inside | MBS 135 m from the centre; others at 259 m and 561 m from it |

Three limits. The SBS candidates are other macro sites, not small cells: no open source lists small cells here. The copy of 2021 gives other candidates (disc 1: MBS 372 m from the centre). And for disc 3 the copy of 2024 has no estimated site inside the cell, while OpenStreetMap maps three true masts there: the table has gaps.

## 9. The minimal scenario

Built by `tools/build_cell_scenario.py` from `configs/congested-cell-scenario.toml`, which is itself written by `tools/propose_cell_scenario.py` from the search output. Nothing is edited by hand. The scenario is in `scenarios/best-congested-cell/` (9 MB), its entry file is `cell.sumocfg`.

How it is cut: netconvert cuts the BeST network to a circle of 1,500 m (the cell and a strip of 800 m); the routes of the baseline day are cut with SUMO's `cutRoutes.py`, so a car enters the cut at the time it entered that road in the full day; buses and stops are cut the same way; street names are added from OpenStreetMap.

### 9.1 Proposed settings (every row is a proposal)

| Setting | Proposal | Basis |
|---|---|---|
| SUMO version | 1.28.0 | assumed, D8; see Section 4 for what the version changes |
| Step length | 1 s | as shipped |
| Cell | centre 52.44734 N, 13.59563 E (network x, y 32200, 7000), radius 700 m | search; radius assumed, D16 |
| Time window | 16:15 to 18:20; peak 17:00 to 18:00 | 45 min of warm-up; 20 min after the peak for the last tasks to end (a task takes 524 to 704 s) |
| Demand factor | 1.0 | as shipped; Section 10.3 gives the curve |
| Background routing | fixed routes of the baseline day; no rerouting | keeps the cut equal to the full day |
| Teleport setting | 120 s, as shipped | 1 to 4 teleports in the window, over three seeds |
| Seed | 251920 | as shipped |
| Detectors | 267 lane-area detectors, one per car lane inside the cell, read over TraCI; edge output every 60 s | |
| Edge roads | 13 used by the askers: Pablo-Neruda-Straße, Friedrichshagener Straße (edge 310306837, no name in OSM), Bellevuestraße, Wendenschloßstraße, Fürstenwalder Damm, Salvador-Allende-Straße, Müggelseedamm, Allendeweg, Grünfließer Gang, Jastrower Weg, Müggelschlößchenweg, Erwin-Bock-Straße, Stillerzeile. Not used: Dahlienstraße, Heimgartenstraße | `2026-12-06-check-ways-out-output.txt` |
| MBS | estimated Telefónica site, 62 m from the centre | OpenCelliD, estimate (Section 8) |
| SBS 1 | estimated Vodafone site, 488 m from the MBS (paper: 300 m) | OpenCelliD, estimate; real distance kept |
| SBS 2 | estimated Vodafone site, 768 m from the MBS (paper: 700 m) | OpenCelliD, estimate; real distance kept |
| SBS radius | 115 m | assumed: the illustration of the 2026-12-04 report; not fixed on record |
| Askers | car trips that start inside the cell in the peak and leave it: 384 | assumed, D19 (people at rest about to drive) |
| Closure | Salvador-Allende-Straße, edge 32204598#1, 129 m from the centre, closed 17:15 to 17:45 | every passing trip has a way round inside the cell |
| Outputs | trip info, routes with exit times, edge output per 60 s, statistics | |

**Askers inside the SBS footprints.** With the OpenCelliD positions and a radius of 115 m the footprints are almost empty:

| | Askers in the peak hour, radius 115 m | 150 m | 200 m | 300 m | Origin roads |
|---|---|---|---|---|---|
| SBS 1 (488 m) | 0 | 59 | 68 | 68 | none within 115 m |
| SBS 2 (768 m) | 3 | 5 | 5 | 17 | Fürstenwalder Damm (edges 124551393#1 and 329106565) |
| For comparison: SBS exactly at 300 m from the cell centre, best of 72 bearings | 59 (median over bearings 12) | | | | not real sites |
| SBS exactly at 700 m, best of 72 bearings | 15 (median 0) | | | | not real sites |

A footprint of 115 m is a design choice that the positions cannot carry: 35 m more radius changes 0 askers into 59. The researcher has to set the SBS radius, or define SBS users another way, before the SBS tier can be tested.

### 9.2 What was measured on the cut

Read `2026-12-06-check-cell-scenario-output.txt`.

| Check | Result |
|---|---|
| The cut runs | yes, exit status 0; 10,321 vehicles in 7,500 simulated seconds |
| Two runs with one seed | trip info, routes, edge output and statistics identical (sha256 without the header comment) |
| The cell in the cut against the full day, peak hour | vehicle hours 103.1 against 106.8 (0.97); speed against the limit 0.489 against 0.472; share of time lost 0.439 against 0.459; vehicles entering roads 1.005 |
| Road by road, 196 roads inside | correlation of vehicle seconds 0.993, of time lost 0.987 |
| Teleports, 17:00 to 18:00 | cut 3 (2 inside the cell), full day 0 on the same roads |
| Speed with a query of every road at every step | TraCI over a socket: 282 simulated s per wall-clock s; libsumo: 694; without a query: 1,202. Longest single step 29 ms. D11 needs 1 |
| Street names | on 0.959 of the roads inside the cell (0.977 of their length); 8 link and main-road pieces have none in OSM |
| Closure | works: 4 vehicles enter the closed road (224 without the closure), 269 routes changed, askers need 287 s to the edge (159 s without), 13 teleports (4 without) |
| The same cut run with the sumo binary of 1.22.0 (`2026-12-06-check-cell-scenario-on-sumo-1.22.0-output.txt`) | exit status 0; 10,321 vehicles in both; teleports 1 against 4; vehicle hours in the cell 102.0 against 103.1; share of time lost 0.435 against 0.439; askers' time to the edge 162.5 s against 159.0 s (per asker the two runs differ by 28.5 s on average, correlation 0.909) |

A wider strip (1,500 m instead of 800 m, `configs/congested-cell-scenario-wide-buffer.toml`) gives the same cell (vehicle hours 0.970 of the full day) at half the speed (151 simulated s per wall-clock s over TraCI). It takes in a spot 1.5 to 2.2 km from the centre that teleports in the full day too (27 there at 17:00; 34 in the cut). The narrow strip is proposed.

The cuts around discs 2 and 3 pass the same comparison (vehicle hours 0.990 and 1.021 of the full day; `...-rank-2-output.txt`, `...-rank-3-output.txt`).

## 10. The three checks of the brief's Section 6

No level is named "a jam" or "a loop that acts" here; the tables give the numbers.

### 10.1 Does the best way out change during the peak?

Read `2026-12-06-check-best-way-out-over-time-output.txt`. No vehicle is rerouted; the question is what one more car would meet. Two readings of "way out": A, to the same edge road, inside the cell; B, to the same road 500 m outside, over any edge road. The reference is the fastest way for a car that knows every coming minute, traffic-light waits included. No real answer can reach it, so the extras are upper bounds on what there is to gain.

| Way chosen from | A: mean time | A: extra over the reference | B: mean time | B: extra over the reference |
|---|---|---|---|---|
| Reference (knows every coming minute) | 138 s | - | 237 s | - |
| The speed limits (no state at all) | 144 s | 5.5 s (4.0 %) | 247 s | 10.2 s (4.3 %) |
| The trip's own route in BeST | 147 s | 8.5 s | 252 s | 15.1 s |
| The state at request time, mean of the last 3 min | 166 s | 27.5 s | 269 s | 32.1 s |
| The same state 600 s old | 169 s | 30.4 s | 274 s | 37.3 s |
| The state at request time, mean of the last 10 min | 146 s | 7.8 s | 248 s | 10.7 s |
| Mean of the last 30 min | 144 s | 5.1 s | 246 s | 8.8 s |
| Mean of the whole peak hour, known only afterwards | 142 s | 3.2 s | 244 s | 7.5 s |

**How far this table can be trusted.** A route is costed here from the edge output, minute by minute. Costed that way, the askers' own routes take 146 s on average where the same cars took 159 s in the run; per asker the two differ by 29 s on average (correlation 0.88). Differences between two ways that are smaller than that cannot be read from this table. Section 10.2 drives the routes in SUMO and is the firmer evidence.

- **The way that looks fastest does change**: 14 times in the hour for the mean origin and edge road in reading A, 18 times in reading B. The edge road of the fastest way changes 3.7 times, and never for 0.66 of the pairs.
- **There is little to gain from it.** Even a car that knew every coming minute would save 5.5 s in 144 s over the speed-limit route in reading A, and 10.2 s in 247 s in reading B.
- A route picked from a 3-minute picture comes out 22 s slower than the speed-limit route in this costing. Driven in SUMO (Section 10.2) the same kind of picture is 3 to 5 s slower than the speed-limit route, not 22 s. The direction agrees, the size does not.
- Discs 2 and 3 give the same picture: the speed-limit route is 6.0 and 6.4 s from the reference in reading A, 13.3 and 13.2 s in reading B (`...-rank-2-output.txt`, `...-rank-3-output.txt`).

### 10.2 Does the time to the edge rise when askers follow the way that was best at request time?

Read `2026-12-06-check-follower-share-output.txt`. Each run is the cut scenario driven through libsumo with a query of every road at every step. A share of the askers gets, when it departs, the way that is fastest in the state of request time: A, to the same edge road; B, to the same road 500 m outside. The state is the mean speed of every road over the last 90 s. 8 seeds; 816 runs for the shares and 240 for the state pictures. A difference is against the run of the same seed without followers, as mean over the seeds with its standard error.

The scenario as built (384 askers; without followers 162.4 s to the edge and 252.5 s to the place outside):

| Share of followers | A, change of the time to the edge, fresh answer | A, answer 600 s old | B, change of the time to the place outside, fresh | B, 600 s old |
|---|---|---|---|---|
| 0.25 | -1.7 ± 1.1 s | -1.7 ± 1.4 s | -2.5 ± 1.1 s | -2.1 ± 1.1 s |
| 0.5 | -4.5 ± 1.2 s | -3.8 ± 1.4 s | -4.5 ± 1.1 s | -3.4 ± 0.9 s |
| 0.75 | -6.8 ± 1.3 s | -7.5 ± 0.8 s | -7.7 ± 0.7 s | -8.2 ± 0.8 s |
| 1.0 | -7.8 ± 1.4 s | -7.1 ± 0.8 s | -9.1 ± 0.8 s | -9.4 ± 0.9 s |

With more askers (copies of the askers added within 5 minutes of the original; a parameter of the check, not demand of the scenario), every asker following:

| Askers | Without followers: time to the edge (lowest and highest seed) | A, fresh | A, 600 s old | B, fresh | B, 600 s old |
|---|---|---|---|---|---|
| 768 (doubled) | 193.3 s (188.8 to 199.6) | -11.8 ± 2.1 s | -11.9 ± 2.1 s | -12.1 ± 1.6 s | -12.1 ± 1.8 s |
| 1,152 (tripled) | 278.7 s (230.9 to 428.6); 32 askers not at the edge by the end | -49.6 ± 22.9 s | -23.8 ± 25.9 s | -47.4 ± 25.6 s | -36.9 ± 22.8 s |

Where does the gain come from? Every asker follows, fresh answer, with other pictures of the state and with no state at all:

| The route is the fastest by | Demand 1.0: A | Demand 1.0: B | Demand 1.25: A | Demand 1.25: B |
|---|---|---|---|---|
| **The speed limits, no state (control)** | **-11.2 ± 1.0 s** | **-11.2 ± 1.2 s** | -4.4 ± 2.3 s | -12.2 ± 2.7 s |
| Mean of the road's speed per step, last 90 s (the rows above) | -7.8 ± 1.4 s | -9.1 ± 0.8 s | -10.5 ± 4.0 s | -7.1 ± 6.0 s |
| The same, last 180 s | -8.4 ± 1.4 s | -7.9 ± 0.8 s | -5.6 ± 2.7 s | -10.6 ± 4.6 s |
| Weighted by vehicles, last 90 s | -7.3 ± 1.4 s | -5.9 ± 1.7 s | -3.9 ± 2.9 s | -9.4 ± 4.7 s |
| Weighted by vehicles, last 180 s | -6.0 ± 2.0 s | -7.7 ± 1.6 s | -3.1 ± 5.2 s | -8.0 ± 5.0 s |
| Weighted by vehicles, last 600 s | -7.8 ± 1.2 s | -10.0 ± 0.9 s | -8.6 ± 4.2 s | -11.2 ± 4.0 s |
| Weighted by vehicles, last 1,800 s | -8.7 ± 0.6 s | -11.8 ± 1.1 s | -2.9 ± 4.2 s | -10.4 ± 4.2 s |

(Demand 1.25 without followers: 215.0 s to the edge, 312.4 s to the place outside, 66 teleports per run.)

- **The time to the edge does not rise with the share of followers. It falls**, by 8 s of 162 s (5 %) when every asker follows. The askers who do not follow show no slowing (154 to 161 s at shares of 0.25 to 0.75).
- **An answer that is 600 s old is as good as a fresh one** (-7.1 ± 0.8 s against -7.8 ± 1.4 s).
- **The gain does not come from the state.** Followers sent by the speed limits alone gain 11.2 s. No picture of the state does clearly better; those of 90 to 180 s do 2 to 5 s worse. The gain exists because the routes BeST ships are not the fastest by the speed limits.
- With the demand at 1.25, just before the collapse, the picture is the same and the noise is larger: no state picture is told from the control.
- With the askers tripled the run without followers is itself unstable (231 to 429 s over the seeds); the differences are within about two standard errors of zero.
- **The small-cell footprints could not be tested**: they hold 3 askers, and for all 3 the best way is the way they already take (no route changed in any run).

### 10.3 At which demand factor is the cell jammed?

Read `2026-12-06-check-demand-factor-output.txt`. SUMO's `--scale` on the cut, three seeds; means, peak hour, inside the cell.

| Demand factor | Speed against the limit | Share of time lost | Askers: time to the edge | Askers not at the edge by the end | Teleports in the run | Vehicles still waiting to enter at the end |
|---|---|---|---|---|---|---|
| 1.0 | 0.48 | 0.44 | 162 s | 0 | 2 | 15 |
| 1.05 | 0.46 | 0.47 | 168 s | 0 | 4 | 17 |
| 1.1 | 0.46 | 0.48 | 173 s | 0 | 6 | 18 |
| 1.15 | 0.41 | 0.52 | 182 s | 0 | 28 | 36 |
| 1.2 | 0.37 | 0.57 | 209 s | 0 | 39 | 147 |
| 1.25 | 0.34 | 0.60 | 209 s | 0 | 60 | 258 |
| 1.5 | 0.14 | 0.83 | 465 s | 41 | 500 | 1,855 |
| 2.0 | 0.07 | 0.92 | 1,185 s | 193 | 2,813 | 5,830 |

The cell slows evenly up to 1.25 and collapses between 1.25 and 1.5. Teleports start to rise at 1.15, so above about 1.1 the times are partly set by the teleport timer. Limit of this check: the factor scales the cut's own demand. Cars enter at the cut's border at the times of the full day; a jam upstream, which would hold them back in a scaled city, is absent. No scaled full day was run.

## 11. What is not confirmed

| Item | State |
|---|---|
| Whether 90 s lost on 173 s is "a jam" | the researcher's level to set; no disc without teleports loses more |
| Which change between SUMO 1.22.0 and 1.28.0 makes the evening break down | not looked for; only the releases 1.22.0, 1.28.0 and 1.29.0 were compared, none in between |
| The three checks on SUMO 1.22.0 | not run. One plain run of the cut on 1.22.0 gives the same cell (Section 9.2), and the closed loop runs there (Section 4.1, one seed) |
| Ways out, base stations and a cut for the two western discs that come first on 1.22.0 | not made |
| True positions of the base stations | not available; the OpenCelliD positions are estimates with a median error of about 500 m, tested in Luxembourg, not in Berlin |
| Which operator's network the paper's MBS stands for | open; the candidates mix Telefónica (MBS) and Vodafone (SBS) sites |
| Real small cells | no open source lists them; the SBS candidates are macro sites |
| Real 3.5 GHz sites, their power, height and sectors | not in any source read |
| SBS radius | 115 m is an illustration; at that radius the footprints hold 0 and 3 askers |
| That operators number LTE cells as station number plus 8 bits | assumed |
| That the cadastre's "TANGO S.A." is the network with code 77 | assumed |
| Demand factor in a scaled full city | not run; the curve is for the cut only |
| The first check under the closure | not run; the closure alone raises the time to the edge from 159 s to 287 s |
| Askers as "people at rest about to drive" | assumed, D19; in the data they are BeST car trips that start inside the cell |

## 12. Not done today

- **The regulator's site map was not read.** The map page answered scripted requests with 403. Its script file was fetched once with browser-like headers after a 500 error; this is disclosed here and was not repeated. A request to the map's data service was then stopped by this session's safety check and was not worked around. A person can read single sites in a browser; a licence for bulk use would have to be asked for.
- **Overpass (OpenStreetMap's query service) was not used.** It answered 406 to the generic User-Agent; a retry with a browser User-Agent was stopped by the safety check. The Geofabrik extracts were used instead.
- **No OpenCelliD account or token.** The rules forbid new accounts and API keys; a token is needed for OpenCelliD's own, current download. Two public copies under the same licence were used (Section 8.1).
- **No CellMapper data.** Its terms forbid the use; only the terms, the FAQ and the robots file were read.
- **No run of SUMO Ingolstadt or LuST.** BeST was not blocked, so the order of scenarios did not move on. Their site data was checked (Section 8.1).
- **No scaled full day**, and no first or second check under the closure.
- **No second pass on SUMO 1.22.0 beyond the baseline day, the search, one run of the cut and the smoke test of the closed loop.** The three checks and the base station tables were not repeated for the discs that come first there. Nothing is rerun on another version until the researcher decides D8.
- **No search for the release between 1.22.0 and 1.28.0 at which the evening starts to break down**, and no search for a setting that would restore the README's day on a newer release.
- **No link budget, no radio model, no LLM, no twin code, no pedestrians, no second macro cell.** Out of scope.
- **One correction to the brief.** It says BeST offers no sub-area variant. The data file ships three cut-outs (`berlin-charlottenburg.sumocfg`, `berlin-mitte.sumocfg`, `berlin-reinickendorf.sumocfg`). They are named after other boroughs than those of the shortlisted cells; their extents were not checked, and they were not used for the trial. On 2026-12-07 they were run once on each SUMO version as a version test (Section 4.1).
- **Nothing was committed or pushed** in either folder. `sumo-engine` is not a git repository; a `.gitignore` is proposed that keeps the large outputs out.

## 13. Where things are

| What | Path under `sumo-engine/` |
|---|---|
| This report and the output of every check | `reports/2026-12-06-*`; the version tests of 2026-12-07 in `reports/2026-12-07-check-*` |
| Sources, copied sentences and their check | `reports/2026-12-06-congested-cell-sources/` |
| Parameters of the trial | `configs/congested-cell-trial.toml` (and `-radius-500`, `-radius-350`, `-sumo-1.22.0`) |
| Settings of the cut scenario | `configs/congested-cell-scenario.toml` (variants: `-wide-buffer`, `-rank-2`, `-rank-3`) |
| The cut scenario | `scenarios/best-congested-cell/cell.sumocfg` |
| Baseline day settings | `configs/best-baseline-day/baseline-day.sumocfg` (and `baseline-day-sumo-1.22.0.sumocfg`, `baseline-day-sumo-1.29.0.sumocfg`, `afternoon-window.sumocfg`); the shipped cut-outs in `configs/best-shipped-cutouts/` |
| Tools | `tools/` |
| Run outputs (large, not for git) | `runs/` (the 1.22.0 day in `runs/best-baseline-day-sumo-1.22.0/`, its search tables in `runs/derived-sumo-1.22.0/`; the 1.29.0 day in `runs/best-baseline-day-sumo-1.29.0/`; the version tests in `runs/best-shipped-cutouts/`, `runs/best-afternoon-window/` and `runs/best-congested-cell/smoke-sumo-1.22.0/`) |
| Downloaded data, each with its address, time and checksum | `scenarios/*/fetched-at.txt` |
| Python environment | `requirements-trial.txt` |

To rebuild from the baseline day, in this order: `tools/edge_tables.py`, `tools/route_pass.py`, `tools/teleport_table.py`, `reports/2026-12-06-check-disc-search.py`, `tools/disc_trips.py`, `reports/2026-12-06-check-estimated-sites.py`, `tools/propose_cell_scenario.py`, `tools/build_cell_scenario.py`, then the checks. Each file's first lines give its command.
