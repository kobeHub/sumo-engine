#!/bin/sh
# All runs of the report of 2026-12-09, in parallel; each test bench starts its own DT stub process.
# First, if it is missing, plain-run-1: plain sumo on the cell, no TraCI. The closure runs draw their schedule
# from its route output, and the null run must reproduce it (reports/2026-12-09-check-null-run-against-plain-run-1.py).
cd "$(dirname "$0")/.." || exit 1
PY=.venv-sumo-1.22.0/bin/python
PLAIN=runs/best-congested-cell-fourth-disc/plain-run-1
if [ ! -f "$PLAIN/vehroute.xml" ]; then
    mkdir -p "$PLAIN"
    .venv-sumo-1.22.0/bin/sumo -c scenarios/best-congested-cell-fourth-disc/cell.sumocfg \
        --output-prefix "../../$PLAIN/" --no-warnings true || exit 1
fi
STUB="python3 -m dt_stub --config"
B="$PY -m testbench --config"
mkdir -p runs/test-bench/logs
$B testbench/configs/null-run.toml --system-cmd "$STUB dt_stub/configs/never-reply.toml" > runs/test-bench/logs/null-run.log 2>&1 &
$B testbench/configs/road-state-replay.toml --system-cmd "$STUB dt_stub/configs/road-state.toml" > runs/test-bench/logs/road-state-replay.log 2>&1 &
$B testbench/configs/road-state-replay.toml --out runs/test-bench/road-state-replay-repeat --system-cmd "$STUB dt_stub/configs/road-state.toml" > runs/test-bench/logs/road-state-replay-repeat.log 2>&1 &
$B testbench/configs/closure-ahead.toml --system-cmd "$STUB dt_stub/configs/closure-ahead.toml" > runs/test-bench/logs/closure-ahead.log 2>&1 &
$B testbench/configs/closure-ahead.toml --out runs/test-bench/closure-ahead-repeat --system-cmd "$STUB dt_stub/configs/closure-ahead.toml" > runs/test-bench/logs/closure-ahead-repeat.log 2>&1 &
$B testbench/configs/closure-ahead.toml --out runs/test-bench/closure-ahead-keep-my-way --system-cmd "$STUB dt_stub/configs/closure-ahead-keep.toml" > runs/test-bench/logs/closure-ahead-keep-my-way.log 2>&1 &
$B testbench/configs/closure-ahead-teleport-off-diagnostic.toml --system-cmd "$STUB dt_stub/configs/closure-ahead.toml" > runs/test-bench/logs/closure-ahead-teleport-off-diagnostic.log 2>&1 &
wait
tail -qn1 runs/test-bench/logs/*.log | cut -c1-160
