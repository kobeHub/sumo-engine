"""Run the cut scenario under TraCI with a query of every edge at every step, and optionally send a
share of the askers to the way that is best at request time.

Usage:
  python -I tools/cell_closed_loop.py <scenario.toml> --out DIR [--backend traci|libsumo]
         [--share 0.5] [--target edge-road|just-outside] [--delay 0] [--askers cell|sbs]
         [--seed N] [--scale F] [--extra-additional FILE] [--pace-real-time]

An asker is a car trip of the scenario that starts inside the cell (or inside an SBS footprint)
in the peak window and leaves the cell. A follower is an asker whose route is replaced when it departs:
  target edge-road     keep the edge road the trip used; take the fastest way to it inside the cell
  target just-outside  keep the edge the trip reached about [loop] just_outside_m beyond the cell; take
                       the fastest way to it over any edge road
The fastest way is computed from the state at request time (departure minus --delay): travel time of
an edge = length / mean speed of the last [loop] state_window_s seconds, as read over TraCI.
Two ways to take that mean (--state):
  step-mean         the mean over the steps of the edge's mean speed in each step; a step with no vehicle on the
                    edge counts with the speed limit (what SUMO returns for an empty edge). The default.
  vehicle-weighted  every step weighted by the vehicles on the edge, as in the edge output of SUMO
                    (distance driven / vehicle seconds); the speed limit if no vehicle was seen in the window.
  speed-limit       no state at all: every edge at its speed limit (the control: what a follower gains
                    from a fastest route that knows nothing about the traffic).
--state-window-s replaces [loop] state_window_s.
After the target the car continues on its own route. Followers are drawn by a hash of (seed, id), so the
followers at a low share are also followers at every higher share.
"""
import argparse
import hashlib
import json
import os
import sys
import time
import xml.etree.ElementTree as ET

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cell_model import CellModel  # noqa: E402
from cell_trial_common import path  # noqa: E402


def uniform(seed, vid):
    h = hashlib.sha256(("%d:%s" % (seed, vid)).encode()).digest()
    return int.from_bytes(h[:8], "big") / 2 ** 64


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scenario")
    ap.add_argument("--out", required=True)
    ap.add_argument("--backend", default="libsumo", choices=["traci", "libsumo"])
    ap.add_argument("--share", type=float, default=0.0)
    ap.add_argument("--target", default="edge-road", choices=["edge-road", "just-outside"])
    ap.add_argument("--delay", type=float, default=0.0)
    ap.add_argument("--askers", default="cell", choices=["cell", "sbs"])
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--scale", type=float, default=None)
    ap.add_argument("--extra-additional", default=None)
    ap.add_argument("--pace-real-time", action="store_true")
    ap.add_argument("--no-query", action="store_true", help="step only, no edge query (speed reference)")
    ap.add_argument("--state", default="step-mean", choices=["step-mean", "vehicle-weighted", "speed-limit"])
    ap.add_argument("--state-window-s", type=float, default=None)
    ap.add_argument("--asker-multiplier", type=int, default=1,
                    help="k > 1 adds k-1 copies of every asker over TraCI, each within +-[loop] copy_spread_s of the "
                         "original's departure; a parameter of the check, not demand of the scenario")
    a = ap.parse_args()

    m = CellModel(a.scenario)
    scn = m.scn
    loop = scn["loop"]
    seed = a.seed if a.seed is not None else scn["sim"]["seed"]
    os.makedirs(a.out, exist_ok=True)
    if a.backend == "libsumo":
        import libsumo as traci
    else:
        import traci
    import traci.constants as tc

    # ---- the askers and their targets
    pk0, pk1 = scn["window"]["peak_begin_s"], scn["window"]["peak_end_s"]
    sbs = scn.get("sbs", {}).get("sites", [])
    askers = {}
    for vid, dep, edges in m.car_trips():
        if not (pk0 <= dep < pk1):
            continue
        k, mm = m.way_out(edges, loop["just_outside_m"])
        if k is None:
            continue
        if a.askers == "sbs":
            o = m.mid[edges[0]]
            if not any(np.hypot(o[0] - s["x"], o[1] - s["y"]) <= s["radius_m"] for s in sbs):
                continue
        askers[vid] = {"depart": dep, "edges": edges, "k": k, "m": mm,
                       "follower": uniform(seed, vid) < a.share}
    copies = []
    if a.asker_multiplier > 1:
        spread = loop.get("copy_spread_s", 300)
        for vid, v in list(askers.items()):
            for j in range(1, a.asker_multiplier):
                cid = "%s.x%d" % (vid, j)
                dep = float(np.clip(round(v["depart"] + (uniform(seed + 7, cid) - 0.5) * 2 * spread), pk0, pk1 - 1))
                askers[cid] = {"depart": dep, "edges": v["edges"], "k": v["k"], "m": v["m"],
                               "follower": uniform(seed, cid) < a.share, "copy": True}
                copies.append((dep, cid))
        copies.sort()
    copy_i = 0
    requests = sorted((v["depart"] - a.delay, vid) for vid, v in askers.items() if v["follower"])
    req_i = 0
    planned = {}

    binary = os.path.join(sys.prefix, "bin", "sumo")   # the sumo of the environment this script runs in
    cmd = [binary, "-c", os.path.join(m.dir, "cell.sumocfg"), "--output-prefix", os.path.relpath(os.path.abspath(a.out), m.dir) + os.sep,   # SUMO resolves it against the config's folder
           "--vehroute-output.last-route", "true", "--vehroute-output.write-unfinished", "true",
           "--seed", str(seed), "--no-warnings", "true"]
    if a.scale is not None:
        cmd += ["--scale", str(a.scale)]
    if a.extra_additional:
        base = "cell.vtypes.add.xml,cell.bus-stops.add.xml,cell.edge-output.add.xml,cell.detectors.add.xml"
        cmd += ["--additional-files", ",".join(os.path.join(m.dir, x) for x in base.split(",")) + "," + a.extra_additional]
        # a closed edge makes the routes through it invalid at departure; without this option SUMO 1.28.0 stops with
        # "has no valid route". With it the car departs and the rerouter gives it a way round.
        cmd += ["--ignore-route-errors", "true"]
    traci.start(cmd)
    if not a.no_query:
        for e in m.ids:
            traci.edge.subscribe(e, [tc.LAST_STEP_MEAN_SPEED, tc.LAST_STEP_VEHICLE_NUMBER])
    W = int((a.state_window_s or loop["state_window_s"]) / scn["sim"]["step_length_s"])
    ring = np.tile(m.speed, (W, 1))
    ring_sum = ring.sum(axis=0)
    ring_vs, ring_n = np.zeros((W, m.n)), np.zeros((W, m.n))      # speed x vehicles, and vehicles, per step
    vs_sum, n_sum = np.zeros(m.n), np.zeros(m.n)
    counts = np.empty(m.n)
    pos = 0
    begin, end = scn["window"]["begin_s"], scn["window"]["end_s"]
    n_steps = int((end - begin) / scn["sim"]["step_length_s"])
    changed = failed = 0
    step_wall = np.zeros(n_steps)
    t_start = time.perf_counter()
    speeds = np.empty(m.n)
    for s in range(n_steps):
        t0 = time.perf_counter()
        traci.simulationStep()
        now = traci.simulation.getTime()
        if not a.no_query:
            res = traci.edge.getAllSubscriptionResults()
            for i, e in enumerate(m.ids):
                speeds[i] = res[e][tc.LAST_STEP_MEAN_SPEED]
                counts[i] = res[e][tc.LAST_STEP_VEHICLE_NUMBER]
            ring_sum += speeds - ring[pos]
            ring[pos] = speeds
            vs_sum += speeds * counts - ring_vs[pos]
            n_sum += counts - ring_n[pos]
            ring_vs[pos] = speeds * counts
            ring_n[pos] = counts
            pos = (pos + 1) % W
            # answers asked for now: fastest way under the state the twin would hold now
            if req_i < len(requests) and requests[req_i][0] <= now:
                if a.state == "speed-limit":
                    mean_speed = m.speed
                elif a.state == "vehicle-weighted":
                    mean_speed = np.where(n_sum > 0.5, vs_sum / np.maximum(n_sum, 1e-9), m.speed)
                else:
                    mean_speed = ring_sum / W
                tt = m.length / np.maximum(mean_speed, loop["min_speed_mps"])
                while req_i < len(requests) and requests[req_i][0] <= now:
                    vid = requests[req_i][1]
                    v = askers[vid]
                    e = v["edges"]
                    if a.target == "edge-road":
                        cost, p = m.best_path(tt, e[0], e[v["k"]], allowed=m.inside)
                        tail = e[v["k"] + 1:]
                    else:
                        cost, p = m.best_path(tt, e[0], e[v["m"]])
                        tail = e[v["m"] + 1:]
                    if p is not None:
                        planned[vid] = p + tail
                    req_i += 1
            while copy_i < len(copies) and copies[copy_i][0] <= now:
                cid = copies[copy_i][1]
                traci.route.add("route_" + cid, [m.ids[i] for i in planned.get(cid, askers[cid]["edges"])])
                traci.vehicle.add(cid, "route_" + cid, typeID="DefaultVehicle", depart="now", departLane="best", departSpeed="max")
                if cid in planned and planned[cid] != askers[cid]["edges"]:
                    changed += 1
                copy_i += 1
            for vid in traci.simulation.getDepartedIDList():
                if vid in askers and askers[vid].get("copy"):
                    continue
                base = vid.split(".")[0] if vid not in planned else vid
                if base in planned:
                    new = planned[base]
                    if new != askers[base]["edges"]:
                        try:
                            traci.vehicle.setRoute(vid, [m.ids[i] for i in new])
                            changed += 1
                        except Exception:
                            failed += 1
        if a.pace_real_time:
            lag = (s + 1) * scn["sim"]["step_length_s"] - (time.perf_counter() - t_start)
            if lag > 0:
                time.sleep(lag)
        step_wall[s] = time.perf_counter() - t0
    wall = time.perf_counter() - t_start
    traci.close()

    # ---- what the askers realised: time to the cell's edge, time to the target just outside
    done = {}
    for ev, el in ET.iterparse(os.path.join(a.out, "vehroute.xml"), events=("end",)):
        if el.tag == "vehicle":
            vid = el.get("id")
            base = vid if vid in askers else vid.split(".")[0]
            if base in askers:
                r = el.find("route")
                if r is None:
                    r = el.find("routeDistribution/route")
                ex = [float(x) for x in (r.get("exitTimes") or "").split()]
                ed = [m.index.get(x, -1) for x in r.get("edges").split()]
                done[vid] = (base, float(el.get("depart")), ed, ex)
            el.clear()
    rows = []
    for vid, (base, dep, ed, ex) in done.items():
        v = askers[base]
        k, _ = m.way_out(ed, loop["just_outside_m"]) if ed and ed[0] >= 0 else (None, None)
        t_edge = ex[k] - dep if (k is not None and k < len(ex) and ex[k] >= 0) else None
        tgt = v["edges"][v["m"]]
        t_out = None
        if tgt in ed:
            j = ed.index(tgt)
            if j >= 1 and j - 1 < len(ex) and ex[j - 1] >= 0:
                t_out = ex[j - 1] - dep
        # an asker still inside at the end counts with the time it had spent by then (a lower bound)
        rows.append({"id": vid, "follower": v["follower"], "depart": dep,
                     "to_edge_s": t_edge if t_edge is not None else end - dep, "to_target_s": t_out if t_out is not None else end - dep,
                     "edge_reached": t_edge is not None, "target_reached": t_out is not None,
                     "exit_edge": m.ids[ed[k]] if k is not None else None,
                     "route_changed": ed[:len(v["edges"])] != v["edges"]})
    seen = {r["id"] if r["id"] in askers else r["id"].split(".")[0] for r in rows}
    for vid, v in askers.items():          # never inserted: counted from the planned departure to the end of the run
        if vid not in seen:
            rows.append({"id": vid, "follower": v["follower"], "depart": v["depart"], "to_edge_s": end - v["depart"],
                         "to_target_s": end - v["depart"], "edge_reached": False, "target_reached": False,
                         "exit_edge": None, "route_changed": False, "never_inserted": True})
    stats = ET.parse(os.path.join(a.out, "statistics.xml")).getroot()

    def mean(key, sel=lambda r: True):
        x = [r[key] for r in rows if r[key] is not None and sel(r)]
        return (float(np.mean(x)), len(x)) if x else (None, 0)

    summary = {
        "asker_multiplier": a.asker_multiplier, "backend": a.backend, "share": a.share, "target": a.target, "delay_s": a.delay, "askers": a.askers,
        "state": a.state, "state_window_s": W * scn["sim"]["step_length_s"],
        "seed": seed, "scale": a.scale if a.scale is not None else scn["sim"]["demand_factor"],
        "query_each_step": not a.no_query, "edges_queried": 0 if a.no_query else m.n,
        "simulated_s": end - begin, "wall_s": wall, "simulated_per_wall": (end - begin) / wall,
        "step_wall_ms_mean": float(step_wall.mean() * 1000), "step_wall_ms_p99": float(np.percentile(step_wall, 99) * 1000),
        "step_wall_ms_max": float(step_wall.max() * 1000),
        "askers_in_window": len(askers), "followers": sum(v["follower"] for v in askers.values()),
        "routes_changed": changed, "set_route_failed": failed, "askers_seen_in_output": len(rows),
        "askers_not_at_edge_by_end": sum(not r["edge_reached"] for r in rows),
        "askers_not_at_target_by_end": sum(not r["target_reached"] for r in rows),
        "askers_never_inserted": sum(bool(r.get("never_inserted")) for r in rows),
        "to_edge_s_all": mean("to_edge_s"), "to_target_s_all": mean("to_target_s"),
        "to_edge_s_followers": mean("to_edge_s", lambda r: r["follower"]),
        "to_edge_s_others": mean("to_edge_s", lambda r: not r["follower"]),
        "to_target_s_followers": mean("to_target_s", lambda r: r["follower"]),
        "to_target_s_others": mean("to_target_s", lambda r: not r["follower"]),
        "teleports": int(stats.find("teleports").get("total")),
        "vehicles_inserted": int(stats.find("vehicles").get("inserted")),
    }
    with open(os.path.join(a.out, "summary.json"), "w") as f:
        json.dump(summary, f, indent=1)
    with open(os.path.join(a.out, "askers.json"), "w") as f:
        json.dump(rows, f)
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
