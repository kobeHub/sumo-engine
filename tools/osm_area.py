"""What kind of area a disc is, from the OpenStreetMap extract of Berlin (ODbL 1.0), read as data only.

Usage:  python -I tools/osm_area.py   (writes scenarios/osm-berlin-street-names/place-names.tsv and
                                        land-use-areas.tsv for the whole city, once)
  place-names.tsv     nodes tagged place = suburb, quarter or neighbourhood: name and position
  land-use-areas.tsv  closed ways tagged landuse or leisure=park: kind, centre and area in m2
                      (ways only; areas mapped as multipolygon relations are not read)
"""
import os
import sys

import osmium
from pyproj import Transformer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cell_trial_common import Net, path  # noqa: E402

D = path("scenarios", "osm-berlin-street-names")
PBF = os.path.join(D, "berlin-latest.osm.pbf")


def main():
    net = Net()
    tr = Transformer.from_crs("EPSG:4326", net.location["projParameter"], always_xy=True)
    n = 0
    with open(os.path.join(D, "place-names.tsv"), "w", encoding="utf-8") as out:
        out.write("place\tname\tlon\tlat\n")
        for o in osmium.FileProcessor(PBF, osmium.osm.NODE).with_filter(osmium.filter.KeyFilter("place")):
            if o.tags.get("place") in ("suburb", "quarter", "neighbourhood", "borough") and o.tags.get("name"):
                out.write(f"{o.tags.get('place')}\t{o.tags.get('name').replace(chr(9), ' ')}\t{o.location.lon:.6f}\t{o.location.lat:.6f}\n")
                n += 1
    print("place names written:", n)
    n = 0
    with open(os.path.join(D, "land-use-areas.tsv"), "w", encoding="utf-8") as out:
        out.write("kind\tlon\tlat\tarea_m2\n")
        fp = osmium.FileProcessor(PBF, osmium.osm.NODE | osmium.osm.WAY).with_locations().with_filter(osmium.filter.KeyFilter("landuse", "leisure"))
        for o in fp:
            if not o.is_way():
                continue
            kind = o.tags.get("landuse") or ("park" if o.tags.get("leisure") == "park" else None)
            if not kind or len(o.nodes) < 4 or o.nodes[0].ref != o.nodes[-1].ref:
                continue
            pts = [(nd.lon, nd.lat) for nd in o.nodes if nd.location.valid()]
            if len(pts) < 4:
                continue
            xs, ys = tr.transform([p[0] for p in pts], [p[1] for p in pts])
            area = abs(sum(xs[i] * ys[i + 1] - xs[i + 1] * ys[i] for i in range(len(xs) - 1))) / 2
            out.write(f"{kind}\t{sum(p[0] for p in pts) / len(pts):.6f}\t{sum(p[1] for p in pts) / len(pts):.6f}\t{area:.0f}\n")
            n += 1
    print("land-use areas written:", n)


if __name__ == "__main__":
    main()
