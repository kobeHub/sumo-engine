"""Events of a run (category 6 for now: a road closed in one direction), and the askers drawn in the run.

Placement and starts follow the assumption of D31: road pieces inside the cell weighted by their traffic in the
baseline run, starts seeded within the window, durations from a range in the run config. Cars that do not ask
learn of a closure only where its rerouter is declared: the road pieces that lead into the closed piece. The
closure forbids every vehicle class (disallow="all"), or cars with no way round would ignore it.

Who asks (D26, assumed): a fixed number of requests per closure at seeded moments after its start, one car drawn
uniformly among those eligible at that second, plus a share of control requests with no event. The wording,
device context and hidden record reuse the rules of build_dataset.py (prompt dataset version 1).
"""
import bisect
import random

from .cellmap import BD
from .common import seed_of


def baseline_passages(trips, inside, w0, w1):
    """Cars that left each inside road piece within [w0, w1) in the baseline run."""
    count = {}
    for trip in trips:
        for p, x in zip(trip.route, trip.exits):
            if p in inside and w0 <= x < w1:
                count[p] = count.get(p, 0) + 1
    return count


def draw_schedule(cfg, cmap, trips, sim_seed):
    c = cfg["closures"]
    w0, w1 = int(c["window_begin_s"]), int(c["window_end_s"])
    rng = random.Random(seed_of(sim_seed, c["seed"], "closures"))
    count = baseline_passages(trips, cmap.inside, w0, w1)
    # a closure needs a street name (the reply names where) and pieces leading into it (where its sign stands)
    cand = sorted(p for p in count if cmap.name[p] and cmap.pred.get(p))
    weights = [count[p] for p in cand]
    cum = []
    tot = 0
    for w in weights:
        tot += w
        cum.append(tot)
    events, tries = [], 0
    while len(events) < int(c["count"]) and tries < 1000:
        tries += 1
        u = rng.randrange(tot)
        k = bisect.bisect_right(cum, u)
        piece = cand[k]
        dur = rng.randint(int(c["duration_min_s"]), int(c["duration_max_s"]))
        start = rng.randint(w0, w1 - dur)
        if any(e["road_pieces"][0] == piece and not (start >= e["end_s"] or start + dur <= e["start_s"]) for e in events):
            continue
        events.append({"id": "", "kind": "road closed", "road_pieces": [piece], "street": cmap.name[piece],
                       "lanes": [ln["lane"] for ln in cmap.lanes[piece]],
                       "start_s": start, "end_s": start + dur,
                       "made_in_sumo": {"how": "rerouter with closingReroute disallow=\"all\" over [start, end)",
                                        "rerouter_on": sorted(cmap.pred[piece])},
                       "placed_by": {"rule": "inside road pieces with a street name and pieces leading into them, "
                                             "weighted by the cars that left them in the window of the baseline run "
                                             "(assumed, D31)", "weight": count[piece], "weight_total": tot,
                                     "draw": u, "candidates": len(cand)},
                       "report_to_dt": "none: no report is sent; the DT may see the closure only in the observations"})
    events.sort(key=lambda e: (e["start_s"], e["road_pieces"][0]))
    for n, e in enumerate(events, 1):
        e["id"] = f"closure-{n:02d}"
    return events


def write_additional(events, out_file):
    with open(out_file, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n'
                '<!-- the closures of one test bench run; written by testbench/closures.py -->\n<additional>\n')
        for e in events:
            f.write(f'    <rerouter id="{e["id"]}" edges="{" ".join(e["made_in_sumo"]["rerouter_on"])}" probability="1">\n'
                    f'        <interval begin="{e["start_s"]}" end="{e["end_s"]}">\n'
                    f'            <closingReroute id="{e["road_pieces"][0]}" disallow="all"/>\n'
                    f'        </interval>\n    </rerouter>\n')
        f.write("</additional>\n")


def active(events, t):
    """Closures in force in the state of second t. The rerouter closes the lanes during the step from start_s to
    start_s + 1 and opens them during the step from end_s to end_s + 1, so in the state of second t a closure
    holds for start_s < t <= end_s (the test bench checks this against SUMO's lane permissions in every run)."""
    return [e for e in events if e["start_s"] < t <= e["end_s"]]


def closed_pieces(events, t):
    return {p for e in active(events, t) for p in e["road_pieces"]}


def ask_moments(cfg, events, sim_seed):
    """(second, closure id or None for a control) of every request of category 6, in time order."""
    a = cfg["closure_ahead"]
    rng = random.Random(seed_of(sim_seed, a["seed"], "moments"))
    out = []
    for e in events:
        span = min(int(a["ask_window_s"]), e["end_s"] - e["start_s"] - 1)
        for _ in range(int(a["requests_per_closure"])):
            out.append((e["start_s"] + rng.randint(1, span), e["id"]))
    n_ctrl = round(float(a["control_share"]) * len(out) / max(1e-9, 1 - float(a["control_share"])))
    w0, w1 = int(cfg["closures"]["window_begin_s"]), int(cfg["closures"]["window_end_s"])
    for _ in range(n_ctrl):
        out.append((rng.randint(w0, w1 - 1), None))
    out.sort(key=lambda x: (x[0], x[1] or ""))
    return out


class Asker6:
    """Draws the askers of category 6 at their moments, on the true state of that second."""

    def __init__(self, cfg, cmap, templates, sim_seed):
        self.cfg, self.m = cfg, cmap
        self.a = cfg["closure_ahead"]
        self.rng = random.Random(seed_of(sim_seed, self.a["seed"], "askers"))
        self.templates = templates
        self.asked = set()
        self.n = 0
        self.beyond = float(cfg["destination"]["beyond_border_m"])
        self.sim_seed = sim_seed

    def way_round_index(self, route, i, c, closed, dest):
        """The last index k in [i, c-1] such that from the end of route[k] a path to the destination avoids the
        closed pieces (a graph check without them). None when there is none."""
        for k in range(c - 1, i - 1, -1):
            if self.m.reachable(route[k], dest, closed):
                return k
        return None

    def candidates(self, traci, truth, t, events, closure_id):
        m = self.m
        closed = closed_pieces(events, t)
        act = {e["id"]: e for e in active(events, t)}
        out = []
        for v in sorted(truth.veh):
            if v in self.asked:
                continue
            if truth.road(v) in (None, ""):
                continue
            route = list(traci.vehicle.getRoute(v))
            piece, i = truth.current_piece(v, route)
            if piece is None or piece not in m.inside or i >= len(route) - 1:
                continue
            if traci.vehicle.getTypeID(v) != self.cfg["run"]["car_type"]:
                continue
            trip = BD.Trip(v, None, None, route, None)
            d, beyond_m = BD.destination(m.cell, trip, i, self.beyond)
            ahead = route[i + 1:d + 1]
            crossed = [eid for eid, e in act.items() if any(p in e["road_pieces"] for p in ahead)]
            b = BD.block_end(m.cell, trip, i)
            if closure_id is None:
                if crossed:
                    continue
                out.append({"v": v, "route": route, "i": i, "d": d, "beyond_m": beyond_m, "b": b, "events": [],
                            "deadline": {"rule": "the car ends its trip" if b == len(route) - 1 else "the car leaves the cell",
                                         "index": b}})
                continue
            if closure_id not in crossed:
                continue
            e = act[closure_id]
            c = min(k for k in range(i + 1, d + 1) if route[k] in e["road_pieces"])
            k = self.way_round_index(route, i, c, closed, route[d])
            if k is None:
                continue
            if b < k:
                dl = {"rule": "the car leaves the cell", "index": b}
            else:
                dl = {"rule": "the last junction with a way round", "index": k}
            out.append({"v": v, "route": route, "i": i, "d": d, "beyond_m": beyond_m, "b": b, "events": sorted(crossed),
                        "closure_index": c, "deadline": dl})
        return out

    def draw(self, traci, truth, t, events, closure_id, run_id, ask_seed):
        """One request at second t, or a skip record when no car is eligible."""
        m = self.m
        cands = self.candidates(traci, truth, t, events, closure_id)
        if not cands:
            return None, {"time_s": t, "closure": closure_id, "eligible": 0}
        u = self.rng.randrange(len(cands))
        x = cands[u]
        v, route, i, d = x["v"], x["route"], x["i"], x["d"]
        self.asked.add(v)
        trip = BD.Trip(v, None, None, route, None)
        dest = m.place(route[d])
        closed = closed_pieces(events, t)
        here = m.name[route[i]] or None
        draws = [{"field": "asker",
                  "rule": ("uniform over the cars on the way, on a road piece inside the cell that is not the last of "
                           "their trip, whose way ahead up to the destination crosses the closure, which is active, and "
                           "which have not passed the last junction with a way round; at a seeded moment after the "
                           "closure starts (assumed, D26)") if closure_id else
                          ("control: uniform over the cars on the way, on a road piece inside the cell that is not the "
                           "last of their trip, whose way ahead up to the destination crosses no active event, at a "
                           "seeded moment in the window (assumed, D26)"),
                  "from": "the run itself",
                  "values": {"closure": closure_id, "control": closure_id is None, "eligible": len(cands), "draw": u,
                             "one request per car in this category": True},
                  "recheck_by_engine": False},
                 {"field": "destination",
                  "rule": ("the trip's last road piece if it does not leave the cell after the request; else the road "
                           f"piece on which the distance driven beyond the border reaches {self.beyond:g} m (D21), or the "
                           "last piece; named \"street at cross street\" (assumed, D34); build_dataset.py, destination()"),
                  "from": "scenario files (cell net) and the run itself (the car's route at the request)",
                  "values": {"road_piece": route[d], "route_index": d, "metres_beyond_border": x["beyond_m"],
                             "place": dest},
                  "recheck_by_engine": False}]
        # the claimed street (assumed, D25): true with the share of the run config, else a street ahead with no event
        ahead_streets = []
        for p in route[i + 1:d + 1]:
            s = m.name[p]
            if s and s != here and s not in ahead_streets:
                ahead_streets.append(s)
        event_streets = {m.name[p] for p in closed if m.name[p]}
        false_claims = [s for s in ahead_streets if s not in event_streets]
        claim = None
        want_true = closure_id is not None and self.rng.random() < float(self.a["claim_true_share"])
        if want_true:
            e = next(e for e in events if e["id"] == closure_id)
            claim = {"street": e["street"], "true": True}
        elif false_claims:
            claim = {"street": false_claims[self.rng.randrange(len(false_claims))], "true": False}
        if claim:
            claim["road_pieces"] = sorted(m.cell.pieces_of[claim["street"]])
        draws.append({"field": "road_claim",
                      "rule": "with the share claim_true_share, the street of the closure on the car's way (a true "
                              "claim); otherwise a named street on the way ahead with no active event, other than the "
                              "street the car is on, uniform (a false claim) (assumed, D25)",
                      "from": "the run itself", "values": {"true_wanted": want_true, "false_candidates": false_claims,
                                                           "drawn": claim["street"] if claim else None},
                      "recheck_by_engine": False})
        usable = {"06-1", "06-2", "06-3"}
        if here:
            usable.add("06-4")
        if claim:
            usable.add("06-5")
            if dest:
                usable.add("06-6")
        options = [tp for tp in self.templates if tp["id"] in usable]
        tpl = options[self.rng.randrange(len(options))]
        draws.append({"field": "template", "rule": "uniform over the templates of the category whose fields can be "
                      "filled for this asker at this moment (assumed, D25)", "from": "seeded draw",
                      "values": {"usable": [o["id"] for o in options], "drawn": tpl["id"]}, "recheck_by_engine": False})
        fields = {}
        if "current_road" in tpl["fields"]:
            fields["current_road"] = here
        if "road_claim" in tpl["fields"]:
            fields["road_claim"] = claim["street"]
        if "destination" in tpl["fields"]:
            fields["destination"] = dest["name"]
        text = BD.fill(tpl["text"], fields)
        ctx = device_context(m, trip, i, t, d)
        self.n += 1
        pid = f"06-on-the-way-{self.n:03d}"
        dl = x["deadline"]
        k = dl["index"]
        request = {"prompt_id": pid, "category": 6, "mode": "user request", "request_time_s": t,
                   "request_text": text, "device_context": ctx}
        record = {"prompt_id": pid,
                  "identity": {"dataset_version": "test bench run", "run_id": run_id, "simulation_seed": self.sim_seed,
                               "draw_seed": ask_seed, "category": 6, "mode": "user request",
                               "request_moment": "on the way"},
                  "wording": {"template_id": tpl["id"], "fields": fields, "text": text},
                  "asker": {"vehicle_id": v, "user_state": "driving", "request_time_s": t, "road_piece": route[i],
                            "route_index": i, "device_context": ctx},
                  "intent": {**({"current_street": here} if here else {}),
                             **({"road_claim": claim} if "road_claim" in tpl["fields"] else {}),
                             "way": route[i:d + 1], "destination_road_piece": route[d]},
                  "deadline": {"rule": dl["rule"], "junction": m.cell.to[route[k]], "road_piece": route[k],
                               "moment_in_baseline_s": None},
                  "events": x["events"],
                  "draw_record": draws}
        return (request, record, {"route": route, "i": i, "d": d, "deadline_index": k}), None


def device_context(m, trip, i, t, d, moment="on the way"):
    """Device context by the rules of build_dataset.py (Builder.context and Builder.navigation, called as they are)."""
    holder = type("Holder", (), {})()
    holder.cell = m.cell
    dest = m.place(trip.route[d]) if d is not None else None
    nav = BD.Builder.navigation(holder, trip, i, d, dest)
    return BD.Builder.context(holder, trip, i, t, moment, nav)
