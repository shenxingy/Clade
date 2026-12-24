#!/usr/bin/env bash
# ci-local-trigger.sh — section 8d of tests/test-ci-local.sh: which triggers make a
# workflow GitHub-side only (pull_request_target without push or pull_request).
#
# Sourced by that suite at the same point, never run on its own: it uses the
# suite's helpers (pass, fail, assert_*, cafter), its $RUNNER and $SANDBOX. The
# suite sits at its 1500-line cap, so these live here.

# ─── 8d. pull_request_target is GitHub-side only without push/PR ────
# A substring test over the raw on: block, comments included, ran a
# pull_request_target job here when a comment said `pull_request:`, and
# skipped a workflow that ALSO runs on push.
TRIG="$SANDBOX/trig"; mkdir -p "$TRIG/.github/workflows"
ci_test_workflow > "$TRIG/.github/workflows/both.yml" <<'YAML'
name: Both
on:
  push:
  pull_request_target:   # labels fork PRs as well
jobs:
  both:
    name: Push And Target
    runs-on: TEST_HOST
    steps:
      - run: touch .both-ran
YAML
ci_test_workflow > "$TRIG/.github/workflows/target.yml" <<'YAML'
name: Target
on:
# pull_request: retired when fork PRs needed write scopes
  pull_request_target:   # was pull_request: before
    types: [opened]
jobs:
  target:
    name: Target Only
    runs-on: TEST_HOST
    steps:
      - run: touch .target-ran
YAML
ci_test_workflow > "$TRIG/.github/workflows/flow.yml" <<'YAML'
name: Flow
on: [pull_request_target, issues]
jobs:
  flow:
    name: Flow Target
    runs-on: TEST_HOST
    steps:
      - run: touch .flow-target-ran
YAML
ci_test_workflow > "$TRIG/.github/workflows/quoted.yml" <<'YAML'
name: Quoted
"on": pull_request_target
"jobs":
  quoted:
    name: Quoted Target
    runs-on: TEST_HOST
    steps:
      - run: touch .quoted-target-ran
YAML
section "pull_request_target: GitHub-side only when no push/pull_request triggers it"
rm -f "$TRIG"/.*-ran
OUT="$(python3 "$RUNNER" --repo "$TRIG" 2>&1)"
assert_contains "$OUT" "ci-local: 1/1 job(s) passed" "only the workflow that also runs on push ran"
for j in "Target Only" "Flow Target" "Quoted Target"; do
  assert_contains "$OUT" "not tested $j: runs on GitHub's side only" "$j is GitHub-side only"
done
if [[ -e "$TRIG/.both-ran" ]]; then pass "push + pull_request_target runs here: the push run executes it"
else fail "push + pull_request_target runs here: the push run executes it" "marker missing"; fi
for m in target flow-target quoted-target; do
  if [[ -e "$TRIG/.$m-ran" ]]; then fail "the .$m-ran job did not run here" "it executed"
  else pass "the .$m-ran job did not run here"; fi
done
