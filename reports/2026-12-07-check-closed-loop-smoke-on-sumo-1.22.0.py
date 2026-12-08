"""Smoke test of the closed loop on SUMO 1.22.0: does the harness of the three checks run with the 1.22.0
binary and the 1.22.0 Python bindings, over libsumo and over TraCI? One seed, one run each; not a repeat of
the checks. The cut scenario is the one built from the 1.28.0 day.

The three runs were made with the Python of .venv-sumo-1.22.0 (eclipse-sumo, libsumo, traci, sumolib 1.22.0):
  .venv-sumo-1.22.0/bin/python -I tools/cell_closed_loop.py configs/congested-cell-scenario.toml \
      --out runs/best-congested-cell/smoke-sumo-1.22.0/libsumo --backend libsumo
  ... --out runs/best-congested-cell/smoke-sumo-1.22.0/traci --backend traci
  ... --out runs/best-congested-cell/smoke-sumo-1.22.0/share-1 --share 1.0   (backend as printed below)
They ran while ten other SUMO runs loaded the machine, so the speeds printed are not clean figures.
This script only reads their summary.json files.
Run:    .venv-sumo-<version>/bin/python -I reports/2026-12-07-check-closed-loop-smoke-on-sumo-1.22.0.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from cell_trial_common import Tee, path  # noqa: E402

out = Tee(__file__)
out("closed loop on SUMO 1.22.0, cut scenario, seed and settings as printed; one run each")
out("run | backend | share of askers that follow | askers | s to the edge | s to the target | routes changed | route changes that failed | teleports | simulated s per wall-clock s")
for name in ("libsumo", "traci", "share-1"):
    s = json.load(open(path("runs", "best-congested-cell", "smoke-sumo-1.22.0", name, "summary.json")))
    out(f"  {name} | {s['backend']} | {s['share']} | {s['askers_in_window']} | {s['to_edge_s_all'][0]:.2f} | {s['to_target_s_all'][0]:.2f} |"
        f" {s['routes_changed']} | {s['set_route_failed']} | {s['teleports']} | {s['simulated_per_wall']:.0f}"
        f" (seed {s['seed']}, state {s['state']} over {s['state_window_s']} s, every edge queried each step: {s['query_each_step']}, edges {s['edges_queried']})")
