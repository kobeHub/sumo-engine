"""The grid of candidate discs over the BeST network.

A disc has the radius of configs/congested-cell-trial.toml ([disc] radius_m); centres lie on a
square grid of step grid_step_m. Two kinds of membership are used everywhere:
  share    F[disc, edge] = share of the edge's length inside the disc (for vehicle time, time lost, ...)
  midpoint B[disc, edge] = 1 when the point at half the edge's length is inside (for counting trips)
Usage:  python -I tools/disc_grid.py      (writes runs/derived/disc-grid.npz)
"""
import os
import sys

import numpy as np
from scipy import sparse
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cell_trial_common import Net, config, derived  # noqa: E402


def build():
    cfg = config()["disc"]
    R, step, sstep = cfg["radius_m"], cfg["grid_step_m"], cfg["sample_step_m"]
    net = Net()
    P, E, W = net.samples(sstep)
    x0, y0 = np.floor(P.min(axis=0) / step) * step
    nx = int(np.ceil((P[:, 0].max() - x0) / step)) + 1
    ny = int(np.ceil((P[:, 1].max() - y0) / step)) + 1
    gx, gy = np.meshgrid(x0 + step * np.arange(nx), y0 + step * np.arange(ny))
    centres = np.column_stack([gx.ravel(), gy.ravel()])            # disc id = iy * nx + ix
    tree = cKDTree(P)
    hits = tree.query_ball_point(centres, R)
    rows = np.repeat(np.arange(len(centres)), [len(h) for h in hits])
    cols = np.concatenate([np.asarray(h, dtype=np.int64) for h in hits]) if len(rows) else np.zeros(0, int)
    F = sparse.csr_matrix((W[cols], (rows, E[cols])), shape=(len(centres), net.n))
    F.sum_duplicates()
    mid = net.midpoints()
    mt = cKDTree(mid)
    mh = mt.query_ball_point(centres, R)
    mrows = np.repeat(np.arange(len(centres)), [len(h) for h in mh])
    mcols = np.concatenate([np.asarray(h, dtype=np.int64) for h in mh])
    B = sparse.csr_matrix((np.ones(len(mcols), dtype=np.float32), (mrows, mcols)), shape=(len(centres), net.n))
    road_km = F @ net.length / 1000.0
    valid = road_km >= cfg["min_road_km"]
    np.savez_compressed(derived("disc-grid.npz"), centres=centres, x0=x0, y0=y0, nx=nx, ny=ny, step=step,
                        radius=R, road_km=road_km, valid=valid, mid=mid)
    sparse.save_npz(derived("disc-share-matrix.npz"), F)
    sparse.save_npz(derived("disc-midpoint-matrix.npz"), B)
    return centres, valid, road_km


class Grid:
    def __init__(self):
        z = np.load(derived("disc-grid.npz"))
        self.centres, self.valid, self.road_km, self.mid = z["centres"], z["valid"], z["road_km"], z["mid"]
        self.x0, self.y0, self.nx, self.ny = float(z["x0"]), float(z["y0"]), int(z["nx"]), int(z["ny"])
        self.step, self.radius = float(z["step"]), float(z["radius"])
        self.n = len(self.centres)

    def share(self):
        return sparse.load_npz(derived("disc-share-matrix.npz"))

    def midpoint(self):
        return sparse.load_npz(derived("disc-midpoint-matrix.npz"))

    def offsets(self):
        """Grid offsets (dx, dy) that can reach a point from the grid cell it falls in."""
        k = int(np.ceil(self.radius / self.step))
        return [(dx, dy) for dx in range(-k, k + 2) for dy in range(-k, k + 2)]

    def discs_of_points(self, pts):
        """Yield (point index, disc id) for every valid disc that contains the point, offset by offset."""
        ix = np.floor((pts[:, 0] - self.x0) / self.step).astype(np.int64)
        iy = np.floor((pts[:, 1] - self.y0) / self.step).astype(np.int64)
        r2 = self.radius ** 2
        for dx, dy in self.offsets():
            jx, jy = ix + dx, iy + dy
            ok = (jx >= 0) & (jx < self.nx) & (jy >= 0) & (jy < self.ny)
            d = np.where(ok, jy * self.nx + jx, 0)
            c = self.centres[d]
            ok &= ((pts[:, 0] - c[:, 0]) ** 2 + (pts[:, 1] - c[:, 1]) ** 2 <= r2) & self.valid[d]
            yield ok, d


if __name__ == "__main__":
    centres, valid, road_km = build()
    print("grid discs:", len(centres), "with enough road:", int(valid.sum()),
          "median road km of those:", round(float(np.median(road_km[valid])), 1))
