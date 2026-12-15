"""Known-answer main-thread records for session_metrics and poll_matcher."""
from __future__ import annotations

import datetime as dt
import json
import tempfile
from pathlib import Path
from typing import Any


def check_sessions() -> int:
    from session_metrics import bucket, scan
    from poll_matcher import match_poll

    def call(uid: str, cmd: str) -> dict:
        return {"type": "tool_use", "name": "Bash", "id": uid, "input": {"command": cmd}}

    start = dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc)
    usage = {"input_tokens": 1, "cache_read_input_tokens": 2, "cache_creation_input_tokens": 3}

    def turn(seconds: int, mid: str, blocks: list, **extra: Any) -> dict:
        return {"type": "assistant", "timestamp": (start + dt.timedelta(seconds=seconds)).isoformat(),
                "entrypoint": "cli", "message": {"id": mid, "usage": usage, "content": blocks}, **extra}

    compact = {"type": "system", "subtype": "compact_boundary", "uuid": "b", "timestamp": start.isoformat()}
    records = [
        turn(-1, "old", [call("old", "sleep 1")]),
        turn(0, "a", [call("1", "gh pr checks 7"), call("1", "gh pr checks 7")]),
        turn(1, "a", [call("2", "tail -n 2 a.log")]),
        turn(900, "b", [call("3", "gh pr view 7")]),
        turn(1801, "c", [call("4", "gh pr checks 7")]),
        turn(1802, "d", [call("5", "ls"), {"type": "tool_use", "name": "Skill", "id": "s",
                                          "input": {"skill": "clade:handoff"}}]),
        turn(1810, "side", [call("6", "sleep 2")], isSidechain=True),
        turn(3600, "end", [call("7", "sleep 2")]),
        compact, compact,
        {"timestamp": start.isoformat(), "type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": "1", "content": [{"type": "text", "text": "x"*1000}]},
            {"type": "tool_result", "tool_use_id": "1", "content": "duplicate"},
            {"type": "tool_result", "tool_use_id": "5", "content": "short"}]}},
        {"timestamp": start.isoformat(), "type": "user",
         "message": {"content": "<command-name>/pickup</command-name>"}},
    ]
    with tempfile.TemporaryDirectory() as tmp:
        a, b = Path(tmp) / "a.jsonl", Path(tmp) / "b.jsonl"
        a.write_text("".join(json.dumps(r) + "\n" for r in records))
        b.write_text(json.dumps(turn(910, "e", [call("8", "gh pr checks 7")], entrypoint="sdk-cli")) + "\n")
        report = scan([a, b], start, start + dt.timedelta(hours=1))
    groups = report["groups"]
    expected = {"sessions": 1, "compactions": 1, "bash_calls": 5, "polls": 4, "repeats": 1,
                "processed_tokens": 24, "poll_tokens": 18, "repeat_tokens": 6, "poll_token_share": .75,
                "first_reply_context_median": 6, "span_hours_median": 1802 / 3600,
                "commands": {"handoff (Skill call)": 1, "pickup (typed)": 1},
                "result_chars": {"Bash": 1005}, "bash_size": {"1-5k": 1, "<1k": 1},
                "bash_family_chars": {"ls": 5, "gh": 1000}}
    failures = [k for k, v in expected.items() if groups["interactive"][k] != v]
    if groups["headless"]["repeats"] or groups["headless"]["sessions"] != 1 or groups["all"]["polls"] != 5:
        failures.append("session split")
    if [bucket(n) for n in [0, 1, 2, 3, 5, 6, 10, 11]] != ["0", "1", "2", "3-5", "3-5", "6-10", "6-10", "11+"]:
        failures.append("buckets")
    for cmd, wanted in [
        ("cat job.output", ("background .output", "job.output")),
        ("tail -n 2 build.log", ("tail log", "build.log")),
        ("until test -e ok", ("until/while loop", "until test -e ok")),
        ("watch ls", ("watch", "watch ls")),
        ("sleep 5 && echo ok", ("sleep + other", "echo ok")),
        ("ls", None),
    ]:
        if match_poll(cmd) != wanted:
            failures.append(cmd)
    if failures:
        print("Session metrics failed", failures)
    return int(bool(failures))
