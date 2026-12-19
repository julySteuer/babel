"""Compares all replayed trials of a results directory (<results>/<target>/<seeder>/trial-NN/<seeder>/{seeds,replay}.csv):
AFL++ from Nautilus seeds against AFL++ from Grammarinator seeds. The plots and statistics are those of the coverage
test's bench/analyze.py; this adds the coverage of the seeds alone (before AFL++ ran) to the report.

    python3 bench/analyze.py <results-dir>

Writes into <results-dir>/<target>/analysis: <metric>-over-time.png, <metric>-final.png, final.csv, stats.txt, and
<results-dir>/summary.txt with the reports of all targets.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "nautilus-grammarinator-coverage" / "bench"))
import analyze as base  # noqa: E402

# same keys as the coverage test (its fuzzers there, the seed generators here), so its statistics code applies as is
base.FUZZERS = {
    "nautilus": ("AFL++, Nautilus seeds", "tab:purple"),
    "grammarinator": ("AFL++, Grammarinator seeds", "tab:green"),
}


def read(path: Path) -> list[dict]:
    with path.open(newline="") as handle:
        return [{k: float(v) for k, v in row.items()} for row in csv.DictReader(handle)]


def load(results: Path) -> dict[str, dict[str, list[dict]]]:
    """Replaces the coverage test's loader: here a trial keeps its files in a subfolder named after the seeder."""
    return {s: {p.parent.parent.name: read(p) for p in sorted((results / s).glob(f"trial-*/{s}/replay.csv"))}
            for s in base.FUZZERS}


base.load = load


def seeds_report(results: Path) -> str:
    lines = ["\nseeds alone (before AFL++), median over the trials"]
    for seeder in base.FUZZERS:
        trials = [read(p)[0] for p in sorted((results / seeder).glob(f"trial-*/{seeder}/seeds.csv"))]
        if not trials:
            continue
        values = {k: median(t[k] for t in trials) for k in ("seeds", "distinct", "in_queue", *(f"{m}_covered" for m in base.METRICS))}
        lines.append(f"  {seeder:14} {values['seeds']:.0f} seeds, {values['distinct']:.0f} distinct, {values['in_queue']:.0f} in the AFL++ queue; "
                     + ", ".join(f"{m} {values[f'{m}_covered']:.0f}" for m in base.METRICS))
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("results", type=Path)
    args = parser.parse_args()

    reports = []
    for directory in sorted(p for p in args.results.iterdir() if p.is_dir()):
        report = base.analyze(directory, directory.name)
        if report:
            report += seeds_report(directory)
            (directory / "analysis" / "stats.txt").write_text(report)
            reports.append(report)
    if not reports:
        parser.error(f"no <target>/<seeder>/trial-*/<seeder>/replay.csv under {args.results}")
    summary = "\n".join(reports)
    (args.results / "summary.txt").write_text(summary)
    print(summary, end="")
    print(f"written to {args.results}")


if __name__ == "__main__":
    main()
