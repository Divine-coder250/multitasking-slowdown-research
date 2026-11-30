#!/usr/bin/env bash
set -euo pipefail

# Phase 2: tests whether demoting the background "noisy neighbor" processes
# recovers cpu_bench's lost performance under heavy contention.
#
# Three conditions, same background load level, same benchmark, same trial
# count - only how the loadgen processes are launched differs:
#   baseline   - loadgen processes run at normal priority (as in Phase 1)
#   taskpolicy - loadgen processes launched under `taskpolicy -c background`
#                (QoS clamp: steers them toward Efficiency cores / lowest tier)
#   nice       - loadgen processes launched under `nice -n 19`
#                (classic Unix scheduling-priority demotion)
#
# cpu_bench itself is never wrapped/modified in any condition - only the
# competing background processes are treated differently. This matches the
# real-world mitigation story: demote background tabs/apps, not the
# foreground work.
#
# Usage: bash scripts/run_mitigation.sh [level] [trials]

LEVEL=${1:-32}
TRIALS=${2:-5}

BIN_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../bin" && pwd)"
RESULTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../results" && pwd)"
CSV="$RESULTS_DIR/mitigation_results.csv"

echo "condition,trial,elapsed_ms" > "$CSV"

run_condition() {
    local condition="$1"
    shift
    local launch_cmd=("$@")  # may be empty for baseline (no wrapper)

    echo "=== Condition: $condition (level=$LEVEL) ==="
    pids=()
    for ((i=0; i<LEVEL; i++)); do
        if [ ${#launch_cmd[@]} -eq 0 ]; then
            "$BIN_DIR/loadgen" 16 &
        else
            "${launch_cmd[@]}" "$BIN_DIR/loadgen" 16 &
        fi
        pids+=($!)
    done
    sleep 2

    for ((t=1; t<=TRIALS; t++)); do
        out=$("$BIN_DIR/cpu_bench" 64 50000000)
        ms=$(echo "$out" | grep -oE 'elapsed_ms=[0-9.]+' | cut -d= -f2)
        echo "$condition,$t,$ms" >> "$CSV"
        echo "  trial $t: ${ms} ms"
    done

    for pid in "${pids[@]:-}"; do
        kill "$pid" 2>/dev/null || true
    done
    wait 2>/dev/null || true
    sleep 1
}

run_condition "baseline"                       # no wrapper: loadgen runs unmodified
run_condition "taskpolicy" taskpolicy -c background
run_condition "nice"       nice -n 19

echo "Done. Results in $CSV"
