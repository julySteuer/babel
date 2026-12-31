"""Compares all replayed trials of a results directory (<results>/<target>/<fuzzer>/trial-NN/replay.csv).

    python3 bench/analyze.py <results-dir>

Writes into <results-dir>/<target>/analysis:
  <metric>-over-time.png   median and range (minimum to maximum) of the trials, logarithmic time axis
  <metric>-final.png       every trial's final value
  final.csv                one row per trial
  stats.txt                medians, two-sided Mann-Whitney U test and Vargha-Delaney A12 (only with at least 2 trials per fuzzer)
and <results-dir>/summary.txt with the reports of all targets.
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path
from statistics import median

import matplotlib

matplotlib.use("Agg")  # only writes files, no window needed

import matplotlib.pyplot as plt
import numpy as np
from scipy.stats import mannwhitneyu

FUZZERS = {"nautilus": ("Nautilus (LibAFL)", "tab:purple"), "grammarinator": ("Grammarinator + AFL++", "tab:green")}
METRICS = ("branches", "lines", "functions")


def load(results: Path) -> dict[str, dict[str, list[dict]]]:
    trials = {}
    for fuzzer in FUZZERS:
        trials[fuzzer] = {}
        for path in sorted((results / fuzzer).glob("trial-*/replay.csv")):
            with path.open(newline="") as handle:
                trials[fuzzer][path.parent.name] = [{k: float(v) for k, v in row.items()} for row in csv.DictReader(handle)]
    return trials


def a12(first: list[float], second: list[float]) -> float:
    """Probability that a random trial of `first` is better than one of `second`; ties count half."""
    wins = sum((a > b) + 0.5 * (a == b) for a in first for b in second)
    return wins / (len(first) * len(second))


def draw_over_time(axes, trials: dict, metric: str, linewidth: float = 2) -> None:
    """Median (line) and range (shaded) of the trials of each fuzzer. Also used by plot_overview.py."""
    for fuzzer, runs in trials.items():
        if not runs:
            continue
        label, color = FUZZERS[fuzzer]
        times = sorted({row["seconds"] for rows in runs.values() for row in rows})
        values = []
        for rows in runs.values():
            seconds = [row["seconds"] for row in rows]
            index = np.searchsorted(seconds, times, side="right") - 1
            values.append([rows[i][f"{metric}_covered"] if i >= 0 else np.nan for i in index])
        values = np.array(values)
        complete = ~np.isnan(values).any(axis=0)  # a median over only some of the trials would jump
        x, y = np.array(times)[complete], values[:, complete]
        axes.step(x, np.median(y, axis=0), where="post", color=color, linewidth=linewidth, label=f"{label} (n = {len(runs)})")
        axes.fill_between(x, y.min(axis=0), y.max(axis=0), step="post", color=color, alpha=0.2, linewidth=0)
    axes.set_xscale("log")


def plot_over_time(trials: dict, target: str, metric: str, output: Path) -> None:
    figure, axes = plt.subplots(figsize=(10, 5))
    draw_over_time(axes, trials, metric)
    axes.set_xlabel("Time in seconds (log scale)")
    axes.set_ylabel(f"{target} {metric} covered (llvm-cov)")
    axes.set_title(f"{target}: {metric} covered over time, median and range of the trials")
    axes.grid(True, alpha=0.3)
    axes.legend(loc="lower right")
    figure.tight_layout()
    figure.savefig(output, dpi=200)
    plt.close(figure)


def plot_final(trials: dict, target: str, metric: str, output: Path) -> None:
    present = [f for f in FUZZERS if trials[f]]
    values = [[rows[-1][f"{metric}_covered"] for rows in trials[f].values()] for f in present]
    figure, axes = plt.subplots(figsize=(6, 5))
    axes.boxplot(values, showfliers=False)
    for position, (fuzzer, points) in enumerate(zip(present, values), start=1):
        offsets = np.linspace(-0.12, 0.12, len(points)) if len(points) > 1 else [0]
        axes.scatter(position + np.array(offsets), points, color=FUZZERS[fuzzer][1], s=22, zorder=3)
    axes.set_xticks(range(1, len(present) + 1), [FUZZERS[f][0] for f in present])
    axes.set_ylabel(f"{target} {metric} covered at the end")
    axes.grid(True, axis="y", alpha=0.3)
    figure.tight_layout()
    figure.savefig(output, dpi=200)
    plt.close(figure)


def analyze(results: Path, target: str) -> str | None:
    trials = load(results)
    if not any(trials.values()):
        return None
    out = results / "analysis"
    out.mkdir(exist_ok=True)

    with (out / "final.csv").open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["fuzzer", "trial", "inputs", *(f"{m}_covered" for m in METRICS)])
        for fuzzer, runs in trials.items():
            for name, rows in runs.items():
                writer.writerow([fuzzer, name, int(rows[-1]["inputs"]), *(int(rows[-1][f"{m}_covered"]) for m in METRICS)])

    report = [f"target: {target}", "trials: " + ", ".join(f"{f} {len(r)}" for f, r in trials.items())]
    for metric in METRICS:
        plot_over_time(trials, target, metric, out / f"{metric}-over-time.png")
        plot_final(trials, target, metric, out / f"{metric}-final.png")
        nautilus, grammarinator = (
            [rows[-1][f"{metric}_covered"] for rows in trials[f].values()] for f in ("nautilus", "grammarinator")
        )
        report.append(f"\n{metric}")
        for name, values in (("nautilus", nautilus), ("grammarinator", grammarinator)):
            if values:
                report.append(f"  {name:14} median {median(values):.0f}  min {min(values):.0f}  max {max(values):.0f}")
        if len(nautilus) >= 2 and len(grammarinator) >= 2:
            p = mannwhitneyu(grammarinator, nautilus, alternative="two-sided").pvalue
            report.append(f"  median difference (grammarinator - nautilus): {median(grammarinator) - median(nautilus):.0f}")
            report.append(f"  Mann-Whitney U, two-sided: p = {p:.3g}")
            report.append(f"  A12 (grammarinator better than nautilus): {a12(grammarinator, nautilus):.2f}")
        else:
            report.append("  no statistical test: needs at least 2 trials per fuzzer")
    text = "\n".join(report) + "\n"
    (out / "stats.txt").write_text(text)
    return text


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("results", type=Path)
    args = parser.parse_args()

    reports = []
    for directory in sorted(p for p in args.results.iterdir() if p.is_dir()):
        report = analyze(directory, directory.name)
        if report:
            reports.append(report)
    if not reports:
        parser.error(f"no <target>/<fuzzer>/trial-*/replay.csv under {args.results}")
    summary = "\n".join(reports)
    (args.results / "summary.txt").write_text(summary)
    print(summary, end="")
    print(f"written to {args.results}")


if __name__ == "__main__":
    main()
