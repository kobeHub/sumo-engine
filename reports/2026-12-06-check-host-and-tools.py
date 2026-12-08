"""Host, tools and pinned inputs of the congested-cell trial, as found when this script runs.

Run:  .venv-sumo-<version>/bin/python -I reports/2026-12-06-check-host-and-tools.py
Reads only; the one git command in the paper folder is "git log -1" and "git status".
"""
import gzip
import hashlib
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from cell_trial_common import Tee, config, path  # noqa: E402

out = Tee(__file__)
cfg = config()


def sh(cmd):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    return (r.stdout + r.stderr).strip()


out("time of this record:", sh("date -Is"))
out("")
out("host")
out("  CPU:", sh("lscpu | grep -E '^Model name' | sed 's/.*: *//'"), "|", sh("nproc"), "logical CPUs | max MHz", sh("lscpu | grep -E '^CPU max MHz' | sed 's/.*: *//'"))
out("  memory:", sh("free -g | awk '/Mem:/{print $2\" GiB total, \"$7\" GiB available\"} /Swap:/{print $2\" GiB swap\"}' | paste -sd' ' -"))
out("  disk of the working folder:", sh("df -h --output=size,avail,target " + path() + " | tail -1"))
out("  OS:", sh(". /etc/os-release; echo $PRETTY_NAME"), "| kernel", sh("uname -r"))
out("  load average:", sh("cut -d' ' -f1-3 /proc/loadavg"))
out("  processes by CPU share now (name, share of one CPU):")
for line in sh("ps -eo pid,comm,pcpu --sort=-pcpu | head -12 | tail -11").splitlines():
    pid, rest = line.split(None, 1)
    if int(pid) not in (os.getpid(), os.getppid()) and not rest.startswith(("ps ", "sh ")):
        out("    ", rest)
out("  Docker images:", sh("docker images --format '{{.Repository}}:{{.Tag}} {{.Size}}' 2>&1 | paste -sd';' -"))
out("  running containers:", sh("docker ps --format '{{.Names}}' 2>&1 | paste -sd',' -") or "none")
out("")
out("tools")
out("  " + sh(path(".venv-sumo-1.28.0", "bin", "sumo") + " --version | head -1"))
out("  " + sh(path(".venv-sumo-1.28.0", "bin", "netconvert") + " --version | head -1"))
out("  packages in .venv-sumo-1.28.0:", sh(path(".venv-sumo-1.28.0", "bin", "python") + " -m pip list --format=freeze 2>/dev/null | grep -i -E '^(eclipse-sumo|sumo-data|traci|sumolib|libsumo|numpy|scipy|pyproj|osmium)=' | paste -sd' ' -"))
for version, purpose in (("1.22.0", "second environment, the engine of the trial since the researcher's decision of 2026-12-07 (the release the BeST README names)"),
                         ("1.29.0", "third environment, used only for the version checks of 2026-12-07 (the release in requirements.txt of the existing engine)")):
    env = ".venv-sumo-" + version
    if os.path.exists(path(env, "bin", "sumo")):
        out("  " + purpose + ": " + sh(path(env, "bin", "sumo") + " --version | head -1") + " | packages in " + env + ": "
            + sh(path(env, "bin", "python") + " -m pip list --format=freeze 2>/dev/null | grep -i -E '^(eclipse-sumo|sumo-data|traci|sumolib|libsumo|numpy|scipy|pyproj|osmium)=' | paste -sd' ' -"))
out("  python:", sys.version.split()[0])
out("  existing engine in this folder, left as it is: requirements.txt says", sh("grep -i sumo " + path("requirements.txt") + " | paste -sd' ' -"),
    "| LuST commit", sh("git -C " + path("scenarios", "LuSTScenario") + " log -1 --format=%h 2>&1"))
out("")
out("pinned inputs")
out("  BeST repository commit:", sh("git -C " + path("scenarios", "best-scenario") + " log -1 --format='%H %cs'"), "| pinned:", cfg["versions"]["best_commit"])
z = path("scenarios", "best-scenario-data", "best-scenario-v2.zip")
h = hashlib.sha256()
with open(z, "rb") as f:
    for b in iter(lambda: f.read(1 << 22), b""):
        h.update(b)
out("  BeST data:", cfg["versions"]["best_zip_url"], "|", os.path.getsize(z), "bytes | sha256", h.hexdigest(), "| matches the pinned value:", h.hexdigest() == cfg["versions"]["best_zip_sha256"])
best = path(cfg["paths"]["best_data"])
out("  files unpacked:", ", ".join(sorted(os.listdir(best))))
head = open(os.path.join(best, "berlin.net.xml"), encoding="utf-8").read(3000)
out("  network written by:", re.search(r"generated on [^\n]*", head).group(0) if re.search(r"generated on [^\n]*", head) else "?")
names = 0
with open(os.path.join(best, "berlin.net.xml"), encoding="utf-8") as f:
    for line in f:
        if line.lstrip().startswith("<edge ") and ' name="' in line:
            names += 1
out("  edges of the shipped network with a street name:", names)
with gzip.open(os.path.join(best, "berlin.rou.gz"), "rt", encoding="utf-8") as f:
    head = f.read(4000)
out("  routes written by:", re.search(r"generated on [^\n]*", head).group(0) if re.search(r"generated on [^\n]*", head) else "?")
out("  vehicle type of the cars:", re.search(r"<vType [^>]*>", head).group(0))
cfgtxt = open(os.path.join(best, "berlin.sumocfg"), encoding="utf-8").read()
out("  settings of the shipped berlin.sumocfg:", "; ".join(f"{k}={v}" for k, v in re.findall(r'<([a-z\-.]+) value="([^"]*)"', cfgtxt)))
out("  sub-area cut-outs shipped in the zip:", ", ".join(sorted(f for f in os.listdir(best) if f.endswith(".sumocfg") and f != "berlin.sumocfg")))
out("  OpenStreetMap extract for street names:", sh("sha256sum " + path("scenarios", "osm-berlin-street-names", "berlin-latest.osm.pbf") + " | cut -c 1-64"),
    "|", sh("cat " + path("scenarios", "osm-berlin-street-names", "fetched-at.txt") + " | head -1"))
out("")
out("paper folder (read only)")
J = "/home/agentu/projects/DTSD-Journal"
out("  branch:", sh(f"git -C {J} rev-parse --abbrev-ref HEAD"), "| HEAD:", sh(f"git -C {J} log -1 --format='%H %cs'"),
    "| commit 4b1f544 is an ancestor of HEAD:", sh(f"git -C {J} merge-base --is-ancestor 4b1f544 HEAD && echo yes || echo no"),
    "| local changes:", sh(f"git -C {J} status --porcelain | wc -l"))
