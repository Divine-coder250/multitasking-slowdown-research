#!/usr/bin/env bash
set -euo pipefail

# Sustains a given background-load level for a fixed duration, running
# cpu_bench repeatedly throughout, so you have a stable window in which to
# run profiling tools (sudo powermetrics / dtrace / Instruments) in another
# terminal tab without racing the automated experiment.
#
# Usage: bash scripts/hold_load.sh <level> <duration_seconds>

LEVEL=${1:-0}
DURATION=${2:-30}

BIN_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../bin" && pwd)"

echo "Starting $LEVEL background loadgen process(es) for ${DURATION}s..."
pids=()
for ((i=0; i<LEVEL; i++)); do
    "$BIN_DIR/loadgen" 16 &
    pids+=($!)
done

sleep 1  # let background load ramp up before measuring

end=$((SECONDS + DURATION))
trial=0
while [ $SECONDS -lt $end ]; do
    trial=$((trial+1))
    out=$("$BIN_DIR/cpu_bench" 64 50000000)
    echo "  [hold level=$LEVEL] trial $trial: $out"
done

echo "Stopping background load..."
for pid in "${pids[@]:-}"; do
    kill "$pid" 2>/dev/null || true
done
wait 2>/dev/null || true
echo "Done holding level $LEVEL."
