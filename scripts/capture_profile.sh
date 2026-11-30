#!/usr/bin/env bash
set -euo pipefail

# One-shot capture: spawns the background load itself, waits for it to
# stabilize, runs cpu_bench, and takes a dtrace + powermetrics snapshot
# while that load is definitely active -- no second terminal tab needed,
# so there's no timing mismatch between "load running" and "capture taken".
#
# Usage: bash scripts/capture_profile.sh <level>

LEVEL=${1:?Usage: bash scripts/capture_profile.sh <level>}

BIN_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../bin" && pwd)"
RESULTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../results" && pwd)"

echo "=== Capturing profile at load level $LEVEL ==="

pids=()
for ((i=0; i<LEVEL; i++)); do
    "$BIN_DIR/loadgen" 16 &
    pids+=($!)
done

if [ "$LEVEL" -gt 0 ]; then
    echo "Spawned $LEVEL loadgen process(es): ${pids[*]}"
    sleep 2
fi

echo "Starting cpu_bench in background..."
"$BIN_DIR/cpu_bench" 64 50000000 &
CPU_PID=$!

echo "Running dtrace (5s window)..."
sudo dtrace -n 'sched:::on-cpu { @[execname] = count(); }' -n 'tick-5s { exit(0); }' \
    | tee "$RESULTS_DIR/dtrace_level${LEVEL}.txt"

echo "Running powermetrics snapshot..."
sudo powermetrics -n1 -i3000 --samplers tasks,cpu_power \
    | tee "$RESULTS_DIR/powermetrics_level${LEVEL}.txt"

wait "$CPU_PID" 2>/dev/null || true

echo "Stopping background load..."
for pid in "${pids[@]:-}"; do
    kill "$pid" 2>/dev/null || true
done
wait 2>/dev/null || true

echo "=== Done. Saved dtrace_level${LEVEL}.txt and powermetrics_level${LEVEL}.txt ==="
