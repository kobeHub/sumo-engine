"""Is a route from any picture of the state better than a route from the speed limits alone?

Reads the runs of the last block of reports/2026-12-06-check-follower-share.py (every asker of the cell
follows, answer delay 0 s) and compares each picture of the state with the control (fastest way by the
speed limits, no state), seed by seed: mean over the seeds of (time with the picture - time with the
control) +- its standard error (standard deviation over the seeds / square root of their number).
Negative: the picture is faster than the control. Within two standard errors of zero: not told from noise.
No run is made here.
Run:  .venv-sumo-<version>/bin/python -I reports/2026-12-07-check-state-against-speed-limit-control.py <scenario.toml>
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from cell_trial_common import Tee, path  # noqa: E402
from cell_model import CellModel  # noqa: E402

scn_file = os.path.abspath(sys.argv[1])
scn = CellModel(scn_file).scn
fc = scn["follower_check"]
out = Tee(os.path.join(HERE, os.path.basename(__file__).replace(".py", scn["paths"].get("output_tag", "") + ".py")))
runs = os.path.join(path(scn["paths"]["runs"]), "follower-share")
DEFAULT = ("step-mean", int(scn["loop"]["state_window_s"]))
CONTROL = ("speed-limit", 0)
PICTURES = [DEFAULT, ("step-mean", 180), ("vehicle-weighted", 90), ("vehicle-weighted", 180), ("vehicle-weighted", 600), ("vehicle-weighted", 1800)]


def value(factor, v, target, seed):
    d = os.path.join(runs, f"state-{v[0]}-{v[1]}s-factor{factor}-askers-x1-cell-{target}-delay0-share1.0-seed{seed}")
    s = json.load(open(os.path.join(d, "summary.json")))
    return s["to_edge_s_all" if target == "edge-road" else "to_target_s_all"][0]


out("scenario:", os.path.relpath(scn_file, path()), "| seeds", fc["seeds"])
out("every asker of the cell follows, answer delay 0 s; time with the picture minus time with the speed-limit control, same seed: mean +- standard error (s)")
for factor in fc.get("state_check_demand_factors", [1.0]):
    out("")
    out(f"demand factor {factor}: how the mean speed of an edge is taken | window s | A. time to the cell's edge | B. time to the place just outside")
    worst = []
    for v in PICTURES:
        cells = []
        for target in ("edge-road", "just-outside"):
            d = np.array([value(factor, v, target, s) - value(factor, CONTROL, target, s) for s in fc["seeds"]])
            mean, se = d.mean(), d.std(ddof=1) / np.sqrt(len(d))
            cells.append(f"{mean:+.1f} +- {se:.1f}" + (" (faster than the control by more than two standard errors)" if mean < -2 * se else
                                                         " (slower than the control by more than two standard errors)" if mean > 2 * se else ""))
            worst.append(mean / se)
        out(f"  {v[0]} | {v[1]} | " + " | ".join(cells))
    out(f"  of the {len(worst)} comparisons: faster than the control by more than two standard errors {sum(1 for w in worst if w < -2)},"
        f" slower by more than two {sum(1 for w in worst if w > 2)}, within two {sum(1 for w in worst if abs(w) <= 2)}")


# ------------------------------------------------------------------ fresh answer against the answer 600 s old
def share_value(scale, mult, target, delay, share, seed):
    d = os.path.join(runs, f"factor{scale}-askers-x{mult}-cell-{target}-delay{delay}-share{share}-seed{seed}")
    s = json.load(open(os.path.join(d, "summary.json")))
    return s["to_edge_s_all" if target == "edge-road" else "to_target_s_all"][0]


delays = fc["answer_delays_s"]
if len(delays) == 2:
    out("")
    out(f"answer {delays[1]} s old minus fresh answer, same seed and same share of followers (state: step-mean over {DEFAULT[1]} s): mean +- standard error (s);")
    out("positive: the old answer is slower")
    out("  askers multiplied by | share of followers | A. time to the cell's edge | B. time to the place just outside")
    for scale, mult in fc["cases_demand_factor_and_asker_multiplier"]:
        for share in fc["shares"]:
            if share == 0:
                continue
            cells = []
            for target in ("edge-road", "just-outside"):
                d = np.array([share_value(scale, mult, target, delays[1], share, s) - share_value(scale, mult, target, delays[0], share, s) for s in fc["seeds"]])
                mean, se = d.mean(), d.std(ddof=1) / np.sqrt(len(d))
                cells.append(f"{mean:+.1f} +- {se:.1f}" + (" (more than two standard errors)" if abs(mean) > 2 * se else ""))
            out(f"  {mult} (demand factor {scale}) | {share} | " + " | ".join(cells))


# ------------------------------------------------------------------ on which road the askers leave the cell
from collections import Counter  # noqa: E402

m = CellModel(scn_file)


def exits(folder_name):
    """Askers per road on which they leave the cell (name of the last edge inside; the ways-out check names the first
    edge outside, so its list differs), mean over the seeds; mean time to the place outside per road."""
    n, t = Counter(), {}
    for seed in fc["seeds"]:
        for a in json.load(open(os.path.join(runs, folder_name.format(seed=seed), "askers.json"))):
            if a.get("exit_edge") is None:
                n["(not at the edge by the end)"] += 1
                continue
            name = m.edge_label(m.index[a["exit_edge"]])
            n[name] += 1
            if a.get("to_target_s") is not None:
                t.setdefault(name, []).append(a["to_target_s"])
    k = len(fc["seeds"])
    return {name: (c / k, float(np.mean(t[name])) if name in t else None) for name, c in n.items()}


for factor in fc.get("state_check_demand_factors", [1.0]):
    cols = [("no followers", f"state-{DEFAULT[0]}-{DEFAULT[1]}s-factor{factor}-askers-x1-cell-edge-road-delay0-share0.0-seed{{seed}}"),
            ("all follow, speed-limit control", f"state-speed-limit-0s-factor{factor}-askers-x1-cell-just-outside-delay0-share1.0-seed{{seed}}"),
            (f"all follow, state ({DEFAULT[0]} over {DEFAULT[1]} s)", f"state-{DEFAULT[0]}-{DEFAULT[1]}s-factor{factor}-askers-x1-cell-just-outside-delay0-share1.0-seed{{seed}}")]
    tabs = [exits(f) for _, f in cols]
    out("")
    out(f"demand factor {factor}, reading B: the road on which each asker leaves the cell (name of the last edge inside); askers per run (mean over the seeds) and their mean time to the place just outside (s)")
    out("  road | " + " | ".join(c for c, _ in cols))
    for name in sorted(set().union(*tabs), key=lambda x: -tabs[0].get(x, (0, 0))[0]):
        cells = []
        for tab in tabs:
            c, tt = tab.get(name, (0.0, None))
            cells.append(f"{c:.1f} askers" + (f", {tt:.0f} s" if tt is not None else ""))
        out(f"  {name} | " + " | ".join(cells))
