"""How many ways out a driver who starts inside a shortlisted disc really has, in the disc's worst hour.

Two readings of "a way out", both counted for every car trip of the baseline day that starts inside
and leaves, with travel times at the speed limit (so the count is about the road layout, not the jam):
  A. other routes to the same edge road: routes inside the disc from the trip's first edge to the edge
     on which it left, that share no edge with each other (first and last edge excepted);
     counted in full, and counted only if not more than 25% / 50% slower than the fastest one.
     Sharing no edge is strict (the first turns out of a side street are often forced), so a second
     count allows routes that share at most half of their length with each route already counted.
  B. other edge roads to the same place just outside: for the edge the trip reached 500 m beyond the
     disc, the named edge roads over which that edge can be reached, counted if the fastest way over that
     edge road is not more than 25% / 50% slower than the fastest way over the best edge road.
Inputs: runs/derived/shortlist-trips.json (tools/disc_trips.py), network tables, OSM names.
Run:    .venv-sumo-<version>/bin/python -I reports/2026-12-06-check-ways-out.py
"""
import csv
import heapq
import json
import os
import sys
from collections import Counter, defaultdict

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from cell_trial_common import Net, Tee, derived, path, way_id  # noqa: E402
from disc_grid import Grid  # noqa: E402

out = Tee(__file__)
net, grid = Net(), Grid()
data = json.load(open(sys.argv[1] if len(sys.argv) > 1 else derived("shortlist-trips.json")))
R, RHO = data["radius_m"], data["just_outside_m"]
ff = net.length / net.speed
names, kinds = {}, {}
with open(path("scenarios", "osm-berlin-street-names", "highway-way-tags.tsv"), encoding="utf-8") as f:
    for r in csv.DictReader(f, delimiter="\t"):
        names[int(r["way_id"])] = r["name"] or r["ref"]
        kinds[int(r["way_id"])] = r["highway"]


def name(i):
    w = way_id(net.ids[i])
    return names.get(w, "") or "(no name: %s)" % net.ids[i]


succ, pred = defaultdict(list), defaultdict(list)
for a, b in net.connections:
    succ[int(a)].append(int(b)); pred[int(b)].append(int(a))


def dijkstra(src, adj, allowed, cost_of_source=True):
    d = {src: ff[src] if cost_of_source else 0.0}
    prev = {}
    h = [(d[src], src)]
    while h:
        c, u = heapq.heappop(h)
        if c > d[u]:
            continue
        for v in adj[u]:
            if v not in allowed:
                continue
            nc = c + ff[v]
            if nc < d.get(v, np.inf):
                d[v] = nc; prev[v] = u
                heapq.heappush(h, (nc, v))
    return d, prev


def disjoint_routes(o, x, allowed, limit=6):
    """Fastest route, then the fastest that avoids every edge of the routes found so far, and so on."""
    if o == x:
        return [ff[o]]
    times, banned = [], set()
    for _ in range(limit):
        ok = allowed - banned
        d, prev = dijkstra(o, succ, ok | {o, x})
        if x not in d:
            break
        times.append(d[x])
        p = x
        while p != o:
            p = prev[p]
            if p != o:
                banned.add(p)
        if prev[x] == o:              # the direct link can be used once only
            break
    return times


def path_of(prev, o, x):
    p = [x]
    while p[-1] != o:
        p.append(prev[p[-1]])
    return p[::-1]


def half_shared_routes(o, x, allowed, rounds=10):
    """Routes found by making used edges twice as slow each round; a route is kept if it shares at most
    half of its length with every route kept before. Returns their times at the speed limit."""
    if o == x:
        return [ff[o]]
    ok = allowed | {o, x}
    pen = {}
    kept, times = [], []
    saved = {}
    for _ in range(rounds):
        for e, f in pen.items():
            saved.setdefault(e, ff[e]); ff[e] = saved[e] * f
        d, prev = dijkstra(o, succ, ok)
        for e in saved:
            ff[e] = saved[e]
        if x not in d:
            break
        p = path_of(prev, o, x)
        L = sum(net.length[e] for e in p)
        if all(sum(net.length[e] for e in p if e in q) <= 0.5 * L for q in kept):
            kept.append(set(p)); times.append(sum(ff[e] for e in p))
        for e in p:
            pen[e] = pen.get(e, 1.0) * 2.0
    return sorted(times)


def summarise(label, counts, weights):
    c, w = np.array(counts, dtype=float), np.array(weights, dtype=float)
    out(f"   {label}: mean {np.average(c, weights=w):.2f} | share of trips with 2 or more {np.average(c >= 2, weights=w):.2f}"
        f" | with 3 or more {np.average(c >= 3, weights=w):.2f}")


for disc in data["discs"]:
    s = disc["shortlist"]
    cx, cy, hour = s["x"], s["y"], s["hour"]
    dist = np.hypot(grid.mid[:, 0] - cx, grid.mid[:, 1] - cy)
    inside = set(np.flatnonzero(dist <= R).tolist())
    near = set(np.flatnonzero(dist <= R + RHO + 400).tolist())
    outside_near = near - inside
    trips = [t for t in disc["trips"] if hour * 3600 <= t[0] < (hour + 1) * 3600]
    left = [t for t in trips if t[2] is not None]
    out(f"=== disc rank {s['rank']} at {s['lat']:.5f} N {s['lon']:.5f} E, hour {hour:02d}:00")
    out(f"   car trips starting inside in that hour: {len(trips)}; of these {len(left)} leave the disc, {len(trips) - len(left)} end inside")
    # the edge roads: every link from an edge inside to an edge outside, grouped by the name outside
    crossings = [(a, b) for a in inside for b in succ[a] if b not in inside]
    roads = defaultdict(list)
    for a, b in crossings:
        roads[name(b)].append((a, b))
    used = Counter(name(t[3]) for t in left)
    out(f"   links that cross the disc's edge outwards: {len(crossings)}; named edge roads: {len(roads)}; used by those trips: {len(used)}")
    out("   edge roads by use (name, OSM road class of the first edge outside, outward links, trips): ")
    for nm, n in used.most_common():
        k = Counter(kinds.get(way_id(net.ids[b]), "?") for a, b in roads[nm]).most_common(1)[0][0]
        out(f"     {nm:42s} {k:14s} {len(roads[nm]):2d} {n:5d}")
    unused = sorted(set(roads) - set(used))
    out("   edge roads not used by them:", ", ".join(unused) if unused else "none")

    # A. other routes to the same edge road
    pairs = Counter((t[1], t[2]) for t in left)
    nA_all, nA_25, nA_50, wA = [], [], [], []
    for (o, x), w in pairs.items():
        times = disjoint_routes(o, x, inside)
        if not times:
            continue
        nA_all.append(len(times)); wA.append(w)
        nA_25.append(sum(t <= 1.25 * times[0] for t in times))
        nA_50.append(sum(t <= 1.50 * times[0] for t in times))
    out("   A. routes inside the disc to the same edge road that share no edge (limit-speed times), per trip:")
    summarise("all such routes        ", nA_all, wA)
    summarise("within 50% of the best ", nA_50, wA)
    summarise("within 25% of the best ", nA_25, wA)
    h_all, h_25, h_50, wH = [], [], [], []
    for (o, x), w in pairs.items():
        times = half_shared_routes(o, x, inside)
        if not times:
            continue
        h_all.append(len(times)); wH.append(w)
        h_25.append(sum(t <= 1.25 * times[0] for t in times))
        h_50.append(sum(t <= 1.50 * times[0] for t in times))
    out("   A, second count: routes to the same edge road that share at most half their length with each other, per trip:")
    summarise("all such routes        ", h_all, wH)
    summarise("within 50% of the best ", h_50, wH)
    summarise("within 25% of the best ", h_25, wH)

    # B. other edge roads to the same edge just outside
    far = [t for t in left if t[4] is not None]
    pairsB = Counter((t[1], t[4]) for t in far)
    by_target = defaultdict(list)
    for (o, r), w in pairsB.items():
        by_target[r].append((o, w))
    d_in_cache = {}
    nB_all, nB_25, nB_50, wB = [], [], [], []
    target_kind = Counter()
    for r, lst in by_target.items():
        d_out, _ = dijkstra(r, pred, outside_near | {r}, cost_of_source=False)     # time from an edge to r, outside only
        for o, w in lst:
            if o not in d_in_cache:
                d_in_cache[o] = dijkstra(o, succ, inside)[0]
            d_in = d_in_cache[o]
            best = {}
            for nm, links in roads.items():
                v = [d_in[a] + d_out[b] + ff[b] - ff[r] for a, b in links if a in d_in and b in d_out]
                if v:
                    best[nm] = min(v)
            if not best:
                continue
            t0 = min(best.values())
            nB_all.append(len(best)); wB.append(w)
            nB_25.append(sum(v <= 1.25 * t0 for v in best.values()))
            nB_50.append(sum(v <= 1.50 * t0 for v in best.values()))
            target_kind[kinds.get(way_id(net.ids[r]), "?")] += w
    out(f"   B. edge roads over which the edge {RHO:.0f} m beyond the disc can be reached without coming back in, per trip"
        f" ({len(far)} trips go that far):")
    summarise("all such edge roads    ", nB_all, wB)
    summarise("within 50% of the best ", nB_50, wB)
    summarise("within 25% of the best ", nB_25, wB)
    tot = sum(target_kind.values())
    out("   OSM road class of that edge just outside (share of trips): " +
        ", ".join(f"{k} {v / tot:.2f}" for k, v in target_kind.most_common(6)))
    out("")
