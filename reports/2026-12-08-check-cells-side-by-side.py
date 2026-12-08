"""The cells that went through the three checks, side by side: which one is a workable starting point?

Reads, for every scenario file named on the command line, the run summaries of the follower-share and
demand-factor checks, the plain run of the cut, the output file of the scenario check (cut against the
full day, speed of the loop) and the search tables. No run is made here and nothing is chosen: the table
is the evidence for the researcher's choice.

Wording: an asker is a car trip that starts inside the cell in the peak hour and leaves it. 'Exit road
fixed': the asker keeps the road on which it leaves the cell, time counted to the cell's border.
'Exit road free': the asker keeps the place it reached 500 m beyond the cell and may leave over any road,
time counted to that place. 'Live traffic': the mean speed of every road over the last 90 s at the moment
of departure. 'Plain map': the speed limits only. A difference is against the run of the same seed
without followers, mean over the seeds +- standard error; minus is faster.
Run:  CELL_TRIAL_CONFIG=configs/congested-cell-trial-sumo-1.22.0.toml \
      .venv-sumo-1.22.0/bin/python -I reports/2026-12-08-check-cells-side-by-side.py <scenario.toml> [<scenario.toml> ...]
"""
import json
import math
import os
import re
import sys
import xml.etree.ElementTree as ET

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from cell_trial_common import Net, Tee, config, derived, path  # noqa: E402
from cell_model import CellModel  # noqa: E402

out = Tee(__file__)
cfg = config()
suffix = cfg["paths"].get("output_suffix", "")
net = Net()
z, g = np.load(derived("disc-search.npz")), np.load(derived("disc-grid.npz"))
gc, best = g["centres"], z["best"]
ranked = np.sort(best[~np.isnan(best)])[::-1]
STEP = float(g["step"])


def pm(d):
    d = np.asarray(d, dtype=float)
    return f"{d.mean():+.1f} +- {d.std(ddof=1) / math.sqrt(len(d)):.1f}"


rows = {}


def put(label, value):
    rows.setdefault(label, []).append(value)


names = []
for scn_file in sys.argv[1:]:
    m = CellModel(scn_file)
    scn, fc = m.scn, m.scn["follower_check"]
    tag = scn["paths"].get("output_tag", "")
    runs = path(scn["paths"]["runs"])
    seeds = fc["seeds"]
    pk0, pk1 = scn["window"]["peak_begin_s"], scn["window"]["peak_end_s"]
    names.append(os.path.basename(scn["paths"]["scenario"]))

    def run(target, share, delay=0, mult=1, factor=1.0, state=None, seed=None):
        pre = f"state-{state[0]}-{state[1]}s-" if state else ""
        d = os.path.join(runs, "follower-share", f"{pre}factor{factor}-askers-x{mult}-cell-{target}-delay{delay}-share{share}-seed{seed}")
        return json.load(open(os.path.join(d, "summary.json")))

    def t(target, share, **kw):
        key = "to_edge_s_all" if target == "edge-road" else "to_target_s_all"
        return np.array([run(target, share, seed=s, **kw)[key][0] for s in seeds])

    # ---- the place
    c = m.centre
    lon, lat = net.to_lonlat(c)[0]
    put("centre", f"{lat:.5f} N {lon:.5f} E")
    put("peak hour", f"{int(pk0 // 3600):02d}:00")
    j = int(np.argmin(np.hypot(*(gc - c).T)))
    h = int(pk0 // 3600)
    here = z["lost_to_edge"][j, h]
    put("search: seconds lost before the border per car starting inside, in that hour", f"{here:.1f}")
    put("search: place of that disc by its worst hour (overlapping discs counted)",
        "not ranked" if np.isnan(best[j]) else f"{int((ranked > best[j]).sum()) + 1} of {len(ranked)}")
    dist = np.hypot(*(gc - c).T)
    ring = np.flatnonzero((dist > 0) & (dist <= STEP * 1.5))
    v = z["lost_to_edge"][ring, h]
    v = v[~np.isnan(v)]
    put(f"search: the same figure for the {len(ring)} discs one grid step ({STEP:.0f} m) away: lowest, median, highest",
        f"{v.min():.0f}, {np.median(v):.0f}, {v.max():.0f}" if len(v) else "none")
    far = np.flatnonzero((dist >= 2 * m.radius) & (dist <= 3 * m.radius) & ~np.isnan(best))
    if len(far):
        k = int(far[np.argmax(best[far])])
        kl = net.to_lonlat(gc[k])[0]
        put("search: ranked discs that do not overlap this cell, up to 2100 m away (room for a second cell): number; the best of them",
            f"{len(far)}; {best[k]:.0f} s lost at {int(z['best_hour'][k]):02d}:00, {dist[k]:.0f} m away at {kl[1]:.5f} N {kl[0]:.5f} E, place {int((ranked > best[k]).sum()) + 1} of {len(ranked)}")
    else:
        put("search: ranked discs that do not overlap this cell, up to 2100 m away (room for a second cell): number; the best of them", "0")

    # ---- the cut
    txt = open(os.path.join(HERE, f"2026-12-06-check-cell-scenario{tag}-output{suffix}.txt"), encoding="utf-8").read()
    mm = re.search(r"whole peak \| vehicle hours ([\d.]+) ([\d.]+) ratio ([\d.]+) \| speed against the limit ([\d.]+) ([\d.]+)", txt)
    put("vehicle hours inside the cell in the peak: cut against full day", mm.group(3))
    put("speed against the limit inside the cell in the peak (cut)", mm.group(5))
    put("real-time factor with a query of every road each step over TraCI", re.search(r"TraCI over a socket, query each step \| \d+ \| (\d+)", txt).group(1))
    s0 = [run("edge-road", 0.0, seed=s) for s in seeds]
    put("vehicles in the run", str(s0[0]["vehicles_inserted"]))
    put("askers in the peak hour", str(s0[0]["askers_in_window"]))

    # ---- without followers
    e0, o0 = t("edge-road", 0.0), np.array([x["to_target_s_all"][0] for x in s0])
    put("no followers: time to the border, mean over 8 seeds (lowest to highest seed)", f"{e0.mean():.0f} s ({e0.min():.0f} to {e0.max():.0f})")
    put("no followers: spread over the seeds as a share of the mean", f"{(e0.max() - e0.min()) / e0.mean():.2f}")
    put("no followers: time to the place 500 m outside", f"{o0.mean():.0f} s")
    put("no followers: teleports per run", f"{np.mean([x['teleports'] for x in s0]):.1f}")

    # ---- every asker follows
    CONTROL = ("speed-limit", 0)
    for target, word, base in (("edge-road", "exit road fixed", e0), ("just-outside", "exit road free", o0)):
        live = t(target, 1.0)
        plain = t(target, 1.0, state=CONTROL)
        put(f"{word}: every asker follows live traffic", pm(live - base) + " s")
        put(f"{word}: every asker follows the plain map", pm(plain - base) + " s")
        put(f"{word}: live traffic minus plain map", pm(live - plain) + " s")
        put(f"{word}: answer 600 s old minus fresh answer", pm(t(target, 1.0, delay=600) - live) + " s")
    for mult in (2, 3):
        if [1.0, mult] not in fc["cases_demand_factor_and_asker_multiplier"]:
            continue
        b_e = t("edge-road", 0.0, mult=mult)
        b_o = np.array([run("edge-road", 0.0, mult=mult, seed=s)["to_target_s_all"][0] for s in seeds])
        put(f"askers x{mult}, no followers: time to the border (lowest to highest seed)", f"{b_e.mean():.0f} s ({b_e.min():.0f} to {b_e.max():.0f})")
        put(f"askers x{mult}, exit road fixed: every asker follows live traffic", pm(t("edge-road", 1.0, mult=mult) - b_e) + " s")
        put(f"askers x{mult}, exit road free: every asker follows live traffic", pm(t("just-outside", 1.0, mult=mult) - b_o) + " s")
        put(f"askers x{mult}, exit road free: answer 600 s old minus fresh", pm(t("just-outside", 1.0, mult=mult, delay=600) - t("just-outside", 1.0, mult=mult)) + " s")

    # ---- more traffic
    dc = scn["demand_check"]
    curve = []
    for f in dc["demand_factors"]:
        ss = [json.load(open(os.path.join(runs, "demand-factor", f"factor{f}-seed{s}", "summary.json"))) for s in dc["seeds"]]
        curve.append((f, np.mean([x["to_edge_s_all"][0] for x in ss]), np.mean([x["teleports"] for x in ss])))
    put("all traffic multiplied: factor: time to the border (teleports per run)", "; ".join(f"{f}: {a:.0f} s ({b:.0f})" for f, a, b in curve))
    first = next((f for f, a, b in curve if a > 1.5 * curve[0][1]), None)
    put("first factor tried at which the time to the border is more than 1.5 times that at factor 1.0 (illustration, not a level of 'a jam')", str(first))

    # ---- where the time is lost
    acc, begin = {}, None
    for ev, el in ET.iterparse(os.path.join(runs, "plain-run-1", "edgedata.xml"), events=("start", "end")):
        if ev == "start" and el.tag == "interval":
            begin = float(el.get("begin"))
        elif ev == "end" and el.tag == "edge":
            if pk0 <= begin < pk1 and el.get("timeLoss"):
                acc[el.get("id")] = acc.get(el.get("id"), 0.0) + float(el.get("timeLoss"))
            el.clear()
    loss = np.array(sorted(acc.values(), reverse=True))
    worst = max(acc, key=acc.get)
    put("time lost in the cut in the peak: share on the worst road piece, on the worst five", f"{loss[0] / loss.sum():.2f}, {loss[:5].sum() / loss.sum():.2f}")
    put("the worst road piece", f"{m.edge_label(m.index[worst])}, {m.dist[m.index[worst]]:.0f} m from the centre")

    # ---- the base stations as in the scenario file (ESTIMATED sites from OpenCelliD, CC BY-SA 4.0)
    mbs = np.array([scn["mbs"]["x"], scn["mbs"]["y"]])
    origin = np.array([m.mid[e[0]] for vid, dep, e in m.car_trips() if pk0 <= dep < pk1 and m.way_out(e, scn["loop"]["just_outside_m"])[0] is not None])
    d_mbs = np.hypot(*(origin - mbs).T)
    put("MBS (estimated site nearest to the centre): distance from the cell centre", f"{math.hypot(*(mbs - c)):.0f} m")
    put("askers to that MBS: median, farthest", f"{np.median(d_mbs):.0f} m, {d_mbs.max():.0f} m")
    sb = scn["sbs"]["sites"]
    put("the two SBS (estimated sites nearest to the paper's 300 m and 700 m): distance from the MBS", ", ".join(f"{math.hypot(s['x'] - mbs[0], s['y'] - mbs[1]):.0f} m" for s in sb))
    for r in (sb[0]["radius_m"], 200.0, 300.0):
        put(f"askers starting within {r:.0f} m of the two SBS" + (" (the assumed footprint)" if r == sb[0]["radius_m"] else " (illustration)"),
            ", ".join(str(int((np.hypot(*(origin - np.array([s['x'], s['y']])).T) <= r).sum())) for s in sb))
    est = [l.split("\t") for l in open(path(cfg["estimated_sites"]["folder"], "extracts", "estimated-sites-berlin-2024.tsv"), encoding="utf-8") if not l.startswith(("#", "operator"))]
    exy = np.array([[float(r[3]), float(r[4])] for r in est])
    de = np.hypot(*(exy - c).T)
    put("estimated sites of all operators (copy of 2024) within 700 m, 1400 m, 2100 m of the centre", ", ".join(str(int((de <= r).sum())) for r in (700, 1400, 2100)))

out("Cell tower data from OpenCellID (https://opencellid.org), licensed under CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/); site positions are estimates.")
out("SUMO 1.22.0; 8 seeds for the follower runs, 3 for the traffic factors. A difference within two standard errors of zero is not told from noise.")
out("")
out("what | " + " | ".join(names))
for label, values in rows.items():
    out(f"{label} | " + " | ".join(values))
