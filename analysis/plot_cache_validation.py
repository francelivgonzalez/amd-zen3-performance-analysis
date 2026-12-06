# Experiment A - Architectural Data Analysis
# Contributor: Franceli Gonzalez

import csv
import re
import sys
from pathlib import Path
from statistics import median, stdev
from collections import defaultdict

batch = Path(sys.argv[1])

processed = Path("data/processed")
tables = Path("results/tables")
figures = Path("results/figures/cache_validation")

for directory in (processed, tables, figures):
    directory.mkdir(parents=True, exist_ok=True)

# Expected hardware events for each counter group.
expected = {
    "core": {"cycles", "instructions"},
    "cache": {
        "l2_cache_misses_from_dc_misses",
        "l1_data_cache_fills_from_memory"
    },
    "translation": {
        "l1_dtlb_misses",
        "l2_dtlb_misses"
    }
}

records = []
measurements = defaultdict(list)

# Read the benchmark output and corresponding perf CSV.
for path in sorted(batch.glob("*.perf.csv")):

    match = re.fullmatch(
        r"(\d+)KiB_(\w+)_run(\d+)\.perf\.csv",
        path.name
    )

    if not match:
        raise ValueError(f"Unexpected filename: {path}")

    kib, group, trial = match.groups()
    kib, trial = int(kib), int(trial)

    stdout = path.with_name(
        path.name.replace(".perf.csv", ".stdout.txt")
    )

    values = {}

    for line in stdout.read_text().splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            values[key.strip()] = value.strip()

    operations = int(values["Operations"])
    elapsed = int(values["Time (ns)"])

    assert operations == 10_000_000
    assert int(values["Working-set bytes"]) == kib * 1024

    counters = {}

    with path.open() as file:
        for row in csv.reader(file):
            if len(row) < 5 or row[0].startswith("#"):
                continue

            event = row[2].split(":")[0]

            if event not in expected[group]:
                continue

            count = float(row[0])
            running = float(row[4])

            # Reject substantially multiplexed measurements.
            if running < 99:
                raise ValueError(
                    f"Counter multiplexing: {path}"
                )

            counters[event] = count

    if set(counters) != expected[group]:
        raise ValueError(f"Missing counters: {path}")

    record = {
        "working_set_kib": kib,
        "trial": trial,
        "group": group,
        "operations": operations,
        "elapsed_ns": elapsed,
        "latency_ns": elapsed / operations,
        "final_index": int(values["Final index"]),
        **counters
    }

    # Normalize counters by the number of dependent loads.
    if group == "core":
        record["cycles_per_load"] = (
            counters["cycles"] / operations
        )

        record["instructions_per_load"] = (
            counters["instructions"] / operations
        )

        record["ipc"] = (
            counters["instructions"] / counters["cycles"]
        )

    else:
        for event, count in counters.items():
            record[event + "_per_1000"] = (
                count / operations * 1000
            )

    records.append(record)

    # Use core-group runs for the primary latency graph.
    for metric, value in record.items():

        if metric in (
            "working_set_kib", "trial", "group",
            "operations", "elapsed_ns", "final_index"
        ):
            continue

        if metric == "latency_ns" and group != "core":
            continue

        measurements[(kib, metric)].append(value)

# Validate the number of runs and configurations.
assert len(records) == 690

sizes = sorted({r["working_set_kib"] for r in records})

assert len(sizes) == 23

for kib in sizes:
    for group in expected:
        trials = [
            r["trial"] for r in records
            if r["working_set_kib"] == kib
            and r["group"] == group
        ]

        assert sorted(trials) == list(range(1, 11))

    indices = {
        r["final_index"] for r in records
        if r["working_set_kib"] == kib
    }

    assert len(indices) == 1, f"Index mismatch: {kib}"

# Export individual experimental measurements.
columns = sorted({
    key for record in records for key in record
})

with (processed / "cache_validation.csv").open("w") as file:
    writer = csv.DictWriter(file, fieldnames=columns)
    writer.writeheader()
    writer.writerows(records)

# Calculate summary statistics.
summary = []

for (kib, metric), values in sorted(measurements.items()):

    summary.append({
        "working_set_kib": kib,
        "metric": metric,
        "trials": len(values),
        "median": median(values),
        "min": min(values),
        "max": max(values),
        "std_dev": stdev(values)
    })

with (tables / "cache_validation_summary.csv").open("w") as file:
    writer = csv.DictWriter(
        file, fieldnames=list(summary[0])
    )

    writer.writeheader()
    writer.writerows(summary)

print("Validated executions:", len(records))
print("Working-set configurations:", len(sizes))

# Generate a compact table for architectural analysis.
report_metrics = [
    "latency_ns",
    "cycles_per_load",
    "ipc",
    "l2_cache_misses_from_dc_misses_per_1000",
    "l1_data_cache_fills_from_memory_per_1000",
    "l1_dtlb_misses_per_1000",
    "l2_dtlb_misses_per_1000"
]

print("\nKiB, " + ", ".join(report_metrics))

for kib in sizes:
    values = [
        median(measurements[(kib, metric)])
        for metric in report_metrics
    ]

    print(f"{kib}, " + ", ".join(
        f"{value:.5f}" for value in values
    ))

# Generate the architectural performance figures.
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

plots = [
    ("latency_ns", "Dependent-load latency", "ns/load"),
    ("cycles_per_load", "CPU cycles per load", "Cycles/load"),
    ("ipc", "Instructions per cycle", "IPC"),
    (
        "l2_cache_misses_from_dc_misses_per_1000",
        "L2 cache miss events",
        "Events per 1,000 loads"
    ),
    (
        "l1_data_cache_fills_from_memory_per_1000",
        "Memory-originating cache fills",
        "Events per 1,000 loads"
    ),
    (
        "l1_dtlb_misses_per_1000",
        "L1 data TLB misses",
        "Events per 1,000 loads"
    ),
    (
        "l2_dtlb_misses_per_1000",
        "L2 data TLB misses",
        "Events per 1,000 loads"
    )
]

for metric, title, ylabel in plots:

    y = [
        median(measurements[(kib, metric)])
        for kib in sizes
    ]

    lower = [
        min(measurements[(kib, metric)])
        for kib in sizes
    ]

    upper = [
        max(measurements[(kib, metric)])
        for kib in sizes
    ]

    fig, ax = plt.subplots(figsize=(10, 5))

    ax.plot(sizes, y, marker="o", label="Median")

    ax.fill_between(
        sizes, lower, upper,
        alpha=0.15, label="Min-max range"
    )

    # Mark the verified cache capacity boundaries.
    for capacity, label in [
        (32, "L1D: 32 KiB"),
        (512, "L2: 512 KiB"),
        (32768, "L3: 32 MiB")
    ]:
        ax.axvline(
            capacity,
            linestyle="--",
            alpha=0.6,
            label=label
        )

    ax.set_xscale("log", base=2)
    ax.set_xlabel("Working-set size (KiB)")
    ax.set_ylabel(ylabel)
    ax.set_title(title + " - AMD Zen 3")
    ax.grid(True, alpha=0.2)
    ax.legend(fontsize=8)

    fig.tight_layout()

    fig.savefig(
        figures / f"{metric}.png",
        dpi=300
    )

    plt.close(fig)

print("\nFigures saved to:", figures)
