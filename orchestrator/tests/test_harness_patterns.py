"""Cross-session procedure counts are per project and never include raw shell arguments."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys

SCRIPT = Path(__file__).resolve().parents[2] / "configs/scripts/harness-usage.py"


def record(home, slug, session, commands, *, prefix=None, when=None):
    project = home / ".claude" / "projects" / slug
    project.mkdir(parents=True, exist_ok=True)
    with (project / f"{session}.jsonl").open("w") as out:
        for i, command in enumerate(commands):
            block = {"type": "tool_use", "name": "Bash", "id": f"{prefix or session}-{i}",
                     "input": {"command": command}}
            print(json.dumps({"type": "assistant", "sessionId": session,
                              "timestamp": when or datetime.now(timezone.utc).isoformat(),
                              "message": {"content": [block]}}), file=out)


def report(home, *extra, code=0):
    env = dict(os.environ, HOME=str(home), CLAUDE_CONFIG_DIR=str(home / ".claude"))
    result = subprocess.run([sys.executable, str(SCRIPT), "--procedures", "project", "--json", *extra],
                            env=env, capture_output=True, text=True, timeout=20)
    assert result.returncode == code, result.stderr
    assert "private-value" not in result.stdout + result.stderr
    return json.loads(result.stdout) if not code else result.stderr


STEPS = ["git status --short", "rg 'private-value' src", "python3 -m pytest tests/private-value"]


def test_three_sessions_not_three_occurrences(tmp_path):
    assert report(tmp_path)["sequences"] == []
    record(tmp_path, "project", "one", STEPS * 5)
    record(tmp_path, "project", "two", STEPS)
    record(tmp_path, "project", "fork", STEPS, prefix="two")
    record(tmp_path, "project", "stale", STEPS, when="2000-01-01T00:00:00Z")
    record(tmp_path, "elsewhere", "third", STEPS)
    assert report(tmp_path)["sequences"] == []
    record(tmp_path, "project", "three", ["git status", "rg something-else .", "pytest -q"])
    assert report(tmp_path)["sequences"] == [{"steps": ["git status", "rg", "pytest"], "sessions": 3}]
    assert not (tmp_path / ".claude/harness-usage").exists()


def test_unknown_commands_break_a_sequence(tmp_path):
    for session in ("a", "b", "c"):
        record(tmp_path, "project", session, [STEPS[0], "private-value", *STEPS[1:]])
    (tmp_path / ".claude/projects/project/bad.jsonl").write_text("invalid\n")
    result = report(tmp_path)
    assert result["sequences"] == []
    assert result["malformed"] == 1
    assert "ledger" in report(tmp_path, "--ledger", code=2)
