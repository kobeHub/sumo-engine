# Decisions for the physical engine

Decisions belong to the researcher. Each row gives the researcher's own words, what they settle here, and the report with the evidence. The paper's decision list (D-numbers) lives in the DTSD-Journal folder and is not changed from here.

## Decided

| Date | Decision | The researcher's words | Evidence |
|---|---|---|---|
| 2026-12-06 | Base station positions come from OpenCelliD for now. They are estimates and are labelled so, with the credit line below. | "Use the opencelliD for now" | `reports/2026-12-06-congested-cell-on-best-first-trial.md`, Section 8 |
| 2026-12-07 | The engine of the trial is SUMO 1.22.0. | "Move to 1.22.0 and rerun the three checks" | same report, Section 4.1: only 1.22.0 gives the day of the BeST README; 1.28.0 and 1.29.0 break down after 18:00 |
| 2026-12-08 | The aim is a first workable physical environment with one MBS cell. A second cell may follow. Not everything has to be settled first. | "We might expand from one MBS-cell to two later, so there is no need to make everything perfect. We need the first workable physical environment." | - |
| 2026-12-08 | The simulator starts from the cell at Landsberger Allee and Storkower Straße, Berlin: centre 52.53054 N, 13.45366 E, radius 700 m, peak hour 14:00 to 15:00, on the BeST scenario. It becomes the engine's default scenario and the region of interest shown in the web page. | After the proposal of the same day: "Record these decision and commit. […] change the default scenario and let the frontend ui to display our region of interest." | `reports/2026-12-08-choice-of-the-first-cell.md` |
| 2026-12-08 | The Docker engine of this folder runs on SUMO 1.22.0 as well (`requirements.txt`; it was 1.29.0). | "confirm 1.22.0" | the default scenario was built and checked on 1.22.0 only; on the 1.22.0 image the server plays the Berlin cell, LuST and the demo grid (commits `2069351`, `b0b3129`) |

Credit line for every use of the base station positions: Cell tower data from OpenCellID (https://opencellid.org), licensed under CC BY-SA 4.0.

## What is current

| What | Where |
|---|---|
| The scenario | `scenarios/best-congested-cell-fourth-disc/`, entry file `cell.sumocfg`; 13:15 to 15:20 of the simulated day, 22,112 vehicles |
| Its settings | `configs/congested-cell-scenario-fourth-disc.toml` (cell, time window, MBS and SBS positions, seeds) |
| Cell, simulated area and base stations for a map | `scenarios/best-congested-cell-fourth-disc/region-of-interest.json`, written by `tools/write_region_of_interest.py` |
| Environment of the trial | `requirements-trial.txt` (SUMO 1.22.0); run the tools and checks with `CELL_TRIAL_CONFIG=configs/congested-cell-trial-sumo-1.22.0.toml` |
| Rebuilding the scenario | `tools/build_cell_scenario.py configs/congested-cell-scenario-fourth-disc.toml`; it needs the full-day run in `runs/best-baseline-day-sumo-1.22.0/` (out of git, 4.7 h to make) |

In the scenario the MBS stands at the estimated Telekom site 73 m from the cell centre, and the two SBS at estimated Telefónica sites 308 m and 688 m from it. These are other operators' macro sites, not small cells.

## Not decided

| Item | State |
|---|---|
| What "way out" means in a task: the exit road is fixed, or the driver may take another one | open. With the exit road fixed, live traffic adds nothing in this cell |
| The levels that count as "a jam" and "a loop that acts" | the researcher's to set |
| The SUMO row of the paper's decision list (D8) | still names 1.28.0 in the DTSD-Journal folder |
| The SBS footprint radius of 115 m | assumed, not fixed on record |
| Real small cells; true positions, heights and beam directions of the sites | no open source read here lists them; a person can read single sites on the regulator's map in a browser |
| How the map shows the cell | proposed on 2026-12-08: the base map of the whole city, opened on the simulated area, with the 700 m cell drawn as "cell (region of interest)" and not as a computed coverage. Built this way on 2026-12-08 in `app/static/index.html`, with the look gathered in `ROI_LOOK`; the researcher has not confirmed the look |
| The second MBS cell | not chosen; `reports/2026-12-08-choice-of-the-first-cell.md`, Section 5, names the nearest candidate |

## The other cells and the earlier engine versions

Four more cells went through the same checks (Köpenick Allende-Viertel, Pichelsberg, Neu-Westend, Köpenick Kietzer Vorstadt), and the first report was made on SUMO 1.28.0. Their settings, check scripts and outputs stay in `configs/` and `reports/` because the three reports take their numbers from them. Their scenario folders and runs are out of git and can be rebuilt.
