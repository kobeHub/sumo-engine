"""The test bench: runs SUMO, owns the clock, plays everything outside our system, and judges the answers.

    .venv-sumo-1.22.0/bin/python -I testbench/bench.py --config testbench/configs/<run>.toml \
        [--system-cmd "python3 -I test_double/test_double.py --config test_double/configs/<x>.toml"] [--out DIR]

Our system runs as a separate process and connects over TCP (INTERFACE.md). With --system-cmd the test bench
starts that command after it listens and passes the port as the environment variable TEST_BENCH_PORT; it
never imports it. Every parameter of the world is in the run config; none of our system's is.
"""
import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import time
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import closures as CL  # noqa: E402
import scoring as SC  # noqa: E402
from cellmap import BD, CellMap  # noqa: E402
from common import VENDOR, bits, clock, dumps, path, read_jsonl, seed_of, sha256, validate  # noqa: E402
from transport import Link  # noqa: E402
from truth import Truth  # noqa: E402

STAND_IN = "stand-in: true state of road pieces, not a sensor"
DETECTORS = "lane-area detectors of the scenario"
HALT_MPS, JAM_GAP_M = 5 / 3.6, 10.0   # SUMO's lane-area detector defaults, which the cell's detector file keeps (D24)


class Tracker:
    """When a car passes the end of a road piece: the first state in which it is no longer on any piece of
    `prefix` (internal lanes after the last piece count as passed), or has left the network. The moment is given
    in SUMO's convention for exit times: a car seen past the piece in the state of second t left it during the step
    from t-1 to t, which SUMO stamps t-1 (the exit times of the route output, which version 1 used)."""

    def __init__(self, v, prefix, t0):
        self.v, self.prefix, self.set = v, prefix, set(prefix)
        self.last = None
        self.moment, self.how = None, None
        self.t0 = t0

    def step(self, truth, t, gone, teleporting):
        if self.moment is not None:
            return
        rd = truth.road(self.v)
        if rd is None or rd == "":
            if self.v in gone:
                self.moment, self.how = t - 1, ("passed" if self.last == self.prefix[-1] else "the car ended its trip")
            elif self.v in teleporting:
                self.moment, self.how = t - 1, "the car was teleported"
            return
        if rd.startswith(":"):
            if self.last == self.prefix[-1]:
                self.moment, self.how = t - 1, "passed"
            return
        if rd in self.set:
            self.last = rd
        elif self.last is not None:
            self.moment, self.how = t - 1, ("passed" if self.last == self.prefix[-1] else "turned off before it")


class Arrival:
    """When a car leaves a given road piece, by whatever route it takes there (SUMO's exit-time convention, as
    Tracker); for the realised travel time after an answer."""

    def __init__(self, v, piece):
        self.v, self.piece, self.on, self.moment, self.how = v, piece, False, None, None

    def step(self, truth, t, gone, teleporting):
        if self.moment is not None:
            return
        rd = truth.road(self.v)
        if rd is None or rd == "":
            if self.v in gone:
                self.moment, self.how = (t - 1, "passed") if self.on else (t - 1, "the trip ended elsewhere")
            return
        if rd == self.piece:
            self.on = True
        elif self.on:
            self.moment, self.how = t - 1, "passed"


def lane_jam(traci, lane):
    """The longest jam on a lane by the detector rule (halting below 5/3.6 m/s, gaps of at most 10 m), for lanes
    with no detector. Lanes with a detector take the detector's value."""
    vs = traci.lane.getLastStepVehicleIDs(lane)
    cars = sorted(((traci.vehicle.getLanePosition(v), traci.vehicle.getLength(v), traci.vehicle.getSpeed(v))
                   for v in vs), reverse=True)
    best, cur_front, cur_back = 0.0, None, None
    for pos, ln, sp in cars:
        if sp < HALT_MPS:
            if cur_front is not None and cur_back - pos <= JAM_GAP_M:
                cur_back = pos - ln
            else:
                cur_front, cur_back = pos, pos - ln
            best = max(best, cur_front - cur_back)
        else:
            cur_front = cur_back = None
    return best


class Bench:
    def __init__(self, cfg, out, system_cmd):
        self.cfg, self.out = cfg, out
        r = cfg["run"]
        self.scn = path(r["scenario"])
        self.m = CellMap(self.scn, r.get("inside_file", "edges-inside-cell.txt"))
        sumocfg = BD.read_sumo_config(os.path.join(self.scn, "cell.sumocfg"))
        self.seed, self.begin, self.end = sumocfg["seed"], sumocfg["begin_s"], sumocfg["end_s"]
        if self.seed != int(r["simulation_seed"]):
            sys.exit(f"the run config expects seed {r['simulation_seed']}, the scenario has {self.seed}")
        self.run_id = cfg["run"]["out"]          # the run's name from its config, so that a repeat elsewhere is identical
        self.facts = SC.Facts(self.m, cfg["scoring"])
        self.sc = cfg["scoring"]
        self.events, self.replay, self.moments6 = [], [], []
        self.records, self.requests_sent, self.open = {}, [], {}
        self.extra = {}            # per prompt: what the test bench needs to finish the record
        self.obs_log = open(os.path.join(out, "observations.jsonl"), "w", encoding="utf-8")
        self.cost_bits = 0
        self.obs_count = 0
        self.subs = []
        self.teleports, self.queue_log, self.skipped6 = [], [], []
        self.protocol = []
        self.system_cmd = system_cmd
        self.dt_messages = []
        self.adoptions = []

    # ------------------------------------------------------------------ setup
    def prepare(self):
        cfg = self.cfg
        # the map bundle is named by its content and kept in one place, the same for every run that uses it
        tmp = os.path.join(self.out, "cell-map.json")
        sha = self.m.write_bundle(tmp)
        os.makedirs(path("runs", "test-bench", "maps"), exist_ok=True)
        self.map_file = path("runs", "test-bench", "maps", f"cell-map-{sha[:16]}.json")
        shutil.move(tmp, self.map_file)
        self.map_sha = sha
        if cfg.get("replay", {}).get("enabled"):
            cats = set(cfg["replay"]["categories"])
            reqs = {q["prompt_id"]: q for q in read_jsonl(os.path.join(VENDOR, "requests.jsonl"))}
            for rec in read_jsonl(os.path.join(VENDOR, "records.jsonl")):
                if rec["identity"]["category"] in cats:
                    self.replay.append((reqs[rec["prompt_id"]], rec))
            self.replay.sort(key=lambda x: (x[0]["request_time_s"], x[0]["prompt_id"]))
        if cfg.get("closures", {}).get("enabled"):
            trips = BD.read_baseline(path(cfg["closures"]["baseline_vehroute"]), cfg["run"]["car_type"])
            self.events = CL.draw_schedule(cfg, self.m, trips, self.seed)
            CL.write_additional(self.events, os.path.join(self.out, "closures.add.xml"))
            with open(os.path.join(self.out, "events.jsonl"), "w", encoding="utf-8") as f:
                for e in self.events:
                    f.write(dumps(e) + "\n")
        if cfg.get("closure_ahead", {}).get("enabled"):
            self.moments6 = CL.ask_moments(cfg, self.events, self.seed)
            tpl = json.load(open(os.path.join(VENDOR, "templates.json"), encoding="utf-8"))
            t6 = next(c for c in tpl["categories"] if c["category"] == 6)["templates"]
            self.ask_seed = int(cfg["closure_ahead"]["seed"])
            self.asker6 = CL.Asker6(cfg, self.m, t6, self.seed)
        self.req_schema = json.load(open(os.path.join(VENDOR, "requests.schema.json"), encoding="utf-8"))
        self.rec_schema = json.load(open(os.path.join(VENDOR, "records.schema.json"), encoding="utf-8"))
        self.reply_schema = json.load(open(os.path.join(VENDOR, "reply_fields.json"), encoding="utf-8"))["categories"]

    def start_sumo(self):
        cfg = self.cfg
        if cfg["run"]["backend"] == "libsumo":
            import libsumo as traci
        else:
            import traci
        import traci.constants as tc
        self.traci, self.tc = traci, tc
        binary = os.path.join(sys.prefix, "bin", "sumo")
        cmd = [binary, "-c", os.path.join(self.scn, "cell.sumocfg"),
               "--output-prefix", os.path.relpath(self.out, self.scn) + os.sep, "--no-warnings", "true"]
        if self.events:
            base = "cell.vtypes.add.xml,cell.bus-stops.add.xml,cell.edge-output.add.xml,cell.detectors.add.xml"
            cmd += ["--additional-files", ",".join(os.path.join(self.scn, x) for x in base.split(","))
                    + "," + os.path.join(self.out, "closures.add.xml"),
                    # a car whose route holds a closed piece when it is inserted would stop the run without this
                    "--ignore-route-errors", "true"]
        cmd += [str(x) for x in cfg["run"].get("extra_sumo_options", [])]
        self.sumo_cmd = cmd
        traci.start(cmd)
        self.truth = Truth(traci, tc, self.m, history_s=int(self.sc["old_state_age_s"]),
                           window_s=int(self.sc["truth_window_s"]), min_speed_mps=float(self.sc["min_speed_mps"]))

    # ------------------------------------------------------------------ the interface
    def handshake(self):
        self.link = Link("127.0.0.1", int(self.cfg["run"].get("port", 0)),
                         os.path.join(self.out, "messages-to-system.jsonl"),
                         os.path.join(self.out, "messages-from-system.jsonl"))
        self.proc = None
        if self.system_cmd:
            env = dict(os.environ, TEST_BENCH_PORT=str(self.link.port))
            self.sys_console = open(os.path.join(self.out, "system-console.log"), "w")
            self.proc = subprocess.Popen(shlex.split(self.system_cmd), env=env, cwd=path(),
                                         stdout=self.sys_console, stderr=subprocess.STDOUT)
        else:
            print(f"waiting for our system on 127.0.0.1:{self.link.port}", flush=True)
        self.link.accept()
        hello = self.link.recv()
        if hello.get("type") != "hello":
            sys.exit(f"expected hello, got {hello}")
        self.system_name = hello.get("system") + (f" ({hello['system_config']})" if hello.get("system_config") else "")
        self.link.send({"type": "start", "time_s": self.begin, "begin_s": self.begin, "end_s": self.end,
                        "step_s": 1, "map": {"file": os.path.relpath(self.map_file, path()), "sha256": self.map_sha},
                        "sources": {"pull": [STAND_IN, DETECTORS], "push": [DETECTORS]},
                        "the_clock": "the test bench steps SUMO by one second after our system sends done for the second"})
        while True:
            msg = self.link.recv()
            if msg["type"] == "subscribe":
                self.subscribe(msg)
            elif msg["type"] == "ready":
                if msg.get("map_sha256") != self.map_sha:
                    sys.exit("our system holds another map")
                break
            else:
                self.protocol.append({"time_s": self.begin, "problem": f"unexpected {msg['type']} before ready"})

    def subscribe(self, msg):
        dets = [d["id"] for d in self.m.detectors] if msg.get("detectors") == "all" else list(msg["detectors"])
        self.subs.append({"id": msg.get("subscription_id", f"sub-{len(self.subs) + 1}"), "detectors": dets,
                          "period_s": int(msg["period_s"])})

    def detector_records(self, dets, t):
        tc, vals = self.tc, self.truth.det_vals
        out = []
        for d in dets:
            v = vals[d]
            out.append({"detector": d, "observed_at_s": t, "vehicles": int(v[tc.LAST_STEP_VEHICLE_NUMBER]),
                        "mean_speed_mps": round(v[tc.LAST_STEP_MEAN_SPEED], 2) if v[tc.LAST_STEP_VEHICLE_NUMBER] else None,
                        "halting": int(v[tc.LAST_STEP_VEHICLE_HALTING_NUMBER]),
                        "jam_m": round(v[tc.JAM_LENGTH_METERS], 1), "occupancy_pct": round(v[tc.LAST_STEP_OCCUPANCY], 2)})
        return out

    def stand_in_records(self, pieces, t):
        closed = CL.closed_pieces(self.events, t)
        tr = self.truth
        out = []
        for p in pieces:
            if p not in tr.idx:
                out.append({"road_piece": p, "observed_at_s": t, "error": "not a car road piece of the map"})
                continue
            i = tr.idx[p]
            lanes = []
            for ln in self.m.lanes[p]:
                if not ln["cars_allowed"]:
                    continue
                d = self.m.detector_of_lane.get(ln["lane"])
                jam = tr.jam[tr.det_idx[d]] if d else lane_jam(self.traci, ln["lane"])
                lanes.append({"lane": ln["lane"], "jam_m": round(float(jam), 1)})
            out.append({"road_piece": p, "observed_at_s": t, "open": p not in closed,
                        "mean_speed_mps": round(float(tr.speed[i]), 2), "vehicles": int(tr.count[i]),
                        "halting": int(tr.halting[i]), "lanes": lanes})
        return out

    def deliver_observation(self, msg, how, t):
        b = bits(msg)
        self.cost_bits += b
        self.obs_count += 1
        self.obs_log.write(dumps({"time_s": t, "delivered": how, "source": msg["source"],
                                  "road_pieces": [r["road_piece"] for r in msg["records"] if "road_piece" in r],
                                  "detectors": [r["detector"] for r in msg["records"] if "detector" in r],
                                  "bits": b}) + "\n")

    # ------------------------------------------------------------------ requests
    def device_context_now(self, pid, t):
        x = self.extra[pid]
        v = x["vehicle"]
        rd = self.truth.road(v)
        if v not in self.departed:
            if x["moment"] == "before departure":
                ctx = dict(x["request_ctx"])
                ctx["time"] = clock(t)
                return ctx
            return None
        if rd is None or rd == "":
            return None
        route = list(self.traci.vehicle.getRoute(v))
        piece, i = self.truth.current_piece(v, route)
        if piece is None:
            return None
        dest = x["destination"]
        d = route.index(dest, i) if dest in route[i:] else len(route) - 1
        trip = BD.Trip(v, None, None, route, None)
        return CL.device_context(self.m, trip, i, t, d)

    def estimate(self, v, route, i, k, t):
        """The engine's estimate at the request of the moment the car passes the end of route[k]: the rest of its
        current piece and the pieces up to k at the true travel times of that second."""
        tt = self.truth.travel_times(t)
        try:
            frac = 1.0 - self.traci.vehicle.getLanePosition(v) / max(self.m.length[route[i]], 1e-9)
        except Exception:
            frac = 1.0
        frac = min(max(frac, 0.0), 1.0)
        return int(round(t + frac * tt[route[i]] + sum(tt[p] for p in route[i + 1:k + 1])))

    def open_request(self, request, record, t, info):
        pid = request["prompt_id"]
        errs = validate(request, self.req_schema)
        if errs:
            self.protocol.append({"time_s": t, "problem": f"request {pid} not in the request format", "errors": errs})
        v = record["asker"]["vehicle_id"]
        self.records[pid] = record
        self.requests_sent.append(request)
        self.open[pid] = True
        x = {"vehicle": v, "moment": record["identity"]["request_moment"], "request_ctx": request["device_context"],
             "destination": record["intent"].get("destination_road_piece"), "t_request": t, "logs": [],
             "reply": None, "delivery_s": None, "category": record["identity"]["category"]}
        x.update(info)
        self.extra[pid] = x
        self.link_msgs.append({"type": "request", "time_s": t, "request": request})

    def replay_due(self, t):
        while self.replay and self.replay[0][0]["request_time_s"] == t:
            req, rec = self.replay.pop(0)
            rec = json.loads(json.dumps(rec))
            v = rec["asker"]["vehicle_id"]
            info = {"check_context": None}
            if rec["identity"]["request_moment"] == "on the way":
                route = list(self.traci.vehicle.getRoute(v)) if self.truth.road(v) not in (None, "") else None
                if route is None:
                    info["check_context"] = "the car is not in the network at the request"
                else:
                    piece, i = self.truth.current_piece(v, route)
                    d = route.index(rec["intent"]["destination_road_piece"], i)
                    live = CL.device_context(self.m, BD.Trip(v, None, None, route, None), i, t, d)
                    info["check_context"] = "equal" if live == req["device_context"] else {"live": live}
                    dp = rec["deadline"]["road_piece"]
                    k = route.index(dp, i)
                    info["tracker"] = Tracker(v, route[i:k + 1], t)
                    rec["deadline"]["estimate_at_request_s"] = self.estimate(v, route, i, k, t)
            else:
                info["check_context"] = "equal" if v not in self.departed else "the car has already departed"
                rec["deadline"]["estimate_at_request_s"] = rec["deadline"]["moment_in_baseline_s"]
            self.open_request(req, rec, t, info)

    def closure_requests_due(self, t):
        while self.moments6 and self.moments6[0][0] == t:
            _, cid = self.moments6.pop(0)
            made, skip = self.asker6.draw(self.traci, self.truth, t, self.events, cid, self.run_id, self.ask_seed)
            if made is None:
                self.skipped6.append(skip)
                continue
            req, rec, info = made
            v = rec["asker"]["vehicle_id"]
            route, i, k = info["route"], info["i"], info["deadline_index"]
            rec["deadline"]["estimate_at_request_s"] = self.estimate(v, route, i, k, t)
            info["tracker"] = Tracker(v, route[i:k + 1], t)
            info["target"] = Arrival(v, route[info["d"]])
            self.open_request(req, rec, t, info)

    # ------------------------------------------------------------------ replies
    def on_reply(self, msg, t):
        pid = msg.get("prompt_id")
        if pid not in self.extra:
            self.protocol.append({"time_s": t, "problem": f"reply to an unknown request {pid}"})
            return
        x = self.extra[pid]
        if x["reply"] is not None:
            self.protocol.append({"time_s": t, "problem": f"second reply to {pid}"})
            return
        x["reply"], x["delivery_s"] = msg, t
        self.open[pid] = False
        cat = x["category"]
        errs = validate(msg.get("fields"), self.reply_schema[str(cat)]["schema"])
        x["reply_errors"] = errs
        rec = self.records[pid]
        if cat == 1:
            secs = SC.asked_sections(self.m, rec)
            x["sections"] = secs
            x["true_at_delivery"] = self.road_facts(secs, t)
            old_t = t - int(self.sc["old_state_age_s"])
            x["true_old"] = self.road_facts(secs, old_t) if self.truth.has(old_t) else None
        elif cat == 6:
            self.score_and_adopt6(pid, msg, t)

    def road_facts(self, secs, t):
        sp = self.truth.mean_speed(t)
        jams = self.truth.jams(t)
        closed = CL.closed_pieces(self.events, t)
        lane_det = self.m.detector_of_lane
        return [self.facts.section(s, lambda p: sp[self.truth.idx[p]],
                                   lambda ln: jams[lane_det[ln]] if ln in lane_det else None, closed, "road closed")
                for s in secs]

    def score_and_adopt6(self, pid, msg, t):
        x, rec = self.extra[pid], self.records[pid]
        v = x["vehicle"]
        rd = self.truth.road(v)
        if rd in (None, ""):
            x["score6"] = {"replied": True, "joinable": False, "failure": "the car is not in the network at delivery"}
            x["adoption"] = {"outcome": "not adopted: the car is not in the network at delivery"}
            return
        route = list(self.traci.vehicle.getRoute(v))
        piece, i = self.truth.current_piece(v, route)
        raw = self.truth.route_index(v)
        pos = {"route": route, "idx": i, "raw": raw, "piece": piece, "t": t}
        old_t = t - int(self.sc["old_state_age_s"])
        tt_now = self.truth.travel_times(t)
        tt_old = self.truth.travel_times(old_t) if self.truth.has(old_t) else tt_now
        true_facts, refs, labels, sc = SC.score_closure(
            self.m, rec, msg, pos, tt_now, tt_old, CL.closed_pieces(self.events, t),
            CL.closed_pieces(self.events, old_t), None)
        x["true_facts6"] = sorted([list(f) for f in true_facts], key=str)
        x["refs6"], x["labels6"], x["score6"], x["pos_at_delivery"] = refs, labels, sc, {"piece": piece, "route_index": i}
        # adoption (D14, D28): only on time, joinable and valid enough to be written; seeded draw
        a = self.cfg["adoption"]
        u = __import__("random").Random(seed_of(self.seed, a["seed"], pid)).random()
        on_time = x["tracker"].moment is None
        ad = {"probability": float(a["probability"]), "draw": round(u, 6), "on_time": on_time}
        if not on_time:
            ad["outcome"] = "not adopted: the answer is late (D28)"
        elif not sc.get("joinable"):
            ad["outcome"] = "not adopted: " + sc.get("failure", "not joinable")
        elif u >= float(a["probability"]):
            ad["outcome"] = "not adopted: the draw"
        elif sc.get("is_keep_my_way"):
            ad["outcome"] = "adopted: keep my way, nothing written"
        else:
            full = sc["full_way"]
            if not self.m.connects(full) or full[-1] != rec["intent"]["destination_road_piece"]:
                ad["outcome"] = "not adopted: the way cannot be written into SUMO (" + "; ".join(sc["invalid_because"]) + ")"
            else:
                dest = full[-1]
                j = route.index(dest, i) if dest in route[i:] else None
                tail = route[j + 1:] if j is not None else []
                new = route[raw:i] + full + tail
                try:
                    self.traci.vehicle.setRoute(v, new)
                    ad["outcome"] = "adopted: route replaced from the car's current road piece"
                    ad["route_written"] = new
                    self.adoptions.append((t, pid))
                except Exception as err:
                    ad["outcome"] = f"not adopted: SUMO refused the route ({err})"
        x["adoption"] = ad

    # ------------------------------------------------------------------ the loop
    def run(self):
        traci = self.traci
        self.departed = set()
        gone = set()
        n_steps = self.end - self.begin
        t_wall = time.perf_counter()
        for _ in range(n_steps):
            traci.simulationStep()
            t = int(round(traci.simulation.getTime()))
            tele = set(traci.simulation.getStartingTeleportIDList())
            prev_road = {v: self.truth.road(v) for v in tele}
            gone = set(traci.simulation.getArrivedIDList())
            self.departed.update(traci.simulation.getDepartedIDList())
            self.truth.update(t)
            for v in sorted(tele):
                self.teleports.append({"time_s": t, "vehicle": v, "road_piece": prev_road[v]})
            for e in self.events:
                if t in (e["start_s"], e["start_s"] + 1, e["end_s"], e["end_s"] + 1):
                    closed_now = all(len(traci.lane.getAllowed(ln)) == 0 for ln in e["lanes"])
                    expected = e["start_s"] < t <= e["end_s"]
                    self.queue_log.append({"time_s": t, "closure": e["id"],
                                           "check": "every lane allows no class in SUMO, as the schedule expects",
                                           "closed_in_sumo": closed_now, "expected": expected,
                                           "result": closed_now == expected})
            for e in CL.active(self.events, t):
                q = []
                for p in e["made_in_sumo"]["rerouter_on"]:
                    i = self.truth.idx[p]
                    jams = [self.truth.jam[self.truth.det_idx[self.m.detector_of_lane[ln["lane"]]]]
                            if ln["lane"] in self.m.detector_of_lane else lane_jam(traci, ln["lane"])
                            for ln in self.m.lanes[p] if ln["cars_allowed"]]
                    q.append({"road_piece": p, "halting": int(self.truth.halting[i]), "vehicles": int(self.truth.count[i]),
                              "longest_jam_m": round(float(max(jams or [0.0])), 1),
                              "measured_by": "detector" if all(ln["lane"] in self.m.detector_of_lane for ln in self.m.lanes[p]
                                                                if ln["cars_allowed"]) else "detector rule on the lane's cars"})
                self.queue_log.append({"time_s": t, "closure": e["id"], "before": q})
            for pid, x in self.extra.items():
                for key in ("tracker", "target"):
                    if x.get(key):
                        x[key].step(self.truth, t, gone, tele)
            self.link_msgs = []
            self.replay_due(t)
            self.closure_requests_due(t)
            for pid in sorted(self.open):
                if self.open[pid] and self.extra[pid]["t_request"] < t:
                    ctx = self.device_context_now(pid, t)
                    if ctx is not None:
                        self.link_msgs.append({"type": "device_update", "time_s": t, "prompt_id": pid,
                                               "device_context": ctx})
            for s in self.subs:
                if (t - self.begin) % s["period_s"] == 0:
                    msg = {"type": "observation", "time_s": t, "subscription_id": s["id"], "source": DETECTORS,
                           "records": self.detector_records(s["detectors"], t)}
                    self.deliver_observation(msg, "push", t)
                    self.link_msgs.append(msg)
            self.link.send({"type": "step", "time_s": t, "messages": self.link_msgs})
            while True:
                msg = self.link.recv()
                if msg.get("time_s") != t:
                    self.protocol.append({"time_s": t, "problem": f"message for {msg.get('time_s')} during {t}",
                                          "type": msg.get("type")})
                ty = msg.get("type")
                if ty == "done":
                    break
                if ty == "pull":
                    if msg.get("source") == STAND_IN:
                        recs = self.stand_in_records(msg.get("road_pieces", []), t)
                    elif msg.get("source") == DETECTORS:
                        recs = self.detector_records(msg.get("detectors", []), t)
                    else:
                        recs = []
                        self.protocol.append({"time_s": t, "problem": f"pull from unknown source {msg.get('source')}"})
                    ans = {"type": "observation", "time_s": t, "in_reply_to": msg.get("pull_id"),
                           "source": msg.get("source"), "records": recs}
                    self.deliver_observation(ans, "pull", t)
                    self.link.send(ans)
                elif ty == "reply":
                    self.on_reply(msg, t)
                elif ty == "log":
                    if msg.get("prompt_id") in self.extra:
                        self.extra[msg["prompt_id"]]["logs"].append(msg)
                elif ty == "dt_message":
                    self.dt_messages.append(msg)
                elif ty == "subscribe":
                    self.subscribe(msg)
                else:
                    self.protocol.append({"time_s": t, "problem": f"unknown message type {ty}"})
        self.wall_s = time.perf_counter() - t_wall
        self.link.send({"type": "end", "time_s": self.end})
        traci.close()
        self.link.close()
        if self.proc:
            try:
                self.proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.obs_log.close()

    # ------------------------------------------------------------------ records
    def finish(self):
        cfg = self.cfg
        out_recs = []
        for req in self.requests_sent:
            pid = req["prompt_id"]
            rec, x = self.records[pid], self.extra[pid]
            cat = x["category"]
            dl = rec["deadline"]
            tr = x.get("tracker")
            if x["moment"] == "before departure":
                true_m = dl["moment_in_baseline_s"]
            else:
                true_m = tr.moment if tr and tr.moment is not None else None
            if dl.get("moment_in_baseline_s") is None:
                dl["moment_in_baseline_s"] = true_m if true_m is not None else self.end   # drawn in this run: the run itself
            dl["true_moment_s"] = true_m if true_m is not None else self.end
            deadline_for_met = dl["moment_in_baseline_s"] if (cat == 1) else dl["true_moment_s"]
            d = x["delivery_s"]
            # a reply sent in the pause at second d comes before SUMO moves from d to d+1, which it stamps d
            dl["met"] = d is not None and d <= deadline_for_met
            logs = x["logs"]
            snapshot = next((lg.get("snapshot") for lg in reversed(logs) if lg.get("snapshot")), None)
            rec["workflow"] = {"system": self.system_name, "delivery_s": d,
                               "llm_calls": [c for lg in logs for c in lg.get("llm_calls", [])],
                               "calls": [c for lg in logs for c in lg.get("calls", [])],
                               "snapshot": snapshot,
                               "context_at_request": x.get("check_context")}
            rep = x["reply"]
            rec["reply"] = None if rep is None else {"fields": rep.get("fields"), "text": rep.get("text"),
                                                     "way": rep.get("way"), "format_errors": x.get("reply_errors")}
            if cat == 1:
                secs = SC.asked_sections(self.m, rec)
                true_secs = x.get("true_at_delivery")
                old = x.get("true_old")
                plain = [{"street": s["street"], "from_cross": s["from_cross"], "to_cross": s["to_cross"], "open": True,
                          "state": "free", "queue_m": 0.0, "queue": False, "event": "none"} for s in secs]
                dtk = SC.dt_facts(self.m, self.facts, secs, snapshot) if rep else None
                rec["references"] = {"sections": len(secs),
                                     "true_at_delivery": true_secs, "plain_map": plain,
                                     "true_600s_before_delivery": old, "dt_knowledge": dtk}
                if rep is None or not secs:
                    rec["labels"] = None
                    rec["scores"] = {"replied": rep is not None, "deadline_met": dl["met"],
                                     "note": None if secs else "no section by the naming rule (D34): nothing to score"}
                else:
                    fs = SC.fact_set
                    rec["labels"] = {"the state makes no difference": fs(true_secs) == fs(plain),
                                     "the age makes no difference": old is not None and fs(true_secs) == fs(old)}
                    sc = SC.score_road_state(true_secs, rep.get("fields"))
                    sc["deadline_met"] = dl["met"]
                    sc["text"] = SC.text_agreement_road_state(rep)
                    sc["references_against_truth"] = {
                        "plain_map": SC.f1(fs(plain), fs(true_secs))["f1"],
                        "true_600s_before": SC.f1(fs(old), fs(true_secs))["f1"] if old else None,
                        "dt_knowledge": SC.f1(fs(dtk), fs(true_secs))["f1"] if dtk else None}
                    rec["scores"] = sc
                rec["adoption"] = {"outcome": "nothing to adopt: category 1 is read-only (D7)"}
            elif cat == 6:
                sc = x.get("score6") or {"replied": False, "failure": "no reply"}
                refs = x.get("refs6")
                if refs is not None and snapshot and x.get("pos_at_delivery"):
                    refs["best_dt_knowledge"] = SC.dt_best_way(self.m, snapshot, x["pos_at_delivery"]["piece"],
                                                               rec["intent"]["destination_road_piece"],
                                                               float(self.sc["min_speed_mps"]))
                if refs is not None:
                    refs["true_facts_at_delivery"] = x.get("true_facts6")
                rec["references"] = refs
                rec["labels"] = x.get("labels6")
                sc = dict(sc)
                sc.pop("full_way", None)
                sc["deadline_met"] = dl["met"]
                if rep is not None:
                    sc["text"] = SC.text_agreement_closure(rep)
                tg = x.get("target")
                realised = None
                if tg is not None:
                    realised = {"reached_destination_s": tg.moment if tg.how == "passed" else None,
                                "how": tg.how or "still on the way at the end of the run",
                                "travel_time_from_request_s": (tg.moment - x["t_request"]) if tg.how == "passed" else None}
                ad = x.get("adoption") or {"outcome": "no reply: nothing to adopt"}
                ad["realised"] = realised
                rec["adoption"] = ad
                rec["scores"] = sc
            out_recs.append(rec)
        with open(os.path.join(self.out, "requests.jsonl"), "w", encoding="utf-8") as f:
            for r in self.requests_sent:
                f.write(dumps(r) + "\n")
        with open(os.path.join(self.out, "records.jsonl"), "w", encoding="utf-8") as f:
            for r in out_recs:
                f.write(dumps(r) + "\n")
        for name, rows in (("teleports.jsonl", self.teleports), ("closure-queues.jsonl", self.queue_log),
                           ("protocol-problems.jsonl", self.protocol), ("dt-messages.jsonl", self.dt_messages),
                           ("skipped-moments.jsonl", self.skipped6)):
            with open(os.path.join(self.out, name), "w", encoding="utf-8") as f:
                for r in rows:
                    f.write(dumps(r) + "\n")
        rec_errors = {r["prompt_id"]: validate(r, self.rec_schema) for r in out_recs}
        rec_errors = {k: v for k, v in rec_errors.items() if v}
        by_cat = {}
        for r in out_recs:
            c = r["identity"]["category"]
            b = by_cat.setdefault(str(c), {"requests": 0, "replied": 0, "deadline_met": 0, "deadline_missed": 0,
                                           "adopted": 0, "controls": 0})
            b["requests"] += 1
            b["replied"] += r["reply"] is not None
            b["deadline_met"] += bool(r["deadline"]["met"])
            b["deadline_missed"] += not r["deadline"]["met"]
            b["adopted"] += str((r.get("adoption") or {}).get("outcome", "")).startswith("adopted")
            b["controls"] += any(dr["field"] == "asker" and dr["values"].get("control") for dr in r["draw_record"])
        summary = {"run_id": self.run_id, "system": self.system_name, "simulation_seed": self.seed,
                   "window_s": [self.begin, self.end], "requests_per_category": by_cat,
                   "events": len(self.events), "category_6_moments_with_no_eligible_car": len(self.skipped6),
                   "observations_delivered": self.obs_count, "observation_bits_total": self.cost_bits,
                   "teleports": len(self.teleports), "protocol_problems": len(self.protocol),
                   "records_not_in_schema": rec_errors, "dt_messages": len(self.dt_messages)}
        with open(os.path.join(self.out, "summary.json"), "w", encoding="utf-8") as f:
            f.write(json.dumps(summary, ensure_ascii=False, indent=1) + "\n")
        info = {"wall_s": self.wall_s, "sumo_command": self.sumo_cmd, "system_command": self.system_cmd,
                "test_bench_pid": os.getpid(), "system_pid": self.proc.pid if self.proc else None,
                "system_exit": self.proc.returncode if self.proc else None, "config": cfg}
        with open(os.path.join(self.out, "run-info.json"), "w", encoding="utf-8") as f:
            f.write(json.dumps(info, ensure_ascii=False, indent=1, default=str) + "\n")
        return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--system-cmd", default=None)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    with open(a.config, "rb") as f:
        cfg = tomllib.load(f)
    out = os.path.abspath(a.out or path(cfg["run"]["out"]))
    if os.path.exists(out):
        shutil.rmtree(out)
    os.makedirs(out)
    shutil.copy(a.config, os.path.join(out, "run-config.toml"))
    b = Bench(cfg, out, a.system_cmd)
    b.prepare()
    b.handshake()
    b.start_sumo()
    b.run()
    print(json.dumps(b.finish(), ensure_ascii=False))


if __name__ == "__main__":
    main()
