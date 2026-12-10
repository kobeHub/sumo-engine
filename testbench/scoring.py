"""The scoring program of the test bench: references, labels and scores for categories 1 and 6.

Rules: 02-scope/03-Prompt-specs/00-README.md, Sections 4.2 (rule 4) and 6, and the files of categories 1 and 6.
Everything is computed on the true state at delivery, held only here. The values that the specifications leave
to the run config are in [scoring] of the run config, marked with their decision rows.
"""
import re

from .common import clock


class Facts:
    def __init__(self, cmap, sc):
        self.m = cmap
        self.free_min = float(sc["free_min_ratio"])
        self.slow_min = float(sc["slow_min_ratio"])
        self.min_speed = float(sc["min_speed_mps"])

    def word(self, ratio):
        return "free" if ratio >= self.free_min else ("slow" if ratio >= self.slow_min else "jammed")

    def section(self, sec, speed_of, jam_of_lane, closed, event_kind):
        """Facts of one section by rule 4: closed if one of its pieces is closed in all lanes; speed = length over
        the sum of the pieces' travel times; queue = the longest jam on its lanes."""
        m = self.m
        L = sum(m.length[p] for p in sec["road_pieces"])
        T = sum(m.length[p] / max(speed_of(p), self.min_speed) for p in sec["road_pieces"])
        T0 = sum(m.length[p] / m.speed[p] for p in sec["road_pieces"])
        jams = [jam_of_lane(ln["lane"]) for p in sec["road_pieces"] for ln in m.lanes[p] if ln["cars_allowed"]]
        jams = [j for j in jams if j is not None]
        is_closed = any(p in closed for p in sec["road_pieces"])
        queue = max(jams) if jams else 0.0
        return {"street": sec["street"], "from_cross": sec["from_cross"], "to_cross": sec["to_cross"],
                "open": not is_closed, "state": self.word(T0 / T), "speed_mps": round(L / T, 2),
                "speed_ratio": round(T0 / T, 3), "queue_m": round(queue, 1), "queue": queue > 0,
                "event": event_kind if is_closed else "none"}


def asked_sections(cmap, record):
    a = record["intent"]["asked"]
    street = record["intent"]["street"]
    if "from_cross" in a:
        return [{"street": street, "from_cross": a["from_cross"], "to_cross": a["to_cross"],
                 "road_pieces": a["road_pieces"]}]
    return [{"street": s["street"], "from_cross": s["from_cross"], "to_cross": s["to_cross"],
             "road_pieces": s["road_pieces"]} for s in cmap.sections_of(a["road_pieces"])]


def key(s):
    return (s["street"], s["from_cross"], s["to_cross"])


def fact_set(sections):
    out = set()
    for s in sections:
        k = key(s)
        out |= {(k, "open", s["open"]), (k, "state", s["state"]), (k, "queue", s["queue_m"] > 0),
                (k, "event", s["event"])}
    return out


def f1(stated, true):
    hit = len(stated & true)
    p = hit / len(stated) if stated else None
    r = hit / len(true) if true else None
    f = (2 * p * r / (p + r)) if p and r else 0.0
    return {"precision": p, "recall": r, "f1": f, "stated": len(stated), "true": len(true), "correct": hit}


def score_road_state(true_secs, reply_fields):
    """Category 1: F1 over the facts per asked section and direction; queue error in m. Sections not asked are
    not scored."""
    asked = {key(s): s for s in true_secs}
    stated = [s for s in (reply_fields or {}).get("sections", []) if key(s) in asked]
    unasked = len((reply_fields or {}).get("sections", [])) - len(stated)
    res = f1(fact_set(stated), fact_set(true_secs))
    errs = [s["queue_m"] - asked[key(s)]["queue_m"] for s in stated]
    res["queue_error_m"] = {"mean_signed": sum(errs) / len(errs) if errs else None,
                            "mean_abs": sum(abs(e) for e in errs) / len(errs) if errs else None, "n": len(errs)}
    res["sections_asked"] = len(true_secs)
    res["sections_stated_not_asked"] = unasked
    return res


def agreement(text, numbers, streets):
    """The text only has to agree with the typed fields: every street and number of the fields appears in it."""
    missing = [s for s in streets if s and s not in (text or "")]
    nums = set(re.findall(r"\d+(?:[.:]\d+)*", text or ""))
    missing += [n for n in numbers if n not in nums]
    return {"agrees": not missing, "missing": missing}


def text_agreement_road_state(reply):
    f = reply.get("fields") or {}
    streets, numbers = [], []
    for s in f.get("sections", []):
        streets += [s["street"], s["from_cross"], s["to_cross"]]
        numbers.append(f"{s['queue_m']:g}" if s["queue_m"] else "0")
    return agreement(reply.get("text"), [n for n in numbers if n != "0"], streets)


# ---------------------------------------------------------------- category 6

def way_time(cmap, way, tt):
    return sum(tt[p] for p in way)


def score_closure(cmap, rec, reply, pos, truth_now, truth_old, closed_now, closed_old, plain_tt):
    """Category 6 at delivery. pos = {route, idx (current piece index), raw (SUMO route index), piece}."""
    route, i, piece = pos["route"], pos["idx"], pos["piece"]
    dest = rec["intent"]["destination_road_piece"]
    j_dest = route.index(dest, i) if dest in route[i:] else None
    remaining = route[i:j_dest + 1] if j_dest is not None else None
    # true facts
    first_closed = next((p for p in (remaining or [])[1:] if p in closed_now), None)
    blocked = first_closed is not None
    where = cmap.name[first_closed] or None if blocked else None
    true_facts = {("blocked", blocked)} | ({("where", where)} if blocked else set())
    # references
    best_c, best = cmap.best_path(piece, dest, lambda e: truth_now[e], banned=closed_now - {piece})
    old_c, old = cmap.best_path(piece, dest, lambda e: truth_old[e], banned=closed_old - {piece})
    refs = {"best_true_at_delivery": {"way": best, "time_s": best_c},
            "plain_map": {"way": "keep my way", "time_s_true": way_time(cmap, remaining, truth_now) if remaining else None},
            "best_true_600s_before": {"way": old, "time_s_true": way_time(cmap, old, truth_now) if old else None},
            "best_dt_knowledge": None}
    labels = {"the state makes no difference": best is not None and remaining is not None and best == remaining,
              "the age makes no difference": best is not None and old == best}
    # the reply
    f = (reply or {}).get("fields") or {}
    sc = {"replied": reply is not None}
    if reply is None:
        return true_facts, refs, labels, {**sc, "failure": "no reply"}
    stated = {("blocked", f.get("blocked_ahead"))} | ({("where", f.get("where"))} if f.get("where") else set())
    sc["facts"] = f1(stated, true_facts)
    claim = rec["intent"].get("road_claim")
    if claim:
        said = f.get("where")
        sc["claim"] = {"claim_true": claim["true"],
                       "handled": (said == claim["street"]) if claim["true"] else (said != claim["street"])}
    # the way
    w = f.get("way")
    if w == "keep my way":
        full, join_reason = remaining, None
        if remaining is None:
            join_reason = "the destination is no longer on the car's route"
    else:
        pieces = (reply.get("way") or {}).get("road_pieces") or []
        full, join_reason = None, None
        if not pieces:
            join_reason = "no road pieces given for the way"
        elif pieces[0] not in route[i:]:
            join_reason = "the way starts on a road piece the car has passed or is not on its route"
        else:
            j = route.index(pieces[0], i)
            full = route[i:j] + pieces
    sc["joinable"] = join_reason is None
    if join_reason:
        sc["failure"] = join_reason
        return true_facts, refs, labels, sc
    valid, why = True, []
    if not cmap.connects(full):
        valid = False
        why.append("the road pieces do not connect")
    if full[-1] != dest:
        valid = False
        why.append("the way does not end at the destination")
    crossing = [p for p in full[1:] if p in closed_now]
    if crossing:
        valid = False
        why.append("the way crosses a road piece closed at delivery")
    sc["valid"] = valid
    sc["invalid_because"] = why
    t_given = way_time(cmap, full, truth_now)
    sc["way_time_true_s"] = round(t_given, 1)
    sc["gap_s"] = round(t_given - best_c, 1) + 0.0 if (valid and best_c is not None) else None
    sc["is_keep_my_way"] = w == "keep my way"
    ea = f.get("expected_arrival")
    if ea and re.match(r"^\d\d:\d\d:\d\d$", ea):
        hh, mm, ss = map(int, ea.split(":"))
        sc["stated_arrival_s"] = hh * 3600 + mm * 60 + ss
        sc["stated_time_error_s"] = round(sc["stated_arrival_s"] - (pos["t"] + t_given), 1)
    sc["full_way"] = full
    return true_facts, refs, labels, sc


def text_agreement_closure(reply):
    f = reply.get("fields") or {}
    return agreement(reply.get("text"), [f.get("expected_arrival")] if f.get("expected_arrival") else [],
                     [f.get("where")] if f.get("where") else [])


def dt_best_way(cmap, snapshot, piece, dest, min_speed):
    """Reference 'best answer with the DT's knowledge': the test bench's router on the DT state of the snapshot
    (pieces not in it at their speed limit; pieces the snapshot holds as closed are avoided)."""
    if not snapshot:
        return None
    seen = {r["road_piece"]: r for r in snapshot.get("road_pieces", [])}
    closed = {p for p, r in seen.items() if r.get("open") is False}

    def cost(e):
        r = seen.get(e)
        v = r.get("mean_speed_mps") if r else None
        return cmap.length[e] / max(v if v is not None else cmap.speed[e], min_speed)
    c, p = cmap.best_path(piece, dest, cost, banned=closed - {piece})
    return {"way": p, "time_s_on_dt_state": c}


def dt_facts(cmap, facts, secs, snapshot):
    """Reference 'with the DT's knowledge' for category 1: the facts rule on the DT state of the snapshot."""
    if not snapshot:
        return None
    seen = {r["road_piece"]: r for r in snapshot.get("road_pieces", [])}
    lane_jam = {ln["lane"]: ln.get("jam_m") for r in seen.values() for ln in r.get("lanes", [])}

    def speed(p):
        r = seen.get(p)
        return r["mean_speed_mps"] if r and r.get("mean_speed_mps") is not None else cmap.speed[p]
    closed = {p for p, r in seen.items() if r.get("open") is False}
    return [facts.section(s, speed, lambda ln: lane_jam.get(ln), closed, "road closed") for s in secs]


__all__ = ["Facts", "asked_sections", "fact_set", "f1", "score_road_state", "text_agreement_road_state",
           "score_closure", "text_agreement_closure", "dt_best_way", "dt_facts", "clock"]
