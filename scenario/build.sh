#!/bin/sh
# Generates a small demo scenario (4x4 signalised grid + 1h of random trips).
# Replace with your own .net.xml / .rou.xml / .sumocfg for real work.
set -e
cd "$(dirname "$0")"
netgenerate --grid --grid.number=4 --grid.length=200 --default.lanenumber=2 \
            --tls.guess true -o grid.net.xml
python "$SUMO_HOME/tools/randomTrips.py" -n grid.net.xml -e 3600 -p 1.0 \
            --validate -r grid.rou.xml -o grid.trips.xml --seed 42
cat > grid.sumocfg <<CFG
<configuration>
  <input><net-file value="grid.net.xml"/><route-files value="grid.rou.xml"/></input>
  <time><begin value="0"/><step-length value="0.5"/></time>
  <report><no-step-log value="true"/></report>
</configuration>
CFG
