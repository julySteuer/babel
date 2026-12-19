#!/usr/bin/env bash
# Repeated, CPU-pinned trials of Nautilus and Grammarinator + AFL++, then coverage replay and analysis.
# Runs on the HOST and only needs docker (or podman) and bash. Start it from anywhere:
#
#   RUNS=10 DURATION=24h test/nautilus-grammarinator-coverage/bench/run_benchmark.sh
#   TARGETS=json RUNS=1 DURATION=1h test/nautilus-grammarinator-coverage/bench/run_benchmark.sh   # one run, no statistics
#
# Settings (environment variables):
#   TARGETS    targets (folders in targets/), e.g. "sqlite json" (default: all)
#   RUNS       trials per fuzzer                                  (default 10)
#   DURATION   fuzzing time per trial: <n>s, <n>m, <n>h or <n>d   (default 24h)
#   CPUS       CPUs to use, one trial each, e.g. "2,3,4,5"        (default: one per physical core, two cores left free)
#   MEMORY     memory limit per container                         (default 8g)
#   RESULTS    results directory; use the same one to resume      (default <fuzzer dir>/results/<DURATION>x<RUNS>)
#   IMAGE      image name                                         (default babel-bench)
#   SKIP_BUILD 1 = use the existing image
#   ENGINE     docker or podman                                   (default docker)
#   SUITE      test folder whose bench/trial.sh and bench/analyze.py run the trials (default: this one). Set by
#              ../aflpp-seed-quality/bench/run_benchmark.sh, which reuses this script and the image.
#
# Phases: build the image once -> fuzz all trials -> replay all trials (only after ALL fuzzing is done, so that it
# cannot slow a fuzzer down) -> analysis. Finished steps are skipped when the script is started again.
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
FUZZ_DIR=$(dirname "$HERE")
REPO=$(cd "$FUZZ_DIR/../.." && pwd)
IN=/app/test/nautilus-grammarinator-coverage
SUITE=$(cd "${SUITE:-$FUZZ_DIR}" && pwd)
case $SUITE in "$REPO"/*) ;; *) echo "error: SUITE must be inside $REPO" >&2; exit 1 ;; esac
SUITE_IN=/app/${SUITE#"$REPO"/}   # the suite inside the container

ALL_TARGETS=$(ls "$FUZZ_DIR/targets" | paste -sd' ' -)
TARGETS=${TARGETS:-all}
[ "$TARGETS" != all ] || TARGETS=$ALL_TARGETS
read -r -a targets <<<"$TARGETS"
RUNS=${RUNS:-10}
DURATION=${DURATION:-24h}
MEMORY=${MEMORY:-8g}
IMAGE=${IMAGE:-babel-bench}
ENGINE=${ENGINE:-docker}
RESULTS=${RESULTS:-$SUITE/results/${DURATION}x${RUNS}}

die() { echo "error: $*" >&2; exit 1; }
log() { echo "[$(date '+%F %T')] $*"; }

[[ $DURATION =~ ^([0-9]+)([smhd])$ ]] || die "DURATION must look like 30s, 15m, 24h or 2d"
case ${BASH_REMATCH[2]} in s) unit=1 ;; m) unit=60 ;; h) unit=3600 ;; d) unit=86400 ;; esac
SECONDS_TOTAL=$(( BASH_REMATCH[1] * unit ))
[[ $RUNS =~ ^[1-9][0-9]*$ ]] || die "RUNS must be a positive number"
for t in "${targets[@]}"; do [ -f "$FUZZ_DIR/targets/$t/target.sh" ] || die "unknown target $t (there are: $ALL_TARGETS)"; done
command -v "$ENGINE" >/dev/null || die "$ENGINE is not installed"

if [ -z "${CPUS:-}" ]; then
  command -v lscpu >/dev/null || die "no lscpu on this machine: set CPUS, e.g. CPUS=0,1"
  # one logical CPU per physical core (no hyperthread siblings), the first two cores stay free for the system
  CPUS=$(lscpu -p=CPU,CORE,SOCKET | awk -F, '!/^#/ && !seen[$2","$3]++ {print $1}' | tail -n +3 | paste -sd, -)
  [ -n "$CPUS" ] || die "fewer than 3 physical cores: set CPUS yourself"
fi
IFS=, read -r -a cpus <<<"$CPUS"

mkdir -p "$RESULTS/logs"
RESULTS=$(cd "$RESULTS" && pwd)
settings="TARGETS=$TARGETS RUNS=$RUNS DURATION=$DURATION MEMORY=$MEMORY"
if [ -f "$RESULTS/settings.txt" ]; then
  [ "$(cat "$RESULTS/settings.txt")" = "$settings" ] || die "$RESULTS was started with: $(cat "$RESULTS/settings.txt")"
else
  echo "$settings" >"$RESULTS/settings.txt"
fi

if [ "${SKIP_BUILD:-0}" != 1 ] && [ ! -f "$RESULTS/image-id.txt" ]; then
  log "building image $IMAGE"
  "$ENGINE" build -f "$FUZZ_DIR/Dockerfile" -t "$IMAGE" "$REPO"
fi

# all trials of one results directory must come from the same image
image_id=$("$ENGINE" image inspect --format '{{.Id}}' "$IMAGE") || die "image $IMAGE does not exist"
if [ -f "$RESULTS/image-id.txt" ]; then
  [ "$(cat "$RESULTS/image-id.txt")" = "$image_id" ] ||
    die "image $IMAGE is not the one this benchmark was started with ($(cat "$RESULTS/image-id.txt"))"
else
  echo "$image_id" >"$RESULTS/image-id.txt"
  {
    echo "date: $(date -u '+%F %T UTC')"
    echo "image: $image_id"
    echo "git commit: $(git -C "$REPO" rev-parse HEAD 2>/dev/null || echo unknown)"
    echo "uncommitted files:"
    git -C "$REPO" status --short 2>/dev/null || true
    echo "host: $(uname -srm)"
    command -v lscpu >/dev/null && lscpu | grep -E '^(Model name|CPU\(s\)|Thread)' || true
    echo "cpus used: $CPUS"
    "$ENGINE" run --rm --entrypoint bash "$IMAGE" -c '
      cd '"$IN"'
      clang --version | head -1
      /AFLplusplus/afl-fuzz -h 2>&1 | head -1
      grep -m1 -A1 "name = \"libafl\"" Cargo.lock | tail -1
      uv pip list --python /app/.venv/bin/python3 2>/dev/null | grep -i grammarinator
      for t in '"${targets[*]}"'; do
        # find: some targets (lua, pcre2) keep their sources in a subfolder of src/
        find build/$t/src -name "*.[ch]" | sort | xargs sha256sum
        sha256sum build/$t/g4/*.g4 build/$t/nautilus.py build/$t/harness-afl build/$t/cov
      done'
  } >"$RESULTS/versions.txt"
fi

# Pinning: --cpuset-cpus where the engine supports it. Rootless setups often reject it; then taskset inside the
# container pins the trial's processes (they all inherit the affinity). Never run unpinned.
if "$ENGINE" run --rm --cpuset-cpus "${cpus[0]}" --entrypoint true "$IMAGE" >/dev/null 2>&1; then
  PIN=cpuset
else
  PIN=taskset
  for cpu in "${cpus[@]}"; do
    "$ENGINE" run --rm --entrypoint taskset "$IMAGE" -c "$cpu" true >/dev/null 2>&1 || die "cannot pin a container to CPU $cpu"
  done
fi
echo "$(date -u '+%F %T UTC') pinning: $PIN, cpus: $CPUS" >>"$RESULTS/versions.txt"
log "pinning with $PIN"

# Containers run as root. With rootful docker their files then belong to root and are handed back with chown. With
# rootless engines they already belong to us, and a chown would give them to an unrelated sub-user: so check first.
"$ENGINE" run --rm -v "$RESULTS/logs:/probe" --entrypoint touch "$IMAGE" /probe/.owner || die "containers cannot write to $RESULTS"
if [ -O "$RESULTS/logs/.owner" ]; then host_uid="" host_gid=""; else host_uid=$(id -u) host_gid=$(id -g); fi
rm -f "$RESULTS/logs/.owner"

PREFIX="bench-$(printf '%s' "$RESULTS" | cksum | cut -d' ' -f1)"
stop_all() {
  trap - INT TERM
  log "stopping"
  "$ENGINE" ps -aq --filter "name=$PREFIX-" | xargs -r "$ENGINE" rm -f >/dev/null 2>&1 || true
  kill 0
}
trap stop_all INT TERM

# interleaved, and the order flips every trial, so neither fuzzer always runs first or always on the same CPUs
jobs=()
for ((i = 1; i <= RUNS; i++)); do
  n=$(printf '%02d' "$i")
  for t in "${targets[@]}"; do
    if ((i % 2)); then jobs+=("$t:nautilus:$n" "$t:grammarinator:$n"); else jobs+=("$t:grammarinator:$n" "$t:nautilus:$n"); fi
  done
done

run_step() { # <fuzz|replay> <target:fuzzer:trial> <cpu>
  local step=$1 cpu=$3 target fuzzer n
  IFS=: read -r target fuzzer n <<<"$2"
  local dir="$RESULTS/$target/$fuzzer/trial-$n" name="$PREFIX-$step-$target-$fuzzer-$n" id="$target-$fuzzer-$n"
  local marker="$RESULTS/logs/$id.$step.done" logfile="$RESULTS/logs/$id.$step.log"
  [ -f "$marker" ] && return 0
  if [ "$step" = replay ] && [ ! -f "$RESULTS/logs/$id.fuzz.done" ]; then return 1; fi
  mkdir -p "$dir"
  "$ENGINE" rm -f "$name" >/dev/null 2>&1 || true
  local duration=$DURATION
  [ "$step" = replay ] && duration=$SECONDS_TOTAL
  log "$step $target $fuzzer trial $n on CPU $cpu"
  local pin=(--entrypoint bash) command=("$SUITE_IN/bench/trial.sh" "$step" "$target" "$fuzzer" "$duration")
  if [ "$PIN" = cpuset ]; then
    pin=(--cpuset-cpus "$cpu" --entrypoint bash)
  else
    pin=(--entrypoint taskset)
    command=(-c "$cpu" bash "${command[@]}")
  fi
  if "$ENGINE" run --rm --init --name "$name" --memory "$MEMORY" \
      -e HOST_UID="$host_uid" -e HOST_GID="$host_gid" -e DURATION_SECONDS="$SECONDS_TOTAL" \
      -v "$dir:$SUITE_IN/out/$target" "${pin[@]}" "$IMAGE" "${command[@]}" >"$logfile" 2>&1; then
    touch "$marker"
    log "$step $target $fuzzer trial $n finished"
  else
    log "$step $target $fuzzer trial $n FAILED, see $logfile"
    return 1
  fi
}

run_phase() { # <fuzz|replay>: one worker per CPU, each works through its share of the jobs one after another
  local step=$1 pids=() status=0 w
  for ((w = 0; w < ${#cpus[@]}; w++)); do
    (
      failed=0
      for ((j = w; j < ${#jobs[@]}; j += ${#cpus[@]})); do
        run_step "$step" "${jobs[j]}" "${cpus[w]}" || failed=1
      done
      exit $failed
    ) &
    pids+=($!)
  done
  for pid in "${pids[@]}"; do wait "$pid" || status=1; done
  return $status
}

rounds=$(((${#jobs[@]} + ${#cpus[@]} - 1) / ${#cpus[@]}))
log "${#jobs[@]} trials of $DURATION on ${#cpus[@]} CPU(s) [$CPUS]: about $((rounds * SECONDS_TOTAL / 3600))h $((rounds * SECONDS_TOTAL % 3600 / 60))m of fuzzing, then replay"
log "results: $RESULTS"

failures=0
run_phase fuzz || failures=1
run_phase replay || failures=1

log "analysis"
"$ENGINE" run --rm -e HOST_UID="$host_uid" -e HOST_GID="$host_gid" -v "$RESULTS:/results" --entrypoint bash "$IMAGE" \
  -c 'python3 '"$SUITE_IN"'/bench/analyze.py /results; status=$?; [ -z "$HOST_UID" ] || chown -R "$HOST_UID:$HOST_GID" /results/summary.txt /results/*/analysis; exit $status'

if ((failures)); then
  die "some steps failed (see above). Start the same command again to repeat only those."
fi
log "all done: $RESULTS/summary.txt and $RESULTS/<target>/analysis"
