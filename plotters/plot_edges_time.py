"""Edge coverage over wall-clock time with a logarithmic time axis, one line per fuzzer. Both inputs are CSV files with
the columns step,edges,seconds (written by test/nautilus-grammarinator-coverage).

    uv run --all-packages python plotters/plot_edges_time.py <nautilus.csv> <grammarinator.csv> <plot.png>
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # only writes files, no window needed

import matplotlib.pyplot as plt


def load_series(path: Path) -> tuple[list[float], list[int]]:
    """(seconds, edges) of every sample after time 0, which a logarithmic axis cannot show."""
    with path.open(newline="") as handle:
        samples = [(float(row["seconds"]), int(row["edges"])) for row in csv.DictReader(handle)]
    samples = [s for s in samples if s[0] > 0]
    return [s[0] for s in samples], [s[1] for s in samples]


def plot(series: list[tuple[str, str, list[float], list[int]]], output: Path) -> None:
    figure, axes = plt.subplots(figsize=(10, 5))
    for label, color, seconds, edges in series:
        # coverage only changes at a sample, so no slopes are interpolated between two of them
        axes.step(seconds, edges, where="post", linewidth=2, color=color, label=label)
    axes.set_xscale("log")
    axes.set_ylim(bottom=0)
    axes.set_xlabel("Time in seconds (log scale)")
    axes.set_ylabel("Edges covered (cumulative)")
    axes.set_title("SQLite edge coverage over time: Nautilus vs Grammarinator (AFL++ greybox)")
    axes.grid(True, which="major", alpha=0.4)
    axes.grid(True, which="minor", axis="x", alpha=0.15)
    axes.legend(loc="lower right")
    figure.tight_layout()
    output.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(output, dpi=200)
    plt.close(figure)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("nautilus", type=Path)
    parser.add_argument("grammarinator", type=Path)
    parser.add_argument("output", type=Path, help="where to write the plot; the suffix sets the format (.png, .pdf, .svg)")
    args = parser.parse_args()

    series = [
        ("Nautilus", "tab:purple", *load_series(args.nautilus)),
        ("Grammarinator + AFL++", "tab:green", *load_series(args.grammarinator)),
    ]
    plot(series, args.output)
    print(f"plotted to {args.output}")


if __name__ == "__main__":
    main()
