"""The same BeST day, as shipped, on SUMO 1.22.0 (the release the BeST README names), 1.28.0 (the pinned
engine, D8) and 1.29.0 (the release in requirements.txt of the existing engine of this folder).

Inputs: runs/best-baseline-day-sumo-1.22.0/, runs/best-baseline-day/, runs/best-baseline-day-sumo-1.29.0/
        (statistics.xml, stdout.txt, edgedata-900s.xml), runs/derived*/baseline-teleports.npz,
        runs/derived/shortlist.json and runs/derived-sumo-1.22.0/shortlist.json
Speed against the limit is taken from the 'speed' field of the edge output in all three versions
(sum of speed x vehicle seconds over sum of limit x vehicle seconds), because 1.22.0 does not write 'distance'.
Run:    .venv-sumo-<version>/bin/python -I reports/2026-12-07-check-full-day-on-three-sumo-versions.py
"""
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from cell_trial_common import Net, Tee, path  # noqa: E402
from disc_grid import Grid  # noqa: E402
import edge_tables  # noqa: E402

out = Tee(__file__)
net, grid = Net(), Grid()
VERSIONS = ["1.22.0", "1.28.0", "1.29.0"]
RUNS = {"1.22.0": path("runs", "best-baseline-day-sumo-1.22.0"), "1.28.0": path("runs", "best-baseline-day"),
        "1.29.0": path("runs", "best-baseline-day-sumo-1.29.0")}
DERIVED = {"1.22.0": path("runs", "derived-sumo-1.22.0"), "1.28.0": path("runs", "derived"),
           "1.29.0": path("runs", "derived-sumo-1.29.0")}
README = {"teleports": 2332, "mean trip duration s": 817}   # scenarios/best-scenario/README.md, commit 962052b
TP = re.compile(r"Teleporting vehicle '[^']*'; .*?time=([0-9]+(?:\.[0-9]+)?)")
FIELDS = ["sampledSeconds", "timeLoss", "speed"]


def row(values, fmt="{}"):
    return " | ".join(fmt.format(v) for v in values)


def teleports_per_hour(run):
    c, done = np.zeros(24, dtype=int), "no exit line"
    with open(os.path.join(run, "stdout.txt"), errors="replace") as f:
        for line in f:
            m = TP.search(line)
            if m:
                c[min(int(float(m.group(1)) // 3600), 23)] += 1
            elif line.startswith("sumo exit="):
                done = line.strip()
    return c, done


def tables(version):
    cache = path("runs", "derived", f"version-comparison-{version}-edge-tables.npz")
    if os.path.exists(cache):
        z = np.load(cache)
        iv, data = z["intervals"], z["data"]
    else:
        iv, data = edge_tables.read_edge_data(os.path.join(RUNS[version], "edgedata-900s.xml"), net.index, net.n, FIELDS)
        np.savez_compressed(cache, intervals=iv, data=data)
    assert len(iv) == 96, (version, len(iv))
    return {name: data[k] for k, name in enumerate(FIELDS)}


def hourly(ed, weights=None):
    """Per hour: speed against the limit, share of vehicle time lost, vehicle hours; all edges or with edge weights."""
    res = []
    for h in range(24):
        s = ed["sampledSeconds"][:, 4 * h:4 * h + 4].sum(axis=1).astype(np.float64)
        d = (ed["speed"][:, 4 * h:4 * h + 4].astype(np.float64) * ed["sampledSeconds"][:, 4 * h:4 * h + 4]).sum(axis=1)
        l = ed["timeLoss"][:, 4 * h:4 * h + 4].sum(axis=1).astype(np.float64)
        if weights is not None:
            s, d, l = s * weights, d * weights, l * weights
        res.append((d.sum() / max((s * net.speed).sum(), 1e-9), l.sum() / max(s.sum(), 1e-9), s.sum() / 3600))
    return res


tel = {v: teleports_per_hour(RUNS[v]) for v in VERSIONS}
ed = {v: tables(v) for v in VERSIONS}
city = {v: hourly(ed[v]) for v in VERSIONS}

out("the whole day: SUMO " + " | ".join(VERSIONS) + " || BeST README")
out("  end of the run:", row(tel[v][1] for v in VERSIONS))
st = {v: ET.parse(os.path.join(RUNS[v], "statistics.xml")).getroot() for v in VERSIONS}
out("  teleports (statistics.xml):", row(st[v].find("teleports").get("total") for v in VERSIONS), "||", README["teleports"])
for kind, attr in (("jam", "jam"), ("yield", "yield"), ("wrong lane", "wrongLane")):
    out(f"    of these, {kind}:", row(st[v].find("teleports").get(attr) for v in VERSIONS))
out("  teleport warnings in stdout.txt, collisions included:", row(int(tel[v][0].sum()) for v in VERSIONS))
trip = {v: st[v].find("vehicleTripStatistics") for v in VERSIONS}
out("  all finished vehicles, mean duration s:", row(trip[v].get("duration") for v in VERSIONS), "||", README["mean trip duration s"])
out("  all finished vehicles, mean time loss s:", row(trip[v].get("timeLoss") for v in VERSIONS))
out("  all finished vehicles, mean waiting s:", row(trip[v].get("waitingTime") for v in VERSIONS))
out("  vehicles running at the end:", row(st[v].find("vehicles").get("running") for v in VERSIONS))
out("  wall-clock h:", row(f"{float(st[v].find('performance').get('clockDuration')) / 3600:.2f}" for v in VERSIONS),
    "(the 1.22.0 and 1.29.0 days shared the machine with other SUMO runs; not clean figures)")


def whole_day(e):
    sec = e["sampledSeconds"].astype(np.float64)
    return (e["speed"].astype(np.float64) * sec).sum() / (sec.sum(axis=1) * net.speed).sum(), e["timeLoss"].astype(np.float64).sum() / sec.sum()


wd = {v: whole_day(ed[v]) for v in VERSIONS}
out("  speed against the limit, edges cars may use:", row((wd[v][0] for v in VERSIONS), "{:.3f}"))
out("  share of vehicle time lost, edges cars may use:", row((wd[v][1] for v in VERSIONS), "{:.3f}"))
out("")
out("whole city per hour: teleport warnings 1.22.0 | 1.28.0 | 1.29.0 || speed against the limit 1.22.0 | 1.28.0 | 1.29.0")
for h in range(24):
    out(f"  {h:02d}:00  " + row((int(tel[v][0][h]) for v in VERSIONS), "{:6d}") + " || " + row((city[v][h][0] for v in VERSIONS), "{:.3f}"))
for name, lo, hi in (("00:00 to 16:00", 0, 16), ("16:00 to 18:00", 16, 18), ("18:00 to 23:00", 18, 23), ("23:00 to 24:00", 23, 24)):
    out(f"  {name}: teleport warnings " + row(int(tel[v][0][lo:hi].sum()) for v in VERSIONS))

out("")
out("where the teleports are (edges cars may use; runs/derived*/baseline-teleports.npz)")
tp = {v: np.load(os.path.join(DERIVED[v], "baseline-teleports.npz"))["counts"] for v in VERSIONS}
mid = net.midpoints()
for v in VERSIONS:
    c = tp[v].sum(axis=1).astype(np.float64)
    top = np.argsort(-c)[:5]
    out(f"  {v}: on edges cars may use {int(c.sum())}; edges with at least one {int((c > 0).sum())};"
        f" centre of the teleports x {np.average(mid[:, 0], weights=c):.0f} m, y {np.average(mid[:, 1], weights=c):.0f} m (network coordinates);"
        f" five edges with most: " + "; ".join(f"{net.names[i] or net.ids[i]} {int(c[i])}" for i in top))
for a, b in (("1.28.0", "1.29.0"), ("1.22.0", "1.28.0"), ("1.22.0", "1.29.0")):
    x, y = tp[a].sum(axis=1).astype(np.float64), tp[b].sum(axis=1).astype(np.float64)
    out(f"  {a} and {b}: correlation of teleports per edge {np.corrcoef(x, y)[0, 1]:.3f};"
        f" share of the {b} teleports on edges that also have one on {a}: {y[x > 0].sum() / y.sum():.3f}")

out("")
out("the shortlisted discs in the three versions, all vehicle time inside the disc, at the hour the disc was ranked:")
out("  speed against the limit 1.22.0 | 1.28.0 | 1.29.0 || share of vehicle time lost 1.22.0 | 1.28.0 | 1.29.0 || vehicle hours 1.22.0 | 1.28.0 | 1.29.0")
F = grid.share().tocsr()
for label, folder in (("shortlist of the 1.28.0 search", "derived"), ("shortlist of the 1.22.0 search", "derived-sumo-1.22.0")):
    out(" ", label)
    for s in json.load(open(path("runs", folder, "shortlist.json")))[:3]:
        w = np.asarray(F[s["disc"]].todense()).ravel()
        hv = {v: hourly(ed[v], w)[s["hour"]] for v in VERSIONS}
        out(f"    place {s['rank']}, {s['lat']:.5f} N {s['lon']:.5f} E, {s['hour']:02d}:00: " + row((hv[v][0] for v in VERSIONS), "{:.3f}")
            + " || " + row((hv[v][1] for v in VERSIONS), "{:.3f}") + " || " + row((hv[v][2] for v in VERSIONS), "{:.0f}"))
