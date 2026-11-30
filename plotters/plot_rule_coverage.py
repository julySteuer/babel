"""Scatter plot of a nautilus-antlr-test (or grammarinator-antlr-test) --output-json file, one point per grammar:
the total number of ANTLR rules of the grammar (x) against the percentage of covered rules (y). Horizontal lines mark the
mean and the median coverage over the plotted grammars.

    uv run --all-packages python plotters/plot_rule_coverage.py <results.json> <plot.png>
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import mean, median

import matplotlib

matplotlib.use("Agg")  # only writes files, no window needed

import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter, ScalarFormatter


def load_points(results: Path) -> tuple[list[int], list[float]]:
    """(total rules, coverage) of every grammar that was measured. Errored grammars are left out even if they have
    numbers: a failed antlr4-parse reports a coverage of 0 that is not a measurement."""
    grammars = json.loads(results.read_text())["grammars"]
    measured = [g for g in grammars if g["status"] == "ok" and "coverage" in g]
    return [g["total_rules"] for g in measured], [g["coverage"] for g in measured]


def plot(total: list[int], coverage: list[float], output: Path, x_scale: str = "log") -> None:
    figure, axes = plt.subplots(figsize=(10, 6))
    axes.scatter(total, coverage, s=18, alpha=0.6, edgecolors="none")
    if x_scale == "log":
        axes.set_xscale("log")
        axes.xaxis.set_major_formatter(ScalarFormatter())
    if x_scale == "linear":
        axes.set_xlim(left=0)
    # every grammar counts once, however many rules it has
    for label, value, style, color in (
        ("Mean", mean(coverage), "--", "tab:red"),
        ("Median", median(coverage), "-", "tab:orange"),
    ):
        axes.axhline(value, linestyle=style, color=color, linewidth=1.5, label=f"{label}: {value:.2%}")
    axes.legend(loc="lower left")
    axes.set_ylim(0, 1.03)
    axes.yaxis.set_major_formatter(PercentFormatter(xmax=1))
    axes.set_xlabel("Total rules in the grammar" + (" (log scale)" if x_scale == "log" else ""))
    axes.set_ylabel("Rule coverage")
    axes.set_title(f"ANTLR rule coverage per grammar (n = {len(total)})")
    axes.grid(True, alpha=0.3)
    figure.tight_layout()
    output.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(output, dpi=200)
    plt.close(figure)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("results", type=Path, help="JSON file written with --output-json")
    parser.add_argument("output", type=Path, help="where to write the plot; the suffix sets the format (.png, .pdf, .svg)")
    parser.add_argument("--x-scale", choices=["log", "linear"], default="log", help="scale of the x axis")
    args = parser.parse_args()

    total, coverage = load_points(args.results)
    if not total:
        parser.error(f"no successfully measured grammar in {args.results}")
    plot(total, coverage, args.output, args.x_scale)
    print(f"plotted {len(total)} grammars to {args.output}")


if __name__ == "__main__":
    main()
