"""Tell the lead that the owner said something: one appended line per event.

The line goes through the outbox, so an answer that was saved while the folder
could not be written is told later and is never lost. A crash between the write
and the mark can tell the lead twice; it can not tell them never.
"""
from __future__ import annotations

import fcntl
import json
import os
import re
from datetime import datetime

from . import extra
from .config import Config, SettingsError, time_zone
from .notes import Notes, one_title
from .store import Store, owner_only

# The words of a line that differ from place to place; `extra.LOG_WORDS` may replace them.
WORDS = {
    "zone": "",  # behind each time, " UTC"
    "for": "",  # whom the line is for, " FOR somebody"
    "who": "",  # who spoke, "NAME "
    "private card": "private card",
    "nothing said": "nothing was said about what is left",
    "still asks": "is still open",
    "if answered": "if the words answer it",
}


def one_line(text: str | None) -> str:
    """A comment must not be able to start a second line in the shared log."""
    return re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f\u0085\u2028\u2029]+", " ", text or "")).strip()


def words() -> dict[str, str]:
    new = extra.load().LOG_WORDS
    if unknown := set(new) - set(WORDS):
        raise SettingsError(f"LOG_WORDS: no such words: {', '.join(sorted(unknown))}")
    return {**WORDS, **new}


def stamp(ts: float) -> str:
    """The time as it stands in the log and in what the commands print."""
    return datetime.fromtimestamp(ts, time_zone()).strftime("%m-%d %H:%M") + words()["zone"]


def line_for(event: dict) -> str:
    w = words()
    card = json.loads(event["card_body"])
    when = stamp(event["at"])
    if owner_only(event["card"]):
        verb = "ANSWERED" if event["kind"] == "answer" else "COMMENTED"
        attached = "with words " if event["kind"] == "answer" and event["text"] else ""
        return (f"{when}, board{w['for']}: {w['who']}{verb} {w['private card']} {event['card']} "
                f"{attached}(event {event['id']}). Check the private answer before proceeding.\n")
    title = one_line(card.get("title"))
    # His words stand in quotes, so that they can not read as a note of the writer.
    said = json.dumps(one_line(event["text"]), ensure_ascii=False) if event["text"] else "no comment"
    if event["kind"] == "answer":
        read = f" --read {event['id']}" if event["text"] else ""
        if event["text"]:
            said = f"with words {said}"
        what = (f"{w['who']}ANSWERED {event['card']}: {one_line(event['label'])} [{event['choice']}], {said} "
                f"(answer {event['id']}; board take {event['card']} --answer {event['id']} --lane YOU{read})")
    elif event["choice"]:
        left = f"what is left {said}" if event["text"] else w["nothing said"]
        what = f"{w['who']}DID PART OF {event['card']}, the card stays open: {left}"
    else:
        what = f"{w['who']}COMMENTED {event['card']}: {said}"
    notes = json.loads(event["notes"])  # the lane writes there, and has to name this answer
    for_note = f" (from {', '.join(f'note #{n}' for n in notes)}: board note say N ... --answer {event['id']})" if notes else ""
    return f"{when}, board{w['for']}: {what} (question: {title}){for_note if event['kind'] == 'answer' else ''}\n"


def note_line(event: dict) -> str:
    """One of his notes, or what he did with one. `--read` is the event this line tells of."""
    w = words()
    when = stamp(event["at"])
    number = f"#{event['note']}"
    say = f"board note say {event['note']} --read {event['id']} --state"
    said = json.dumps(one_line(event["text"]), ensure_ascii=False)
    title = f" (note: {one_title(event['note_text'])})"
    still = "".join(
        f" (card {c} {w['still asks']}, for {' and '.join(f'note #{n}' for n in event['others'][c])} too: leave it open)" if event["others"][c]
        else f" (card {c} {w['still asks']}{', ' + w['if answered'] if event['kind'] == 'reply' else ''}: board card close {c} --why WHY)"
        for c in event["open_cards"])
    what = {
        "note": f"{w['who']}NOTED {number}: {said} ({say} seen --lane YOU)",
        "reply": f"{w['who']}REPLIED {number}: {said} ({say} STATE --lane YOU){title}{still}",
        "first": f"{w['who']}PUT {number} FIRST{title}",
        "drop": f"{w['who']}DROPPED {number}: not to be done any more, stop{title}{still}",
    }[event["kind"]]
    return f"{when}, board{w['for']}: {what}\n"


_told: dict[str, set[int]] = {}  # per outbox, the events this process has written


_pending: dict[tuple[str, int], tuple[str, str]] = {}  # only until the mark succeeds


def append(cfg: Config, data: bytes) -> None:
    """One write at the end of the log. Nothing that stands there is touched."""
    # A log that the settings name is somebody else's file too: when it is not there, it is not made, and the line waits.
    fd = os.open(cfg.log_path, os.O_RDWR | os.O_APPEND | (0 if cfg.named_log else os.O_CREAT), 0o600)
    try:
        size = os.fstat(fd).st_size
        if size and os.pread(fd, 1, size - 1) != b"\n":  # somebody's last line is still open
            data = b"\n" + data
        if os.write(fd, data) != len(data):
            raise OSError("short write to the log")
        os.fsync(fd)
    finally:
        os.close(fd)


def deliver(store: Store, cfg: Config) -> int:
    """Append every untold event; stop at the first failure and keep the rest.

    One teller at a time, across threads and processes: two of them would read
    the same untold event and write it twice.
    """
    sent = 0
    # The cards and the notes count their events apart, so each has its own outbox and its own marks.
    boxes = ((str(store.path), store, line_for), (f"{store.path} notes", Notes(store), note_line))
    with open(cfg.data_dir / "tell.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for name, box, line in boxes:
            told = _told.setdefault(name, set())
            for event in box.unsent():
                key = name, event["id"]
                if event["id"] not in told:
                    data = line(event).encode()
                    route = getattr(extra.load(), "deliver_card", None) if box is store else None
                    if route:
                        _pending[key] = route(store, cfg, event, data)
                    else:
                        append(cfg, data)
                    told.add(event["id"])
                    sent += 1
                # Already written but the mark failed? Only the mark is owed.
                box.mark_sent(event["id"], *_pending.get(key, ()))
                _pending.pop(key, None)
    return sent
