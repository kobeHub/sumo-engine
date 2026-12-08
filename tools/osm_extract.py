"""Read two things from the OpenStreetMap extract of Berlin (Geofabrik, ODbL 1.0), as data only:
  1. the tags of every highway way (id, name, ref, highway), to give street names to BeST edges,
     whose ids are OSM way ids;
  2. every object mapped as a mast or tower for communication, with its tags and position.
Usage:  python -I tools/osm_extract.py
Writes  scenarios/osm-berlin-street-names/highway-way-tags.tsv
        scenarios/osm-berlin-street-names/communication-masts.tsv
"""
import os
import sys

import osmium

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cell_trial_common import path  # noqa: E402

D = path("scenarios", "osm-berlin-street-names")
PBF = os.path.join(D, "berlin-latest.osm.pbf")


def clean(v):
    return (v or "").replace("\t", " ").replace("\n", " ")


def ways():
    n = 0
    with open(os.path.join(D, "highway-way-tags.tsv"), "w", encoding="utf-8") as out:
        out.write("way_id\tname\tref\thighway\n")
        fp = osmium.FileProcessor(PBF, osmium.osm.WAY).with_filter(osmium.filter.KeyFilter("highway"))
        for w in fp:
            t = w.tags
            out.write(f"{w.id}\t{clean(t.get('name'))}\t{clean(t.get('ref'))}\t{clean(t.get('highway'))}\n")
            n += 1
    return n


MAST_KEYS = ("man_made", "tower:type", "communication:mobile_phone", "telecom", "operator", "height",
             "communication:gsm", "communication:umts", "communication:lte", "communication:5g", "name", "ref")


def is_mast(t):
    mm = t.get("man_made")
    if t.get("communication:mobile_phone") in ("yes", "1"):
        return True
    if mm in ("mast", "tower", "communications_tower") and t.get("tower:type") == "communication":
        return True
    if mm == "communications_tower" or t.get("telecom") == "antenna":
        return True
    return mm == "antenna"


def masts():
    n = 0
    with open(os.path.join(D, "communication-masts.tsv"), "w", encoding="utf-8") as out:
        out.write("osm_type\tid\tlon\tlat\t" + "\t".join(MAST_KEYS) + "\n")
        fp = osmium.FileProcessor(PBF, osmium.osm.NODE | osmium.osm.WAY).with_locations() \
            .with_filter(osmium.filter.KeyFilter("man_made", "communication:mobile_phone", "telecom"))
        for o in fp:
            t = o.tags
            if not is_mast(t):
                continue
            if o.is_node():
                lon, lat, kind = o.location.lon, o.location.lat, "node"
            else:
                pts = [(nd.lon, nd.lat) for nd in o.nodes if nd.location.valid()]
                if not pts:
                    continue
                lon = sum(p[0] for p in pts) / len(pts)
                lat = sum(p[1] for p in pts) / len(pts)
                kind = "way"
            out.write(f"{kind}\t{o.id}\t{lon:.7f}\t{lat:.7f}\t" + "\t".join(clean(t.get(k)) for k in MAST_KEYS) + "\n")
            n += 1
    return n


if __name__ == "__main__":
    print("highway ways written:", ways())
    print("communication masts and antennas written:", masts())
