"""Coverage of AFL++ from one seed set, measured by replaying the seeds and then everything AFL++ found, in the order it
was found, through the llvm-cov build of the coverage test (../nautilus-grammarinator-coverage/build/<target>/cov).
Uses that test's replay code.

    python3 bench/replay.py <target> <nautilus|grammarinator> <dir> <duration-seconds>

<dir> holds <seeder>/seeds and <seeder>/afl: out/<target> of `just run`, or one benchmark trial. Writes into <dir>/<seeder>/:
  seeds.csv   the seeds alone: how many, how many distinct, how many AFL++ took into its queue, and their coverage
  replay.csv  coverage over time of the seeds plus AFL++'s finds (the columns of the coverage test's replay.csv)
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "nautilus-grammarinator-coverage" / "bench"))
from replay import checkpoints, measure, write_csv  # noqa: E402

TIME = re.compile(r"[,_]time[:_](\d+)")
SEED = re.compile(r"[,_]orig[:_]")  # AFL++'s copy of a seed


def queue(afl: Path) -> tuple[list[tuple[float, Path]], int]:
    """What AFL++ found (time from the file name, in milliseconds), and how many seeds it took into its queue. Its
    copies of the seeds are not replayed: AFL++ trims queue entries in place, the seeds are replayed as generated."""
    found, seeds = [], 0
    for f in (afl / "default" / "queue").iterdir():
        if not f.is_file() or not f.name.startswith("id"):
            continue
        if SEED.search(f.name):
            seeds += 1
            continue
        match = TIME.search(f.name)
        if match is None:
            sys.exit(f"no discovery time in the file name {f.name!r}")
        found.append((int(match.group(1)) / 1000, f))
    return found, seeds


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("target", help="name of a folder in ../nautilus-grammarinator-coverage/targets/")
    parser.add_argument("seeder", choices=["nautilus", "grammarinator"])
    parser.add_argument("dir", type=Path)
    parser.add_argument("duration", type=float, help="length of the fuzzing run in seconds")
    args = parser.parse_args()

    out = args.dir.resolve() / args.seeder
    seeds = [f for f in (out / "seeds").iterdir() if f.is_file()]
    if not seeds:
        sys.exit(f"no seeds in {out / 'seeds'}")
    found, in_queue = queue(out / "afl")

    # t = 0: the seeds alone; then the coverage test's checkpoints
    rows = measure(args.target, [(0.0, f) for f in seeds] + found, [0.0, *checkpoints(args.duration)])
    if rows[0]["seconds"] != 0:
        sys.exit("the seeds produced no coverage profile (did every seed time out?)")
    distinct = len({hashlib.sha256(f.read_bytes()).digest() for f in seeds})
    write_csv([{"seeds": len(seeds), "distinct": distinct, "in_queue": in_queue} | rows[0]], out / "seeds.csv")
    write_csv(rows[1:], out / "replay.csv")
    print(f"[replay] seeds: {len(seeds)} ({distinct} distinct, {in_queue} in the AFL++ queue), "
          f"{rows[0]['branches_covered']}/{rows[0]['branches_total']} branches; "
          f"after fuzzing: {rows[-1]['branches_covered']} branches")


if __name__ == "__main__":
    main()
