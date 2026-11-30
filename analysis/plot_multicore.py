# plot_multicore.py
# makes the 3 Experiment C figures from data/processed/multicore_all.csv
#
#   fig1_compute_vs_memory.png  - speedup, compute vs memory (close pinning)
#   fig2_placement.png          - close vs spread: compute efficiency + memory bandwidth
#   fig3_false_sharing.png      - false sharing vs padded counters
#
# run from repo root: python3 analysis/plot_multicore.py

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/processed/multicore_all.csv"
OUT = ROOT / "results/figures"
OUT.mkdir(parents=True, exist_ok=True)

BLUE, ORANGE, GREEN = "#2a78d6", "#eb6834", "#1baf7a"
INK, MUTED, GRID = "#1f1f1e", "#6b6a64", "#e4e3dd"
TICKS = [1, 2, 4, 8, 16, 32, 64, 128]
BYTES_READ = 2048 * 1024 * 1024 * 5  # 2GB array read 5 times

plt.rcParams.update({
    "font.size": 10,
    "axes.edgecolor": MUTED,
    "axes.labelcolor": MUTED,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.color": GRID,
    "grid.linewidth": 0.8,
    "axes.axisbelow": True,
    "legend.frameon": False,
})


def load():
    raw = pd.read_csv(DATA)
    # median of the 5 reps for each config
    df = raw.groupby(["workload", "pin", "threads"], as_index=False)["seconds"].median()
    base = df[df.threads == 1].set_index(["workload", "pin"])["seconds"]
    df["speedup"] = [base[(w, p)] / s for w, p, s in zip(df.workload, df.pin, df.seconds)]
    df["efficiency"] = df.speedup / df.threads
    return df


def pick(df, workload, pin):
    return df[(df.workload == workload) & (df.pin == pin)].sort_values("threads")


def thread_axis(ax):
    ax.set_xscale("log", base=2)
    ax.set_xticks(TICKS)
    ax.set_xticklabels(TICKS)
    ax.set_xlabel("threads")


def title(ax, text):
    ax.set_title(text, loc="left", color=INK, fontsize=11)


def fig1(df):
    comp = pick(df, "compute", "close")
    mem = pick(df, "memory", "close")

    fig, ax = plt.subplots(figsize=(6.5, 4.5))
    ax.plot(TICKS, TICKS, "--", color=MUTED, lw=1.2, label="ideal")
    ax.plot(comp.threads, comp.speedup, "-o", color=BLUE, lw=2, ms=5, label="compute (control)")
    ax.plot(mem.threads, mem.speedup, "-s", color=ORANGE, lw=2, ms=5, label="memory")

    thread_axis(ax)
    ax.set_yscale("log", base=2)
    ax.set_yticks(TICKS)
    ax.set_yticklabels(TICKS)
    ax.set_ylabel("speedup  T(1) / T(n)")
    title(ax, "Compute scales, memory hits a wall")

    # label the last point of each line
    last_c, last_m = comp.iloc[-1], mem.iloc[-1]
    ax.annotate(f"{last_c.speedup:.0f}x", (last_c.threads, last_c.speedup),
                xytext=(6, 0), textcoords="offset points", va="center", color=INK)
    ax.annotate(f"{last_m.speedup:.0f}x", (last_m.threads, last_m.speedup),
                xytext=(6, 0), textcoords="offset points", va="center", color=INK)

    ax.legend(loc="upper left")
    fig.text(0.01, 0.01, "EPYC 7V13 x2 (128 cores), threads pinned close, median of 5 runs",
             color=MUTED, fontsize=8)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(OUT / "fig1_compute_vs_memory.png", dpi=200)
    plt.close(fig)


def fig2(df):
    fig, (left, right) = plt.subplots(1, 2, figsize=(11, 4.3))

    # left: compute efficiency, close vs spread
    for pin, color, marker in [("close", BLUE, "o"), ("spread", GREEN, "^")]:
        d = pick(df, "compute", pin)
        left.plot(d.threads, d.efficiency, f"-{marker}", color=color, lw=2, ms=5, label=pin)
    thread_axis(left)
    left.set_ylim(0, 1.1)
    left.set_ylabel("parallel efficiency  S(n) / n")
    title(left, "Compute: efficiency drops past 8 busy cores per socket")
    left.axvline(8, color=MUTED, ls=":", lw=1)
    left.axvline(16, color=MUTED, ls=":", lw=1)
    left.text(7.6, 0.42, "close: 8 cores busy\non one socket ", color=MUTED, fontsize=8, ha="right")
    left.text(17, 0.42, " spread: 8 busy\n on each socket", color=MUTED, fontsize=8)
    left.legend(loc="lower left")

    # right: memory bandwidth, close vs spread
    for pin, color, marker in [("close", BLUE, "o"), ("spread", GREEN, "^")]:
        d = pick(df, "memory", pin)
        right.plot(d.threads, BYTES_READ / d.seconds / 1e9, f"-{marker}", color=color,
                   lw=2, ms=5, label=pin)
    thread_axis(right)
    right.set_ylim(0, None)
    right.set_ylabel("memory bandwidth (GB/s)")
    title(right, "Memory: one chiplet's link caps bandwidth")
    right.annotate("close: 8 threads on 1 CCD\n~43 GB/s", xy=(8, 43), xytext=(11, 12),
                   color=INK, fontsize=8, arrowprops=dict(arrowstyle="-", color=MUTED))
    right.annotate("spread: 8 threads on 8 CCDs\n~107 GB/s", xy=(8, 107), xytext=(1.05, 160),
                   color=INK, fontsize=8, arrowprops=dict(arrowstyle="-", color=MUTED))
    right.legend(loc="upper left")

    fig.text(0.01, 0.01, "close = fill one 8-core CCD at a time; spread = one thread per CCD in turn. "
             "Median of 5 runs.", color=MUTED, fontsize=8)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(OUT / "fig2_placement.png", dpi=200)
    plt.close(fig)


def fig3(df):
    fs = pick(df, "falseshare", "close")
    pad = pick(df, "padded", "close")

    fig, ax = plt.subplots(figsize=(6.5, 4.5))
    ax.plot(pad.threads, pad.seconds, "-o", color=GREEN, lw=2, ms=5, label="padded (64 B apart)")
    ax.plot(fs.threads, fs.seconds, "-D", color=ORANGE, lw=2, ms=5, label="false sharing (8 B apart)")

    thread_axis(ax)
    ax.set_xticks(TICKS[:-1])
    ax.set_xticklabels(TICKS[:-1])
    ax.set_xlim(0.8, 80)
    ax.set_yscale("log")
    ax.set_yticks([0.01, 0.1, 1, 10])
    ax.set_yticklabels(["0.01", "0.1", "1", "10"])
    ax.set_ylabel("time (s), log scale - lower is better")
    title(ax, "Same work, different spacing: 38x slower at 2 threads")

    fs2 = fs[fs.threads == 2].iloc[0]
    pad2 = pad[pad.threads == 2].iloc[0]
    ax.annotate(f"{fs2.seconds:.1f} s", (2, fs2.seconds), xytext=(6, 6),
                textcoords="offset points", color=INK)
    ax.annotate(f"{pad2.seconds:.2f} s", (2, pad2.seconds), xytext=(-8, -16), ha="right",
                textcoords="offset points", color=INK)

    ax.legend(loc="center right")
    fig.text(0.01, 0.01, "Each thread increments its own counter. Threads pinned close, median of 5 runs.",
             color=MUTED, fontsize=8)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(OUT / "fig3_false_sharing.png", dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    df = load()
    fig1(df)
    fig2(df)
    fig3(df)
    print("saved figures to", OUT)
