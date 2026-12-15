"""Count interactive compactions and suggest handoff on a restore or a landing."""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import sys
import time


def landed(event: dict) -> str | None:
    """Only a successful foreground Bash call can establish a landing."""
    data = event.get("tool_input")
    result = event.get("tool_response")
    if event.get("hook_event_name") != "PostToolUse" or event.get("tool_name") != "Bash":
        return None
    if not isinstance(data, dict) or data.get("run_in_background") or not isinstance(result, dict):
        return None
    if result.get("interrupted") or result.get("backgroundTaskId") or event.get("is_error"):
        return None
    if result.get("exitCode", result.get("exit_code", 0)) not in (0, "0"):
        return None
    cmd = data.get("command", "").strip()
    if not cmd or len(cmd) > 8192 or re.search(r"[\n;|`<>]", cmd):
        return None
    args = shlex.split(cmd)
    if args[:1] == ["cd"] and args[2:3] == ["&&"]:
        args = args[3:]
    if not args or any("&" in word for word in args):
        return None
    if Path(args[0]).name in ("python", "python3"):
        args = args[1:]
    if args and Path(args[0]).name == "land-pr.py" and "--dry-run" not in args:
        match = re.search(r"(?m)^land-pr: merged .*?: PR #([0-9]+) head ", result.get("stdout", ""))
        return match[1] if match else None
    if args[:3] != ["gh", "pr", "merge"] or len(args) < 4:
        return None
    if set(args) & {"--auto", "--disable-auto", "--help", "-h"} or any(a.startswith("--auto=") for a in args):
        return None
    output = (result.get("stdout", "") + result.get("stderr", "")).lower()
    if re.search(r"already merged|queued|merge queue|auto-merge|error:|failed", output):
        return None
    # Skip only switches that never consume a value. A numeric option
    # argument (such as a PR body) is not a pull request identifier.
    target = next((a for a in args[3:] if a not in {
        "--merge", "--squash", "--rebase", "--delete-branch", "-m", "-s", "-r", "-d",
    }), "")
    match = re.fullmatch(r"(?:https://github\.com/[^/]+/[^/]+/pull/)?([0-9]+)", target)
    return match[1] if match else None


def run(mode: str, root: Path, event: dict) -> None:
    sid = event.get("session_id")
    if not isinstance(sid, str) or not sid or event.get("agent_id") or event.get("agent_type"):
        return
    if "/subagents/" in (event.get("transcript_path") or ""):
        return
    pr = landed(event) if mode == "land" else None
    if mode == "land" and not pr:
        return
    if mode == "restore" and event.get("source") != "compact":
        return
    session = hashlib.sha256(sid.encode()).hexdigest()
    path = root / f"compactions-{session}.json"
    flags = os.O_RDWR | os.O_NOFOLLOW
    if mode == "count":
        flags |= os.O_CREAT
    with os.fdopen(os.open(path, flags, 0o600), "r+") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        state = json.loads(stream.read(4096) or "{}")
        count = state.get("count", 0)
        if mode == "count":
            state["count"] = count + 1
        elif mode == "restore" and count == 3 and not state.get("restored"):
            state["restored"] = True
        elif mode != "land" or count < 2:
            return
        if mode != "land":
            stream.seek(0)
            json.dump(state, stream)
            stream.truncate()
    if mode == "count":
        return
    line = f"This session has compacted {count} times"
    if pr:
        line += f" and just landed #{pr}"
    line += ". Run /handoff, then /clear or start a new session."
    if mode == "restore":
        print(line)
    else:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": line}}))
    # Link to a local transcript for the follow-up sample without retaining its contents.
    flags = os.O_APPEND | os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW
    with os.fdopen(os.open(root / "handoff-nudges.jsonl", flags, 0o600), "a") as log:
        log.write(json.dumps({"at": time.time(), "session": session, "count": count, "kind": mode}) + "\n")


if __name__ == "__main__":
    try:
        run(sys.argv[1], Path(sys.argv[2]), json.load(sys.stdin))
    except (OSError, ValueError, TypeError, AttributeError, RecursionError, IndexError):
        pass
