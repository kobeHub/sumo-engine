"""The DT stub: the simplest program on our system's side of the interface, to test the test bench.

    uv run --isolated --no-project python -m dt_stub --config dt_stub/configs/<x>.toml   (from the folder root; port from TEST_BENCH_PORT)

It is not a DT and not a design proposal. It knows the world only through the interface: the map bundle at the
start, the requests and device updates, and the observations it pulls or is pushed. Python standard library only;
it imports no TraCI, libsumo or sumolib, and no code of the test bench. Every record calls it the DT stub.

  category 1: pulls the stand-in source for the asked street at the request, waits answer_after_s, and fills the
              reply fields from that pull.
  category 6: pulls the stand-in source for the streets of its navigation at the request; after answer_after_s
              answers "keep my way", or (closure_policy) the shortest way by length on the map from the end of
              its current section that avoids the road pieces reported closed.
"""
import argparse
import hashlib
import heapq
import json
import os
import re
import socket
import sys
import tomllib

NAME = "DT stub"
STAND_IN = "stand-in: true state of road pieces, not a sensor"
DETECTORS = "lane-area detectors of the scenario"


def dumps(o):
    return json.dumps(o, ensure_ascii=False, separators=(",", ":"))


def clock(t):
    t = int(t)
    return f"{t // 3600:02d}:{t % 3600 // 60:02d}:{t % 60:02d}"


class Stub:
    def __init__(self, cfg):
        self.c = cfg["dt_stub"]
        self.wait = int(self.c["answer_after_s"])
        self.pending = []           # (reply second, prompt id)
        self.req, self.ctx, self.pulled, self.calls = {}, {}, {}, {}
        self.n_pull = 0

    # ---------------------------------------------------------------- link
    def connect(self, port):
        self.s = socket.create_connection(("127.0.0.1", port))
        self.s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.rf = self.s.makefile("r", encoding="utf-8", newline="\n")
        self.wf = self.s.makefile("w", encoding="utf-8", newline="\n")

    def send(self, m):
        self.wf.write(dumps(m) + "\n")
        self.wf.flush()

    def recv(self):
        line = self.rf.readline()
        if not line:
            raise ConnectionError("the test bench closed the connection")
        return json.loads(line)

    # ---------------------------------------------------------------- map
    def load_map(self, start):
        p = start["map"]["file"]
        data = open(p, "rb").read()
        if hashlib.sha256(data).hexdigest() != start["map"]["sha256"]:
            sys.exit("the map file differs from the one the test bench announced")
        self.map_sha = start["map"]["sha256"]
        mp = json.loads(data)
        self.pieces = {r["id"]: r for r in mp["road_pieces"]}
        self.streets = mp["streets"]
        self.names = sorted(self.streets, key=lambda s: (-len(s), s))

    def street_in(self, text):
        for s in self.names:
            if re.search(r"(?<!\w)" + re.escape(s) + r"(?!\w)", text):
                return s
        return None

    # ---------------------------------------------------------------- the loop
    def run(self, port):
        self.connect(port)
        self.send({"type": "hello", "time_s": None, "system": NAME, "system_config": self.config_name})
        start = self.recv()
        self.load_map(start)
        sub = self.c.get("subscription", {})
        if self.c["mode"] != "never reply" and sub.get("detectors", "none") != "none":
            self.send({"type": "subscribe", "time_s": start["time_s"], "subscription_id": "stub-detectors",
                       "source": DETECTORS, "detectors": sub["detectors"], "period_s": int(sub["period_s"])})
        self.send({"type": "ready", "time_s": start["time_s"], "map_sha256": self.map_sha})
        while True:
            m = self.recv()
            if m["type"] == "end":
                break
            t = m["time_s"]
            if self.c["mode"] != "never reply":
                for x in m["messages"]:
                    if x["type"] == "request":
                        self.on_request(x["request"], t)
                    elif x["type"] == "device_update":
                        self.ctx[x["prompt_id"]] = x["device_context"]
                due = sorted(p for p in self.pending if p[0] <= t)
                self.pending = [p for p in self.pending if p[0] > t]
                for _, pid in due:
                    self.answer(pid, t)
            self.send({"type": "done", "time_s": t})
        mods = sorted(k for k in sys.modules if k.split(".")[0] in ("traci", "libsumo", "sumolib"))
        print(json.dumps({"dt_stub_pid": os.getpid(), "sumo_modules_loaded": mods}), flush=True)

    def pull(self, pieces, t, pid):
        self.n_pull += 1
        pull_id = f"pull-{self.n_pull}"
        self.send({"type": "pull", "time_s": t, "pull_id": pull_id, "source": STAND_IN, "road_pieces": pieces})
        ans = self.recv()
        if ans.get("in_reply_to") != pull_id:
            sys.exit(f"expected the answer to {pull_id}, got {ans.get('type')}")
        self.calls.setdefault(pid, []).append({"time_s": t, "name": "pull", "arguments": {"source": STAND_IN,
                                               "road_pieces": len(pieces)}, "records": len(ans["records"])})
        return ans["records"]

    def on_request(self, r, t):
        pid = r["prompt_id"]
        self.req[pid] = r
        self.ctx[pid] = r["device_context"]
        if r["category"] == 1:
            self.sections_for(pid)
            pieces = sorted({p for s in self.req[pid]["_sections"] for p in s["road_pieces"]})
        elif r["category"] == 6:
            nav = r["device_context"].get("navigation") or {}
            names = set(nav.get("streets") or [])
            if r["device_context"]["position"]["street"]:
                names.add(r["device_context"]["position"]["street"])
            pieces = sorted(p for s in names if s in self.streets for p in self.streets[s]["road_pieces"])
        else:
            pieces = []
        self.pulled[pid] = {x["road_piece"]: x for x in self.pull(pieces, t, pid)} if pieces else {}
        self.pending.append((t + self.wait, pid))

    def sections_for(self, pid):
        r = self.req[pid]
        text = r["request_text"]
        mt = re.search(r" towards (.+?)\?$", text)
        mb = re.search(r" between (.+?) and (.+?)\?$", text)
        head = text[:min(m.start() for m in (mt, mb) if m)] if (mt or mb) else text
        street = self.street_in(head)
        secs = []
        if street:
            chains = self.streets[street]["inside_cell"]
            for ch in chains:
                for s in ch["sections"]:
                    if mb and not (s["from_cross"] == mb.group(1) and s["to_cross"] == mb.group(2)):
                        continue
                    if mt and ch["towards"] != mt.group(1):
                        continue
                    secs.append({"street": street, **s})
        r["_sections"] = secs

    # ---------------------------------------------------------------- replies
    def word(self, ratio):
        w = self.c["state_words"]
        return "free" if ratio >= w["free_min_ratio"] else ("slow" if ratio >= w["slow_min_ratio"] else "jammed")

    def answer(self, pid, t):
        r = self.req[pid]
        obs = self.pulled.get(pid, {})
        if r["category"] == 1:
            fields, text, way = self.answer_road(r, obs)
        elif r["category"] == 6:
            fields, text, way = self.answer_closure(pid, r, obs, t)
        else:
            return
        msg = {"type": "reply", "time_s": t, "prompt_id": pid, "fields": fields, "text": text}
        if way:
            msg["way"] = way
        self.send(msg)
        self.send({"type": "log", "time_s": t, "prompt_id": pid, "system": NAME, "llm_calls": [],
                   "calls": self.calls.get(pid, []),
                   "snapshot": {"at_s": t, "system": NAME,
                                "road_pieces": [obs[p] for p in sorted(obs)], "detectors": [],
                                "events_known": [{"road_piece": p, "kind": "road closed", "observed_at_s": o["observed_at_s"]}
                                                 for p, o in sorted(obs.items()) if o.get("open") is False],
                                "ways_considered": [way] if way else []}})

    def answer_road(self, r, obs):
        secs = []
        for s in r["_sections"]:
            T = T0 = 0.0
            jams, is_open = [0.0], True
            for p in s["road_pieces"]:
                o, info = obs.get(p, {}), self.pieces[p]
                v = o.get("mean_speed_mps") or info["speed_limit_mps"]
                T += info["length_m"] / max(v, 0.5)
                T0 += info["length_m"] / info["speed_limit_mps"]
                jams += [ln["jam_m"] for ln in o.get("lanes", [])]
                is_open &= o.get("open", True)
            q = round(max(jams))
            secs.append({"street": s["street"], "from_cross": s["from_cross"], "to_cross": s["to_cross"],
                         "open": is_open, "state": self.word(T0 / T if T else 1.0), "queue_m": q,
                         "event": "none" if is_open else "road closed"})
        text = " ".join(f"{s['street']} from {s['from_cross']} to {s['to_cross']}: "
                        f"{'open' if s['open'] else 'closed'}, {s['state']}, queue {s['queue_m']} m." for s in secs) \
            or "I could not find that street in the cell."
        return {"sections": secs}, text, None

    def shortest(self, start, goals, banned):
        dist, prev, heap = {start: 0.0}, {}, [(0.0, start)]
        while heap:
            d, e = heapq.heappop(heap)
            if e in goals:
                p = [e]
                while e in prev:
                    e = prev[e]
                    p.append(e)
                return d, p[::-1]
            if d > dist[e]:
                continue
            for f in self.pieces[e]["next"]:
                if f in banned:
                    continue
                nd = d + self.pieces[f]["length_m"]
                if nd < dist.get(f, float("inf")):
                    dist[f], prev[f] = nd, e
                    heapq.heappush(heap, (nd, f))
        return None, None

    def answer_closure(self, pid, r, obs, t):
        ctx = self.ctx.get(pid) or r["device_context"]
        nav = ctx.get("navigation") or {}
        closed = {p for p, o in obs.items() if o.get("open") is False}
        where = None
        for s in nav.get("streets", []):
            if any(self.pieces[p]["street"] == s for p in closed):
                where = s
                break
        blocked = where is not None
        pos = ctx["position"]
        # "here": the end of the section the phone reports (street, from, towards); the car is on it or before it
        cands = [s for ch in self.streets.get(pos["street"] or "", {}).get("inside_cell", []) for s in ch["sections"]
                 if s["to_cross"] == pos["towards"]]
        best = [s for s in cands if s["from_cross"] == pos["from"]] or cands
        start = best[0]["road_pieces"][-1] if best else None
        goals = {p for p, i in self.pieces.items() if i["place"] and i["place"] == nav.get("destination")}
        way, way_len = None, None
        if start and goals:
            way_len, way = self.shortest(start, goals, closed)
        eta = t
        if way:
            eta = t + round(sum(self.pieces[p]["length_m"] / self.pieces[p]["speed_limit_mps"] for p in way))
        policy = self.c["closure_policy"]
        if blocked and policy == "shortest way avoiding reported closures" and way:
            way_msg = {"way_id": f"stub-{pid}-1", "road_pieces": way}
            fields = {"blocked_ahead": True, "where": where, "way": way_msg["way_id"], "expected_arrival": clock(eta)}
            text = f"{where} is closed ahead. Take the way {way_msg['way_id']}; you should arrive at {clock(eta)}."
            return fields, text, way_msg
        fields = {"blocked_ahead": blocked, "where": where, "way": "keep my way", "expected_arrival": clock(eta)}
        text = (f"{where} is closed ahead. " if blocked else "Nothing blocks your way ahead. ") + \
               f"Keep your way; you should arrive at {clock(eta)}."
        return fields, text, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--port", type=int, default=None)
    a = ap.parse_args()
    with open(a.config, "rb") as f:
        cfg = tomllib.load(f)
    d = Stub(cfg)
    d.config_name = os.path.relpath(os.path.abspath(a.config))
    d.run(a.port or int(os.environ["TEST_BENCH_PORT"]))


if __name__ == "__main__":
    main()
