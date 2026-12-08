"""Base station sites of Berlin ESTIMATED from the OpenCelliD cell table (CC BY-SA 4.0), two public copies.

Cell tower data from OpenCellID (https://opencellid.org), licensed under CC BY-SA 4.0
(https://creativecommons.org/licenses/by-sa/4.0/). Changes: rows cut to boxes, cells grouped into stations.

Nothing here is a true site position. The table holds one row per logical cell with an "Estimated cell
longitude/latitude" (OpenCelliD database format). This script
  1. groups LTE cells into stations: station number = cell number without its last 8 bits
     ("Macro eNB ID ... Equal to the 20 leftmost bits of the Cell Identity", ETSI TS 136 413 v18.4.0, 9.2.1.37);
     that operators use this 20-bit form is assumed,
  2. places a station at the mean of its cells' estimated positions, weighted by measurements,
  3. merges stations of one operator that fall closer than [estimated_sites] merge_distance_m into one site,
  4. tests the result against true positions: the Luxembourg antenna cadastre (per operator) and the mobile
     masts mapped in OpenStreetMap for Berlin; a placebo (every estimate moved 2 km east) shows what a
     list with no information would score,
  5. counts sites per operator in Berlin against "etwa 1000 Mobilfunkstandorte" per operator (Senate, 2022),
  6. gives spacing, distance from the roads to the nearest site, and per shortlisted disc the sites and
     candidate positions with their distances.
Run:  .venv-sumo-<version>/bin/python -I reports/2026-12-06-check-estimated-sites.py [shortlist.json] [number of discs]
"""
import csv
import datetime
import json
import math
import os
import sys

import numpy as np
from pyproj import Transformer
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from cell_trial_common import Net, Tee, config, derived, path  # noqa: E402

out = Tee(__file__)
cfg = config()
es = cfg["estimated_sites"]
R = cfg["disc"]["radius_m"]
MERGE = es["merge_distance_m"]
MIN_SAMPLES = es["min_samples_per_cell"]
RECENT_DAYS = 548            # 18 months: "Downloads include towers observed in the last 18 months" (OpenCelliD documentation)
PLACEBO_SHIFT_M = 2000.0
WELL_CELLS, WELL_MEASUREMENTS = 3, 100    # "well measured" sites, for one line of the test only
net = Net()
EXTRACTS = os.path.join(path(es["folder"]), "extracts")


def stamp(v):
    """Seconds since 1970 from either copy's time format."""
    return int(v) if v.isdigit() else int(datetime.datetime.strptime(v, "%Y-%m-%d %H:%M:%S").replace(tzinfo=datetime.timezone.utc).timestamp())


def day(t):
    return datetime.datetime.fromtimestamp(int(t), datetime.timezone.utc).strftime("%Y-%m-%d")


def load(box, copy):
    rows = list(csv.DictReader(open(os.path.join(EXTRACTS, f"{box}-{copy}.tsv"), encoding="utf-8"), delimiter="\t"))
    return {"radio": np.array([r["radio"] for r in rows]), "net": np.array([int(r["net"]) for r in rows]),
            "cell": np.array([int(r["cell"]) for r in rows]), "lon": np.array([float(r["lon"]) for r in rows]),
            "lat": np.array([float(r["lat"]) for r in rows]), "range": np.array([float(r["range"]) for r in rows]),
            "samples": np.array([int(r["samples"]) for r in rows]), "updated": np.array([stamp(r["updated"]) for r in rows])}


def in_rings(lon, lat, rings):
    """Even-odd test of points against a list of rings (lon, lat)."""
    inside = np.zeros(len(lon), bool)
    for ring in rings:
        p = np.array(ring)
        x0, y0, x1, y1 = p[:-1, 0], p[:-1, 1], p[1:, 0], p[1:, 1]
        for a in range(0, len(lon), 20000):
            px, py = lon[a:a + 20000, None], lat[a:a + 20000, None]
            cross = ((y0 > py) != (y1 > py)) & (px < (x1 - x0) * (py - y0) / np.where(y1 == y0, 1e-30, y1 - y0) + x0)
            inside[a:a + 20000] ^= (cross.sum(axis=1) % 2).astype(bool)
    return inside


def operator_of(nets, table):
    op = np.full(len(nets), "", dtype=object)
    for name, codes in table.items():
        op[np.isin(nets, codes)] = name
    return op


def stations(d, keep, xy, op):
    """LTE cells -> stations -> sites. Returns per site: operator, x, y, number of cells, measurements,
    and per station the spread of its cells around the station position."""
    k = keep & (d["radio"] == "LTE") & (op != "") & (d["samples"] >= MIN_SAMPLES)
    idx = np.flatnonzero(k)
    key = {}
    for i in idx:
        key.setdefault((op[i], int(d["cell"][i]) >> 8), []).append(i)
    st_op, st_xy, st_cells, st_samples, spread = [], [], [], [], []
    for (o, _), ii in key.items():
        w = d["samples"][ii].astype(float)
        c = (xy[ii] * w[:, None]).sum(axis=0) / w.sum()
        st_op.append(o)
        st_xy.append(c)
        st_cells.append(len(ii))
        st_samples.append(w.sum())
        if len(ii) >= 2:
            spread.extend(np.hypot(*(xy[ii] - c).T))
    st_op, st_xy = np.array(st_op, dtype=object), np.array(st_xy)
    st_cells, st_samples = np.array(st_cells), np.array(st_samples)
    sites = {}
    for o in sorted(set(st_op)):
        m = np.flatnonzero(st_op == o)
        parent = list(range(len(m)))

        def find(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a
        for a, b in cKDTree(st_xy[m]).query_pairs(MERGE):
            parent[find(a)] = find(b)
        groups = {}
        for a in range(len(m)):
            groups.setdefault(find(a), []).append(m[a])
        pos = []
        for g in groups.values():
            w = st_samples[g]
            pos.append(np.r_[(st_xy[g] * w[:, None]).sum(axis=0) / w.sum(), st_cells[g].sum(), w.sum(), len(g)])
        sites[o] = np.array(pos)
    return sites, {"stations": len(st_op), "cells": int(k.sum()), "cells_left_out_few_samples": int((keep & (d["radio"] == "LTE") & (op != "") & (d["samples"] < MIN_SAMPLES)).sum()),
                   "spread": np.array(spread)}


def pct(a, qs=(50, 75, 90)):
    return ", ".join(f"{np.percentile(a, q):.0f}" for q in qs) if len(a) else "-"


def nearest(a, b):
    """Distance from each point of a to the nearest point of b."""
    return cKDTree(b).query(a)[0]


def own_spacing(p):
    return cKDTree(p).query(p, k=2)[0][:, 1]


out("Cell tower data from OpenCellID (https://opencellid.org), licensed under CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/).")
out("Every site position below is an ESTIMATE made from phone measurements, not a surveyed position.")
out(f"Settings: cells with fewer than {MIN_SAMPLES} measurements left out (assumed); stations of one operator closer than {MERGE:.0f} m merged into one site (assumed).")

# ================================================================ Luxembourg: estimates against true positions
out("")
out("=== Test against true positions 1: Luxembourg antenna cadastre (true positions per operator, CC0)")
tr_lux = Transformer.from_crs("EPSG:4326", "EPSG:2169", always_xy=True)
true_sites = {}
for line in open(path("scenarios", "luxembourg-antenna-cadastre", "geolist-gsmcoordprovider.csv"), encoding="utf-8", errors="replace"):
    if ";" in line:
        pos, name = line.strip().split(";", 1)
        try:
            x, y = (float(v) for v in pos.split(","))
        except ValueError:
            continue
        true_sites.setdefault(name, []).append((x, y))
CADASTRE_NAME = {"POST Luxembourg": "POST", "Proximus Luxembourg (Tango)": "TANGO", "Orange Luxembourg": "ORANGE"}
out("  network codes per operator: ITU list of 2023-11-15; that the cadastre's 'TANGO S.A.' is the network of code 77 ('Proximus Luxembourg S.A.') is assumed")
out("  copy | operator | true sites | estimated sites | from each estimated site to the nearest true site of that operator: median, 75th, 90th percentile (m) |"
    " same after moving every estimate 2 km east (placebo) | true sites with an estimated site within 150 m | distance between neighbouring true sites, median (m)")
lux_err = {}
for copy in ("2024", "2021"):
    d = load("luxembourg", copy)
    xy = np.column_stack(tr_lux.transform(d["lon"], d["lat"]))
    recent = d["updated"] >= d["updated"].max() - RECENT_DAYS * 86400
    op = operator_of(d["net"], es["operators_luxembourg"])
    sites, info = stations(d, recent, xy, op)
    allerr, wellerr = [], []
    for o, short in CADASTRE_NAME.items():
        name = next((n for n in true_sites if n.upper().startswith(short)), None)
        if name is None or o not in sites:
            out(f"  {copy} | {o} | no match")
            continue
        t = np.array(sorted(set(true_sites[name])))
        e = sites[o]
        box = (t[:, 0].min() - 500, t[:, 0].max() + 500, t[:, 1].min() - 500, t[:, 1].max() + 500)
        e = e[(e[:, 0] >= box[0]) & (e[:, 0] <= box[1]) & (e[:, 1] >= box[2]) & (e[:, 1] <= box[3])]
        well = (e[:, 2] >= WELL_CELLS) & (e[:, 3] >= WELL_MEASUREMENTS)
        e = e[:, :2]
        err = nearest(e, t)
        wellerr.extend(err[well])
        placebo = nearest(e + [PLACEBO_SHIFT_M, 0], t)
        found = (nearest(t, e) <= 150).mean()
        allerr.extend(err)
        out(f"  {copy} | {o} | {len(t)} | {len(e)} | {pct(err)} | {pct(placebo)} | {found * 100:.0f}% | {np.median(own_spacing(t)):.0f}")
    lux_err[copy] = np.array(allerr)
    out(f"  {copy}, three operators together: estimated site to nearest true site of its operator: median {np.median(allerr):.0f} m,"
        f" within 100 m {np.mean(np.array(allerr) <= 100) * 100:.0f}%, within 300 m {np.mean(np.array(allerr) <= 300) * 100:.0f}%")
    out(f"  {copy}, only the {len(wellerr)} estimated sites made from at least {WELL_CELLS} cells and {WELL_MEASUREMENTS} measurements: median {np.median(wellerr):.0f} m,"
        f" within 100 m {np.mean(np.array(wellerr) <= 100) * 100:.0f}%, within 300 m {np.mean(np.array(wellerr) <= 300) * 100:.0f}%")
out("  reading: the nearest true site is not always the right one, so these distances are a lower bound on the position error")

# ================================================================ Berlin
boundary = json.load(open(path("scenarios", "osm-berlin-street-names", "berlin-boundary.json")))
rings = boundary["outer"] + boundary["inner"]
area = 0.0
for sign, group in ((1, boundary["outer"]), (-1, boundary["inner"])):
    for ring in group:
        p = net.from_lonlat(np.array(ring))
        area += sign * abs(np.sum(p[:-1, 0] * p[1:, 1] - p[1:, 0] * p[:-1, 1])) / 2
out("")
out(f"=== Berlin: outline from OpenStreetMap relation {boundary['osm_id']}, area {area / 1e6:.1f} km2 (statistics office: 891.12 km2)")

masts = list(csv.DictReader(open(path("scenarios", "osm-berlin-street-names", "communication-masts.tsv"), encoding="utf-8"), delimiter="\t"))
mast_xy = net.from_lonlat(np.array([[float(r["lon"]), float(r["lat"])] for r in masts]))
mast_mobile = np.array([r["communication:mobile_phone"] == "yes" or r["communication:lte"] == "yes" or r["communication:5g"] == "yes" for r in masts])
mast_in = in_rings(np.array([float(r["lon"]) for r in masts]), np.array([float(r["lat"]) for r in masts]), rings)

mid = net.midpoints()
road_w = net.length
road_city = in_rings(*net.to_lonlat(mid).T, rings)

berlin = {}
for copy in ("2024", "2021"):
    d = load("berlin", copy)
    xy = net.from_lonlat(np.column_stack([d["lon"], d["lat"]]))
    city = in_rings(d["lon"], d["lat"], rings)
    last = d["updated"].max()
    recent = d["updated"] >= last - RECENT_DAYS * 86400
    op = operator_of(d["net"], es["operators_germany"])
    out("")
    out(f"--- copy of {copy}: {len(d['cell'])} rows in the box, {int(city.sum())} inside the city outline; rows last updated between {day(d['updated'].min())} and {day(last)};"
        f" {int((city & recent).sum())} inside the city and updated in the 18 months before {day(last)}")
    out("  rows inside the city updated in those 18 months, by radio technology and operator (network codes: regulator's list of 2026-11-12)")
    ops = list(es["operators_germany"]) + [""]
    out("  technology | " + " | ".join(o or "other codes" for o in ops))
    for radio in sorted(set(d["radio"])):
        out(f"  {radio} | " + " | ".join(str(int((city & recent & (d['radio'] == radio) & (op == o)).sum())) for o in ops))
    out("  the table has no frequency band column: 3.5 GHz cells cannot be told from other 5G (NR) cells; NR rows are not grouped into sites here")
    sites, info = stations(d, city & recent, xy, op)
    out(f"  LTE: {info['cells']} cells with at least {MIN_SAMPLES} measurements ({info['cells_left_out_few_samples']} left out with fewer) in {info['stations']} stations;"
        f" a cell lies from its station's estimated position by median {np.median(info['spread']):.0f} m, 90th percentile {np.percentile(info['spread'], 90):.0f} m")
    out("  operator | LTE stations merged into estimated sites | the Senate's count (2022) | sites per km2 | distance to the nearest site of the same operator: 25th, median, 75th percentile (m)"
        " | road length (car network of the scenario, inside the city) by distance to the nearest site of that operator: median, 90th, 95th percentile (m); share beyond 700 m")
    every = []
    for o, s in sites.items():
        p = s[:, :2]
        every.append(p)
        dist = nearest(mid[road_city], p)
        order = np.argsort(dist)
        cum = np.cumsum(road_w[road_city][order]) / road_w[road_city].sum()
        q = [dist[order][np.searchsorted(cum, v)] for v in (0.5, 0.9, 0.95)]
        beyond = road_w[road_city][dist > 700].sum() / road_w[road_city].sum()
        out(f"  {o} | {len(p)} | {'about 1000' if o != '1&1 (Drillisch Netz)' else 'not given'} | {len(p) / (area / 1e6):.2f} | {pct(own_spacing(p), (25, 50, 75)) if len(p) > 2 else '-'}"
            f" | {q[0]:.0f}, {q[1]:.0f}, {q[2]:.0f}; {beyond * 100:.0f}%")
    allp = np.vstack(every)
    out(f"  all operators together: {len(allp)} estimated sites (sites shared by operators are counted once per operator)")
    m = mast_mobile & mast_in
    err = nearest(mast_xy[m], allp)
    placebo = nearest(mast_xy[m] + [PLACEBO_SHIFT_M, 0], allp)
    out(f"  test against true positions 2: {int(m.sum())} mobile masts mapped in OpenStreetMap inside the city: distance to the nearest estimated site of any operator:"
        f" median, 75th, 90th percentile {pct(err)} m; same after moving every mast 2 km east (placebo) {pct(placebo)} m")
    berlin[copy] = {"sites": sites, "d": d}
    with open(os.path.join(EXTRACTS, f"estimated-sites-berlin-{copy}.tsv"), "w", encoding="utf-8") as f:
        f.write("# Cell tower data from OpenCellID (https://opencellid.org), licensed under CC BY-SA 4.0. Changes: LTE cells grouped into estimated sites.\n")
        f.write("operator\tlon\tlat\tx\ty\tlte_cells\tmeasurements\tstations_merged\n")
        for o, s in sites.items():
            ll = net.to_lonlat(s[:, :2])
            for (x, y, nc, w, ns), (lo, la) in zip(s, ll):
                f.write(f"{o}\t{lo:.6f}\t{la:.6f}\t{x:.1f}\t{y:.1f}\t{int(nc)}\t{int(w)}\t{int(ns)}\n")

# ================================================================ shortlisted discs
shortlist_file = sys.argv[1] if len(sys.argv) > 1 else derived("shortlist.json")
shortlist = json.load(open(shortlist_file))[:int(sys.argv[2]) if len(sys.argv) > 2 else 3]
picked = []
for s in shortlist:
    c = np.array([s["x"], s["y"]])
    out("")
    out(f"=== disc rank {s['rank']} at {s['lat']:.5f} N {s['lon']:.5f} E, radius {R:.0f} m: ESTIMATED sites")
    entry = {"rank": s["rank"], "x": s["x"], "y": s["y"], "copies": {}}
    for copy in ("2024", "2021"):
        sites = berlin[copy]["sites"]
        out(f"  copy of {copy}: operator | estimated sites inside the disc | within {2 * R:.0f} m of the centre | nearest site to the centre (m) |"
            f" distance between neighbouring sites of that operator within {3 * R:.0f} m: median (m) |"
            f" if the sites within {2 * R:.0f} m stood on an even lattice: neighbour distance, farthest point from a site (m)")
        cand = []
        for o, sv in sites.items():
            p = sv[:, :2]
            dc = np.hypot(*(p - c).T)
            near = p[dc <= 3 * R]
            sp = f"{np.median(own_spacing(near)):.0f}" if len(near) >= 3 else "-"
            n2 = int((dc <= 2 * R).sum())
            lat = math.sqrt(2 / (math.sqrt(3) * n2 / (math.pi * (2 * R) ** 2))) if n2 else float("nan")
            out(f"    {o} | {int((dc <= R).sum())} | {n2} | {dc.min():.0f} | {sp} | " + (f"{lat:.0f}, {lat / math.sqrt(3):.0f}" if n2 else "-"))
            j = int(np.argmin(dc))
            cand.append((dc[j], o, p[j], sv[j]))
        cand = [x for x in cand if x[1] != "1&1 (Drillisch Netz)"] or cand
        dist, o, pm, row = min(cand, key=lambda x: x[0])
        lo, la = net.to_lonlat(pm[None])[0]
        out(f"    candidate MBS position (estimated site nearest to the centre): {o}, {la:.5f} N {lo:.5f} E, {dist:.0f} m from the centre,"
            f" from {int(row[2])} LTE cells and {int(row[3])} measurements")
        others = np.vstack([sv[:, :2] for oo, sv in sites.items()])
        labels = np.concatenate([[oo] * len(sv) for oo, sv in sites.items()])
        dm = np.hypot(*(others - pm).T)
        sbs, taken = [], []
        for target in cfg["radio"]["sbs_distances_m"]:
            ok = np.flatnonzero((dm > MERGE) & ~np.isin(np.arange(len(dm)), taken))
            j = ok[np.argmin(np.abs(dm[ok] - target))]
            taken.append(j)
            lo2, la2 = net.to_lonlat(others[j][None])[0]
            out(f"    candidate SBS position nearest to {target:.0f} m from it: estimated site of {labels[j]} at {la2:.5f} N {lo2:.5f} E -> distance {dm[j]:.0f} m"
                f" ({dm[j] - target:+.0f} m against the paper's {target:.0f} m); {np.hypot(*(others[j] - c)):.0f} m from the disc centre")
            sbs.append({"paper_distance_m": target, "operator": labels[j], "lat": float(la2), "lon": float(lo2), "x": float(others[j][0]), "y": float(others[j][1]),
                        "distance_m": float(dm[j])})
        entry["copies"][copy] = {"mbs": {"operator": o, "lat": float(la), "lon": float(lo), "x": float(pm[0]), "y": float(pm[1]), "from_centre_m": float(dist)}, "sbs": sbs}
    out("    the counts miss sites that no contributor measured, and can count one site twice when two of its stations are estimated more than the merge distance apart")
    out("    these SBS candidates are other operators' or neighbouring macro sites, not small cells: the table does not mark small cells")
    picked.append(entry)
with open(derived("estimated-site-candidates.json"), "w") as f:
    json.dump(picked, f, indent=1)
out("")
out("written: " + os.path.relpath(derived("estimated-site-candidates.json"), path()) + " and " + os.path.relpath(EXTRACTS, path()) + "/estimated-sites-berlin-<copy>.tsv")
