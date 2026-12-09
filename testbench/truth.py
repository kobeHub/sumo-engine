"""The true state, read from SUMO each second, and the history the scoring program needs.

Held only by the test bench. Our system sees none of it except what an observation hands over.
Per second: mean speed, vehicles and halting vehicles of every car road piece (847), the jam length of
every lane-area detector (344, on every car lane inside the cell), and road piece, route index and speed of
every vehicle. A history long enough for the reference "true state a set age before delivery" is kept.
"""
import numpy as np


class Truth:
    def __init__(self, traci, tc, cmap, history_s, window_s, min_speed_mps):
        self.traci, self.tc, self.m = traci, tc, cmap
        self.ids = cmap.ids
        self.idx = {e: i for i, e in enumerate(self.ids)}
        self.limit = np.array([cmap.speed[e] for e in self.ids])
        self.length = np.array([cmap.length[e] for e in self.ids])
        self.dets = [d["id"] for d in cmap.detectors]
        self.det_idx = {d: i for i, d in enumerate(self.dets)}
        self.window = int(window_s)
        self.min_speed = min_speed_mps
        self.H = int(history_s) + self.window + 2
        self.t_ring = np.full(self.H, -1, dtype=np.int64)
        self.speed_ring = np.zeros((self.H, len(self.ids)))
        self.jam_ring = np.zeros((self.H, len(self.dets)))
        self.pos = -1
        self.speed = np.zeros(len(self.ids))
        self.count = np.zeros(len(self.ids), dtype=np.int64)
        self.halting = np.zeros(len(self.ids), dtype=np.int64)
        self.jam = np.zeros(len(self.dets))
        self.det_vals = {}
        self.veh = {}
        for e in self.ids:
            traci.edge.subscribe(e, [tc.LAST_STEP_MEAN_SPEED, tc.LAST_STEP_VEHICLE_NUMBER, tc.LAST_STEP_VEHICLE_HALTING_NUMBER])
        for d in self.dets:
            traci.lanearea.subscribe(d, [tc.JAM_LENGTH_METERS, tc.LAST_STEP_VEHICLE_NUMBER, tc.LAST_STEP_MEAN_SPEED,
                                         tc.LAST_STEP_VEHICLE_HALTING_NUMBER, tc.LAST_STEP_OCCUPANCY])

    def update(self, t):
        traci, tc = self.traci, self.tc
        for v in traci.simulation.getDepartedIDList():
            traci.vehicle.subscribe(v, [tc.VAR_ROAD_ID, tc.VAR_ROUTE_INDEX, tc.VAR_SPEED])
        res = traci.edge.getAllSubscriptionResults()
        for i, e in enumerate(self.ids):
            r = res[e]
            self.speed[i] = r[tc.LAST_STEP_MEAN_SPEED]
            self.count[i] = r[tc.LAST_STEP_VEHICLE_NUMBER]
            self.halting[i] = r[tc.LAST_STEP_VEHICLE_HALTING_NUMBER]
        dres = traci.lanearea.getAllSubscriptionResults()
        self.det_vals = dres
        for i, d in enumerate(self.dets):
            self.jam[i] = dres[d][tc.JAM_LENGTH_METERS]
        self.veh = traci.vehicle.getAllSubscriptionResults()
        self.pos = (self.pos + 1) % self.H
        self.t_ring[self.pos] = t
        self.speed_ring[self.pos] = self.speed
        self.jam_ring[self.pos] = self.jam
        self.t = t

    # per-vehicle -------------------------------------------------------------------------------
    def road(self, v):
        r = self.veh.get(v)
        return None if r is None else r[self.tc.VAR_ROAD_ID]

    def route_index(self, v):
        r = self.veh.get(v)
        return None if r is None else r[self.tc.VAR_ROUTE_INDEX]

    def current_piece(self, v, route):
        """The car's road piece by the rule of prompt dataset version 1: on a junction, the car counts as on the
        piece it enters next. Returns (piece, index in route) or (None, None) when not in the network."""
        rd, k = self.road(v), self.route_index(v)
        if rd is None or rd == "":
            return None, None
        if rd.startswith(":"):
            k = k + 1
        if k is None or k >= len(route):
            return None, None
        return route[k], k

    # state at a time ---------------------------------------------------------------------------
    def _rows(self, t, n):
        """Ring rows of the n seconds ending at t (fewer at the start of the run)."""
        rows = [((self.pos - (self.t - s)) % self.H) for s in range(t - n + 1, t + 1)
                if 0 <= self.t - s < self.H and self.t_ring[(self.pos - (self.t - s)) % self.H] == s]
        return rows

    def mean_speed(self, t):
        """Per road piece, the mean over the window ending at t of the per-second mean speed (SUMO gives the speed
        limit for a piece with no vehicle); the engine trial's 'step-mean'."""
        rows = self._rows(t, self.window)
        if not rows:
            raise ValueError(f"no history for {t}")
        return self.speed_ring[rows].mean(axis=0)

    def travel_times(self, t):
        v = np.maximum(self.mean_speed(t), self.min_speed)
        return dict(zip(self.ids, (self.length / v).tolist()))

    def jams(self, t):
        rows = self._rows(t, 1)
        if not rows:
            raise ValueError(f"no history for {t}")
        return dict(zip(self.dets, self.jam_ring[rows[0]].tolist()))

    def has(self, t):
        return bool(self._rows(t, 1))
