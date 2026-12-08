"""Search for the congested cell: every disc of 700 m radius on a 350 m grid over BeST, per hour.

Inputs (all made from the baseline day, runs/best-baseline-day):
  runs/derived/baseline-edge-tables.npz        tools/edge_tables.py on edgedata-900s.xml
  runs/derived/baseline-routes-traffic.npz     tools/route_pass.py on vehroute.xml.gz
  runs/derived/baseline-routes-ways-out.npz    the same
  runs/derived/baseline-teleports.npz          tools/teleport_table.py on the run's log
  scenarios/osm-berlin-street-names/highway-way-tags.tsv   tools/osm_extract.py (names by OSM way id)
Output: 2026-12-06-check-disc-search-output.txt and runs/derived/disc-search.npz / shortlist.json

Run:  .venv-sumo-<version>/bin/python -I reports/2026-12-06-check-disc-search.py [edge-tables] [routes-prefix]
"""
import csv
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from cell_trial_common import Net, Tee, config, derived, path, way_id  # noqa: E402
from disc_grid import Grid  # noqa: E402
import edge_tables  # noqa: E402

out = Tee(__file__)
cfg = config()
net, grid = Net(), Grid()
edge_file = sys.argv[1] if len(sys.argv) > 1 else derived("baseline-edge-tables.npz")
route_prefix = sys.argv[2] if len(sys.argv) > 2 else derived("baseline-routes")

# ----------------------------------------------------------------- 1. edge output per disc and hour
intervals, ed = edge_tables.load(edge_file)
n_int = len(intervals)
hours = sorted(set(int(b // 3600) for b, e in intervals))
hour_of = np.array([int(b // 3600) for b, e in intervals])
complete = [h for h in hours if (hour_of == h).sum() == 3600 // cfg["baseline"]["edge_period_s"]]
out("edge intervals read:", n_int, "| complete hours:", complete[0] if complete else None, "to",
    complete[-1] if complete else None)


def per_hour(a):
    return np.stack([a[:, hour_of == h].sum(axis=1) for h in range(24)], axis=1).astype(np.float64)


F, B = grid.share(), grid.midpoint()
sampled = per_hour(ed["sampledSeconds"])
veh_s = F @ sampled                                   # vehicle seconds inside the disc
loss_s = F @ per_hour(ed["timeLoss"])
wait_s = F @ per_hour(ed["waitingTime"])
dist_m = F @ per_hour(ed["distance"])
limit_m = F @ (sampled * net.speed[:, None])          # distance the same vehicle seconds give at the limit
departed = B @ per_hour(ed["departed"])
arrived = B @ per_hour(ed["arrived"])
with np.errstate(divide="ignore", invalid="ignore"):
    speed_ratio = np.where(limit_m > 0, dist_m / limit_m, np.nan)
    loss_share = np.where(veh_s > 0, loss_s / veh_s, np.nan)
    wait_share = np.where(veh_s > 0, wait_s / veh_s, np.nan)
    loss_s_per_km = np.where(dist_m > 0, loss_s / (dist_m / 1000), np.nan)

tp = np.load(derived("baseline-teleports.npz"))
teleports = B @ tp["counts"].astype(np.float64)        # teleports that start on an edge inside the disc, per hour
MARGIN = cfg["ranking"]["teleport_margin_m"]           # and up to this far beyond the disc's edge
tel_edges = np.flatnonzero(tp["counts"].sum(axis=1) > 0)
tel_mid = net.midpoints()[tel_edges]
near = np.hypot(grid.centres[:, None, 0] - tel_mid[None, :, 0], grid.centres[:, None, 1] - tel_mid[None, :, 1]) <= grid.radius + MARGIN
teleports_near = near.astype(np.float64) @ tp["counts"][tel_edges].astype(np.float64)

# ----------------------------------------------------------------- 2. routes per disc and hour
tr = np.load(route_prefix + "-traffic.npz")
vs, passages, start = tr["veh_seconds"], tr["passages"], tr["start"]
with np.errstate(divide="ignore", invalid="ignore"):
    through_share_time = np.where(vs.sum(axis=2) > 0, vs[:, :, 3] / vs.sum(axis=2), np.nan)
    through_share_pass = np.where(passages.sum(axis=2) > 0, passages[:, :, 3] / passages.sum(axis=2), np.nan)
    n_left, egress_s, ff_s, egress_m, n_stay = start
    mean_egress = np.where(n_left > 0, egress_s / n_left, np.nan)
    mean_ff = np.where(n_left > 0, ff_s / n_left, np.nan)
    lost_to_edge = mean_egress - mean_ff               # seconds lost between departure and the disc's edge
    egress_ratio = np.where(ff_s > 0, egress_s / ff_s, np.nan)

wo = np.load(route_prefix + "-ways-out.npz")
wk, wsum = wo["keys"], wo["sums"]                      # disc, hour, last edge inside, first edge outside

names = {}
with open(path("scenarios", "osm-berlin-street-names", "highway-way-tags.tsv"), encoding="utf-8") as f:
    for r in csv.DictReader(f, delimiter="\t"):
        names[int(r["way_id"])] = r["name"] or r["ref"]


def edge_name(i):
    w = way_id(net.ids[i])
    return names.get(w, "") if w is not None else ""


def road_label(last_e, next_e):
    return edge_name(next_e) or edge_name(last_e) or "(no name in OSM: %s)" % net.ids[next_e]


# effective number of ways out per disc and hour: 1 / sum of squared shares of the edge roads used
order = np.lexsort((wk[:, 1], wk[:, 0]))
wk, wsum = wk[order], wsum[order]
dh = wk[:, 0].astype(np.int64) * 24 + wk[:, 1]
bounds = np.flatnonzero(np.diff(dh)) + 1
starts = np.concatenate([[0], bounds]); ends = np.concatenate([bounds, [len(dh)]])
n_exit_edges = np.zeros((grid.n, 24)); eff_exit_edges = np.zeros((grid.n, 24))
group_slices = {}
for s, e in zip(starts, ends):
    d, h = int(wk[s, 0]), int(wk[s, 1])
    cnt = np.bincount(np.unique(wk[s:e, 3], return_inverse=True)[1], weights=wsum[s:e, 0])
    n_exit_edges[d, h] = len(cnt)
    p = cnt / cnt.sum()
    eff_exit_edges[d, h] = 1.0 / (p ** 2).sum()
    group_slices[(d, h)] = (s, e)

# ----------------------------------------------------------------- 3. city-wide picture
valid = grid.valid
H = np.array(complete, dtype=int)
out("")
out("discs on the grid:", grid.n, "| with at least", cfg["disc"]["min_road_km"], "km of car road inside:", int(valid.sum()))
city_ratio = dist_m[valid][:, H].sum(axis=0) / limit_m[valid][:, H].sum(axis=0)
tot_sampled = sampled[:, H].sum(axis=0)
city = (ed_dist := per_hour(ed["distance"]))[:, H].sum(axis=0) / (sampled * net.speed[:, None])[:, H].sum(axis=0)
city_loss = per_hour(ed["timeLoss"])[:, H].sum(axis=0) / tot_sampled
out("")
out("whole city per hour: vehicle hours | speed against the limit | share of vehicle time that is time lost")
for k, h in enumerate(H):
    out(f"  {h:02d}:00  {tot_sampled[k] / 3600:10.0f}  {city[k]:.3f}  {city_loss[k]:.3f}")
city_peak = int(H[np.argmax(tot_sampled)])
out("hour with most vehicle time in the city:", f"{city_peak:02d}:00")

# ----------------------------------------------------------------- 4. the ranking rule
# The quantity a task is scored on is the travel time from an origin inside to the disc's edge.
# So a disc-hour is ranked by the seconds a car that starts inside loses before it reaches the edge
# (time to the edge minus the time the same edges take at the speed limit), among disc-hours that have
#   - enough askers: at least MIN_STARTS car trips start inside and leave in that hour, and
#   - a choice: the trips leave over at least MIN_WAYS edge roads in effect (inverse sum of squared shares).
# Both floors are assumptions of this script, stated in the report; they are not levels of "a jam".
#   - no teleport: at most MAX_TELEPORTS vehicles are teleported in that hour from a road inside the disc or
#     up to MARGIN beyond its edge (the strip the cut scenario keeps around the cell). A teleport is SUMO
#     lifting a vehicle that stood for 120 s out of a blocked junction; the time such a disc-hour shows is
#     set by that timer, not by the roads.
# The floors are assumptions of this script, stated in the report; they are not levels of "a jam".
MIN_STARTS = cfg["ranking"]["min_starts_per_hour"]
MIN_WAYS = cfg["ranking"]["min_edge_roads_in_effect"]
MAX_TELEPORTS = cfg["ranking"]["max_teleports_in_disc_hour"]
base_floors = (n_left >= MIN_STARTS) & (eff_exit_edges >= MIN_WAYS) & valid[:, None]
base_floors[:, [h for h in range(24) if h not in complete]] = False
score_any_teleports = np.where(base_floors, lost_to_edge, np.nan)
score = np.where(base_floors & (teleports_near <= MAX_TELEPORTS), lost_to_edge, np.nan)
best_hour = np.nanargmax(np.where(np.isnan(score), -1, score), axis=1)
best = np.where(np.isnan(score).all(axis=1), np.nan, score[np.arange(grid.n), best_hour])
eligible = ~np.isnan(best)
out("")
out(f"ranking rule: seconds lost to the edge per car trip that starts inside, in the disc's worst hour;")
out(f"  floors (assumed): at least {MIN_STARTS} such trips in the hour, at least {MIN_WAYS} edge roads in effect,")
out(f"  at most {MAX_TELEPORTS} teleports in the hour from roads inside the disc or up to {MARGIN:.0f} m beyond its edge")
out("teleports counted on roads (all day):", int(tp["counts"].sum()), "| in junctions or on roads closed to cars, not placed:", int(tp["elsewhere"].sum()))
out("disc-hours that pass the first two floors:", int(base_floors.sum()), "| of these with 0 teleports: %d, 1 to 5: %d, 6 to 20: %d, more than 20: %d"
    % tuple(int((base_floors & (teleports_near >= a) & (teleports_near <= b)).sum()) for a, b in ((0, 0), (1, 5), (6, 20), (21, 1e9))))
out("disc-hours that pass all floors:", int((~np.isnan(score)).sum()), "| discs with at least one such hour:", int(eligible.sum()))
q = np.nanpercentile(score, [50, 90, 99, 100])
out("seconds lost to the edge over those disc-hours: median %.0f, 90th %.0f, 99th %.0f, max %.0f" % tuple(q))
allq = np.nanpercentile(np.where(valid[:, None] & (n_left >= MIN_STARTS), speed_ratio, np.nan)[:, H], [1, 10, 50])
out("speed against the limit over disc-hours with enough starts: 1st percentile %.2f, 10th %.2f, median %.2f" % tuple(allq))

ll = net.to_lonlat(grid.centres)


def describe(d, h):
    s, e = group_slices[(d, h)]
    roads = {}
    for k in range(s, e):
        lab = road_label(int(wk[k, 2]), int(wk[k, 3]))
        r = roads.setdefault(lab, [0.0, 0.0, 0.0])
        r[0] += wsum[k, 0]; r[1] += wsum[k, 1]; r[2] += wsum[k, 2]
    return sorted(roads.items(), key=lambda kv: -kv[1][0])


def line(rank, d):
    h = int(best_hour[d])
    return (f"{rank:3d} | {ll[d, 1]:.5f},{ll[d, 0]:.5f} | {h:02d}:00 | {int(n_left[d, h]):5d} | {mean_egress[d, h]:5.0f} |"
            f" {mean_ff[d, h]:4.0f} | {lost_to_edge[d, h]:5.0f} | {speed_ratio[d, h]:.2f} | {loss_share[d, h]:.2f} |"
            f" {wait_share[d, h]:.2f} | {through_share_time[d, h]:.2f} | {int(n_exit_edges[d, h]):3d} | {eff_exit_edges[d, h]:4.1f} | {grid.road_km[d]:4.1f} | {int(teleports[d, h]):3d} | {int(teleports_near[d, h]):3d}")


# shortlist: best first, later picks must not overlap an earlier pick (centres at least two radii apart)
ranked = [int(d) for d in np.argsort(-np.where(eligible, best, -1)) if eligible[d]]
picked = []
for d in ranked:
    if all(np.hypot(*(grid.centres[d] - grid.centres[p])) >= 2 * grid.radius for p in picked):
        picked.append(d)
    if len(picked) >= 12:
        break
out("")
out("top discs that do not overlap each other (rank, centre lat,lon, worst hour, car trips starting inside that leave,")
out(" mean s to the edge, the same at the limit, s lost to the edge, speed against the limit, time lost share,")
out(" waiting share, through share of vehicle time, edge roads used, in effect, road km inside, teleports in that hour inside, and inside or up to %.0f m beyond the edge)" % MARGIN)
for r, d in enumerate(picked, 1):
    out(line(r, d))

tq = np.nanpercentile(np.where(np.isnan(score), np.nan, through_share_time), [10, 50, 90])
out("through share of vehicle time over the disc-hours that pass all floors: 10th percentile %.2f, median %.2f, 90th %.2f" % tuple(tq))


def top_without_overlap(sc, n):
    bh = np.nanargmax(np.where(np.isnan(sc), -1, sc), axis=1)
    bv = np.where(np.isnan(sc).all(axis=1), np.nan, sc[np.arange(grid.n), bh])
    top = []
    for d in [int(d) for d in np.argsort(-np.where(np.isnan(bv), -1, bv)) if not np.isnan(bv[d])]:
        if all(np.hypot(*(grid.centres[d] - grid.centres[p])) >= 2 * grid.radius for p in top):
            top.append(d)
        if len(top) >= n:
            break
    return top, bh, bv


out("")
out("how the first six change with the teleport floor (teleports allowed in the hour, inside or near): centre at hour = s lost (teleports inside or near)")
for ceiling in (0, 2, 5, 20):
    sc = np.where(base_floors & (teleports_near <= ceiling), lost_to_edge, np.nan)
    top, bh, bv = top_without_overlap(sc, 6)
    out(f"  at most {ceiling:2d}: " + "; ".join(f"{ll[d, 1]:.4f},{ll[d, 0]:.4f} at {int(bh[d]):02d}:00 = {bv[d]:.0f} ({int(teleports_near[d, bh[d]])})" for d in top))

# the same rule without the teleport floor, to show what the floor removes
bh_any = np.nanargmax(np.where(np.isnan(score_any_teleports), -1, score_any_teleports), axis=1)
bv_any = np.where(np.isnan(score_any_teleports).all(axis=1), np.nan, score_any_teleports[np.arange(grid.n), bh_any])
picked_any = []
for d in [int(d) for d in np.argsort(-np.where(np.isnan(bv_any), -1, bv_any)) if not np.isnan(bv_any[d])]:
    if all(np.hypot(*(grid.centres[d] - grid.centres[p])) >= 2 * grid.radius for p in picked_any):
        picked_any.append(d)
    if len(picked_any) >= 12:
        break
out("")
out("the same without the teleport floor (not used for the shortlist): rank | centre | worst hour | trips | s lost to the edge | speed against the limit | teleports in that hour inside | inside or near")
for r, d in enumerate(picked_any, 1):
    h = int(bh_any[d])
    out(f"{r:3d} | {ll[d, 1]:.5f},{ll[d, 0]:.5f} | {h:02d}:00 | {int(n_left[d, h]):5d} | {lost_to_edge[d, h]:5.0f} | {speed_ratio[d, h]:.2f} | {int(teleports[d, h]):4d} | {int(teleports_near[d, h]):4d}")

shortlist = picked[:3]

# the same floors with other quantities to rank by: does the shortlist depend on the rule?
out("")
out("other rules, same floors: the five best discs that do not overlap, and the place of the three shortlisted discs under each rule")
floors = base_floors & (teleports_near <= MAX_TELEPORTS)
with np.errstate(invalid="ignore", divide="ignore"):
    rules = {
        "seconds lost to the edge (the rule proposed)": lost_to_edge,
        "time to the edge / the same at the limit": mean_egress / mean_ff,
        "share of all vehicle time in the disc that is time lost": loss_share,
        "share of all vehicle time in the disc that is waiting": wait_share,
        "seconds lost to the edge, only where through traffic is at most %.0f%% of vehicle time" % (100 * cfg["ranking"]["through_share_ceiling"]):
            np.where(through_share_time <= cfg["ranking"]["through_share_ceiling"], lost_to_edge, np.nan),
    }
for name, q in rules.items():
    sc = np.where(floors, q, np.nan)
    bh = np.nanargmax(np.where(np.isnan(sc), -np.inf, sc), axis=1)
    bv = sc[np.arange(grid.n), bh]
    order = [int(d) for d in np.argsort(-np.where(np.isnan(bv), -np.inf, bv)) if not np.isnan(bv[d])]
    top = []
    for d in order:
        if all(np.hypot(*(grid.centres[d] - grid.centres[p])) >= 2 * grid.radius for p in top):
            top.append(d)
        if len(top) >= 5:
            break
    place = []
    for d in shortlist:
        better = [e for e in order[:order.index(d)]] if d in order else None
        place.append("not ranked" if better is None else str(len(better) + 1))
    out(f"  {name}:")
    out("     best five: " + "; ".join(f"{ll[d, 1]:.4f},{ll[d, 0]:.4f} at {int(bh[d]):02d}:00 = {bv[d]:.2f}" for d in top))
    out(f"     the three shortlisted discs stand at place {', '.join(place)} of {len(order)} ranked discs (overlapping discs counted)")
out("")
for r, d in enumerate(shortlist, 1):
    h = int(best_hour[d])
    out(f"--- shortlisted disc {r}: centre {ll[d, 1]:.5f} N, {ll[d, 0]:.5f} E (net x,y {grid.centres[d, 0]:.0f},{grid.centres[d, 1]:.0f}), hour {h:02d}:00")
    out("   per hour: car trips starting inside (left / stayed) | s to edge | s lost to edge | speed/limit | lost share | waiting share | through share (time, passages) | vehicle hours | teleports inside | inside or near")
    for hh in H:
        out(f"   {hh:02d}:00 {int(n_left[d, hh]):5d} /{int(n_stay[d, hh]):4d} | {mean_egress[d, hh]:5.0f} | {lost_to_edge[d, hh]:5.0f} | {speed_ratio[d, hh]:.2f} |"
            f" {loss_share[d, hh]:.2f} | {wait_share[d, hh]:.2f} | {through_share_time[d, hh]:.2f}, {through_share_pass[d, hh]:.2f} | {veh_s[d, hh] / 3600:6.0f} | {int(teleports[d, hh]):3d} | {int(teleports_near[d, hh]):3d}")
    out("   edge roads used by car trips starting inside in the worst hour (name of the first edge outside): trips, mean s to edge, s lost")
    for lab, (n, eg, ffv) in describe(d, h):
        out(f"     {lab:45s} {int(n):5d}  {eg / n:5.0f}  {(eg - ffv) / n:5.0f}")

np.savez_compressed(derived("disc-search.npz"), best=best, best_hour=best_hour, score=score, speed_ratio=speed_ratio,
                    loss_share=loss_share, wait_share=wait_share, n_left=n_left, lost_to_edge=lost_to_edge,
                    mean_egress=mean_egress, mean_ff=mean_ff, through_share_time=through_share_time,
                    through_share_pass=through_share_pass, eff_exit_edges=eff_exit_edges, n_exit_edges=n_exit_edges,
                    veh_s=veh_s, departed=departed, arrived=arrived, loss_s_per_km=loss_s_per_km, teleports=teleports, teleports_near=teleports_near)
with open(derived("shortlist.json"), "w") as f:
    json.dump([{"rank": r, "disc": int(d), "x": float(grid.centres[d, 0]), "y": float(grid.centres[d, 1]),
                "lat": float(ll[d, 1]), "lon": float(ll[d, 0]), "hour": int(best_hour[d])}
               for r, d in enumerate(picked, 1)], f, indent=1)
