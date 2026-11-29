# shellcheck shell=bash
# tests/lib/mutant-dispatch.sh — the dispatcher shared by the suites that
# rerun themselves once per mutant.
#
# mutants_run COUNT JOBS
#   Runs the caller's `run_mutant I`, for I = 0 .. COUNT-1, in the background,
#   at most JOBS at once, and sets MUT_RCS[I] to each run's exit status. It
#   returns once every run has ended. A JOBS that is not a positive integer
#   means one at a time.
#
# A free slot takes the next mutant as soon as ANY running one ends. The
# suites used to wait for the OLDEST running mutant instead, because bash 3.2
# (the macOS bash) has no `wait -n`, so one slow mutant left every other slot
# idle until it ended. Measured 2026-11-28 on a 32-core host: the mutation
# phase of tests/test-ci-local.sh, 195 mutants 4 at a time, took 444 s for
# 387 s of work per slot, and replaying the same per-mutant times through a
# dispatcher that refills any free slot gives 393 s.
#
# How it sees an end without `wait -n`: bash reaps a finished background job
# by itself and keeps its status for `wait`, so `kill -0` fails once a run has
# ended, and `wait` on it then returns its status. Measured on bash 3.2.57 and
# 5.2.21, for a normal exit, an exit code and a SIGKILL. Sequential PID
# allocation means a PID is not reused within the 0.1 s between two polls.
# shellcheck disable=SC2034  # MUT_RCS is read by the sourcing suite
mutants_run() {
  local count="$1" jobs="$2" next=0 low=0 j nrun=0
  local -a pids
  [[ "$jobs" =~ ^[0-9]+$ && "$jobs" -ge 1 ]] || jobs=1
  MUT_RCS=()
  while [[ "$next" -lt "$count" || "$nrun" -gt 0 ]]; do
    while [[ "$next" -lt "$count" && "$nrun" -lt "$jobs" ]]; do
      run_mutant "$next" &
      pids[next]=$!
      nrun=$((nrun + 1)); next=$((next + 1))
    done
    # Every run below `low` has been collected; scan the rest.
    j=$low
    while [[ "$j" -lt "$next" ]]; do
      if [[ -z "${MUT_RCS[$j]:-}" ]] && ! kill -0 "${pids[$j]}" 2>/dev/null; then
        wait "${pids[$j]}"; MUT_RCS[j]=$?
        nrun=$((nrun - 1))
      fi
      j=$((j + 1))
    done
    while [[ "$low" -lt "$next" && -n "${MUT_RCS[$low]:-}" ]]; do low=$((low + 1)); done
    if [[ "$nrun" -ge "$jobs" ]] || [[ "$next" -ge "$count" && "$nrun" -gt 0 ]]; then
      sleep 0.1
    fi
  done
  return 0
}
