#!/usr/bin/env bash

# Experiment B - Memory Access Patterns
# Contributor: Franceli Gonzalez
#
# Collects hardware performance counters for
# sequential and pseudorandom access patterns.

set -euo pipefail
export LC_ALL=C
ulimit -c 0

cd "$(dirname "$0")/.."

BATCH="data/raw/architectural_validation/memory_$(date +%Y%m%d_%H%M%S)"

mkdir -p "$BATCH"

BUILD=$(mktemp -d)
PIPES=$(mktemp -d)

trap 'rm -rf "$BUILD" "$PIPES"' EXIT

# Compile the benchmark.
g++ -O3 -std=c++17 -Wall -Wextra \
    benchmarks/revised/memory_v2.cpp \
    -o "$BUILD/memory_v2"

# Preserve the source and experimental environment.
cp benchmarks/revised/memory_v2.cpp "$BATCH/"

{
    date -Is
    hostname
    git rev-parse HEAD
    g++ --version
    perf --version
    lscpu
    echo "Pinned CPU: 0"
    echo "Trials: 10"
    echo "Traversals per execution: 100"
} > "$BATCH/environment.txt"

# Collect counters in separate groups.
for run in {1..10}; do
    for mode in sequential random; do
        for group in core cache prefetch; do

            case "$group" in
                core)
                    events="cycles:u,instructions:u"
                    ;;
                cache)
                    events="l2_cache_misses_from_dc_misses:u,l1_data_cache_fills_from_memory:u"
                    ;;
                prefetch)
                    events="ls_hw_pf_dc_fills.lcl_l2:u,l2_latency.l2_cycles_waiting_on_fills:u"
                    ;;
            esac

            prefix="$BATCH/${mode}_${group}_run${run}"

            # Reset communication pipes for each trial.
            rm -f "$PIPES/control" "$PIPES/ack"
            mkfifo "$PIPES/control" "$PIPES/ack"

            (
                exec 8<>"$PIPES/control"
                exec 9<>"$PIPES/ack"

                export PERF_CTL="$PIPES/control"
                export PERF_ACK="$PIPES/ack"

                # Measure only the benchmark region.
                timeout 60s taskset -c 0 perf stat \
                    --delay=-1 \
                    --control="fifo:$PERF_CTL,$PERF_ACK" \
                    -x, -e "$events" \
                    -o "$prefix.perf.csv" \
                    -- "$BUILD/memory_v2" "$mode" \
                    > "$prefix.stdout.txt" \
                    2> "$prefix.stderr.txt"
            )

            echo "Completed: $mode | $group | Trial $run"

        done
    done
done

echo "Experiment B completed."
echo "Results: $BATCH"

echo "Counter files:"
find "$BATCH" -name '*.perf.csv' | wc -l
