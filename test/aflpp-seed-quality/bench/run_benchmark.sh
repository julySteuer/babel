#!/usr/bin/env bash
# Repeated, CPU-pinned trials of plain AFL++ from Nautilus seeds and from Grammarinator seeds, then llvm-cov replay and
# analysis. This is the benchmark script of ../nautilus-grammarinator-coverage with this folder's bench/trial.sh and
# bench/analyze.py, and the same docker image (it contains this folder too). Settings and resuming work as described
# there, e.g.
#
#   RUNS=10 DURATION=24h test/aflpp-seed-quality/bench/run_benchmark.sh
#   TARGETS=json RUNS=2 DURATION=10m test/aflpp-seed-quality/bench/run_benchmark.sh
#
# "nautilus" and "grammarinator" in the results are the seed generators; AFL++ fuzzes in both. Each trial generates
# its own seed set (1000 seeds, the default of SEEDS in the Justfile), so the trials sample the generator, not one set.
# Results: test/aflpp-seed-quality/results/<DURATION>x<RUNS>/ (RESULTS to change it). Do not set SKIP_BUILD=1 with an
# image built before this folder existed or changed.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
SUITE=$(dirname "$HERE") exec "$HERE/../../nautilus-grammarinator-coverage/bench/run_benchmark.sh" "$@"
