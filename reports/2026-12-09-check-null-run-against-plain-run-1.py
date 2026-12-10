"""Check 2 of the test bench: the null run reproduces the route output of plain-run-1 exactly.

The null run: the test bench with a system that never replies, no request, no event, seed 251920
(testbench/configs/null-run.toml, dt_stub/configs/never-reply.toml). plain-run-1: plain sumo on the same
cell.sumocfg, no TraCI (made by testbench/run_all.sh when missing; first by reports/2026-12-06-check-cell-scenario.py,
in the tag archive/before-cleanup).

Run:  .venv-sumo-1.22.0/bin/python -I reports/2026-12-09-check-null-run-against-plain-run-1.py [run folder ...]
Writes its output beside this script.
"""
import hashlib
import os
import re
import sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PLAIN = os.path.join(ROOT, "runs", "best-congested-cell-fourth-disc", "plain-run-1")
runs = sys.argv[1:] or [os.path.join(ROOT, "runs", "test-bench", "null-run")]
lines = []


def out(*a):
    s = " ".join(str(x) for x in a)
    print(s)
    lines.append(s)


def body_digest(f):
    data = open(f, "rb").read()
    data = re.sub(rb"<!--.*?-->", b"", data, count=1, flags=re.S)   # the header comment holds the date and paths
    return hashlib.sha256(data).hexdigest()


def exits(f):
    d = {}
    for _, el in ET.iterparse(f):
        if el.tag == "vehicle":
            r = el.find("route")
            d[el.get("id")] = (el.get("depart"), el.get("arrival"), r.get("edges"), r.get("exitTimes"))
            el.clear()
    return d


base = exits(os.path.join(PLAIN, "vehroute.xml"))
out("plain-run-1:", os.path.relpath(PLAIN, ROOT), "| vehicles in the route output:", len(base),
    "| exit times:", sum(len(v[3].split()) for v in base.values()))
ok_all = True
for run in runs:
    f = os.path.join(run, "vehroute.xml")
    other = exits(f)
    same_ids = set(other) == set(base)
    diff = [v for v in base if v in other and other[v] != base[v]]
    n_exit_diff = sum(1 for v in base if v in other for a, b in zip(base[v][3].split(), other[v][3].split()) if a != b)
    d1, d2 = body_digest(os.path.join(PLAIN, "vehroute.xml")), body_digest(f)
    ok = same_ids and not diff and d1 == d2
    ok_all &= ok
    out("")
    out("run:", os.path.relpath(run, ROOT))
    out("  vehicles:", len(other), "| same vehicle ids:", same_ids)
    out("  vehicles whose depart, arrival, road pieces or exit times differ:", len(diff), "| exit times that differ:", n_exit_diff)
    out("  sha256 of vehroute.xml without its header comment:", d1[:16], "(plain-run-1) |", d2[:16], "(this run) |",
        "identical" if d1 == d2 else "DIFFERENT")
    for name in ("tripinfo.xml", "statistics.xml"):
        a, b = os.path.join(PLAIN, name), os.path.join(run, name)
        if name == "statistics.xml":
            strip = lambda x: re.sub(rb"<performance [^>]*/>", b"", re.sub(rb"<!--.*?-->", b"", open(x, "rb").read(), count=1, flags=re.S))
            same = strip(a) == strip(b)
        else:
            same = body_digest(a) == body_digest(b)
        out(f"  {name} without its header comment (and, for statistics, the wall-clock line):", "identical" if same else "DIFFERENT")
out("")
out("result:", "every run reproduces plain-run-1 exactly" if ok_all else "NOT REPRODUCED")
open(os.path.join(HERE, os.path.basename(__file__).replace(".py", "-output.txt")), "w").write("\n".join(lines) + "\n")
sys.exit(0 if ok_all else 1)
