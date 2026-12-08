"""Write the region of interest of a cell scenario as one small JSON file beside its sumocfg, for a
map display: the cell, the cut area around it and the base station positions, in network coordinates
and in longitude and latitude. Every value is taken from the scenario's settings file; nothing is set here.

Usage:  CELL_TRIAL_CONFIG=configs/congested-cell-trial-sumo-1.22.0.toml \
        .venv-sumo-1.22.0/bin/python -I tools/write_region_of_interest.py <scenario.toml>
Writes: <scenario folder>/region-of-interest.json
"""
import json
import math
import os
import re
import sys
import tomllib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cell_trial_common import Net, path  # noqa: E402


def main(scn_file):
    with open(scn_file, "rb") as f:
        scn = tomllib.load(f)
    folder = path(scn["paths"]["scenario"])
    net = Net()
    # the cut network must lie in the same coordinates as the full network the settings were made in
    head = open(os.path.join(folder, "cell.net.xml"), encoding="utf-8").read(20000)
    loc = dict(re.findall(r'(\w+)="([^"]*)"', re.search(r"<location [^>]*>", head).group(0)))
    assert loc["netOffset"] == net.location["netOffset"] and loc["projParameter"] == net.location["projParameter"], \
        "the cut network has another offset or projection than the full network"

    def point(x, y):
        lon, lat = net.to_lonlat([x, y])[0]
        return {"x": round(float(x), 1), "y": round(float(y), 1), "lon": round(float(lon), 6), "lat": round(float(lat), 6)}

    c = (scn["cell"]["centre_x"], scn["cell"]["centre_y"])
    mbs = (scn["mbs"]["x"], scn["mbs"]["y"])
    w = scn["window"]
    out = {
        "note": "Region of interest of the cut scenario in this folder. Written by tools/write_region_of_interest.py from "
                + os.path.relpath(os.path.abspath(scn_file), path()) + "; do not edit by hand.",
        "credit": "Cell tower data from OpenCellID (https://opencellid.org), licensed under CC BY-SA 4.0. "
                  "Base station positions are estimates made from phone measurements, not surveyed positions.",
        "cell": {**point(*c), "radius_m": scn["cell"]["radius_m"],
                 "label": "cell (region of interest)",
                 "what_the_circle_is": "the disc the scenario was cut for; its radius is an assumption of the trial (D16, D19). "
                                       "It is not a computed radio coverage: no link budget is on record."},
        "cut_area": {**point(*c), "radius_m": scn["cell"]["radius_m"] + scn["cut"]["buffer_m"],
                     "label": "simulated area",
                     "what_the_circle_is": "roads are simulated up to here so that traffic enters the cell as in the full-city run; "
                                           "outside the cell nothing is part of the region of interest."},
        "mbs": {**point(*mbs), "from_cell_centre_m": round(math.hypot(mbs[0] - c[0], mbs[1] - c[1])), "position": "estimated"},
        "sbs": [{**point(s["x"], s["y"]), "name": s["name"], "from_mbs_m": round(math.hypot(s["x"] - mbs[0], s["y"] - mbs[1])),
                 "footprint_radius_m": s["radius_m"], "footprint": "assumed radius, not fixed on record", "position": "estimated"}
                for s in scn["sbs"]["sites"]],
        "time": {"begin_s": w["begin_s"], "end_s": w["end_s"], "peak_begin_s": w["peak_begin_s"], "peak_end_s": w["peak_end_s"],
                 "note": "seconds of the simulated day; askers are the car trips that start inside the cell in the peak hour and leave it"},
        "sumo_version": "1.22.0",
    }
    target = os.path.join(folder, "region-of-interest.json")
    with open(target, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print("written:", os.path.relpath(target, path()))
    print(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1])
