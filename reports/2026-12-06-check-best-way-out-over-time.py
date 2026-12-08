"""First check of the brief's Section 6: does the best way out of the cell change during the peak,
so that a fresh state matters?

Read from the plain run of the cut (edge output per minute); no vehicle is rerouted here, so this is
what one more car would meet in the traffic as simulated. Travel time of an edge in a minute =
length / (distance driven / vehicle seconds) over the last [loop] offline_window_min minutes; the
speed limit where no vehicle was seen; never slower than [loop] min_speed_mps.

Two readings of "way out", as in the ways-out check:
  A. same edge road: from the asker's first edge to the edge on which its trip left the cell, inside the cell
  B. same place just outside: to the edge its trip reached [loop] just_outside_m beyond the cell, over any edge road
For every asker of the peak (a car trip that starts inside and leaves), with its own departure time t:
  the fastest way for a car leaving at t when travel times change as it drives (the reference),
  and the time the car would need on: the way that is fastest at the speed limit; the way its trip has in
  the scenario; the way that looks fastest in the state of t - 600 s; the way that looks fastest in the state of t.
Run:  .venv-sumo-<version>/bin/python -I reports/2026-12-06-check-best-way-out-over-time.py <scenario.toml>
"""
import os
import sys
from collections import Counter, defaultdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from cell_trial_common import Tee, path  # noqa: E402
import edge_tables  # noqa: E402
from cell_model import CellModel  # noqa: E402

scn_file = os.path.abspath(sys.argv[1])
m = CellModel(scn_file)
scn = m.scn
loop = scn["loop"]
out = Tee(os.path.join(HERE, os.path.basename(__file__).replace(".py", scn["paths"].get("output_tag", "") + ".py")))
run = os.path.join(path(scn["paths"]["runs"]), sys.argv[2] if len(sys.argv) > 2 else "plain-run-1")
pk0, pk1 = scn["window"]["peak_begin_s"], scn["window"]["peak_end_s"]
STALE = loop.get("answer_delay_s", 600)

iv, data = edge_tables.read_edge_data(os.path.join(run, "edgedata.xml"), m.index, m.n)
period = float(iv[0, 1] - iv[0, 0])
t_begin = float(iv[0, 0])
F = edge_tables.FIELDS
samp, dist = data[F.index("sampledSeconds")].astype(float), data[F.index("distance")].astype(float)
W = int(loop.get("offline_window_min", 3))
LONGER_WINDOWS = (10, 30)                         # minutes; compared with W to see whether a short window misleads
cs, cd = np.cumsum(samp, axis=1), np.cumsum(dist, axis=1)


def windowed(w):
    """Travel times [edge, minute]; column k describes the w minutes that end at iv[k, 1]."""
    ws, wd = cs.copy(), cd.copy()
    ws[:, w:] -= cs[:, :-w]
    wd[:, w:] -= cd[:, :-w]
    speed = np.where(ws > 0, wd / np.maximum(ws, 1e-9), m.speed[:, None])
    return m.length[:, None] / np.clip(speed, loop["min_speed_mps"], None)


tt = windowed(W)
tt_longer = {w: windowed(w) for w in LONGER_WINDOWS}
n_iv = tt.shape[1]
in_peak = (iv[:, 0] >= pk0) & (iv[:, 1] <= pk1)
ps, pd = samp[:, in_peak].sum(axis=1), dist[:, in_peak].sum(axis=1)
tt_peak_mean = m.length / np.clip(np.where(ps > 0, pd / np.maximum(ps, 1e-9), m.speed), loop["min_speed_mps"], None)


def state_at(t, table=None):
    """Travel times as known at time t: the last full window that ended by t."""
    k = int((t - t_begin) // period) - 1
    return (tt if table is None else table)[:, min(max(k, 0), n_iv - 1)]


def experienced(p, t):
    """What a car starting at t meets along p: each edge at the value of the minute in which it is entered."""
    return m.travel_time_along(p, t, tt1, t_begin, period)


# per-minute travel times without the window, for what a car meets while driving
sp1 = np.where(samp > 0, dist / np.maximum(samp, 1e-9), np.nan)
for k in range(1, n_iv):                          # an empty minute keeps the last value seen
    sp1[:, k] = np.where(np.isnan(sp1[:, k]), sp1[:, k - 1], sp1[:, k])
sp1 = np.where(np.isnan(sp1), m.speed[:, None], sp1)
tt1 = m.length[:, None] / np.clip(sp1, loop["min_speed_mps"], None)

askers = []
for vid, dep, e in m.car_trips():
    if pk0 <= dep < pk1:
        k, mm = m.way_out(e, loop["just_outside_m"])
        if k is not None:
            askers.append((vid, dep, e, k, mm))
out(f"askers of the peak ({pk0} to {pk1} s): {len(askers)}; edge output period {period:.0f} s, state window {W} min, answer delay used for the stale state {STALE} s")
out("the reference knows every minute in advance, traffic-light waits included; no real answer can reach it, so the extras below are upper bounds on what there is to gain")
moving = samp[m.inside][:, (iv[:, 0] >= pk0) & (iv[:, 1] <= pk1)]
out(f"edges inside the cell with a vehicle in a given minute of the peak: {np.mean(moving > 0):.2f} of edge-minutes (elsewhere the travel time is the last one seen, or the limit)")

# ---- how good is this way of costing a route? the trip's own way, costed as above, against the time the same
#      car really took to the cell's edge in the run
import xml.etree.ElementTree as ET  # noqa: E402
by_id = {vid: (e, k) for vid, t, e, k, mm in askers}
est, real = [], []
for ev, el in ET.iterparse(os.path.join(run, "vehroute.xml"), events=("end",)):
    if el.tag == "vehicle":
        if el.get("id") in by_id:
            e, k = by_id[el.get("id")]
            r = el.find("route")
            ex = [float(x) for x in (r.get("exitTimes") or "").split()]
            if k < len(ex) and ex[k] >= 0:
                dep = float(el.get("depart"))
                real.append(ex[k] - dep)
                est.append(experienced(e[:k + 1], dep))
        el.clear()
est, real = np.array(est), np.array(real)
out("")
out(f"how well a route is costed here: the trip's own way to the cell's edge, costed minute by minute, against the time the same car took in the run ({len(real)} askers):")
out(f"  mean in the run {real.mean():.0f} s, mean as costed {est.mean():.0f} s; mean of the absolute difference per asker {np.abs(est - real).mean():.0f} s;"
    f" correlation {np.corrcoef(est, real)[0, 1]:.2f}; askers costed within 30 s of the run {np.mean(np.abs(est - real) <= 30):.2f}")
out("  differences between two ways that are smaller than this error cannot be read from the tables below; the follower-share check drives the routes in SUMO")

for reading, label in (("A", "A. same edge road, way inside the cell"), ("B", f"B. same place {loop['just_outside_m']:.0f} m beyond the cell, any edge road")):
    allowed = m.inside if reading == "A" else None
    res = defaultdict(list)
    differs = Counter()
    exit_differs = Counter()
    n = 0
    for vid, t, e, k, mm in askers:
        src, tgt = e[0], (e[k] if reading == "A" else e[mm])
        own = e[:k + 1] if reading == "A" else e[:mm + 1]
        ref_cost, ref = m.best_path_over_time(t, tt1, t_begin, period, src, tgt, allowed)
        if ref is None:
            continue
        if reading == "A" and not all(m.inside[x] for x in own):
            continue
        n += 1
        ways = {"at the speed limit": m.best_path(m.free_tt, src, tgt, allowed)[1], "the trip's own way": own,
                f"state of t - {STALE} s": m.best_path(state_at(t - STALE), src, tgt, allowed)[1],
                "state of t": m.best_path(state_at(t), src, tgt, allowed)[1]}
        for w_min, table in tt_longer.items():
            ways[f"state of t, mean over the last {w_min} min"] = m.best_path(state_at(t, table), src, tgt, allowed)[1]
        ways["mean of the whole peak hour (known only afterwards)"] = m.best_path(tt_peak_mean, src, tgt, allowed)[1]
        res["reference"].append(ref_cost)
        for name, p in ways.items():
            c = experienced(p, t)
            res[name].append(c)
            differs[name] += p != ref
            if reading == "B":
                exit_differs[name] += m.way_out(p, 0)[0] is not None and m.way_out(ref, 0)[0] is not None and \
                    m.names[p[m.way_out(p, 0)[0] + 1]] != m.names[ref[m.way_out(ref, 0)[0] + 1]]
    out("")
    out(f"{label}: {n} askers")
    r = np.array(res["reference"])
    out(f"  fastest way for a car leaving at t, travel times changing as it drives (reference): mean {r.mean():.0f} s, median {np.median(r):.0f} s")
    out("  way chosen from | mean time s | mean extra over the reference s | extra as share of the reference | askers with 30 s or more extra | askers whose way differs from the reference"
        + (" | whose edge road differs" if reading == "B" else ""))
    for name in ["at the speed limit", "the trip's own way", f"state of t - {STALE} s", "state of t"] \
            + [f"state of t, mean over the last {w_min} min" for w_min in LONGER_WINDOWS] + ["mean of the whole peak hour (known only afterwards)"]:
        c = np.array(res[name])
        out(f"  {name} | {c.mean():.0f} | {(c - r).mean():.1f} | {(c - r).sum() / r.sum():.3f} | {np.mean(c - r >= 30):.3f} | {differs[name] / n:.2f}"
            + (f" | {exit_differs[name] / n:.2f}" if reading == "B" else ""))

    # how often the way that looks best changes, minute by minute, for the pairs asked for most
    pairs = Counter((e[0], e[k] if reading == "A" else e[mm]) for vid, t, e, k, mm in askers)
    minutes = np.arange(pk0, pk1 + 1, 60)
    changes, distinct, modal, w, roads = [], [], [], [], []
    for (src, tgt), cnt in pairs.most_common(loop.get("pairs_scanned", 150)):
        seq, rd = [], []
        for t in minutes:
            p = m.best_path(state_at(t), src, tgt, allowed)[1]
            if p is None:
                break
            seq.append(tuple(p))
            if reading == "B":
                k = m.way_out(p, 0)[0]
                rd.append(m.names[p[k + 1]] if k is not None else "")
        if len(seq) < len(minutes):
            continue
        changes.append(sum(a != b for a, b in zip(seq, seq[1:])))
        distinct.append(len(set(seq)))
        modal.append(Counter(seq).most_common(1)[0][1] / len(seq))
        w.append(cnt)
        if reading == "B":
            roads.append((sum(a != b for a, b in zip(rd, rd[1:])), len(set(rd))))
    w = np.array(w, dtype=float)
    out(f"  the way that looks fastest, minute by minute over the peak ({len(minutes)} states), for the {len(w)} origin-target pairs asked for most ({int(w.sum())} askers), weighted by askers:")
    out(f"    changes of the fastest way: mean {np.average(changes, weights=w):.1f}; pairs with no change at all: {np.average(np.array(changes) == 0, weights=w):.2f};"
        f" different fastest ways seen: mean {np.average(distinct, weights=w):.1f}; share of minutes in which the most frequent one is the fastest: {np.average(modal, weights=w):.2f}")
    if reading == "B":
        rc = np.array(roads)
        out(f"    changes of the edge road of the fastest way: mean {np.average(rc[:, 0], weights=w):.1f}; pairs whose edge road never changes: {np.average(rc[:, 0] == 0, weights=w):.2f};"
            f" different edge roads seen: mean {np.average(rc[:, 1], weights=w):.1f}")
