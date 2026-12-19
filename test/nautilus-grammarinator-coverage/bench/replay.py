"""Coverage over time of one trial, measured by replaying its saved inputs in the order they were found through the
llvm-cov build of the harness (build/cov). Both fuzzers are measured this way, so their numbers are comparable.

    python3 bench/replay.py <target> <nautilus|grammarinator> <trial-dir> <duration-seconds>

Writes <trial-dir>/replay.csv. Only the target's SOURCES (targets/<target>/target.sh) are counted, not the harness.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BATCH = 500  # inputs per process
INPUT_TIMEOUT = 5  # seconds per input, higher than the fuzzing timeout of 2s because the llvm-cov build is slower
METRICS = ("branches", "lines", "functions")


def nautilus_inputs(trial: Path) -> list[tuple[float, Path]]:
    """A corpus file is named <execution - 1>; the CSV row with step == execution says when it was found."""
    found: dict[int, float] = {}
    with (trial / "nautilus.csv").open(newline="") as handle:
        for row in csv.DictReader(handle):
            found.setdefault(int(row["step"]), float(row["seconds"]))
    files = [f for f in (trial / "nautilus-corpus").iterdir() if f.is_file()]
    missing = [f.name for f in files if int(f.name) + 1 not in found]
    if missing:
        sys.exit(f"{len(missing)} nautilus input(s) have no row in nautilus.csv, e.g. {missing[:3]}")
    return [(found[int(f.name) + 1], f) for f in files]


def grammarinator_inputs(trial: Path) -> list[tuple[float, Path]]:
    """AFL++ puts the discovery time in milliseconds into the queue file name, and the decoder keeps the name."""
    files = [f for f in (trial / "grammarinator-corpus").iterdir() if f.is_file()]
    queue = [f for f in (trial / "grammarinator-afl" / "default" / "queue").iterdir() if f.is_file()]
    if len(files) != len(queue):
        sys.exit(f"decoded {len(files)} input(s), but the AFL++ queue has {len(queue)}")
    inputs = []
    for f in files:
        match = re.search(r"[,_]time[:_](\d+)", f.name)
        if match is None:
            sys.exit(f"no discovery time in the file name {f.name!r}")
        inputs.append((int(match.group(1)) / 1000, f))
    return inputs


def checkpoints(duration: float) -> list[float]:
    """About 40 times spaced evenly on a log axis from 10s on, plus round ones and the end of the run."""
    first = min(10.0, duration)
    spaced = {round(first * (duration / first) ** (i / 39), 1) for i in range(40)}
    rounded = {t for t in (60, 600, 3600, 21600, 86400) if t <= duration}
    return sorted(spaced | rounded | {float(duration)})


def replay(cov_bin: Path, files: list[Path], profiles: Path, scratch: Path) -> int:
    """Runs the inputs and returns how many of them did not finish (timeout or crash)."""
    env = os.environ | {"LLVM_PROFILE_FILE": str(profiles / "%p-%m.profraw"), "COV_INPUT_TIMEOUT": str(INPUT_TIMEOUT)}

    def run(batch: list[Path]) -> bool:
        # cwd is a scratch directory: inputs may write files (SQLite: ATTACH, VACUUM INTO)
        result = subprocess.run(
            [str(cov_bin), *map(str, batch)], cwd=scratch, env=env, check=False,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        return result.returncode == 0

    failed = 0
    for start in range(0, len(files), BATCH):
        batch = files[start : start + BATCH]
        if not run(batch):
            # a timeout ends the process without writing the batch's profile: one process per input
            failed += sum(not run([f]) for f in batch)
    return failed


def summarize(cov_bin: Path, sources: list[str], profile: Path) -> dict[str, tuple[int, int]]:
    output = subprocess.run(
        ["llvm-cov", "export", str(cov_bin), f"-instr-profile={profile}", "-summary-only"],
        capture_output=True, check=True,
    ).stdout
    counted = {str(cov_bin.parent / "src" / source) for source in sources}
    entries = [e for e in json.loads(output)["data"][0]["files"] if e["filename"] in counted]
    if not entries:
        sys.exit(f"llvm-cov reports none of the source files: {sorted(counted)}")
    missing = counted - {e["filename"] for e in entries}
    if missing and not summarize.warned:  # files with only data and no functions (tables) are not in the report: no code to cover
        summarize.warned = True
        print(f"note: no code in {', '.join(sorted(Path(m).name for m in missing))}", file=sys.stderr)
    return {m: tuple(sum(e["summary"][m][k] for e in entries) for k in ("covered", "count")) for m in METRICS}


summarize.warned = False


def measure(target: str, inputs: list[tuple[float, Path]], times: list[float]) -> list[dict]:
    """Replays (time found, file) pairs and returns the cumulative coverage at each of the given times. Also used by
    ../aflpp-seed-quality/bench/replay.py."""
    build = ROOT / "build" / target
    cov_bin = build / "cov"
    sources = (build / "cov-sources.txt").read_text().split()
    inputs = sorted(inputs, key=lambda i: (i[0], i[1].name))
    if not inputs:
        sys.exit("no inputs to replay")

    rows, done, failed, current = [], 0, 0, None
    with tempfile.TemporaryDirectory(prefix="replay-") as tmp:
        tmp_path = Path(tmp)
        total, profiles, scratch = tmp_path / "total.profdata", tmp_path / "raw", tmp_path / "scratch"
        profiles.mkdir()
        scratch.mkdir()
        for time in times:
            end = done
            # the last checkpoint takes everything, also inputs saved while the fuzzer was shutting down
            while end < len(inputs) and (inputs[end][0] <= time or time == times[-1]):
                end += 1
            if end > done:
                failed += replay(cov_bin, [f for _, f in inputs[done:end]], profiles, scratch)
                raw = list(profiles.glob("*.profraw"))
                if raw:
                    merged = tmp_path / "merged.profdata"
                    previous = [str(total)] if total.exists() else []
                    subprocess.run(
                        ["llvm-profdata", "merge", "-sparse", *previous, *map(str, raw), "-o", str(merged)], check=True
                    )
                    merged.replace(total)
                    for f in raw:
                        f.unlink()
                    current = summarize(cov_bin, sources, total)
                done = end
            if current is not None:
                row = {"seconds": time, "inputs": done}
                for metric, (covered, count) in current.items():
                    row |= {f"{metric}_covered": covered, f"{metric}_total": count}
                rows.append(row)
            print(f"[replay] t={time:>9.1f}s inputs={done}/{len(inputs)}", flush=True)

    if not rows:
        sys.exit("replaying produced no coverage profile")
    print(f"[replay] done: {len(inputs)} inputs, {failed} did not finish, "
          f"{rows[-1]['branches_covered']}/{rows[-1]['branches_total']} branches")
    return rows


def write_csv(rows: list[dict], path: Path) -> None:
    partial = path.with_name(path.name + ".tmp")
    with partial.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    partial.replace(path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("target", help="name of a folder in targets/")
    parser.add_argument("fuzzer", choices=["nautilus", "grammarinator"])
    parser.add_argument("trial", type=Path)
    parser.add_argument("duration", type=float, help="length of the fuzzing run in seconds")
    args = parser.parse_args()

    trial = args.trial.resolve()
    load = nautilus_inputs if args.fuzzer == "nautilus" else grammarinator_inputs
    rows = measure(args.target, load(trial), checkpoints(args.duration))
    write_csv(rows, trial / "replay.csv")


if __name__ == "__main__":
    main()
