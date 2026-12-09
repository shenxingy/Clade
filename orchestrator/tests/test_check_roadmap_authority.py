"""check-roadmap-authority.py: plans and goals state their role; docs/ is indexed.

Rule 2 (each roadmap document states its role) covered five fixed files until
2026-12-08, and nothing indexed `docs/`. Two finished plans under
`docs/plans/` and `docs/goals/` read exactly like live ones. These tests run
the script against a throwaway repository so each new rule is seen to fail,
and the real repository is checked last.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "configs" / "scripts" / "check-roadmap-authority.py"

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="needs git")

INDEX = """# Docs index

- [Guide](guide.md)
- [Now](NOW.md)
- [Research](research/README.md)
- [Plan](plans/p.md)
- [Goal](goals/g.md)
"""

ROLE = "> **Role: finished, history.**\n"


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _git_add(root: Path, *paths: str) -> None:
    subprocess.run(["git", "-C", str(root), "add", "--", *paths], check=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A minimal repository that satisfies every rule."""
    root = tmp_path / "repo"
    (root / "configs" / "scripts").mkdir(parents=True)
    shutil.copy2(SCRIPT, root / "configs" / "scripts" / SCRIPT.name)
    subprocess.run(["git", "init", "-q", str(root)], check=True)

    _write(root, "TODO.md", "# TODO\n\nThe single source of open work.\n\n- [ ] one\n")
    for name in ("VISION.md", "IMPLEMENTATION_PLAN.md", "PROGRESS.md", "docs/NOW.md"):
        _write(root, name, f"# {name}\n\n**Role:** state.\n")
    _write(root, "docs/README.md", INDEX)
    _write(root, "docs/guide.md", "# Guide\n")
    _write(root, "docs/research/README.md", "# Research\n")
    _write(root, "docs/research/a.md", "# A\n")
    _write(root, "docs/plans/p.md", "# Plan\n\n" + ROLE + "\n- [ ] its own checklist\n")
    _write(root, "docs/goals/g.md", "# Goal\n\n" + ROLE)
    _git_add(root, ".")
    return root


def _run(root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(root / "configs" / "scripts" / SCRIPT.name)],
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_fixture_passes(repo: Path) -> None:
    result = _run(repo)
    assert result.returncode == 0, result.stderr
    assert "2 plan/goal file(s) state theirs" in result.stdout


@pytest.mark.parametrize("rel", ["docs/plans/p.md", "docs/goals/g.md"])
def test_plan_or_goal_without_role_fails(repo: Path, rel: str) -> None:
    _write(repo, rel, "# Approved plan (2026-06-12)\n\nDo the thing.\n")
    result = _run(repo)
    assert result.returncode == 1
    assert f"{rel}: no role line" in result.stderr


def test_role_below_the_header_window_fails(repo: Path) -> None:
    _write(repo, "docs/plans/p.md", "# Plan\n" + "\n" * 20 + ROLE)
    result = _run(repo)
    assert result.returncode == 1
    assert "docs/plans/p.md: no role line" in result.stderr


def test_untracked_plan_is_not_judged(repo: Path) -> None:
    # A scratch file in the working tree is not part of the repository.
    _write(repo, "docs/plans/scratch.md", "# Scratch\n")
    assert _run(repo).returncode == 0


def test_tracked_file_deleted_from_worktree_is_skipped(repo: Path) -> None:
    # Deleted but not yet staged: nothing to read, and no crash reading it.
    (repo / "docs" / "plans" / "p.md").unlink()
    result = _run(repo)
    assert result.returncode == 0, result.stderr


def test_unindexed_top_level_page_fails(repo: Path) -> None:
    _write(repo, "docs/new-guide.md", "# New\n")
    _git_add(repo, "docs/new-guide.md")
    result = _run(repo)
    assert result.returncode == 1
    assert "does not link docs/new-guide.md" in result.stderr


def test_one_link_into_a_folder_covers_it(repo: Path) -> None:
    _write(repo, "docs/research/b.md", "# B\n")
    _git_add(repo, "docs/research/b.md")
    assert _run(repo).returncode == 0


def test_unlinked_folder_fails(repo: Path) -> None:
    _write(repo, "docs/releases/v1.md", "# v1\n")
    _git_add(repo, "docs/releases/v1.md")
    result = _run(repo)
    assert result.returncode == 1
    assert "does not link docs/releases/" in result.stderr


def test_each_plan_must_be_linked_by_name(repo: Path) -> None:
    # plans/ is already linked through p.md; a second plan still needs its own.
    _write(repo, "docs/plans/q.md", "# Q\n\n" + ROLE)
    _git_add(repo, "docs/plans/q.md")
    result = _run(repo)
    assert result.returncode == 1
    assert "does not link docs/plans/q.md" in result.stderr


def test_missing_index_fails(repo: Path) -> None:
    (repo / "docs" / "README.md").unlink()
    result = _run(repo)
    assert result.returncode == 1
    assert "docs/README.md: missing" in result.stderr


def test_without_git_the_tracked_rules_say_not_checked(repo: Path, tmp_path: Path) -> None:
    # No git on PATH: rules 2 (plans/goals) and 4 have nothing to compare, and
    # the pass line must not claim they held.
    _write(repo, "docs/new-guide.md", "# Unindexed, invisible without git\n")
    nobin = tmp_path / "nobin"
    nobin.mkdir()
    result = subprocess.run(
        [sys.executable, str(repo / "configs" / "scripts" / SCRIPT.name)],
        capture_output=True,
        text=True,
        timeout=60,
        env={"PATH": str(nobin)},
    )
    assert result.returncode == 0, result.stderr
    assert "NOT checked (git unavailable)" in result.stdout
    assert "links every docs/ entry" not in result.stdout


def test_this_repository_passes() -> None:
    result = subprocess.run(
        [sys.executable, str(SCRIPT)], capture_output=True, text=True, timeout=60
    )
    assert result.returncode == 0, result.stderr
