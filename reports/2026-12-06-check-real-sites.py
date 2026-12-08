"""Real base station sites around the shortlisted discs (Berlin) and in the fallback city with open
site data (Luxembourg).

What each source gives:
  OpenStreetMap (Geofabrik Berlin extract): mapped masts and antennas. Positions are true where mapped,
      but the list is far from complete; operator and height are seldom tagged; no band, sectors or power.
  Berlin Senate answer 19/11 821 (2022) and the statistics office: counts only, used for an estimate of
      the average spacing of one operator's sites. That estimate is labelled as such below.
  Luxembourg antenna cadastre (data.public.lu, CC0): true site positions per operator, measured fields
      per band; no height, sectors or power in the three tables read.
Run:  .venv-sumo-<version>/bin/python -I reports/2026-12-06-check-real-sites.py [shortlist.json] [number of discs]
"""
import csv
import json
import math
import os
import re
import sys
from collections import Counter

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from cell_trial_common import Net, Tee, config, derived, path  # noqa: E402

out = Tee(__file__)
cfg = config()
R = cfg["disc"]["radius_m"]
net = Net()

# ---------------------------------------------------------------- Berlin, counts -> estimate of spacing
SITES_PER_OPERATOR = 1000      # "jeder Mobilfunknetzbetreiber in Berlin etwa 1000 Mobilfunkstandorte" (Drucksache 19/11 821, 2022)
SITES_ALL = 3000               # "In Berlin gibt es über 3000 Mobilfunkstandorte" (same document)
AREA_KM2 = 891.12              # "Zum Jahresende 2025 umfasste Berlin eine Fläche von 89.112 Hektar." (statistics office)


def lattice(per_km2):
    """Sites on a regular triangular lattice with this density: distance between neighbours, and the
    farthest any point is from its nearest site (m)."""
    d = math.sqrt(2 / (math.sqrt(3) * per_km2)) * 1000
    return d, d / math.sqrt(3)


out("Berlin, ESTIMATE from two counts (not site data): average spacing if sites were spread evenly over the whole city area")
for label, n in (("one operator, about 1000 sites", SITES_PER_OPERATOR), ("all sites of all operators, over 3000", SITES_ALL)):
    d, far = lattice(n / AREA_KM2)
    out(f"  {label}: {n / AREA_KM2:.2f} sites per km2 -> neighbour distance {d:.0f} m, farthest point from a site {far:.0f} m")
out("  the city area includes forest and water; in built-up parts the spacing is smaller than this average")
out(f"  a disc of radius {R:.0f} m has {math.pi * R * R / 1e6:.2f} km2: at one operator's average density it holds"
    f" {math.pi * R * R / 1e6 * SITES_PER_OPERATOR / AREA_KM2:.1f} of that operator's sites")

# ---------------------------------------------------------------- Berlin, OpenStreetMap
rows = list(csv.DictReader(open(path("scenarios", "osm-berlin-street-names", "communication-masts.tsv"), encoding="utf-8"), delimiter="\t"))
lonlat = np.array([[float(r["lon"]), float(r["lat"])] for r in rows])
xy = net.from_lonlat(lonlat)
mobile = np.array([r["communication:mobile_phone"] == "yes" or r["communication:lte"] == "yes" or r["communication:5g"] == "yes" for r in rows])
out("")
out(f"OpenStreetMap, Berlin extract: {len(rows)} mast, tower or antenna objects; {int(mobile.sum())} tagged for mobile phone use;"
    f" of those {sum(bool(r['operator']) for r, m in zip(rows, mobile) if m)} with an operator tag,"
    f" {sum(bool(r['height']) for r, m in zip(rows, mobile) if m)} with a height tag,"
    f" {sum(r['communication:5g'] == 'yes' for r in rows)} tagged 5G; none with band, sector or power tags")
out(f"  against 'over 3000' sites this is at most {mobile.sum() / SITES_ALL * 100:.0f}% of the real sites: the list cannot give a real inter-site distance")


def describe(i, d):
    r = rows[i]
    tag = "mobile" if mobile[i] else "other mast"
    extra = ", ".join(x for x in (r["operator"] and "operator " + r["operator"], r["height"] and "height tag " + r["height"],
                                  r["communication:5g"] == "yes" and "5G tag") if x)
    return f"{r['osm_type']}/{r['id']} at {float(r['lat']):.5f} N {float(r['lon']):.5f} E, {d:.0f} m, {tag}{'; ' + extra if extra else ''}"


shortlist_file = sys.argv[1] if len(sys.argv) > 1 else derived("shortlist.json")
shortlist = json.load(open(shortlist_file))[:int(sys.argv[2]) if len(sys.argv) > 2 else 3]
picked = []
for s in shortlist:
    c = np.array([s["x"], s["y"]])
    d = np.hypot(*(xy - c).T)
    out("")
    out(f"=== disc rank {s['rank']} at {s['lat']:.5f} N {s['lon']:.5f} E: OpenStreetMap objects (true positions where mapped, list incomplete)")
    for lim in (R, 2 * R, 3 * R):
        out(f"   within {lim:.0f} m of the centre: {int(((d <= lim) & mobile).sum())} tagged for mobile phone use, {int(((d <= lim) & ~mobile).sum())} other masts")
    near = np.flatnonzero((d <= 3 * R) & mobile)
    for i in near[np.argsort(d[near])][:8]:
        out("     " + describe(i, d[i]))
    if len(near) >= 2:
        p = xy[near]
        dd = np.hypot(p[:, None, 0] - p[None, :, 0], p[:, None, 1] - p[None, :, 1])
        np.fill_diagonal(dd, np.inf)
        nn = dd.min(axis=1)
        out(f"   distance from each of these {len(near)} mapped sites to the nearest other mapped site: min {nn.min():.0f} m, median {np.median(nn):.0f} m, max {nn.max():.0f} m"
            " (an upper bound on real spacing: unmapped sites lie in between)")
    inside = np.flatnonzero((d <= R) & mobile)
    if len(inside) == 0:
        out("   no mapped mobile site inside the disc: no real MBS candidate from open data")
        picked.append({"rank": s["rank"], "mbs": None})
        continue
    mbs = inside[np.argmin(d[inside])]
    out("   candidate MBS site (mapped mobile site nearest to the centre): " + describe(mbs, d[mbs]))
    dm = np.hypot(*(xy - xy[mbs]).T)
    cand = {}
    for target in cfg["radio"]["sbs_distances_m"]:
        taken = [mbs] + list(cand.values())
        others = np.flatnonzero(~np.isin(np.arange(len(rows)), taken) & (dm > 0))
        j = others[np.argmin(np.abs(dm[others] - target))]
        cand[target] = j
        out(f"   candidate SBS position nearest to {target:.0f} m from that MBS: {describe(j, dm[j])} -> true distance {dm[j]:.0f} m"
            f" (differs from the paper's {target:.0f} m by {dm[j] - target:+.0f} m); {np.hypot(*(xy[j] - c)):.0f} m from the disc centre")
    out("   these are mapped macro masts or antennas, not small cells: OpenStreetMap has no small-cell list for Berlin")
    picked.append({"rank": s["rank"], "mbs": {"osm": f"{rows[mbs]['osm_type']}/{rows[mbs]['id']}", "x": float(xy[mbs, 0]), "y": float(xy[mbs, 1]),
                                              "lat": float(lonlat[mbs, 1]), "lon": float(lonlat[mbs, 0]), "from_centre_m": float(d[mbs])},
                   "sbs": [{"paper_distance_m": t, "osm": f"{rows[j]['osm_type']}/{rows[j]['id']}", "x": float(xy[j, 0]), "y": float(xy[j, 1]),
                            "lat": float(lonlat[j, 1]), "lon": float(lonlat[j, 0]), "true_distance_m": float(dm[j])} for t, j in cand.items()]})
with open(derived("real-site-candidates.json"), "w") as f:
    json.dump(picked, f, indent=1)

# ---------------------------------------------------------------- Luxembourg cadastre
lux = path("scenarios", "luxembourg-antenna-cadastre")
sites = {}
for line in open(os.path.join(lux, "geolist-gsmcoordprovider.csv"), encoding="utf-8", errors="replace"):
    line = line.strip()
    if ";" in line:
        pos, op = line.split(";", 1)
        try:
            x, y = (float(v) for v in pos.split(","))
        except ValueError:
            continue
        sites.setdefault(op, []).append((x, y))
m = re.search(r'origBoundary="([^"]*)"', open(path("scenarios", "LuSTScenario", "scenario", "lust.net.xml")).read(3000))
lo0, la0, lo1, la1 = (float(v) for v in m.group(1).split(","))
from pyproj import Transformer  # noqa: E402
tr = Transformer.from_crs("EPSG:4326", "EPSG:2169", always_xy=True)      # LUREF, the grid named in the dataset's file notes
bx0, by0 = tr.transform(lo0, la0)
bx1, by1 = tr.transform(lo1, la1)
area = (bx1 - bx0) * (by1 - by0) / 1e6
out("")
out("Luxembourg antenna cadastre (true site positions per operator; no height, sector or power in these tables)")
out(f"  area of the LuST network, from its boundary {lo0},{la0} to {lo1},{la1}: {area:.0f} km2")
out("  operator | sites in the country | sites in the LuST area | per km2 there | nearest site of the same operator: median, 10th and 90th percentile (m)")
allpos = set()
for op, pts in sorted(sites.items(), key=lambda kv: -len(kv[1])):
    p = np.array(pts)
    allpos.update(pts)
    k = (p[:, 0] >= bx0) & (p[:, 0] <= bx1) & (p[:, 1] >= by0) & (p[:, 1] <= by1)
    q = p[k]
    if len(q) >= 3:
        dd = np.hypot(q[:, None, 0] - p[None, :, 0], q[:, None, 1] - p[None, :, 1])
        dd[dd == 0] = np.inf
        nn = dd.min(axis=1)
        out(f"  {op} | {len(p)} | {len(q)} | {len(q) / area:.2f} | {np.median(nn):.0f}, {np.percentile(nn, 10):.0f}, {np.percentile(nn, 90):.0f}")
    else:
        out(f"  {op} | {len(p)} | {len(q)} | - | -")
p = np.array(sorted(allpos))
k = (p[:, 0] >= bx0) & (p[:, 0] <= bx1) & (p[:, 1] >= by0) & (p[:, 1] <= by1)
out(f"  all operators: {len(p)} distinct positions in the country, {int(k.sum())} in the LuST area")
bands = Counter()
with open(os.path.join(lux, "datareport-gsm.csv"), encoding="utf-8", errors="replace") as f:
    for r in csv.reader(f, delimiter=";"):
        if len(r) > 4 and r[4][:1] == "3":
            bands[(r[4], r[3])] += 1
out("  bands between 3 and 4 GHz named in the field measurement report (band, label used for the operator, measurement rows):")
for (b, op), n in sorted(bands.items()):
    out(f"    {b} | {op} | {n}")
out("  these are the bands the measurement report lists per operator (widths 110, 10, 110 and 100 MHz); the report is not a licence document")
