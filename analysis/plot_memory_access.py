from collections import defaultdict
from pathlib import Path
from statistics import mean
import re
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

if len(sys.argv) != 2:
    raise SystemExit("Usage: python3 analysis/plot_memory_access.py RAW_LOG")

trials = defaultdict(dict)
pattern = re.compile(
    r"^Run: (\d+)\n"
    r"(Access pattern: sequential\n.*?\nSum: \d+\n)"
    r"(Access pattern: random\n.*?\nSum: \d+)$",
    re.MULTILINE | re.DOTALL,
)

raw = Path(sys.argv[1]).read_text()
for run, sequential, random in pattern.findall(raw):
    for mode, block in (("Sequential", sequential), ("Random", random)):
        times = re.findall(r"^Time \(ns\): (\d+)$", block, re.MULTILINE)
        if len(times) != 1 or int(run) in trials[mode]:
            raise SystemExit(f"Invalid or duplicate timing: {mode}, run {run}")
        trials[mode][int(run)] = int(times[0]) / 1_000_000

modes = ("Sequential", "Random")
runs = list(range(1, 11))
if any(set(trials[mode]) != set(runs) for mode in modes):
    raise SystemExit("Expected runs 1–10 for both access patterns.")

fig, ax = plt.subplots(figsize=(7, 4))
for mode, color in zip(modes, ("#175A85", "#B54E27")):
    values = [trials[mode][run] for run in runs]
    avg = mean(values)
    ax.plot(runs, values, "o", color=color, label=f"{mode}: {avg:.3f} ms mean")
    ax.axhline(avg, color=color, linestyle="--", linewidth=1)

ax.set(
    title="Sequential vs. random access on Brooks (CPU 0)",
    xlabel="Measured trial",
    ylabel="Traversal time (ms)",
    xticks=runs,
)
ax.grid(axis="y", alpha=0.25)
ax.legend()
fig.tight_layout()

output = Path("results/figures/memory_access_measured.png")
output.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(output, dpi=300)
print(f"Plotted 20 trials. Saved {output}")
