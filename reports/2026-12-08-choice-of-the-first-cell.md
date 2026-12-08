# Which cell to start the simulator from

**Date:** 2026-12-08. **Trigger:** the researcher's request of the same day: "Run the check and identify the most suitable region as the simulator starting point. We might expand from one MBS-cell to two later, so there is no need to make everything perfect. We need the first workable physical environment." **Engine:** SUMO 1.22.0, as decided on 2026-12-07. **Arithmetic:** the check scripts named in Section 7; every number below is measured and comes from their output files.

Cell tower data from OpenCellID (https://opencellid.org), licensed under CC BY-SA 4.0. Every base station position from it is an estimate, not a surveyed position.

## 1. Short answer

**Proposed starting point: the cell at Landsberger Allee and Storkower Straße (52.53054 N, 13.45366 E, radius 700 m, peak hour 14:00 to 15:00).** It is the fourth disc of the search. The choice is the researcher's.

| Why this cell | Measured |
|---|---|
| The real sites fit the paper's layout | a mast mapped in OpenStreetMap 18 m from the cell centre; estimated sites 308 m and 688 m from the MBS (paper: 300 m and 700 m) |
| It has the most askers | 710 in the peak hour; the other four cells have 364 to 384 |
| Its congestion does not hang on one junction | the worst road piece holds 0.05 of the time lost in the cut (Pichelsberg: 0.18) |
| Its congestion does not hang on the exact position | the eight discs 350 m away lose 59 to 74 s per starting car, against 74.8 s here (Pichelsberg: 29 to 74 s against 89.7 s) |
| There is room for a second cell | 79 estimated sites and 68 ranked discs that do not overlap it within 2,100 m |
| The cut scenario works | vehicle hours in the cell 1.026 of the full day; two runs identical; 186 times real time with a query of every road each step |

Its weak points: it leaves little room for more traffic (Section 4), and as built the gain from live traffic is small (Section 3).

## 2. What was run

The three checks of the brief's Section 6 were run on three more cells: the second, third and fourth disc of the search on the 1.22.0 day. With Köpenick and Pichelsberg from the report of 2026-12-07 this gives five cells, all on SUMO 1.22.0, each with 8 seeds. The second disc was asked for; the third and fourth were added so that the choice is among five.

Words used here. An **asker** is a car trip that starts inside the cell in the peak hour and leaves it. **Exit road fixed**: the asker keeps the road on which it leaves the cell, and the time is counted to the cell's border (reading A of the earlier reports; D19 as worded). **Exit road free**: the asker keeps the place it reached 500 m beyond the cell and may leave over any road (reading B). **Live traffic**: a route that is fastest by the mean road speeds of the last 90 s. **Plain map**: a route that is fastest by the speed limits alone. A difference is against the run of the same seed without followers, mean ± standard error; minus is faster.

## 3. The five cells side by side

Read from `2026-12-08-check-cells-side-by-side-output-sumo-1.22.0.txt`.

| | Köpenick, Allende-Viertel | Pichelsberg | Neu-Westend (second disc) | Köpenick, Kietzer Vorstadt (third disc) | Landsberger Allee (fourth disc) |
|---|---|---|---|---|---|
| Peak hour | 17:00 | 15:00 | 15:00 | 12:00 | 14:00 |
| Place in the search | 9 | 1 | 2 | 3 | 11 |
| Seconds lost before the border per starting car (search) | 83.2 | 89.7 | 85.6 | 83.7 | 74.8 |
| The same for the eight discs 350 m away: lowest, median, highest | 39, 60, 77 | 29, 33, 74 | 45, 78, 90 | 30, 70, 80 | 59, 66, 74 |
| Askers in the peak hour | 384 | 364 | 373 | 381 | 710 |
| Vehicles in the run | 10,300 | 6,803 | 10,227 | 12,401 | 22,112 |
| Cut against the full day, vehicle hours in the cell | 0.980 | 1.004 | 1.025 | 1.015 | 1.026 |
| Times real time, query of every road each step over TraCI | 271 | 595 | 386 | 261 | 186 |
| No followers: time to the border (lowest to highest seed) | 165 s (163 to 167) | 269 s (247 to 298) | 259 s (245 to 275) | 179 s (172 to 185) | 142 s (135 to 151) |
| Share of the time lost on the worst road piece | 0.09 | 0.18 | 0.09 | 0.05 | 0.05 |
| MBS: estimated site nearest to the centre | 62 m | 378 m | 234 m | 235 m | 73 m |
| SBS: estimated sites nearest to 300 m and 700 m from the MBS | 488 m, 768 m | 869 m, 916 m | 341 m, 714 m | 391 m, 750 m | 308 m, 688 m |
| Askers starting within 115 m of the two SBS (within 200 m) | 0, 3 (68, 5) | 0, 11 (0, 25) | 0, 0 (11, 0) | 18, 3 (56, 3) | 7, 7 (61, 29) |
| Estimated sites within 700 m, 1,400 m, 2,100 m | 4, 13, 26 | 2, 5, 16 | 7, 19, 50 | 5, 15, 30 | 9, 32, 79 |

What following does, every asker following:

| | Köpenick, Allende-Viertel | Pichelsberg | Neu-Westend | Köpenick, Kietzer Vorstadt | Landsberger Allee |
|---|---|---|---|---|---|
| Exit road fixed, live traffic | -6.0 ± 1.3 s | -5.2 ± 9.1 s | -2.7 ± 3.1 s | **+19.2 ± 4.1 s** | -2.2 ± 1.9 s |
| Exit road fixed, live traffic minus plain map | +2.5 ± 1.5 s | +7.7 ± 5.9 s | +1.0 ± 3.1 s | -16.3 ± 7.9 s | +1.5 ± 0.8 s |
| Exit road free, live traffic | -6.9 ± 1.1 s | -33.2 ± 6.1 s | -0.7 ± 4.4 s | **+31.6 ± 4.8 s** | -0.6 ± 2.6 s |
| Exit road free, live traffic minus plain map | +4.1 ± 1.3 s | -121.5 ± 7.1 s | +4.2 ± 1.9 s | -24.9 ± 12.1 s | **-8.6 ± 2.2 s** |
| Exit road free, answer 600 s old minus fresh | +0.7 ± 1.0 s | -0.5 ± 2.6 s | +9.4 ± 5.1 s | +14.3 ± 7.9 s | **+5.9 ± 2.1 s** |
| Askers doubled, exit road free, live traffic | -9.8 ± 1.7 s | -58.1 ± 5.9 s | -34.8 ± 15.4 s | -38.2 ± 9.2 s | -21.9 ± 7.5 s |
| Askers doubled, answer 600 s old minus fresh | -2.6 ± 2.4 s | +20.3 ± 1.7 s | +49.3 ± 16.8 s | +82.0 ± 5.9 s | +18.6 ± 11.9 s |
| Askers tripled, exit road free, live traffic | -76.5 ± 41.7 s | -105.5 ± 19.4 s | -118.8 ± 20.7 s | -24.9 ± 22.7 s | -45.1 ± 7.2 s |
| Askers tripled, answer 600 s old minus fresh | +5.3 ± 13.0 s | +47.3 ± 14.7 s | -14.2 ± 18.2 s | +113.6 ± 20.9 s | +31.6 ± 10.5 s |

- **Landsberger Allee**: as built, following changes little. With the exit road free, live traffic is 8.6 s better than the plain map and a fresh answer 5.9 s better than one 600 s old; all six ways of taking the road speeds agree on the first (`2026-12-07-check-state-against-speed-limit-control-fourth-disc-output-sumo-1.22.0.txt`). With more askers the gains grow and keep their sign. With the exit road fixed, live traffic adds nothing.
- **Köpenick, Kietzer Vorstadt** is the one cell where following makes the askers slower as built, and where an old answer is clearly worse. It is also the first to break with more traffic (Section 4).
- **Neu-Westend** shows nothing as built and large gains only with the askers doubled or tripled. No asker starts within 115 m of either SBS site.
- **Pichelsberg** and **Köpenick, Allende-Viertel**: as in the report of 2026-12-07. The Pichelsberg effect comes from one junction: the Heerstraße approach to the lights at Passenheimer Straße holds 0.18 of the time lost in the cut, with green in phases that sum to 27 s of 90 s (`2026-12-08-check-where-time-is-lost-in-a-cell-pichelsberg-output-sumo-1.22.0.txt`). Whether that signal plan is the real one was not checked.

## 4. More traffic

All traffic of the cut multiplied by a factor, 3 seeds. Time to the border, teleports per run in brackets.

| Factor | Köpenick, Allende-Viertel | Pichelsberg | Neu-Westend | Köpenick, Kietzer Vorstadt | Landsberger Allee |
|---|---|---|---|---|---|
| 1.0 | 165 s (3) | 280 s (1) | 263 s (5) | 182 s (1) | 141 s (3) |
| 1.1 | 186 s (3) | 326 s (18) | 303 s (3) | 274 s (35) | 208 s (9) |
| 1.2 | 196 s (56) | 517 s (132) | 310 s (24) | 560 s (142) | 292 s (58) |
| 1.25 | 229 s (77) | 695 s (209) | 311 s (38) | 608 s (172) | 377 s (136) |
| 1.5 | 377 s (300) | 947 s (666) | 715 s (734) | 1,216 s (1,037) | 645 s (855) |

Landsberger Allee slows from the first step: the time to the border is 1.5 times as long at factor 1.1 and 1.9 times at 1.15 (163 s at 1.05, 268 s at 1.15). Its useful range of the factor ends near 1.05. Köpenick Allende-Viertel and Neu-Westend hold up to 1.25. No level is named "a jam" here.

## 5. The proposed cell: where the stations stand

Read from `2026-12-08-check-site-placement-in-a-cell-fourth-disc-output-sumo-1.22.0.txt` and `configs/congested-cell-scenario-fourth-disc.toml`. Positions as found, nothing moved.

| Station | Position | How it is known | Distance |
|---|---|---|---|
| MBS | 52.53026 N, 13.45270 E | estimated site of Telekom, copy of 2024, from 3 LTE cells and 156 measurements | 73 m from the cell centre |
| The same place, two more signs | 52.53042 N, 13.45383 E; 52.53086 N, 13.45367 E | a mast mapped in OpenStreetMap (node/3964552110, tagged for mobile phone use, operator tag "DB InfraGO"); the estimated site of Vodafone in the copy of 2021 | 18 m and 36 m from the cell centre |
| SBS near 300 m | 52.52871 N, 13.45646 E | estimated site of Telefónica, copy of 2024 | 308 m from the MBS; 7 askers start within 115 m, 61 within 200 m |
| SBS near 700 m | 52.53292 N, 13.46184 E | estimated site of Telefónica, copy of 2024 | 688 m from the MBS; 7 askers within 115 m, 29 within 200 m |

- The askers start a median of 478 m from the MBS, the farthest 740 m.
- The two SBS positions are other operators' macro sites, not small cells. No open source read in this trial lists small cells for Berlin. The SBS radius of 115 m is assumed and not fixed on record.
- The mast's operator tag names the railway's infrastructure company. Whether public mobile operators use it is not known from the tag.
- A person can confirm these sites on the regulator's site map in a browser. It was not read here: it refuses scripted requests.
- For a second cell later: the best ranked disc that does not overlap this one lies 1,485 m away at 52.54018 N, 13.46881 E (60 s lost per starting car at 11:00, place 108 of 2,646). Estimated Telekom sites of the same copy lie 547 m, 627 m, 713 m and 865 m from the MBS.

The scenario is in `scenarios/best-congested-cell-fourth-disc/` (16 MB), entry file `cell.sumocfg`, window 13:15 to 15:20, 22,112 vehicles, 847 car road pieces, 344 detectors.

## 6. What is not confirmed, and what was not done

| Item | State |
|---|---|
| The choice of the cell | proposed here; the researcher's to make (assumed, D19) |
| Which reading of "way out" the task has | open. With the exit road fixed, live traffic adds nothing in the proposed cell |
| The proposed cell on another hour or with a closure | not run; the scenario check lists the roads that could be closed |
| The true positions, heights and beam directions of the sites | not read; OpenCelliD estimates lie a median of about 500 m from the true site in the test against Luxembourg |
| Real small cells | no open source lists them |
| The demand factor in a scaled full city | not run; the curve is for the cut only |
| The levels for "a jam" and "a loop that acts" | the researcher's to set |

- The cell was preferred for its sites, its askers and its steadiness, which do not depend on what following does. The follower results were read afterwards.
- Nothing was committed or pushed. The paper folder was not touched.

## 7. Where things are

| What | Where |
|---|---|
| The five cells side by side | `reports/2026-12-08-check-cells-side-by-side.py` and its output |
| Sites, askers and possible MBS positions per cell | `reports/2026-12-08-check-site-placement-in-a-cell.py`; outputs `…-pichelsberg-…`, `…-second-disc-…`, `…-third-disc-…`, `…-fourth-disc-…` |
| Where the time is lost per cell, and the signal plan at the worst road piece | `reports/2026-12-08-check-where-time-is-lost-in-a-cell.py`; same four outputs |
| The three checks per new cell | `reports/2026-12-06-check-{cell-scenario,best-way-out-over-time,demand-factor,follower-share}-<cell>-output-sumo-1.22.0.txt`, `reports/2026-12-07-check-state-against-speed-limit-control-<cell>-output-sumo-1.22.0.txt` |
| Scenario files | `configs/congested-cell-scenario-{second,third,fourth}-disc.toml`; scenarios in `scenarios/best-congested-cell-<cell>/` |
| Runs (out of git) | `runs/best-congested-cell-{second,third,fourth}-disc/`, logs in `runs/logs/` |
| Estimated sites of the first four discs, areas of the discs | `reports/2026-12-06-check-estimated-sites-output-sumo-1.22.0.txt`, `reports/2026-12-06-check-shortlist-areas-output-sumo-1.22.0.txt` |

One change to an existing script: `reports/2026-12-06-check-follower-share.py` now skips a group with no asker (Neu-Westend has none near its SBS sites) instead of stopping.
