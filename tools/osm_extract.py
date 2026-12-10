"""Read the tags of every highway way (id, name, ref, highway) from the OpenStreetMap extract of Berlin
(Geofabrik, ODbL 1.0, berlin-latest.osm.pbf of the date in fetched-at.txt), as data only. They give street names
to BeST edges, whose ids are OSM way ids (tools/build_cell_scenario.py, step 2).
Usage, from the folder root:  .venv-sumo-1.22.0/bin/python -I tools/osm_extract.py
Writes  scenarios/osm-berlin-street-names/highway-way-tags.tsv
"""
import os
import sys

import osmium

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import path  # noqa: E402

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


if __name__ == "__main__":
    print("highway ways written:", ways())
