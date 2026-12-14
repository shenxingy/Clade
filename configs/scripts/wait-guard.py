"""Warn on costly waits. Only digests, timestamps and warning categories reach disk."""
from __future__ import annotations

import fcntl
import json
import os
import re
import stat
import sys
import time

from poll_matcher import match_poll, strip_cd

ADVICE = {
    "background .output": "Wait for the task's completion notice, then read its output once.",
    "tail log": "Use Monitor with tail -F <log> | grep --line-buffered '<pattern>' to wake on a match.",
    "gh status": "Use ci-local.py and land-pr.py where mainline-ci tests main. For hosted-only gates, check once at the typical duration.",
    "foreground": "Use Monitor with the completion condition or run_in_background and wait for the notice.",
}


def runtime() -> str:
    """Follow hooks/lib/runtime-dir.sh without forking mkdir and stat on every Bash call."""
    root = os.environ.get("CLADE_RUNTIME_DIR")
    if not root:
        xdg = os.environ.get("XDG_RUNTIME_DIR")
        if xdg and os.path.isdir(xdg) and os.access(xdg, os.W_OK):
            root = os.path.join(xdg, "clade")
        else:
            root = os.path.join(os.environ.get("TMPDIR") or "/tmp", f"clade-{os.geteuid()}")
    if not os.path.isabs(root):
        raise ValueError("relative scratch directory")
    os.makedirs(root, mode=0o700, exist_ok=True)
    info = os.lstat(root)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise ValueError("unsafe scratch directory")
    return root


def digest(value: str) -> str:
    import hashlib
    return hashlib.sha256(value.encode()).hexdigest()


def remember(root: str, session: str, kind: str, target: str) -> bool:
    # The runtime root is private. Lock a stable inode across concurrent calls.
    # No waits on stale locks and no command text, paths or session IDs in logs.
    path = os.path.join(root, "wait-" + digest(session) + ".json")
    key = digest(kind + "\0" + target)
    with os.fdopen(os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600), "r+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        now = time.time()
        try:
            seen = json.loads(f.read(65536) or "{}")
        except ValueError:
            seen = {}
        seen = {k: t for k, t in seen.items() if 0 <= now - t <= 900}
        repeat = key in seen
        seen.pop(key, None)
        seen[key] = now
        f.seek(0)
        json.dump(dict(list(seen.items())[-512:]), f)
        f.truncate()
    return repeat


def advise(event: dict) -> None:
    data = event.get("tool_input")
    sid = event.get("session_id")
    if event.get("tool_name") != "Bash" or not isinstance(data, dict):
        return
    if event.get("agent_id") or "/subagents/" in (event.get("transcript_path") or ""):
        return
    if data.get("run_in_background") or not isinstance(sid, str) or not sid:
        return
    cmd = data.get("command")
    if not isinstance(cmd, str) or not cmd or len(cmd) > 65536:
        return
    poll = match_poll(cmd)
    if poll is None:
        return
    root = runtime()
    kind, target = poll
    c = strip_cd(cmd)
    delay = re.match(r"sleep\s+(\d+(?:\.\d+)?)s?\s*(?:&&|;|\n)\s*\S", c)
    if kind == "until/while loop" or (delay and float(delay[1]) >= 30):
        kind = "foreground"
    elif kind in ADVICE:
        # A PR and a workflow run with the same number are unrelated.
        if kind == "gh status":
            operation = re.match(r"gh\s+(pr\s+checks|run\s+view)\b", c)
            if not operation:
                return
            target = operation[1] + ":" + target
        if not remember(root, sid, kind, target):
            return
    else:
        return
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": ADVICE[kind]}}))
    # For the seven-day review, match a timestamp and session digest to a
    # locally held transcript. Never persist the command or target.
    log = os.path.join(root, "wait-warnings.jsonl")
    with os.fdopen(os.open(log, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600), "a") as f:
        f.write(json.dumps({"at": time.time(), "session": digest(sid), "kind": kind}) + "\n")


if __name__ == "__main__":
    try:
        advise(json.load(sys.stdin))
    except (OSError, ValueError, TypeError, AttributeError, RecursionError, IndexError):
        pass
