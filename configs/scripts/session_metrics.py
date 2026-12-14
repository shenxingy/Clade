"""Streaming main-session measurements shared by the census and the scorecard.

Count each tool call, result, compaction and assistant message once across
forks. Keep only counters, identifiers and the current file's repeat targets.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import statistics
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import transcripts as tr
from poll_matcher import match_poll, strip_cd

BUCKETS = ("0", "1", "2", "3-5", "6-10", "11+")
TOKEN_KEYS = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")


def bucket(n: int) -> str:
    return str(n) if n < 3 else "3-5" if n <= 5 else "6-10" if n <= 10 else "11+"


def family(cmd: str) -> str:
    c = re.sub(r"^((\w+=\S*\s+)+)", "", strip_cd(cmd))
    c = re.sub(r"^(timeout\s+\S+\s+|nice\s+|env\s+)", "", c)
    word = os.path.basename((c.split(maxsplit=1) or ["?"])[0])
    if word == "python" or word.startswith("python3."):
        return "python3"
    # Shell expressions and assignments may contain private data.
    return word if re.fullmatch(r"[\w.+-]{1,24}", word) else "(other)"


def text_len(content: object) -> int:
    if isinstance(content, str):
        return len(content)
    if not isinstance(content, list):
        return 0
    return sum(text_len(b.get("text") if b.get("type") == "text" else b.get("content"))
               for b in content if isinstance(b, dict))


def identifier(value: object) -> str:
    return value if isinstance(value, str) else ""


class Metrics:
    def __init__(self) -> None:
        self.seen: set[tuple[str, str]] = set()
        self.rows: list[dict[str, Any]] = []

    def once(self, category: str, value: object) -> bool:
        if not identifier(value):
            return True
        key = (category, str(value))
        if key in self.seen:
            return False
        self.seen.add(key)
        return True

    def session(self, name: str) -> Session:
        return Session(self, name)

    def summary(self) -> dict[str, Any]:
        return {k: summarize([r for r in self.rows if k == "all" or r["kind"] == k])
                for k in ("all", "interactive", "headless", "unknown")}


class Session:
    def __init__(self, metrics: Metrics, name: str):
        self.metrics = metrics
        self.name = name
        self.kind = ""
        self.start: dt.datetime | None = None
        self.end: dt.datetime | None = None
        self.active = False
        self.compactions = self.bash = 0
        self.first: int | None = None
        self.tokens: dict[str, int] = {}
        self.poll_turns: set[str] = set()
        self.repeat_turns: set[str] = set()
        self.last: dict[tuple[str, str], dt.datetime] = {}
        self.calls: dict[str, tuple[str, str]] = {}
        self.counts: dict[str, Counter[str]] = {k: Counter() for k in (
            "polls_by_kind", "repeats_by_kind", "commands", "result_chars", "bash_size",
            "bash_size_chars", "bash_family", "bash_family_chars")}

    def observe(self, record: dict, when: dt.datetime | None) -> None:
        if record.get("isSidechain"):
            return
        if not self.kind and record.get("entrypoint"):
            self.kind = "headless" if record["entrypoint"] == "sdk-cli" else "interactive"
        if when is None:  # Outside the window, only the session entrypoint matters.
            return
        self.start = min(self.start or when, when)
        self.end = max(self.end or when, when)
        role = record.get("type")
        if role == "system" and record.get("subtype") == "compact_boundary":
            if self.metrics.once("compact", record.get("uuid")):
                self.compactions += 1
        msg = record.get("message")
        if not isinstance(msg, dict):
            return
        content = msg.get("content")
        if role == "user" and isinstance(content, str):
            for name in ("handoff", "pickup"):
                if f"<command-name>/{name}</command-name>" in content and self.metrics.once(name, record.get("uuid")):
                    self.counts["commands"][name + " (typed)"] += 1
        if not isinstance(content, list):
            return
        mid = identifier(msg.get("id"))
        if role == "assistant":
            self.active = True
            usage = msg.get("usage")
            if isinstance(usage, dict):
                tokens = sum(v for k in TOKEN_KEYS if type(v := usage.get(k)) is int and v >= 0)
                if self.first is None:
                    self.first = tokens
                if mid and self.metrics.once("message", mid):
                    self.tokens[mid] = tokens
        for block in content:
            if not isinstance(block, dict):
                continue
            if role == "assistant" and block.get("type") == "tool_use":
                self.call(block, mid, when)
            if role == "user" and block.get("type") == "tool_result":
                self.result(block)

    def call(self, block: dict, mid: str, when: dt.datetime) -> None:
        uid = identifier(block.get("id"))
        name = identifier(block.get("name")) or "?"
        payload = block.get("input")
        payload = payload if isinstance(payload, dict) else {}
        cmd = identifier(payload.get("command"))
        if uid:
            self.calls[uid] = (name, family(cmd) if name == "Bash" else "")
        if not self.metrics.once("call", uid):
            return
        if name == "Skill":
            skill = identifier(payload.get("skill")).split(":")[-1]
            if skill in ("handoff", "pickup"):
                self.counts["commands"][skill + " (Skill call)"] += 1
        if name != "Bash":
            return
        self.bash += 1
        key = match_poll(cmd)
        if key is None:
            return
        self.counts["polls_by_kind"][key[0]] += 1
        self.poll_turns.add(mid)
        previous = self.last.get(key)
        if previous and 0 <= (when - previous).total_seconds() <= 900:
            self.counts["repeats_by_kind"][key[0]] += 1
            self.repeat_turns.add(mid)
        self.last[key] = when

    def result(self, block: dict) -> None:
        uid = identifier(block.get("tool_use_id"))
        if not self.metrics.once("result", uid):
            return
        name, command = self.calls.get(uid, ("(unmatched)", ""))
        n = text_len(block.get("content"))
        self.counts["result_chars"]["mcp__*" if name.startswith("mcp__") else name] += n
        if name == "Bash":
            size = "<1k" if n < 1000 else "1-5k" if n < 5000 else "5-20k" if n < 20000 else ">=20k"
            self.counts["bash_size"][size] += 1
            self.counts["bash_size_chars"][size] += n
            self.counts["bash_family"][command] += 1
            self.counts["bash_family_chars"][command] += n

    def finish(self) -> None:
        if not self.active or self.start is None or self.end is None:
            return
        self.metrics.rows.append({
            "session": self.name, "kind": self.kind or "unknown", "compactions": self.compactions,
            "span_hours": (self.end - self.start).total_seconds() / 3600, "first_reply_context": self.first,
            "bash_calls": self.bash, "processed_tokens": sum(self.tokens.values()),
            "poll_tokens": sum(self.tokens.get(m, 0) for m in self.poll_turns),
            "repeat_tokens": sum(self.tokens.get(m, 0) for m in self.repeat_turns), **self.counts})


def summarize(rows: list[dict]) -> dict[str, Any]:
    out: dict[str, Any] = {"sessions": len(rows), "compaction_buckets": dict.fromkeys(BUCKETS, 0)}
    for r in rows:
        out["compaction_buckets"][bucket(r["compactions"])] += 1
    for field in ("compactions", "bash_calls", "processed_tokens", "poll_tokens", "repeat_tokens"):
        out[field] = sum(r[field] for r in rows)
    for field in ("first_reply_context", "span_hours"):
        values = [r[field] for r in rows if r[field] is not None]
        out[field + "_median"] = statistics.median(values) if values else None
    for field in ("polls_by_kind", "repeats_by_kind", "commands", "result_chars", "bash_size",
                  "bash_size_chars", "bash_family", "bash_family_chars"):
        counts: Counter[str] = Counter()
        for row in rows:
            counts.update(row[field])
        out[field] = dict(counts.most_common())
    out["polls"] = sum(out["polls_by_kind"].values())
    out["repeats"] = sum(out["repeats_by_kind"].values())
    for key, num, denom in (("poll_share", out["polls"], out["bash_calls"]),
                            ("poll_token_share", out["poll_tokens"], out["processed_tokens"]),
                            ("bash_text_share", out["result_chars"].get("Bash", 0), sum(out["result_chars"].values()))):
        out[key] = num / denom if denom else None
    return out


def scan(paths: list[Path], start: dt.datetime | None, end: dt.datetime) -> dict:
    metrics = Metrics()
    tally: dict[str, int] = {}
    for path in paths:
        session = metrics.session(path.stem)
        try:
            for record in tr.iter_records(path, tally):
                try:
                    at = dt.datetime.fromisoformat(identifier(record.get("timestamp")).replace("Z", "+00:00"))
                except ValueError:
                    session.observe(record, None)
                    continue
                if at.tzinfo is None:
                    at = at.replace(tzinfo=dt.timezone.utc)
                session.observe(record, at if (start is None or at >= start) and at < end else None)
        except OSError:
            tally["unreadable"] = tally.get("unreadable", 0) + 1
            continue
        session.finish()
    return {"read": tally, "groups": metrics.summary(), "measured": bool(metrics.rows),
            "start": start.isoformat() if start else None, "end": end.isoformat()}


def print_polls(report: dict, as_json: bool) -> int:
    if as_json:
        print(json.dumps(report, indent=2))
    elif not report["measured"]:
        print("No main sessions measured in this window.")
    else:
        for kind, row in report["groups"].items():
            if not row["sessions"]:
                continue
            share = row["poll_token_share"]
            percent = f"{share:.1%}" if share is not None else "unmeasured"
            print(f"{kind}: {row['polls']}/{row['bash_calls']} Bash calls, {row['repeats']} repeats, "
                  f"{row['poll_tokens']} poll-turn tokens ({percent})")
            for cat, n in row["polls_by_kind"].items():
                print(f"  {cat}: {n}, repeats {row['repeats_by_kind'].get(cat, 0)}")
    return 0 if report["measured"] else 1


def self_test_metrics() -> int:
    from metrics_fixtures import check_sessions
    return check_sessions()


if __name__ == "__main__":
    sys.exit(self_test_metrics())
