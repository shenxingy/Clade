"""Fill an empty board with a few made-up things in English, for the pictures of the README. All of it is invented."""
from __future__ import annotations

import sys
import time

from board.config import Config
from board.language import say
from board.readers.lanes import STATES
from board.store import Store

NOW, HOUR = time.time(), 3600
YES_NO = [{"id": "yes", "label": "Agree"}, {"id": "no", "label": "Do not agree"}, {"id": "later", "label": "Not now"}]


def card(cid: str, title: str, **more) -> dict:
    return {"id": cid, "title": title, "options": YES_NO, "recommended": "yes", "lane": "shop", **more}


OPEN = [
    card("free-delivery", "Deliver for free from $40 instead of $60?", number="12", group="Today",
         what="A small web shop that sells plants. An order below $60 pays $7 for delivery, and the last page says how much is missing.",
         if_yes="Changed on the test site this afternoon, for everybody with the next release. About $90 a month more for delivery.",
         if_nothing="It stays at $60.",
         recommend="Agree. Last month 85 people stopped less than $20 short, and only 6 of them added something.",
         sources=[{"label": "Last month's orders", "url": "https://example.com/orders"}]),
    card("plant-names", "Replace the old list of plant names, or repair it line by line?", number="14", group="This week",
         what="The list was typed by hand when the shop opened. The same plant stands there under up to four names, so a search finds only some of them.",
         if_yes="The new list goes live in two steps. Each can be undone in ten minutes.",
         if_nothing="We go on correcting single lines, about 15 minutes each.",
         recommend="Replace it. The first step touches nothing that customers see.", recommended="new",
         options=[{"id": "new", "label": "Replace it"}, {"id": "repair", "label": "Repair it"}, {"id": "later", "label": "Not now"}]),
]
DECIDED = [  # id, title, choice, his words, what became of it, hours ago
    ("greeting", "A shorter first sentence on the home page?", "yes", "Yes, but keep the word “garden”.", ("taken", "Two versions are on the test site."), 1.2),
    ("boxes", "Buy the boxes from a cheaper supplier?", "no", "Not again before spring.", ("done", "Nothing was changed; the old supplier stays for three months."), 5),
]
# Name and state as `readers/lanes.py` finds them: the page shows what that reader writes and nothing that it does not.
SESSIONS = [("sizes", "cut-off"), ("bill", "asks"), ("search", "working"), ("photos", "working"), ("phone", "working"),
            ("care", "own-job"), ("letters", "free"), ("backup", "finished")]


def seed(store: Store) -> None:
    for i, one in enumerate(OPEN):
        store.put_card(one, position=i)
    for cid, title, choice, text, (kind, after), hours in DECIDED:
        at = NOW - hours * HOUR
        store.put_card(card(cid, title, what="A thing that is settled.", if_yes="It is changed.", if_nothing="It stays.", recommend="Agree."),
                       position=500, at=at)
        label = next(o["label"] for o in YES_NO if o["id"] == choice)
        rows = [{"kind": "answer", "choice": choice, "label": label, "text": text, "actor": "kim", "at": at},
                {"kind": kind, "text": after, "actor": "shop", "at": at + HOUR / 2}]
        store.carry_over([{**r, "card": cid, "source": "board", "source_id": f"english-{cid}-{n}"} for n, r in enumerate(rows)])
    lanes = [{"name": n, "state": STATES[s], "doing": say("session_" + s.replace("-", "_"), name=n), "named": True,
              "since": NOW - (i + 1) * HOUR / 2} for i, (n, s) in enumerate(SESSIONS)]
    store.put_snapshot("lanes", {"lanes": sorted(lanes, key=lambda x: x["name"]), "incomplete": False})
    store.put_snapshot("directions", {"items": [
        {"id": "quiz", "title": "Thirty questions that find the right plant for a dark flat", "why": "Beginners write to us and ask.", "state": "started",
         "lane": "care", "result": "The first version is ready for ten customers.", "at": NOW - 9 * HOUR},
        {"id": "map", "title": "A map that says when to repot, by region", "why": "We have two years of records.", "state": "choosing", "at": NOW - HOUR}]})


if __name__ == "__main__":
    cfg = Config()
    if cfg.db_path.exists():
        sys.exit("seed: BOARD_DATA must be a new scratch folder")
    seed(Store(cfg.db_path))
