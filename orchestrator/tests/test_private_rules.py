"""Private correction rules follow a repository across linked worktrees."""
import json
import os
from pathlib import Path
import subprocess

import pytest

HOOKS = Path(__file__).resolve().parents[2] / "configs/hooks"


@pytest.fixture
def tree(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    project = tmp_path / "project"
    link = tmp_path / "linked"
    env = {**os.environ, "HOME": str(home), "CLAUDE_CONFIG_DIR": str(home / ".claude"),
           "XDG_RUNTIME_DIR": str(home), "GIT_CONFIG_NOSYSTEM": "1"}
    for k in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE", "GIT_COMMON_DIR"):
        env.pop(k, None)

    def git(*args):
        return subprocess.check_output(["git", "-c", "user.email=test@example.invalid",
                                        "-c", "user.name=test", *map(str, args)], cwd=tmp_path, env=env)

    git("init", "-q", project)
    git("-C", project, "commit", "-qm", "parent", "--allow-empty")
    git("-C", project, "worktree", "add", "-q", "--detach", link)

    def run(cwd, script, *args, check=True):
        return subprocess.run(["bash", "-c", script, "bash", str(HOOKS), *args], cwd=cwd, text=True,
                              capture_output=True, check=check, input='{"source":"startup"}',
                              env={**env, "CLAUDE_PROJECT_DIR": str(cwd)}, timeout=20)

    return home, project, link, run


FIND = 'source "$1/lib/private-rules.sh" && clade_project_rules "$PWD" create'
PROMOTE = 'source "$1/learning-to-rule.sh"; run_learning_promotion "$PWD"; echo "$LEARNING_SUMMARY"'
LESSON = "Double check the selected working directory before running a build."


def test_checkout_identity(tree):
    home, project, link, run = tree
    sub = link / "sub"
    sub.mkdir()
    other = home / "other"
    other.mkdir()
    (other / "CLAUDE.md").touch()
    key = run(project, FIND).stdout.strip()
    assert key == run(link, FIND).stdout.strip() == run(sub, FIND).stdout.strip()
    assert key != run(other, FIND).stdout.strip()
    assert Path(key).is_relative_to(home / ".local/share/clade/private/project-rules")
    assert Path(key).parent.stat().st_mode & 0o777 == 0o700


def test_learning_can_be_read_from_another_worktree(tree):
    home, project, link, run = tree
    path = project / ".claude/learnings.jsonl"
    path.parent.mkdir()
    before = json.dumps({"confidence": 99, "content": LESSON, "type": "tool", "id": "1"}) + "\n"
    path.write_text(before)
    run(project, PROMOTE)
    run(project, PROMOTE)
    assert path.read_text() == before
    assert not (project / ".claude/corrections").exists()
    rules = Path(run(link, FIND).stdout.strip())
    assert rules.read_text().count(LESSON) == 1
    assert rules.stat().st_mode & 0o777 == 0o600
    context = run(link, 'bash "$1/session-context.sh"').stdout
    assert LESSON in context


def test_no_write_through_an_untrusted_path(tree):
    home, project, link, run = tree
    key = Path(run(project, FIND).stdout.strip())
    target = project / "CLAUDE.md"
    target.write_text("unchanged")
    key.symlink_to(target)
    assert run(link, FIND, check=False).returncode != 0
    assert target.read_text() == "unchanged"
    key.unlink()
    (home / ".claude").mkdir()
    (home / ".claude/private-projects").write_text(str(project))
    assert run(link, FIND, check=False).returncode != 0
