"""One pass over the routes of a finished run (vehroute output with exit times), for every disc.

Usage:  python -I tools/route_pass.py <vehroute.xml[.gz]> <out-prefix>
Writes <out-prefix>-traffic.npz and <out-prefix>-ways-out.npz.

For each disc and hour of the day:
  vehicle seconds and passages, split by where the trip starts and ends:
     0 starts and ends inside, 1 starts inside and ends outside, 2 starts outside and ends inside,
     3 only passes through;
  for car trips that start inside: how many, the time from departure until the car is on the first
     edge outside the disc, the time the same edges take at the speed limit, and the distance;
  which edge the car left the disc on (last edge inside, first edge outside), with the same sums.
An edge counts as inside a disc when the point at half its length is inside. Buses are part of the
traffic, not of the trips that start inside.
"""
import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cell_trial_common import Net, open_maybe_gz  # noqa: E402
from disc_grid import Grid  # noqa: E402

VEH = re.compile(rb'<vehicle id="([^"]*)" type="([^"]*)" depart="([^"]*)"')
ROUTE = re.compile(rb'<route edges="([^"]*)"(?: exitTimes="([^"]*)")?')
CHUNK = 50000


def vehicles(xml_file, index):
    """Yield (is_bus, depart, edge indices, exit times) per vehicle with a complete route."""
    with open_maybe_gz(xml_file, "rb") as f:
        head = None
        lines = iter(f)
        while True:
            try:
                line = next(lines)
            except StopIteration:
                break
            except EOFError:          # a gz file that is still being written
                break
            m = VEH.search(line)
            if m:
                head = (m.group(2) == b"bus", float(m.group(3)))
                continue
            m = ROUTE.search(line)
            if m and head is not None and m.group(2):
                ids = m.group(1).decode().split()
                t = np.array(m.group(2).split(), dtype=np.float64)
                if len(t) == len(ids):
                    e = np.fromiter((index.get(i, -1) for i in ids), dtype=np.int64, count=len(ids))
                    yield head[0], head[1], e, t
                head = None


class Pass:
    def __init__(self):
        self.net, self.grid = Net(), Grid()
        g = self.grid
        self.veh_seconds = np.zeros(g.n * 24 * 4)
        self.passages = np.zeros(g.n * 24 * 4)
        self.start = np.zeros((5, g.n * 24))      # n left, egress s, free-flow s, distance m, n stayed inside
        self.exit_keys, self.exit_vals = [], []
        self.ff = self.net.length / self.net.speed
        self.n_veh = 0

    def chunk(self, items):
        g, net = self.grid, self.net
        n = len(items)
        lens = np.array([len(x[2]) for x in items])
        ptr = np.concatenate([[0], np.cumsum(lens)])
        edge = np.concatenate([x[2] for x in items])
        exit_t = np.concatenate([x[3] for x in items])
        depart = np.array([x[1] for x in items])
        bus = np.array([x[0] for x in items])
        trip = np.repeat(np.arange(n), lens)
        first = np.zeros(len(edge), dtype=bool); first[ptr[:-1]] = True
        enter_t = np.where(first, depart[trip], np.roll(exit_t, 1))
        dwell = exit_t - enter_t
        known = edge >= 0
        mid = g.mid[np.where(known, edge, 0)]
        prev_mid = np.roll(mid, 1, axis=0)
        prev_ok = ~first & np.roll(known, 1)
        o_edge, d_edge = edge[ptr[:-1]], edge[ptr[1:] - 1]
        o_mid, d_mid = g.mid[np.where(o_edge >= 0, o_edge, 0)][trip], g.mid[np.where(d_edge >= 0, d_edge, 0)][trip]
        hour = np.clip((enter_t // 3600).astype(np.int64), 0, 23)
        r2 = g.radius ** 2
        for ok, d in g.discs_of_points(mid):
            ok = ok & known
            if not ok.any():
                continue
            c = g.centres[d]
            o_in = ((o_mid - c) ** 2).sum(axis=1) <= r2
            d_in = ((d_mid - c) ** 2).sum(axis=1) <= r2
            cls = (~o_in).astype(np.int64) * 2 + (~d_in).astype(np.int64)
            key = (d * 24 + hour) * 4 + cls
            self.veh_seconds += np.bincount(key[ok], weights=dwell[ok], minlength=len(self.veh_seconds))
            entry = ok & ~(prev_ok & (((prev_mid - c) ** 2).sum(axis=1) <= r2))
            self.passages += np.bincount(key[entry], minlength=len(self.passages))
        # --- car trips that start inside: walk each (trip, disc) pair until the route leaves the disc
        cars = np.flatnonzero(~bus & (o_edge >= 0))
        cum_ff = np.cumsum(np.where(known, self.ff[np.where(known, edge, 0)], 0.0))
        cum_len = np.cumsum(np.where(known, net.length[np.where(known, edge, 0)], 0.0))
        o_pts = g.mid[o_edge[cars]]
        pt, pd = [], []
        for ok, d in g.discs_of_points(o_pts):
            pt.append(cars[ok]); pd.append(d[ok])
        pt, pd = np.concatenate(pt), np.concatenate(pd)
        j = np.ones(len(pt), dtype=np.int64)            # the first edge is inside by construction
        active = np.arange(len(pt))
        done_inside = np.zeros(len(pt), dtype=bool)
        while len(active):
            t, d = pt[active], pd[active]
            ended = j[active] >= lens[t]
            done_inside[active[ended]] = True
            active = active[~ended]
            if not len(active):
                break
            t, d = pt[active], pd[active]
            e = edge[ptr[t] + j[active]]
            inside = ((g.mid[np.where(e >= 0, e, 0)] - g.centres[d]) ** 2).sum(axis=1) <= r2
            j[active[inside]] += 1
            active = active[inside]
        h = np.clip((depart[pt] // 3600).astype(np.int64), 0, 23)
        key = pd * 24 + h
        left = ~done_inside
        last = ptr[pt] + j - 1                           # last visit inside the disc
        base_ff = np.where(ptr[pt] > 0, cum_ff[ptr[pt] - 1], 0.0)
        base_len = np.where(ptr[pt] > 0, cum_len[ptr[pt] - 1], 0.0)
        egress = exit_t[last] - depart[pt]
        ffs = cum_ff[last] - base_ff
        dist = cum_len[last] - base_len
        m = len(self.start[0])
        self.start[0] += np.bincount(key[left], minlength=m)
        self.start[1] += np.bincount(key[left], weights=egress[left], minlength=m)
        self.start[2] += np.bincount(key[left], weights=ffs[left], minlength=m)
        self.start[3] += np.bincount(key[left], weights=dist[left], minlength=m)
        self.start[4] += np.bincount(key[done_inside], minlength=m)
        li = np.flatnonzero(left)
        last_edge = edge[last[li]]
        next_edge = edge[np.minimum(last[li] + 1, len(edge) - 1)]
        self.exit_keys.append(np.column_stack([pd[li], h[li], last_edge, next_edge]).astype(np.int32))
        self.exit_vals.append(np.column_stack([np.ones(len(li)), egress[li], ffs[li]]).astype(np.float32))
        self.n_veh += n

    def run(self, xml_file):
        buf = []
        for item in vehicles(xml_file, self.net.index):
            buf.append(item)
            if len(buf) >= CHUNK:
                self.chunk(buf); buf = []
                print("vehicles read:", self.n_veh, flush=True)
        if buf:
            self.chunk(buf)

    def save(self, prefix):
        g = self.grid
        np.savez_compressed(prefix + "-traffic.npz",
                            veh_seconds=self.veh_seconds.reshape(g.n, 24, 4),
                            passages=self.passages.reshape(g.n, 24, 4),
                            start=self.start.reshape(5, g.n, 24), n_vehicles=self.n_veh)
        keys, vals = np.concatenate(self.exit_keys), np.concatenate(self.exit_vals)
        uk, inv = np.unique(keys, axis=0, return_inverse=True)
        inv = inv.ravel()
        agg = np.zeros((len(uk), 3))
        for k in range(3):
            agg[:, k] = np.bincount(inv, weights=vals[:, k], minlength=len(uk))
        np.savez_compressed(prefix + "-ways-out.npz", keys=uk, sums=agg)


if __name__ == "__main__":
    p = Pass()
    p.run(sys.argv[1])
    p.save(sys.argv[2])
    print("vehicles:", p.n_veh, "trips starting inside some disc, pairs that left:", int(p.start[0].sum()))
