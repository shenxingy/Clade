#!/usr/bin/env bash
# Sourced from test-ci-local.sh after building the mutation table.
# A shared host and a 4-core hosted runner both run this: at most 4 at once.
CL_JOBS=$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 2)
[[ "$CL_JOBS" =~ ^[0-9]+$ && "$CL_JOBS" -ge 1 ]] || CL_JOBS=2
[[ "$CL_JOBS" -gt 4 ]] && CL_JOBS=4
# A mutant that hangs or is starved on a loaded host must not pass for red:
# only a run that printed a ✗ counts. 300 s is far past a red mutant's ~10 s.
# shellcheck source=with-timeout.sh
. "$REPO_ROOT/tests/lib/with-timeout.sh" || exit 1
run_mutant() {
  CI_LOCAL_RUNNER="$MUT_DIR/m$1/ci-local.py" CI_LOCAL_MUTANT=1 CI_LOCAL_ONLY="${MUT_GROUPS[$1]}" \
    with_timeout --kill-after=5s 300 \
    bash "$REPO_ROOT/tests/test-ci-local.sh" > "$MUT_DIR/m$1.log" 2>&1
}
# shellcheck source=mutant-dispatch.sh
. "$REPO_ROOT/tests/lib/mutant-dispatch.sh"
mutants_run "$NMUT" "$CL_JOBS"

CL_I=0
while [[ "$CL_I" -lt "$NMUT" ]]; do
  CL_RC="${MUT_RCS[$CL_I]}"
  # The escape byte via printf: BSD sed reads `\x1b` as a literal x1b.
  CL_FIRST=$(grep -m1 '✗' "$MUT_DIR/m$CL_I.log" 2>/dev/null \
    | sed "s/$(printf '\033')\[[0-9;]*m//g; s/^ *✗ *//")
  CL_NAME="${MUT_NAMES[$CL_I]}"
  if [[ "${MUT_EXPECT[$CL_I]}" == green ]]; then
    if [[ "$CL_RC" -eq 0 ]]; then pass "control: $CL_NAME leaves the suite green"
    else fail "control: $CL_NAME leaves the suite green" "rc=$CL_RC, first failure: $CL_FIRST"; fi
  elif [[ "$CL_RC" -eq 124 || "$CL_RC" -eq 137 || -z "$CL_FIRST" ]] && [[ "$CL_RC" -ne 0 ]]; then
    fail "without $CL_NAME: inconclusive" "rc=$CL_RC with no failed assertion (timed out or crashed)"
  elif [[ "$CL_RC" -ne 0 ]]; then
    pass "without $CL_NAME: red — $CL_FIRST"
  else
    fail "without $CL_NAME: the suite stayed GREEN" "this guard is claimed and not checked"
  fi
  CL_I=$((CL_I + 1))
done
