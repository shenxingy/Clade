#!/usr/bin/env bash
# ci-local-flaky.sh — the rerun and FLAKY cases of tests/test-ci-local.sh.
#
# Sourced by that suite, never run on its own: it uses the suite's helpers
# (pass, fail, assert_*, section), its $RUNNER and $SANDBOX, and — for
# ci_local_flaky_mutations, called from the suite's mutation table — its
# `mutation` function. Split out because test-ci-local.sh sits at the edge of
# the 1500-line cap; the fixtures and the mutations that prove they can fire
# stay side by side here.
#
# What it pins, in ci-local.py's run_job and main:
#   - a step that exits non-zero runs once more, same command, env and cwd;
#     green the second time is FLAKY: its job is not failed, the run is not
#     green, and the steps after it still run;
#   - red again is a failure, reported with the RERUN's exit code and output
#     and the first attempt's exit code;
#   - a step that hit the step timeout is not rerun, and its failure names
#     --timeout; the default timeout is 900 s scaled by load per CPU (1x-4x),
#     printed at the start, then rechecked while a step runs, rising with the
#     load and never falling, and named when it was raised; --timeout fixes it;
#   - --no-rerun makes the flake a plain failure; FLAKY exits 2 (--no-strict: 0);
#   - verdict order fail > none > partial > flaky > pass, with the flaky steps
#     still listed when the run reads PARTIAL or fails.
# Each fixture step counts its own attempts in a file, so the assertions read
# how many times a step ran, not only what was printed about it.

FLAKY="$SANDBOX/flaky"; mkdir -p "$FLAKY/.github/workflows"
ci_test_workflow > "$FLAKY/.github/workflows/flaky.yml" <<'YAML'
name: Flaky
on: [push, pull_request]
jobs:
  flaky:
    name: Flaky Job
    runs-on: TEST_HOST
    steps:
      - name: Passes on rerun
        run: |
          n=$(( $(cat .flaky-count 2>/dev/null || echo 0) + 1 )); echo "$n" > .flaky-count
          echo "flaky attempt $n"
          test "$n" -ge 2 || exit 4
      - name: After the flake
        run: touch .after-flake-ran
  twice:
    name: Fails Twice
    runs-on: TEST_HOST
    steps:
      - name: Fails both times
        run: |
          n=$(( $(cat .twice-count 2>/dev/null || echo 0) + 1 )); echo "$n" > .twice-count
          echo "twice attempt $n"
          exit $((4 + n))
      - name: Never reached
        run: touch .after-twice-ran
  lane:
    name: Unproven Lane
    runs-on: TEST_HOST
    steps:
      - name: Print SHA
        run: echo ${{ github.sha }}
      - name: Runs
        run: touch .lane-ran
YAML
# Its own repository: every other run here would wait out its sleep.
HANG="$SANDBOX/hang"; mkdir -p "$HANG/.github/workflows"
ci_test_workflow > "$HANG/.github/workflows/hang.yml" <<'YAML'
name: Hang
on: [push]
jobs:
  hangs:
    name: Hangs
    runs-on: TEST_HOST
    steps:
      - name: Never returns
        run: |
          n=$(( $(cat .hang-count 2>/dev/null || echo 0) + 1 )); echo "$n" > .hang-count
          echo "hang attempt $n"
          exec sleep 30
YAML

# Every run starts from zero attempts and no markers.
flaky_reset() { rm -f "$FLAKY"/.*-count "$FLAKY"/.*-ran "$HANG"/.*-count; }
flaky_ci() { flaky_reset; python3 "$RUNNER" --repo "$FLAKY" "$@" 2>&1; }
flaky_json() { flaky_reset; python3 "$RUNNER" --repo "$FLAKY" --json "$@" 2>/dev/null; }
attempts() { cat "$1/.$2-count" 2>/dev/null || echo 0; }
# check_json JSON PYTHON — run PYTHON with `d` bound to the parsed JSON; it
# appends to `problems`. Prints "ok" or the problems.
check_json() {
  python3 - "$1" "$2" <<'PY'
import json, sys
problems = []
try:
    d = json.loads(sys.argv[1])
except ValueError as exc:
    print(f"invalid JSON: {exc}")
    sys.exit(0)
exec(sys.argv[2])
print("; ".join(problems) or "ok")
PY
}

section "a step that passes only on its rerun is FLAKY, not green"
OUT="$(flaky_ci --job "Flaky Job")"; RC=$?
assert_eq "$RC" "2" "a FLAKY run exits 2: nothing failed, and it is not green"
assert_eq "$(attempts "$FLAKY" flaky)" "2" "the failed step ran exactly twice"
assert_contains "$OUT" "ci-local: FLAKY: 1/1 job(s) passed" \
  "the summary line says FLAKY, and the job is not counted as failed"
assert_contains "$OUT" "  flaky: Flaky Job › Passes on rerun (first exit 4)" \
  "a line names the flaky step with its first exit code"
assert_contains "$OUT" "| flaky attempt 1" "the first attempt's output is shown: it is the flake's only evidence"
assert_contains "$OUT" "FLAKY is not green" "the output says what FLAKY means"
assert_lacks "$OUT" "FAILED  " "no job is reported failed"
if [[ -e "$FLAKY/.after-flake-ran" ]]; then pass "the step after a flaky step still runs"
else fail "the step after a flaky step still runs" "the .after-flake-ran marker is missing"; fi
OUT="$(flaky_ci --job "Flaky Job" --no-strict)"; RC=$?
assert_eq "$RC" "0" "--no-strict exits 0 on FLAKY, as in the report-only week"
assert_contains "$OUT" "ci-local: FLAKY:" "and the verdict still says FLAKY"
CHECK=$(check_json "$(flaky_json --job "Flaky Job")" '
if d.get("verdict") != "flaky":
    problems.append("verdict=%r" % d.get("verdict"))
got = [(f["job"], f["step"], f["first_exit"]) for f in d.get("flaky", [])]
if got != [("Flaky Job", "Passes on rerun", 4)]:
    problems.append("flaky=%r" % got)
if "flaky attempt 1" not in "".join(f.get("first_output_tail", "") for f in d.get("flaky", [])):
    problems.append("flaky[].first_output_tail lacks the first attempt")
if d.get("failed") != [] or d.get("passed") != ["Flaky Job"] or d.get("unproven") != []:
    problems.append("failed=%r passed=%r unproven=%r" % (d.get("failed"), d.get("passed"), d.get("unproven")))
')
assert_eq "$CHECK" "ok" "JSON: verdict flaky, flaky[{job, step, first_exit}], nothing failed"

section "--no-rerun: a failed step is a failure at once"
OUT="$(flaky_ci --job "Flaky Job" --no-rerun)"; RC=$?
assert_eq "$RC" "1" "--no-rerun turns the flaky step into a failure"
assert_eq "$(attempts "$FLAKY" flaky)" "1" "and the step ran once"
assert_contains "$OUT" "FAILED  Flaky Job" "the job is reported failed"
assert_lacks "$OUT" "FLAKY" "and nothing is reported flaky"
if [[ -e "$FLAKY/.after-flake-ran" ]]; then fail "the job stops at the failed step" "the next step ran"
else pass "the job stops at the failed step"; fi

section "a step that fails twice failed, reported from its rerun"
OUT="$(flaky_ci --job "Fails Twice")"; RC=$?
assert_eq "$RC" "1" "a step red on both attempts fails the run"
assert_eq "$(attempts "$FLAKY" twice)" "2" "it was rerun once, no more"
assert_contains "$OUT" "exit 6 on rerun (first attempt exit 5)" "the rerun's exit code is reported, and the first one named"
assert_contains "$OUT" "| twice attempt 2" "the output shown is the rerun's"
assert_lacks "$OUT" "twice attempt 1" "not the first attempt's"
assert_lacks "$OUT" "FLAKY" "a step red twice is not flaky"
if [[ -e "$FLAKY/.after-twice-ran" ]]; then fail "the job stops at the step that failed twice" "the next step ran"
else pass "the job stops at the step that failed twice"; fi
CHECK=$(check_json "$(flaky_json --job "Fails Twice")" '
f = (d.get("failed") or [{}])[0]
if d.get("verdict") != "fail" or d.get("flaky") != []:
    problems.append("verdict=%r flaky=%r" % (d.get("verdict"), d.get("flaky")))
if (f.get("exit_code"), f.get("first_exit"), f.get("output_tail")) != (6, 5, "twice attempt 2"):
    problems.append("failed[0]=%r" % f)
')
assert_eq "$CHECK" "ok" "JSON: failed[].exit_code is the rerun's, first_exit the first attempt's"

section "a step that hit the step timeout is not rerun"
flaky_reset
OUT="$(python3 "$RUNNER" --repo "$HANG" --timeout 3 2>&1)"; RC=$?
assert_eq "$RC" "1" "a hung step fails the run"
assert_eq "$(attempts "$HANG" hang)" "1" "and ran once: a hang is not a flake signal"
assert_contains "$OUT" "exceeded the 3s step timeout (--timeout N raises it)" "the failure names the timeout, and the flag that raises it"
assert_lacks "$OUT" "rerun" "and no rerun is mentioned"
assert_contains "$OUT" "step timeout 3 s (--timeout; --timeout N sets it)" "the run states the timeout it used, and where it came from"

section "the default step timeout follows the host's load"
# default_step_timeout read straight from the runner under test (a mutant
# included): a fixed 900 s killed a pytest step that took 1,914 s at load ~80.
CHECK=$(python3 - "$RUNNER" <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location("ci_local_under_test", sys.argv[1])
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod  # dataclasses resolve their module through sys.modules
spec.loader.exec_module(mod)
cases = [((8, 32), 900), ((32, 32), 900), ((96, 32), 2700), ((400, 32), 3600),
         ((None, 32), 900), ((5.0, None), 900), ((0.0, 4), 900)]
bad = [(args, mod.runner.default_step_timeout(*args)[0], want) for args, want in cases
       if mod.runner.default_step_timeout(*args)[0] != want]
print("ok" if not bad else bad)
PY
)
assert_eq "$CHECK" "ok" "900 s at or under one task per CPU, scaled with load, capped at 3,600 s, 900 s when load is unknown"
OUT="$(python3 "$RUNNER" --repo "$FLAKY" --job "Flaky Job" 2>&1)"
assert_contains "$OUT" "--timeout N sets it)" "with no --timeout the run prints the default it chose"
CHECK=$(check_json "$(flaky_json --job "Flaky Job")" '
if not isinstance(d.get("step_timeout"), int) or not 900 <= d["step_timeout"] <= 3600:
    problems.append("step_timeout=%r" % d.get("step_timeout"))
')
assert_eq "$CHECK" "ok" "JSON: step_timeout is the default, between 900 and 3,600 s"
CHECK=$(check_json "$(flaky_json --job "Flaky Job" --timeout 77)" '
if d.get("step_timeout") != 77:
    problems.append("step_timeout=%r" % d.get("step_timeout"))
')
assert_eq "$CHECK" "ok" "JSON: --timeout overrides the default"

# The load cases sleep about 7 s. A mutant runs the suite only up to its
# first failure, so test-ci-local.sh calls this last, right before the
# mutations: then only the mutants that fail here pay for these cases.
ci_local_flaky_load_cases() {
section "the default limit follows the load while a step runs: it rises, never falls"
# Through main(), in process: a marker file the step writes stands for the
# host's load (4 per CPU while it exists, 1 otherwise), with a 1 s base and a
# 0.2 s recheck, so the load rises and falls at known points of the step.
SPIKE="$SANDBOX/spike"; mkdir -p "$SPIKE/.github/workflows"
ci_test_workflow > "$SPIKE/.github/workflows/spike.yml" <<'YAML'
name: Spike
on: [push]
jobs:
  passes:
    name: Spike Passes
    runs-on: TEST_HOST
    steps:
      - name: Slowed by a passing spike
        run: |
          touch .load-high; echo spiked; sleep 0.6; rm -f .load-high
          sleep 1.4; echo finished
  held:
    name: Load Held
    runs-on: TEST_HOST
    steps:
      - name: Never returns under a held load
        run: |
          touch .load-high; echo held
          exec sleep 9
YAML
spike_json() {  # spike_json ARGS... — the JSON record of main() on $SPIKE
  rm -f "$SPIKE/.load-high"
  python3 - "$RUNNER" "$SPIKE" "$@" <<'PY'
import contextlib, importlib.util, io, sys
from pathlib import Path
runner_path, repo, *args = sys.argv[1:]
spec = importlib.util.spec_from_file_location("ci_local_under_test", runner_path)
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod  # dataclasses resolve their module through sys.modules
spec.loader.exec_module(mod)
high = Path(repo) / ".load-high"
mod.runner.STEP_TIMEOUT_BASE, mod.runner.STEP_LIMIT_RECHECK = 1, 0.2
mod.runner.host_load = lambda: (4.0 if high.exists() else 1.0, 1)
sys.argv = ["ci-local.py", "--repo", repo, "--json", "--no-rerun", *args]
out = io.StringIO()
with contextlib.redirect_stdout(out):
    try:
        mod.main()
    except SystemExit:
        pass
print(out.getvalue())
PY
}
CHECK=$(check_json "$(spike_json --job "Spike Passes")" '
if d.get("verdict") != "pass" or d.get("step_timeout") != 1:
    problems.append("verdict=%r step_timeout=%r failed=%r" % (d.get("verdict"), d.get("step_timeout"), d.get("failed")))
secs = [j["seconds"] for j in d.get("job_seconds", [])]
if not secs or secs[0] < 1.5:
    problems.append("job_seconds=%r: the step did not outlast its 1 s start" % secs)
')
assert_eq "$CHECK" "ok" "a step a passing spike slowed past its 1 s start finishes: the limit rose to 4 s, and did not fall back when the load did"
CHECK=$(check_json "$(spike_json --job "Spike Passes" --timeout 1)" '
f = (d.get("failed") or [{}])[0]
if d.get("verdict") != "fail" or f.get("reason") != "exceeded the 1s step timeout (--timeout N raises it)":
    problems.append("verdict=%r reason=%r" % (d.get("verdict"), f.get("reason")))
')
assert_eq "$CHECK" "ok" "--timeout 1 holds at 1 s under the same spike"
CHECK=$(check_json "$(spike_json --job "Load Held")" '
f = (d.get("failed") or [{}])[0]
want = "exceeded the 4s step timeout, raised from 1s with the host\x27s load (--timeout N raises it)"
if d.get("verdict") != "fail" or f.get("reason") != want:
    problems.append("verdict=%r reason=%r" % (d.get("verdict"), f.get("reason")))
if "held" not in (f.get("output_tail") or ""):
    problems.append("output_tail=%r" % f.get("output_tail"))
secs = [j["seconds"] for j in d.get("job_seconds", [])]
if not secs or not 3.5 <= secs[0] <= 7:
    problems.append("job_seconds=%r" % secs)
')
assert_eq "$CHECK" "ok" "a step under a held load still ends, at the raised 4 s, and its failure names both limits and keeps its output"
}

section "the verdict order: fail > partial > flaky, the flaky steps always listed"
OUT="$(flaky_ci --job "Flaky Job" --job "Unproven Lane" --no-strict)"; RC=$?
assert_eq "$RC" "0" "PARTIAL with a flaky step exits 0 under --no-strict"
assert_contains "$OUT" "ci-local: PARTIAL: 2/2 job(s) passed" "an unproven lane outranks a flaky step: PARTIAL"
assert_contains "$OUT" "1 step(s) flaky" "the summary line still counts the flaky step"
assert_contains "$OUT" "  flaky: Flaky Job › Passes on rerun (first exit 4)" "and the flaky line still names it"
flaky_ci --job "Flaky Job" --job "Unproven Lane" >/dev/null; RC=$?
assert_eq "$RC" "2" "and exits 2 on PARTIAL with a flaky step by default"
CHECK=$(check_json "$(flaky_json --job "Flaky Job" --job "Unproven Lane")" '
if d.get("verdict") != "partial":
    problems.append("verdict=%r" % d.get("verdict"))
if [(f["job"], f["first_exit"]) for f in d.get("flaky", [])] != [("Flaky Job", 4)]:
    problems.append("flaky=%r" % d.get("flaky"))
if [(u["job"], u["step"]) for u in d.get("unproven", [])] != [("Unproven Lane", "Print SHA")]:
    problems.append("unproven=%r" % d.get("unproven"))
')
assert_eq "$CHECK" "ok" "JSON: verdict partial, and flaky still lists the flaky step"
OUT="$(flaky_ci)"; RC=$?
assert_eq "$RC" "1" "a failure outranks both"
assert_contains "$OUT" "  flaky: Flaky Job › Passes on rerun (first exit 4)" "a failed run still names its flaky step"
CHECK=$(check_json "$(flaky_json)" '
if d.get("verdict") != "fail":
    problems.append("verdict=%r" % d.get("verdict"))
if [f["job"] for f in d.get("failed", [])] != ["Fails Twice"]:
    problems.append("failed=%r" % d.get("failed"))
if [f["job"] for f in d.get("flaky", [])] != ["Flaky Job"]:
    problems.append("flaky=%r" % d.get("flaky"))
')
assert_eq "$CHECK" "ok" "JSON: verdict fail, with the failure and the flaky step each listed"

# Called from the suite's mutation table, where `mutation` is defined.
ci_local_flaky_mutations() {
  mutation red "rerunning a failed step once" \
    'if rc != 0 and not timed_out and rerun:' 'if False:'
  mutation red "a timed-out step not being rerun" \
    'if rc != 0 and not timed_out and rerun:' 'if rc != 0 and rerun:'
  mutation red "a flaky step not counting as a pass" \
    '    elif flaky:
        verdict = "flaky"
' ''
  mutation red "a flaky step not counting as a failure" \
    'failed = [r for r in ran if r.status == "fail"]' \
    'failed = [r for r in ran if r.status == "fail" or r.flaky_steps]'
  mutation red "--no-rerun being honoured" \
    'rerun=not args.no_rerun, follow_load' 'rerun=True, follow_load'
  mutation red "exiting 2 on FLAKY" \
    'exit_code = 1 if failed else (2 if verdict != "pass" and args.strict else 0)' \
    'exit_code = 1 if failed else (2 if verdict not in ("pass", "flaky") and args.strict else 0)'
  mutation red "the steps after a flaky step running" \
    '            # A flaky step does not end its job: the steps after it run, as after a pass.
            continue' '            if flaky:
                break
            continue'
  mutation red "a failure after a rerun reporting the rerun's output" \
    'rc, again, out, timed_out = runner.attempt(' 'rc, again, _, timed_out = runner.attempt('
  mutation red "a failure after a rerun naming the first exit code" \
    'again = (f" on rerun (first attempt exit {step.first_exit})"' 'again = (""'
  mutation red "a flaky step keeping its first attempt's output" \
    'first_exit, first_tail = rc, tail' 'first_exit, first_tail = rc, ""'
  mutation red "the FLAKY prefix on the summary line" '"flaky": "FLAKY: ", ' ''
  mutation red "the default timeout scaling with load" \
    'factor = min(max(load1 / cpus, 1.0), STEP_TIMEOUT_MAX_FACTOR)' 'factor = 1.0'
  mutation red "the 900 s floor under a light load" \
    'min(max(load1 / cpus, 1.0), STEP_TIMEOUT_MAX_FACTOR)' 'min(load1 / cpus, STEP_TIMEOUT_MAX_FACTOR)'
  mutation red "the 4x cap on the default timeout" \
    'STEP_TIMEOUT_MAX_FACTOR = 4.0' 'STEP_TIMEOUT_MAX_FACTOR = 100.0'
  mutation red "900 s when the load is unknown" \
    '    if not load1 or not cpus or cpus < 1:
        return STEP_TIMEOUT_BASE' '    if not load1 or not cpus or cpus < 1:
        return 1'
  mutation red "--timeout overriding the default" \
    'if args.timeout is not None:' 'if False:'
  mutation red "the flag named in a timeout failure" \
    '+ " (--timeout N raises it)",' '+ "",'
  mutation red "the default limit following the load (the call site)" \
    'follow_load=args.timeout is None)))' 'follow_load=False)))'
  mutation red "--timeout keeping its limit fixed" \
    'follow_load=args.timeout is None)))' 'follow_load=True)))'
  mutation red "the limit rechecked while a step runs, not only when it is up" \
    'timeout=min(left, STEP_LIMIT_RECHECK) if timeout.follows_load else left)' 'timeout=left)'
  mutation red "the recheck itself" \
    '                    timeout.recheck()
' ''
  mutation red "a raised limit never falling" \
    'self.seconds = max(self.seconds, default_step_timeout(*host_load())[0])' \
    'self.seconds = default_step_timeout(*host_load())[0]'
  mutation red "a raised limit named in its failure" \
    'if limit.seconds > timeout else "")' 'if False else "")'
  mutation red "the line stating the step timeout" \
    '        print(f"step timeout {step_timeout} s' '        if False: print(f"step timeout {step_timeout} s'
  mutation red "step_timeout in the JSON" '"step_timeout": step_timeout,' ''
  mutation red "the line naming every flaky step" \
    '    if flaky:
        print("  flaky: "' '    if False:
        print("  flaky: "'
}
