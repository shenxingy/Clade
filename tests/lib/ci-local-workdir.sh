#!/usr/bin/env bash
# ci-local-workdir.sh — the directory a run step starts in: the cases of
# tests/test-ci-local.sh that pin `working-directory` and `defaults: run:`.
#
# Sourced by that suite, never run on its own: it uses the suite's helpers
# (pass, fail, assert_*, section), its $RUNNER and $SANDBOX, and — for
# ci_local_workdir_mutations, called from the suite's mutation table — its
# `mutation` function. The suite sits at its 1500-line cap, so these live here.
#
# GitHub's rule: a run step starts in its own working-directory, else the
# job's `defaults: run: working-directory`, else the workflow's — the most
# specific default wins setting by setting — each relative to the checkout.
# Until 2026-12 a working-directory default made its whole job unproven, so
# repositories rewrote their workflows (`run: cd app && …`) to get a local
# run; a step's own working-directory naming a missing directory, or a
# `${{ }}` one, crashed the whole run with a Python traceback.

WD="$SANDBOX/workdir"; WD_OUT="$SANDBOX/workdir-out"
mkdir -p "$WD/.github/workflows" "$WD/wf" "$WD/job" "$WD/step/sub" "$WD/wsx" "$WD_OUT"
cat > "$WD/.github/workflows/dirs.yml" <<'YAML'
name: Dirs
on: [push, pull_request]

defaults:
  run:
    working-directory: wf

jobs:
  workflow_dir:
    name: Workflow Dir
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Where
        run: pwd -P > "$WD_OUT/workflow-dir"
  job_dir:
    name: Job Dir
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: job   # beats the workflow's
    steps:
      - name: Where
        run: pwd -P > "$WD_OUT/job-dir"
      - name: Own dir
        working-directory: step/sub
        run: pwd -P > "$WD_OUT/step-dir"
  shell_only:
    name: Job Shell Only
    runs-on: ubuntu-latest
    defaults:
      run:
        shell: bash
    steps:
      - name: Where
        run: pwd -P > "$WD_OUT/shell-only"
  workspace:
    name: Workspace Expr
    runs-on: ubuntu-latest
    steps:
      - name: Where
        working-directory: ${{ github.workspace }}/wsx
        run: pwd -P > "$WD_OUT/workspace"
  flow:
    name: Flow Defaults
    runs-on: ubuntu-latest
    defaults: {run: {working-directory: job}}
    steps:
      - name: Where
        run: pwd -P > "$WD_OUT/flow"
YAML
# No defaults here: on the old runner these two crashed the whole run.
cat > "$WD/.github/workflows/steps.yml" <<'YAML'
name: Step Dirs
on: [push, pull_request]

jobs:
  runner_expr:
    name: Runner Expr
    runs-on: ubuntu-latest
    steps:
      - name: Built first
        run: pwd -P > "$WD_OUT/before-runner-expr"
      - name: In runner temp
        working-directory: ${{ runner.temp }}/out
        run: pwd -P > "$WD_OUT/runner-expr"
  missing:
    name: Missing Dir
    runs-on: ubuntu-latest
    steps:
      - name: Into nowhere
        working-directory: nope
        run: pwd -P > "$WD_OUT/missing"
      - name: Never reached
        run: pwd -P > "$WD_OUT/after-missing"
YAML

section "a run step starts where GitHub starts it: own dir, else job default, else workflow default"
rm -f "$WD_OUT"/*
OUT="$(python3 "$RUNNER" --repo "$WD" --list 2>&1)"
assert_contains "$OUT" "[run ] Workflow Dir" \
  "a workflow-level working-directory default is modelled, not an unproven job"
assert_contains "$OUT" "[run ] Job Dir" "a job-level working-directory default is modelled"
assert_contains "$(grep -A2 -F -- '] Flow Defaults' <<< "$OUT")" "UNPROVEN — uses defaults" \
  "a flow-style defaults: is still UNPROVEN, not dropped"
JSON="$(WD_OUT="$WD_OUT" python3 "$RUNNER" --repo "$WD" --no-rerun --json 2>/dev/null)"
CHECK=$(python3 - "$JSON" <<'PY'
import json, sys
try:
    d = json.loads(sys.argv[1])
except ValueError:
    print("no JSON record (the run crashed)")
    sys.exit()
problems = []
if d.get("verdict") != "fail":
    problems.append(f"verdict={d.get('verdict')!r}")
failed = [(f.get("job"), f.get("step"), f.get("exit_code")) for f in d.get("failed", [])]
if failed != [("Missing Dir", "Into nowhere", 1)]:
    problems.append(f"failed={failed}")
reason = " ".join(f.get("reason", "") for f in d.get("failed", []))
if "working-directory nope does not exist" not in reason:
    problems.append(f"reason={reason!r}")
want = ["Workflow Dir", "Job Dir", "Job Shell Only", "Workspace Expr", "Runner Expr"]
if d.get("passed") != want:
    problems.append(f"passed={d.get('passed')}")
unproven = sorted((u.get("job"), u.get("step")) for u in d.get("unproven", []))
if unproven != [("Flow Defaults", ""), ("Runner Expr", "In runner temp")]:
    problems.append(f"unproven={unproven}")
print("; ".join(problems) or "ok")
PY
)
assert_eq "$CHECK" "ok" \
  "the missing directory fails its step with exit 1, the runner-context one is unproven, the rest pass"
wd_at() { cat "$WD_OUT/$1" 2>/dev/null; }
wd_real() { (cd "$WD/$1" && pwd -P); }
assert_eq "$(wd_at workflow-dir)" "$(wd_real wf)" "no job or step setting: the workflow's default"
assert_eq "$(wd_at job-dir)" "$(wd_real job)" "a job's working-directory beats the workflow's"
assert_eq "$(wd_at step-dir)" "$(wd_real step/sub)" \
  "a step's own working-directory beats every default, relative to the checkout, not to the default"
assert_eq "$(wd_at shell-only)" "$(wd_real wf)" \
  "a job default that sets only the shell keeps the workflow's working-directory"
assert_eq "$(wd_at workspace)" "$(wd_real wsx)" "\${{ github.workspace }} is the checkout"
assert_eq "$(wd_at before-runner-expr)" "$(cd "$WD" && pwd -P)" "the step before an unknowable directory runs"
if [[ ! -e "$WD_OUT/runner-expr" && ! -e "$WD_OUT/missing" && ! -e "$WD_OUT/after-missing" ]]; then
  pass "nothing runs in a directory that is unknowable or missing, nor after the failed step"
else
  fail "nothing runs in a directory that is unknowable or missing, nor after the failed step" \
    "$(ls "$WD_OUT")"
fi

ci_local_workdir_mutations() {
  mutation red "a working-directory default reaching its steps" \
    'st.working_directory = default_dir' 'pass'
  mutation red "a job's working-directory beating the workflow's" \
    'job_run.get("working-directory", workflow_run.get("working-directory"))' \
    'workflow_run.get("working-directory", job_run.get("working-directory"))'
  mutation red "defaults merged setting by setting" \
    'job_run.get("working-directory", workflow_run.get("working-directory"))' \
    '(job_run or workflow_run).get("working-directory")'
  mutation red "a step's own working-directory beating the defaults" \
    'if st.working_directory is None:' 'if True:'
  mutation red "working-directory being a modelled default" \
    '_RUN_DEFAULT_KEYS = frozenset({"shell", "working-directory"})' '_RUN_DEFAULT_KEYS = frozenset({"shell"})'
  mutation red "a non-bash default shell being unproven" \
    'if settings.get("shell", "bash") != "bash":' 'if False:'
  mutation red "\${{ github.workspace }} being the checkout" \
    'lambda _: str(repo)' 'lambda _: ""'
  mutation red "a runner-context working-directory being unknowable" \
    'return "${{" in _WORKSPACE_EXPR.sub("", working_directory)' 'return False'
  mutation red "an unknowable working-directory being unproven" \
    '"expression that cannot be evaluated locally", unproven=True)' \
    '"expression that cannot be evaluated locally")'
  mutation red "a missing working-directory failing its step, not the run" \
    'if not cwd.is_dir():' 'if False:'
}
