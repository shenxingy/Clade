"""Exercise the actual Bash PreToolUse entry point, including damaged installs."""
import concurrent.futures
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

CONFIG = Path(__file__).resolve().parents[2] / "configs"
HOOK = CONFIG / "hooks/wait-guard.sh"


def invoke(root, command, sid="session-private", *, hook=HOOK, background=False, **extra):
    event = {"tool_name": "Bash", "session_id": sid,
             "tool_input": {"command": command, "run_in_background": background}, **extra}
    out = subprocess.run(["bash", str(hook)], input=json.dumps(event), text=True, timeout=5,
                         env={**os.environ, "CLADE_RUNTIME_DIR": str(root)},
                         capture_output=True, check=True).stdout
    if not out:
        return ""
    result = json.loads(out)["hookSpecificOutput"]
    assert set(result) == {"hookEventName", "additionalContext"}
    assert result["hookEventName"] == "PreToolUse"
    return result["additionalContext"]


def test_wiring():
    groups = json.loads((CONFIG / "settings-hooks.json").read_text())["hooks"]["PreToolUse"]
    entries = [h for g in groups if g["matcher"] == "Bash" for h in g["hooks"] if h["id"] == "wait-guard"]
    assert len(entries) == 1
    assert entries[0]["command"] == "~/.claude/hooks/wait-guard.sh"
    assert not entries[0].get("async") and entries[0].get("onFailure") != "block"


@pytest.mark.parametrize("first,second,advice", [
    ("cat job-private.output", "tail -n 3 job-private.output", "completion notice"),
    ("tail -n 10 job-private.log", "tail job-private.log", "tail -F"),
    ("gh pr checks 123", "gh pr checks 123 --json name", "land-pr.py"),
    ("gh run view 456", "gh run view 456 --log", "mainline-ci"),
])
def test_repeats(tmp_path, first, second, advice):
    assert not invoke(tmp_path, first)
    assert not invoke(tmp_path, first, sid="other-session")
    assert advice in invoke(tmp_path, second)
    for file in tmp_path.iterdir():
        assert not any(s in file.read_text() for s in (first, "job-private", "session-private"))
    assert len((tmp_path / "wait-warnings.jsonl").read_text().splitlines()) == 1


def test_target_and_expiry(tmp_path):
    assert not invoke(tmp_path, "gh pr checks 32")
    assert not invoke(tmp_path, "gh run view 32")
    assert not invoke(tmp_path, "gh pr checks 33")
    state, = tmp_path.glob("wait-*.json")
    state.write_text(json.dumps(dict.fromkeys(json.loads(state.read_text()), 1)))
    assert not invoke(tmp_path, "gh pr checks 32")
    state.write_text("bad")
    assert not invoke(tmp_path, "gh pr checks 32")
    assert invoke(tmp_path, "gh pr checks 32")


@pytest.mark.parametrize("command", [
    "until test -e done; do sleep 1; done", "while test -f busy; do sleep 2; done",
    "cd repo && sleep 30 && gh pr checks 32", "sleep 60; cat job.output",
])
def test_foreground(tmp_path, command):
    assert "run_in_background" in invoke(tmp_path, command, entrypoint="sdk-cli")
    assert not invoke(tmp_path, command, background=True)
    assert not invoke(tmp_path, command, agent_id="child")
    assert not invoke(tmp_path, command, transcript_path="/project/id/subagents/agent-42.jsonl")


def test_quiet(tmp_path):
    for cmd in ("echo ok", "sleep 30", "sleep 29 && date", "while read x; do echo x; done", None):
        assert not invoke(tmp_path, cmd)
    assert not invoke(tmp_path, "sleep 60 && ls", tool_name="Read")
    assert not invoke(tmp_path, "sleep 60 && ls", sid=None)
    assert not invoke(tmp_path, "tail -n 3 job.log", background=True)
    assert not invoke(tmp_path, "tail -n 3 job.log")


def test_concurrent(tmp_path):
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda _: invoke(tmp_path, "cat job.output"), range(4)))
    assert sum(map(bool, results)) == 3


def test_fail_open(tmp_path):
    shared = tmp_path / "shared"
    shared.mkdir()
    shared.chmod(0o755)
    assert not invoke(shared, "sleep 60 && date")
    link = tmp_path / "link"
    link.symlink_to(tmp_path)
    assert not invoke(link, "sleep 60 && date")
    hook = tmp_path / "hooks/wait-guard.sh"
    hook.parent.mkdir()
    shutil.copyfile(HOOK, hook)
    assert not invoke(tmp_path, "sleep 60 && date", hook=hook)
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    shutil.copyfile(CONFIG / "scripts/wait-guard.py", scripts / "wait-guard.py")
    assert not invoke(tmp_path, "sleep 60 && date", hook=hook)
