"""The board's store: cards, an append-only list of what was said, and snapshots.

Rules this file keeps:
* `events` is append-only. An answer is never edited: a changed answer is a
  second row, and the newest one counts. Triggers refuse UPDATE and DELETE.
* An answer may change until a lane has taken it (`taken`) or finished it (`done`).
* A click names the words it saw (`rev`) and the answer it saw (`seen`); a lane
  names the answer it read. Whoever looked at something older is refused.
* One request id is one event, however often the browser sends it.
* A write is returned only as it was read back after the commit.
* A package beside this one may refuse a new question, or add to it (`extra.new_card`, `extra.check_card`).
"""
from __future__ import annotations

import json
import re
import shlex
import sqlite3
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator, Sequence

from . import extra
from .language import say

# ─── Schema ──────────────────────────────────────────────────────────

SCHEMA = """
CREATE TABLE IF NOT EXISTS cards(
  id TEXT PRIMARY KEY,
  body TEXT NOT NULL,              -- the card as the lane wrote it (JSON)
  rev INTEGER NOT NULL DEFAULT 1,  -- grows when the words change
  position INTEGER NOT NULL DEFAULT 100,
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL,
  closed_at REAL,                  -- withdrawn without an answer
  closed_why TEXT,
  source TEXT NOT NULL DEFAULT 'board'
);
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  card TEXT NOT NULL REFERENCES cards(id),
  kind TEXT NOT NULL CHECK(kind IN('answer','comment','taken','done')),
  choice TEXT,                     -- option id, for an answer
  label TEXT,                      -- the option's words at that moment
  text TEXT,                       -- his words, or what happened
  actor TEXT NOT NULL,
  at REAL NOT NULL,
  request_id TEXT UNIQUE,
  source TEXT NOT NULL DEFAULT 'board',
  source_id TEXT UNIQUE            -- id in the record it came from, for carried-over rows
);
CREATE INDEX IF NOT EXISTS events_card ON events(card, id);
CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON events
  BEGIN SELECT RAISE(ABORT, 'events is append-only'); END;
CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events
  BEGIN SELECT RAISE(ABORT, 'events is append-only'); END;
CREATE TABLE IF NOT EXISTS outbox(  -- what the lead still has to be told
  event INTEGER PRIMARY KEY REFERENCES events(id),
  sent_at REAL
);
CREATE TABLE IF NOT EXISTS card_delivery(
  event INTEGER PRIMARY KEY REFERENCES outbox(event),
  rev INTEGER NOT NULL,
  attempted INTEGER NOT NULL DEFAULT 0,
  recipient TEXT,
  via TEXT
);
CREATE TABLE IF NOT EXISTS snapshots(  -- what a reader last saw
  name TEXT PRIMARY KEY,
  body TEXT NOT NULL,
  at REAL NOT NULL,                -- when the source was read
  tried_at REAL NOT NULL,          -- last attempt, good or bad
  error TEXT                       -- why the last attempt failed, NULL when good
);
CREATE TABLE IF NOT EXISTS plain(   -- one plain sentence per source text, by its hash
  key TEXT PRIMARY KEY,
  text TEXT NOT NULL,
  at REAL NOT NULL
);
-- Notes: what he drops on the board, one thread each. notes.py reads and writes these.
CREATE TABLE IF NOT EXISTS notes(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  text TEXT NOT NULL,              -- his words, never edited
  at REAL NOT NULL,
  request_id TEXT,                 -- the press that brought it; one pile shares it; NULL for one split off
  split_from INTEGER REFERENCES notes(id),
  press INTEGER                    -- the 先做这条 it took along from the note it was split off
);
CREATE TABLE IF NOT EXISTS note_events(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  note INTEGER NOT NULL REFERENCES notes(id),
  kind TEXT NOT NULL CHECK(kind IN('note','reply','first','drop','ok','seen','doing','asking','done','kept','split')),
  text TEXT,
  url TEXT,
  label TEXT,                      -- the words of the link
  card TEXT REFERENCES cards(id),
  closes INTEGER NOT NULL DEFAULT 0,  -- a split that left nothing of his words behind
  actor TEXT NOT NULL,
  at REAL NOT NULL,
  request_id TEXT
);
CREATE INDEX IF NOT EXISTS note_events_note ON note_events(note, id);
CREATE TABLE IF NOT EXISTS note_titles(
  event INTEGER PRIMARY KEY REFERENCES note_events(id),
  title TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS note_titles_no_update BEFORE UPDATE ON note_titles
  BEGIN SELECT RAISE(ABORT, 'note_titles is append-only'); END;
CREATE TRIGGER IF NOT EXISTS note_titles_no_delete BEFORE DELETE ON note_titles
  BEGIN SELECT RAISE(ABORT, 'note_titles is append-only'); END;
CREATE TABLE IF NOT EXISTS note_requests(
  request_id TEXT PRIMARY KEY,
  sent TEXT NOT NULL,              -- what the press said (JSON)
  brought TEXT NOT NULL,           -- the numbers it brought (JSON)
  at REAL NOT NULL
);
CREATE TRIGGER IF NOT EXISTS notes_no_update BEFORE UPDATE ON notes
  BEGIN SELECT RAISE(ABORT, 'notes is append-only'); END;
CREATE TRIGGER IF NOT EXISTS notes_no_delete BEFORE DELETE ON notes
  BEGIN SELECT RAISE(ABORT, 'notes is append-only'); END;
CREATE TRIGGER IF NOT EXISTS note_events_no_update BEFORE UPDATE ON note_events
  BEGIN SELECT RAISE(ABORT, 'note_events is append-only'); END;
CREATE TRIGGER IF NOT EXISTS note_events_no_delete BEFORE DELETE ON note_events
  BEGIN SELECT RAISE(ABORT, 'note_events is append-only'); END;
CREATE TRIGGER IF NOT EXISTS note_requests_no_update BEFORE UPDATE ON note_requests
  BEGIN SELECT RAISE(ABORT, 'note_requests is append-only'); END;
CREATE TRIGGER IF NOT EXISTS note_requests_no_delete BEFORE DELETE ON note_requests
  BEGIN SELECT RAISE(ABORT, 'note_requests is append-only'); END;
CREATE TABLE IF NOT EXISTS note_outbox(  -- what the lead still has to be told
  event INTEGER PRIMARY KEY REFERENCES note_events(id),
  sent_at REAL
);
"""

ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}\Z")
REQUEST_RE = re.compile(r"^[A-Za-z0-9-]{8,64}\Z")
MAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")  # the service shows `mail_mask` for each
MAX_TEXT = 4000
# The page's own button on a card that he does with his own hands. It is kept as a comment with this
# choice: something is done, nothing is decided, and the question stays open.
PART = "part"


class Refused(Exception):
    """A write that must not happen. `code` is stable, `detail` is for people."""

    def __init__(self, code: str, detail: str, **extra: Any) -> None:
        super().__init__(detail)
        self.code, self.detail, self.extra = code, detail, extra


def owner_only(card: str) -> bool:
    """A card whose id is a fingerprint, 64 hex digits, is a private request: only the owner sees that it is there."""
    return bool(re.fullmatch("[0-9a-f]{64}", card))


def read_json(name: str) -> dict:
    """One JSON object from a file, or from the standard input for "-"."""
    body = json.loads(sys.stdin.read() if name == "-" else Path(name).read_text())
    if not isinstance(body, dict):
        raise Refused("bad_file", "the file must hold one JSON object")
    return body


# ─── Cards: what a lane hands in ─────────────────────────────────────


def check_card(card: Any, carried: bool = False) -> dict:
    """Validate one card file. A card that does not explain itself is refused.

    `carried`: a question of the old page, kept as it was. It is answered already
    and offers nothing to click, so only its id and title are demanded.
    """
    if not isinstance(card, dict):
        raise Refused("bad_card", "a card is one JSON object")
    cid = card.get("id")
    if not isinstance(cid, str) or not ID_RE.match(cid):
        raise Refused("bad_card", "id: small letters, digits, dot, dash or underscore, at most 64")
    if carried:
        if not isinstance(card.get("title"), str) or not card["title"].strip():
            raise Refused("bad_card", "title: required")
        return card
    for name in ("title", "what", "if_yes", "if_nothing", "recommend"):
        if not isinstance(card.get(name), str) or not card[name].strip():
            raise Refused("bad_card", f"{name}: required, one or two plain sentences")
    for name in ("number", "group", "lane", "recommended", "due", "asked_at", "how"):
        if card.get(name) is not None and not isinstance(card[name], str):
            raise Refused("bad_card", f"{name}: must be text")
    if not isinstance(card.get("by_hand", False), bool):
        raise Refused("bad_card", "by_hand: true or false")
    for name in ("sources", "more"):
        if not isinstance(card.get(name) or [], list):
            raise Refused("bad_card", f"{name}: must be a list")
    options = card.get("options")
    if not isinstance(options, list) or not 2 <= len(options) <= 6:
        raise Refused("bad_card", "options: two to six")
    seen = set()
    for o in options:
        if not isinstance(o, dict) or not isinstance(o.get("id"), str) or not ID_RE.match(o["id"]):
            raise Refused("bad_card", "every option needs an id")
        if not isinstance(o.get("label"), str) or not o["label"].strip():
            raise Refused("bad_card", f"option {o['id']}: needs a label")
        if o["id"] in seen:
            raise Refused("bad_card", f"option {o['id']}: twice")
        seen.add(o["id"])
    if card.get("by_hand") and PART in seen:
        raise Refused("bad_card", f"option {PART}: with by_hand the page adds this button itself; use another id")
    if card.get("recommended") is not None and card["recommended"] not in seen:
        raise Refused("bad_card", "recommended: must be the id of an option")
    for link in card.get("sources") or []:
        if not isinstance(link, dict) or not isinstance(link.get("label"), str) or not str(
                link.get("url", "")).startswith("https://"):
            raise Refused("bad_card", "sources: a list of {label, url}, https only")
    for part in card.get("more") or []:
        if not isinstance(part, dict) or not all(isinstance(part.get(k), str) and part[k].strip()
                                                 for k in ("title", "text")):
            raise Refused("bad_card", "more: a list of {title, text}")
    texts = [(name, card.get(name)) for name in ("title", "what", "how", "if_yes", "if_nothing", "recommend", "group")]
    texts += [(f"option {o['id']}", o["label"]) for o in options]
    texts += [("sources", link["label"]) for link in card.get("sources") or []]
    texts += [("more", part[k]) for part in card.get("more") or [] for k in ("title", "text")]
    for name, text in texts:
        if text and MAIL_RE.search(text):  # he would read "sign in with [mail address]"
            raise Refused("bad_card", f"{name}: holds a mail address, and the page hides every one; say which it is, "
                                      'for example "the company mail address"')
    known = {
        "id", "number", "title", "what", "if_yes", "if_nothing", "recommend", "recommended",
        "options", "sources", "more", "due", "group", "lane", "asked_at", "how", "by_hand",
    }
    if unknown := set(card) - known - set(extra.load().CARD_FIELDS):
        raise Refused("bad_card", f"unknown fields: {', '.join(sorted(unknown))}")
    return card


# ─── The store ───────────────────────────────────────────────────────


class Store:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with self._db() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)
        path.chmod(0o600)

    @contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA synchronous=FULL")  # "saved" means on the disk
        try:
            yield db
        finally:
            db.close()

    @contextmanager
    def _write(self) -> Iterator[sqlite3.Connection]:
        """One writer at a time: the check and the insert see the same state."""
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
            except BaseException:
                db.execute("ROLLBACK")
                raise
            db.execute("COMMIT")

    # ─── Cards ───

    def put_card(self, card: dict, *, position: int | None = None, source: str = "board",
                 at: float | None = None) -> str:
        """Add a card, or change the words of one that has no answer yet."""
        check_card(card, carried=source != "board")
        if source == "board":
            extra.load().new_card(card)
        now = at if at is not None else time.time()
        with self._write() as db:
            if source == "board":
                card = extra.load().check_card(card, lambda name: self._body(db, name))
            body = json.dumps(card, ensure_ascii=False, sort_keys=True)
            old = db.execute("SELECT * FROM cards WHERE id=?", (card["id"],)).fetchone()
            if old is None:
                db.execute(
                    "INSERT INTO cards(id,body,position,created_at,updated_at,source) VALUES(?,?,?,?,?,?)",
                    (card["id"], body, 100 if position is None else position, now, now, source))
                return "added"
            if old["source"] != source:
                raise Refused("bad_card", f"{card['id']} is a question of the other page; take another id")
            before = json.loads(old["body"]).get("lane")
            if before != card.get("lane"):
                raise Refused("bad_card", f"{card['id']} is a question of lane {before}; take another id")
            pos = old["position"] if position is None else position
            if old["body"] == body and old["closed_at"] is None and pos == old["position"]:
                return "same"
            if old["body"] != body and self._answer(db, card["id"]) is not None:
                raise Refused("answered", "this card has an answer; a new question is a new card")
            db.execute("UPDATE cards SET body=?,rev=rev+?,position=?,updated_at=?,closed_at=NULL,"
                       "closed_why=NULL WHERE id=?",
                       (body, int(old["body"] != body), pos, now, card["id"]))
            return "changed"

    @staticmethod
    def _body(db: sqlite3.Connection, name: str) -> Any:
        row = db.execute("SELECT body FROM snapshots WHERE name=?", (name,)).fetchone()
        return json.loads(row["body"]) if row else None

    def close_card(self, card: str, why: str) -> None:
        """Take a question back that nobody has to answer any more."""
        with self._write() as db:
            if db.execute("SELECT 1 FROM cards WHERE id=?", (card,)).fetchone() is None:
                raise Refused("no_card", f"no card {card}")
            if self._answer(db, card) is not None:
                raise Refused("answered", "this card has an answer; use `board done` for what happened")
            db.execute("UPDATE cards SET closed_at=?,closed_why=? WHERE id=?", (time.time(), why, card))

    # ─── What was said ───

    # Our own rows stand in the order they were written, whatever the clock did;
    # rows of the old page come first, in the order of their own time.
    ORDER = "source='board', CASE WHEN source='board' THEN id ELSE at END, id"

    @classmethod
    def _answer(cls, db: sqlite3.Connection, card: str) -> sqlite3.Row | None:
        rows = db.execute(f"SELECT * FROM events WHERE card=? AND kind='answer' ORDER BY {cls.ORDER}",
                          (card,)).fetchall()
        return rows[-1] if rows else None

    @staticmethod
    def _locked(db: sqlite3.Connection, card: str) -> sqlite3.Row | None:
        return db.execute("SELECT * FROM events WHERE card=? AND kind IN('taken','done') "
                          "ORDER BY id DESC LIMIT 1", (card,)).fetchone()

    def say(self, *, card: str, actor: str, request_id: str, choice: str | None = None,
            text: str | None = None, seen: int = 0, rev: int = 0, after: Sequence[str] = ()) -> dict:
        """One click (`choice`), one comment (`text`), or both in one event. A click on PART is a comment.

        `seen` is the id of the newest answer the page was showing, `rev` the
        version of the card's words. When another screen has answered since, or a
        lane has changed the words, this click is refused instead of silently
        winning. The result is `{event, standing, came}`: a late retry of an older
        click is told which answer stands now. `after` goes with a comment: the numbers
        of the clicks before it that had no reply. `came` are the events of those that
        had arrived. If one of them brought these very words, that is the result, and
        nothing is saved twice.
        """
        if not REQUEST_RE.match(request_id or ""):
            raise Refused("bad_request", "request_id is missing or malformed")
        text = (text or "").strip() or None
        try:
            "".join((card, choice or "", text or "", *after)).encode()
        except UnicodeEncodeError:
            raise Refused("bad_request", "the click holds a broken character") from None
        if text and len(text) > MAX_TEXT:
            raise Refused("too_long", f"at most {MAX_TEXT} characters")
        if choice is None and text is None:
            raise Refused("empty", "neither an answer nor a comment")
        with self._write() as db:
            came = [] if choice is not None else [dict(e) for e in db.execute(
                "SELECT * FROM events WHERE card=? AND actor=? AND request_id IN (SELECT value FROM json_each(?)) ORDER BY id",
                (card, actor, json.dumps(list(after))))]
            done = db.execute("SELECT * FROM events WHERE request_id=?", (request_id,)).fetchone()
            if done is not None:  # the same click again, after a lost reply
                if (done["card"], done["choice"], done["text"], done["actor"]) != (card, choice, text, actor):
                    raise Refused("bad_request", "this request_id was used for something else")
                return {"event": dict(done), "standing": self._as_dict(self._answer(db, card)), "came": came}
            twin = next((e for e in came if e["text"] == text), None)
            if twin is not None:
                return {"event": twin, "standing": self._as_dict(self._answer(db, card)), "came": came}
            row = db.execute("SELECT * FROM cards WHERE id=?", (card,)).fetchone()
            if row is None:
                raise Refused("no_card", "this question does not exist")
            label, part = None, False
            if choice is not None:
                if row["closed_at"] is not None or row["source"] != "board":
                    raise Refused("closed", "this question is closed", why=row["closed_why"])
                if row["rev"] != rev:
                    raise Refused("reworded", "the words of this question changed since you opened it")
                body = json.loads(row["body"])
                part = choice == PART and bool(body.get("by_hand"))
                label = say("part_done") if part else next((o["label"] for o in body["options"] if o["id"] == choice), None)
                if label is None:
                    raise Refused("bad_choice", "this answer is not one of the options")
                lock = self._locked(db, card)
                if lock is not None:
                    raise Refused("taken", "somebody already works on this answer", at=lock["at"],
                                  answer=self._as_dict(self._answer(db, card)))
                last = self._answer(db, card)
                if last is not None and (part or last["id"] != seen):
                    raise Refused("changed", "this question was answered on another screen",
                                  answer=self._as_dict(last))
            kind = "comment" if choice is None or part else "answer"
            cur = db.execute(
                "INSERT INTO events(card,kind,choice,label,text,actor,at,request_id) VALUES(?,?,?,?,?,?,?,?)",
                (card, kind, choice, label, text, actor,
                 time.time(), request_id))
            db.execute("INSERT INTO outbox(event) VALUES(?)", (cur.lastrowid,))
            new_id = cur.lastrowid
            db.execute("INSERT INTO card_delivery(event,rev) VALUES(?,?)", (new_id, row["rev"]))
        with self._db() as db:  # what is on the disk, not what we meant to write
            back = db.execute("SELECT * FROM events WHERE id=?", (new_id,)).fetchone()
            standing = self._answer(db, card)
        if back is None:
            raise RuntimeError("the answer was not found after the commit")
        return {"event": dict(back), "standing": self._as_dict(standing), "came": came}

    @staticmethod
    def _as_dict(row: sqlite3.Row | None) -> dict | None:
        return None if row is None else dict(row)

    @staticmethod
    def _pickup_words(db: sqlite3.Connection, card: str, answer: int, lane: str) -> list[sqlite3.Row]:
        """Check the route before either refusal can quote the owner's words."""
        words = db.execute(
            "SELECT id,text FROM events WHERE card=? AND source='board' AND id>=? "
            "AND kind IN ('answer','comment') AND text IS NOT NULL ORDER BY id", (card, answer)).fetchall()
        policy = getattr(extra.load(), "pickup_lane", None)
        if words and policy:
            body = db.execute("SELECT body FROM cards WHERE id=?", (card,)).fetchone()
            required = policy(json.loads(body["body"]), [row["text"] for row in words])
            if required and lane != required:
                raise Refused("restricted", f"only {required} may take this answer or report its result")
        return words

    def follow_up(self, card: str, kind: str, text: str | None, lane: str, answer: int,
                  *, read: int | None = None) -> dict:
        """A lane has taken an answer up (`taken`), or says what came of it (`done`).

        `answer` is the number of the answer the lane read. When he has changed
        his mind since, the lane is refused and has to read again.
        """
        if kind not in ("taken", "done"):
            raise ValueError(kind)
        if kind == "done" and not (text or "").strip():
            raise Refused("empty", "done needs one sentence: what happened")
        with self._write() as db:
            stands = self._answer(db, card)
            if stands is None:
                raise Refused("no_answer", f"{card} has no answer yet")
            lock = self._locked(db, card)
            words = []
            if stands["source"] == "board" and (lock is None or stands["id"] != answer):
                words = self._pickup_words(db, card, stands["id"], lane)
            if stands["id"] != answer:
                raise Refused("changed", f"answer {answer} of {card} does not stand any more; now it is "
                                         f"{stands['id']}: {stands['label']}, {stands['text'] or 'no comment'}")
            if words and read != words[-1]["id"]:
                verb = "take" if kind == "taken" else "done"
                retry = ["board", verb, card, "--answer", str(answer), "--lane", lane, "--read", str(words[-1]["id"])]
                if text:
                    if text.startswith("-"):
                        retry.append("--")
                    retry.append(text)
                said = "\n".join(f"{row['id']}: {json.dumps(row['text'], ensure_ascii=False)}" for row in words)
                raise Refused("unread", f"Read the words on {card} before pickup:\n{said}\n{shlex.join(retry)}")
            if kind == "taken" and lock is not None and (lock["kind"] == "done" or lock["actor"] != lane):
                raise Refused("taken", f"lane {lock['actor']} has {'finished' if lock['kind'] == 'done' else 'taken'} "
                                       f"{card} already")
            cur = db.execute("INSERT INTO events(card,kind,text,actor,at) VALUES(?,?,?,?,?)",
                             (card, kind, (text or "").strip() or None, lane, time.time()))
            return dict(db.execute("SELECT * FROM events WHERE id=?", (cur.lastrowid,)).fetchone())

    def carry_over(self, rows: list[dict]) -> dict:
        """Import events of the old page, once each (`source_id`), with their own time."""
        added = same = 0
        with self._write() as db:
            for r in rows:
                if db.execute("SELECT 1 FROM events WHERE source_id=?", (r["source_id"],)).fetchone():
                    same += 1
                    continue
                db.execute("INSERT INTO events(card,kind,choice,label,text,actor,at,source,source_id) "
                           "VALUES(?,?,?,?,?,?,?,?,?)",
                           (r["card"], r["kind"], r.get("choice"), r.get("label"), r.get("text"),
                            r["actor"], r["at"], r["source"], r["source_id"]))
                added += 1
        return {"added": added, "same": same}

    # ─── Reading ───

    def cards(self) -> list[dict]:
        """Every card with what was said on it, newest event last."""
        with self._db() as db:
            db.execute("BEGIN")
            out = self._cards(db)
            db.execute("COMMIT")
        return out

    @classmethod
    def _cards(cls, db: sqlite3.Connection) -> list[dict]:
        """The same, inside a transaction somebody has open: notes.py asks how the cards stand it points at."""
        cards = [dict(r) for r in db.execute("SELECT * FROM cards ORDER BY position, created_at, id")]
        events: dict[str, list[dict]] = {}
        for r in db.execute(f"SELECT * FROM events ORDER BY {cls.ORDER}"):
            events.setdefault(r["card"], []).append(dict(r))
        unsent = {r["event"] for r in db.execute("SELECT event FROM outbox WHERE sent_at IS NULL")}
        receipts = {}
        # A read-only note reminder can see the previous schema before the service starts.
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='card_delivery'").fetchone():
            receipts = {r["event"]: {"to": r["recipient"], "via": r["via"], "at": r["sent_at"]}
                        for r in db.execute("SELECT * FROM card_delivery JOIN outbox USING(event) "
                                            "WHERE sent_at IS NOT NULL AND recipient IS NOT NULL")}
        out = []
        for c in cards:
            evs = events.get(c["id"], [])
            latest = next((e["id"] for e in reversed(evs) if e["kind"] in ("answer", "comment")), None)
            answers = [e for e in evs if e["kind"] == "answer"]
            taken = next((e for e in reversed(evs) if e["kind"] == "taken"), None)
            done = next((e for e in reversed(evs) if e["kind"] == "done"), None)
            state = ("done" if done else "taken" if taken else "answered") if answers else (
                "closed" if c["closed_at"] is not None else "open")
            out.append({
                **json.loads(c["body"]), "id": c["id"], "rev": c["rev"], "position": c["position"],
                "state": state,
                "created_at": c["created_at"], "updated_at": c["updated_at"],
                "closed_at": c["closed_at"], "closed_why": c["closed_why"], "source": c["source"],
                "answer": answers[-1] if answers else None,
                "changed_from": [e for e in answers[:-1]],
                "comments": [e for e in evs if e["kind"] == "comment"],
                "taken": taken, "done": done,
                "receipt": receipts.get(latest),
                "unsent": any(e["id"] in unsent for e in evs),
            })
        return out

    def answers_since(self, since: float) -> list[dict]:
        with self._db() as db:
            return [dict(r) for r in db.execute(
                "SELECT * FROM events WHERE kind IN('answer','comment') AND at>=? ORDER BY at,id", (since,))]

    def count_events(self, source: str) -> dict[str, int]:
        with self._db() as db:
            return {r[0]: r[1] for r in db.execute(
                "SELECT kind,COUNT(*) FROM events WHERE source=? GROUP BY kind", (source,))}

    # ─── Outbox ───

    def unsent(self) -> list[dict]:
        with self._db() as db:
            return [dict(r) for r in db.execute(
                "SELECT e.*, d.attempted, c.body AS card_body, (SELECT json_group_array(DISTINCT n.note) FROM note_events n "
                "WHERE n.card=e.card) AS notes FROM outbox o JOIN events e ON e.id=o.event "
                "JOIN cards c ON c.id=e.card LEFT JOIN card_delivery d ON d.event=e.id "
                "WHERE o.sent_at IS NULL ORDER BY e.id")]

    def current_receipt(self, event: int) -> dict | None:
        """The save may have raced a second click, or be a retry of an old one."""
        with self._db() as db:
            row = db.execute(
                "SELECT d.recipient AS [to],d.via,o.sent_at AS at FROM card_delivery d "
                "JOIN outbox o USING(event) JOIN events e ON e.id=d.event "
                "WHERE d.event=? AND o.sent_at IS NOT NULL AND d.recipient IS NOT NULL "
                "AND NOT EXISTS (SELECT 1 FROM events n WHERE n.card=e.card AND n.id>e.id "
                "AND n.kind IN ('answer','comment'))", (event,)).fetchone()
            return self._as_dict(row)

    def begin_wake(self, event: int) -> bool:
        """Reserve one external wake before typing. Never replay after an uncertain send.

        Check freshness here, since an earlier notification in this batch can take seconds.
        Pre-upgrade events have no delivery row and always follow the original log path.
        """
        with self._write() as db:
            return db.execute(
                "UPDATE card_delivery SET attempted=1 WHERE event=? AND attempted=0 AND EXISTS ("
                "SELECT 1 FROM events e JOIN cards c ON c.id=e.card JOIN outbox o ON o.event=e.id "
                "WHERE e.id=card_delivery.event AND c.rev=card_delivery.rev AND c.closed_at IS NULL "
                "AND c.source='board' AND o.sent_at IS NULL "
                "AND NOT EXISTS (SELECT 1 FROM events newer WHERE newer.card=e.card AND newer.id>e.id))",
                (event,)).rowcount == 1

    def mark_sent(self, event: int, recipient: str = "lead", via: str = "log") -> None:
        with self._write() as db:
            db.execute("UPDATE card_delivery SET recipient=?,via=? WHERE event=? "
                       "AND recipient IS NULL", (recipient, via, event))
            db.execute("UPDATE outbox SET sent_at=? WHERE event=? AND sent_at IS NULL", (time.time(), event))

    # ─── Snapshots and plain sentences ───

    def put_snapshot(self, name: str, body: Any, at: float | None = None) -> None:
        now = time.time()
        with self._write() as db:
            db.execute("INSERT INTO snapshots(name,body,at,tried_at,error) VALUES(?,?,?,?,NULL) "
                       "ON CONFLICT(name) DO UPDATE SET body=excluded.body,at=excluded.at,"
                       "tried_at=excluded.tried_at,error=NULL",
                       (name, json.dumps(body, ensure_ascii=False, allow_nan=False), now if at is None else at, now))

    def change_snapshot(self, name: str, change: Callable[[Any], Any]) -> Any:
        """Read, change and write one snapshot as one step, so that two lanes both count."""
        with self._write() as db:
            row = db.execute("SELECT body FROM snapshots WHERE name=?", (name,)).fetchone()
            body = change(json.loads(row["body"]) if row else None)
            now = time.time()
            db.execute("INSERT INTO snapshots(name,body,at,tried_at,error) VALUES(?,?,?,?,NULL) "
                       "ON CONFLICT(name) DO UPDATE SET body=excluded.body,at=excluded.at,"
                       "tried_at=excluded.tried_at,error=NULL",
                       (name, json.dumps(body, ensure_ascii=False, allow_nan=False), now, now))
        return body

    def fail_snapshot(self, name: str, error: str) -> None:
        """Keep the last good reading with its own time, and say that a newer try failed."""
        with self._write() as db:
            db.execute("INSERT INTO snapshots(name,body,at,tried_at,error) VALUES(?,'null',0,?,?) "
                       "ON CONFLICT(name) DO UPDATE SET tried_at=excluded.tried_at,error=excluded.error",
                       (name, time.time(), error[:300]))

    def snapshots(self) -> dict[str, dict]:
        with self._db() as db:
            return {r["name"]: {"body": json.loads(r["body"]), "at": r["at"], "tried_at": r["tried_at"],
                                "error": r["error"]} for r in db.execute("SELECT * FROM snapshots")}

    def get_plain(self, keys: list[str]) -> dict[str, str]:
        """The kept sentences. "" stands for one that was refused in the last half hour."""
        with self._db() as db:
            out = {}
            for k in keys:
                r = db.execute("SELECT text,at FROM plain WHERE key=?", (k,)).fetchone()
                if r and (r["text"] or time.time() - r["at"] < 1800):
                    out[k] = r["text"]
            return out

    def put_plain(self, items: dict[str, str]) -> None:
        with self._write() as db:
            db.executemany("INSERT OR REPLACE INTO plain(key,text,at) VALUES(?,?,?)",
                           [(k, v, time.time()) for k, v in items.items()])
