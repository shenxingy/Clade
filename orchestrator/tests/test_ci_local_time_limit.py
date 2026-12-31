"""ci-local.py gives a step at least the workflow's own timeout-minutes, and tells a step that
only ran out of time apart from one that failed.

A fixed limit below the workflow's own stopped a suite the hosted run finishes, on every run, and
the after-merge check (mainline-ci.py) took each stop for a failure and named an innocent merge.
One run of the CLI covers the table: every job runs at once in its own copy, with a base limit of
3 s in place of 900 s. The assertions read the --json record, which is what the callers read.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "configs" / "scripts" / "ci-local.py"
HOST = "macos-latest" if sys.platform == "darwin" else "ubuntu-latest"
BASE = 3
# The CLI with a short base limit and a quiet host, so that nothing but the workflow moves a limit.
DRIVER = f"""
import importlib.util, sys
spec = importlib.util.spec_from_file_location("ci_local_under_test", sys.argv.pop(1))
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)
mod.runner.STEP_TIMEOUT_BASE = {BASE}
mod.runner.host_load = lambda: (1.0, 1)
sys.argv = ["ci-local.py", *sys.argv[1:]]
raise SystemExit(mod.main())
"""

# job: (its timeout-minutes, its step's, the step's script)
PASSES = {
    "job limit": ("1", None, "sleep 5"),
    "job limit, quoted, with a comment": ('"1"   # the suite needs it', None, "sleep 5"),
    "step limit": (None, "1", "sleep 5"),
    "step limit above its job's": ("0.01", "1", "sleep 5"),
    "job limit under an expression on the step": ("1", "${{ fromJSON(vars.LIMIT) }}", "sleep 5"),
    "never less than the default": ("0.01", "0.01", "sleep 1.5"),
}
# job: (the same three, the seconds it stops at, whether time is all that is known against it)
STOPPED = {
    "no limit written": (None, None, "echo ....; sleep 40", BASE, True),
    "an expression is no number": ("${{ fromJSON(vars.LIMIT) }}", None, "echo ....; sleep 40", BASE, True),
    "zero is no limit": ("0", None, "sleep 40", BASE, True),
    "step limit below its job's": ("5", "0.1", "echo ....; sleep 40", 6, True),
    "an earlier suite passed": (None, None, "echo '12 passed, 0 FAILED'; sleep 40", BASE, True),
    "a failed test in pytest's dots": (None, None, "echo 'tests/test_a.py ..F..  [ 40%]'; sleep 40", BASE, False),
    "a failed test in bare dots": (None, None, "printf '.....F..'; sleep 40", BASE, False),
    "an error in bare dots": (None, None, "printf '..E.'; sleep 40", BASE, False),
    "a failed test, pytest -v": (None, None, "echo 'tests/test_a.py::test_b FAILED   [ 12%]'; sleep 40", BASE, False),
    "a failed test, pytest-xdist": (None, None, "echo '[gw3] [ 12%] FAILED tests/test_a.py::test_b'; sleep 40", BASE, False),
    "a failed test, cargo": (None, None, "echo 'test parse::empty ... FAILED'; sleep 40", BASE, False),
    "a failed test, jest": (None, None, "echo '  ✕ adds (3 ms)'; sleep 40", BASE, False),
    "a failed test, vitest": (None, None, "echo '   × adds 3ms'; sleep 40", BASE, False),
    "a file with a failed test, vitest": (
        None, None, "echo ' ❯ src/a.test.ts (3 tests | 1 failed | 1 skipped) 12ms'; sleep 40", BASE, False),
    "a failed test, playwright": (None, None, "echo '  ✘  1 [chromium] › a.spec.ts:3:1 › adds (1.2s)'; sleep 40", BASE, False),
    "a failed test, dotnet": (None, None, "echo '  Failed Core.Tests.Adds [< 1 ms]'; sleep 40", BASE, False),
    "a failed test, xctest": (None, None, """echo "Test Case '-[ATests testB]' failed (0.123 seconds)."; sleep 40""", BASE, False),
    "every runner's lines of a passing suite": (None, None, """cat <<'EOF'
 ❯ src/a.test.ts (0/3)
 ❯ src/b.test.ts (3 tests | 0 failed)
 ✓ src/a.test.ts (3 tests | 2 skipped) 12ms
  ✓  1 [chromium] › a.spec.ts:3:1 › a failed upload is told (1.2s)
  Passed Core.Tests.Failed_login [1 s]
Passed!  - Failed:     0, Passed:    12, Skipped:     0
Test Case '-[ATests testB]' passed (0.123 seconds).
3 × 4 tiles
EOF
sleep 40""", BASE, True),
    "passed tests named after failures": (None, None, """cat <<'EOF'
tests/a.py::test_undone[AssertionError not a failure] PASSED [ 15%]
tests/a.py::test_told[AssertionError] SKIPPED (no Traceback (most recent call last) here) [ 16%]
[gw1] [ 17%] PASSED tests/a.py::test_told[AssertionError]
test_AssertionError_is_told (a.B) ... ok
  ✓ throws an AssertionError (3 ms)
ok 4 - throws an AssertionError
--- PASS: TestAssertionError (0.00s)
  Passed Core.Tests.Tells_AssertionError [1 s]
  ✓ answers with ERROR
  ✔ shows FAILED
ok 5 - returns ERROR
EOF
sleep 40""", BASE, True),
    **{f"a failed test whose name ends in ok, {mark}": (None, None, f"echo '{mark} the installer prints ... ok'; sleep 40", BASE, False)
       for mark in ("  ✗", "not ok 3 -", "FAIL:", "--- FAIL:")},
    "an assertion under a passed test": (
        None, None, "echo 'tests/a.py::a PASSED [ 1%]'; echo 'E   AssertionError: a::b PASSED'; sleep 40", BASE, False),
    "a failed test far above the tail": (None, None, "echo 'FAILED a'; seq 200; sleep 40", BASE, False),
    "failed, then ran out of time on its rerun": (
        None, None, "test -e again || { touch again; exit 1; }; sleep 40", BASE, False),
}


def workflow(jobs: dict) -> str:
    out = ["name: Limits", "on: [push]", "jobs:"]
    for n, (name, (job, step, script, *_)) in enumerate(jobs.items()):
        out += [f"  j{n}:", f'    name: "{name}"', f"    runs-on: {HOST}"]
        out += [f"    timeout-minutes: {job}"] if job else []
        out += ["    steps:", "      - name: suite"]
        out += [f"        timeout-minutes: {step}"] if step else []
        out += ["        run: |", textwrap.indent(script, " " * 10)]
    return "\n".join(out) + "\n"


def ci(tmp: Path, jobs: dict, *args: str, script: Path = SCRIPT) -> subprocess.CompletedProcess[str]:
    (tmp / ".github" / "workflows").mkdir(parents=True)
    (tmp / ".github" / "workflows" / "ci.yml").write_text(workflow(jobs), encoding="utf-8")
    return subprocess.run([sys.executable, "-c", DRIVER, str(script), "--repo", str(tmp), "--jobs", str(len(jobs)), *args],
                          capture_output=True, text=True, timeout=300)


@pytest.fixture(scope="module")
def record(tmp_path_factory) -> dict:
    out = ci(tmp_path_factory.mktemp("limits"), {**PASSES, **STOPPED}, "--json")
    assert out.returncode == 1, out.stderr[-2000:]
    data: dict = json.loads(out.stdout)
    return data


@pytest.mark.parametrize("name", PASSES)
def test_the_workflows_own_limit_is_kept(record, name):
    assert name in record["passed"], [f for f in record["failed"] if f["job"] == name]


@pytest.mark.parametrize("name", STOPPED)
def test_a_stopped_step_says_whether_anything_failed(record, name):
    _, _, _, seconds, only_time = STOPPED[name]
    entry = next((f for f in record["failed"] if f["job"] == name), None)
    assert entry, f"{name} was not stopped"
    assert entry["exit_code"] == 124 and f"exceeded the {seconds}s step timeout" in entry["reason"], entry
    assert entry["time_limit_only"] is only_time, entry
    assert ("timeout-minutes" in entry["reason"]) == (seconds != BASE), entry


def test_a_run_that_only_ran_out_of_time_is_not_green(record):
    assert record["verdict"] == "fail" and record["exit"] == 1


def test_timeout_by_hand_wins(tmp_path):
    jobs = {"by hand": ("1", "1", "sleep 20")}
    entry = json.loads(ci(tmp_path, jobs, "--json", "--timeout", "2").stdout)["failed"][0]
    assert entry["reason"] == "exceeded the 2s step timeout (--timeout N raises it)"


def test_a_step_that_exits_124_itself_failed(tmp_path):
    entry = json.loads(ci(tmp_path, {"own": (None, None, "exit 124")}, "--json").stdout)["failed"][0]
    assert entry["exit_code"] == 124 and entry["time_limit_only"] is False


def test_the_printed_report_says_not_proven(tmp_path):
    out = ci(tmp_path, {"slow": (None, None, "echo ....; sleep 40"), "broken": (None, None, "exit 3")})
    assert out.returncode == 1
    assert "2 failed (1 not proven: only a step time limit)" in out.stdout, out.stdout[-1500:]
    slow, broken = (out.stdout.split(f"FAILED  {name}")[1].split("FAILED  ")[0] for name in ("slow", "broken"))
    assert "not proven:" in slow and "not proven:" not in broken.split("ci-local:")[0]


def test_the_load_still_only_raises_the_limit(monkeypatch):
    sys.path.insert(0, str(SCRIPT.parent))
    import ci_local_runner as runner

    load = [4.0]
    monkeypatch.setattr(runner, "host_load", lambda: (load[0], 1))
    limit = runner.StepLimit(900, True, 1800)
    assert limit.seconds == 1800
    limit.recheck()
    assert limit.seconds == 3600
    load[0] = 1.0
    limit.recheck()
    assert limit.seconds == 3600
    assert "raised from 1800s with the host's load" in limit.exceeded()


# ─── Each guard removed in turn ──────────────────────────────────────────────

# (what is removed, the text, its replacement, a job whose result it changes)
MUTATIONS = [
    ("the job's limit", 'step.time_limit or job.time_limit)', "step.time_limit)", "job limit"),
    ("the step's limit", 'step.time_limit or job.time_limit)', "job.time_limit)", "step limit"),
    ("the step's limit before its job's", "step.time_limit or job.time_limit)", "job.time_limit or step.time_limit)",
     "step limit below its job's"),
    ("a plain number only", "text) else 0", "text) else 3600", "an expression is no number"),
    ("the failures shown before the stop", "not runner.shows_failure(out)", "True", "a failed test in bare dots"),
    ("a summary's failure lines", "bool(failure_lines(lines)) or any(", "any(", "a failed test, jest"),
    ("Vitest's mark", r"[×✘]\s", r"[✘]\s", "a failed test, vitest"),
    ("Playwright's mark", r"[×✘]\s", r"[×]\s", "a failed test, playwright"),
    ("Vitest's line of a file", r"[1-9]\d* failed\b", r"[1-9]\d* never\b", "a file with a failed test, vitest"),
    ("a file with no failed test", r"[1-9]\d* failed\b", r"\d+ failed\b", "every runner's lines of a passing suite"),
    ("dotnet's line", r"^\s+Failed \S", r"^\s+Never \S", "a failed test, dotnet"),
    ("XCTest's line", r"^Test Case '.*' failed", r"^Test Case '.*' never", "a failed test, xctest"),
    ("the dots", r"[.sxX]*[FE][.sxXFE]*(?:", r"[.sxX]*[!][.sxX]*(?:", "an error in bare dots"),
    ("a result at the end of its line", r"(?<!\b0 )\b(?:FAIL(?:ED)?|ERROR)(?:", r"(?<!\b0 )\b(?:NEVER)(?:", "a failed test, cargo"),
    ("a count of zero", r"(?<!\b0 )\b(?:FAIL", r"\b(?:FAIL", "an earlier suite passed"),
    ("pytest-xdist's line", r"\s+(?:FAILED|ERROR)\b", r"\s+(?:NEVER)\b", "a failed test, pytest-xdist"),
    *[(f"a passed test, {what}", old, new, "passed tests named after failures") for what, old, new in (
        ("its mark first", r"[✓✔]\s", r"[!]\s"), ("TAP", r"|ok \d", ""), ("go", r"|--- PASS\b", ""),
        ("dotnet", r"|Passed\b)", ")"), ("pytest -v", r"|\S+::.*\s(?:PASSED", r"|\S+::.*\s(?:NEVER"),
        ("a skip and its reason", r"(?: \(.*\))?(?:", "(?:"),
        ("pytest-xdist", r"\s+(?:PASSED|SKIPPED", r"\s+(?:NEVER|SKIPPED"), ("unittest -v and cargo", r"|.*\.\.\. ok$)", ")"),
        ("a word at its end", "search(line) and not PASSED_TEST.search(line) for", "search(line) for"))],
    ("a passed test's line only", r"|\S+::.*\s(?:PASSED", r"|.*::.*\s(?:PASSED", "an assertion under a passed test"),
    ("a failure's mark before its name", r"(?!\s*(?:[✗✕✖×✘]|", r"(?!\s*(?:[!]|", "a failed test whose name ends in ok,   ✗"),
    ("TAP's failure before its name", r"FAIL|not ok\b))", "FAIL))", "a failed test whose name ends in ok, not ok 3 -"),
    ("FAIL before its name", "(?:--- )?FAIL|not ok", "--- FAIL|not ok", "a failed test whose name ends in ok, FAIL:"),
    ("go's failure before its name", "(?:--- )?FAIL|not ok", "FAIL|not ok", "a failed test whose name ends in ok, --- FAIL:"),
    ("the first attempt's failure", "first_exit is None and not runner", "not runner",
     "failed, then ran out of time on its rerun"),
]


@pytest.mark.parametrize("what,old,new,job", MUTATIONS, ids=[m[0] for m in MUTATIONS])
def test_each_guard_is_needed(tmp_path, what, old, new, job):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    for module in [SCRIPT, SCRIPT.with_name("gate_record.py"), *SCRIPT.parent.glob("ci_local_*.py")]:
        shutil.copy(module, scripts)
    texts = {path: path.read_text(encoding="utf-8") for path in scripts.glob("*.py")}
    assert sum(text.count(old) for text in texts.values()) == 1, f"the anchor of {what!r} no longer matches once"
    for path, text in texts.items():
        path.write_text(text.replace(old, new), encoding="utf-8")
    jobs = {job: {**PASSES, **STOPPED}[job]}
    out = ci(tmp_path / "repo", jobs, "--json", script=scripts / SCRIPT.name)
    data = json.loads(out.stdout)
    with pytest.raises(AssertionError):
        if job in PASSES:
            test_the_workflows_own_limit_is_kept(data, job)
        else:
            test_a_stopped_step_says_whether_anything_failed(data, job)
