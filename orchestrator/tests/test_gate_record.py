"""gate_record.py: ci-local.py saves its record where land-pr.py, create-pr and committer look.

On 2026-12-08 seven pull_request CI runs failed because PRs were opened, and open
ones pushed to, before the local gate ran on that head. These tests pin the
record store that lets the PR path ask "is this exact head gated?":

- ci-local.py itself (not the helper alone) writes the record for its head to
  <git common dir>/clade-gate/<head>.json, in --json and in text mode;
- a dirty or --job run never replaces a record already there;
- `check` certifies exactly what land-pr.py would (pass, clean, every job, this head).

committer.sh's use of push-check is pinned, with a mutation per guard, in
tests/test-checks.sh ("committer.sh holds a push to an open PR").
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "configs" / "scripts"
CI_LOCAL = SCRIPTS / "ci-local.py"
GATE_RECORD = SCRIPTS / "gate_record.py"

GIT_ENV = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@example.com",
           "GIT_COMMITTER_NAME": "T", "GIT_COMMITTER_EMAIL": "t@example.com"}

WORKFLOW = """name: CI
on:
  push:
    branches: [main]
  pull_request:
    branches: [main]
jobs:
  tiny:
    name: Tiny
    runs-on: ubuntu-latest
    steps:
      - name: Pass
        run: {command}
"""


def _load():
    spec = importlib.util.spec_from_file_location("gate_record_under_test", GATE_RECORD)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def git(repo: Path, *args: str) -> str:
    out = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                         env={**os.environ, **GIT_ENV}, check=True)
    return out.stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    r.mkdir()
    git(r, "init", "-q", "-b", "main")
    wf = r / ".github" / "workflows"
    wf.mkdir(parents=True)
    (wf / "ci.yml").write_text(WORKFLOW.format(command="true"), encoding="utf-8")
    git(r, "add", "-A")
    git(r, "commit", "-qm", "init")
    return r


def ci_local(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, **GIT_ENV}
    return subprocess.run([sys.executable, str(CI_LOCAL), "--repo", str(repo), "--timeout", "60", *args],
                          capture_output=True, text=True, env=env, timeout=240)


def record_at(repo: Path, head: str) -> Path:
    common = git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return Path(common) / "clade-gate" / f"{head}.json"


def check(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(GATE_RECORD), "check", "--repo", str(repo), *args],
                          capture_output=True, text=True, env={**os.environ, **GIT_ENV}, timeout=60)


# ─── ci-local.py writes the record (the call site, not the helper) ───────────

def test_ci_local_json_saves_its_record_for_the_head(repo: Path) -> None:
    out = ci_local(repo, "--json")
    assert out.returncode == 0, out.stderr[-2000:]
    head = git(repo, "rev-parse", "HEAD")
    path = record_at(repo, head)
    assert path.is_file(), f"ci-local --json saved no record at {path}; stderr: {out.stderr[-500:]}"
    saved = json.loads(path.read_text(encoding="utf-8"))
    printed = json.loads(out.stdout)
    assert saved == printed, "the saved record is not the record ci-local printed"
    assert saved["head"] == head and saved["verdict"] == "pass" and saved["dirty"] is False
    assert f"gate record saved: {path}" in out.stderr
    assert check(repo).returncode == 0


def test_ci_local_text_mode_saves_and_names_the_record(repo: Path) -> None:
    out = ci_local(repo)
    assert out.returncode == 0, out.stdout[-2000:]
    path = record_at(repo, git(repo, "rev-parse", "HEAD"))
    assert path.is_file()
    assert f"gate record saved: {path}" in out.stdout


def test_a_worktree_shares_the_record(repo: Path, tmp_path: Path) -> None:
    wt = tmp_path / "wt"
    git(repo, "worktree", "add", "-q", "--detach", str(wt))
    assert ci_local(wt, "--json").returncode == 0
    head = git(repo, "rev-parse", "HEAD")
    assert record_at(repo, head).is_file(), "the record is not in the common git dir"
    assert check(repo).returncode == 0, "the main checkout does not see the worktree's record"


def test_a_dirty_run_never_replaces_a_record(repo: Path) -> None:
    assert ci_local(repo, "--json").returncode == 0
    head = git(repo, "rev-parse", "HEAD")
    (repo / "scratch.txt").write_text("untracked\n", encoding="utf-8")
    out = ci_local(repo, "--json")
    assert json.loads(out.stdout)["dirty"] is True
    assert json.loads(record_at(repo, head).read_text(encoding="utf-8"))["dirty"] is False
    assert "does not replace it" in out.stderr
    assert check(repo).returncode == 0


def test_a_red_run_replaces_a_green_record(repo: Path) -> None:
    assert ci_local(repo, "--json").returncode == 0
    (repo / ".github" / "workflows" / "ci.yml").write_text(WORKFLOW.format(command="false"), encoding="utf-8")
    git(repo, "commit", "-qam", "break")
    assert ci_local(repo, "--json", "--no-rerun").returncode == 1
    out = check(repo)
    assert out.returncode == 1 and "is red" in out.stderr, out.stderr
    assert "ci-local.py --json" in out.stderr, "the refusal does not say how to gate"
    assert "--ungated" in out.stderr, "the refusal does not name the escape hatch"


# ─── What certifies a head (land-pr.py's reading) ────────────────────────────

def _write(repo: Path, head: str, **fields) -> None:
    path = record_at(repo, head)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"head": head, "dirty": False, "left_out": [], "verdict": "pass", **fields}),
                    encoding="utf-8")


@pytest.mark.parametrize("fields, needle", [
    ({"verdict": "partial", "unproven": []}, "partial"),
    ({"verdict": "flaky"}, "flaky"),
    ({"dirty": True}, "dirty"),
    ({"left_out": ["Lint"]}, "--job"),
    ({"verdict": "fail"}, "red"),
])
def test_check_refuses_what_land_pr_refuses(repo: Path, fields: dict, needle: str) -> None:
    head = git(repo, "rev-parse", "HEAD")
    _write(repo, head, **fields)
    out = check(repo)
    assert out.returncode == 1 and needle in out.stderr, out.stderr


def test_check_refuses_a_record_naming_another_head(repo: Path) -> None:
    head = git(repo, "rev-parse", "HEAD")
    _write(repo, head)
    path = record_at(repo, head)
    path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "head": "0" * 40}), encoding="utf-8")
    out = check(repo)
    assert out.returncode == 1 and "names" in out.stderr, out.stderr


def test_check_without_a_record_says_how_to_gate(repo: Path) -> None:
    out = check(repo)
    assert out.returncode == 1 and "no gate record" in out.stderr and "ci-local.py --json" in out.stderr


def test_partial_is_accepted_only_when_asked(repo: Path) -> None:
    head = git(repo, "rev-parse", "HEAD")
    _write(repo, head, verdict="partial", unproven=[])
    assert check(repo).returncode == 1
    assert check(repo, "--allow-partial").returncode == 0


def test_allow_partial_does_not_cover_a_flaky_step(repo: Path) -> None:
    head = git(repo, "rev-parse", "HEAD")
    flaky = [{"job": "Unit", "workflow": "ci.yml", "step": "test the bot", "first_exit": 1}]
    _write(repo, head, verdict="partial", unproven=[], flaky=flaky)
    out = check(repo, "--allow-partial")
    assert out.returncode == 1 and "Unit > test the bot (ci.yml)" in out.stderr, out.stderr


def test_save_ignores_a_record_without_a_commit(tmp_path: Path) -> None:
    gr = _load()
    assert gr.save(tmp_path, {"head": None}).startswith("no gate record saved")
    assert not (tmp_path / ".git").exists()


def test_save_prunes_records_older_than_the_window(repo: Path) -> None:
    gr = _load()
    head = git(repo, "rev-parse", "HEAD")
    old = record_at(repo, "a" * 40)
    old.parent.mkdir(parents=True, exist_ok=True)
    old.write_text("{}", encoding="utf-8")
    stale = 1_000_000_000
    os.utime(old, (stale, stale))
    assert gr.save(repo, {"head": head, "dirty": False, "verdict": "pass"}).startswith("gate record saved")
    assert not old.exists() and record_at(repo, head).exists()


def test_abbreviated_head_and_path_use_the_same_record(repo: Path) -> None:
    head = git(repo, "rev-parse", "HEAD")
    short = head[:9]
    _write(repo, head)
    git(repo, "commit", "--allow-empty", "-qm", "next")
    git(repo, "branch", short)
    assert check(repo).returncode == 1
    assert check(repo, "--head", short).returncode == 0
    assert check(repo, "--head", short.upper()).returncode == 0
    path = subprocess.check_output([sys.executable, str(GATE_RECORD), "path", "--repo", str(repo),
                                    "--head", short], text=True)
    assert Path(path.strip()) == record_at(repo, head)
    _write(repo, head, verdict="fail")
    assert check(repo, "--head", short).returncode == 1


def test_prefix_rejects_missing_objects_non_commits_and_revisions(repo: Path) -> None:
    tree = git(repo, "rev-parse", "HEAD^{tree}")
    for value in (tree[:10], "0123456789abcdef", "HEAD", "HEAD~", "../file", "", "abc"):
        result = check(repo, "--head", value)
        assert result.returncode == 1 and "no unique commit" in result.stderr
