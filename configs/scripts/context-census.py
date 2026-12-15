#!/usr/bin/env python3
"""context-census.py — what the context-window trial measures, read from Claude Code's transcripts.

Report-only. It changes nothing and decides nothing: it counts.

Why this exists
---------------
``./install.sh --context-policy`` makes Claude Code compact a 1M-context
session at about 317K tokens instead of 967K (docs/configuration.md, "Context
window policy"). Whether that costs quality is open, and the trial that
settles it (TODO.md, "2026-11-05 context policy follow-ups") needs the same
numbers read the same way before and after the policy reached a session. Until
this script those numbers were a one-off replay; nothing re-derived them.

What it reports, over ``--since`` days (default 30)
---------------------------------------------------
``agent_types``  Subagent transcripts by ``agentType`` (from the
                 ``agent-<id>.meta.json`` beside each), split into Workflow
                 agents and plain Agent/Task subagents. A transcript with no
                 meta file is ``(no meta)``; one whose meta will not parse is
                 ``(unreadable meta)``. Never silently dropped. Only a transcript
                 with a record inside the window counts; one picked by mtime
                 with none is tallied ``agent_outside_window``.
``compactions``  ``system``/``compact_boundary`` records, per scope (main
                 thread, subagents) and ``trigger`` (``auto``, ``manual``),
                 with ``compactMetadata.preTokens`` and ``postTokens``. preTokens
                 near 967K is the default window; near 317K is the policy's.
``volume``       Per main session: API calls and input volume, the sum over its
                 calls of input + cache-creation + cache-read tokens (proxy 7's
                 "main input volume per session").
``proxy8``       The trial's exploratory proxy 8 (context inertia), per API
                 call, binned by that call's context tokens: thinking tokens
                 (``usage.output_tokens_details.thinking_tokens``) and edit size
                 (characters written by Edit, MultiEdit, Write and NotebookEdit
                 calls the response made). It is NOT a rollback threshold.

Definitions, so two runs agree
------------------------------
- An API call is one assistant response: the records sharing ``message.id``
  (Claude Code writes one record per content block, each with the same
  ``usage``). It is counted once, across every file: a forked or copied session
  repeats ids, and so does a compaction (``uuid``) and a tool call (``id``).
- A call's context tokens are ``input_tokens + cache_creation_input_tokens +
  cache_read_input_tokens`` of its ``usage``. A call without ``usage`` is
  tallied ``no_usage`` and skipped; one without ``output_tokens_details`` counts
  for volume and edits but not for thinking (``no_thinking_field``).
- The window is by RECORD timestamp, ``[now - since, now)``. Files are first
  picked by mtime, so a session that began before the window contributes only
  its records inside it. An undated record is tallied ``undated`` and skipped.
- ``--split-at ISO`` divides everything into ``before`` and ``after`` by the
  START of the session (its main transcript's earliest timestamp, in or out of
  the window), because Claude Code reads the window once, when a session starts.
  A subagent takes its lead session's start: subagents inherit the lead's
  window. A subagent whose lead transcript was not read takes its own start and
  is tallied ``lead_unseen``.
- Thinking tokens are the API's own count. Transcripts keep thinking TEXT empty
  (redacted) on most records, so the text is never read.

What it cannot see
------------------
Quality. A smaller edit or less thinking at high context is a description, not
a defect; Breunig's *Context Inertia* (2026-10-14) is why proxy 8 is watched,
and its evidence is secondhand. Proxies 1-6 of the trial need hand labels or a
paired run; this script does not pretend to compute them.

Usage
-----
    python3 configs/scripts/context-census.py                 # 30 days, every profile
    python3 configs/scripts/context-census.py --split-at 2026-11-05T21:56:10Z
    python3 configs/scripts/context-census.py --json
    python3 configs/scripts/context-census.py --snapshot      # write the JSON beside the config dir
    python3 configs/scripts/context-census.py --self-test

``--snapshot`` writes ``<config dir>/context-census/census-<UTC date>-<N>d.json``
(``$CLAUDE_CONFIG_DIR`` or ``~/.claude``) and refuses to overwrite one: a
baseline is evidence, and evidence is not rewritten. It never writes into a
repository. Stdlib only.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime
import io
import json
import os
import statistics
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))
import transcripts as tr  # noqa: E402
from session_metrics import Metrics, self_test_metrics  # noqa: E402

CAVEAT = ("Report-only. Proxy 8 is exploratory and never a rollback threshold; a smaller edit or less "
          "thinking at high context describes behaviour, it does not show a defect.")

# Context-token bin edges. 317K is where the policy compacts, 967K where the default does.
BIN_EDGES = (0, 50_000, 100_000, 200_000, 317_000, 600_000, 967_000)
EDIT_TOOLS = ("Edit", "MultiEdit", "Write", "NotebookEdit")


def bin_label(tokens: int) -> str:
    label = f"<{BIN_EDGES[1] // 1000}K"
    for low, high in zip(BIN_EDGES[1:], BIN_EDGES[2:] + (None,)):
        if tokens >= low:
            label = f"{low // 1000}K-{high // 1000}K" if high else f">={low // 1000}K"
    return label


BIN_LABELS = [bin_label(edge) for edge in BIN_EDGES]


def _when(stamp: object) -> datetime.datetime | None:
    if not isinstance(stamp, str) or not stamp:
        return None
    try:
        when = datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=datetime.timezone.utc)


def _int(value: object) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0


def edit_chars(name: str, tool_input: object) -> int | None:
    """Characters a file-writing call writes, or None for any other tool."""

    if name not in EDIT_TOOLS or not isinstance(tool_input, dict):
        return None
    if name == "Write":
        return len(str(tool_input.get("content") or ""))
    if name == "NotebookEdit":
        return len(str(tool_input.get("new_source") or ""))
    if name == "MultiEdit":
        edits = tool_input.get("edits")
        return sum(len(str(e.get("new_string") or "")) for e in edits if isinstance(e, dict)) \
            if isinstance(edits, list) else 0
    return len(str(tool_input.get("new_string") or ""))


# ─── Scan ───────────────────────────────────────────────────────────────────


class Census:
    """Everything read, deduplicated across files, before it is summarised."""

    def __init__(self, start: datetime.datetime, end: datetime.datetime,
                 split_at: datetime.datetime | None) -> None:
        self.start, self.end, self.split_at = start, end, split_at
        self.tally: dict[str, int] = {}
        self.seen: set[str] = set()
        self.session_start: dict[str, datetime.datetime] = {}
        self.calls: list[dict[str, Any]] = []        # one per API call in the window
        self.compactions: list[dict[str, Any]] = []
        self.agents: list[dict[str, Any]] = []       # one per subagent transcript read
        self.unreadable: list[str] = []
        self.main_sessions = Metrics()

    def bump(self, key: str, by: int = 1) -> None:
        self.tally[key] = self.tally.get(key, 0) + by

    def _once(self, key: str | None) -> bool:
        if key is None:
            return True
        if key in self.seen:
            self.bump("duplicates")
            return False
        self.seen.add(key)
        return True

    def group(self, session_start: datetime.datetime | None) -> str:
        if self.split_at is None:
            return "all"
        if session_start is None:
            return "undated"
        return "after" if session_start >= self.split_at else "before"

    def read(self, path: Path) -> None:
        """One transcript, streamed. Its group is known only once its earliest timestamp is, so the
        calls and compactions it holds are grouped after the last record, not held as records."""

        scope = "subagents" if tr.is_subagent_transcript(path) else "main"
        session = tr.session_id(path)
        metrics = self.main_sessions.session(session) if scope == "main" else None
        own_start: datetime.datetime | None = None
        active = False                              # any dated record inside the window
        calls: dict[str, dict[str, Any] | None] = {}
        compactions: list[dict[str, Any]] = []
        try:
            for record in tr.iter_records(path, self.tally):
                when = _when(record.get("timestamp"))
                if metrics is not None:
                    metrics.observe(record, when if when and self.start <= when < self.end else None)
                if when is not None and (own_start is None or when < own_start):
                    own_start = when
                if when is not None and self.start <= when < self.end:
                    active = True
                kind = record.get("type")
                if kind not in ("assistant", "system"):
                    continue
                if kind == "system" and record.get("subtype") != "compact_boundary":
                    continue
                if when is None:
                    self.bump("undated")
                    continue
                if not self.start <= when < self.end:
                    self.bump("outside_window")
                    continue
                if kind == "system":
                    meta: dict[str, Any] = record["compactMetadata"] if isinstance(record.get("compactMetadata"), dict) else {}
                    if self._once(f"compact:{record['uuid']}" if isinstance(record.get("uuid"), str) else None):
                        compactions.append({
                            "scope": scope, "session": session, "trigger": str(meta.get("trigger") or "unknown"),
                            "pre": _int(meta.get("preTokens")), "post": _int(meta.get("postTokens"))})
                    continue
                self._assistant(record, calls, scope, session)
        except OSError as exc:
            self.unreadable.append(f"{path}: {exc.strerror or exc}")
            return
        if metrics is not None:
            metrics.finish()
        if scope == "main":
            if own_start is not None:
                known = self.session_start.get(session)
                self.session_start[session] = min(known, own_start) if known else own_start
            begun = self.session_start.get(session)
        else:
            if not active:                          # picked by mtime, but nothing it holds is in the window
                self.bump("agent_outside_window")
                return
            begun = self.session_start.get(session)
            if begun is None:
                self.bump("lead_unseen")
                begun = own_start
            self.agents.append({"type": _agent_type(path), "kind": _agent_kind(path), "group": self.group(begun)})
        group = self.group(begun)
        for item in compactions + [call for call in calls.values() if call is not None]:
            item["group"] = group
        self.compactions.extend(compactions)
        self.calls.extend(call for call in calls.values() if call is not None)

    def _assistant(self, record: dict[str, Any], calls: dict[str, dict[str, Any] | None], scope: str,
                   session: str) -> None:
        message: dict[str, Any] = record["message"] if isinstance(record.get("message"), dict) else {}
        msg_id = message.get("id") if isinstance(message.get("id"), str) else None
        key = msg_id or (record.get("uuid") if isinstance(record.get("uuid"), str) else None)
        if key in calls and calls[key] is None:     # a call another file already holds
            return
        call = calls.get(key) if key else None
        if call is None:
            usage = message.get("usage")
            if not isinstance(usage, dict):
                self.bump("no_usage")
                return
            if msg_id and not self._once(f"call:{msg_id}"):   # _once(None) is always True
                calls[msg_id] = None
                return
            details = usage.get("output_tokens_details")
            thinking = details.get("thinking_tokens") if isinstance(details, dict) else None
            if not isinstance(thinking, int):
                self.bump("no_thinking_field")
            call = {"scope": scope, "session": session,
                    "context": sum(_int(usage.get(k)) for k in ("input_tokens", "cache_creation_input_tokens",
                                                                 "cache_read_input_tokens")),
                    "thinking": thinking if isinstance(thinking, int) else None, "edits": []}
            calls[key or f"anon:{len(calls)}"] = call
        for block in message.get("content") or []:
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            chars = edit_chars(str(block.get("name")), block.get("input"))
            if chars is not None and self._once(f"tool:{block['id']}" if isinstance(block.get("id"), str) else None):
                call["edits"].append(chars)


def _agent_kind(path: Path) -> str:
    """``workflow`` for a transcript under ``subagents/workflows/``, judged below the last ``subagents``
    component only, so a root that itself sits under a directory named ``workflows`` changes nothing."""

    parts = path.parts[:-1]
    below = parts[len(parts) - parts[::-1].index("subagents"):] if "subagents" in parts else ()
    return "workflow" if "workflows" in below else "agent"


def _agent_type(path: Path) -> str:
    meta = path.with_name(path.name[:-len(".jsonl")] + ".meta.json")
    if not meta.exists():
        return "(no meta)"
    try:
        value = json.loads(meta.read_text(encoding="utf-8")).get("agentType")
    except (OSError, ValueError, AttributeError):
        return "(unreadable meta)"
    return value if isinstance(value, str) and value else "(no agentType)"


# ─── Summary ────────────────────────────────────────────────────────────────


def _dist(values: list[int]) -> dict[str, Any]:
    if not values:
        return {"n": 0}
    ordered = sorted(values)
    return {"n": len(ordered), "median": statistics.median(ordered),
            "p90": ordered[min(len(ordered) - 1, int(0.9 * len(ordered)))],
            "mean": round(statistics.fmean(ordered), 1), "min": ordered[0], "max": ordered[-1]}


def summarise(census: Census, groups: list[str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for group in groups:
        calls = [c for c in census.calls if c["group"] == group]
        comps = [c for c in census.compactions if c["group"] == group]
        agents = [a for a in census.agents if a["group"] == group]
        mix: dict[str, dict[str, int]] = {}
        for agent in agents:
            row = mix.setdefault(agent["type"], {"workflow": 0, "agent": 0})
            row[agent["kind"]] += 1
        compactions: dict[str, Any] = {}
        for scope in ("main", "subagents"):
            mine = [c for c in comps if c["scope"] == scope]
            compactions[scope] = {
                "count": len(mine), "sessions": len({c["session"] for c in mine}),
                "by_trigger": {t: sum(1 for c in mine if c["trigger"] == t) for t in sorted({c["trigger"] for c in mine})},
                "pre_tokens": _dist([c["pre"] for c in mine]), "post_tokens": _dist([c["post"] for c in mine])}
        per_session: dict[str, list[int]] = {}
        for call in calls:
            if call["scope"] == "main":
                per_session.setdefault(call["session"], []).append(call["context"])
        binned: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for call in calls:
            binned.setdefault((call["scope"], bin_label(call["context"])), []).append(call)
        proxy8: dict[str, dict[str, Any]] = {}
        for scope in ("main", "subagents"):
            rows = {}
            for label in BIN_LABELS:
                inbin = binned.get((scope, label))
                if not inbin:
                    continue
                thinking = [c["thinking"] for c in inbin if c["thinking"] is not None]
                edits = [e for c in inbin for e in c["edits"]]
                rows[label] = {"calls": len(inbin), "thinking": _dist(thinking),
                               "with_thinking": sum(1 for t in thinking if t > 0),
                               "edit_calls": len(edits),
                               "edits_per_100_calls": round(100 * len(edits) / len(inbin), 2),
                               "edit_chars": _dist(edits)}
            proxy8[scope] = rows
        out[group] = {
            "calls": {"main": sum(1 for c in calls if c["scope"] == "main"),
                      "subagents": sum(1 for c in calls if c["scope"] == "subagents")},
            "agent_types": dict(sorted(mix.items(), key=lambda kv: (-sum(kv[1].values()), kv[0]))),
            "subagent_transcripts": len(agents),
            "compactions": compactions,
            "volume": {"main_sessions": len(per_session),
                       "input_tokens_per_session": _dist([sum(v) for v in per_session.values()]),
                       "calls_per_session": _dist([len(v) for v in per_session.values()]),
                       "input_tokens_total": sum(sum(v) for v in per_session.values())},
            "proxy8": proxy8}
    return out


def _fmt(value: Any) -> str:
    if isinstance(value, float) and not value.is_integer():
        return f"{value:,.1f}"
    return f"{int(value):,}" if isinstance(value, (int, float)) else str(value)


def _d(dist: dict[str, Any]) -> str:
    if not dist.get("n"):
        return "n=0"
    return f"n={dist['n']} median {_fmt(dist['median'])} p90 {_fmt(dist['p90'])} mean {_fmt(dist['mean'])}"


def print_report(report: dict[str, Any]) -> None:
    w, r = report["window"], report["read"]
    print(f"context-census: {w['start'][:19]} -> {w['end'][:19]} UTC ({_fmt(w['days'])} days), {report['scope']}")
    print(f"read {r['transcripts']} transcripts ({r['main']} main, {r['subagents']} subagent), "
          f"{len(r['unreadable'])} unreadable; skipped: " + ", ".join(
              f"{r[k]} {k}" for k in ("undated", "outside_window", "duplicates", "no_usage", "no_thinking_field",
                                      "lead_unseen", "agent_outside_window", "malformed", "truncated")))
    if report["split_at"]:
        print(f"split by session start at {report['split_at']}")
    for group, g in report["groups"].items():
        print(f"\n== {group}: {g['calls']['main']} main calls, {g['calls']['subagents']} subagent calls")
        for scope, c in g["compactions"].items():
            print(f"  compactions {scope}: {c['count']} in {c['sessions']} sessions {c['by_trigger']}; "
                  f"preTokens {_d(c['pre_tokens'])}")
        v = g["volume"]
        print(f"  main sessions: {v['main_sessions']}; input tokens per session {_d(v['input_tokens_per_session'])}")
        print(f"  agent types ({g['subagent_transcripts']} subagent transcripts):")
        for name, kinds in g["agent_types"].items():
            print(f"    {name:<28} workflow {kinds['workflow']:>6}  agent {kinds['agent']:>6}")
        for scope, rows in g["proxy8"].items():
            if rows:
                print(f"  proxy 8, {scope} (exploratory):  bin | calls | thinking median/mean | edits/100 calls | "
                      "edit chars median")
            for label, row in rows.items():
                t = row["thinking"]
                print(f"    {label:>10} | {row['calls']:>7} | "
                      f"{_fmt(t.get('median', 0)) if t['n'] else '-'}/{_fmt(t.get('mean', 0)) if t['n'] else '-'}"
                      f" | {row['edits_per_100_calls']} | "
                      f"{_fmt(row['edit_chars']['median']) if row['edit_chars']['n'] else '-'}")
    print(f"\n{CAVEAT}")


def _unmeasured(reason: str, as_json: bool) -> int:
    if as_json:
        json.dump({"measured": False, "reason": reason, "caveat": CAVEAT}, sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        print(f"context-census: NOT MEASURED — {reason}")
    return 1


def write_snapshot(report: dict[str, Any], days: float) -> Path:
    """The report as JSON under the config dir, never over an existing file."""

    folder = tr.config_dir() / "context-census"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"census-{report['window']['end'][:10]}-{days:g}d.json"
    with open(path, "x", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
        handle.write("\n")
    return path


# ─── Entry point ────────────────────────────────────────────────────────────


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Agent types, compactions, main-session volume and proxy 8 from Claude Code transcripts, "
                    "for the context-window trial. Report-only.", epilog=CAVEAT)
    parser.add_argument("--since", type=float, default=30.0, metavar="DAYS", help="Window in days (default 30).")
    parser.add_argument("--split-at", metavar="ISO",
                        help="Report sessions started before and after this instant apart (the policy's enable).")
    parser.add_argument("--main-only", action="store_true", help="Skip subagent transcripts (faster).")
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of a report.")
    parser.add_argument("--snapshot", action="store_true",
                        help="Also write the JSON to <config dir>/context-census/, refusing to overwrite.")
    parser.add_argument("--root", action="append", metavar="DIR",
                        help="A projects/ directory to read (repeatable). Default: every Claude Code profile's.")
    parser.add_argument("--now", metavar="ISO", help="The report's clock (tests). Default: the current time.")
    parser.add_argument("--self-test", action="store_true", help="Ask every count whether it can still go red.")
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test(main) or self_test_metrics()
    if args.since <= 0:
        parser.error("--since must be a positive number of days")
    real_now = datetime.datetime.now(datetime.timezone.utc)
    now = _when(args.now) if args.now else real_now
    if now is None:
        parser.error(f"--now {args.now!r} is not an ISO timestamp")
    split_at = _when(args.split_at) if args.split_at else None
    if args.split_at and split_at is None:
        parser.error(f"--split-at {args.split_at!r} is not an ISO timestamp")
    start = now - datetime.timedelta(days=args.since)

    roots = [Path(r).expanduser() for r in args.root] if args.root else tr.default_roots()
    # Files are picked by mtime against the real clock; a --now in the past widens that, never narrows it.
    file_days = args.since + max(0.0, (real_now - now).total_seconds() / 86400)
    main_paths = tr.find_transcripts(roots, file_days)
    sub_paths = [] if args.main_only else tr.find_subagent_transcripts(roots, file_days)
    if not main_paths and not sub_paths:
        return _unmeasured(f"no transcripts modified in the last {file_days:g} days under "
                           + ", ".join(str(r) for r in roots), args.json)
    census = Census(start, now, split_at)
    for path in main_paths + sub_paths:     # main first: a subagent takes its lead's start
        census.read(path)
    if census.unreadable and len(census.unreadable) == len(main_paths) + len(sub_paths):
        return _unmeasured(f"none of the {len(census.unreadable)} transcripts could be read; the first: "
                           f"{census.unreadable[0]}", args.json)
    groups = ["before", "after"] if split_at else ["all"]
    read = {k: census.tally.get(k, 0) for k in ("records", "malformed", "truncated", "undated", "outside_window",
                                                  "duplicates", "no_usage", "no_thinking_field", "lead_unseen",
                                                  "agent_outside_window")}
    report: dict[str, Any] = {
        "measured": True, "caveat": CAVEAT,
        "window": {"start": start.isoformat(), "end": now.isoformat(), "days": args.since},
        "scope": "main thread only" if args.main_only else "main thread and subagents",
        "split_at": split_at.isoformat() if split_at else None,
        "bins": BIN_LABELS,
        "read": {"transcripts": len(main_paths) + len(sub_paths) - len(census.unreadable),
                 "main": len(main_paths), "subagents": len(sub_paths), "unreadable": census.unreadable, **read},
        "session_summary": census.main_sessions.summary(), "sessions": census.main_sessions.rows,
        "groups": summarise(census, groups)}
    if args.snapshot:
        try:
            where = write_snapshot(report, args.since)
        except FileExistsError as exc:
            print(f"context-census: a snapshot already exists, not overwritten: {exc.filename}", file=sys.stderr)
            return 1
        print(f"context-census: snapshot written to {where}", file=sys.stderr)
    if args.json:
        json.dump(report, sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        print_report(report)
        for kind, data in report["session_summary"].items():
            if data["sessions"]:
                print(f"{kind}: {data['sessions']} main sessions, {data['compactions']} compactions, "
                      f"buckets {data['compaction_buckets']}, first reply median {data['first_reply_context_median']}, "
                      f"median hours {data['span_hours_median']}, Bash text share {data['bash_text_share']}")
        print("See --json for per-session results, handoffs and Bash output by size and command.")
    return 0


# ─── Self-test ──────────────────────────────────────────────────────────────
# Through main(), on synthetic transcripts under a temporary --root with --now
# pinned. Every count has a control that must fire; the mutations that remove
# each guard are in orchestrator/tests/can_fire/context_census.py.

_NOW = "2026-11-20T00:00:00Z"
_SPLIT = "2026-11-05T21:56:10Z"


def _call(msg_id: str, when: str, context: int, thinking: int | None, blocks: list[dict[str, Any]] | None = None,
          usage: bool = True) -> list[dict[str, Any]]:
    """One API response as Claude Code writes it: one record per content block, each with the same usage."""

    u: dict[str, Any] = {"input_tokens": 10, "cache_creation_input_tokens": 90,
                         "cache_read_input_tokens": context - 100, "output_tokens": 50}
    if thinking is not None:
        u["output_tokens_details"] = {"thinking_tokens": thinking}
    out: list[dict[str, Any]] = []
    for block in [{"type": "thinking", "thinking": "", "signature": "s"}] + (blocks or []):
        message: dict[str, Any] = {"id": msg_id, "role": "assistant", "content": [block]}
        if usage:
            message["usage"] = u
        out.append({"type": "assistant", "timestamp": when, "uuid": f"{msg_id}-{len(out)}", "message": message})
    return out


def _compact(uuid: str, when: str, pre: int, post: int, trigger: str = "auto") -> dict[str, Any]:
    return {"type": "system", "subtype": "compact_boundary", "uuid": uuid, "timestamp": when,
            "compactMetadata": {"trigger": trigger, "preTokens": pre, "postTokens": post}}


def _edit(tool_id: str, new: str) -> dict[str, Any]:
    return {"type": "tool_use", "id": tool_id, "name": "Edit",
            "input": {"file_path": "/x", "old_string": "zz", "new_string": new}}


def _write(path: Path, records: list[dict[str, Any]], meta: dict[str, Any] | str | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    if meta is not None:
        text = meta if isinstance(meta, str) else json.dumps(meta)
        path.with_name(path.name[:-len(".jsonl")] + ".meta.json").write_text(text, encoding="utf-8")


def _build_fixture(root: Path) -> None:
    proj = root / "-proj"
    # A: started before the split, compacts near the default window.
    a = [{"type": "user", "timestamp": "2026-10-01T00:00:00Z", "message": {"content": "old start"}}]
    a += _call("ma1", "2026-10-02T00:00:00Z", 900_000, 7)            # before the window: not counted
    a += _call("ma2", "2026-11-01T00:00:00Z", 40_000, 100, [_edit("ta1", "x" * 30)])
    a += _call("ma3", "2026-11-01T00:01:00Z", 700_000, 20, [_edit("ta2", "y" * 4),
                                                              {"type": "tool_use", "id": "ta3", "name": "Bash",
                                                               "input": {"command": "ls"}}])
    a.append(_compact("ca1", "2026-11-01T00:02:00Z", 967_000, 40_000))
    a += _call("ma4", "2026-11-01T00:03:00Z", 60_000, None)          # no thinking field
    a += _call("ma5", "2026-11-01T00:04:00Z", 60_000, 5, usage=False)  # no usage
    a.append({"type": "assistant", "message": {"id": "ma6", "content": [], "usage": {"input_tokens": 1}}})  # undated
    _write(proj / "sa.jsonl", a)
    # B: started after the split, compacts near the policy's window; its fork repeats a call and the compaction.
    b = _call("mb1", "2026-11-10T00:00:00Z", 300_000, 400, [
        {"type": "tool_use", "id": "tb1", "name": "Write", "input": {"file_path": "/y", "content": "z" * 1000}}])
    b.append(_compact("cb1", "2026-11-10T00:01:00Z", 317_000, 30_000))
    b += _call("mb2", "2026-11-10T00:02:00Z", 120_000, 0, [
        {"type": "tool_use", "id": "tb2", "name": "MultiEdit",
         "input": {"file_path": "/z", "edits": [{"new_string": "ab"}, {"new_string": "cde"}]}}])
    _write(proj / "sb.jsonl", b)
    _write(proj / "sb-fork.jsonl", b[:2] + [_compact("cb1", "2026-11-10T00:01:00Z", 317_000, 30_000)])
    # Files are read oldest first (transcripts._find), so the repeated call is credited to whichever file is
    # older. Written in the same clock tick, the two tie, and the path breaks it the fork's way ("-" < "."): the
    # fork took the call and became a second session on one host and not on another. The fork is the copy,
    # made later: say so.
    t = (proj / "sb.jsonl").stat().st_mtime
    os.utime(proj / "sb-fork.jsonl", (t + 60, t + 60))
    # Subagents: B's Workflow agent and plain agent, A's agent with no meta, an orphan whose lead was never read.
    _write(proj / "sb" / "subagents" / "workflows" / "wf_1" / "agent-w1.jsonl",
           _call("mw1", "2026-11-11T00:00:00Z", 350_000, 9, [_edit("tw1", "q" * 7)])
           + [_compact("cw1", "2026-11-11T00:01:00Z", 317_500, 20_000, "manual")],
           {"agentType": "wf-reader", "inWorkflowRun": True})
    _write(proj / "sb" / "subagents" / "agent-p1.jsonl", _call("mp1", "2026-11-12T00:00:00Z", 20_000, 3),
           {"agentType": "Explore", "toolUseId": "t"})
    # Runs after the split, but its lead started before it, so it is "before": it has the lead's window.
    _write(proj / "sa" / "subagents" / "agent-p2.jsonl", _call("mp2", "2026-11-06T00:00:00Z", 20_000, 3))
    _write(proj / "sorphan" / "subagents" / "agent-p3.jsonl", _call("mp3", "2026-11-15T00:00:00Z", 20_000, 3),
           "{not json")


def self_test(run_main: Callable[[list[str]], int]) -> int:
    failures: list[str] = []

    def expect(what: str, got: Any, want: Any) -> None:
        if got != want:
            failures.append(f"{what}: got {got!r}, want {want!r}")

    def run(args: list[str]) -> tuple[int, str]:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            code = run_main(args)
        return code, buf.getvalue()

    def run_json(args: list[str]) -> dict[str, Any]:
        code, text = run([*args, "--json"])
        try:
            return json.loads(text) if code == 0 else {}
        except ValueError:
            return {}

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "workflows" / "projects"    # a root under "workflows" makes no agent a Workflow one
        _build_fixture(root)
        base = ["--root", str(root), "--now", _NOW]
        split = run_json([*base, "--split-at", _SPLIT])
        sessions = split.get("session_summary", {}).get("all", {})
        expect("main sessions, copies deduplicated, one Bash call",
               (sessions.get("sessions"), sessions.get("compactions"), sessions.get("bash_calls")), (3, 2, 1))
        groups = split.get("groups", {})
        before, after = groups.get("before", {}), groups.get("after", {})
        read = split.get("read", {})
        expect("groups by session start", sorted(groups), ["after", "before"])
        expect("calls before the split: window, usage and dedupe applied", before.get("calls"),
               {"main": 3, "subagents": 1})
        expect("calls after the split: a forked session's repeated call counted once", after.get("calls"),
               {"main": 2, "subagents": 3})
        expect("skips are tallied, not dropped", [read.get(k) for k in (
            "outside_window", "undated", "no_usage", "no_thinking_field", "lead_unseen", "duplicates")],
            [1, 1, 1, 1, 1, 2])
        bc, ac = before.get("compactions", {}), after.get("compactions", {})
        expect("a main compaction before, with its preTokens",
               (bc.get("main", {}).get("count"), bc.get("main", {}).get("pre_tokens", {}).get("median")), (1, 967_000))
        expect("a main compaction after, the fork's copy counted once",
               (ac.get("main", {}).get("count"), ac.get("main", {}).get("pre_tokens", {}).get("median")), (1, 317_000))
        expect("a subagent compaction, by trigger", ac.get("subagents", {}).get("by_trigger"), {"manual": 1})
        expect("agentType mix after: Workflow and plain apart, meta that will not parse kept",
               after.get("agent_types"), {"(unreadable meta)": {"workflow": 0, "agent": 1},
                                          "Explore": {"workflow": 0, "agent": 1},
                                          "wf-reader": {"workflow": 1, "agent": 0}})
        expect("agentType mix before: a subagent with no meta kept", before.get("agent_types"),
               {"(no meta)": {"workflow": 0, "agent": 1}})
        vol = after.get("volume", {})
        expect("input volume per main session after the split",
               (vol.get("main_sessions"), vol.get("input_tokens_total")), (1, 420_000))
        p8 = before.get("proxy8", {}).get("main", {})
        expect("proxy 8 bins by context tokens", sorted(p8), sorted(["<50K", "50K-100K", "600K-967K"]))
        expect("proxy 8 thinking and edits in the <50K bin",
               (p8.get("<50K", {}).get("thinking", {}).get("median"), p8.get("<50K", {}).get("edit_chars",
                                                                                             {}).get("median")),
               (100, 30))
        expect("a call without a thinking field counts for edits, not thinking",
               (p8.get("50K-100K", {}).get("calls"), p8.get("50K-100K", {}).get("thinking", {}).get("n")), (1, 0))
        expect("a non-edit tool is not an edit", p8.get("600K-967K", {}).get("edit_calls"), 1)
        a8 = after.get("proxy8", {}).get("main", {})
        expect("Write and MultiEdit sizes", (a8.get("200K-317K", {}).get("edit_chars", {}).get("median"),
                                             a8.get("100K-200K", {}).get("edit_chars", {}).get("median")), (1000, 5))
        expect("a zero thinking count is a call without thinking",
               a8.get("100K-200K", {}).get("with_thinking"), 0)

        whole = run_json(base)
        expect("no split: one group holding everything", (sorted(whole.get("groups", {})),
                                                          whole.get("groups", {}).get("all", {}).get("calls")),
               (["all"], {"main": 5, "subagents": 4}))
        lean = run_json([*base, "--main-only"])
        expect("--main-only reads no subagent", (lean.get("read", {}).get("subagents"),
                                                 lean.get("groups", {}).get("all", {}).get("calls")),
               (0, {"main": 5, "subagents": 0}))
        narrow = run_json([*base, "--since", "5"])
        expect("--since narrows the window by record time",
               narrow.get("groups", {}).get("all", {}).get("calls"), {"main": 0, "subagents": 1})
        expect("a subagent with nothing in the window is not in the agentType mix, and is tallied",
               (narrow.get("groups", {}).get("all", {}).get("subagent_transcripts"),
                narrow.get("read", {}).get("agent_outside_window")), (1, 3))

        code, text = run([*base, "--split-at", _SPLIT])
        expect("exit code of the text report", code, 0)
        for needle in (CAVEAT, "== before", "== after", "wf-reader", "proxy 8, main", "1 lead_unseen"):
            if needle not in text:
                failures.append(f"the text report lacks {needle!r}")

        config = Path(tmp) / "config"
        old = os.environ.get("CLAUDE_CONFIG_DIR")
        os.environ["CLAUDE_CONFIG_DIR"] = str(config)
        try:
            first, _ = run([*base, "--snapshot"])
            second, _ = run([*base, "--snapshot"])
        finally:
            if old is None:
                os.environ.pop("CLAUDE_CONFIG_DIR", None)
            else:
                os.environ["CLAUDE_CONFIG_DIR"] = old
        written = sorted(p.name for p in (config / "context-census").glob("*.json"))
        expect("--snapshot writes once under the config dir", (first, written), (0, ["census-2026-11-20-30d.json"]))
        expect("--snapshot refuses to overwrite a baseline", second, 1)

        empty = Path(tmp) / "empty"
        empty.mkdir()
        code, text = run(["--root", str(empty), "--now", _NOW])
        if code != 1 or "NOT MEASURED" not in text:
            failures.append(f"no transcripts must read as NOT MEASURED, not as zero: {code} {text[-200:]}")
        locked = Path(tmp) / "unreadable"
        (locked / "-p" / "s.jsonl").mkdir(parents=True)
        code, text = run(["--root", str(locked), "--now", _NOW])
        if code != 1 or "NOT MEASURED" not in text:
            failures.append(f"no readable transcript must read as NOT MEASURED: {code} {text[-200:]}")

    for tokens, label in ((0, "<50K"), (49_999, "<50K"), (50_000, "50K-100K"), (316_999, "200K-317K"),
                          (317_000, "317K-600K"), (967_000, ">=967K")):
        expect(f"the bin of {tokens}", bin_label(tokens), label)

    if failures:
        for line in failures:
            print(f"SELF-TEST FAILED: {line}")
        return 1
    print("SELF-TEST PASSED: the window by record time, the split by session start (a subagent takes its lead's), "
          "dedupe across forked files, skipped records tallied, compactions by scope and trigger, the agentType "
          "mix with missing and broken meta kept, per-session volume, proxy 8's bins, thinking and edit sizes, "
          "--main-only, --snapshot's write-once, and NOT MEASURED on nothing to read all fire on their controls.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
