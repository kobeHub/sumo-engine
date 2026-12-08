# The three checks on SUMO 1.22.0

**Date:** 2026-12-07. **Trigger:** the researcher's decision of the same day, "Move to 1.22.0 and rerun the three checks", after the full days showed that only SUMO 1.22.0 gives the BeST README's day (`2026-12-06-congested-cell-on-best-first-trial.md`, Section 4.1). **Arithmetic:** the check scripts of 2026-12-06, rerun with the interpreter of `.venv-sumo-1.22.0` and `CELL_TRIAL_CONFIG=configs/congested-cell-trial-sumo-1.22.0.toml`; their outputs carry `-sumo-1.22.0` or `-pichelsberg` in the name and lie in this folder. One new script, `2026-12-07-check-state-against-speed-limit-control.py`. **Engine:** SUMO 1.22.0 from the official release on PyPI, BeST at commit 962052b, shipped seed 251920.

**Follow-up, 2026-12-08:** the same checks on the second, third and fourth disc of the search, and a proposal for the cell to start from, are in `2026-12-08-choice-of-the-first-cell.md`.

Every number below is measured and names its output file. Sources, base stations, licences and cell size are unchanged from the report of 2026-12-06 and are not repeated.

## 1. What was asked

Move the trial from SUMO 1.28.0 to 1.22.0 and run the three checks of the brief's Section 6 again: does the best way out change, does the time to the edge rise when askers follow, and at which demand factor is the cell jammed.

Words as in the first report. An **asker** is a car trip that starts inside the cell and leaves it. The **edge** is the cell's border. Reading **A** of "way out" is the way to the same edge road inside the cell; reading **B** is the way to the same road 500 m outside, over any edge road. The **control** is a route that is fastest by the speed limits alone, with no state.

## 2. Short answer

The first seven rows are the Köpenick cell of the first report, like for like. The last rows are the disc that the same search puts first on the 1.22.0 day; it was not asked for and was added because the Köpenick cell stands ninth there.

| Question | Answer on SUMO 1.22.0 | On 1.28.0 it was |
|---|---|---|
| Does the cut scenario work? | Yes. Rebuilt from the 1.22.0 day with the 1.22.0 tools; two runs with one seed are identical; the cell carries 0.98 of the full day's vehicle hours | yes, 0.97 |
| Is it fast enough (D11)? | 271 times real time with a TraCI query of every road at every step | 282 |
| Check 1: does the best way out change? | It changes 14.5 times in the hour (reading A), with little to gain: a car that knew every coming minute would save 5.8 s in 140 s over the speed-limit route | 14.1 times; 5.5 s in 144 s |
| Check 2: does following raise the time to the edge? | No. It falls by 6.0 s of 165 s when every asker follows. An answer 600 s old does as well (7.4 s). The control does at least as well (8.5 s) | fell by 7.8 s of 162 s; 7.1 s; 11.2 s |
| Is any picture of the state better than the control? | At the shipped demand, none of 12 comparisons; 7 are worse. At demand 1.25, one of 12 is better and 2 are worse | none of 12, 10 worse; at 1.25 one better, none worse |
| Check 3: at which demand factor is the cell jammed? | It slows evenly up to 1.2 (speed 0.43 of the limits, 196 s to the edge), drops at 1.25 (0.35, 229 s) and collapses between 1.25 and 1.5 (0.19, 377 s, 300 teleports) | even up to 1.25 (0.34, 209 s), collapse before 1.5 (0.14, 465 s, 500 teleports) |
| Does the move change a conclusion of the first report? | Not for the Köpenick cell: it can be built, it runs, and **a role for the state was again not found there** | |
| And in the disc that stands first on the 1.22.0 day (Pichelsberg, 15:00)? | **There the state does matter, in reading B only.** Every asker following a route from the state gains 33 s of 344 s; following the control loses 88 s. In reading A nothing is told from noise, and with the askers tripled the time to the edge rises by 29 s (Section 8) | not run on 1.28.0 |
| Which cell, then? | Open, the researcher's choice. Section 8.5 sets the two side by side | |

The levels that count as "a jam" and "a loop that acts" stay the researcher's to set; none is proposed here.

## 3. What was changed for the move

| Item | Change |
|---|---|
| Engine | `.venv-sumo-1.22.0`: `eclipse-sumo`, `libsumo`, `traci`, `sumolib`, all 1.22.0, with the same numpy, scipy, pyproj and osmium as before (`requirements-trial.txt`; the 1.28.0 list is kept as `requirements-trial-sumo-1.28.0.txt`) |
| Trial settings | `configs/congested-cell-trial-sumo-1.22.0.toml`: equal to `congested-cell-trial.toml` except the version and the paths to the 1.22.0 day |
| The cell | the Köpenick cell of the first report, unchanged: centre 52.44734 N, 13.59563 E, radius 700 m, peak 17:00 to 18:00, same base stations and closure (`configs/congested-cell-scenario-sumo-1.22.0.toml`, a copy made by `tools/carry_cell_scenario.py`). Kept so that the two versions can be compared like for like; on the 1.22.0 day this disc stands ninth in the search (Section 8) |
| The cut | rebuilt from the routes of the 1.22.0 day with netconvert and `cutRoutes.py` of 1.22.0, into `scenarios/best-congested-cell-sumo-1.22.0/` |
| Tools | `tools/build_cell_scenario.py` and the check scripts now take sumo, netconvert and `cutRoutes.py` from the environment they are run in; the version is written to `build-info.json` |
| One fault found and fixed | `cutRoutes.py` of 1.22.0 writes the attributes of a vehicle in another order than 1.28.0. The reader in `tools/cell_model.py` expected the 1.28.0 order and found no asker in the first run. It no longer depends on the order; both scenarios give 384 askers |
| D8 | still names 1.28.0 in `DTSD-Journal/02-scope/decisions.md`. That folder is read-only for this work; the row is the researcher's to change |

The 1.28.0 scenario, runs and outputs are kept as they were.

## 4. The cut scenario on SUMO 1.22.0

Read `2026-12-06-check-cell-scenario-output-sumo-1.22.0.txt`. The 1.28.0 column is from `2026-12-06-check-cell-scenario-output.txt`.

| Check | SUMO 1.22.0 | SUMO 1.28.0 |
|---|---|---|
| The cut runs | exit status 0; 10,300 vehicles in 7,500 simulated seconds | 10,321 |
| Two runs with one seed | trip info, routes, edge output and statistics identical | identical |
| Vehicle hours in the cell, peak hour, cut against full day | 103.7 against 105.8 (0.980) | 103.1 against 106.8 (0.97) |
| Share of vehicle time lost, cut against full day | 0.438 against 0.451 | 0.439 against 0.459 |
| Road by road, 196 roads inside | correlation of vehicle seconds 0.995, of time lost 0.989 | 0.993, 0.987 |
| Teleports, 17:00 to 18:00 | cut 3 (2 inside the cell), full day 1 on the same roads | cut 3, full day 0 |
| Askers | 384; 164 s to the edge, 256 s to the place 500 m outside | 384; 159 s, 252 s |
| Edge roads used by the askers | the same 13 roads with the same counts | |
| Speed with a query of every road at every step | TraCI over a socket: 271 simulated s per wall-clock s; libsumo: 649; without a query: 1,151. Longest single step 25 ms. D11 needs 1 | 282; 694; 1,202; 29 ms |
| Street names | on 0.959 of the roads inside the cell (0.977 of their length) | the same |
| Closure of Salvador-Allende-Straße, 17:15 to 17:45 | 2 vehicles enter the closed road (225 without), 271 routes changed, askers need 274 s to the edge (164 s without), 9 teleports (3 without) | 4 (224), 269, 287 s (159 s), 13 (4) |
| Askers inside the SBS footprints of 115 m | 0 and 3 | 0 and 3 |

Speed against the limit is 0.524 in the cut against 0.512 in the full day. It is not set beside the 1.28.0 figure (0.489 against 0.472): SUMO 1.22.0 does not write the distance field, so on 1.22.0 the speed is taken from the speed field, which reads higher.

The speeds were measured with no other run on the machine.

## 5. Check 1: does the best way out change during the peak?

Read `2026-12-06-check-best-way-out-over-time-output-sumo-1.22.0.txt`. No vehicle is rerouted; the question is what one more car would meet. The reference is the fastest way for a car that knows every coming minute. No real answer can reach it, so the extras are upper bounds on what there is to gain.

| Way chosen from | A: mean time | A: extra over the reference | B: mean time | B: extra over the reference |
|---|---|---|---|---|
| Reference (knows every coming minute) | 135 s | - | 228 s | - |
| The speed limits (no state at all) | 140 s | 5.8 s (4.3 %) | 237 s | 9.0 s (3.9 %) |
| The trip's own route in BeST | 141 s | 6.9 s | 244 s | 15.2 s |
| The state at request time, mean of the last 3 min | 152 s | 17.4 s | 250 s | 21.5 s |
| The same state 600 s old | 161 s | 27.0 s | 261 s | 32.5 s |
| The state at request time, mean of the last 10 min | 144 s | 9.5 s | 241 s | 12.9 s |
| Mean of the last 30 min | 138 s | 3.7 s | 235 s | 7.1 s |
| Mean of the whole peak hour, known only afterwards | 138 s | 3.5 s | 234 s | 5.5 s |

- **The way that looks fastest does change**: 14.5 times in the hour in reading A, 19.0 times in reading B. The edge road of the fastest way changes 4.5 times, and never for 0.67 of the origin and target pairs.
- **There is little to gain from it**: 5.8 s in 140 s in reading A, 9.0 s in 237 s in reading B, for a car that knew every coming minute.
- **Limit of this table, as before.** Routes are costed from the edge output minute by minute. Costed that way the askers' own routes take 141 s where the same cars took 164 s in the run; per asker the two differ by 35 s on average (correlation 0.88). Differences smaller than that cannot be read here. Check 2 drives the routes in SUMO and is the firmer evidence.

On 1.28.0 the same rows read 5.5 s in 144 s and 10.2 s in 247 s, with 14.1 and 18.3 changes.

## 6. Check 2: does the time to the edge rise when askers follow the way that was best at request time?

Read `2026-12-06-check-follower-share-output-sumo-1.22.0.txt`. Each run is the cut scenario driven through libsumo with a query of every road at every step. A share of the askers gets, when it departs, the way that is fastest in the state of request time. The state is the mean speed of every road over the last 90 s. 8 seeds; 816 runs for the shares and 240 for the state pictures; none failed. A difference is against the run of the same seed without followers, as mean over the seeds with its standard error.

The scenario as built (384 askers; without followers 165.1 s to the edge and 255.1 s to the place outside):

| Share of followers | A, change of the time to the edge, fresh answer | A, answer 600 s old | B, change of the time to the place outside, fresh | B, 600 s old |
|---|---|---|---|---|
| 0.25 | -1.3 ± 1.2 s | +0.0 ± 0.9 s | -0.3 ± 1.2 s | -0.6 ± 1.3 s |
| 0.5 | -3.1 ± 0.9 s | -1.5 ± 0.7 s | -3.0 ± 0.9 s | -1.9 ± 0.8 s |
| 0.75 | -4.2 ± 0.9 s | -3.2 ± 0.8 s | -5.0 ± 0.9 s | -3.7 ± 0.6 s |
| 1.0 | -6.0 ± 1.3 s | -7.4 ± 1.3 s | -6.9 ± 1.1 s | -6.2 ± 1.1 s |

With more askers (copies of the askers added within 5 minutes of the original; a parameter of the check, not demand of the scenario), every asker following:

| Askers | Without followers: time to the edge (lowest and highest seed) | A, fresh | A, 600 s old | B, fresh | B, 600 s old |
|---|---|---|---|---|---|
| 768 (doubled) | 198.2 s (190.8 to 203.0) | -10.7 ± 2.2 s | -11.2 ± 1.8 s | -9.8 ± 1.7 s | -12.4 ± 3.2 s |
| 1,152 (tripled) | 322.5 s (244.8 to 574.9); 42 askers not at the edge by the end | -81.0 ± 40.9 s | -60.8 ± 36.8 s | -76.5 ± 41.7 s | -71.1 ± 39.6 s |

Where does the gain come from? Every asker follows, fresh answer, with other pictures of the state and with no state at all. The change is against the run without followers:

| The route is the fastest by | Demand 1.0: A | Demand 1.0: B | Demand 1.25: A | Demand 1.25: B |
|---|---|---|---|---|
| **The speed limits, no state (control)** | **-8.5 ± 0.9 s** | **-11.0 ± 0.7 s** | -14.7 ± 4.4 s | -5.0 ± 3.0 s |
| Mean of the road's speed per step, last 90 s (the rows above) | -6.0 ± 1.3 s | -6.9 ± 1.1 s | -9.7 ± 4.1 s | -10.2 ± 3.8 s |
| The same, last 180 s | -7.3 ± 0.6 s | -8.0 ± 0.7 s | -4.9 ± 5.2 s | -16.6 ± 3.6 s |
| Weighted by vehicles, last 90 s | -3.6 ± 0.7 s | -3.2 ± 0.8 s | -6.2 ± 3.9 s | -10.1 ± 4.3 s |
| Weighted by vehicles, last 180 s | -5.3 ± 0.8 s | -3.1 ± 1.2 s | -8.2 ± 4.2 s | -8.8 ± 2.6 s |
| Weighted by vehicles, last 600 s | -8.0 ± 0.8 s | -8.9 ± 0.8 s | -6.3 ± 3.0 s | -8.4 ± 3.6 s |
| Weighted by vehicles, last 1,800 s | -8.0 ± 0.6 s | -9.5 ± 1.3 s | -1.2 ± 2.9 s | -8.1 ± 5.2 s |

(Demand 1.25 without followers: 239.1 s to the edge, 335.1 s to the place outside, 90 teleports per run.)

Each picture against the control, seed by seed (`2026-12-07-check-state-against-speed-limit-control-output-sumo-1.22.0.txt`; the same for the 1.28.0 runs in `...-output.txt`):

| Demand factor | Comparisons | Picture faster than the control by more than two standard errors | Slower by more than two | Within two |
|---|---|---|---|---|
| 1.0, SUMO 1.22.0 | 12 | 0 | 7 | 5 |
| 1.25, SUMO 1.22.0 | 12 | 1 | 2 | 9 |
| 1.0, SUMO 1.28.0 | 12 | 0 | 10 | 2 |
| 1.25, SUMO 1.28.0 | 12 | 1 | 0 | 11 |

- **The time to the edge does not rise with the share of followers. It falls**, by 6.0 s of 165 s when every asker follows. The askers who do not follow show no slowing (160.5 to 163.9 s at shares of 0.25 to 0.75).
- **An answer that is 600 s old is as good as a fresh one** when every asker follows (-7.4 ± 1.3 s against -6.0 ± 1.3 s). At lower shares the old answer gains up to 1.6 s less, which is within the standard errors.
- **The gain does not come from the state.** Followers sent by the speed limits alone gain 8.5 s in reading A and 11.0 s in reading B. At the shipped demand no picture of the state beats that; seven of twelve are worse by more than two standard errors.
- **At demand 1.25 one picture beats the control in one reading**: the 180 s mean in reading B, by 11.6 ± 3.6 s. In reading A the same picture is 9.8 ± 5.2 s slower than the control. When twelve comparisons are made, some beyond two standard errors are expected by chance, and the three found point in both directions. This is not evidence of a role for the state. On 1.28.0 the one better comparison at 1.25 was another picture in the other reading (90 s mean, reading A).
- With the askers tripled the run without followers is itself unstable (245 to 575 s over the seeds); the differences are within two standard errors of zero.
- **The small-cell footprints could not be tested**: they hold 3 askers, and no route changed in any run.

## 7. Check 3: at which demand factor is the cell jammed?

Read `2026-12-06-check-demand-factor-output-sumo-1.22.0.txt`. SUMO's `--scale` on the cut, three seeds; means, peak hour, inside the cell.

| Demand factor | Speed against the limit | Share of time lost | Askers: time to the edge | Askers not at the edge by the end | Teleports in the run | Vehicles still waiting to enter at the end |
|---|---|---|---|---|---|---|
| 1.0 | 0.52 | 0.44 | 165 s | 0 | 3 | 20 |
| 1.05 | 0.49 | 0.47 | 174 s | 0 | 6 | 20 |
| 1.1 | 0.45 | 0.51 | 186 s | 0 | 3 | 26 |
| 1.15 | 0.43 | 0.53 | 189 s | 0 | 13 | 41 |
| 1.2 | 0.43 | 0.53 | 196 s | 0 | 56 | 173 |
| 1.25 | 0.35 | 0.62 | 229 s | 2 | 77 | 264 |
| 1.5 | 0.19 | 0.78 | 377 s | 37 | 300 | 1,599 |
| 2.0 | 0.08 | 0.92 | 1,182 s | 183 | 2,803 | 5,699 |

The cell slows evenly up to 1.2, drops at 1.25 and collapses between 1.25 and 1.5. Teleports rise from 1.15 (13 per run) and steeply from 1.2 (56), so above about 1.1 the times are partly set by the teleport timer. The useful range of the factor is as narrow as on 1.28.0. The speed column is from the speed field and reads higher than the 1.28.0 column of the first report (Section 4); the share of time lost and the times can be compared.

Limit of this check, as before: the factor scales the cut's own demand. Cars enter at the cut's border at the times of the full day; a jam upstream, which would hold them back in a scaled city, is absent. No scaled full day was run.

## 8. The disc that stands first on the 1.22.0 day: Pichelsberg, 15:00

Not asked for. On the 1.22.0 day the search rule of the first report puts this disc first and the Köpenick cell ninth (first report, Section 5.1), so the cut and the three checks were run here too, with the same tools and settings. Settings in `configs/congested-cell-scenario-pichelsberg.toml`, written by `tools/propose_cell_scenario.py`; outputs with `-pichelsberg` in the name.

### 8.1 The cell and its cut

| Item | Pichelsberg | Köpenick, for comparison |
|---|---|---|
| Centre, peak hour | 52.50526 N, 13.22248 E; 15:00 to 16:00 | 52.44734 N, 13.59563 E; 17:00 to 18:00 |
| Askers in the peak hour | 364 | 384 |
| Time to the edge in the full day, against the speed limits | 260 s against 171 s (90 s lost) | 83 s lost |
| Roads on which askers cross the edge | 10; Heerstraße 134 askers, Passenheimer Straße 110, Angerburger Allee 59 | 13 |
| Askers with a second route inside the cell within 25 % of the best | 0.06 | 0.08 on the 1.28.0 day |
| Askers with a second edge road within 25 % of the best | 0.54 | 0.34 on the 1.28.0 day |
| Cut against the full day, peak hour | vehicle hours 107.9 against 107.5 (1.004); road by road correlation 0.999 | 0.980; 0.995 |
| The cut runs, two runs identical | yes; 6,803 vehicles, 1 teleport | yes; 10,300 vehicles, 3 teleports |
| Speed with a TraCI query of every road each step | 595 times real time | 271 |
| MBS, from OpenCelliD (estimate) | Vodafone site 378 m from the centre | Telefónica site 62 m from the centre |
| SBS, from OpenCelliD (estimates) | Telefónica sites 869 m and 916 m from the MBS (paper: 300 m and 700 m) | 488 m and 768 m |
| Askers inside the SBS footprints of 115 m | 0 and 11 | 0 and 3 |

Read `2026-12-06-check-disc-search-output-sumo-1.22.0.txt`, `2026-12-06-check-ways-out-output-sumo-1.22.0.txt`, `2026-12-06-check-estimated-sites-output-sumo-1.22.0.txt` and `2026-12-06-check-cell-scenario-pichelsberg-output-sumo-1.22.0.txt`. The base station positions are estimates under the same licence and with the same error as in the first report, Section 8 (Cell tower data from OpenCellID, https://opencellid.org, licensed under CC BY-SA 4.0). They fit the paper's distances worse here than in Köpenick; nothing was moved.

### 8.2 Check 1: does the best way out change?

Read `2026-12-06-check-best-way-out-over-time-pichelsberg-output-sumo-1.22.0.txt`.

| Way chosen from | A: extra over the reference | B: extra over the reference |
|---|---|---|
| Reference (knows every coming minute): mean time | 215 s | 312 s |
| The speed limits (no state at all) | 1.5 s | 19.5 s (6.3 %) |
| The trip's own route in BeST | 5.5 s | 19.3 s |
| The state at request time, mean of the last 3 min | 1.5 s | 4.4 s |
| The same state 600 s old | 1.6 s | 10.1 s |
| Mean of the last 30 min | 1.4 s | 6.6 s |

- **Reading A: almost no choice.** The fastest way to the same edge road changes 2.7 times in the hour and never for 0.82 of the pairs; there are 1.5 s to gain.
- **Reading B: the state shows.** The fastest way changes 9.0 times; a route from the state of request time is 15 s better than the speed-limit route, and 6 s better than one from the state 600 s earlier.
- The costing is rougher here than in Köpenick: per asker it differs from the run by 58 s on average (correlation 0.84). Check 2 is the firmer evidence.

### 8.3 Check 2: does the time to the edge rise when askers follow?

Read `2026-12-06-check-follower-share-pichelsberg-output-sumo-1.22.0.txt` and `2026-12-07-check-state-against-speed-limit-control-pichelsberg-output-sumo-1.22.0.txt`. 8 seeds, 816 and 240 runs, none failed. Without followers the askers need 269.1 s to the edge (247 to 298 s over the seeds, a wider spread than in Köpenick) and 343.5 s to the place outside.

| Share of followers | A, change of the time to the edge, fresh answer | A, answer 600 s old | B, change of the time to the place outside, fresh | B, 600 s old |
|---|---|---|---|---|
| 0.25 | -14.9 ± 6.5 s | -15.1 ± 7.3 s | -20.5 ± 6.5 s | -12.2 ± 9.7 s |
| 0.5 | -8.2 ± 7.1 s | +1.9 ± 7.9 s | -22.8 ± 6.3 s | -24.2 ± 7.5 s |
| 0.75 | -3.0 ± 8.0 s | -12.5 ± 7.2 s | -34.1 ± 5.9 s | -28.4 ± 8.4 s |
| 1.0 | -5.2 ± 9.1 s | -14.6 ± 8.7 s | -33.2 ± 6.1 s | -33.7 ± 6.3 s |

With more askers (copies; a parameter of the check), every asker following:

| Askers | Without followers: time to the edge (lowest and highest seed) | A, fresh | A, 600 s old | B, fresh | B, 600 s old | B: old answer against fresh, same seed |
|---|---|---|---|---|---|---|
| 364 (as built) | 269.1 s (247.3 to 297.6) | -5.2 ± 9.1 s | -14.6 ± 8.7 s | -33.2 ± 6.1 s | -33.7 ± 6.3 s | -0.5 ± 2.6 s |
| 728 (doubled) | 305.8 s (286.7 to 328.3) | -10.9 ± 11.0 s | +17.5 ± 5.3 s | -58.1 ± 5.9 s | -37.8 ± 6.8 s | 20.3 ± 1.7 s slower |
| 1,092 (tripled) | 419.7 s (363.1 to 506.1); 64 teleports, 19 askers not at the edge by the end | **+28.6 ± 12.2 s** | **+46.2 ± 16.3 s** | -105.5 ± 19.4 s | -58.2 ± 22.3 s | 47.3 ± 14.7 s slower |

Other pictures of the state and no state at all, every asker following, fresh answer; change against the run without followers:

| The route is the fastest by | Demand 1.0: A | Demand 1.0: B | Demand 1.25: A | Demand 1.25: B |
|---|---|---|---|---|
| **The speed limits, no state (control)** | -12.9 ± 9.1 s | **+88.2 ± 11.0 s** | +28.2 ± 22.8 s | **+237.6 ± 34.9 s** |
| Mean of the road's speed per step, last 90 s | -5.2 ± 9.1 s | -33.2 ± 6.1 s | -107.5 ± 16.6 s | -380.4 ± 26.0 s |
| The same, last 180 s | -13.5 ± 8.7 s | -34.6 ± 5.9 s | -106.5 ± 11.1 s | -368.4 ± 20.6 s |
| Weighted by vehicles, last 90 s | -1.9 ± 11.7 s | -33.7 ± 6.7 s | -118.3 ± 18.2 s | -381.2 ± 20.2 s |
| Weighted by vehicles, last 600 s | -13.4 ± 10.0 s | -34.1 ± 6.1 s | -63.3 ± 14.8 s | -352.7 ± 21.9 s |
| Weighted by vehicles, last 1,800 s | -15.4 ± 8.1 s | -34.9 ± 4.9 s | -24.6 ± 20.1 s | -294.6 ± 25.5 s |

(Demand 1.25 without followers: 680.7 s to the edge, 763.4 s to the place outside, 220 teleports per run, 41 askers not at the edge by the end. The cell has collapsed at that factor, Section 8.4, so these two columns are set partly by the teleport timer.)

Each picture against the control, seed by seed: in reading B all six pictures are faster than the control by more than two standard errors at both demand factors (by 121 to 123 s at 1.0). In reading A, at demand 1.0, none is faster and one is slower.

- **Reading B: the state matters here.** When every asker takes the route that is fastest by the state, the time to the place outside falls by 33 s of 344 s. When every asker takes the route that is fastest by the speed limits, it rises by 88 s.
- **Where the control goes wrong.** Without followers 60 askers per run leave over Passenheimer Straße and need 550 s to the place outside. The control sends 88 there, who need 836 s. The state sends 48, who need 319 s, and moves others to Dickensweg (76 askers against 49).
- **At the shipped demand the picture need not be fresh.** Every picture from 90 s to 30 minutes gains 33 to 35 s, and an answer 600 s old gains as much as a fresh one (-0.5 ± 2.6 s between them).
- **With more askers a fresh answer is better than an old one.** With the askers doubled the answer 600 s old is 20.3 ± 1.7 s slower than the fresh one; tripled, 47.3 ± 14.7 s slower. This is the first place in the trial where the age of the answer is told from noise.
- **Reading A: no role for the state, and with the askers tripled the time to the edge rises** when every asker follows: by 28.6 ± 12.2 s with a fresh answer, by 46.2 ± 16.3 s with one 600 s old. Doubled, the old answer raises it by 17.5 ± 5.3 s. As built, no change is told from noise.
- The askers who do not follow are not slowed in reading B (309 to 329 s to the place outside at shares of 0.25 to 0.75, against 343.5 s without followers).
- **SBS footprint**: 11 askers, about 7 routes changed when all follow in reading B; the change of -23.7 ± 14.1 s is within two standard errors of zero.

### 8.4 Check 3: at which demand factor is the cell jammed?

Read `2026-12-06-check-demand-factor-pichelsberg-output-sumo-1.22.0.txt`. Three seeds; means, peak hour, inside the cell.

| Demand factor | Speed against the limit | Share of time lost | Askers: time to the edge | Askers not at the edge by the end | Teleports in the run |
|---|---|---|---|---|---|
| 1.0 | 0.65 | 0.31 | 280 s | 0 | 1 |
| 1.05 | 0.61 | 0.35 | 296 s | 1 | 4 |
| 1.1 | 0.55 | 0.41 | 326 s | 3 | 18 |
| 1.15 | 0.49 | 0.47 | 391 s | 5 | 48 |
| 1.2 | 0.36 | 0.60 | 517 s | 17 | 132 |
| 1.25 | 0.28 | 0.69 | 695 s | 42 | 209 |
| 1.5 | 0.14 | 0.84 | 947 s | 101 | 666 |
| 2.0 | 0.11 | 0.88 | 1,070 s | 153 | 979 |

This cell is less slow than Köpenick at the shipped demand (speed 0.65 against 0.52 of the limits) and breaks sooner: teleports rise from 1.1, and between 1.15 and 1.2 the time to the edge goes from 391 s to 517 s. Its useful range of the factor ends near 1.1. The three seeds at 1.0 give 257 to 298 s to the edge.

### 8.5 The two cells side by side

| | Köpenick, 17:00 | Pichelsberg, 15:00 |
|---|---|---|
| Place in the search on the 1.22.0 day | 9 (at 16:00; at 17:00 one teleport near the disc keeps it out) | 1 |
| Place in the search on the 1.28.0 day | 1 | not on the shortlist |
| Base stations against the paper's 300 m and 700 m | 488 m and 768 m | 869 m and 916 m |
| Spread of the askers' time to the edge over 8 seeds | 163 to 167 s | 247 to 298 s |
| Reading A (the task ends at a named edge road, as D19 words it): does the state matter? | no | no; with tripled askers following raises the time |
| Reading B (the asker may take another edge road to the same place outside): does the state matter? | no; the speed limits do as well | yes: -33 s with the state, +88 s with the speed limits |
| Does the age of the answer matter? | no | not as built; yes with the askers doubled or tripled, in reading B |
| Demand factor at which it breaks | between 1.25 and 1.5 | between 1.15 and 1.2 |

What this leaves for the researcher, all of it open:

- **The reading of "way out" decides the result.** D19 as worded sends each task to a named road on the cell's edge, which is reading A; there neither cell shows a role for the state. The role appears only when the asker may change the edge road.
- **One cell, one hour, 8 seeds.** The Pichelsberg result was not run on SUMO 1.28.0, on a second hour, or on the second and third disc of the 1.22.0 search.
- **Limits of the cut.** Only askers follow; all other traffic keeps its route, and traffic outside the cut cannot react.
- **The gain comes from one road.** Most of the difference between the state and the control is Passenheimer Straße. Why that road is slow in BeST was not examined.

## 9. What is not confirmed

| Item | State |
|---|---|
| Whether the 83 s an asker loses to the edge in this cell on the 1.22.0 day (first report, Section 5.1) is "a jam", and what counts as "a loop that acts" | the researcher's levels to set |
| Which cell the trial uses on 1.22.0 | open. The checks were run on the Köpenick cell of the first report and on the disc that stands first on the 1.22.0 day (Section 8); the choice is the researcher's |
| Which reading of "way out" the task has | open. D19 as worded is reading A; the only role found for the state is in reading B (Section 8.5) |
| Whether the Pichelsberg result holds on another hour, another cell or SUMO 1.28.0 | not run |
| Why the search loses 3.7 s more per disc and hour on 1.22.0 than on 1.28.0 | not explained (first report, Section 5.1) |
| The checks under the closure | not run; the closure alone raises the time to the edge from 164 s to 274 s |
| Demand factor in a scaled full city | not run; the curve is for the cut only |
| Whether later twin code needs anything newer than SUMO 1.22.0 | not checked |
| Base stations, licences, cell size, askers as "people at rest about to drive" (assumed, D19) | unchanged from the first report, Sections 7, 8 and 11 |

## 10. Not done

- No change to D8 in the paper folder; it is read-only for this work.
- No rerun of the 1.28.0 results, and nothing removed from them.
- No closure for the Pichelsberg cell; its check lists the candidate roads.
- No second cut for Neu-Westend or Köpenick Kietzer Vorstadt, the second and third disc of the 1.22.0 search. Their ways out and estimated base stations are in `2026-12-06-check-ways-out-output-sumo-1.22.0.txt` and `2026-12-06-check-estimated-sites-output-sumo-1.22.0.txt`.
- Nothing was committed or pushed in either folder.

## 11. Where things are

| What | Path under `sumo-engine/` |
|---|---|
| This report | `reports/2026-12-07-three-checks-on-sumo-1.22.0.md` |
| Outputs of the checks on 1.22.0 | `reports/2026-12-06-check-*-output-sumo-1.22.0.txt`, `reports/2026-12-07-check-*` |
| Trial settings for 1.22.0 | `configs/congested-cell-trial-sumo-1.22.0.toml` |
| The Köpenick cell on 1.22.0 | settings `configs/congested-cell-scenario-sumo-1.22.0.toml`; scenario `scenarios/best-congested-cell-sumo-1.22.0/cell.sumocfg`; runs `runs/best-congested-cell-sumo-1.22.0/` |
| The Pichelsberg cell | settings `configs/congested-cell-scenario-pichelsberg.toml`; scenario `scenarios/best-congested-cell-pichelsberg/cell.sumocfg`; runs `runs/best-congested-cell-pichelsberg/` |
| The 1.22.0 day and its search tables | `runs/best-baseline-day-sumo-1.22.0/`, `runs/derived-sumo-1.22.0/` |
| Environment | `.venv-sumo-1.22.0`, `requirements-trial.txt` |
| Logs | `runs/logs/*-sumo-1.22.0.log`, `runs/logs/*-pichelsberg.log` |

To repeat, with `CELL_TRIAL_CONFIG=configs/congested-cell-trial-sumo-1.22.0.toml` and `.venv-sumo-1.22.0/bin/python -I`: `tools/build_cell_scenario.py <scenario.toml>`, then `reports/2026-12-06-check-cell-scenario.py`, `-check-best-way-out-over-time.py`, `-check-demand-factor.py` and `-check-follower-share.py` with the same file, then `reports/2026-12-07-check-state-against-speed-limit-control.py`.
