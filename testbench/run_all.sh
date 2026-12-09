#!/bin/sh
# All runs of the report of 2026-12-09, in parallel; each test bench starts its own test double process.
cd "$(dirname "$0")/.." || exit 1
PY=.venv-sumo-1.22.0/bin/python
TD="python3 -I test_double/test_double.py --config"
B="$PY -I testbench/bench.py --config"
mkdir -p runs/test-bench/logs
$B testbench/configs/null-run.toml --system-cmd "$TD test_double/configs/never-reply.toml" > runs/test-bench/logs/null-run.log 2>&1 &
$B testbench/configs/road-state-replay.toml --system-cmd "$TD test_double/configs/road-state.toml" > runs/test-bench/logs/road-state-replay.log 2>&1 &
$B testbench/configs/road-state-replay.toml --out runs/test-bench/road-state-replay-repeat --system-cmd "$TD test_double/configs/road-state.toml" > runs/test-bench/logs/road-state-replay-repeat.log 2>&1 &
$B testbench/configs/closure-ahead.toml --system-cmd "$TD test_double/configs/closure-ahead.toml" > runs/test-bench/logs/closure-ahead.log 2>&1 &
$B testbench/configs/closure-ahead.toml --out runs/test-bench/closure-ahead-repeat --system-cmd "$TD test_double/configs/closure-ahead.toml" > runs/test-bench/logs/closure-ahead-repeat.log 2>&1 &
$B testbench/configs/closure-ahead.toml --out runs/test-bench/closure-ahead-keep-my-way --system-cmd "$TD test_double/configs/closure-ahead-keep.toml" > runs/test-bench/logs/closure-ahead-keep-my-way.log 2>&1 &
$B testbench/configs/closure-ahead-teleport-off-diagnostic.toml --system-cmd "$TD test_double/configs/closure-ahead.toml" > runs/test-bench/logs/closure-ahead-teleport-off-diagnostic.log 2>&1 &
wait
tail -qn1 runs/test-bench/logs/*.log | cut -c1-160
