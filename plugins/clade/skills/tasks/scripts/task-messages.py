#!/usr/bin/env python3
"""Send local agent messages and list questions that still need an explicit answer.

Shares the correction detector's append lock, location and agent_message rows.
Observations are data only. No model, session control, network or queue updates.
"""

from __future__ import annotations

import argparse
from contextlib import ExitStack, contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import uuid

from redact import redact

KINDS = ("order", "question", "answer", "refusal", "result", "correction")
STEPS = ("editing", "checking", "on_dev", "live")
STORE = Path(".local/state/clade/orchestration/messages.jsonl")
NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}")
PANE = re.compile(r"%(?:0|[1-9][0-9]*)")
MAX_LINE = 65536


class MessageError(Exception):
    pass


def identifier(value):
    if not NAME.fullmatch(value) or redact(value)[1]:
        raise argparse.ArgumentTypeError("expected a non-secret identifier of 1–128 letters, digits, dots, _ or -")
    return value


@contextmanager
def opened(path, *, write, store=False):
    """Walk without following links. Check the descriptor before any read or write."""
    if not path.is_absolute() or ".." in path.parts or not path.name:
        raise MessageError("use an absolute log path without ..")
    root = Path.home() if store else Path(path.anchor)
    directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in path.parent.relative_to(root).parts:
            if store and write:
                try:
                    os.mkdir(part, 0o700, dir_fd=directory)
                except FileExistsError:
                    pass
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory)
            os.close(directory)
            directory = child
        info = os.fstat(directory)
        if store and (info.st_uid != os.getuid() or info.st_mode & 0o077):
            raise MessageError("the orchestration directory must be private")
        flags = os.O_RDWR | os.O_APPEND if write else os.O_RDONLY
        if store and write:
            flags |= os.O_CREAT
        fd = os.open(path.name, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600, dir_fd=directory)
    finally:
        os.close(directory)
    with os.fdopen(fd, "r+b" if write else "rb", buffering=0) as stream:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1
                or stat.S_IMODE(info.st_mode) != 0o600):
            raise MessageError("expected an owned, single-link regular file with mode 0600")
        yield stream


def check_answer(row, records, answered):
    target = row["reply_to"]
    question = records.get(target)
    if (row["kind"] != "answer" or row["kind_source"] != "declared"
            or not question or question["kind"] != "question"
            or (question["from"], question["to"]) != (row["to"], row["from"])
            or question["task"] != row["task"] or question.get("project") != row.get("project")):
        raise MessageError("answer must name a matching question, reverse its route and use the same project and task")
    if target in answered:
        raise MessageError("question already answered")


def replay(stream):
    records, answered = {}, set()
    # A hook observation has no id. Bind its handle to the exact bytes and
    # position, so two otherwise identical questions remain independent.
    with os.fdopen(os.dup(stream.fileno()), "rb") as reader:
        for number, line in enumerate(iter(lambda: reader.readline(MAX_LINE + 1), b""), 1):
            try:
                if not line.endswith(b"\n") or len(line) > MAX_LINE:
                    raise ValueError
                row = json.loads(line)
                if (not isinstance(row, dict) or row["type"] != "agent_message" or row["kind"] not in KINDS
                        or row["kind_source"] not in ("declared", "inferred")
                        or ("step" in row and row["step"] not in STEPS)
                        or not isinstance(row["private"], bool) or not isinstance(row["timestamp"], str)
                        or any(row[k] is not None and not isinstance(row[k], str)
                               for k in ("from", "to", "task", "text", "session_id"))):
                    raise ValueError
                if row["private"]:
                    row["text"] = None
                if "message_id" not in row:
                    row["message_id"] = f"relay-{number}-{hashlib.sha256(line).hexdigest()[:24]}"
                key = row["message_id"]
                if not isinstance(key, str) or not NAME.fullmatch(key) or key in records:
                    raise ValueError
                if row.get("reply_to") is not None:
                    check_answer(row, records, answered)
                    answered.add(row["reply_to"])
                records[key] = row
            except (KeyError, ValueError, TypeError, RecursionError, MessageError):
                raise MessageError(f"invalid message at line {number}, check the log before continuing") from None
    return records, answered


def inbox_records():
    try:
        with opened(Path.home() / STORE, write=False, store=True) as stream:
            fcntl.flock(stream, fcntl.LOCK_SH)
            return replay(stream)
    except FileNotFoundError:
        return None


def read(args):
    records, answered = inbox_records() or ({}, set())
    return [row for key, row in records.items()
            if row["from" if args.sent else "to"] == args.mine
            and (not args.task or args.task == row["task"])
            and (not args.project or args.project == row.get("project"))
            and (not args.unanswered or (row["kind"] == "question" and key not in answered))]


def close_check(args):
    """A snapshot for a human decision. Missing evidence is never a zero."""
    snapshot = json.load(sys.stdin)
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("lanes"), list):
        raise MessageError("expected an object with a lanes list")
    protected = snapshot.get("protected_panes")
    if not isinstance(protected, list) or any(not isinstance(p, str) or not PANE.fullmatch(p) for p in protected):
        raise MessageError("supply protected_panes as a list of pane IDs")
    rows = snapshot["lanes"]
    for key in ("lane", "pane", "session_id"):
        seen = set()
        for row in rows:
            if not isinstance(row, dict):
                raise MessageError("expected a lane record")
            value = row.get(key)
            if key == "session_id" and value is None:
                continue
            if not isinstance(value, str) or (key == "pane" and not PANE.fullmatch(value)):
                raise MessageError(f"invalid {key}")
            if key != "pane":
                identifier(value)
            if value in seen:
                raise MessageError(f"duplicate {key}")
            seen.add(value)
    inbox = inbox_records()
    records, answered = inbox or ({}, set())
    waiting = {who for key, row in records.items() if row["kind"] == "question" and key not in answered
               for who in (row["from"], row["to"])}
    # Never recommend retiring both sides of a handover in the same batch.
    successors = {d["successor"] for row in rows if isinstance(row.get("duties"), list)
                  for d in row["duties"] if isinstance(d, dict) and isinstance(d.get("successor"), str)}
    result = []
    for row in rows:
        lane = row["lane"]
        reasons = []
        if row["pane"] in protected or row.get("managed") is not True:
            reasons.append("protected")
        if not row.get("session_id"):
            reasons.append("unknown session")
        for key, required in (("idle", True), ("accepted", True), ("dialog", False)):
            if row.get(key) is not required:
                reasons.append(f"{key} unknown" if type(row.get(key)) is not bool else
                               {"idle": "busy", "accepted": "not accepted", "dialog": "dialog"}[key])
        for key in ("jobs", "questions", "unpushed", "unread"):
            n = row.get(key)
            if type(n) is not int or n < 0:
                reasons.append(f"{key} unknown")
            elif n:
                reasons.append(f"{key} {n}")
        if inbox is None and not args.inbox_unused:
            reasons.append("typed inbox missing")
        if lane in waiting:
            reasons.append("unanswered typed question")
        if lane in successors:
            reasons.append("receiving a duty")
        duties = row.get("duties")
        if not isinstance(duties, list):
            reasons.append("duties unknown")
        else:
            for duty in duties:
                successor = duty.get("successor") if isinstance(duty, dict) else None
                if (not isinstance(successor, str) or not NAME.fullmatch(successor)
                        or successor == lane or duty.get("accepted") is not True):
                    reasons.append("duty without confirmed successor")
                    break
        result.append({"lane": lane, "pane": row["pane"], "session_id": row.get("session_id"),
                       "decision": "hold" if reasons else "review", "reasons": reasons})
    return result


def private_context(session):
    """Check both the current and declared project, including their ancestors."""
    projects = {Path.cwd().resolve()}
    if os.environ.get("CLAUDE_PROJECT_DIR"):
        projects.add(Path(os.environ["CLAUDE_PROJECT_DIR"]).resolve())
    if any((parent / ".claude/conversation-mode").exists()
           for project in projects for parent in (project, *project.parents)):
        return True
    home = Path.home()
    configs = [home / ".claude", *(home / ".claude-profiles").glob("*")]
    if os.environ.get("CLAUDE_CONFIG_DIR"):
        configs.append(Path(os.environ["CLAUDE_CONFIG_DIR"]))
    for config in configs:
        if session and (config / "private-sessions" / session).exists():
            return True
        listing = config / "private-projects"
        if listing.exists() or listing.is_symlink():
            if not listing.is_file():
                return True
            for line in listing.read_text(encoding="utf-8").splitlines():
                entry = Path(line.strip())
                if entry.is_absolute() and any(p.is_relative_to(entry.resolve()) for p in projects):
                    return True
    return False


def new_message(args):
    if (args.kind == "answer") != bool(args.reply_to):
        raise MessageError("only answers take --reply-to and every answer needs it")
    if not args.task and not args.reply_to:
        raise MessageError("provide --task for a new message")
    if args.id.startswith("relay-"):
        raise MessageError("the relay- prefix is reserved for observations")
    session = os.environ.get("CLAUDE_CODE_SESSION_ID") or os.environ.get("CODEX_THREAD_ID")
    if session:
        identifier(session)
    if os.environ.get("CLAUDE_CODE_SESSION_ID") and os.environ.get("CODEX_THREAD_ID"):
        raise MessageError("ambiguous session, keep only the active runtime's session variable")
    try:
        private = args.private or private_context(session)
    except (OSError, UnicodeError, RuntimeError, ValueError):
        # Like the relay hook, retain only routing if privacy is uncertain.
        private = True
    raw = sys.stdin.buffer.read(4 * 4096 + 2)
    body = raw.decode("utf-8").removesuffix("\n")
    if not body.strip() or len(body) > 4096:
        raise MessageError("send 1–4096 characters on standard input")
    return {"type": "agent_message",
            **({"step": args.step} if args.step else {}),
            "from": args.sender, "to": args.to, "task": args.task, "project": args.project,
            "session_id": session, "kind": args.kind, "kind_source": "declared",
            "message_id": args.id, "reply_to": args.reply_to, "private": private,
            "text": None if private else redact(body)[0]}


def append(stream, data):
    if stream.write(data) != len(data):
        raise MessageError("incomplete append, check the log before continuing")
    os.fsync(stream.fileno())


def mirror(log, row, retry):
    """One physical line per message. A retry can repair a missed text append."""
    step = " step=" + row["step"] if "step" in row else ""
    reply = " reply-to=" + row["reply_to"] if row["reply_to"] else ""
    body = json.dumps(row["text"], ensure_ascii=False) if not row["private"] else "[private]"
    # Preserve one physical line even for readers using Unicode splitlines().
    body = body.replace("\u0085", "\\u0085").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    line = (f'{row["timestamp"]} | {row["from"]} {row["kind"]} to {row["to"]} | '
            f'project={row["project"] or "-"} task={row["task"] or "-"} id={row["message_id"]}{reply}{step} | {body}\n').encode()
    if retry:
        with os.fdopen(os.dup(log.fileno()), "rb") as reader:
            for existing in reader:
                if existing == line:
                    return
                if existing == line[:-1]:
                    # Only the terminator was lost. Finish the same row.
                    append(log, b"\n")
                    return
    end = log.seek(0, os.SEEK_END)
    prefix = b"\n" if end and os.pread(log.fileno(), 1, end - 1) != b"\n" else b""
    append(log, prefix + line)


def send(args):
    row = new_message(args)
    with ExitStack() as stack:
        stream = stack.enter_context(opened(Path.home() / STORE, write=True, store=True))
        log = None
        if args.log is not None:
            log = stack.enter_context(opened(Path(args.log), write=True))
            if os.path.samestat(os.fstat(log.fileno()), os.fstat(stream.fileno())):
                raise MessageError("the text log must be separate from messages.jsonl")
        fcntl.flock(stream, fcntl.LOCK_EX)
        records, answered = replay(stream)
        # Replying to a private or legacy question must not publish its
        # contents through a quote in either file, including on retry.
        if args.reply_to and records.get(args.reply_to, {}).get("private"):
            row.update(private=True, text=None)
        existing = records.get(args.id)
        if existing:
            # A replacement session repairs the original send. Keep its
            # recorded session and timestamp, and require identical content.
            if (existing.get("step") != row.get("step")
                    or any(existing.get(k) != v for k, v in row.items() if k != "session_id")):
                raise MessageError("message id already used for another message")
            row = existing
        else:
            if args.reply_to:
                check_answer(row, records, answered)
            # Order timestamps inside the same lock as the hook and other senders.
            row["timestamp"] = datetime.now(timezone.utc).isoformat()
            data = (json.dumps(row, ensure_ascii=False) + "\n").encode()
            if len(data) > MAX_LINE:
                raise MessageError("encoded message too large")
            append(stream, data)
        if log:
            try:
                fcntl.flock(log, fcntl.LOCK_EX)
                mirror(log, row, bool(existing))
            except (OSError, MessageError):
                raise MessageError(f"message saved, text log uncertain. Retry with --id {args.id}") from None
    return {"message_id": args.id, "duplicate": bool(existing), "mirrored": bool(args.log), "private": row["private"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    post = actions.add_parser("send", help="read the message from stdin and append it to the local inbox")
    post.add_argument("--from", dest="sender", required=True, type=identifier)
    post.add_argument("--to", required=True, type=identifier)
    post.add_argument("--kind", choices=KINDS, required=True)
    post.add_argument("--step", choices=STEPS, help="current task step, only when explicitly reported")
    post.add_argument("--id", default=uuid.uuid4().hex, type=identifier, help="reuse this id on retry")
    post.add_argument("--reply-to", type=identifier, help="exact question id, required for answers")
    post.add_argument("--private", action="store_true", help="withhold the body in both files")
    post.add_argument("--log", default=os.environ.get("CLADE_MESSAGE_LOG"), help="also append to this existing private text log")
    check = actions.add_parser("close-check", help="list holds from a JSON snapshot on stdin, never change a session")
    check.add_argument("--inbox-unused", action="store_true",
                       help="confirm this account has never used typed messages, still check any existing file")
    inbox = actions.add_parser("read", help="print a JSON list, oldest first")
    inbox.add_argument("--mine", required=True, type=identifier, help="recipient name")
    inbox.add_argument("--sent", action="store_true", help="instead list messages I sent")
    inbox.add_argument("--unanswered", action="store_true", help="only questions without a matching answer")
    for command in (post, inbox):
        command.add_argument("--task", type=identifier)
        command.add_argument("--project", type=identifier)
    args = parser.parse_args()
    try:
        if args.action == "close-check":
            result = close_check(args)
        else:
            result = send(args) if args.action == "send" else read(args)
        print(json.dumps(result, ensure_ascii=False))
    except (json.JSONDecodeError, RecursionError):
        parser.error("invalid snapshot")
    except (MessageError, argparse.ArgumentTypeError) as exc:
        parser.error(str(exc))
    except (OSError, UnicodeError):
        parser.error("check UTF-8 input, private log paths, permissions and available space")


if __name__ == "__main__":
    main()
