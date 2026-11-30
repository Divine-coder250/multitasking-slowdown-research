#!/usr/bin/env bash
set -euo pipefail

BIN_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../bin" && pwd)"
RESULTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../results" && pwd)"
CSV="$RESULTS_DIR/diagnostic_results.csv"

LEVELS=(0 2 4 8 16 24 32)
TRIALS=5

echo "level,trial,benchmark,elapsed_ms" > "$CSV"

for level in "${LEVELS[@]}"; do
    echo "=== Load level: $level background processes ==="
    pids=()
    for ((i=0; i<level; i++)); do
        "$BIN_DIR/loadgen" 16 &
        pids+=($!)
    done
    sleep 2   # let background load ramp up and stabilize

    for ((t=1; t<=TRIALS; t++)); do
        out=$("$BIN_DIR/cpu_bench" 64 50000000)
        ms=$(echo "$out" | grep -oE 'elapsed_ms=[0-9.]+' | cut -d= -f2)
        echo "$level,$t,cpu,$ms" >> "$CSV"
        echo "  cpu trial $t: ${ms} ms"

        out=$("$BIN_DIR/io_bench" 64 500)
        ms=$(echo "$out" | grep -oE 'elapsed_ms=[0-9.]+' | cut -d= -f2)
        echo "$level,$t,io,$ms" >> "$CSV"
        echo "  io  trial $t: ${ms} ms"
    done

    for pid in "${pids[@]:-}"; do
        kill "$pid" 2>/dev/null || true
    done
    wait 2>/dev/null || true
    sleep 1
done

echo "Done. Results in $CSV"
