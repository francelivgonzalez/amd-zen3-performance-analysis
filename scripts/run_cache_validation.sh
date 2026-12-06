#!/usr/bin/env bash

# Experiment A - Architectural Counter Collection
# Contributor: Franceli Gonzalez

set -euo pipefail
ulimit -c 0
export LC_ALL=C

cd "$(dirname "$0")/.."

# Create a separate directory for each experimental batch.
batch="data/raw/architectural_validation/cache_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$batch"

build=$(mktemp -d)
pipes=$(mktemp -d)

trap 'rm -rf "$build" "$pipes"' EXIT

# Compile the revised benchmark.
g++ -O3 -std=c++17 -Wall -Wextra \
    benchmarks/revised/cache_v2.cpp \
    -o "$build/cache_v2"

# Record the experimental environment.
{
    date -Is
    hostname
    git rev-parse HEAD
    g++ --version
    perf --version
    lscpu
    echo "Pinned CPU: 0"
    echo "Trials per configuration: 10"
    echo "Compiler flags: -O3 -std=c++17 -Wall -Wextra"
} > "$batch/environment.txt"

cp benchmarks/revised/cache_v2.cpp "$batch/"

# Working-set sizes in KiB.
sizes=(
    16 24 32 40 48 64
    256 384 512 640 768
    1024 2048 4096 8192 16384
    24576 32768 40960 49152 65536
    98304 131072
)

# Separate counters into groups to reduce multiplexing.
events_core="cycles:u,instructions:u"

events_cache="l2_cache_misses_from_dc_misses:u,l1_data_cache_fills_from_memory:u"

events_translation="l1_dtlb_misses:u,l2_dtlb_misses:u"

collect() {
    local kib=$1
    local run=$2
    local group=$3
    local events=$4

    local prefix="$batch/${kib}KiB_${group}_run${run}"

    # Create new control pipes for every execution.
    rm -f "$pipes/control" "$pipes/ack"
    mkfifo "$pipes/control" "$pipes/ack"

    (
        exec 8<>"$pipes/control"
        exec 9<>"$pipes/ack"

        export PERF_CTL="$pipes/control"
        export PERF_ACK="$pipes/ack"

        timeout 180s taskset -c 0 perf stat \
            --delay=-1 \
            --control="fifo:$PERF_CTL,$PERF_ACK" \
            -x, \
            -e "$events" \
            -o "$prefix.perf.csv" \
            -- "$build/cache_v2" "$((kib * 1024))" \
            > "$prefix.stdout.txt" \
            2> "$prefix.stderr.txt"
    )

    echo "Completed: ${kib} KiB | $group | Trial $run"
}

echo "Saving results to $batch"

# Repeat the sweep for each trial.
for run in {1..10}; do
    for kib in "${sizes[@]}"; do

        collect "$kib" "$run" core "$events_core"

        collect "$kib" "$run" cache "$events_cache"

        collect "$kib" "$run" translation "$events_translation"

    done
done

echo "Experiment A completed."
echo "Results: $batch"

echo "Number of counter files:"
find "$batch" -name '*.perf.csv' | wc -l
