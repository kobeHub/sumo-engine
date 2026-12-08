"""Browser <-HTTP/WS-> this server <-TraCI/TCP-> headless SUMO.

TraCI is not thread-safe and SUMO accepts one controlling client, so a single
thread owns the connection. HTTP/WS handlers only enqueue commands; the sim
thread applies them between steps and pushes state to all WebSocket clients.

Vehicle and traffic-light values come from TraCI subscriptions, so each step
costs one round trip no matter how many vehicles exist (LuST peaks at ~5k).

The scenario is whatever SUMO_CFG names. The folders under /scenarios are
mounted read-only, so the outputs a config declares are sent to SUMO_OUT. A
scenario folder may hold a region-of-interest.json; the page then draws it.
"""
import asyncio, functools, json, os, queue, threading, time, traceback
from pathlib import Path

import sumolib, traci
import traci.constants as tc
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from sumolib.geomhelper import positionAtShapeOffset

from . import geo

# Fallback: the demo grid, the only scenario inside the image. docker-compose.yml
# sets the real default (the Berlin cell), which lives on the /scenarios mount.
SUMO_CFG = os.environ.get("SUMO_CFG", "/scenario/grid.sumocfg")
# Where the output files a scenario declares go (trip info, edge data, ...).
# They are written again from empty at every reload.
SUMO_OUT = os.environ.get("SUMO_OUT", "/tmp/sumo-live")
ROI_FILE = "region-of-interest.json"  # optional, beside the .sumocfg
TRACI_PORT = int(os.environ.get("TRACI_PORT", "8813"))
MAX_FPS = float(os.environ.get("MAX_FPS", "10"))  # cap on state pushes/s
# SUMO_GUI=1 runs sumo-gui (needs DISPLAY + X11 socket, see docker-compose.gui.yml).
# The web UI still drives stepping over TraCI; the GUI window can inspect, pause
# (which holds the web UI's steps), and change things like TLS programs/vehicles.
SUMO_GUI = os.environ.get("SUMO_GUI", "0").lower() in ("1", "true", "yes")
# Optional CARTO basemaps key (https://carto.com/basemaps/apikey). It is sent to
# browsers, so restrict it to this site in the CARTO dashboard.
CARTO_KEY = os.environ.get("CARTO_KEY", "").strip()
STATIC = Path(__file__).parent / "static"
VEH_VARS = [tc.VAR_POSITION, tc.VAR_ANGLE, tc.VAR_SPEED, tc.VAR_TYPE]


def sumo_args() -> list[str]:
    """Options for sumo, the same at the start and at every reload.

    SUMO puts --output-prefix in front of the file name of each output, after
    its folder, and relative output paths start at the folder of the file that
    declares them. A relative prefix that climbs from the config's folder to
    SUMO_OUT therefore moves the outputs there. It holds for outputs declared in
    the config's own folder; one declared from another folder lands elsewhere
    and SUMO says so when it cannot open it.
    """
    os.makedirs(SUMO_OUT, exist_ok=True)
    cfg_dir = os.path.realpath(os.path.dirname(os.path.abspath(SUMO_CFG)))
    prefix = os.path.relpath(os.path.realpath(SUMO_OUT), cfg_dir) + os.sep
    return ["-c", SUMO_CFG, "--output-prefix", prefix]
# Icon kind sent per vehicle: 0 car, 1 van/delivery/truck, 2 bus, 3 two-wheeler.
KIND_BY_CLASS = {"bus": 2, "coach": 2, "trolleybus": 2, "tram": 2, "delivery": 1,
                 "truck": 1, "trailer": 1, "motorcycle": 3, "moped": 3, "bicycle": 3}


class Sim:
    def __init__(self):
        self.cmds: queue.Queue = queue.Queue()
        self.clients: set[WebSocket] = set()
        self.loop: asyncio.AbstractEventLoop | None = None
        self.running, self.delay, self.last, self.sent_at = False, 0.1, {}, 0.0
        self.kinds: dict[str, int] = {}  # vehicle type id -> icon kind
        # Set by opened(): SUMO's version, and the run's first second, its end
        # (-1: the config names none) and whether it is over.
        self.version, self.begin, self.end, self.ended = None, 0.0, -1.0, False

    # ---- sim thread: the only code that touches traci ----
    def run(self):
        try:
            self.last = {"type": "status", "msg": "starting SUMO…"}
            # traci.start spawns `sumo[-gui] --remote-port N` and connects over TCP.
            # --start: the GUI begins in "running" state so TraCI steps aren't held.
            cmd = [sumolib.checkBinary("sumo-gui" if SUMO_GUI else "sumo"), *sumo_args()]
            if SUMO_GUI:
                cmd += ["--start"]
            traci.start(cmd, port=TRACI_PORT)
            self.version = traci.getVersion()[1]
            self.opened()
            self.publish(force=True)
            self.loop_forever()
        except Exception as e:
            traceback.print_exc()
            self.last = {"type": "error", "msg": f"simulation stopped: {e}"}
            self.broadcast(self.last)

    def loop_forever(self):
        steps = 0  # pending single-step requests
        while True:
            # Paused with nothing to do: block until a command arrives.
            if not self.running and steps == 0:
                steps += self.apply(self.cmds.get())
            try:  # then drain anything else queued, without blocking
                while True:
                    steps += self.apply(self.cmds.get_nowait())
            except queue.Empty:
                pass
            if self.running or steps:
                steps = max(0, steps - 1)
                if self.ended:
                    self.running, steps = False, 0
                else:
                    traci.simulationStep()
                    for v in traci.simulation.getDepartedIDList():
                        traci.vehicle.subscribe(v, VEH_VARS)
                    self.check_end()
                    if self.ended:
                        self.running, steps = False, 0
                # While playing flat out, only push ~MAX_FPS frames/s.
                self.publish(force=not self.running)
            if self.running and self.delay:
                time.sleep(self.delay)

    def opened(self):
        """After a start or a reload: SUMO stands at the first second of the run."""
        self.begin, self.end = traci.simulation.getTime(), traci.simulation.getEndTime()
        self.check_end()
        for t in traci.trafficlight.getIDList():
            traci.trafficlight.subscribe(t, [tc.TL_RED_YELLOW_GREEN_STATE])

    def check_end(self):
        """The run is over at the config's end time, or when no vehicle is left or due.

        With a TraCI client SUMO does not stop at the end time by itself (seen on
        1.22.0: it steps on past it for as long as it is asked), so the end is kept here.
        """
        self.ended = (self.end >= 0 and traci.simulation.getTime() >= self.end) \
            or traci.simulation.getMinExpectedNumber() == 0

    def reload(self):
        traci.load(sumo_args())  # drops all subscriptions
        self.opened()

    def apply(self, c: dict) -> bool:
        """Apply one command; return True if it requests a single step."""
        cmd, sock = c.get("cmd"), c.pop("_ws", None)
        if cmd == "inspect":  # read-only, answered to the asking client only
            self.reply(sock, self.inspect(c))
            return False
        try:
            # At the end the engine pauses on the last second. Play or Step there
            # starts the run again from its first second, like a player at the end
            # of a film; nothing restarts by itself.
            if cmd in ("play", "step") and self.ended and traci.simulation.getTime() > self.begin:
                self.reload()
            if cmd == "play": self.running = True
            elif cmd == "pause": self.running = False
            elif cmd == "step": return True
            elif cmd == "delay": self.delay = max(0.0, float(c["value"]))
            elif cmd == "reset":
                self.running = False
                self.reload()
            elif cmd == "vehicle_speed":   # -1 hands control back to SUMO
                traci.vehicle.setSpeed(c["id"], float(c["value"]))
            elif cmd == "scale":  # demand factor for vehicles departing from now on
                traci.simulation.setScale(max(0.0, float(c["value"])))
            elif cmd == "tls_phase":
                traci.trafficlight.setPhase(c["id"], int(c["value"]))
            self.publish(force=True)
        except (traci.TraCIException, KeyError, ValueError) as e:
            self.broadcast({"type": "error", "msg": f"{cmd}: {e}"})
        return False

    def inspect(self, c: dict) -> dict:
        kind, i = c.get("kind"), str(c.get("id"))
        out = {"type": "inspect", "kind": kind, "id": i}
        try:
            if kind == "veh":
                v = traci.vehicle
                out.update(vtype=v.getTypeID(i), road=v.getRoadID(i), lane=v.getLaneID(i),
                           speed=v.getSpeed(i), allowed=v.getAllowedSpeed(i),
                           wait=v.getWaitingTime(i), accWait=v.getAccumulatedWaitingTime(i),
                           dist=v.getDistance(i), depart=v.getDeparture(i),
                           co2=v.getCO2Emission(i), route=list(v.getRoute(i)),
                           routeIdx=v.getRouteIndex(i))
            elif kind == "tls":
                t = traci.trafficlight
                prog = t.getProgram(i)
                logics = t.getAllProgramLogics(i)
                logic = next((l for l in logics if l.programID == prog), logics[0])
                out.update(state=t.getRedYellowGreenState(i), phase=t.getPhase(i),
                           program=prog, nextSwitch=t.getNextSwitch(i) - traci.simulation.getTime(),
                           phases=[[p.state, p.duration] for p in logic.phases])
            else:
                out["gone"] = True
        except traci.TraCIException:
            out["gone"] = True  # vehicle arrived / unknown id
        return out

    def kind(self, vtype: str) -> int:
        k = self.kinds.get(vtype)
        if k is None:
            vc = traci.vehicletype.getVehicleClass(vtype)
            shape = traci.vehicletype.getShapeClass(vtype)
            k = KIND_BY_CLASS.get(vc, KIND_BY_CLASS.get(shape.split("/")[0], 0))
            if vc == "passenger" and shape in ("passenger/van", "delivery"):
                k = 1
            self.kinds[vtype] = k
        return k

    def publish(self, force=False):
        now = time.monotonic()
        if not force and now - self.sent_at < 1 / MAX_FPS:
            return
        self.sent_at = now
        vs = traci.vehicle.getAllSubscriptionResults()
        tls = traci.trafficlight.getAllSubscriptionResults()
        self.last = {
            "type": "state",
            "time": traci.simulation.getTime(),
            "begin": self.begin,
            "end": self.end if self.end >= 0 else None,
            "ended": self.ended,
            "sumo": self.version,
            "running": self.running,
            "delay": self.delay,
            # read back, not cached: Reset reloads it and sumo-gui can change it too
            "scale": traci.simulation.getScale(),
            "vehicles": [[i, round(r[tc.VAR_POSITION][0], 1), round(r[tc.VAR_POSITION][1], 1),
                          round(r[tc.VAR_ANGLE]), round(r[tc.VAR_SPEED], 1),
                          self.kind(r[tc.VAR_TYPE])]
                         for i, r in vs.items()],
            "tls": {t: r[tc.TL_RED_YELLOW_GREEN_STATE] for t, r in tls.items()},
        }
        self.broadcast(self.last)

    def reply(self, sock, msg: dict):
        if sock is not None and self.loop:
            asyncio.run_coroutine_threadsafe(self._send_one(sock, json.dumps(msg)), self.loop)

    async def _send_one(self, sock, text: str):
        try:
            await sock.send_text(text)
        except Exception:
            self.clients.discard(sock)

    def broadcast(self, msg: dict):
        if self.loop:
            asyncio.run_coroutine_threadsafe(self._send_all(json.dumps(msg)), self.loop)

    async def _send_all(self, text: str):
        for ws in list(self.clients):
            try:
                await ws.send_text(text)
            except Exception:
                self.clients.discard(ws)


sim = Sim()
app = FastAPI(title="SUMO controller")
app.add_middleware(GZipMiddleware, minimum_size=1000)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.on_event("startup")
async def startup():
    sim.loop = asyncio.get_running_loop()
    threading.Thread(target=sim.run, daemon=True, name="traci").start()
    # Parse the network off the event loop now, so the first page load is fast.
    asyncio.get_running_loop().run_in_executor(None, _network_json)


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/network")
def network():
    return Response(_network_json(), media_type="application/json")


@functools.cache
def _network_json() -> bytes:
    """Everything static the map draws, in SUMO x/y metres plus the x/y->lon/lat fit.

    edges: [id, road class, lanes, [x,y,x,y,...], street name or ""]
    tls:   {id: {"c": [x,y], "sig": [[x, y, [link indices]], ...]}}  one signal per incoming lane
    stops: [[id, x, y, lines, name]]
    """
    net = sumolib.net.readNet(_net_file(), withPrograms=False)
    (x0, y0), (x1, y1) = net.getBBoxXY()
    r = lambda v: round(v, 1)
    edges = []
    for e in net.getEdges():
        if e.isSpecial():
            continue
        cls = (e.getType() or "").replace("highway.", "").split(".")[0] or "road"
        edges.append([e.getID(), cls, e.getLaneNumber(),
                      [r(c) for p in e.getShape() for c in p], e.getName() or ""])
    tls = {}
    for t in net.getTrafficLights():
        lanes: dict = {}
        for in_lane, _out, idx in t.getConnections():
            lanes.setdefault(in_lane, []).append(idx)
        sig = []
        for lane, idxs in lanes.items():
            sh = lane.getShape()
            (ax, ay), (bx, by) = sh[-2], sh[-1]
            d = max(((bx - ax) ** 2 + (by - ay) ** 2) ** .5, 1e-6)
            back = min(1.5, d / 2)  # just before the stop line
            sig.append([r(bx - (bx - ax) / d * back), r(by - (by - ay) / d * back), sorted(idxs)])
        if net.hasNode(t.getID()):
            cx, cy = net.getNode(t.getID()).getCoord()[:2]
        else:
            cx, cy = (sum(p[0] for p in sig) / len(sig), sum(p[1] for p in sig) / len(sig))
        tls[t.getID()] = {"c": [r(cx), r(cy)], "sig": sig}
    stops = []
    for f in _additional_files():
        for b in sumolib.xml.parse(f, "busStop"):
            try:
                lane = net.getLane(b.lane)
            except Exception:
                continue
            ln = lane.getLength()
            a = float(b.startPos) if b.hasAttribute("startPos") else 0.0
            z = float(b.endPos) if b.hasAttribute("endPos") else ln
            a, z = (ln + a if a < 0 else a), (ln + z if z < 0 else z)
            x, y = positionAtShapeOffset(lane.getShape(), (a + z) / 2)
            stops.append([b.id, r(x), r(y), " ".join((b.getAttributeSecure("lines", "")
                                                       or b.getAttributeSecure("line", "")).split()),
                          b.getAttributeSecure("name", "")])
    return json.dumps({"bbox": [x0, y0, x1, y1], "geo": geo.fit(net), "edges": edges,
                       "tls": tls, "stops": stops}, separators=(",", ":")).encode()


def _additional_files() -> list[str]:
    out = []
    for n in sumolib.xml.parse(SUMO_CFG, "additional-files"):
        out += [str(Path(SUMO_CFG).parent / f.strip()) for f in n.value.split(",") if f.strip()]
    return out


def _net_file() -> str:
    for n in sumolib.xml.parse(SUMO_CFG, "net-file"):
        return str(Path(SUMO_CFG).parent / n.value)
    raise RuntimeError("no net-file in sumocfg")


@app.get("/api/config")
def config():
    cfg = Path(SUMO_CFG)
    return {"cartoKey": CARTO_KEY or None, "scenario": f"{cfg.parent.name}/{cfg.name}",
            "sumo": sim.version}


@app.get("/api/roi")
def roi():
    """The scenario's region of interest, or null when its folder has none.

    The file is passed on as it is and read at each request, so the page shows
    what the scenario's own tool wrote (tools/write_region_of_interest.py); no
    value of it is repeated in this code.
    """
    f = Path(SUMO_CFG).parent / ROI_FILE
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None


@app.get("/api/state")
def state():
    return sim.last


@app.post("/api/cmd")
def command(c: dict):
    sim.cmds.put(c)
    return {"queued": c}


@app.websocket("/ws")
async def ws(sock: WebSocket):
    await sock.accept()
    sim.clients.add(sock)
    if sim.last:
        await sock.send_text(json.dumps(sim.last))
    try:
        while True:
            c = json.loads(await sock.receive_text())
            if isinstance(c, dict):
                c["_ws"] = sock
                sim.cmds.put(c)
    except (WebSocketDisconnect, json.JSONDecodeError):
        sim.clients.discard(sock)
