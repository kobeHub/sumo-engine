"""Where could the MBS and the two SBSs of one cell stand, going by what is known of real sites?

For the cell of a scenario file this lists
  1. every base station site known around the cell: ESTIMATED sites from the two public copies of the
     OpenCelliD table (CC BY-SA 4.0; written by the estimated-sites check) and masts mapped in
     OpenStreetMap (true positions where mapped, list incomplete),
  2. where the askers of the peak start (an asker is a car trip that starts inside the cell in the peak
     hour and leaves it; its origin is the point at half length of its first road piece),
  3. for each site inside the cell as a possible MBS position: what a 700 m cell drawn around that site
     would hold, and how the disc of the search grid nearest to it stands in the search,
  4. the spots where most askers start within one SBS footprint, with their true distances to each
     possible MBS position,
  5. for each possible MBS position, the known sites nearest to the paper's two SBS distances.

Cell tower data from OpenCellID (https://opencellid.org), licensed under CC BY-SA 4.0
(https://creativecommons.org/licenses/by-sa/4.0/). No position from that table is a true site position.
Nothing is chosen here: the tables are the evidence for a choice by the researcher.
Run:  CELL_TRIAL_CONFIG=configs/congested-cell-trial-sumo-1.22.0.toml \
      .venv-sumo-1.22.0/bin/python -I reports/2026-12-08-check-site-placement-in-a-cell.py <scenario.toml>
"""
import csv
import math
import os
import sys
from collections import Counter

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from cell_trial_common import Net, Tee, config, derived, path  # noqa: E402
from cell_model import CellModel  # noqa: E402

m = CellModel(sys.argv[1])
scn, cfg = m.scn, config()
out = Tee(os.path.join(HERE, os.path.basename(__file__).replace(".py", scn["paths"].get("output_tag", "") + ".py")))
net = Net()
C, R = m.centre, m.radius
NEAR = 3 * R
PAPER = cfg["radio"]["sbs_distances_m"]
FOOT = cfg["radio"]["sbs_radius_m"]
pk0, pk1 = scn["window"]["peak_begin_s"], scn["window"]["peak_end_s"]
POINTS = ["north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"]


def where(p, q=C):
    """Distance and compass direction of p seen from q."""
    dx, dy = p[0] - q[0], p[1] - q[1]
    d = math.hypot(dx, dy)
    return d, POINTS[int(((math.degrees(math.atan2(dx, dy)) + 22.5) % 360) // 45)]


def latlon(p):
    lon, lat = net.to_lonlat(p)[0]
    return f"{lat:.5f} N {lon:.5f} E"


cl = net.to_lonlat(C)[0]
out("Cell tower data from OpenCellID (https://opencellid.org), licensed under CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/).")
out("Every 'estimated' position below is made from phone measurements and is not a surveyed position; in the test against the Luxembourg")
out("cadastre such estimates lay a median of about 500 m from the nearest true site of their operator (estimated-sites check).")
out(f"cell: {os.path.basename(m.dir)}, centre {cl[1]:.5f} N {cl[0]:.5f} E, radius {R:.0f} m, peak {pk0} to {pk1} s")

# ------------------------------------------------------------------ 1. the known sites
sites = []
for copy in ("2024", "2021"):
    f = path(cfg["estimated_sites"]["folder"], "extracts", f"estimated-sites-berlin-{copy}.tsv")
    rows = [r for r in csv.DictReader((l for l in open(f, encoding="utf-8") if not l.startswith("#")), delimiter="\t")]
    allxy = np.array([[float(r["x"]), float(r["y"])] for r in rows])
    ops = np.array([r["operator"] for r in rows])
    for i, r in enumerate(rows):
        d, side = where(allxy[i])
        if d > NEAR:
            continue
        same = np.hypot(*(allxy[ops == r["operator"]] - allxy[i]).T)
        same = np.sort(same)[1] if len(same) > 1 else float("nan")
        sites.append({"kind": "estimated", "name": f"{r['operator']}, estimated, copy of {copy}, {d:.0f} m {side} of the centre",
                      "xy": allxy[i], "d": d, "operator": r["operator"], "copy": copy,
                      "detail": f"from {r['lte_cells']} LTE cells and {r['measurements']} measurements; nearest other estimated site of that operator in this copy {same:.0f} m"})
masts = list(csv.DictReader(open(path("scenarios", "osm-berlin-street-names", "communication-masts.tsv"), encoding="utf-8"), delimiter="\t"))
mxy = net.from_lonlat(np.array([[float(r["lon"]), float(r["lat"])] for r in masts]))
for r, p in zip(masts, mxy):
    d, side = where(p)
    if d > NEAR:
        continue
    mobile = r["communication:mobile_phone"] == "yes" or r["communication:lte"] == "yes" or r["communication:5g"] == "yes"
    tags = ", ".join(x for x in ("tagged for mobile phone use" if mobile else "not tagged for mobile phone use",
                                 r["operator"] and "operator " + r["operator"], r["height"] and "height tag " + r["height"],
                                 r["name"] and "name " + r["name"]) if x)
    sites.append({"kind": "mapped", "name": f"mast mapped in OpenStreetMap ({r['osm_type']}/{r['id']}), {d:.0f} m {side} of the centre",
                  "xy": p, "d": d, "operator": r["operator"] or "not tagged", "copy": "OpenStreetMap", "detail": tags, "mobile": mobile})
sites.sort(key=lambda s: s["d"])

# ------------------------------------------------------------------ 2. the askers
trips = m.car_trips()
origin, first_road, first_len = [], [], []
starts_all = []                                   # every car trip of the peak that starts in the cut area
for vid, dep, edges in trips:
    if not (pk0 <= dep < pk1):
        continue
    starts_all.append(m.mid[edges[0]])
    k, mm = m.way_out(edges, scn["loop"]["just_outside_m"])
    if k is None:
        continue
    origin.append(m.mid[edges[0]])
    first_road.append(m.edge_label(edges[0]))
    first_len.append(float(m.length[edges[0]]))
origin, starts_all, first_len = np.array(origin), np.array(starts_all), np.array(first_len)
out("")
out(f"=== 1. Known sites within {NEAR:.0f} m of the centre ({len(sites)}), nearest first")
out("  site | position | askers of the peak that start within " + f"{FOOT:.0f} m, 200 m, 300 m | how it is known")
for s in sites:
    da = np.hypot(*(origin - s["xy"]).T)
    s["askers"] = [int((da <= r).sum()) for r in (FOOT, 200.0, 300.0)]
    out(f"  {s['name']} | {latlon(s['xy'])} | {s['askers'][0]}, {s['askers'][1]}, {s['askers'][2]} | {s['detail']}")
est = [s for s in sites if s["kind"] == "estimated"]
out("  estimated sites of one operator in the two copies, nearest pairs (is it the same site seen twice?):")
for s in (x for x in est if x["copy"] == "2024"):
    other = [x for x in est if x["copy"] == "2021" and x["operator"] == s["operator"]]
    if other:
        o = min(other, key=lambda x: math.hypot(*(x["xy"] - s["xy"])))
        out(f"    {s['name']} -> nearest in the copy of 2021: {math.hypot(*(o['xy'] - s['xy'])):.0f} m away ({o['d']:.0f} m from the centre)")
    else:
        out(f"    {s['name']} -> no site of that operator within {NEAR:.0f} m in the copy of 2021")
out("  the table does not mark small cells and has no band column; the mapped masts carry no band, sector or power tags")

out("")
out(f"=== 2. Where the {len(origin)} askers of the peak start")
da = np.hypot(*(origin - C).T)
out("  distance of the origin from the cell centre: " + ", ".join(f"up to {r} m {int((da <= r).sum())}" for r in (175, 350, 525, 700)))
out("  by the road of the first road piece: " + "; ".join(f"{k} {v}" for k, v in Counter(first_road).most_common(12)))
quad = Counter(where(p)[1] for p in origin)
out("  by direction from the centre: " + "; ".join(f"{k} {quad[k]}" for k in POINTS))

# ------------------------------------------------------------------ 3. possible MBS positions
z = np.load(derived("disc-search.npz"))
g = np.load(derived("disc-grid.npz"))
gc, best, bh = g["centres"], z["best"], z["best_hour"]
ranked = np.sort(best[~np.isnan(best)])[::-1]
hour = int(pk0 // 3600)
lengths = m.length
inside_len = lengths[m.inside].sum()
mbs_candidates = [s for s in sites if s["d"] <= R]      # a mapped mast not tagged for mobile phone use is listed too; its line in block 1 says so
out("")
out(f"=== 3. Each known site inside the cell as a possible MBS position: a {R:.0f} m cell drawn around the site")
out(f"  (for comparison, around the search centre: {int((np.hypot(*(starts_all - C).T) <= R).sum())} car trips start in the peak, {len(origin)} of them askers; {inside_len / 1000:.1f} km of car road)")
out("  site | distance from the askers of the present cell to the site: median, 90th percentile, farthest | car trips of the peak starting within 700 m of the site | askers of the present cell within 700 m of the site | car road of the present cell within 700 m of the site"
    f" | nearest disc of the search grid: offset, seconds lost to the edge at {hour:02d}:00, trips starting inside that leave, edge roads in effect, teleports inside or near, place in the search")
for s in mbs_candidates:
    p = s["xy"]
    n_start = int((np.hypot(*(starts_all - p).T) <= R).sum())
    n_ask = int((np.hypot(*(origin - p).T) <= R).sum())
    share = lengths[m.inside & (np.hypot(*(m.mid - p).T) <= R)].sum() / inside_len
    j = int(np.argmin(np.hypot(*(gc - p).T)))
    off = math.hypot(*(gc[j] - p))
    sc, tp = z["lost_to_edge"][j, hour], z["teleports_near"][j, hour]
    if np.isnan(best[j]):
        place = "not ranked in any hour (a floor of the rule is not met)"
    else:
        place = f"{int((ranked > best[j]).sum()) + 1} of {len(ranked)} ranked discs, by its worst hour {int(bh[j]):02d}:00 with {best[j]:.1f} s"
    far = np.hypot(*(origin - p).T)
    out(f"  {s['name']} | {np.median(far):.0f}, {np.percentile(far, 90):.0f}, {far.max():.0f} m | {n_start} | {n_ask} of {len(origin)} | {share:.2f} | {off:.0f} m, {sc:.1f} s, {int(z['n_left'][j, hour])}, {z['eff_exit_edges'][j, hour]:.1f}, {int(tp)}, {place}")
j = int(np.argmin(np.hypot(*(gc - C).T)))
out(f"  the search centre itself: {z['lost_to_edge'][j, hour]:.1f} s lost to the edge at {hour:02d}:00, {int(z['n_left'][j, hour])} trips, {z['eff_exit_edges'][j, hour]:.1f} edge roads in effect,"
    f" place {int((ranked > best[j]).sum()) + 1} of {len(ranked)}")
out("  (overlapping discs are counted in the places; the trip counts of the first column miss no trip, since the cut keeps the roads up to"
    f" {scn['cut']['buffer_m']:.0f} m beyond the cell)")

# ------------------------------------------------------------------ 4. where one SBS footprint would hold most askers
out("")
out("=== 4. Spots where most askers start within one SBS footprint (found from the origins; not known sites)")
uniq = np.unique(origin.round(1), axis=0)
for radius in (FOOT, 200.0):
    left = np.ones(len(origin), bool)
    out(f"  footprint radius {radius:.0f} m" + (" (assumed; configs, [radio] sbs_radius_m)" if radius == FOOT else " (a second value, to show how much the count depends on the assumed radius)")
        + ": spot | askers inside | roads they start on | longest road piece they start on (m) | distance from the cell centre | distance from each possible MBS position | nearest known site")
    for n in range(4):
        cnt = np.array([(left & (np.hypot(*(origin - u).T) <= radius)).sum() for u in uniq])
        u = uniq[int(np.argmax(cnt))]
        take = left & (np.hypot(*(origin - u).T) <= radius)
        if take.sum() == 0:
            break
        roads = Counter(r for r, t in zip(first_road, take) if t)
        d, side = where(u)
        to_mbs = "; ".join(f"{where(u, s['xy'])[0]:.0f} m ({s['operator']}, {s['copy']})" for s in mbs_candidates)
        ns = min(sites, key=lambda s: math.hypot(*(s["xy"] - u)))
        out(f"    {latlon(u)} | {int(take.sum())} | {', '.join(f'{k} {v}' for k, v in roads.most_common(3))} | {first_len[take].max():.0f} | {d:.0f} m {side} | {to_mbs}"
            f" | {math.hypot(*(ns['xy'] - u)):.0f} m to: {ns['name']}")
        left &= np.hypot(*(origin - u).T) > 2 * radius          # the next spot does not overlap this one
    out("    (an origin is the point at half length of the first road piece, so on a long piece the askers are in fact spread along it)")
    out(f"    askers inside none of these spots: {int(left.sum())} of {len(origin)} (counted beyond twice the radius of every spot)")

# ------------------------------------------------------------------ 5. known sites nearest to the paper's SBS distances
out("")
out(f"=== 5. For each possible MBS position: the known sites nearest to the paper's SBS distances of {PAPER[0]:.0f} m and {PAPER[1]:.0f} m")
for s in mbs_candidates:
    # an estimated site of the same operator in the other copy may be the same real site seen twice: left out
    others = [x for x in sites if x is not s and math.hypot(*(x["xy"] - s["xy"])) > cfg["estimated_sites"]["merge_distance_m"]
              and not (x["kind"] == "estimated" and s["kind"] == "estimated" and x["operator"] == s["operator"] and x["copy"] != s["copy"])]
    out(f"  MBS at: {s['name']}")
    used = None
    for want in PAPER:
        pool = [x for x in others if x is not used]
        if not pool:
            continue
        x = min(pool, key=lambda x: abs(math.hypot(*(x["xy"] - s["xy"])) - want))
        d = math.hypot(*(x["xy"] - s["xy"]))
        out(f"    nearest to {want:.0f} m: {x['name']} -> {d:.0f} m from this MBS ({d - want:+.0f} m against the paper), askers within {FOOT:.0f} m: {x['askers'][0]}")
        used = x
    same = sorted(math.hypot(*(x["xy"] - s["xy"])) for x in sites if x is not s and x["kind"] == "estimated" and x["operator"] == s["operator"] and x["copy"] == s["copy"])
    if s["kind"] == "estimated":
        out(f"    other estimated sites of {s['operator']} in the same copy within {NEAR:.0f} m of the centre, distance from this MBS: " + (", ".join(f"{d:.0f} m" for d in same) or "none"))
out("  (an estimated site of the MBS's own operator in the other copy is left out: it may be the same real site seen twice)")
out("  every such SBS candidate is another operator's or a neighbouring macro site, not a small cell: no open source read in this trial lists small cells for Berlin")
