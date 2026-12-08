"""The outline of the city of Berlin from the OpenStreetMap extract (ODbL 1.0), read as data only.

Usage:  python -I tools/osm_city_boundary.py
Writes: scenarios/osm-berlin-street-names/berlin-boundary.json  {"outer": [[[lon, lat], ...], ...], "inner": [...]}
        (the administrative boundary relation of level 4 named Berlin)
"""
import json
import os
import sys

import osmium

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cell_trial_common import path  # noqa: E402

D = path("scenarios", "osm-berlin-street-names")


def main():
    flt = osmium.filter.TagFilter(("admin_level", "4"))
    fp = osmium.FileProcessor(os.path.join(D, "berlin-latest.osm.pbf")).with_areas(flt).with_filter(flt)
    for o in fp:
        if not o.is_area() or o.tags.get("boundary") != "administrative" or o.tags.get("name") != "Berlin":
            continue
        outer, inner = [], []
        for ring in o.outer_rings():
            outer.append([[n.lon, n.lat] for n in ring])
            for hole in o.inner_rings(ring):
                inner.append([[n.lon, n.lat] for n in hole])
        json.dump({"osm_id": o.orig_id(), "from_way": o.from_way(), "outer": outer, "inner": inner},
                  open(os.path.join(D, "berlin-boundary.json"), "w"))
        print(f"relation {o.orig_id()}: {len(outer)} outer rings with {sum(map(len, outer))} points, {len(inner)} inner rings")
        return
    print("no boundary found")


if __name__ == "__main__":
    main()
