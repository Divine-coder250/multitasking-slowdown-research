#!/usr/bin/env bash
set -euo pipefail

# Holds N background loadgen processes steady for a fixed duration, doing
# nothing else. Run this in one terminal tab, then in another tab run
# cpu_bench (directly, under Instruments, or under sudo dtrace/powermetrics)
# while this noise is active.
#
# Usage: bash scripts/hold_background.sh <level> <duration_seconds>

LEVEL=${1:-0}
DURATION=${2:-40}

BIN_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../bin" && pwd)"

echo "Holding $LEVEL background loadgen process(es) for ${DURATION}s..."
pids=()
for ((i=0; i<LEVEL; i++)); do
    "$BIN_DIR/loadgen" 16 &
    pids+=($!)
done

for ((s=0; s<DURATION; s++)); do
    sleep 1
    printf "."
done
echo ""

echo "Stopping background load..."
for pid in "${pids[@]:-}"; do
    kill "$pid" 2>/dev/null || true
done
wait 2>/dev/null || true
echo "Done."
