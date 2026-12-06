# Experiment B - Memory Access Analysis
# Contributor: Franceli Gonzalez

import csv
import re
import sys
from pathlib import Path
from statistics import median, stdev
from collections import defaultdict

batch = Path(sys.argv[1])

measurements = defaultdict(list)
records = []

expected = {
    "core": {
        "cycles",
        "instructions"
    },
    "cache": {
        "l2_cache_misses_from_dc_misses",
        "l1_data_cache_fills_from_memory"
    },
    "prefetch": {
        "ls_hw_pf_dc_fills.lcl_l2",
        "l2_latency.l2_cycles_waiting_on_fills"
    }
}

# Read and validate individual benchmark executions.
for path in sorted(batch.glob("*.perf.csv")):

    match = re.fullmatch(
        r"(sequential|random)_(\w+)_run(\d+)\.perf\.csv",
        path.name
    )

    assert match, f"Invalid filename: {path}"

    mode, group, trial = match.groups()
    trial = int(trial)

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

    # Verify that every execution performed equal work.
    assert operations == 100_000_000
    assert int(values["Sum"]) == 50_000_050_000_000
    assert int(values["Warmup sum"]) == 500_000_500_000
    assert elapsed > 0
    assert values["Access pattern"] == mode

    counters = {}

    with path.open() as file:
        for row in csv.reader(file):

            if len(row) < 5 or row[0].startswith("#"):
                continue

            event = row[2].split(":")[0]

            if event not in expected[group]:
                continue

            assert float(row[4]) >= 99, path

            counters[event] = float(row[0])

    assert set(counters) == expected[group], path

    record = {
        "mode": mode,
        "group": group,
        "trial": trial,
        "operations": operations,
        "elapsed_ns": elapsed,
        **counters
    }

    # Calculate normalized performance metrics.
    if group == "core":

        record["ns_per_access"] = elapsed / operations

        record["cycles_per_access"] = (
            counters["cycles"] / operations
        )

        record["instructions_per_access"] = (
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

    for metric, value in record.items():

        if metric in (
            "mode", "group", "trial",
            "operations", "elapsed_ns"
        ):
            continue

        measurements[(mode, metric)].append(value)

# Verify that all configurations contain ten trials.
assert len(records) == 60

for mode in ("sequential", "random"):
    for group in expected:

        trials = [
            r["trial"] for r in records
            if r["mode"] == mode
            and r["group"] == group
        ]

        assert sorted(trials) == list(range(1, 11))

processed = Path("data/processed")
tables = Path("results/tables")

processed.mkdir(parents=True, exist_ok=True)
tables.mkdir(parents=True, exist_ok=True)

# Save individual measurements.
columns = sorted({
    key for record in records for key in record
})

with (processed / "memory_validation.csv").open("w") as file:
    writer = csv.DictWriter(file, fieldnames=columns)
    writer.writeheader()
    writer.writerows(records)

# Calculate and save summary statistics.
summary = []

for (mode, metric), values in sorted(measurements.items()):

    summary.append({
        "mode": mode,
        "metric": metric,
        "trials": len(values),
        "median": median(values),
        "min": min(values),
        "max": max(values),
        "std_dev": stdev(values)
    })

with (tables / "memory_validation_summary.csv").open("w") as file:

    writer = csv.DictWriter(
        file, fieldnames=list(summary[0])
    )

    writer.writeheader()
    writer.writerows(summary)

print("Validated executions:", len(records))

print("\nMetric | Sequential | Pseudorandom")

metrics = sorted({
    metric for mode, metric in measurements
})

for metric in metrics:

    sequential = median(
        measurements[("sequential", metric)]
    )

    random = median(
        measurements[("random", metric)]
    )

    print(f"{metric} | {sequential:.6f} | {random:.6f}")

ratio = (
    median(measurements[("random", "ns_per_access")])
    / median(measurements[("sequential", "ns_per_access")])
)

print(f"\nPseudorandom slowdown: {ratio:.4f}x")
print("Experiment B analysis complete.")
