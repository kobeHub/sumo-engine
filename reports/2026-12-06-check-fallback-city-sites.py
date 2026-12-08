"""Site data in the second fallback city, Ingolstadt, from OpenStreetMap (Geofabrik extract of Oberbayern,
ODbL 1.0): how many masts and antennas are mapped within 5 km of the city's place node.
(Luxembourg, the other fallback city, is covered by 2026-12-06-check-real-sites.py.)
Run:  .venv-sumo-<version>/bin/python -I reports/2026-12-06-check-fallback-city-sites.py
"""
import math
import os
import sys
from collections import Counter

import osmium

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from cell_trial_common import Tee, path  # noqa: E402
from osm_extract import is_mast  # noqa: E402

out = Tee(__file__)
PBF = path("scenarios", "osm-ingolstadt-site-check", "oberbayern-latest.osm.pbf")
centre = None
for o in osmium.FileProcessor(PBF, osmium.osm.NODE).with_filter(osmium.filter.KeyFilter("place")):
    if o.tags.get("place") == "city" and o.tags.get("name") == "Ingolstadt":
        centre = (o.location.lon, o.location.lat)
out("place node of Ingolstadt in the extract (lon, lat):", centre)


def km(lon, lat):
    dx = (lon - centre[0]) * 111.32 * math.cos(math.radians(centre[1]))
    dy = (lat - centre[1]) * 110.57
    return math.hypot(dx, dy)


n = Counter()
fp = osmium.FileProcessor(PBF, osmium.osm.NODE | osmium.osm.WAY).with_locations() \
    .with_filter(osmium.filter.KeyFilter("man_made", "communication:mobile_phone", "telecom"))
for o in fp:
    t = o.tags
    if not is_mast(t):
        continue
    if o.is_node():
        lon, lat = o.location.lon, o.location.lat
    else:
        pts = [(nd.lon, nd.lat) for nd in o.nodes if nd.location.valid()]
        if not pts:
            continue
        lon, lat = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    if km(lon, lat) <= 5.0:
        n["masts, towers and antennas"] += 1
        mobile = t.get("communication:mobile_phone") == "yes" or t.get("communication:lte") == "yes" or t.get("communication:5g") == "yes"
        n["tagged for mobile phone use"] += mobile
        n["of those with an operator tag"] += mobile and bool(t.get("operator"))
        n["of those with a height tag"] += mobile and bool(t.get("height"))
        n["tagged 5G"] += t.get("communication:5g") == "yes"
out("mapped within 5 km of that node (a circle of %.1f km2):" % (math.pi * 25))
for k in ("masts, towers and antennas", "tagged for mobile phone use", "of those with an operator tag", "of those with a height tag", "tagged 5G"):
    out(f"  {k}: {n[k]}")
out("no band, sector or power tags were looked for beyond these; the list is what volunteers mapped, not a register")
