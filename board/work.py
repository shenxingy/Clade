"""The owner's work list. A saved note is the task, so it cannot be lost between two writes."""
from __future__ import annotations

import re
import time

from .notes import OVER, RESULTS, first_reply_due, one_title
from .steps import reports

# Keep the note queue's priority within each group, including "first" and split notes.
GROUPS = {
    "asks": ("asking",),
    "working": ("doing",),
    "idle": ("new", "seen", "answered"),
    "finished": ("done", "reported", "kept"),
}
GROUP = {stage: group for group, stages in GROUPS.items() for stage in stages}


def _start(note: dict) -> float:
    if note["lane"] is None:
        return note["at"]
    since = note["since"]
    if note["state"] == "doing":
        # Progress from the same session keeps the start. A handoff changes it.
        for event in reversed(note["thread"]):
            if event["at"] < note["since"]:
                break
            if event["by"] == "us" and event["kind"] == "doing":
                if event["actor"] != note["lane"]:
                    break
                since = event["at"]
    return since


def _sentence(text: str) -> str:
    return re.split(r"(?<=[。！？])|(?<=[.!?])\s", one_title(text), maxsplit=1)[0]


def work(notes: list[dict], cards: list[dict], lanes: dict | None) -> list[dict]:
    """Only a direct link from the latest question can advance its task on a card event.

    A writer's private handle stays off the page. Use only a session already visible on this
    board or a public assignment on the linked card. Never join two items by similar words.
    """
    now = time.time()
    by_id = {c["id"]: c for c in cards}
    windows = lanes.get("lanes") if isinstance(lanes, dict) else None
    if not isinstance(windows, list):
        windows = []
    visible = {x["name"] for x in windows if isinstance(x, dict) and isinstance(x.get("name"), str)}
    rows = {group: [] for group in GROUPS}
    steps = reports() if notes else {}
    for note in notes:
        stage = note["state"]
        if stage in OVER:
            continue
        if stage in RESULTS and now - note["since"] >= 86400:
            continue
        since = _start(note)
        if note["lane"] is None:
            stage = "new"
        question = None
        who = note["lane"] if stage not in ("new", "seen") and note["lane"] in visible else None
        last = next((e for e in reversed(note["thread"]) if e["kind"] != "first"), None)
        report = last
        detail = last["text"] if last and last["kind"] in ("asking", "doing", "done", "kept") else None
        card = by_id.get(last["card"]) if last and last["kind"] == "asking" else None
        if card and card["state"] != "closed":
            who = card.get("lane") or who
            if card["state"] == "open":
                question, detail = card["id"], card["title"]
            elif card["done"] or card["taken"]:
                report = event = card["done"] or card["taken"]
                stage = "reported" if card["done"] else "doing"
                since = event["at"]
                who, detail = event["actor"], event["text"]
            elif card["answer"]:
                since = card["answer"]["at"]
                stage, detail = "answered", card["answer"]["label"]
        elif stage != "asking" and last and last["kind"] == "asking":
            detail = None
        step = None
        if report and stage in ("doing", "done", "reported"):
            current = steps.get((f"note-{note['id']}", report["actor"]))
            if current and current[0] >= report["at"]:
                step = current[1]
        group = GROUP[stage]
        rows[group].append({"note": note["id"], "title": note.get("title") or _sentence(note["text"]),
                            "since": since, "late": first_reply_due(note, now), "card": question,
                            "group": group, "stage": stage, "step": step, "who": who,
                            "detail": one_title(detail) if detail else None})
    return [row for group in rows.values() for row in group]
