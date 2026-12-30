"""ci-local.py names every test it did not run, and such a run is never a pass.

Three earlier versions of its job selection were turned down, each because some
workflow file made a run read `pass` while a test of that change had not run:

- the trigger line held a bracket inside quotes, and `pull_request` after it was lost;
- a matrix ran its Linux leg, skipped its macOS leg, and the run passed;
- a workflow only a manual run starts was dropped without a word, in a repository
  whose tests all start that way and whose local run is the only gate before a merge.

Every one of them is a row of CASES below. A row is a throwaway repository, gated by
the real ci-local.py and read by the real gate_record.py and guard-pr-create.py, which
are what decides whether a pull request may be opened. MUTANTS then removes each guard
from a copy of the scripts and requires a row to notice. The last part compares the
trigger reader with PyYAML on generated `on:` blocks.
"""

from __future__ import annotations

import importlib.util
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType

import pytest
import yaml
from hypothesis import HealthCheck, Phase, given, settings
from hypothesis import strategies as st

SCRIPTS = Path(__file__).resolve().parents[2] / "configs" / "scripts"
SHIPPED = ("ci-local.py", "ci_local_runner.py", "ci_local_triggers.py", "gate_record.py", "land-pr.py",
           "guard-pr-create.py")
HERE, ELSEWHERE = ("macos-14", "ubuntu-latest") if platform.system() == "Darwin" else ("ubuntu-latest", "macos-14")
# No credential of the person running the tests reaches a fixture's step.
ENV = {**{k: v for k, v in os.environ.items() if not re.search(r"TOKEN|SECRET|SSH_AUTH_SOCK", k)},
       "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
       "GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@example.com",
       "GIT_COMMITTER_NAME": "T", "GIT_COMMITTER_EMAIL": "t@example.com"}

SCHEDULE = 'on:\n  schedule:\n    - cron: "0 4 * * 1"\n  workflow_dispatch:'
PR = "on: pull_request"
FAILS, PASSES = "exit 1", '"true"'


def job(name: str = "bad", runs: str = HERE, cmd: str = FAILS, extra: str = "") -> str:
    return f"  {name}:\n    runs-on: {runs}\n{extra}    steps:\n      - run: {cmd}\n"


def wf(on: str, *jobs: str) -> str:
    return f"name: X\n{on}\njobs:\n" + "".join(jobs or (job(),))


GOOD = wf("on: [push, pull_request]", job("good", cmd=PASSES))


# ─── The rows ────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Case:
    name: str
    workflows: tuple[str, ...]
    verdict: str
    failed: tuple[str, ...] = ()
    missing: tuple[str, ...] = ()        # not tested, and the run is no pass because of it
    noted: tuple[str, ...] = ()          # not tested, and no push or pull request starts it
    args: tuple[str, ...] = field(default=())


def hidden(name: str, on: str) -> Case:
    """`bad` fails and GitHub starts it for a pull request, whatever else `on:` says."""
    return Case(name, (GOOD, wf(on)), "fail", failed=("bad",))


def acting(uses: str) -> str:
    """A job that passes here, and an action it also uses."""
    return f"  half:\n    runs-on: {HERE}\n    steps:\n      - run: echo ready\n      - uses: {uses}\n"


def may_fail(step: str, test: str = PASSES) -> str:
    """A job with one test, and a step GitHub lets fail without failing the job."""
    return f"  half:\n    runs-on: {HERE}\n    steps:\n      - run: {test}\n      - {step}\n"


SOFT = "\n        continue-on-error: true"
UPLOAD = "actions/upload-artifact@v4"
NOT_SETUP = ("example/ci/setup-and-test@v1", "example/setup-tests@v1", "example/action-setup@v1",
             "actions/setup-node/test@v1", "actions/setup-tests@v1", "actions/cache/test@v1", "docker/setup-buildx-action/test@v1", "./.github/actions/setup-node",
             "gradle/actions/setup-gradle@v3")
SETUP = ("actions/checkout@v4", "actions/setup-node@v4", "Actions/Cache/Restore@v4", "pnpm/action-setup@v4", "astral-sh/setup-uv@v5")
INPUT = "workflow_dispatch: {inputs: {a: {description: %s}}}"
CASES = [
    Case("every job ran", (GOOD,), "pass"),
    # A job only a schedule starts: never run here, never silent, never a pass.
    Case("schedule, failing", (GOOD, wf(SCHEDULE)), "partial", missing=("bad",)),
    Case("schedule, passing", (GOOD, wf(SCHEDULE, job(cmd=PASSES))), "partial", missing=("bad",)),
    Case("schedule alone", (wf(SCHEDULE),), "none", missing=("bad",)),
    Case("schedule in one line", (GOOD, wf('on: {schedule: [{cron: "0 4 * * 1"}]}')), "partial", missing=("bad",)),
    Case("schedule and release", (GOOD, wf("on: [schedule, release]")), "partial", missing=("bad",)),
    Case("schedule under --all runs", (GOOD, wf(SCHEDULE)), "fail", failed=("bad",), args=("--all",)),
    Case("schedule named by --job runs", (GOOD, wf(SCHEDULE)), "fail", failed=("bad",), missing=("good",),
         args=("--job", "bad")),
    # A manual workflow is how some repositories keep the tests their local gate runs.
    Case("dispatch only, failing", (GOOD, wf("on: workflow_dispatch")), "fail", failed=("bad",)),
    Case("dispatch only, passing", (GOOD, wf("on: workflow_dispatch", job(cmd=PASSES))), "pass"),
    Case("dispatch only, beside a runner it cannot place",
         (wf(PR, job("good", cmd=PASSES), job("placed", "${{ vars.POOL || 'ubuntu-latest' }}", PASSES)),
          wf("on: workflow_dispatch")), "fail", failed=("bad",), missing=("placed",)),
    Case("dispatch only, left out by --job", (GOOD, wf("on: workflow_dispatch")), "pass", missing=("bad",),
         args=("--job", "good")),
    Case("release only, failing", (GOOD, wf("on:\n  release:\n    types: [published]")), "fail", failed=("bad",)),
    # Started by a pull request as well: the schedule changes nothing.
    hidden("schedule and pull_request", SCHEDULE + "\n  pull_request:"),
    hidden("a schedule list at its key's own column", 'on:\n  push:\n  schedule:\n  - cron: "0 4 * * 1"'),
    hidden("quoted keys", 'on:\n  "schedule":\n    - cron: "0 4 * * 1"\n  "pull_request":'),
    hidden("a list over two lines", "on: [schedule,\n  pull_request]"),
    hidden("a list over two lines, a bracket in its comment", "on: [schedule, # nightly ]\n  pull_request]"),
    hidden("quoted names in a list", "on: [\"schedule\", 'pull_request']"),
    hidden("a dash list at column 0", "on:\n- schedule\n- pull_request"),
    # A bracket, a comma or a # inside quotes is text, not YAML's own.
    hidden("a closing brace in quotes", "on: {" + INPUT % '"x}"' + ", pull_request: {}}"),
    hidden("a closing brace in single quotes", "on: {" + INPUT % "'x}'" + ", pull_request: {}}"),
    hidden("closing braces in quotes, two lines", "on: {" + INPUT % '"}}}}"' + ",\n  pull_request: {}}"),
    hidden("a closing bracket in quotes before push", "on: {" + INPUT % '"see docs]"' + ", push: {}}"),
    hidden("an opening brace in quotes", "on: {" + INPUT % '"{"' + ", pull_request: {}}"),
    hidden("a # in quotes", "on: {" + INPUT % '"issue #1"' + ", pull_request: {}}"),
    hidden("a # in quotes, two lines", "on: {" + INPUT % '"}} #1"' + ",\n  pull_request: {}}"),
    hidden("a tag filter with a brace in quotes", 'on: {push: {tags: ["v}"]}, pull_request: {}}'),
    hidden("a target branch with a brace in quotes",
           'on: {pull_request_target: {branches: ["x}"]}, pull_request: {}}'),
    hidden("a block input with a # in quotes",
           'on:\n  workflow_dispatch:\n    inputs:\n      a:\n        description: "issue #1"\n  pull_request:'),
    hidden("a block input whose text goes on below",
           "on:\n  workflow_dispatch:\n    inputs:\n      a:\n        description: |\n          don't \"\n"
           "        type: string\n  pull_request:"),
    hidden("a one-line input that goes on below, further left",
           "on:\n    pull_request_target: {branches: [a,\n  b]}\n    pull_request:"),
    hidden("a quoted input over two lines",
           'on:\n    workflow_dispatch:\n      inputs: {a: {description: "x\n  pull_request_target: y"}}\n'
           "    pull_request:"),
    # Triggers it cannot read whole: the job is not tested, whatever the half it did read says.
    *(Case(name, (GOOD, text), "partial", missing=("bad",)) for name, text in [
        ("a second on: line inside a quoted name", 'name: "X\n\non: pull_request_target\n\n"\n' + wf(PR).split("\n", 1)[1]),
        ("a line separator inside a comment", "name: X\n# note\u2028on: pull_request_target\n" + wf(PR).split("\n", 1)[1]),
        ("a merge key", wf("on:\n  <<: *base\n  pull_request_target:")),
        ("a tag filter beside a merge key", wf("on:\n  push:\n    <<: *base\n    tags: [v1]")),
        ("an explicit key", wf("on:\n  pull_request_target:\n  ? pull_request\n  : {}")),
        ("an anchored list", wf("on: &t [pull_request_target, pull_request]")),
        ("a one-line mapping on the next line", wf("on:\n  {pull_request_target: {}, pull_request: {}}")),
        ("an escaped name", wf('on: ["pull_request_target", "pull\\u005frequest"]')),
        ("a list that never closes", wf("on: [pull_request_target,\n")),
    ]),
    # Another machine's job, a matrix, a runner it cannot place.
    Case("another platform", (GOOD, wf(PR, job("far", ELSEWHERE))), "partial", missing=("far",)),
    Case("another platform, alone", (wf(PR, job("far", ELSEWHERE)),), "none", missing=("far",)),
    *(Case(f"a matrix: {what}", (GOOD, wf(PR, job(runs=runs, extra=f"    strategy:\n      matrix:\n{axes}"))),
           "partial", missing=("bad",)) for what, runs, axes in [
        ("two platforms", "${{ matrix.os }}", f"        os: [{HERE}, {ELSEWHERE}]\n"),
        ("two platforms, the other first", "${{ matrix.os }}", f"        os: [{ELSEWHERE}, {HERE}]\n"),
        ("only the other platform", "${{ matrix.os }}", f"        os: [{ELSEWHERE}]\n"),
        ("a version YAML reads as 3.1", HERE, "        python: [3.10]\n"),
        ("a quoted key", HERE, '        "python": ["3.12"]\n'),
        ("no axis at all", HERE, "        {}\n"),
    ]),
    Case("a runner from a variable", (GOOD, wf(PR, job(runs="${{ vars.POOL || 'ubuntu-latest' }}"))), "partial",
         missing=("bad",)),
    Case("services", (GOOD, wf(PR, job(extra="    services:\n      db:\n        image: postgres\n"))), "partial",
         missing=("bad",)),
    # A workflow whose jobs it cannot see used to leave no trace at all.
    Case("jobs written on one line", (GOOD, f"{PR}\njobs: {{bad: {{runs-on: {HERE}, steps: [{{run: exit 1}}]}}}}\n"),
         "partial", missing=("w1.yml",)),
    Case("a workflow without jobs", (GOOD, "name: X\n" + PR + "\n"), "partial", missing=("w1.yml",)),
    Case("a workflow that is all comments", (GOOD, "# name: X\n# on: push\n\n"), "pass"),
    # What a job did not reach, and what no push or pull request starts: named as well.
    Case("steps after the failing one",
         (wf(PR, "  bad:\n    runs-on: " + HERE + "\n    steps:\n      - uses: actions/checkout@v4\n"
                 "      - name: first\n        run: exit 1\n      - name: second\n        run: exit 1\n"),),
         "fail", failed=("bad",), missing=("bad › second",)),
    Case("a step that needs a secret",
         (wf(PR, "  half:\n    runs-on: " + HERE + '\n    steps:\n      - run: "true"\n      - name: upload\n'
                 "        run: exit 1\n        env:\n          K: ${{ secrets.K }}\n"),),
         "partial", missing=("half › upload",)),
    # An action this runner does not run is a test, unless it is known only to set up.
    *(Case(f"an action: {uses}", (wf("on: [push, pull_request]", acting(uses)),), "partial",
           missing=(f"half › {uses}",)) for uses in NOT_SETUP),
    *(Case(f"setup only: {uses}", (wf("on: [push, pull_request]", acting(uses)),), "pass") for uses in SETUP),
    # A step that may fail: an upload has no result this runner could get wrong, every other step has.
    *(Case(f"an upload that may fail: {what}", (wf(PR, may_fail(step)),), "pass") for what, step in [
        ("said after uses:", f"uses: {UPLOAD}{SOFT}\n        with:\n          name: report"),
        ("said before uses:", f"name: Save the report{SOFT}\n        if: always()\n        uses: {UPLOAD}"),
        ("said first", f"continue-on-error: true\n        uses: {UPLOAD}"),
    ]),
    Case("an upload that may fail beside a failing test", (wf(PR, may_fail(f"uses: {UPLOAD}{SOFT}", FAILS)),), "fail",
         failed=("half",)),
    *(Case(f"a step that may fail: {what}", (GOOD, wf(PR, may_fail(step + SOFT))), "partial", missing=("half",))
      for what, step in [
        ("a test", f"run: {FAILS}"),
        ("a lint action", "uses: example/lint@v1"),
        ("a setup action", "uses: actions/setup-node@v4"),
        ("a download", "uses: actions/download-artifact@v4"),
        ("another owner's upload", "uses: example/upload-artifact@v4"),
        ("a test named like an upload", f"name: {UPLOAD}\n        run: {FAILS}"),
    ]),
    Case("a job its own if: keeps to the schedule",
         (GOOD, wf("on: [pull_request, schedule]", job(extra="    if: github.event_name == 'schedule'\n"))),
         "pass", noted=("bad",)),
    Case("a tag-only workflow", (GOOD, wf('on:\n  push:\n    tags: ["v*"]')), "pass", noted=("bad",)),
    Case("a pull_request_target workflow", (GOOD, wf("on: pull_request_target")), "pass", noted=("bad",)),
]


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env=ENV,
                          check=True).stdout.strip()


def commit(repo: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode())
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "c")


def repository(root: Path, workflows: tuple[str, ...]) -> Path:
    root.mkdir(parents=True)
    git(root, "init", "-q", "-b", "main")
    commit(root, {f".github/workflows/w{i}.yml": text for i, text in enumerate(workflows)})
    return root


def tool(scripts: Path, name: str, *args: str, stdin: str = "") -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-B", str(scripts / name), *args], input=stdin, capture_output=True,
                          text=True, env=ENV, timeout=240)


def gate(scripts: Path, repo: Path, *args: str) -> dict:
    out = tool(scripts, "ci-local.py", "--repo", str(repo), "--json", "--no-rerun", "--timeout", "60", *args)
    try:
        return json.loads(out.stdout)            # the whole of stdout, or it is no record
    except ValueError:
        raise AssertionError(f"stdout is not one JSON object (exit {out.returncode}): {out.stdout[:200]!r}\n"
                             f"{out.stderr[-600:]}") from None


def accepted(scripts: Path, repo: Path) -> tuple[bool, bool]:
    """Does this head count as gated: for gate_record.py check, and for `gh pr create`?"""
    record = tool(scripts, "gate_record.py", "check", "--repo", str(repo)).returncode == 0
    guard = tool(scripts, "guard-pr-create.py", str(repo), stdin="gh pr create --title t --body b").returncode == 0
    return record, guard


def problems(scripts: Path, repo: Path, case: Case) -> list[str]:
    """Everything about this row that is not as the table says."""
    record = gate(scripts, repo, *case.args)
    listed = record.get("not_tested")
    if listed is None:
        return ["the record has no not_tested"]
    label = {True: [], False: []}  # type: dict[bool, list[str]]
    for entry in listed:
        label[entry["counts"]].append(entry["job"] + (f" › {entry['step']}" if entry["step"] else ""))
        if not entry["reason"]:
            return [f"{entry} has no reason"]
    got = {"verdict": record["verdict"], "failed": tuple(f["job"] for f in record["failed"]),
           "missing": tuple(sorted(label[True])), "noted": tuple(sorted(label[False]))}
    want = {"verdict": case.verdict, "failed": case.failed, "missing": tuple(sorted(case.missing)),
            "noted": tuple(sorted(case.noted))}
    wrong = [f"{k}: {got[k]!r}, not {want[k]!r}" for k in want if got[k] != want[k]]
    gated = case.verdict == "pass" and not case.missing
    if accepted(scripts, repo) != (gated, gated):
        wrong.append(f"record and pull request guard say {accepted(scripts, repo)}, not {gated}")
    return wrong


def test_the_rows_are_told_apart() -> None:
    assert len({c.name for c in CASES}) == len(CASES)
    assert {c.verdict for c in CASES} == {"pass", "partial", "none", "fail"}


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.name)
def test_row(case: Case, tmp_path: Path) -> None:
    assert problems(SCRIPTS, repository(tmp_path / "r", case.workflows), case) == []


# ─── The record of another tree is no pass for this one ──────────────────────

def test_a_pass_belongs_to_one_clean_commit(tmp_path: Path) -> None:
    repo = repository(tmp_path / "r", (GOOD,))
    assert accepted(SCRIPTS, repo) == (False, False), "no record yet"
    gate(SCRIPTS, repo)
    assert accepted(SCRIPTS, repo) == (True, True)
    commit(repo, {"a": "1"})
    assert accepted(SCRIPTS, repo) == (False, False), "the record names the commit before"
    (repo / "b").write_text("1")
    assert gate(SCRIPTS, repo)["dirty"] is True
    assert accepted(SCRIPTS, repo) == (False, False), "a dirty tree"


def test_a_schedule_that_gains_a_pull_request_is_run_and_fails(tmp_path: Path) -> None:
    repo = repository(tmp_path / "r", (GOOD, wf(SCHEDULE)))
    assert gate(SCRIPTS, repo)["verdict"] == "partial"
    commit(repo, {".github/workflows/w1.yml": wf(SCHEDULE + "\n  pull_request:")})
    assert accepted(SCRIPTS, repo) == (False, False), "the old record says nothing about the new workflow"
    assert gate(SCRIPTS, repo)["verdict"] == "fail"


# ─── What a person reads ─────────────────────────────────────────────────────

def test_the_text_names_each_one_with_its_reason(tmp_path: Path) -> None:
    tagged = wf('on:\n  push:\n    tags: ["v*"]', job("tagged"))
    repo = repository(tmp_path / "r", (GOOD, wf(SCHEDULE, job("weekly")), tagged, wf(PR, job("far", ELSEWHERE))))
    out = tool(SCRIPTS, "ci-local.py", "--repo", str(repo))
    assert out.returncode == 2, out.stdout
    assert re.search(r"^ci-local: PARTIAL: 1/1 job\(s\) passed .*3 not tested", out.stdout, re.M), out.stdout
    assert re.search(r"^  not tested weekly: .*schedule", out.stdout, re.M), out.stdout
    assert re.search(r"^  not tested far: needs ", out.stdout, re.M), out.stdout
    assert re.search(r"^  not tested tagged: tag-only", out.stdout, re.M), out.stdout
    plan = tool(SCRIPTS, "ci-local.py", "--repo", str(repo), "--list").stdout
    assert "3 job(s) would not be tested: weekly, tagged, far" in plan, plan


def test_a_pass_still_says_what_nothing_tested(tmp_path: Path) -> None:
    repo = repository(tmp_path / "r", (GOOD, wf("on: pull_request_target")))
    out = tool(SCRIPTS, "ci-local.py", "--repo", str(repo))
    assert out.returncode == 0, out.stdout
    assert re.search(r"^ci-local: 1/1 job\(s\) passed .*1 not tested", out.stdout, re.M), out.stdout


def test_all_says_beforehand_that_it_runs_the_scheduled_job(tmp_path: Path) -> None:
    repo = repository(tmp_path / "r", (GOOD, wf(SCHEDULE, job("weekly", cmd=PASSES))))
    out = tool(SCRIPTS, "ci-local.py", "--repo", str(repo), "--all", "--json")
    assert json.loads(out.stdout)["verdict"] == "pass"
    assert re.search(r"normally-skipped jobs:\n  · weekly ", out.stderr), out.stderr


# ─── Each guard taken out once ───────────────────────────────────────────────
# (what, file, text, replacement, the rows that must notice). The replacement must
# turn EACH named row wrong; a text that is no longer there once is a failure too.

CI, READER, RUNNER = "ci-local.py", "ci_local_triggers.py", "ci_local_runner.py"
MUTANTS: list[tuple[str, str, str, str, tuple[str, ...]]] = [
    ("a scheduled job is not run here", CI, "if job.scheduled and not include_conditional:", "if False:",
     ("schedule, failing", "schedule, passing", "schedule alone", "schedule and release")),
    ("a scheduled job keeps the run from a pass", CI, '"neither (use --all, or --job)", unproven=True)',
     '"neither (use --all, or --job)")', ("schedule, failing", "schedule in one line")),
    ("--all and --job run a scheduled job", CI, "if job.scheduled and not include_conditional:", "if job.scheduled:",
     ("schedule under --all runs", "schedule named by --job runs")),
    ("a job for another platform keeps the run from a pass", CI, "return Skip(need, unproven=True)",
     "return Skip(need)", ("another platform", "another platform, alone")),
    ("triggers that cannot be read are said to be", CI,
     'workflow_unmodelled.append("an on: block it could not read")', "pass",
     ("a merge key", "an escaped name", "an explicit key")),
    ("a workflow with no job in sight is reported", CI, "if not jobs and any(", "if False and any(",
     ("jobs written on one line", "a workflow without jobs")),
    ("a workflow of comments is none", CI, 'ln.strip() and ln.lstrip()[0] != "#" for ln in lines', "True for ln in lines",
     ("a workflow that is all comments",)),
    ("a skipped step is listed", CI, 'for s in r.steps if s.status == "skip" and s.reason != _SETUP_ACTION)',
     "for s in [])", ("a step that needs a secret",)),
    ("only a known action is setup", RUNNER, "return bool(at) and name in _SETUP_ACTIONS",
     'return bool(at) and any(p.startswith("setup-") or p in ("action-setup", "cache") for p in name.split("/")[1:])',
     tuple(f"an action: {uses}" for uses in NOT_SETUP if uses[0] != ".")),
    ("a known setup action is not a test", RUNNER, "return bool(at) and name in _SETUP_ACTIONS", "return False",
     tuple(f"setup only: {uses}" for uses in SETUP)),
    ("an upload may fail", CI, "if step.may_fail and not runner.is_upload(step.uses):", "if step.may_fail:",
     ("an upload that may fail: said after uses:", "an upload that may fail: said before uses:",
      "an upload that may fail: said first", "an upload that may fail beside a failing test")),
    ("no other step may fail", CI, "if step.may_fail and not runner.is_upload(step.uses):", "if False:",
     ("a step that may fail: a test", "a step that may fail: a lint action", "a step that may fail: a setup action",
      "a step that may fail: a download", "a step that may fail: a test named like an upload")),
    ("only the upload action is an upload", RUNNER, 'return name == "actions/upload-artifact"',
     'return name.endswith("-artifact")', ("a step that may fail: a download",
                                           "a step that may fail: another owner's upload")),
    ("a step after the failing one is listed", CI, "if s.run or s.uses][len(r.steps):]:", "if False]:",
     ("steps after the failing one",)),
    ("a job --job leaves out is listed", CI, "missing = not_tested(results) + left_out", "missing = not_tested(results)",
     ("dispatch only, left out by --job", "schedule named by --job runs")),
    ("a job nothing starts for a change does not count", CI, "counts=r.unproven", "counts=True",
     ("a job its own if: keeps to the schedule", "a tag-only workflow", "a pull_request_target workflow")),
    ("a manual workflow is run", READER, 'return "schedule" in events and', "return bool(events) and",
     ("dispatch only, failing", "release only, failing", "dispatch only, beside a runner it cannot place")),
    ("a schedule beside a pull request is run", READER, 'return "schedule" in events and events.keys() <= _OFF_PUSH_PR',
     'return "schedule" in events', ("schedule and pull_request", "quoted keys", "a dash list at column 0")),
    ("a tag filter beside a pull request is run", READER, 'if not events.keys() - {"push"} <= _OFF_PUSH_PR:', "if False:",
     ("a tag filter with a brace in quotes",)),
    ("a list entry at its key's own column is no event", READER, "if row[0] == pad and not row[1]]", "if row[0] == pad]",
     ("a schedule list at its key's own column",)),
    ("a second on: is one too many", READER, "if len(starts) > 1:", "if False:",
     ("a second on: line inside a quoted name", "a line separator inside a comment")),
    ("a bracket or a # in quotes is text", READER, """elif c in "'\\"" and (""", "elif False and (",
     ("a # in quotes", "a # in quotes, two lines", "closing braces in quotes, two lines")),
    ("a comment ends its line inside brackets", READER, 'elif c == "#" and out[-1:] in (" ", ""):', "elif False:",
     ("a list over two lines, a bracket in its comment",)),
    ("the text of a block scalar is not read", READER, "while i < len(lines) and (not lines[i].strip() or",
     "while False and (not lines[i].strip() or", ("a block input whose text goes on below",)),
]


@pytest.mark.parametrize("what, name, text, instead, rows", MUTANTS, ids=[m[0] for m in MUTANTS])
def test_without_a_guard_its_rows_go_wrong(what: str, name: str, text: str, instead: str, rows: tuple[str, ...],
                                           tmp_path: Path) -> None:
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    for shipped in SHIPPED:
        shutil.copy(SCRIPTS / shipped, scripts / shipped)
    source = (scripts / name).read_text(encoding="utf-8")
    assert source.count(text) == 1, f"{what}: {name} holds its text {source.count(text)} times, not once"
    (scripts / name).write_text(source.replace(text, instead), encoding="utf-8")
    by_name = {c.name: c for c in CASES}
    assert rows, what
    assert not problems(SCRIPTS, repository(tmp_path / "whole", by_name[rows[0]].workflows), by_name[rows[0]])
    for i, row in enumerate(rows):
        case = by_name[row]
        assert problems(scripts, repository(tmp_path / f"r{i}", case.workflows), case), f"{row!r} did not notice"


# ─── The trigger reader against PyYAML ───────────────────────────────────────
# What must not happen: it says it read an `on:`, and YAML reads other events there,
# or another filter under push. None is always safe, since that job is reported as not
# tested, so a second test holds the reader to the shapes it has to read.

def reader(source: str | None = None) -> ModuleType:
    """ci_local_triggers.py, or a changed copy of its source, as its own module."""
    path = SCRIPTS / READER
    spec = importlib.util.spec_from_loader("ci_local_triggers_under_test", loader=None)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    exec(compile(source or path.read_text(encoding="utf-8"), str(path), "exec"), module.__dict__)
    return module


EVENTS = ["push", "pull_request", "pull_request_target", "schedule", "workflow_dispatch"]
WORD = st.sampled_from([*EVENTS, "tags", "branches", "x", "'x'", '"x"', "a b", "don't", "a'b", "'it''s'", '"a\\"b"',
                        '"}"', "'}'", '"]"', "'{'", '"x, y"', '"a #b"', "a#b", "'#'", "http://h", "v*", "-1", "null", "",
                        "'", '"', "a 'b", "a: b", "*x", "&x y", "!x y", "- x", "'x' y", '"t\\x61gs"', "a]", "a}", "\\"])
JOINT = st.sampled_from([", ", ",", ",\n  ", ",\n", ", # c ]\n  ", " # c\n    , ", ": ", ":", " "])


def flow(children: st.SearchStrategy[str]) -> st.SearchStrategy[str]:
    pair = st.tuples(WORD, st.sampled_from([": ", ":", " : "]), children).map("".join)
    return st.tuples(st.sampled_from(["{}", "[]", "{}", "[]", "{]", "{ "]),
                     st.lists(st.tuples(st.one_of(pair, children), JOINT), max_size=3)
                     ).map(lambda t: t[0][0] + "".join(a + b for a, b in t[1])[:-1] + t[0][1])


FLOW = st.recursive(WORD, flow, max_leaves=8)
KEY = st.sampled_from([*[f"{e}:" for e in EVENTS], "tags:", "branches:", "inputs:", "a:", "'push':", '"a":', "- ", "- a:",
                       "- cron:", "", "<<:", "?", ":", "# c", "a b:", "push :",
                       '"t\\x61gs":', '"pus\\x68":'])
VALUE = st.one_of(st.just(""), st.just(""), WORD, FLOW,
                  st.sampled_from(["|", ">-", "|2", "& |", "&a |", "!!str |", "[x", "{x", "x]", "# c", "'x", 'x"']))
LINE = st.tuples(st.sampled_from([0, 2, 2, 2, 4, 4, 6, 8]), KEY, VALUE).map(lambda t: f"{' ' * t[0]}{t[1]} {t[2]}")
BLOCK = st.lists(LINE, min_size=1, max_size=7).map(lambda ls: "\n" + "\n".join(ls))
ON = st.one_of(FLOW.map(lambda f: " " + f), BLOCK,
               st.tuples(WORD, st.sampled_from(["", " # c", "\n  push", "\n  x: y"])).map(lambda t: " " + "".join(t)),
               st.tuples(flow(FLOW), st.sampled_from(["", " # c", " x", "\n  push:", "\n]"])).map(lambda t: " " + "".join(t)))


def yaml_events(on: str) -> dict[str, set[str] | None] | None:
    """What YAML reads in `on:<text>`: event -> its filters' names. None when it refuses."""
    try:
        doc = yaml.load(f"on:{on}\njobs: x\n", Loader=yaml.BaseLoader)
        if not isinstance(doc, dict) or set(doc) != {"on", "jobs"}:
            return None
        value = doc["on"]
        if isinstance(value, str):
            return {value: set()}
        if isinstance(value, list):
            return {name: set() for name in value}
        return {k: set(v) if isinstance(v, dict) else None for k, v in value.items()}
    except (yaml.YAMLError, TypeError):
        return None


def disagreement(module: ModuleType, on: str) -> str:
    got, want = module.read(f"on:{on}\njobs: x".splitlines()), yaml_events(on)
    if got is None or want is None:
        return ""
    if set(got) != set(want):
        return f"{on!r}: read {sorted(got)}, YAML reads {sorted(want)}"
    filters = want.get("push") or set()
    return "" if set(got.get("push", {})) == filters else f"{on!r}: push filters {got['push']}, YAML reads {filters}"


# Shapes the search meets too seldom: names YAML decodes, filters it gives to push.
TRICKY = ['\n  push:\n    "t\\x61gs": [v]', ' {push: {"br\\x61nches": [a], tags: [v]}}', "\n  push:\n    'a''b': x",
          "\n  push: {tags: [v], tags: [w]}", " push\n  # c\n  pull_request", "\n  push:\n    tags:\n    - v\n    branches: *b"]


def search(module: ModuleType, examples: int) -> None:
    for on in TRICKY:
        assert not disagreement(module, on), disagreement(module, on)

    @settings(max_examples=examples, deadline=None, database=None, derandomize=True,
              phases=(Phase.explicit, Phase.generate), suppress_health_check=list(HealthCheck))
    @given(ON)
    def agrees(on: str) -> None:
        assert not disagreement(module, on), disagreement(module, on)
    agrees()


def test_the_reader_says_what_yaml_says_or_nothing() -> None:
    search(reader(), 6000)


@pytest.mark.parametrize("on, events", [
    (" push", ["push"]), (" 'push' # x", ["push"]), (" [push, pull_request]", ["pull_request", "push"]),
    ("\n  push:\n    branches: [main]\n  pull_request: {}\n", ["pull_request", "push"]),
    ("\n    # why\n\n    push:\n      branches:\n      - main\n      - 'v*'\n    schedule:\n    - cron: '1 2 * * *'\n",
     ["push", "schedule"]),
    ("\n  workflow_dispatch:\n    inputs:\n      a:\n        description: >-\n          one: {\n\n          two\n"
     "        options: [a,\n                  b]\n        default: it's fine: no\n  push: null", ["push", "workflow_dispatch"]),
])
def test_the_reader_reads_what_people_write(on: str, events: list[str]) -> None:
    got = reader().read(f"on:{on}\njobs: x".splitlines())
    assert got is not None and sorted(got) == events


# Each rule undone in a copy: the same search must then find a wrong answer.
RULES = [
    ("nothing may follow a quoted value", "if quoted is None:", "if False:"),
    ("a line under a one-line value is refused", "elif rest:", "elif False:"),
    ("an event is lower-case letters", "or not all(_EVENT.fullmatch(name) for name in events)", ""),
    ("an escaped name is refused", """if "\\\\" in text or "''" in text:""", "if False:"),
    ("a line that is no key is refused", "if not rows or pad <= rows[-1][0] or", "if False and"),
]


@pytest.mark.parametrize("what, text, instead", RULES, ids=[r[0] for r in RULES])
def test_without_a_rule_the_search_finds_a_wrong_answer(what: str, text: str, instead: str) -> None:
    source = (SCRIPTS / READER).read_text(encoding="utf-8")
    assert source.count(text) == 1, f"{what}: the reader holds its text {source.count(text)} times, not once"
    with pytest.raises((AssertionError, AttributeError, TypeError, IndexError)):
        search(reader(source.replace(text, instead)), 6000)
