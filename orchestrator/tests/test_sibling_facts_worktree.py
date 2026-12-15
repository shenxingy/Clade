"""check-sibling-facts.py and git linked worktrees.

A report from another repository said the script "fails inside git worktrees
('Not a git repository')". Reproduced against the version it ran: the failure
was not worktree-specific. The deployed copy diffed its own install directory
(fixed when REPO became the caller's top level), and it said so under the
heading RANGE NOT CHECKED with advice to deepen a shallow clone, which pointed
the reader anywhere but at the cause. Two things were left to fix:

- the message: "not a git repository" is its own NOT CHECKED outcome, with no
  shallow-clone advice;
- the real worktree defect the report did not name: the tree search walked the
  filesystem, so a linked worktree INSIDE the checkout (`.claude/worktrees/`,
  where agents put theirs) had its whole copy of the tree reported as sibling
  sites, the changed file's own copy included.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
GATE = REPO / "configs" / "scripts" / "check-sibling-facts.py"


def _env(ceiling: Path | None = None) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    if ceiling is not None:
        env["GIT_CEILING_DIRECTORIES"] = str(ceiling)
    return env


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t",
                    "-c", "commit.gpgsign=false", *args],
                   cwd=root, env=_env(), check=True, capture_output=True)


def _repo(tmp_path: Path, gitignore: str | None = None) -> Path:
    root = tmp_path / "main"
    (root / "docs").mkdir(parents=True)
    (root / "docs" / "a.md").write_text("the gate runs 61 suites\n", encoding="utf-8")
    (root / "README.md").write_text("we keep 61 suites green\n", encoding="utf-8")
    if gitignore is not None:
        (root / ".gitignore").write_text(gitignore, encoding="utf-8")
    _git(root, "init", "-q")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "init")
    return root


def _run(cwd: Path, gate: Path = GATE, env: dict[str, str] | None = None):
    return subprocess.run([sys.executable, str(gate)], cwd=cwd,
                          env=env or _env(), capture_output=True, text=True,
                          check=False, timeout=120)


def _change(root: Path) -> None:
    (root / "docs" / "a.md").write_text("the gate runs 62 suites\n", encoding="utf-8")


# ─── Run from inside a linked worktree ───

def test_run_from_a_linked_worktree_reports_its_sibling(tmp_path):
    # The scenario the report described. It passed on the code before this
    # change too (REPO is git's top level, which a linked worktree has); it is
    # here so the claim "fails inside worktrees" stays answered by a test.
    root = _repo(tmp_path)
    wt = tmp_path / "wt"
    _git(root, "worktree", "add", "-q", "-b", "x", str(wt))
    _change(wt)
    out = _run(wt / "docs")
    assert out.returncode == 0, out.stderr
    assert "61 suites" in out.stdout, out.stdout
    assert "still in:   README.md" in out.stdout, out.stdout
    assert "changed in: docs/a.md" in out.stdout, out.stdout


def test_deployed_copy_run_from_a_linked_worktree(tmp_path):
    # The reporter ran the copy install.sh puts outside every repository. A
    # copy two levels under an unrelated directory reproduces where its own
    # parents[2] pointed before REPO became the caller's top level.
    root = _repo(tmp_path)
    wt = tmp_path / "wt"
    _git(root, "worktree", "add", "-q", "-b", "x", str(wt))
    _change(wt)
    deployed = tmp_path / "home" / ".claude" / "scripts" / GATE.name
    deployed.parent.mkdir(parents=True)
    shutil.copy2(GATE, deployed)
    out = _run(wt, gate=deployed)
    assert "Not a git repository" not in out.stdout + out.stderr, out.stdout
    assert "still in:   README.md" in out.stdout, out.stdout


# ─── A linked worktree inside the checkout ───

def test_nested_worktree_copy_is_not_a_sibling(tmp_path):
    root = _repo(tmp_path)
    _git(root, "worktree", "add", "-q", "-b", "agent",
         str(root / ".claude" / "worktrees" / "agent"))
    _change(root)
    out = _run(root)
    assert "still in:   README.md" in out.stdout, out.stdout
    # The worktree's copies of README.md AND of the changed file itself were
    # both reported before; neither is a site the change failed to reach.
    assert ".claude/worktrees/" not in out.stdout, out.stdout


def test_nested_worktree_under_an_ignored_dir_is_not_a_sibling(tmp_path):
    # The usual layout: the worktree directory is gitignored.
    root = _repo(tmp_path, gitignore=".claude/worktrees/\n")
    _git(root, "worktree", "add", "-q", "-b", "agent",
         str(root / ".claude" / "worktrees" / "agent"))
    _change(root)
    out = _run(root)
    assert "still in:   README.md" in out.stdout, out.stdout
    assert ".claude/worktrees/" not in out.stdout, out.stdout


def test_untracked_unignored_file_is_still_searched(tmp_path):
    # The new enumeration lists untracked files too: a doc not yet added is a
    # sibling site the commit is about to ship.
    root = _repo(tmp_path)
    (root / "NOTES.md").write_text("still 61 suites here\n", encoding="utf-8")
    _change(root)
    out = _run(root)
    assert "still in:   NOTES.md" in out.stdout, out.stdout


def test_undecodable_file_name_does_not_crash_the_run(tmp_path):
    # git lists names as bytes. A strict UTF-8 decode of `git ls-files` raised
    # on one name that does not decode, anywhere in the tree, and the run died
    # with a traceback; the filesystem walk it replaced decoded names with
    # fsdecode. macOS file systems refuse such a name, so there it is skipped.
    root = _repo(tmp_path)
    try:
        fd = os.open(os.path.join(os.fsencode(root), b"bad\xff.md"),
                     os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except OSError as exc:
        pytest.skip(f"this file system refuses a non-UTF-8 name: {exc}")
    os.write(fd, b"nothing to see\n")
    os.close(fd)
    _change(root)
    out = _run(root)
    assert out.returncode == 0, out.stderr
    assert "still in:   README.md" in out.stdout, out.stdout


# ─── Outside any repository ───

def test_outside_a_repo_does_not_blame_a_shallow_clone(tmp_path):
    bare = tmp_path / "bare"
    bare.mkdir()
    out = _run(bare, env=_env(ceiling=tmp_path))
    assert out.returncode == 0
    assert "NOT CHECKED" in out.stdout, out.stdout
    assert "not inside a git repository" in out.stdout, out.stdout
    assert "shallow clone" not in out.stdout, out.stdout
    assert "no changed fact survives anywhere else" not in out.stdout
