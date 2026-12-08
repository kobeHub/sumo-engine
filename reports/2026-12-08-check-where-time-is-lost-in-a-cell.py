"""On which road pieces is the time lost in a cell's cut scenario during the peak, and what stands at
the end of the worst one?

Reads the edge output of the plain run of the cut (no followers, shipped demand) and the cut network.
For the piece with most time lost it prints the junction at its end, the lanes with their turns and
the signal plan as written in the network file. Nothing is judged here: whether the plan is the real
one cannot be told from the scenario.
Run:  CELL_TRIAL_CONFIG=configs/congested-cell-trial-sumo-1.22.0.toml \
      .venv-sumo-1.22.0/bin/python -I reports/2026-12-08-check-where-time-is-lost-in-a-cell.py <scenario.toml>
"""
import json
import os
import sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from cell_trial_common import Tee, path  # noqa: E402
from cell_model import CellModel  # noqa: E402

import sumolib  # noqa: E402

m = CellModel(sys.argv[1])
scn = m.scn
out = Tee(os.path.join(HERE, os.path.basename(__file__).replace(".py", scn["paths"].get("output_tag", "") + ".py")))
pk0, pk1 = scn["window"]["peak_begin_s"], scn["window"]["peak_end_s"]
run = path(scn["paths"]["runs"], "plain-run-1", "edgedata.xml")

acc, begin = {}, None
for ev, el in ET.iterparse(run, events=("start", "end")):
    if ev == "start" and el.tag == "interval":
        begin = float(el.get("begin"))
    elif ev == "end" and el.tag == "edge":
        if pk0 <= begin < pk1 and el.get("sampledSeconds"):
            a = acc.setdefault(el.get("id"), [0.0, 0.0, 0.0, 0.0, 0.0])
            ss = float(el.get("sampledSeconds"))
            a[0] += ss
            a[1] += ss * float(el.get("speed", 0))
            a[2] += float(el.get("timeLoss", 0))
            a[3] += float(el.get("waitingTime", 0))
            a[4] += float(el.get("entered", 0))
        el.clear()

net = sumolib.net.readNet(os.path.join(m.dir, "cell.net.xml"), withPrograms=True)
rows = sorted(((a[2], i, e, a) for i, e in enumerate(m.ids) for a in [acc.get(e)] if a and a[0] > 0), reverse=True)
total = sum(r[0] for r in rows)
inside = sum(r[0] for r in rows if m.inside[r[1]])
out(f"scenario: {os.path.relpath(m.dir, path())} | built with SUMO {json.load(open(os.path.join(m.dir, 'build-info.json'))).get('built_with', 'not recorded')} | edge output of {os.path.relpath(run, path())}, peak {pk0} to {pk1} s")
out(f"time lost in the peak, all road pieces of the cut: {total / 3600:.1f} vehicle hours; on pieces inside the cell: {inside / 3600:.1f}")
out("")
out("the 12 road pieces with most time lost:")
out("  piece | road | length m | lanes | limit km/h | distance from the cell centre m | inside the cell | what stands at its end | vehicles entering in the peak | mean speed km/h | speed against the limit | time lost, vehicle hours | share of all time lost in the cut | of it standing, vehicle hours")
for tl, i, e, a in rows[:12]:
    v = a[1] / a[0]
    out(f"  {e} | {m.edge_label(i)} | {m.length[i]:.0f} | {m.lanes[i]} | {m.speed[i] * 3.6:.0f} | {m.dist[i]:.0f} | {'yes' if m.inside[i] else 'no'} | {net.getEdge(e).getToNode().getType()}"
        f" | {a[4]:.0f} | {v * 3.6:.1f} | {v / m.speed[i]:.2f} | {tl / 3600:.2f} | {tl / total:.2f} | {a[3] / 3600:.2f}")

tl, i, e, a = rows[0]
edge = net.getEdge(e)
node = edge.getToNode()
out("")
out(f"the piece with most time lost: {e} ({m.edge_label(i)}); junction at its end: {node.getID()}, type {node.getType()}, {m.dist[i]:.0f} m (piece) from the cell centre")
out("  roads into the junction: " + "; ".join(f"{x.getName() or x.getID()} ({x.getLaneNumber()} lanes)" for x in node.getIncoming()))
out("  roads out of the junction: " + "; ".join(f"{x.getName() or x.getID()} ({x.getLaneNumber()} lanes)" for x in node.getOutgoing()))
out("  lanes of the piece and where each may go (s straight, l or L left, r or R right, t turn back):")
for lane in edge.getLanes():
    goes = sorted({(c.getTo().getName() or c.getTo().getID(), c.getDirection()) for c in lane.getOutgoing()})
    out(f"    lane {lane.getIndex()}: " + "; ".join(f"{d} to {n}" for n, d in goes))
for tls in net.getTrafficLights():
    idx = sorted({c[2] for c in tls.getConnections() if c[0].getEdge().getID() == e})
    if not idx:
        continue
    out(f"  signal plan in the network file: id {tls.getID()}")
    for pid, prog in tls.getPrograms().items():
        cycle = sum(ph.duration for ph in prog.getPhases())
        out(f"    program {pid}, type {getattr(prog, '_type', 'not given')}, {len(prog.getPhases())} phases, sum of the phase durations {cycle:.0f} s")
        out("    phase duration s | signals of this piece's connections (G green, g green but must give way, y yellow, r red) | all signals")
        for ph in prog.getPhases():
            out(f"      {ph.duration:.0f} | {''.join(ph.state[k] for k in idx)} | {ph.state}")
        green = sum(ph.duration for ph in prog.getPhases() if any(ph.state[k] in "Gg" for k in idx))
        out(f"    this piece has green in phases that sum to {green:.0f} s of {cycle:.0f} s (an actuated program may lengthen or shorten phases in the run)")

out("")
out("road pieces named after the roads over which most askers leave, all of them in the cut:")
want = ("Passenheimer Straße",)
for tl, i, e, a in rows:
    if (m.names[i] or "") in want:
        v = a[1] / a[0]
        ed = net.getEdge(e)
        out(f"  {e} | {m.names[i]} | {m.length[i]:.0f} m | {m.lanes[i]} lanes | inside the cell: {'yes' if m.inside[i] else 'no'} | from a {ed.getFromNode().getType()} junction to a {ed.getToNode().getType()} junction"
            f" | {a[4]:.0f} vehicles | {v * 3.6:.1f} km/h | time lost {tl / 3600:.2f} vehicle hours")
