import csv
import re
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median

batch = Path(sys.argv[1])
sizes_kib = (16, 32, 64, 256, 512, 1024, 16384, 32768, 65536)
configs = [
    (f"cache_{size}KiB", "cache", size * 1024, "pointer_chase", 10_000_000)
    for size in sizes_kib
] + [
    (f"memory_{mode}", "memory", 8_000_000, mode, 1_000_000)
    for mode in ("sequential", "random")
]
events = {
    "cycles": "cycles",
    "instructions": "instructions",
    "cache-references": "cache_references",
    "cache-misses": "cache_misses",
}
fields = [
    "experiment", "run_id", "size_bytes", "access_pattern", "threads",
    "operations", "elapsed_ns", *events.values(),
]
rows = []
groups = defaultdict(list)

for label, experiment, size, mode, operations in configs:
    for run in range(1, 11):
        prefix = batch / f"{label}_run_{run}"
        perf_file = prefix.with_suffix(".perf.csv")
        stdout = prefix.with_suffix(".stdout.txt").read_text()

        timings = re.findall(r"^Time \(ns\): (\d+)$", stdout, re.MULTILINE)
        if len(timings) != 1 or int(timings[0]) <= 0:
            raise SystemExit(f"{prefix}: expected one positive timing")
        if f"Operations: {operations}" not in stdout.splitlines():
            raise SystemExit(f"{prefix}: unexpected operation count")

        counters = {}
        with perf_file.open(newline="") as file:
            for record in csv.reader(file):
                if len(record) < 3 or record[2].strip() not in events:
                    continue
                name = events[record[2].strip()]
                value = record[0].strip()
                if name in counters or not value.isdecimal():
                    raise SystemExit(f"{perf_file}: invalid {name}: {value!r}")
                counters[name] = int(value)

        missing = set(events.values()) - counters.keys()
        if missing:
            raise SystemExit(f"{perf_file}: missing {', '.join(sorted(missing))}")
        if counters["cycles"] <= 0 or counters["cache_references"] <= 0:
            raise SystemExit(f"{perf_file}: zero denominator for IPC or miss rate")

        row = dict(
            experiment=experiment, run_id=run, size_bytes=size,
            access_pattern=mode, threads=1, operations=operations,
            elapsed_ns=int(timings[0]), **counters,
        )
        rows.append(row)
        groups[experiment, size, mode].append(row)

output = Path("data/processed/brooks_counters.csv")
output.parent.mkdir(parents=True, exist_ok=True)
with output.open("w", newline="") as file:
    writer = csv.DictWriter(file, fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)

summary = Path("results/tables/brooks_counter_summary.csv")
summary.parent.mkdir(parents=True, exist_ok=True)
with summary.open("w", newline="") as file:
    writer = csv.writer(file, lineterminator="\n")
    writer.writerow([
        "experiment", "size_bytes", "access_pattern", "trials",
        "median_loop_ns_per_op", "min_loop_ns_per_op", "max_loop_ns_per_op",
        "median_process_cycles", "median_process_instructions",
        "median_process_cache_references", "median_process_cache_misses",
        "median_process_ipc", "median_generic_miss_rate_pct",
    ])
    for (experiment, size, mode), trials in groups.items():
        times = [r["elapsed_ns"] / r["operations"] for r in trials]
        ipc = median(r["instructions"] / r["cycles"] for r in trials)
        miss_pct = median(
            100 * r["cache_misses"] / r["cache_references"] for r in trials
        )
        writer.writerow([
            experiment, size, mode, len(trials),
            f"{median(times):.6f}", f"{min(times):.6f}", f"{max(times):.6f}",
            *(median(r[event] for r in trials) for event in events.values()),
            f"{ipc:.6f}", f"{miss_pct:.6f}",
        ])

print(f"Validated {len(rows)} trials across {len(groups)} configurations.")
print(f"Saved {output} and {summary}")
