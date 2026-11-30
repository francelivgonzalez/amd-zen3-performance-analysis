#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
mkdir -p data/raw
build=$(mktemp -d)
trap 'rm -rf -- "$build"' EXIT
batch=$(mktemp -d data/raw/brooks_counters_XXXXXX)
printf 'Saving this batch to %s\n' "$batch"

flags=(-O3 -std=c++17 -Wall -Wextra)
events=cycles,instructions,cache-references,cache-misses

{
  date -Is
  hostname -f
  g++ --version
  perf --version
  printf 'Compiler flags: %s\nCPU: 0\nEvents: %s\n' "${flags[*]}" "$events"
  git rev-parse HEAD
} > "$batch/environment.txt"

g++ "${flags[@]}" benchmarks/cache/cache.cpp -o "$build/cache"
g++ "${flags[@]}" benchmarks/memory/memory.cpp -o "$build/memory"

collect() {
  local label=$1 executable=$2 argument=$3 run prefix
  taskset -c 0 "$executable" "$argument" >/dev/null

  for run in {1..10}; do
    prefix="$batch/${label}_run_${run}"
    LC_ALL=C taskset -c 0 perf stat -x, -e "$events" \
      -o "$prefix.perf.csv" -- "$executable" "$argument" \
      > "$prefix.stdout.txt"
  done
  printf 'Completed %s\n' "$label"
}

for kib in 16 32 64 256 512 1024 16384 32768 65536; do
  collect "cache_${kib}KiB" "$build/cache" "$((kib * 1024))"
done
collect memory_sequential "$build/memory" sequential
collect memory_random "$build/memory" random

printf 'Perf files: '
find "$batch" -name '*.perf.csv' | wc -l
