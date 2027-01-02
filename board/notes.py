"""Notes: what he drops on the board. One note is one thread with a number and a state.

Rules this file keeps, on top of those of store.py:
* `notes`, `note_events` and `note_requests` are append-only. His words are never edited, and no
  state is stored: it is worked out from the events at each reading (`_story`).
* A pile is saved as a whole and in its order, or not at all.
* One request id brings one thing, however often it is sent (`note_requests`).
* A lane names the newest event it has read. Whoever has not read his last words is refused.
* We never put words in his mouth: a note that is split off is a piece cut out of his own text.
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
import unicodedata
from typing import Any, Collection, Sequence

from .language import say
from .store import MAIL_RE, MAX_TEXT, REQUEST_RE, Refused, Store

HIS = ("reply", "first", "drop", "ok")
SAYS = ("seen", "doing", "asking", "done", "kept")  # what a lane may say, and the state it brings
WAITS = ("new", "seen")  # in the line, not begun
RESULTS = ("done", "kept")  # what the tab Notes counts; one that asks is counted with the questions, once
OVER = ("closed", "withdrawn")
# In which states a press of his has a meaning.
PRESS = {"first": WAITS, "drop": (*WAITS, "doing", "asking"), "ok": ("done", "kept")}
MAX_ITEMS, MAX_PILE = 50, 16_000
TITLE = 60
# A plain request to click can outlive the choice. A linked request follows the card instead.
CLICK = re.compile(
    r"(?:等(?:待)?你|请(?:你)?|需要你|麻烦你|要你|你得|你去|[还就]差你).{0,16}?"
    # 点 can belong to a time (两点), an adverb (早点, 快点) or another word (重点).
    r"(?:点击|点开(?:这张|那张)?卡|(?<![零一二两三四五六七八九十几\d早晚慢有重地优缺观])(?<![^尽]快)点"
    r"(?:一下|开|个|同意|确认|这|那|卡|批准|选|了|[「『“‘\"'\s]|$)"
    r"|(?:(?<!办)卡片?|问题)(?:[上里]的?|的)?(?:[做作](?:出|个|一个)?)?(?:选(?!了|好)|确认|批准|答复|决定))"
    # “要你点选的消息” describes a message. Keep looking for an actual request in the same clause.
    r"(?!的(?:消息|提醒|通知))"
    r"|等(?:待)?(?:这张|那张)?卡片?(?:[上里]的?|的)?(?:确认|答复|回复|选择|批准|通过|被点|$)"
    r"|^\s*(?:点击|点一下|点开|去点)(?:卡|这|那|同意|确认|批准)"
    # Look for the object of "press" and distinguish a pending decision from a card in the mail.
    r"|\b(?:please |you (?:need|have) to |waiting for (?:you to |your )?|need you to )"
    r"(?:(?:click|tap)\b|press (?:the )?"
    r"(?:(?:\w+ ){0,2}button\b|(?:approve|confirm|ok|yes|no|accept|reject|submit|continue)\b|[\"'“‘]))"
    r"|\bwaiting for (?:(?:a|the|your) )?card"
    r"(?: (?:choice|answer|approval|decision|selection|to be (?:approved|answered|confirmed|clicked))\b|\s*$)"
    r"|\b(?:click|tap|press) (?:on )?(?:this |that |the )?card\b", re.I,
)
NEGATED = re.compile(r"(?:不用|无需|不必|不要|不需要|不再|不等|别点|no need|don't|do not|no longer)", re.I)
UNREAD_FOR, DOING_FOR = 15 * 60, 4 * 3600  # seconds without news from us before `stale` names a note
# What may stand in front of a line of a list: a dash or a point, a number, a box. The number is no word when a lane
# splits a note, unless a figure follows it: "2、3 号服务器" are two servers.
MARK = re.compile(r"(?:[-*+•·●]\s*)?(?:(?:[0-9]{1,3}[.、)）]|[(（][0-9]{1,3}[)）])(?!\s*[0-9])\s*)?(?:\[[ xX]?\]\s*)?")
ITEM = ("id", "text", "at", "request_id", "from", "into", "state", "since", "unread", "place", "say", "card", "picks",
        "can", "last", "thread")
EVENT = ("id", "kind", "by", "text", "at", "link", "card", "request_id")


# ─── What leaves this file ───────────────────────────────────────────


def event_for_page(e: dict, *more: str) -> dict:
    return {k: e[k] for k in (*EVENT, *more)}


def for_page(item: dict, *more: str) -> dict:
    """One note as he sees it: which lane wrote is not told."""
    return {**{k: item[k] for k in ITEM}, **({"title": item["title"]} if "title" in item else {}), "say": item["say"] and event_for_page(item["say"], *more),
            "thread": [event_for_page(e, *more) for e in item["thread"]]}


def for_lane(item: dict) -> dict:
    """The same with `lane`, the one that wrote last, `answer`, the choice of his that none of us has written
    after, and the `actor` of each event."""
    return {**for_page(item, "actor"), "lane": item["lane"], "answer": item["answer"]}


def to_read(item: dict) -> str:
    """How a lane says that it has read all of this note."""
    return f"--read {item['last']}" + (f" --answer {item['answer']}" if item["answer"] else "")


def asks_for_click(text: str) -> bool:
    return any(CLICK.search(part) and not NEGATED.search(part) for part in re.split(r"[，。！？,;；.!?\n]", text))


def one_title(text: str) -> str:
    return re.sub(r"[\x00-\x20\x7f\s]+", " ", text).strip()[:TITLE]


def results_to_read(items: list[dict]) -> int:
    return sum(i["state"] in RESULTS for i in items)


def by_card(items: list[dict]) -> dict[str, list[int]]:
    """For each card the numbers of the notes that asked with it."""
    out: dict[str, set[int]] = {}
    for i in items:
        for e in i["thread"]:
            if e["card"]:
                out.setdefault(e["card"], set()).add(i["id"])
    return {card: sorted(numbers) for card, numbers in out.items()}


def still_asks(item: dict, card: str) -> bool:
    """The question that this note asked with the card still stands: the note is not over, and he has said nothing on it
    since. The page has the same rule in from(), static/notes.js."""
    asked = max(e["id"] for e in item["thread"] if e["card"] == card)
    return item["state"] not in OVER and not any(e["kind"] == "reply" and e["id"] > asked for e in item["thread"])


def asking_with(items: list[dict]) -> dict[str, list[int]]:
    """For each card that still asks him the notes that may not lose it: those whose question it still is, and those on
    which he said something that nobody has read yet, for his words may not answer it."""
    out: dict[str, list[int]] = {}
    for i in sorted(items, key=lambda i: i["id"]):
        for c in i["open_cards"]:
            if i["unread"] or still_asks(i, c):
                out.setdefault(c, []).append(i["id"])
    return out


def first_reply_due(note: dict) -> float | None:
    """A later message by the owner neither answers the first one nor restarts its clock."""
    return note["at"] + 30 * 60 if note["state"] not in OVER and note["lane"] is None else None


def overdue_receipts(db: sqlite3.Connection, now: float) -> list[tuple[int, float]]:
    """Numbers and original times only, for a reminder on a read-only snapshot."""
    return [(i["id"], i["at"]) for i in _read(db) if (due := first_reply_due(i)) is not None and due <= now]


def stale(items: list[dict], now: float) -> list[tuple[str, int, dict]]:
    """(why, minutes, note) for each note that has had no news from us for too long, and with `card` for each one that
    is over or answered in words while a card it asked with still asks him and no note needs that card any more;
    `open_cards` are then those to take back."""
    out = []
    asked = asking_with(items)
    for i in items:
        left = [c for c in i["open_cards"] if c not in asked]
        late = []
        if i["unread"]:
            late.append(("unread", i["unread_since"], UNREAD_FOR, i))
        elif i["state"] == "doing":
            late.append(("doing", [e["at"] for e in i["thread"] if e["by"] == "us"][-1], DOING_FOR, i))
        if left:
            ended = i["since"] if i["state"] in OVER else [e["at"] for e in i["thread"] if e["kind"] == "reply"][-1]
            late.append(("card", ended, UNREAD_FOR, {**i, "open_cards": left}))
        out += [(why, int((now - since) // 60), note) for why, since, most, note in late if now - since > most]
    return out


# ─── A piece of his words ────────────────────────────────────────────


def blank(text: str) -> bool:
    """Nothing in it that he could see: only white space, control and format characters. The page has the same rule."""
    return all(unicodedata.category(c) in ("Cc", "Cf", "Zs", "Zl", "Zp") for c in text)


def _mark(line: str) -> int:
    """How far the white space and the list mark at the beginning of a line go; 0 when nothing else would be left."""
    start = len(line) - len(line.lstrip())
    end = start + MARK.match(line[start:]).end()
    return 0 if blank(line[end:]) else end


def _flat(text: str) -> tuple[str, list[int]]:
    """The text with each run of white space as one space, and where each character of it stood."""
    out: list[str] = []
    at: list[int] = []
    for i, c in enumerate(text):
        if c.isspace():
            if out and out[-1] == " ":
                continue
            c = " "
        out.append(c)
        at.append(i)
    return "".join(out), at


class _Words:
    """All he wrote on one note, and which of it stands in a note of its own already."""

    def __init__(self, texts: list[str]) -> None:
        self.texts = texts
        self.flat = [_flat(t) for t in texts]
        self.gone: list[set[int]] = [set() for _ in texts]

    def _places(self, piece: str) -> list[tuple[int, int, int]]:
        want, found = _flat(piece)[0], []
        for n, (flat, at) in enumerate(self.flat):
            i = flat.find(want)
            while i >= 0:
                found.append((n, at[i], at[i + len(want) - 1] + 1))
                i = flat.find(want, i + 1)
        return found

    def cut(self, piece: str) -> str | None:
        """The piece as he wrote it, line breaks included, or None. A place not cut yet goes first."""
        found = self._places(piece.strip())
        if not found:
            return None
        n, start, end = next((f for f in found if not self.gone[f[0]] & set(range(f[1], f[2]))), found[0])
        self.gone[n].update(range(start, end))
        return self.texts[n][start:end]

    def left(self) -> list[str]:
        """What stands in no note of its own, line by line. Only letters, figures and characters count, and never the
        number in front of a line alone."""
        out = []
        for text, gone in zip(self.texts, self.gone, strict=True):
            for m in re.finditer(r"[^\n]+", text):
                if any(text[i].isalnum() and i not in gone for i in range(m.start() + _mark(m[0]), m.end())):
                    rest = "".join("\0" if i in gone else text[i] for i in range(*m.span()))
                    out.append(" … ".join(p.strip() for p in rest.split("\0") if any(c.isalnum() for c in p)))
        return out


# ─── The state of a note, from its events ────────────────────────────


def _picked(card: dict) -> list[dict]:
    """His answers on a card, the oldest first. The last one stands."""
    return [*card["changed_from"], *([card["answer"]] if card["answer"] else [])]


def _story(note: sqlite3.Row, events: list[dict], cards: dict[str, dict]) -> dict:
    """Go through the events once: `state`, `since`, `unread_since`, and the `press` that puts it first.

    What he chooses on a card this note asked with is said on the note too, at its own time, like a reply.
    """
    n = {"state": "new", "since": note["at"], "unread_since": note["at"], "press": note["press"]}
    began = None  # when the work began that a question of ours has interrupted
    card = None   # the card it waits for, when it is one
    named: set[str] = set()
    coming: list[tuple[float, str, bool]] = []  # on those cards: (when, which, an answer or taken back)

    def to(state: str, at: float) -> None:
        nonlocal began
        if n["state"] != state:
            if state == "asking":
                began = n["since"] if n["state"] == "doing" else None
            goes_on = state == "doing" and n["state"] == "asking" and began is not None
            n["state"], n["since"] = state, began if goes_on else at
        if state in ("done", "kept", *OVER):
            n["press"] = None

    def back(at: float) -> None:
        """Our question is over: the note stands where it stood before it."""
        to("doing" if began is not None else "seen", at)

    def heard(at: float, which: str | None = None) -> None:
        """His words, or his choice on the card `which`. A choice answers its own card alone: a newer question still waits."""
        if n["unread_since"] is None:
            n["unread_since"] = at
        if n["state"] == "asking":
            if which is None or which == card:
                back(at)
        elif n["state"] not in (*WAITS, "doing"):
            to("seen", at)

    for e in [*events[1:], None]:
        while coming and (e is None or coming[0][0] <= e["at"]):  # it stands before this event
            at, which, answered = coming.pop(0)
            if answered and n["state"] != "withdrawn":  # what he called off, only his words on it bring back
                heard(at, which)
            elif not answered and n["state"] == "asking" and which == card:
                back(at)
        if e is None:
            break
        kind, at = e["kind"], e["at"]
        if kind == "first":
            n["press"] = e["id"]
        elif kind == "reply":
            heard(at)
        else:
            n["unread_since"] = None
            if kind == "asking":
                card = e["card"]
                if card and card in named and (any(a["at"] <= at for a in _picked(cards[card]))
                                               or (cards[card]["closed_at"] or float("inf")) <= at):
                    # A legacy reminder sent after a decision cannot open the same question again.
                    continue
                if card and card not in named:
                    named.add(card)
                    c = cards[card]
                    coming += [(a["at"], card, True) for a in _picked(c)]
                    if not c["answer"] and c["closed_at"] is not None:
                        coming.append((c["closed_at"], card, False))
                    coming.sort(key=lambda x: x[0])
            if kind == "split":
                kind = "closed" if e["closes"] else "seen" if n["state"] == "new" else n["state"]
            to({"drop": "withdrawn", "ok": "closed"}.get(kind, kind), at)
    return n


def _event(row: sqlite3.Row) -> dict:
    return {"id": row["id"], "kind": row["kind"], "by": "you" if row["kind"] in ("note", *HIS) else "us",
            "text": row["text"], "at": row["at"],
            "link": {"url": row["url"], "label": row["label"]} if row["url"] else None,
            "card": row["card"], "request_id": row["request_id"], "actor": row["actor"], "closes": row["closes"]}


def _item(note: sqlite3.Row, events: list[dict], cards: dict[str, dict]) -> dict:
    # Old plain reminders sometimes repeated a linked question without its id. Resolve only a
    # reference to the one card already named here, never a guess among several cards.
    linked: set[str] = set()
    for e in events:
        if e["card"]:
            linked.add(e["card"])
        elif (len(linked) == 1 and e["kind"] in ("asking", "doing", "seen") and e["text"]
              and re.search(r"卡|\bcard\b", e["text"], re.I) and asks_for_click(e["text"])):
            e["card"] = next(iter(linked))
    n = _story(note, events, cards)
    ours = [e for e in events if e["by"] == "us"]
    asked = next((cards[e["card"]] if e["card"] else None for e in reversed(ours) if e["kind"] == "asking"), None)
    named = [cards[c] for c in dict.fromkeys(e["card"] for e in ours if e["card"])]
    picks = sorted(({"id": a["id"], "card": c["id"], "title": c["title"], "label": a["label"] or a["choice"], "at": a["at"]}
                    for c in named for a in _picked(c)), key=lambda p: (p["at"], p["id"]))
    wrote = ours[-1]["at"] if ours else 0
    unread = [cards[p["card"]] for p in picks if p["at"] > wrote]  # chosen since we last wrote here
    said = any(e["kind"] == "reply" and e["at"] > wrote for e in events)
    return {
        "id": note["id"], "text": note["text"], "at": note["at"], "request_id": note["request_id"],
        "from": note["split_from"], "into": [],
        "state": n["state"], "since": n["since"], "unread": n["unread_since"] is not None, "place": None,
        "say": next((e for e in reversed(ours) if e["text"] and e["kind"] != "split"), None),
        "card": asked and {"id": asked["id"], "title": asked["title"], "state": asked["state"],
                           "label": asked["answer"] and asked["answer"]["label"]},
        "picks": picks, "can": [], "last": events[-1]["id"], "thread": events[1:],
        "lane": ours[-1]["actor"] if ours else None, "unread_since": n["unread_since"], "press": n["press"],
        "numbers": {e["id"] for e in events}, "open_cards": [c["id"] for c in named if c["state"] == "open"],
        "answer": picks[-1]["id"] if picks and picks[-1]["at"] > ours[-1]["at"] else None,
        "begun": bool(unread) and not said and all(c["state"] in ("taken", "done") for c in unread),
    }


def _in_order(items: list[dict]) -> list[dict]:
    """The lanes' work order, with each waiting note's place in the line and each note's presses.

    A lane has taken up his choice on the card itself (`begun`): such a note waits no more, and has no place.
    """
    path: dict[int, tuple[int, ...]] = {}
    for i in items:  # by number: the note it was split off from has been here before it
        path[i["id"]] = (*path.get(i["from"], ()), i["id"])

    def rank(i: dict) -> tuple:
        if i["state"] == "asking":
            return 0, i["since"], i["id"]
        if i["state"] in ("done", "kept"):
            return 1, -i["since"], -i["id"]
        if i["state"] == "doing":
            return 2, i["since"], i["id"]
        if i["state"] in WAITS:
            return 3, not i["begun"], i["press"] is None, -(i["press"] or 0), path[i["id"]]
        return 4, -i["since"], -i["id"]

    items = sorted(items, key=rank)
    for place, i in enumerate((i for i in items if i["state"] in WAITS and not i["begun"]), 1):
        i["place"] = place
    for i in items:
        i["can"] = [p for p, states in PRESS.items() if i["state"] in states and (p != "first" or (i["place"] or 0) > 1)]
    return items


def _read(db: sqlite3.Connection) -> list[dict]:
    events: dict[int, list[dict]] = {}
    for r in db.execute("SELECT * FROM note_events ORDER BY id"):
        events.setdefault(r["note"], []).append(_event(r))
    asked = any(e["card"] for thread in events.values() for e in thread)
    cards = {c["id"]: c for c in Store._cards(db)} if asked else {}
    items = {r["id"]: _item(r, events[r["id"]], cards) for r in db.execute("SELECT * FROM notes ORDER BY id")}
    # A title belongs to a lane event. The latest one wins, without editing his words or old events.
    for r in db.execute("SELECT note, title FROM note_titles JOIN note_events ON event=id ORDER BY event"):
        items[r["note"]]["title"] = r["title"]
    for i in items.values():
        if i["from"] is not None:
            items[i["from"]]["into"].append(i["id"])
    return _in_order(list(items.values()))


def _with(items: Collection[dict], number: Any) -> dict:
    """The note with this number, looked up here: SQLite refuses a whole number of 30 figures with an error."""
    item = next((i for i in items if i["id"] == number), None)
    if item is None:
        raise Refused("no_note", f"there is no note #{number}")
    return item


def _whole(*texts: str) -> bool:
    """False for half an emoji: SQLite can not keep it."""
    try:
        "".join(texts).encode()
    except UnicodeEncodeError:
        return False
    return True


# ─── The notes ───────────────────────────────────────────────────────


class Notes:
    """The other half of the store: same database, same way of writing."""

    def __init__(self, store: Store) -> None:
        self.store = store

    def items(self) -> list[dict]:
        """Every note as it stands now, in work order."""
        with self.store._db() as db:
            db.execute("BEGIN")  # one moment for the notes and the cards they point at
            return _read(db)

    def item(self, number: int) -> dict:
        return _with(self.items(), number)

    @staticmethod
    def _add(db: sqlite3.Connection, note: int, kind: str, actor: str, *, tell: bool = False, **more: Any) -> int:
        row = {"note": note, "kind": kind, "actor": actor, "at": time.time(), **more}
        cur = db.execute(f"INSERT INTO note_events({','.join(row)}) VALUES({','.join('?' * len(row))})",
                         tuple(row.values()))
        if tell:
            db.execute("INSERT INTO note_outbox(event) VALUES(?)", (cur.lastrowid,))
        return cur.lastrowid

    # ─── What he does ───

    def press(self, *, do: str, actor: str, request_id: str, note: int = 0, items: Sequence[str] = (),
              text: str = "", seen: int = 0, after: Sequence[str] = ()) -> dict:
        """One press of his: `add` a pile, `reply` on a note, or one of the presses in PRESS.

        `after` are the numbers of the presses of the same kind before this one that had no reply. What
        had come with one of them is not saved again. The result is read back from the disk:
        `{items, already, came}` for a pile, `{item, saved, came}` for the rest.
        """
        if not REQUEST_RE.match(request_id or ""):
            raise Refused("bad_request", "request_id is missing or malformed")
        if not _whole(*items, text, *after):
            raise Refused("bad_request", "the text holds a broken character")
        words = [t.strip() for t in (items if do == "add" else [text] if do == "reply" else [])]
        if do in ("add", "reply") and not (words and not any(map(blank, words))):
            raise Refused("empty", "nothing is written there")
        if len(words) > MAX_ITEMS:
            raise Refused("too_many", f"at most {MAX_ITEMS} notes at once")
        if any(len(t) > MAX_TEXT for t in words) or sum(map(len, words)) > MAX_PILE:
            raise Refused("too_long", f"at most {MAX_TEXT} characters each and {MAX_PILE} together")
        sent = {"do": do, "note": None if do == "add" else note, "words": words}
        with self.store._write() as db:
            before = db.execute("SELECT sent,brought FROM note_requests WHERE request_id=?", (request_id,)).fetchone()
            if before is not None:  # the same press again, after a lost reply
                if json.loads(before["sent"]) != sent:
                    raise Refused("bad_request", "this request_id was used for something else")
                brought = json.loads(before["brought"])
            else:
                came = self._came(db, do, sent["note"], after)
                brought = (self._add_pile(db, actor, request_id, words, came) if do == "add"
                           else self._add_press(db, do, actor, request_id, note, words, seen, came))
                db.execute("INSERT INTO note_requests(request_id,sent,brought,at) VALUES(?,?,?,?)",
                           (request_id, json.dumps(sent), json.dumps(brought), time.time()))
        now = {i["id"]: i for i in self.items()}  # what is on the disk, not what we meant to write
        if do == "add":
            return {"items": [now[n] for n in brought["items"]], "already": brought["already"],
                    "came": [now[n] for n in brought["came"]]}
        item = now[note]
        said = {e["id"]: e for e in item["thread"]}
        return {"item": item, "saved": said[brought["event"]], "came": [said[n] for n in brought["came"]]}

    @staticmethod
    def _came(db: sqlite3.Connection, do: str, note: int | None, after: Sequence[str]) -> list[int]:
        """The numbers that the earlier presses of this kind had brought: of notes for a pile, else of events."""
        if do not in ("add", "reply"):
            return []
        found: set[int] = set()
        for r in db.execute("SELECT sent,brought FROM note_requests WHERE request_id IN (SELECT value FROM json_each(?))",
                            (json.dumps(list(after)),)):
            sent, brought = json.loads(r["sent"]), json.loads(r["brought"])
            if (sent["do"], sent["note"]) == (do, note):
                found.update(brought["items"] if do == "add" else [brought["event"]])
        return sorted(found)

    def _add_pile(self, db: sqlite3.Connection, actor: str, request_id: str, words: list[str], came: list[int]) -> dict:
        free = [(r["id"], r["text"]) for r in db.execute(
            "SELECT id,text FROM notes WHERE id IN (SELECT value FROM json_each(?)) ORDER BY id", (json.dumps(came),))]
        numbers, already = [], []
        for text in words:
            twin = next((f for f in free if f[1] == text), None)
            if twin is not None:  # this line had come: one earlier note stands for one line
                free.remove(twin)
                already.append(twin[0])
                numbers.append(twin[0])
                continue
            now = time.time()
            number = db.execute("INSERT INTO notes(text,at,request_id) VALUES(?,?,?)", (text, now, request_id)).lastrowid
            self._add(db, number, "note", actor, tell=True, text=text, at=now, request_id=request_id)
            numbers.append(number)
        return {"items": numbers, "already": already, "came": came}

    def _add_press(self, db: sqlite3.Connection, do: str, actor: str, request_id: str, note: int, words: list[str],
                   seen: int, came: list[int]) -> dict:
        item = _with(_read(db), note)
        if do == "reply":
            twin = next((e["id"] for e in item["thread"] if e["id"] in came and e["text"] == words[0]), None)
            if twin is None:
                twin = self._add(db, note, do, actor, tell=True, text=words[0], request_id=request_id)
            return {"event": twin, "came": came}
        # A split takes words out of the note: what he pressed on is no longer all of it.
        newer = [e for e in item["thread"] if e["id"] > seen and (do == "ok" or e["by"] == "you" or e["kind"] == "split")]
        # A number that is no event of this note was never shown to him.
        if item["state"] not in PRESS[do] or newer or seen not in item["numbers"]:
            raise Refused("changed", f"#{note} is {item['state']} now, and its newest event is {item['last']}", item=item)
        # 知道了 needs nobody to act, so it is not told.
        return {"event": self._add(db, note, do, actor, tell=do != "ok", request_id=request_id), "came": []}

    # ─── What a lane does ───

    @staticmethod
    def _read_by(db: sqlite3.Connection, note: int, read: int, answer: int, lane: str) -> dict:
        """The note, when this lane may write on it: it is not over, nobody else wrote since `read`, and `answer`
        is his newest choice on a card of this note, unless one of us has written after that."""
        item = _with(_read(db), note)
        if item["state"] in OVER:
            raise Refused("over", f"#{note} is {item['state']}; only a reply of the owner opens it again")
        if read not in item["numbers"]:
            raise Refused("bad_read", f"{read} is no event of #{note}; its newest one is {item['last']}")
        if answer and answer not in {p["id"] for p in item["picks"]}:
            raise Refused("bad_read", f"{answer} is no answer on a card of #{note}")
        newer = [e for e in item["thread"] if e["id"] > read and e["kind"] != "first"
                 and not (e["by"] == "us" and e["actor"] == lane)]
        said = [f"{e['id']} {e['kind']} by {e['actor']}" + (f": {one_title(e['text'])}" if e["text"] else "") for e in newer]
        if item["answer"] and item["answer"] != answer:
            pick = item["picks"][-1]
            said.append(f"answer {pick['id']} on card {pick['card']}: {one_title(pick['label'])}")
        if said:
            raise Refused("changed", f"#{note} has news since event {read}: {'; '.join(said)}. Read it (board note show "
                                     f"{note}) and use {to_read(item)}")
        return item

    @staticmethod
    def _lane(lane: str, owner: str) -> None:
        if not lane or lane == owner or not _whole(lane):
            raise Refused("bad_lane", "--lane: the name of your lane; the owner's login is not one")

    def say(self, note: int, *, read: int, state: str, lane: str, owner: str, answer: int = 0, text: str | None = None,
            url: str | None = None, label: str | None = None, card: str | None = None,
            title: str | None = None) -> int:
        """A lane's words on a note, and the state it has from now on. The number of the new event."""
        if state not in SAYS:
            raise ValueError(state)
        lane, given = lane.strip(), text
        text, url, label = (None if blank(t or "") else t.strip() for t in (text, url, label))
        with self.store._write() as db:
            self._read_by(db, note, read, answer, lane)
            self._lane(lane, owner)
            if text is None and (state != "seen" or given is not None):
                raise Refused("empty", f"{state} needs one or two plain sentences" if given is None else "the text is empty")
            if len(text or "") > MAX_TEXT:
                raise Refused("too_long", f"at most {MAX_TEXT} characters")
            if not _whole(text or "", url or "", label or ""):
                raise Refused("bad_text", "the text holds a broken character")
            if MAIL_RE.search(text or "") or MAIL_RE.search(label or ""):
                raise Refused("bad_text", "the text holds a mail address, and the page hides every one; say which it is, "
                                          'for example "the company mail address"')
            if title is not None:
                if (blank(title) or not _whole(title) or len(title.splitlines()) != 1 or len(title.strip()) > 18
                        or MAIL_RE.search(title) or not title.isprintable()):
                    raise Refused("bad_title", "--title needs a single short line, up to 18 characters, without a mail address")
                if asks_for_click(title):
                    raise Refused("bad_title", "--title stays after a choice, put the request in a message with --card ID")
                title = title.strip()
            if not card and any(asks_for_click(t) for t in (text, label) if t):
                raise Refused("bad_card", "a request to click needs --state asking --card ID so it ends with the card")
            if (url is None) != (label is None):
                raise Refused("bad_link", "--link and --label go together")
            if url and (not url.startswith("https://") or MAIL_RE.search(url)):
                raise Refused("bad_link", "--link: https only, without a mail address in it")
            if card is not None:
                if state != "asking":
                    raise Refused("bad_card", "--card goes with --state asking only")
                stands = next((c for c in self.store._cards(db) if c["id"] == card), None)
                if stands is None:
                    raise Refused("no_card", f"no card {card}")
                if stands["state"] != "open":
                    raise Refused("card_closed", f"card {card} is {stands['state']}; it does not wait for the owner any more")
            event = self._add(db, note, state, lane, text=text, url=url, label=label, card=card)
            if title is not None:
                db.execute("INSERT INTO note_titles(event,title) VALUES(?,?)", (event, title))
            return event

    def split(self, note: int, *, read: int, lane: str, owner: str, pieces: Any, answer: int = 0) -> tuple[list[int], list[str]]:
        """Cut pieces of his words out into notes of their own: (their numbers, what is left of #note)."""
        lane = lane.strip()
        with self.store._write() as db:
            item = self._read_by(db, note, read, answer, lane)
            self._lane(lane, owner)
            if not isinstance(pieces, list) or not pieces or not all(isinstance(p, str) and not blank(p) for p in pieces):
                raise Refused("empty", 'the file holds {"items": ["...", "..."]}, each one a piece of its words')
            if len(pieces) > MAX_ITEMS:
                raise Refused("too_many", f"at most {MAX_ITEMS} notes at once")
            if any(len(p) > MAX_TEXT for p in pieces):
                raise Refused("too_long", f"at most {MAX_TEXT} characters each")
            if not _whole(*pieces):
                raise Refused("bad_text", "a piece holds a broken character")
            his = _Words([item["text"], *(e["text"] for e in item["thread"] if e["kind"] == "reply")])
            for r in db.execute("SELECT text FROM notes WHERE split_from=? ORDER BY id", (note,)):
                his.cut(r["text"])  # split off before
            cuts = [his.cut(p) for p in pieces]
            if None in cuts:
                raise Refused("not_his_words", f"not in the words of #{note}: {one_title(pieces[cuts.index(None)])}")
            numbers = []
            for text in cuts:
                now = time.time()
                number = db.execute("INSERT INTO notes(text,at,split_from,press) VALUES(?,?,?,?)",
                                    (text, now, note, item["press"])).lastrowid
                self._add(db, number, "note", owner, text=text, at=now)
                self._add(db, number, "seen", lane, at=now)
                numbers.append(number)
            left = his.left()
            self._add(db, note, "split", lane, text=say("split_into", notes=say("and").join(f"#{n}" for n in numbers)), closes=int(not left))
        return numbers, left

    # ─── Outbox ───

    def unsent(self) -> list[dict]:
        """What the lead has not been told, each with the cards that still ask him and that the same note had asked with
        before, and `others`: for each of these the other notes that need it."""
        with self.store._db() as db:
            db.execute("BEGIN")
            rows = [dict(r) for r in db.execute(
                "SELECT e.*, n.text AS note_text FROM note_outbox o JOIN note_events e ON e.id=o.event "
                "JOIN notes n ON n.id=e.note WHERE o.sent_at IS NULL ORDER BY e.id")]
            items = _read(db) if rows else []
        asked = asking_with(items)
        for e in rows:
            item = _with(items, e["note"])
            before = {x["card"] for x in item["thread"] if x["id"] < e["id"]}
            e["open_cards"] = [c for c in item["open_cards"] if c in before]
            e["others"] = {c: [n for n in asked.get(c, []) if n != e["note"]] for c in e["open_cards"]}
        return rows

    def mark_sent(self, event: int) -> None:
        with self.store._write() as db:
            db.execute("UPDATE note_outbox SET sent_at=? WHERE event=? AND sent_at IS NULL", (time.time(), event))
