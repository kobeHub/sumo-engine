"""Build the congested-cell scenario from the pinned sources. Nothing is edited by hand.

Usage, from the folder root:
        .venv-sumo-1.22.0/bin/python -I tools/build_cell_scenario.py configs/congested-cell-scenario-fourth-disc.toml
It needs the unpacked BeST data and the full-day run named in configs/best.toml, the tables of tools/common.py,
and the OSM street names of tools/osm_extract.py (the order is in CLAUDE.md). netconvert and cutRoutes.py are
those of the environment this script is run in, so the cut is built with the SUMO version it will run on; the
version is written to build-info.json.

Steps (each one a call of a SUMO tool or a few lines here):
  1. netconvert cuts berlin.net.xml to a circle (cell radius + buffer) around the cell centre,
     coordinates unchanged.
  2. Street names are added to the cut network from OpenStreetMap (BeST edge ids are OSM way ids;
     the shipped network has no names).
  3. The routes of the baseline day (with the time each car left each edge) are filtered to the cars
     that touch the cut in the time window, then tools/route/cutRoutes.py cuts them; a car enters the
     cut at the time it entered that edge in the baseline day.
  4. Bus routes and stops are cut the way BeST's own cutouts.txt does it.
  5. Detectors, edge output, the config file.
  6. The tables of the cut network (cell-net-tables.npz and .json), which the test bench reads.
Outputs go to the folder named in the scenario file ([paths] scenario).
"""
import gzip
import json
import math
import os
import re
import subprocess
import sys
import tomllib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Net, build_network_tables, config, path, way_id  # noqa: E402

VENV = sys.prefix                    # the environment this script is run in
SUMO_HOME = os.path.join(VENV, "lib", "python%d.%d" % sys.version_info[:2], "site-packages", "sumo")
ENV = dict(os.environ, SUMO_HOME=SUMO_HOME)
PY = sys.executable


def run(cmd, log):
    with open(log, "w") as f:
        f.write(" ".join(cmd) + "\n\n")
        f.flush()
        r = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, env=ENV)
    if r.returncode != 0:
        raise SystemExit("failed (%d): %s\n  see %s" % (r.returncode, " ".join(cmd[:3]), log))


def circle(cx, cy, r, n):
    pts = []
    for k in range(n):
        a = 2 * math.pi * k / n
        pts += ["%.2f" % (cx + r * math.cos(a)), "%.2f" % (cy + r * math.sin(a))]
    return ",".join(pts)


def net_edges(net_file):
    ids = []
    pat = re.compile(r'<edge id="([^":][^"]*)" from=')
    with open(net_file, encoding="utf-8") as f:
        for line in f:
            m = pat.search(line)
            if m:
                ids.append(m.group(1))
    return ids


def osm_names():
    names = {}
    with open(path("scenarios", "osm-berlin-street-names", "highway-way-tags.tsv"), encoding="utf-8") as f:
        next(f)
        for line in f:
            w, name, ref, _ = line.rstrip("\n").split("\t")
            if name or ref:
                names[int(w)] = name or ref
    return names


def xml_escape(s):
    return s.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;").replace(">", "&gt;")


VEH = re.compile(rb'<vehicle id="[^"]*" type="([^"]*)" depart="([^"]*)" arrival="([^"]*)"')
ROUTE = re.compile(rb'<route edges="([^"]*)"')


def filter_routes(vehroute_gz, cut_edges, t0, t1, out_file):
    """Keep the cars of the baseline day that are on a cut edge at some time and are on the road
    between t0 and t1. Buses are left out here (they are cut from their own file)."""
    cut = set(e.encode() for e in cut_edges)
    kept = seen = 0
    with gzip.open(vehroute_gz, "rb") as f, open(out_file, "wb") as out:
        out.write(b'<?xml version="1.0" encoding="UTF-8"?>\n<routes>\n')
        head = None
        for line in f:
            m = VEH.search(line)
            if m:
                seen += 1
                head = line if (m.group(1) != b"bus" and float(m.group(2)) <= t1 and float(m.group(3)) >= t0) else None
                continue
            if head is not None:
                m = ROUTE.search(line)
                if m:
                    if not cut.isdisjoint(m.group(1).split()):
                        out.write(head + line + b"    </vehicle>\n")
                        kept += 1
                    head = None
        out.write(b"</routes>\n")
    return seen, kept


def main(scn_file):
    with open(scn_file, "rb") as f:
        scn = tomllib.load(f)
    cfg = config()
    best = path(cfg["paths"]["best_data"])
    out = path(scn["paths"]["scenario"])
    logs = os.path.join(out, "build-logs")
    os.makedirs(logs, exist_ok=True)
    cx, cy = scn["cell"]["centre_x"], scn["cell"]["centre_y"]
    r_cell, r_cut = scn["cell"]["radius_m"], scn["cell"]["radius_m"] + scn["cut"]["buffer_m"]
    begin, end = scn["window"]["begin_s"], scn["window"]["end_s"]

    # 1. the network
    raw_net = os.path.join(out, "cell.no-names.net.xml")
    run([os.path.join(VENV, "bin", "netconvert"), "-s", os.path.join(best, "berlin.net.xml"),
         "--keep-edges.in-boundary", circle(cx, cy, r_cut, scn["cut"]["polygon_vertices"]),
         "--keep-edges.components", "1",
         "--offset.disable-normalization", "true", "--no-turnarounds", "true",
         "-o", raw_net], os.path.join(logs, "1-netconvert-cut.log"))

    # 2. street names
    ids = net_edges(raw_net)
    names = osm_names()
    named = 0
    patch = os.path.join(out, "street-names.edg.xml")
    with open(patch, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<!-- names from OpenStreetMap (ODbL 1.0), joined by way id -->\n<edges>\n')
        for e in ids:
            w = way_id(e)
            if w in names:
                f.write('    <edge id="%s" name="%s"/>\n' % (xml_escape(e), xml_escape(names[w])))
                named += 1
        f.write("</edges>\n")
    net_file = os.path.join(out, "cell.net.xml")
    run([os.path.join(VENV, "bin", "netconvert"), "-s", raw_net, "-e", patch,
         "--offset.disable-normalization", "true", "--no-turnarounds", "true", "--output.street-names", "true",
         "-o", net_file], os.path.join(logs, "2-netconvert-names.log"))
    ids = net_edges(net_file)

    # 3. car routes
    vehroute = path(scn["paths"]["baseline_vehroute"])
    filtered = os.path.join(out, "baseline-cars-touching-cut.rou.xml")
    seen, kept = filter_routes(vehroute, ids, begin - scn["window"]["route_margin_s"], end, filtered)
    cars = os.path.join(out, "cell.cars.rou.xml")
    run([PY, os.path.join(SUMO_HOME, "tools", "route", "cutRoutes.py"), net_file, filtered,
         "--routes-output", cars, "--disconnected-action", "keep"], os.path.join(logs, "3-cutRoutes-cars.log"))
    os.remove(filtered)

    # 4. buses and stops, as in BeST's cutouts.txt
    buses, stops = os.path.join(out, "cell.buses.rou.xml"), os.path.join(out, "cell.bus-stops.add.xml")
    run([PY, os.path.join(SUMO_HOME, "tools", "route", "cutRoutes.py"), net_file,
         os.path.join(best, "berlin_bus.rou.xml"), "--routes-output", buses,
         "--orig-net", os.path.join(best, "berlin.net.xml"),
         "--additional-input", os.path.join(best, "berlin_bus_stops.add.xml"), "--stops-output", stops],
        os.path.join(logs, "4-cutRoutes-buses.log"))

    # vehicle type of the cars, copied from the head of the shipped route file
    vtype = None
    with gzip.open(os.path.join(best, "berlin.rou.gz"), "rt", encoding="utf-8") as f:
        for line in f:
            if "<vType " in line:
                vtype = line.strip()
                break
            if "<vehicle " in line:
                break
    with open(os.path.join(out, "cell.vtypes.add.xml"), "w") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<!-- copied from berlin.rou.gz -->\n<additional>\n    %s\n</additional>\n' % vtype)

    # 5. which edges are inside the cell; detectors; edge output; config
    full = Net()
    inside = []
    for e in ids:
        i = full.index.get(e)
        if i is None:
            continue
        s = full.shape(i)
        d = ((s[:, 0] - cx) ** 2 + (s[:, 1] - cy) ** 2) ** 0.5
        if d.min() <= r_cell:
            inside.append(e)
    lanes = {}
    pat_e = re.compile(r'<edge id="([^":][^"]*)" from=')
    pat_l = re.compile(r'<lane id="([^"]*)" index="\d+"(?: allow="([^"]*)")?(?: disallow="([^"]*)")? speed="[^"]*" length="([^"]*)"')
    cur = None
    with open(net_file, encoding="utf-8") as f:
        for line in f:
            m = pat_e.search(line)
            if m:
                cur = m.group(1)
                continue
            if "</edge>" in line:
                cur = None
            if cur:
                m = pat_l.search(line)
                if m:
                    allow, disallow = m.group(2), m.group(3)
                    car = ("passenger" in allow.split()) if allow else ("passenger" not in (disallow or "").split())
                    if car:
                        lanes.setdefault(cur, []).append((m.group(1), float(m.group(4))))
    inside_set = set(inside)
    period = scn["observations"]["detector_period_s"]
    n_det = 0
    with open(os.path.join(out, "cell.detectors.add.xml"), "w") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<!-- one lane-area detector over the whole length of every car lane of every edge inside the cell -->\n<additional>\n')
        for e in inside:
            for lane_id, length in lanes.get(e, []):
                f.write('    <laneAreaDetector id="det_%s" lane="%s" pos="0" endPos="-0.1" friendlyPos="true" period="%d" file="NUL"/>\n'
                        % (xml_escape(lane_id), xml_escape(lane_id), period))
                n_det += 1
        f.write("</additional>\n")
    with open(os.path.join(out, "cell.edge-output.add.xml"), "w") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<additional>\n'
                '    <edgeData id="edge_%ds" period="%d" file="edgedata.xml" excludeEmpty="true"/>\n</additional>\n'
                % (scn["observations"]["edge_output_period_s"], scn["observations"]["edge_output_period_s"]))
    sim = scn["sim"]
    with open(os.path.join(out, "cell.sumocfg"), "w") as f:
        f.write(f"""<?xml version="1.0" encoding="UTF-8"?>
<!-- Congested cell on BeST. Built by tools/build_cell_scenario.py from {os.path.basename(scn_file)}; do not edit by hand.
     Processing options are those of the shipped berlin.sumocfg. Outputs take the prefix given on the command line. -->
<configuration xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:noNamespaceSchemaLocation="http://sumo.dlr.de/xsd/sumoConfiguration.xsd">
    <input>
        <net-file value="cell.net.xml"/>
        <route-files value="cell.cars.rou.xml,cell.buses.rou.xml"/>
        <additional-files value="cell.vtypes.add.xml,cell.bus-stops.add.xml,cell.edge-output.add.xml,cell.detectors.add.xml"/>
    </input>
    <output>
        <tripinfo-output value="tripinfo.xml"/>
        <statistic-output value="statistics.xml"/>
        <vehroute-output value="vehroute.xml"/>
        <vehroute-output.exit-times value="true"/>
    </output>
    <time>
        <begin value="{begin}"/>
        <end value="{end}"/>
        <step-length value="{sim['step_length_s']}"/>
    </time>
    <processing>
        <route-steps value="200"/>
        <no-internal-links value="false"/>
        <ignore-junction-blocker value="20"/>
        <time-to-teleport value="{sim['time_to_teleport_s']}"/>
        <time-to-teleport.highways value="0"/>
        <eager-insert value="false"/>
        <scale value="{sim['demand_factor']}"/>
    </processing>
    <random_number>
        <random value="false"/>
        <seed value="{sim['seed']}"/>
    </random_number>
    <report>
        <no-step-log value="true"/>
        <duration-log.statistics value="true"/>
    </report>
</configuration>
""")
    version = subprocess.run([os.path.join(VENV, "bin", "netconvert"), "--version"], capture_output=True, text=True).stdout.splitlines()[0]
    info = {"built_with": version, "baseline_vehroute": scn["paths"]["baseline_vehroute"], "centre_xy": [cx, cy], "cell_radius_m": r_cell, "cut_radius_m": r_cut,
            "cut_edges": len(ids), "cut_edges_with_name": named, "edges_inside_cell": len(inside),
            "detectors": n_det, "baseline_vehicles_read": seen, "cars_touching_cut_in_window": kept,
            "window_s": [begin, end]}
    with open(os.path.join(out, "build-info.json"), "w") as f:
        json.dump(info, f, indent=1)
    with open(os.path.join(out, "edges-inside-cell.txt"), "w") as f:
        f.write("\n".join(inside) + "\n")
    build_network_tables(net_file, os.path.join(out, "cell-net-tables.npz"), os.path.join(out, "cell-net-tables.json"))
    print(json.dumps(info))


if __name__ == "__main__":
    main(sys.argv[1])
