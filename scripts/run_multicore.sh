#!/usr/bin/env bash

set -euo pipefail

PHASE="${1:-}"
if [[ -z "$PHASE" ]]; then
  echo "usage: $0 control|memory|placement|falseshare|all" >&2
  exit 1
fi

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SRC="$ROOT/benchmarks/multicore/scaling.cpp"
BIN="$ROOT/benchmarks/multicore/scaling"
FLAGS="-O2 -std=c++17 -pthread -march=native"

g++ $FLAGS -o "$BIN" "$SRC"

MAXCPU=$(nproc)
if [[ "${QUICK:-0}" == "1" ]]; then
  THREADS="1 2"
  SHARE_THREADS="1 2"
  REPS=2
else
  THREADS="1 2 4 6 8 9 12 16 17 24 32 48 64 65 80 96 128"
  SHARE_THREADS="1 2 4 8 9 16 32 64"
  REPS=5
fi

# run one workload
sweep() {
  local workload=$1 pin=$2 threads=$3 out=$4
  for t in $threads; do
    (( t > MAXCPU )) && continue
    echo "[$(date +%T)] $workload pin=$pin threads=$t" >&2
    "$BIN" --workload "$workload" --threads "$t" --pin "$pin" --reps "$REPS" >> "$out/scaling.csv"

    if [[ "${PERF:-0}" == "1" ]]; then
      perf stat -x, -o "$out/perf_${workload}_${pin}_${t}.csv" \
        -e cycles,instructions,cache-references,cache-misses,LLC-load-misses \
        "$BIN" --workload "$workload" --threads "$t" --pin "$pin" --reps 1 > /dev/null \
        || echo "  perf stat failed (check perf_event_paranoid)" >&2
    fi
  done
}

run_phase() {
  local name=$1
  local out="$ROOT/data/raw/multicore/$name-$(date +%Y%m%d-%H%M%S)"
  mkdir -p "$out"

  # save what settings this ran on
  {
    echo "phase: $name"
    echo "date: $(date)"
    echo "host: $(hostname)"
    echo "compiler: $(g++ --version | head -1)"
    echo "flags: $FLAGS"
    echo "load: $(uptime)"
    echo; lscpu
    echo; "$BIN" --topology
    echo; echo "perf_event_paranoid: $(cat /proc/sys/kernel/perf_event_paranoid 2>/dev/null || echo n/a)"
  } > "$out/system_info.txt"

  echo "workload,threads,pin,rep,seconds,work_units,throughput" > "$out/scaling.csv"

  case $name in
    control)
      sweep compute close "$THREADS" "$out" ;;
    memory)
      sweep memory close "$THREADS" "$out" ;;
    placement)
      for w in compute memory; do
        for p in spread none; do sweep "$w" "$p" "$THREADS" "$out"; done
      done ;;
    falseshare)
      for w in falseshare padded; do
        for p in close spread; do sweep "$w" "$p" "$SHARE_THREADS" "$out"; done
      done ;;
  esac

  echo "done: $out/scaling.csv" >&2
}

case $PHASE in
  control|memory|placement|falseshare) run_phase "$PHASE" ;;
  all) for p in control memory placement falseshare; do run_phase "$p"; done ;;
  *) echo "unknown phase: $PHASE" >&2; exit 1 ;;
esac
