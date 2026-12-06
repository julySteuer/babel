#!/usr/bin/env bash
# One step of one trial, run INSIDE the container (see run_benchmark.sh). The trial's directory is mounted at out/<target>/.
#   bench/trial.sh fuzz   <target> <nautilus|grammarinator> <duration, e.g. 24h>
#   bench/trial.sh replay <target> <nautilus|grammarinator> <duration in seconds>
set -euo pipefail
cd "$(dirname "$0")/.."
step=$1 target=$2 fuzzer=$3 duration=$4
out=out/$target

# files are written as root: hand them to the user who started the benchmark, also if the step fails
trap '[ -z "${HOST_UID:-}" ] || chown -R "$HOST_UID:$HOST_GID" "$out"' EXIT

die() { echo "error: $*" >&2; exit 1; }
count() { find "$1" -maxdepth 1 -type f | wc -l; }

case "$step" in
  fuzz)
    # an earlier, unfinished attempt must not leak into this one
    find "$out" -mindepth 1 -delete
    case "$fuzzer" in
      nautilus)
        just nautilus-run "$target" "$duration"
        [ "$(count "$out/nautilus-corpus")" -gt 0 ] || die "nautilus saved no inputs"
        ;;
      grammarinator)
        just grammarinator-run "$target" "$duration"
        # the recipe ignores afl-fuzz's exit status, so check that it really ran
        [ -s "$out/grammarinator-afl/default/plot_data" ] || die "afl-fuzz did not run (no plot_data)"
        [ -s "$out/grammarinator-afl/default/fuzzer_stats" ] || die "afl-fuzz wrote no fuzzer_stats"
        just grammarinator-report "$target"
        [ "$(count "$out/grammarinator-corpus")" -gt 0 ] || die "no decoded inputs were copied to out/"
        # a run that ended early (crash, out of memory) must not count as a full trial
        ran=$(awk -F': *' '/^run_time/{print $2}' "$out/grammarinator-afl/default/fuzzer_stats")
        [ "$ran" -ge $(( ${DURATION_SECONDS:?} * 95 / 100 )) ] || die "afl-fuzz ran only ${ran}s of ${DURATION_SECONDS}s"
        ;;
      *) die "unknown fuzzer $fuzzer" ;;
    esac
    ;;
  replay)
    python3 bench/replay.py "$target" "$fuzzer" "$out" "$duration"
    ;;
  *) die "unknown step $step" ;;
esac
