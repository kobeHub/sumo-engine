"""The cut scenario as a small model: its edges, which of them lie inside the cell, routing over
measured travel times, and the car trips that start inside (the askers).

Used by tools/cell_closed_loop.py and by the check scripts in reports/.
"""
import heapq
import json
import os
import re
import sys
import tomllib

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cell_trial_common import build_network_tables, path  # noqa: E402

ATTR = re.compile(r'(\w+)="([^"]*)"')
ROUTE = re.compile(r'<route edges="([^"]*)"(?: exitTimes="([^"]*)")?')


class CellModel:
    def __init__(self, scenario_toml):
        with open(scenario_toml, "rb") as f:
            self.scn = tomllib.load(f)
        self.dir = path(self.scn["paths"]["scenario"])
        npz, js = os.path.join(self.dir, "cell-net-tables.npz"), os.path.join(self.dir, "cell-net-tables.json")
        net_file = os.path.join(self.dir, "cell.net.xml")
        if not os.path.exists(npz) or os.path.getmtime(npz) < os.path.getmtime(net_file):
            build_network_tables(net_file, npz, js)
        z, meta = np.load(npz), json.load(open(js))
        self.ids, self.names, self.types = meta["edge_ids"], meta["edge_names"], meta["edge_types"]
        self.index = {e: i for i, e in enumerate(self.ids)}
        self.n = len(self.ids)
        self.length, self.speed, self.lanes = z["length"], z["speed"], z["lanes"]
        ptr, pts = z["shape_ptr"], z["shape_pts"]
        self.mid = np.zeros((self.n, 2))
        for i in range(self.n):
            s = pts[ptr[i]:ptr[i + 1]]
            d = np.hypot(*(s[1:] - s[:-1]).T)
            c = np.concatenate([[0], np.cumsum(d)])
            h = c[-1] / 2
            k = min(np.searchsorted(c, h, side="right") - 1, len(d) - 1)
            t = 0.0 if d[k] == 0 else (h - c[k]) / d[k]
            self.mid[i] = s[k] + t * (s[k + 1] - s[k])
        self.succ = [[] for _ in range(self.n)]
        for a, b in z["connections"]:
            self.succ[a].append(int(b))
        self.centre = np.array([self.scn["cell"]["centre_x"], self.scn["cell"]["centre_y"]])
        self.radius = self.scn["cell"]["radius_m"]
        self.dist = np.hypot(*(self.mid - self.centre).T)
        self.inside = self.dist <= self.radius             # same rule as the search: point at half length
        self.free_tt = self.length / self.speed

    # ------------------------------------------------------------------ routing
    def best_path(self, tt, source, target, allowed=None):
        """Fastest path over edges from `source` to `target` (both included in the cost)."""
        dist = {source: tt[source]}
        prev = {}
        heap = [(tt[source], source)]
        while heap:
            d, u = heapq.heappop(heap)
            if u == target:
                p = [u]
                while p[-1] != source:
                    p.append(prev[p[-1]])
                return d, p[::-1]
            if d > dist.get(u, np.inf):
                continue
            for v in self.succ[u]:
                if allowed is not None and not allowed[v]:
                    continue
                nd = d + tt[v]
                if nd < dist.get(v, np.inf):
                    dist[v] = nd
                    prev[v] = u
                    heapq.heappush(heap, (nd, v))
        return np.inf, None

    def travel_time_along(self, p, t0, tt_by_interval, t_begin, period):
        """Time a single car needs along path p when it starts at t0 and each edge takes the time
        measured in the interval in which the car enters it."""
        t = t0
        last = tt_by_interval.shape[1] - 1
        for e in p:
            k = min(max(int((t - t_begin) // period), 0), last)
            t += tt_by_interval[e, k]
        return t - t0

    def best_path_over_time(self, t0, tt_by_interval, t_begin, period, source, target, allowed=None):
        """Fastest path for a car that starts at t0, with travel times that change by interval."""
        last = tt_by_interval.shape[1] - 1

        def w(e, t):
            return tt_by_interval[e, min(max(int((t - t_begin) // period), 0), last)]

        arr = {source: t0 + w(source, t0)}
        prev = {}
        heap = [(arr[source], source)]
        while heap:
            t, u = heapq.heappop(heap)
            if u == target:
                p = [u]
                while p[-1] != source:
                    p.append(prev[p[-1]])
                return t - t0, p[::-1]
            if t > arr.get(u, np.inf):
                continue
            for v in self.succ[u]:
                if allowed is not None and not allowed[v]:
                    continue
                nt = t + w(v, t)
                if nt < arr.get(v, np.inf):
                    arr[v] = nt
                    prev[v] = u
                    heapq.heappush(heap, (nt, v))
        return np.inf, None

    # ------------------------------------------------------------------ trips
    def car_trips(self, route_file=None):
        """Car trips of the cut route file: id, departure time and edge indices."""
        route_file = route_file or os.path.join(self.dir, "cell.cars.rou.xml")
        trips, head = [], None
        with open(route_file, encoding="utf-8") as f:
            for line in f:
                if "<vehicle " in line:      # attributes in any order: cutRoutes.py of SUMO 1.22.0 writes them sorted by name
                    a = dict(ATTR.findall(line))
                    head = (a["id"], float(a["depart"]))
                    continue
                m = ROUTE.search(line)
                if m and head:
                    e = [self.index[x] for x in m.group(1).split() if x in self.index]
                    if e:
                        trips.append((head[0], head[1], e))
                    head = None
        return trips

    def way_out(self, edges, just_outside_m):
        """For a route that starts inside the cell: index of the last edge of the first stay inside
        (None if the car never leaves), and index of the first edge farther than radius + just_outside_m
        (the last edge of the route if it ends before that)."""
        if not self.inside[edges[0]]:
            return None, None
        k = 0
        while k + 1 < len(edges) and self.inside[edges[k + 1]]:
            k += 1
        if k + 1 >= len(edges):
            return None, None
        m = k + 1
        lim = self.radius + just_outside_m
        while m < len(edges) - 1 and self.dist[edges[m]] <= lim:
            m += 1
        return k, m

    def edge_label(self, i):
        return self.names[i] or "(no name: %s)" % self.ids[i]


# ---------------------------------------------------------------------- closure
def closure_candidates(m, trips, t0, t1, margin_m=150.0, top=8):
    """Edges well inside the cell, by the car trips of [t0, t1) that pass them. For each: how many of
    those trips could go round the closed edge without leaving the cell, and what it costs at the limit."""
    passing = {}
    for vid, dep, e in trips:
        if not (t0 - 900 <= dep < t1):
            continue
        for j, x in enumerate(e):
            if m.inside[x] and m.dist[x] <= m.radius - margin_m:
                passing.setdefault(x, []).append((e, j))
    rows = []
    for x, lst in sorted(passing.items(), key=lambda kv: -len(kv[1]))[:top * 3]:
        allowed = m.inside.copy()
        allowed[x] = False
        ok, extra, ends_here = 0, [], 0
        for e, j in lst[:400]:
            a = j
            while a > 0 and m.inside[e[a - 1]]:
                a -= 1
            b = j
            while b + 1 < len(e) and m.inside[e[b + 1]]:
                b += 1
            if a == j or b == j:               # the trip starts or ends its stay in the cell on this edge
                ends_here += 1
                continue
            cost, p = m.best_path(m.free_tt, e[a], e[b], allowed=allowed)
            if p is not None:
                ok += 1
                extra.append(cost - float(sum(m.free_tt[k] for k in e[a:b + 1])))
        n = min(len(lst), 400)
        rows.append({"edge": m.ids[x], "name": m.edge_label(x), "from_centre_m": float(m.dist[x]), "trips": len(lst),
                     "checked": n, "starts_or_ends_on_it": ends_here, "with_detour_inside": ok,
                     "share_with_detour": ok / max(n - ends_here, 1),
                     "extra_s_median": float(np.median(extra)) if extra else None,
                     "extra_s_90th": float(np.percentile(extra, 90)) if extra else None})
    return rows[:top * 3]


def write_closure(m):
    """cell.closure.add.xml from [closure] of the scenario file: the edge is closed to every vehicle
    class in the interval; a vehicle whose route holds it gets a new route when it enters any other edge."""
    c = m.scn.get("closure")
    if not c or not c.get("edge"):
        return None
    out = os.path.join(m.dir, "cell.closure.add.xml")
    others = " ".join(e for e in m.ids if e != c["edge"])
    with open(out, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<!-- written by tools/cell_model.py from [closure] of the scenario file -->\n<additional>\n'
                '    <rerouter id="closure" edges="%s" probability="1">\n'
                '        <interval begin="%s" end="%s">\n            <closingReroute id="%s" disallow="all"/>\n        </interval>\n'
                '    </rerouter>\n</additional>\n' % (others, c["begin_s"], c["end_s"], c["edge"]))
    return out
