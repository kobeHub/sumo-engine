"""The same BeST day on SUMO 1.28.0 (the pinned engine, D8) and on SUMO 1.22.0 (the release the BeST README
names): teleports and speed per hour, and the three shortlisted discs in both.

Inputs: runs/best-baseline-day/ and runs/best-baseline-day-sumo-1.22.0/ (stdout.txt, edgedata-900s.xml),
        runs/derived/shortlist.json
Works while the 1.22.0 day is still running: only hours that are complete in both runs are compared.
Once both days are complete and the disc search has run on both (the second with
CELL_TRIAL_CONFIG=configs/congested-cell-trial-sumo-1.22.0.toml), the two searches are compared too.
SUMO 1.22.0 does not write the 'distance' field of the edge output, so speed against the limit is taken here
from the 'speed' field of both versions (sum of speed x vehicle seconds over sum of limit x vehicle seconds).
The search uses 'distance'; its values for 1.28.0 are a little lower than the ones printed here.
Run:    .venv-sumo-<version>/bin/python -I reports/2026-12-06-check-sumo-version-comparison.py
"""
import json
import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from cell_trial_common import Net, Tee, config, derived, path  # noqa: E402
from disc_grid import Grid  # noqa: E402
import edge_tables  # noqa: E402

out = Tee(__file__)
net, grid = Net(), Grid()
RUNS = {"1.28.0": path("runs", "best-baseline-day"), "1.22.0": path("runs", "best-baseline-day-sumo-1.22.0")}
TP = re.compile(r"Teleporting vehicle '[^']*'; .*?time=([0-9]+(?:\.[0-9]+)?)")


def teleports_per_hour(run):
    c = np.zeros(24, dtype=int)
    done = False
    with open(os.path.join(run, "stdout.txt"), errors="replace") as f:
        for line in f:
            m = TP.search(line)
            if m:
                c[min(int(float(m.group(1)) // 3600), 23)] += 1
            elif line.startswith("sumo exit="):
                done = line.strip()
    return c, done


tel = {v: teleports_per_hour(r) for v, r in RUNS.items()}
FIELDS = ["sampledSeconds", "timeLoss", "speed"]


def tables(version):
    """Edge output of one run as arrays; kept in runs/derived once the run is complete."""
    cache = derived(f"version-comparison-{version}-edge-tables.npz")
    if tel[version][1] and os.path.exists(cache):
        z = np.load(cache)
        iv, data = z["intervals"], z["data"]
    else:
        iv, data = edge_tables.read_edge_data(os.path.join(RUNS[version], "edgedata-900s.xml"), net.index, net.n, FIELDS)
        if tel[version][1]:
            np.savez_compressed(cache, intervals=iv, data=data)
    return iv, {name: data[k] for k, name in enumerate(FIELDS)}


iv_a, ed_a = tables("1.28.0")
iv_b, ed_b = tables("1.22.0")
hours_b = len(iv_b) // 4
out("state of the 1.22.0 day:", tel["1.22.0"][1] or "still running", "| quarter hours written:", len(iv_b), "| whole hours compared:", hours_b)
out("")


def hourly(ed, n_hours, weights=None):
    """Speed against the limit and share of vehicle time lost per hour, over all edges or with edge weights."""
    res = []
    for h in range(n_hours):
        s = ed["sampledSeconds"][:, 4 * h:4 * h + 4].sum(axis=1).astype(np.float64)
        d = (ed["speed"][:, 4 * h:4 * h + 4].astype(np.float64) * ed["sampledSeconds"][:, 4 * h:4 * h + 4]).sum(axis=1)
        l = ed["timeLoss"][:, 4 * h:4 * h + 4].sum(axis=1).astype(np.float64)
        if weights is not None:
            s, d, l = s * weights, d * weights, l * weights
        res.append((d.sum() / max((s * net.speed).sum(), 1e-9), l.sum() / max(s.sum(), 1e-9), s.sum() / 3600))
    return res


city_a, city_b = hourly(ed_a, 24), hourly(ed_b, hours_b)
out("whole city per hour: teleports 1.28.0 | 1.22.0 || speed against the limit 1.28.0 | 1.22.0 || share of vehicle time lost 1.28.0 | 1.22.0")
for h in range(24):
    b = h < hours_b
    out(f"  {h:02d}:00  {tel['1.28.0'][0][h]:6d} | {tel['1.22.0'][0][h] if b else '-':>6} || {city_a[h][0]:.3f} | {('%.3f' % city_b[h][0]) if b else '-'} || {city_a[h][1]:.3f} | {('%.3f' % city_b[h][1]) if b else '-'}")
out(f"  hours 00 to {hours_b - 1:02d}: teleports {tel['1.28.0'][0][:hours_b].sum()} | {tel['1.22.0'][0][:hours_b].sum()}")
out(f"  whole day on 1.28.0: {tel['1.28.0'][0].sum()} teleport warnings" + (f"; whole day on 1.22.0: {tel['1.22.0'][0].sum()}" if tel["1.22.0"][1] else ""))

if hours_b == 24:
    def whole_day(ed):
        sec = ed["sampledSeconds"].astype(np.float64)
        return ((ed["speed"].astype(np.float64) * sec).sum() / (sec.sum(axis=1) * net.speed).sum(), ed["timeLoss"].astype(np.float64).sum() / sec.sum(), sec.sum() / 3600)
    wa, wb = whole_day(ed_a), whole_day(ed_b)
    out(f"  whole day, speed against the limit from the 'speed' field: {wa[0]:.3f} | {wb[0]:.3f} || share of vehicle time lost {wa[1]:.3f} | {wb[1]:.3f} || vehicle hours {wa[2]:.0f} | {wb[2]:.0f}")
    out("  (from the 'distance' field, which only 1.28.0 writes, the whole day on 1.28.0 gives 0.647: check-baseline-day-against-readme-output.txt)")
    for name, lo, hi in (("00:00 to 16:00", 0, 16), ("16:00 to 18:00", 16, 18), ("18:00 to 23:00", 18, 23)):
        out(f"  {name}: teleports {tel['1.28.0'][0][lo:hi].sum()} | {tel['1.22.0'][0][lo:hi].sum()}")

F = grid.share().tocsr()
out("")
out("the shortlisted discs in both versions (all vehicle time inside the disc): hour | speed against the limit 1.28.0 | 1.22.0 || share of vehicle time lost 1.28.0 | 1.22.0 || vehicle hours 1.28.0 | 1.22.0")
for s in json.load(open(derived("shortlist.json")))[:3]:
    w = np.asarray(F[s["disc"]].todense()).ravel()
    a, b = hourly(ed_a, 24, w), hourly(ed_b, hours_b, w)
    out(f"  disc rank {s['rank']} at {s['lat']:.5f} N {s['lon']:.5f} E, ranked hour {s['hour']:02d}:00")
    for h in sorted(set([s["hour"]] + [x for x in (8, 14, 17) if x < hours_b])):
        if h < hours_b:
            out(f"     {h:02d}:00 | {a[h][0]:.3f} | {b[h][0]:.3f} || {a[h][1]:.3f} | {b[h][1]:.3f} || {a[h][2]:.0f} | {b[h][2]:.0f}")
        else:
            out(f"     {h:02d}:00 | {a[h][0]:.3f} | not reached yet")

# ----------------------------------------------------------------- the disc search in both versions
SEARCH = {"1.28.0": path("runs", "derived"), "1.22.0": path("runs", "derived-sumo-1.22.0")}
if hours_b == 24 and all(os.path.exists(os.path.join(d, "disc-search.npz")) for d in SEARCH.values()):
    cfg_rank = config()["ranking"]
    S = {v: np.load(os.path.join(d, "disc-search.npz")) for v, d in SEARCH.items()}
    L = {v: json.load(open(os.path.join(d, "shortlist.json"))) for v, d in SEARCH.items()}

    def place(v, d):
        """Place of a disc among the ranked discs of one version (overlapping discs counted), by its best ranked hour."""
        b = S[v]["best"]
        return "not ranked" if np.isnan(b[d]) else f"place {int((b > b[d]).sum()) + 1} of {int((~np.isnan(b)).sum())} at {int(S[v]['best_hour'][d]):02d}:00 with {b[d]:.0f} s lost"

    out("")
    out("the disc search in both versions (same rule and floors; outputs check-disc-search-output.txt and ...-output-sumo-1.22.0.txt)")
    out("  first six discs that do not overlap, per version: centre at hour = s lost")
    for v in SEARCH:
        out(f"    {v}: " + "; ".join(f"{s['lat']:.4f},{s['lon']:.4f} at {s['hour']:02d}:00 = {S[v]['lost_to_edge'][s['disc'], s['hour']]:.0f}" for s in L[v][:6]))
    for v, other in (("1.28.0", "1.22.0"), ("1.22.0", "1.28.0")):
        out(f"  the first three discs of {v}, and the same discs on {other}:")
        for s in L[v][:3]:
            d, h = s["disc"], s["hour"]
            out(f"    disc {s['lat']:.5f} N {s['lon']:.5f} E, rank {s['rank']} on {v} at {h:02d}:00")
            for w in (v, other):
                z = S[w]
                out(f"       on {w} at {h:02d}:00: askers {int(z['n_left'][d, h])}, {z['mean_egress'][d, h]:.0f} s to the edge, {z['lost_to_edge'][d, h]:.0f} s lost,"
                    f" speed against the limit {z['speed_ratio'][d, h]:.2f}, teleports inside or near {int(z['teleports_near'][d, h])},"
                    f" edge roads in effect {z['eff_exit_edges'][d, h]:.1f}; this hour is {'ranked' if not np.isnan(z['score'][d, h]) else 'not ranked'}; the disc: {place(w, d)}")
    d1 = L["1.28.0"][0]["disc"]
    out(f"  disc 1 of 1.28.0 ({L['1.28.0'][0]['lat']:.5f} N {L['1.28.0'][0]['lon']:.5f} E) per hour: askers 1.28.0 | 1.22.0 || s lost to the edge || teleports inside or near")
    for h in range(6, 21):
        a, b = S["1.28.0"], S["1.22.0"]
        out(f"     {h:02d}:00  {int(a['n_left'][d1, h]):4d} | {int(b['n_left'][d1, h]):4d} || {a['lost_to_edge'][d1, h]:4.0f} | {b['lost_to_edge'][d1, h]:4.0f} || {int(a['teleports_near'][d1, h]):3d} | {int(b['teleports_near'][d1, h]):3d}")
    # how much one disc-hour differs between the two versions, where neither teleports
    a, b = S["1.28.0"], S["1.22.0"]
    for name, lo, hi in (("05:00 to 16:00", 5, 16), ("16:00 to 18:00", 16, 18)):
        sel = np.zeros(a["score"].shape, dtype=bool)
        sel[:, lo:hi] = True
        sel &= ~np.isnan(a["score"]) & ~np.isnan(b["score"])
        x, y = a["lost_to_edge"][sel], b["lost_to_edge"][sel]
        out(f"  disc-hours ranked in both versions, {name}: {int(sel.sum())}; s lost to the edge, 1.22.0 minus 1.28.0: mean {np.mean(y - x):+.1f},"
            f" mean absolute {np.mean(np.abs(y - x)):.1f}, 90th percentile of the absolute difference {np.percentile(np.abs(y - x), 90):.1f}; correlation {np.corrcoef(x, y)[0, 1]:.3f}")
    both = ~np.isnan(a["best"]) & ~np.isnan(b["best"])
    out(f"  discs ranked in both versions: {int(both.sum())}; correlation of the disc's best s lost {np.corrcoef(a['best'][both], b['best'][both])[0, 1]:.3f};"
        f" same best hour in {np.mean(a['best_hour'][both] == b['best_hour'][both]):.2f} of them")
    out(f"  (floors: at least {cfg_rank['min_starts_per_hour']} askers, at least {cfg_rank['min_edge_roads_in_effect']} edge roads in effect, at most {cfg_rank['max_teleports_in_disc_hour']} teleports inside or within {cfg_rank['teleport_margin_m']:.0f} m)")
