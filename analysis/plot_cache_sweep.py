from collections import defaultdict
from pathlib import Path
from statistics import median
import re
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

if len(sys.argv) != 2:
    raise SystemExit("Usage: python3 analysis/plot_cache_sweep.py RAW_LOG")

raw_log = Path(sys.argv[1])
trials = defaultdict(dict)

trial_pattern = re.compile(
    r"^Run: (\d+)\n"
    r"Working-set bytes: (\d+)\n"
    r"Operations: (\d+)\n"
    r"Time \(ns\): (\d+)$",
    re.MULTILINE,
)

for run, size, operations, elapsed in trial_pattern.findall(raw_log.read_text()):
    run, size, operations, elapsed = map(int, (run, size, operations, elapsed))
    if run in trials[size] or operations <= 0 or elapsed <= 0:
        raise SystemExit(f"Invalid or duplicate trial: {size} bytes, run {run}")
    trials[size][run] = elapsed / operations

expected_sizes = {kib * 1024 for kib in (16, 32, 64, 256, 512, 1024, 16384, 32768, 65536)}
if set(trials) != expected_sizes or any(
    set(runs) != set(range(1, 11)) for runs in trials.values()
):
    raise SystemExit("Expected nine working-set sizes with runs 1–10 at each size.")

sizes = sorted(trials)
samples = [list(trials[size].values()) for size in sizes]
medians = [median(values) for values in samples]
below = [mid - min(values) for mid, values in zip(medians, samples)]
above = [max(values) - mid for mid, values in zip(medians, samples)]

fig, ax = plt.subplots(figsize=(9, 5))
ax.errorbar(sizes, medians, yerr=[below, above], fmt="o-", capsize=4,
            color="#175A85", label="Median and min–max (10 trials)")
for capacity, label in (
    (32 * 1024, "32 KiB L1 data"),
    (512 * 1024, "512 KiB L2"),
    (32 * 1024**2, "32 MiB L3"),
):
    ax.axvline(capacity, linestyle="--", color="0.55", linewidth=1)
    ax.annotate(label, (capacity, 0.96), xycoords=("data", "axes fraction"),
                xytext=(4, 0), textcoords="offset points", va="top", fontsize=9)

ax.set_xscale("log", base=2)
ax.set_xticks(sizes)
ax.set_xticklabels(["16 KiB", "32 KiB", "64 KiB", "256 KiB", "512 KiB",
                    "1 MiB", "16 MiB", "32 MiB", "64 MiB"], rotation=30)
ax.set(xlabel="Working-set size", ylabel="Time per dependent load (ns)",
       title="AMD EPYC 7V13 pointer-chase latency on Brooks (CPU 0)")
ax.grid(axis="y", alpha=0.25)
ax.legend(loc="upper left", bbox_to_anchor=(0, 0.87))
fig.tight_layout()

output = Path("results/figures/cache_capacity.png")
output.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(output, dpi=300)
print(f"Plotted {sum(map(len, samples))} trials. Saved {output}")
