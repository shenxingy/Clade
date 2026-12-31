#!/usr/bin/env python3
"""agent-patrol.py — what every agent session on this machine is doing, and which ones stand still.

For whoever leads several sessions at once. `/status` describes the session it
runs in; this describes all of them, in one read-only pass that takes seconds,
so it can run every few minutes without a model.

    python3 agent-patrol.py                      # sessions, accounts, and what the config names
    python3 agent-patrol.py --repo ~/src/app --host build-box
    python3 agent-patrol.py --json

It answers, in the order a leader acts on them:

    NEEDS YOU     a dialog or permission prompt is open; the last answer was cut
                  off by an API error and the window does not go on by itself; the
                  account's usage limit stopped it; a background session is blocked;
                  or the session is gone: its process ended in the middle of a turn
    FREE          the turn is over and nothing of the session's own still runs
    OWN JOB       the turn is over, a job it started (tests, a watcher, agents)
                  has not ended, and it wakes by itself when that job does, or
                  at the time it set for itself
    SILENT        in the middle of a turn with no event for --quiet-min minutes
    WORKING       counted, not listed

then the local `/tasks` queue of each repository that has one, branches that exist
only on this machine, open pull requests with how long each has been green, red or
running, machines over a limit, and accounts near one.

Where each fact comes from
--------------------------
No screen is read. A word on a screen ("workflow", "limit") is not a state, and
a self-written status file says what a session meant to do, not what it does.

Claude Code   `claude agents --json`, once per config dir: the documented list
              of live sessions. Its `status` is `idle` only when nothing of the
              session's own runs; a session whose turn is over while its shell
              command still runs is reported `busy`. The transcript separates
              those two, and says since when. A session that crashed is in no
              list, so transcripts that changed in the last --ended-hours and
              belong to no live session are read too: one that stops inside a
              turn ended at work. A turn that was over or was stopped by hand,
              and a session run by a script, are not reported.
Codex         the last task_started / task_complete event of each thread a
              person started in a window; not those another thread or a script
              (`codex exec`) started. Codex publishes no list of open windows,
              so a thread is "last seen", never "open".
git, gh, ssh  the repositories and hosts named by --repo and --host.
Task queue    the file of a repository bound with `/tasks` `bind --local`, through
              task_ledger.py beside this file. A queue in Beads is not read here.
Accounts      the cache claude-usage-watch.py keeps; nothing is fetched, and
              the age of the reading is printed with it.

A source that fails is printed under NOT MEASURED with its reason. It is never
left out silently, and never shown as zero.

Config: ~/.clade/patrol.json (or --config), all keys optional:

    {"repos": ["~/src/app"], "hosts": ["build-box"],
     "idle_min": 10, "quiet_min": 15, "finished": "ready to close"}

`finished` is a regular expression, searched without regard to case in the whole
last message of a free session, line by line (^ and $ are a line's ends) and
without its ** and ` marks. A session that matches is listed as finished instead
of free. That is the session's own claim and no more: agree on one exact closing
line and match all of it, "^finished: ready to close$", because "ready to close"
alone also matches "not ready to close: the tests are red".

Limits, so a clean patrol is not over-read:
- Only the last --tail-mb of a transcript are read. A job started before that
  is still counted (Claude Code reports the session busy) but not named.
- SILENT is a question, not a verdict: a long thought and a dead line look the
  same from outside. The number of tries to reach the model is shown with it.
- A session with a timer of its own from CronCreate is listed as free: what such
  a session looks like from outside has not been measured. One that planned its
  own wake-up with ScheduleWakeup is told apart.
- The last words of a session are printed as they are, on this terminal only.

Exit 0 when the patrol ran, whatever it found; 2 for a bad argument or config.
Stdlib only.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from functools import partial
from pathlib import Path
from typing import Any, Callable, Iterable

sys.path.insert(0, str(Path(__file__).resolve().parent))
import transcripts  # noqa: E402

SCHEMA = "clade.patrol/v1"

# ─── What a session can be doing ────────────────────────────────────────────

ASKS, CUT_OFF, LIMIT, BLOCKED, ENDED = "asks", "cut-off", "usage-limit", "blocked", "ended"
FREE, FINISHED, OWN_JOB, SILENT, WORKING, UNKNOWN = "free", "finished", "own-job", "silent", "working", "unknown"
NEEDS_YOU = (ASKS, CUT_OFF, LIMIT, BLOCKED, ENDED)

# Tools that only wait for something the session started earlier.
WAITING_TOOLS = frozenset({"Yield", "Monitor", "TaskOutput"})
# Tries to reach the model since the last event, from which it is a line problem.
RETRIES_THAT_MEAN_TROUBLE = 3


@dataclass
class Session:
    runtime: str
    account: str
    name: str
    id: str
    state: str
    since: float | None = None      # when this state began, epoch seconds
    detail: str = ""
    last_words: str = ""
    where: str = ""                 # tmux session:window, when it runs in one


@dataclass
class Tail:
    """What the end of one transcript says. Times are epoch seconds."""

    turn_open: bool = False
    last_event: float | None = None
    turn_ended: float | None = None
    pending: tuple[str, float | None] | None = None     # the tool call without a result
    jobs: list[tuple[str, float | None]] | None = None  # own background jobs without an end
    api_error: str = ""
    retries: int = 0
    last_words: str = ""
    closing: str = ""                                   # the whole last answer of the turn, not of an earlier one
    stopped: bool = False                               # a person stopped the turn
    wakes_at: float | None = None                       # when it planned to go on by itself
    name: str = ""                                      # the session's own name, when it has one
    scripted: bool = False                              # started by a program, not in a window
    damaged: bool = False                               # a line in the part that was read is no record


def epoch(stamp: object) -> float | None:
    """An ISO timestamp as Claude Code and Codex write it, or None."""

    if not isinstance(stamp, str):
        return None
    try:
        parsed = datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.timestamp() if parsed.tzinfo else None


def first_line(text: str, width: int = 110) -> str:
    """The first line with words in it, without Markdown marks, cut to ``width``."""

    for line in text.splitlines():
        plain = re.sub(r"\*\*|`", "", line).strip(" #>|*-\t")
        if plain:
            return plain if len(plain) <= width else plain[: width - 1] + "…"
    return ""


# ─── Reading the end of a Claude Code transcript ────────────────────────────

_ENDED = re.compile(r"<task-notification>(.*?)</task-notification>", re.S)
_TASK_ID = re.compile(r"<task-id>([A-Za-z0-9_-]+)</task-id>")
_STATUS = re.compile(r"<status>([A-Za-z_]+)</status>")


def _blocks(record: dict[str, Any]) -> list[dict[str, Any]]:
    message = record.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []


def _notice_text(record: dict[str, Any]) -> str:
    """Text that can carry a real job notice. Never a tool result: that is only what a command printed."""

    kind = record.get("type")
    if kind == "queue-operation":
        return str(record.get("content") or "")
    if kind == "user":
        return "\n".join(str(b.get("text") or "") for b in _blocks(record) if b.get("type") == "text")
    attachment = record.get("attachment")
    if kind == "attachment" and isinstance(attachment, dict) and attachment.get("type") == "queued_command":
        prompt = attachment.get("prompt")
        if isinstance(prompt, str):
            return prompt
        return "\n".join(str(b.get("text") or "") for b in prompt or [] if isinstance(b, dict))
    return ""


def _ended_jobs(text: str) -> Iterable[str]:
    for notice in _ENDED.findall(text):
        task, status = _TASK_ID.search(notice), _STATUS.search(notice)
        over = (status and status[1] not in ("running", "pending")) or "<event>[Monitor expired after" in notice \
            or "<event>[Monitor timed out" in notice
        if task and over:
            yield task[1]


def _launched_job(result: dict[str, Any], name: str) -> tuple[str, str] | None:
    """(id, what it is) when this tool result says a background job started. Shapes: ask-while-live.sh."""

    if isinstance(result.get("backgroundTaskId"), str):
        return result["backgroundTaskId"], name or "shell command"
    if result.get("taskType") == "local_workflow" and isinstance(result.get("taskId"), str):
        return result["taskId"], "workflow: " + str(result.get("workflowName") or result.get("summary") or name)
    if (result.get("isAsync") is True or result.get("status") == "async_launched") \
            and isinstance(result.get("agentId"), str):
        return result["agentId"], "agent: " + str(result.get("description") or name)
    if isinstance(result.get("resumedAgentId"), str):
        return result["resumedAgentId"], "agent, resumed"
    if isinstance(result.get("taskId"), str) and "timeoutMs" in result:
        return result["taskId"], "monitor: " + name
    return None


def read_tail(records: Iterable[dict[str, Any]]) -> Tail:
    """Fold the main thread's records, in file order, into a ``Tail``.

    A compaction's summary record is skipped: Claude Code stamps it with the
    time the summary was prepared, up to hours before the records it follows,
    and reading that time turns an hour of work into an hour of silence.
    """

    tail = Tail()
    calls: dict[str, tuple[str, str, float | None]] = {}
    jobs: dict[str, tuple[str, float | None]] = {}
    ended: set[str] = set()
    for record in records:
        for job in _ended_jobs(_notice_text(record)):
            jobs.pop(job, None)
            ended.add(job)
        kind, at = record.get("type"), epoch(record.get("timestamp"))
        tail.name = str(record.get("customTitle") or record.get("agentName") or tail.name)
        tail.scripted = tail.scripted or str(record.get("entrypoint") or "").startswith("sdk")
        if record.get("isSidechain") or record.get("isCompactSummary") or record.get("isMeta"):
            continue
        if record is DAMAGED:
            tail.damaged = True
            continue
        if kind == "api-request":
            tail.retries += 1
            continue
        if kind == "system" and record.get("subtype") == "turn_duration":
            tail.turn_open, tail.turn_ended = False, tail.turn_ended or at
            calls.clear()                           # what has no result now never gets one
            continue
        if kind not in ("user", "assistant"):
            continue
        if at:
            tail.last_event = max(at, tail.last_event or at)
        tail.retries = 0
        if kind == "user":
            _fold_user(record, at, tail, calls, jobs, ended)
        else:
            _fold_assistant(record, at, tail, calls)
    tail.jobs = list(jobs.values())
    if calls and tail.turn_open:
        # The call that started last: earlier ones without a result were cut off.
        name, label, at = list(calls.values())[-1]
        tail.pending = (f"{name}: {label}" if label else name, at)
    return tail


def _fold_user(record: dict[str, Any], at: float | None, tail: Tail, calls: dict[str, Any],
               jobs: dict[str, tuple[str, float | None]], ended: set[str]) -> None:
    tail.turn_open, tail.turn_ended, tail.api_error, tail.stopped = True, None, "", False
    label = ""
    if not any(block.get("type") == "tool_result" for block in _blocks(record)):
        tail.closing = ""                           # a new turn: what the last one said is not its result
    for block in _blocks(record):
        if str(block.get("text") or "").startswith("[Request interrupted by user"):
            tail.turn_open, tail.turn_ended, tail.stopped = False, at, True
        if block.get("type") == "tool_result":
            name, label, _ = calls.pop(str(block.get("tool_use_id")), ("", "", None))
            label = label or name
    result = record.get("toolUseResult")
    if isinstance(result, dict):
        job = _launched_job(result, label)
        # The notice can stand before the launch's own record; then it is over already.
        if job and (job[0] not in ended or "resumedAgentId" in result):
            jobs[job[0]] = (job[1], at)
        if isinstance(result.get("task_id"), str) and "task_type" in result:
            jobs.pop(result["task_id"], None)       # TaskStop
        if isinstance(result.get("scheduledFor"), (int, float)):
            tail.wakes_at = result["scheduledFor"] / 1000   # ScheduleWakeup


def _fold_assistant(record: dict[str, Any], at: float | None, tail: Tail, calls: dict[str, Any]) -> None:
    text = "\n".join(str(b.get("text") or "") for b in _blocks(record) if b.get("type") == "text")
    if text.strip():
        tail.last_words, tail.closing = first_line(text), text
    if record.get("isApiErrorMessage") is True:
        tail.api_error, tail.turn_open, tail.turn_ended = text.strip() or "API error", False, at
        return
    for block in _blocks(record):
        if block.get("type") == "tool_use":
            given = block.get("input")
            payload = given if isinstance(given, dict) else {}
            label = str(payload.get("description") or payload.get("summary") or "")
            if block.get("name") == "ScheduleWakeup":
                tail.wakes_at = None                # each call replaces or calls off the plan before it
            calls[str(block.get("id"))] = (str(block.get("name") or "?"), first_line(label, 60), at)
    message = record.get("message")
    over = isinstance(message, dict) and message.get("stop_reason") in ("end_turn", "stop_sequence")
    # A hook can send the session back to work without a user record, so any other answer reopens the turn.
    tail.turn_open, tail.turn_ended = (False, at) if over else (True, None)


# Stands in the place of a line that is no record. It can have been anything, also the start of a turn or of a job, so
# nothing that comes later makes up for it: the state stays unknown for as long as the line is in the part that is read.
DAMAGED: dict[str, Any] = {"type": "damaged"}


def tail_records(path: Path, max_bytes: int) -> Iterable[dict[str, Any]]:
    """The JSON records in the last ``max_bytes`` of a transcript, the first cut line left out."""

    with open(path, "rb") as handle:
        size = handle.seek(0, os.SEEK_END)
        handle.seek(max(0, size - max_bytes))
        data = handle.read()
    cut, *lines = data.split(b"\n") if size > max_bytes else [b"", *data.split(b"\n")]
    if cut and not any(lines):
        yield DAMAGED                               # one line longer than the part that is read
    for line in filter(None, lines):
        try:
            record = json.loads(line)
        except ValueError:
            record = None
        yield record if isinstance(record, dict) else DAMAGED


# ─── From a tail to a state ─────────────────────────────────────────────────


STOPPED = "stopped in the middle of its turn"
UNREADABLE = "a line of its transcript cannot be read"


def says_finished(finished: re.Pattern[str] | None, message: str) -> bool:
    return finished is not None and finished.search(re.sub(r"\*\*|`", "", message)) is not None


def idle_doubt(tail: Tail) -> str:
    """What in the transcript contradicts that the session is idle, or "". The list is read before the transcripts,
    so a turn can have begun in between; and a session that may be at work is not one to give work or to close."""

    if tail.turn_open:
        return "Claude Code says idle, its transcript shows a turn without an end"
    if tail.jobs:
        return f"Claude Code says idle, its transcript shows a job without an end: {tail.jobs[-1][0]}"
    return ""


def classify(status: str, waiting_for: str, tail: Tail | None, now: float, quiet_min: float,
             finished: re.Pattern[str] | None) -> tuple[str, float | None, str]:
    """(state, since, detail) of one live Claude Code session."""

    if status == "waiting":
        return ASKS, tail.last_event if tail else None, waiting_for or "an answer"
    if tail is None:
        return UNKNOWN, None, f"Claude Code says {status or 'nothing'}; its transcript was not found"
    if tail.damaged:
        return UNKNOWN, tail.last_event, f"Claude Code says {status or 'nothing'}; {UNREADABLE}"
    if status == "idle":
        since = tail.turn_ended or tail.last_event
        if tail.api_error:
            limit = re.search(r"hit your .*limit|usage limit", tail.api_error, re.I)
            return (LIMIT if limit else CUT_OFF), since, first_line(tail.api_error, 70)
        if tail.wakes_at and tail.wakes_at > now:
            return OWN_JOB, since, f"wakes by itself at {datetime.datetime.fromtimestamp(tail.wakes_at):%H:%M}"
        if doubt := idle_doubt(tail):
            return UNKNOWN, tail.last_event, doubt
        if tail.stopped:
            return FREE, since, STOPPED
        return (FINISHED if says_finished(finished, tail.closing) else FREE), since, ""
    if not tail.turn_open:
        names = [what for what, _ in tail.jobs or []]
        more = f" and {len(names) - 1} more" if len(names) > 1 else ""
        return OWN_JOB, tail.turn_ended, (names[-1] + more) if names else "started before the part that was read"
    if tail.pending and tail.pending[0].split(":")[0] in WAITING_TOOLS:
        names = [what for what, _ in tail.jobs or []]
        return OWN_JOB, tail.pending[1], names[-1] if names else tail.pending[0]
    silent_for = (now - tail.last_event) / 60 if tail.last_event else 0
    if silent_for < quiet_min:
        return WORKING, tail.last_event, tail.pending[0] if tail.pending else ""
    if tail.pending:
        return SILENT, tail.pending[1], f"in one tool call, {tail.pending[0]}"
    if tail.retries >= RETRIES_THAT_MEAN_TROUBLE:
        return SILENT, tail.last_event, f"no answer from the model, try {tail.retries}"
    return SILENT, tail.last_event, "waits for the model"


# ─── Sources ────────────────────────────────────────────────────────────────


class NotMeasured(Exception):
    """A source that could not be read, with the reason to print. ``found`` is the part that could."""

    def __init__(self, why: str, found: Iterable[Any] = ()):
        super().__init__(why)
        self.found = list(found)


def run(argv: list[str], timeout: float, env: dict[str, str] | None = None) -> str:
    try:
        done = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL,
                              env={**os.environ, **(env or {})})
    except FileNotFoundError:
        raise NotMeasured(f"{argv[0]} is not installed") from None
    except subprocess.TimeoutExpired:
        raise NotMeasured(f"{argv[0]} gave no answer in {timeout:.0f} s") from None
    if done.returncode != 0:
        raise NotMeasured(first_line(done.stderr or done.stdout) or f"{argv[0]} ended with {done.returncode}")
    return done.stdout


def config_dirs() -> list[Path]:
    """Every Claude Code config dir on this machine that exists, each once."""

    seen: dict[Path, Path] = {}
    for root in transcripts.default_roots():
        if root.parent.is_dir():
            seen.setdefault(root.parent.resolve(), root.parent.resolve())
    return list(seen.values())


def parse_agents(output: str) -> list[Any]:
    """The array `claude agents --json` prints. A wrapper around `claude` may print lines before it."""

    start = re.search(r"^\[", output, re.M)
    try:
        listed = json.loads(output[start.start():]) if start else None
    except ValueError:
        listed = None
    if not isinstance(listed, list):
        raise NotMeasured("claude agents --json printed no JSON array")
    return listed


def tmux_windows() -> dict[int, str]:
    """pid -> tmux session:window for every process under a pane. Empty without tmux."""

    try:
        panes = run(["tmux", "list-panes", "-a", "-F", "#{pane_pid} #{session_name}:#{window_name}"], 5)
        table = run(["ps", "-axo", "pid=,ppid="], 5)
    except NotMeasured:
        return {}
    where = {int(pid): name for pid, _, name in (line.partition(" ") for line in panes.splitlines()) if pid.isdigit()}
    parents = {int(a): int(b) for a, b in (line.split() for line in table.splitlines() if len(line.split()) == 2)}
    for pid in parents:
        chain: list[int] = []
        at = pid
        while at not in where and at in parents and len(chain) < 12:
            chain.append(at)
            at = parents[at]
        if at in where:
            where.update((step, where[at]) for step in chain)
    return where


def names_session(session_id: object) -> bool:
    """Whether this can be the name of a transcript, by which a live session is told from one that ended."""

    return isinstance(session_id, str) and re.fullmatch(r"[\w-]+", session_id) is not None


def claude_sessions(config: Path, options: argparse.Namespace, windows: dict[int, str], now: float) -> list[Session]:
    entries = parse_agents(run(["claude", "agents", "--json"], 30, {"CLAUDE_CONFIG_DIR": str(config)}))
    named = [entry for entry in entries if isinstance(entry, dict) and names_session(entry.get("sessionId"))]
    rows = [read_claude(entry, config, options, windows, now) for entry in named]
    if len(named) < len(entries):
        raise NotMeasured(f"{len(entries) - len(named)} of {len(entries)} entries name no session", rows)
    return rows


def read_claude(entry: dict[str, Any], config: Path, options: argparse.Namespace, windows: dict[int, str],
                now: float) -> Session:
    session = str(entry.get("sessionId") or "")
    found = sorted(config.glob(f"projects/*/{session}.jsonl")) if session else []
    tail = None
    if found:
        try:
            tail = read_tail(tail_records(found[0], int(options.tail_mb * 1024 * 1024)))
        except OSError:
            tail = None
    row = Session("claude", config.name.lstrip("."), str(entry.get("name") or session[:8]), session, UNKNOWN,
                  last_words=tail.last_words if tail else "", where=windows.get(int(entry.get("pid") or 0), ""))
    if entry.get("kind") == "background":
        state = str(entry.get("state") or entry.get("status") or "")
        started = entry.get("startedAt")        # milliseconds
        row.since = tail.last_event if tail else None
        row.state = BLOCKED if state == "blocked" else WORKING if state in ("working", "busy") else UNKNOWN
        row.detail = f"background session, {state or 'no state given'}"
        if row.since is None and isinstance(started, (int, float)):
            row.since = started / 1000
            row.detail += ", no record of it, so the time is since its start"
        return row
    row.state, row.since, row.detail = classify(str(entry.get("status") or ""), str(entry.get("waitingFor") or ""),
                                                tail, now, options.quiet_min, options.finished_re)
    return row


def ended_sessions(live: set[str], options: argparse.Namespace, now: float) -> list[Session]:
    """Sessions with no process whose transcript stops in the middle of a turn, or cannot be read to its end.

    ``live`` must be complete: a session missing from it by mistake would be reported as ended.
    """

    rows = []
    for config in config_dirs():
        for path in config.glob("projects/*/*.jsonl"):
            # A transcript newer than `now` can belong to a session that began after the list was read.
            if path.stem in live or not 0 <= now - path.stat().st_mtime <= options.ended_hours * 3600:
                continue
            tail = read_tail(tail_records(path, int(options.tail_mb * 1024 * 1024)))
            if (tail.turn_open or tail.damaged) and not tail.scripted:
                state, why = (UNKNOWN, UNREADABLE) if tail.damaged else (ENDED, "in the middle of a turn")
                rows.append(Session("claude", config.name.lstrip("."), tail.name or path.stem[:8], path.stem, state,
                                    tail.last_event, f"no process, {why}; claude --resume {path.stem}", tail.last_words))
    return rows


def codex_homes() -> list[Path]:
    home = Path.home()
    homes = [Path(os.environ.get("CODEX_HOME") or home / ".codex").expanduser(), home / ".codex"]
    profiles = home / ".codex-profiles"
    homes += sorted(p for p in profiles.iterdir() if p.is_dir()) if profiles.is_dir() else []
    seen: dict[Path, Path] = {}
    for candidate in homes:
        if (candidate / "sessions").is_dir():
            seen.setdefault(candidate.resolve(), candidate)
    return list(seen.values())


def codex_threads(home: Path, options: argparse.Namespace, now: float) -> list[Session]:
    names: dict[str, str] = {}
    index = home / "session_index.jsonl"
    if index.is_file():
        names = {str(r.get("id")): str(r.get("thread_name") or "") for r in transcripts.iter_records(index)}
    rows: list[Session] = []
    unread = unsaid = 0
    for path in home.glob("sessions/*/*/*/rollout-*.jsonl"):
        try:
            if now - path.stat().st_mtime > options.codex_hours * 3600:
                continue
            with open(path, "rb") as handle:
                meta = json.loads(handle.readline()).get("payload") or {}
            unsaid += meta.get("thread_source") is None
            if meta.get("thread_source") != "user" or meta.get("source") == "exec":
                continue            # another thread started it, or a script: nobody can give it work
            row = read_codex(tail_records(path, int(options.tail_mb * 1024 * 1024)), now, options)
        except (OSError, ValueError, AttributeError):
            unread += 1
            continue
        row.id, row.account = str(meta.get("id") or path.stem), home.name.lstrip(".")
        row.name = names.get(row.id) or row.id[-8:]
        rows.append(row)
    if unread or unsaid:
        said = [f"{unread} cannot be read"] * (unread > 0) + [f"who started it is not recorded for {unsaid}"] * (unsaid > 0)
        raise NotMeasured(", ".join(said), rows)
    return rows


def read_codex(records: Iterable[dict[str, Any]], now: float, options: argparse.Namespace) -> Session:
    """State of a Codex thread from its last task event."""

    opened: bool | None = None
    since = last = None
    stopped, damaged, closing, words = False, False, "", ""
    for record in records:
        damaged = damaged or record is DAMAGED
        found = record.get("payload")
        payload = found if isinstance(found, dict) else {}
        kind, last = payload.get("type"), epoch(record.get("timestamp")) or last
        if kind == "task_started":
            opened, since = True, last
        elif kind in ("task_complete", "turn_aborted"):
            opened, since, stopped = False, last, kind == "turn_aborted"
            closing = str(payload.get("last_agent_message") or "")
            words = first_line(closing) or words
    row = Session("codex", "", "", "", WORKING, since=last, last_words=words)
    if damaged:
        row.state, row.detail = UNKNOWN, UNREADABLE
    elif opened is False:
        row.state, row.since = (FINISHED if says_finished(options.finished_re, closing) else FREE), since
        row.detail = (STOPPED + "; " if stopped else "") + "last seen; Codex does not say whether the window is open"
    elif last and (now - last) / 60 >= options.quiet_min:
        row.state, row.detail = SILENT, "in a task; the window may be closed"
    return row


@dataclass
class Branch:
    repo: str
    name: str
    at: float


def unpushed(repo: Path) -> list[Branch]:
    """Local branches whose newest commit is on no remote. One git call, whatever the number of branches."""

    out = run(["git", "-C", str(repo), "log", "--branches", "--not", "--remotes", "--simplify-by-decoration",
               "--decorate=full", "--format=%ct%x09%D"], 30)
    rows = []
    for line in out.splitlines():
        stamp, _, names = line.partition("\t")
        for name in names.split(", "):
            name = name.replace("HEAD -> ", "")
            if name.startswith("refs/heads/") and stamp.isdigit():
                rows.append(Branch(repo.name, name[len("refs/heads/"):], float(stamp)))
    return rows


@dataclass
class Queue:
    repo: str
    ready: int
    doing: int
    holders_gone: int               # tasks in work whose session is no longer there
    to_review: int
    read_wait_since: float | None   # how long the oldest finished task has had no reader
    not_seen_landed: int
    full: str                       # why no new work is handed out, "" when it is


def queues(repo: Path) -> list[Queue]:
    """The repository's local task queue; nothing when it has none."""
    common = Path(run(["git", "-C", str(repo), "rev-parse", "--git-common-dir"], 10).strip())
    tasks = (common if common.is_absolute() else repo / common) / "clade" / "tasks"
    try:
        binding = json.loads((tasks / "binding.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    if binding.get("backend") != "local" or not (tasks / "queue.json").is_file():
        return []
    import task_ledger      # only here: a plugin may carry the patrol without the queue

    found = task_ledger.LocalLedger(tasks / "queue.json").snapshot()
    unread = [epoch(t["since"]) for t in found["tasks"] if t["state"] == "submitted"
              and (not t["reviewer"] or t["reviewer"]["state"] == "over")]
    return [Queue(repo.name, len(found["ready_task_ids"]), found["counts"]["doing"],
                  sum(1 for t in found["tasks"] if t["claim"] == "over"), found["counts"]["to_review"],
                  min((at for at in unread if at), default=None), found["counts"]["to_land"], found["full"])]


@dataclass
class PullRequest:
    repo: str
    number: int
    title: str
    state: str                      # red, running, green, conflict, no checks
    since: float | None
    opened: float | None


def pull_requests(repo: Path) -> list[PullRequest]:
    out = run(["gh", "pr", "list", "--limit", "100", "--json",
               "number,title,createdAt,isDraft,mergeable,statusCheckRollup", "-R", remote_slug(repo)], 45)
    try:
        listed = json.loads(out)
    except ValueError:
        raise NotMeasured("gh pr list printed no JSON") from None
    return [read_pull_request(repo.name, entry) for entry in listed if not entry.get("isDraft")]


def remote_slug(repo: Path) -> str:
    url = run(["git", "-C", str(repo), "remote", "get-url", "origin"], 10).strip()
    found = re.search(r"[:/]([^/:]+/[^/]+?)(?:\.git)?/?$", url)
    if not found:
        raise NotMeasured("its origin is not a GitHub address")
    return found[1]


def read_pull_request(repo: str, entry: dict[str, Any]) -> PullRequest:
    """One line of `gh pr list`: its worst check decides the state, and since when."""

    red: list[float | None] = []
    running: list[float | None] = []
    done: list[float | None] = []
    for check in entry.get("statusCheckRollup") or []:
        verdict = check.get("conclusion") or check.get("state") or ""
        ended = epoch(check.get("completedAt"))
        if verdict in ("FAILURE", "ERROR", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED", "STARTUP_FAILURE"):
            red.append(ended)
        elif verdict in ("SUCCESS", "NEUTRAL", "SKIPPED"):
            done.append(ended)
        else:
            running.append(epoch(check.get("startedAt")))
    opened = epoch(entry.get("createdAt"))

    def known(times: list[float | None]) -> list[float]:
        return [t for t in times if t]

    if entry.get("mergeable") == "CONFLICTING":
        state, since = "conflict", None
    elif red:
        state, since = "red", min(known(red), default=None)
    elif running:
        state, since = "running", min(known(running), default=None)
    elif done:
        state, since = "green", max(known(done), default=None)
    else:
        state, since = "no checks", opened
    return PullRequest(repo, int(entry.get("number") or 0), str(entry.get("title") or ""), state, since, opened)


@dataclass
class Host:
    name: str
    load_per_core: float
    memory_free: float | None       # share, None where the system does not say
    disk_used: float                # share of the home file system
    over: list[str]


# POSIX tools only; /proc/meminfo exists on Linux and its absence is reported as unknown.
_PROBE = ("getconf _NPROCESSORS_ONLN; uptime; df -Pk \"$HOME\" | tail -1; "
          "grep -E '^Mem(Total|Available)' /proc/meminfo 2>/dev/null; true")


def host(name: str) -> list[Host]:
    if name in ("localhost", "."):
        return [read_host("this machine", run(["sh", "-c", _PROBE], 10))]
    return [read_host(name, run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", name, _PROBE], 20))]


def read_host(name: str, output: str) -> Host:
    cores = re.search(r"^\s*(\d+)\s*$", output, re.M)
    load = re.search(r"load averages?:\s*([\d.]+)", output)
    disk = re.search(r"\s(\d+)%\s+/", output)
    if not (cores and load and disk):
        raise NotMeasured("the answer had no load, core count or disk line")
    memory = dict(re.findall(r"^(MemTotal|MemAvailable):\s+(\d+)", output, re.M))
    free = int(memory["MemAvailable"]) / int(memory["MemTotal"]) if len(memory) == 2 else None
    row = Host(name, float(load[1]) / int(cores[1]), free, int(disk[1]) / 100, [])
    if row.load_per_core > 1.5:
        row.over.append("load")
    if free is not None and free < 0.10:
        row.over.append("memory")
    if row.disk_used >= 0.90:
        row.over.append("disk")
    return row


@dataclass
class Account:
    name: str
    five_hour: float | None
    week: float | None
    week_resets: float | None
    read_at: float


def account(config: Path) -> list[Account]:
    """The account's last cached usage. Raises when claude-usage-watch.py has never written one."""

    cache = config / "usage-watch-cache.json"
    try:
        data, read_at = json.loads(cache.read_text(encoding="utf-8")), cache.stat().st_mtime
    except (OSError, ValueError):
        raise NotMeasured("no usage reading is cached") from None

    def window(key: str) -> dict[str, Any]:
        value = data.get(key) if isinstance(data, dict) else None
        return value if isinstance(value, dict) else {}

    def share(key: str) -> float | None:
        value = window(key).get("utilization")
        return float(value) if isinstance(value, (int, float)) else None

    return [Account(config.name.lstrip("."), share("five_hour"), share("seven_day"),
                    epoch(window("seven_day").get("resets_at")), read_at)]


# ─── The pass ───────────────────────────────────────────────────────────────


def patrol(options: argparse.Namespace, now: float) -> dict[str, Any]:
    """Every source at once; one that fails becomes a line in ``not_measured``."""

    windows = tmux_windows()
    parts: list[tuple[str, str, Callable[[], Any]]] = []
    for config in config_dirs():
        parts.append(("listed", f"Claude Code sessions of {config.name.lstrip('.')}",
                      partial(claude_sessions, config, options, windows, now)))
        parts.append(("accounts", f"usage of {config.name.lstrip('.')}", partial(account, config)))
    for home in codex_homes():
        parts.append(("sessions", f"Codex threads of {home.name}", partial(codex_threads, home, options, now)))
    for repo in options.repo:
        parts.append(("queues", f"task queue of {repo.name}", partial(queues, repo)))
        parts.append(("branches", f"unpushed branches of {repo.name}", partial(unpushed, repo)))
        parts.append(("pull_requests", f"pull requests of {repo.name}", partial(pull_requests, repo)))
    for name in options.host:
        parts.append(("hosts", f"machine {name}", partial(host, name)))
    found: dict[str, Any] = {"schema": SCHEMA, "observed_at": now, "sessions": [], "queues": [], "branches": [],
                             "listed": [], "pull_requests": [], "hosts": [], "accounts": [], "not_measured": []}
    failed: set[str] = set()

    def collect(key: str, label: str, read: Callable[[], Any]) -> None:
        try:
            found[key].extend(read())
        except NotMeasured as why:
            failed.add(key)
            found[key].extend(why.found)
            found["not_measured"].append(f"{label}: {why}")
        except Exception as why:                        # one broken source never hides the others
            failed.add(key)
            found["not_measured"].append(f"{label}: {type(why).__name__}: {why}")

    with ThreadPoolExecutor(max_workers=max(1, min(16, len(parts)))) as pool:
        for (key, label, _), job in zip(parts, [pool.submit(part[2]) for part in parts]):
            collect(key, label, job.result)

    def ended() -> list[Session]:
        if "listed" in failed:
            raise NotMeasured("the list of live sessions is not complete")
        return ended_sessions({row.id for row in found["listed"]}, options, now)

    collect("sessions", "sessions that ended at work", ended)
    found["sessions"] = found.pop("listed") + found["sessions"]
    return found


# ─── Showing it ─────────────────────────────────────────────────────────────


def age(since: float | None, now: float) -> str:
    if since is None:
        return "?"
    minutes = max(0, int((now - since) / 60))
    if minutes < 120:
        return f"{minutes} min"
    return f"{minutes / 60:.1f} h" if minutes < 48 * 60 else f"{minutes // 1440} days"


def render(found: dict[str, Any], options: argparse.Namespace) -> str:
    now, sessions = found["observed_at"], found["sessions"]

    def count(*states: str) -> int:
        return sum(1 for s in sessions if s.state in states)

    head = datetime.datetime.fromtimestamp(now).astimezone().strftime("%m-%d %H:%M %Z")
    lines = [f"PATROL {head}: {len(sessions)} sessions. {count(*NEEDS_YOU)} need you, {count(FREE)} free, "
             f"{count(FINISHED)} finished, {count(OWN_JOB)} wait for their own job, {count(SILENT)} silent, "
             f"{count(WORKING)} working, {count(UNKNOWN)} unknown."]

    def block(title: str, rows: list[str]) -> None:
        if rows:
            lines.extend(["", title, *("  " + row for row in rows)])

    def listed(states: tuple[str, ...], at_least: float = 0, words: bool = True) -> list[str]:
        rows = sorted((s for s in sessions if s.state in states and (s.since is None or now - s.since >= at_least * 60)),
                      key=lambda s: s.since or 0)
        return [show_session(s, now, words) for s in rows]

    block("NEEDS YOU", listed(NEEDS_YOU))
    block(f"FREE for {options.idle_min:g} min or more: give work, or close", listed((FREE,), options.idle_min))
    block("FINISHED by its own word: check the result, then close", listed((FINISHED,)))
    block("SILENT in the middle of a turn", listed((SILENT,), words=False))
    block(f"WAITS FOR ITS OWN JOB for {options.quiet_min:g} min or more",
          listed((OWN_JOB,), options.quiet_min, words=False))
    block("UNKNOWN", listed((UNKNOWN,)))
    block("TASK QUEUES", [show_queue(q, now) for q in found["queues"]])
    recent = [b for b in found["branches"] if now - b.at < options.branch_hours * 3600]
    older = len(found["branches"]) - len(recent)
    rows = [f"{b.repo}  {b.name}  {age(b.at, now)}" for b in sorted(recent, key=lambda b: b.at)]
    block(f"ONLY ON THIS MACHINE: branches with a commit on no remote, last {options.branch_hours:g} h",
          rows + ([f"and {older} older"] if older else []))
    block("PULL REQUESTS, longest open first",
          [f"{p.repo} #{p.number}  {p.state} for {age(p.since, now)}, open {age(p.opened, now)}  {p.title[:70]}"
           for p in sorted(found["pull_requests"], key=lambda p: p.opened or 0)])
    block("MACHINES", [show_host(h) for h in found["hosts"]])
    block("ACCOUNTS", [show_account(a, now) for a in found["accounts"]])
    block("NOT MEASURED", found["not_measured"])
    return "\n".join(lines)


def show_session(row: Session, now: float, words: bool) -> str:
    name = f"{row.account}/{row.name}"
    place = f" [{row.where}]" if row.where and row.where.split(":")[-1] not in row.name else ""
    codex = " (Codex)" if row.runtime == "codex" else ""
    state = f"{row.state}: " if row.state in NEEDS_YOU else ""
    said = f'  said last: "{row.last_words}"' if words and row.last_words and row.state != CUT_OFF else ""
    return f"{name}{place}{codex}  {age(row.since, now)}  {state}{row.detail}{said}".rstrip()


def show_queue(row: Queue, now: float) -> str:
    gone = f" ({row.holders_gone} of a session that is gone)" if row.holders_gone else ""
    unread = f" (the oldest without a reader for {age(row.read_wait_since, now)})" if row.read_wait_since else ""
    return (f"{row.repo}  {row.ready} ready, {row.doing} in work{gone}, {row.to_review} finished and not accepted{unread}, "
            f"{row.not_seen_landed} accepted and not seen landed{'  FULL: ' + row.full if row.full else ''}")


def show_host(row: Host) -> str:
    memory = "memory unknown" if row.memory_free is None else f"memory {row.memory_free:.0%} free"
    over = f"  OVER: {', '.join(row.over)}" if row.over else ""
    return f"{row.name}  load {row.load_per_core:.1f} per core, {memory}, disk {row.disk_used:.0%} full{over}"


def show_account(row: Account, now: float) -> str:
    five = "5 hours not reported" if row.five_hour is None else f"5 hours {row.five_hour:.0f}%"
    week = "week not reported" if row.week is None else f"week {row.week:.0f}%"
    resets = f", resets in {(row.week_resets - now) / 86400:.1f} days" if row.week_resets and row.week_resets > now else ""
    near = "  NEAR ITS LIMIT" if (row.week or 0) >= 90 or (row.five_hour or 0) >= 85 else ""
    return f"{row.name}  {five}, {week}{resets}  (read {age(row.read_at, now)} ago){near}"


# ─── Command line ───────────────────────────────────────────────────────────


def read_config(path: Path, required: bool) -> dict[str, Any]:
    if not path.is_file():
        if required:
            raise ValueError(f"{path} does not exist")
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as why:
        raise ValueError(f"{path} is not readable JSON: {why}") from None
    known: dict[str, tuple[type, ...]] = {"repos": (list,), "hosts": (list,), "idle_min": (int, float),
                                          "quiet_min": (int, float), "finished": (str,)}
    if not isinstance(data, dict):
        raise ValueError(f"{path} must hold a JSON object")
    for key, value in data.items():
        if key not in known:
            raise ValueError(f"{path}: unknown key {key!r}; known: {', '.join(known)}")
        if isinstance(value, bool) or not isinstance(value, known[key]):
            raise ValueError(f"{path}: {key} has the wrong type")
    return data


def parse(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="What every agent session on this machine is doing.",
                                     epilog="Defaults: ~/.clade/patrol.json. Reads only; stops and starts nothing.")
    parser.add_argument("--repo", action="append", type=Path, metavar="PATH", help="a checkout to look at; repeatable")
    parser.add_argument("--host", action="append", metavar="NAME", help="a machine to look at over ssh; repeatable")
    parser.add_argument("--idle-min", type=float, help="list a free session from this many minutes (10)")
    parser.add_argument("--quiet-min", type=float, help="minutes without an event that count as silent (15)")
    parser.add_argument("--branch-hours", type=float, default=48, help="how recent an unpushed branch is listed (48)")
    parser.add_argument("--codex-hours", type=float, default=6, help="how recent a Codex thread is listed (6)")
    parser.add_argument("--ended-hours", type=float, default=12, help="how long a session that ended at work is listed (12)")
    parser.add_argument("--tail-mb", type=float, default=4, help="how much of each transcript's end to read (4)")
    parser.add_argument("--config", type=Path, help="instead of ~/.clade/patrol.json")
    parser.add_argument("--json", action="store_true", help="the same facts as JSON")
    options = parser.parse_args(argv)
    try:
        config = read_config(options.config or Path.home() / ".clade" / "patrol.json", options.config is not None)
        options.finished_re = re.compile(config["finished"], re.I | re.M) if config.get("finished") else None
    except (ValueError, re.error) as why:
        parser.error(str(why))
    options.repo = [p.expanduser().resolve() for p in options.repo or map(Path, config.get("repos", []))]
    options.host = options.host or [str(h) for h in config.get("hosts", [])]
    options.idle_min = config.get("idle_min", 10) if options.idle_min is None else options.idle_min
    options.quiet_min = config.get("quiet_min", 15) if options.quiet_min is None else options.quiet_min
    return options


def main(argv: list[str] | None = None) -> int:
    options = parse(sys.argv[1:] if argv is None else argv)
    if not shutil.which("claude") and not codex_homes():
        print("agent-patrol: neither Claude Code nor Codex was found on this machine", file=sys.stderr)
        return 2
    found = patrol(options, time.time())
    if options.json:
        print(json.dumps({key: [asdict(v) if hasattr(v, "__dataclass_fields__") else v for v in value]
                          if isinstance(value, list) else value for key, value in found.items()}, ensure_ascii=False))
    else:
        print(render(found, options))
    return 0


if __name__ == "__main__":
    sys.exit(main())
