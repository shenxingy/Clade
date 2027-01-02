"""The store by itself: append-only, one event per request, and the order of answers."""
from __future__ import annotations

import math
import os
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

import pytest

from board import store as store_module
from board.store import MAX_TEXT, Refused, Store, check_card

from .conftest import make_card, request_id


def say(store: Store, choice: str | None = "yes", *, card: str = "q1", seen: int = 0, rev: int = 1, **more) -> dict:
    return store.say(**{"card": card, "actor": "kim", "request_id": request_id(), "choice": choice,
                        "seen": seen, "rev": rev, **more})["event"]


def refused(code: str, call, *args, **kw) -> Refused:
    with pytest.raises(Refused) as e:
        call(*args, **kw)
    assert e.value.code == code
    return e.value


# ─── "I did a part of it", on a card that he does with his own hands ───


def by_hand(store: Store, cid: str = "q1") -> None:
    store.put_card(make_card(cid, by_hand=True, how="1. Open the settings."))


@pytest.mark.parametrize("words", ["the SIM card is left", None])
def test_a_part_is_kept_and_the_question_stays_open(store, words):
    by_hand(store)
    e = say(store, "part", text=words)
    assert (e["kind"], e["choice"], e["label"], e["text"]) == ("comment", "part", "做了一部分", words)
    card = store.cards()[0]
    assert (card["state"], card["answer"], [c["id"] for c in card["comments"]]) == ("open", None, [e["id"]])
    assert [u["id"] for u in store.unsent()] == [e["id"]]
    say(store, "yes")  # the whole of it, later: nothing has to be known about the part
    assert store.cards()[0]["state"] == "answered"


def test_a_part_is_one_event_however_often_it_is_sent(store):
    by_hand(store)
    more = {"text": "half", "request_id": "the-same-part"}
    assert say(store, "part", **more)["id"] == say(store, "part", **more)["id"]
    assert len(store.cards()[0]["comments"]) == 1


def test_only_a_card_of_his_own_hand_can_be_done_in_part(store):
    store.put_card(make_card())
    refused("bad_choice", say, store, "part", text="half")
    assert store.cards()[0]["comments"] == []


def test_a_part_is_refused_where_a_click_would_be(store):
    for cid in ("answered", "taken", "closed", "reworded"):
        by_hand(store, cid)
    first = say(store, card="answered", text="all of it")
    for seen in (0, first["id"]):  # an answered card is done with, also for the screen that knows the answer
        assert refused("changed", say, store, "part", card="answered", seen=seen).extra["answer"]["id"] == first["id"]
    taken = say(store, card="taken")
    store.follow_up("taken", "taken", None, "lane", taken["id"])
    refused("taken", say, store, "part", card="taken", seen=taken["id"])
    store.close_card("closed", "not needed")
    refused("closed", say, store, "part", card="closed")
    refused("reworded", say, store, "part", card="reworded", rev=9)
    assert all(c["comments"] == [] for c in store.cards())


def test_the_page_owns_the_word_part_on_a_card_of_his_own_hand():
    options = [{"id": "yes", "label": "done"}, {"id": "part", "label": "half"}]
    refused("bad_card", check_card, make_card(by_hand=True, options=options))
    check_card(make_card(options=options))


# ─── Append-only ─────────────────────────────────────────────────────


def test_the_database_refuses_to_edit_an_event(store):
    store.put_card(make_card())
    e = say(store, text="as he wrote it")
    with store._db() as db, pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db.execute("UPDATE events SET text='other words' WHERE id=?", (e["id"],))
    assert store.cards()[0]["answer"]["text"] == "as he wrote it"


def test_the_database_refuses_to_remove_an_event(store):
    store.put_card(make_card())
    taken = store.follow_up("q1", "taken", None, "lane", say(store)["id"])  # no other table points at this row
    with store._db() as db, pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db.execute("DELETE FROM events WHERE id=?", (taken["id"],))
    assert store.cards()[0]["state"] == "taken"


def test_the_database_takes_a_request_id_once(store):
    store.put_card(make_card())
    e = say(store)
    with store._db() as db, pytest.raises(sqlite3.IntegrityError, match="request_id"):
        db.execute("INSERT INTO events(card,kind,actor,at,request_id) VALUES('q1','comment','kim',1,?)",
                   (e["request_id"],))


def test_a_changed_answer_keeps_the_former_ones(store):
    store.put_card(make_card())
    first = say(store, text="first")
    second = say(store, "no", seen=first["id"], text="second")
    third = say(store, "yes", seen=second["id"])
    card = store.cards()[0]
    assert card["answer"]["id"] == third["id"]
    assert [(e["choice"], e["text"]) for e in card["changed_from"]] == [("yes", "first"), ("no", "second")]


# ─── The clock ───────────────────────────────────────────────────────


def test_the_newest_answer_counts_when_the_clock_goes_back(store, monkeypatch):
    store.put_card(make_card())
    clock = [2_000_000_000.0]
    monkeypatch.setattr(store_module.time, "time", lambda: clock[0])
    first = say(store)
    clock[0] -= 3600
    second = say(store, "no", seen=first["id"])
    card = store.cards()[0]
    assert card["answer"]["id"] == second["id"]
    assert [e["id"] for e in card["changed_from"]] == [first["id"]]
    refused("changed", say, store, "yes", seen=first["id"])
    say(store, "yes", seen=second["id"])  # the next click measures itself against the right one


def test_an_old_page_row_never_wins_over_a_new_answer(store):
    store.put_card(make_card())
    mine = say(store)
    late = {"card": "q1", "kind": "answer", "choice": None, "label": "old", "text": None, "actor": "kim",
            "at": mine["at"] + 9999, "source": "old", "source_id": "old-1"}
    assert store.carry_over([late, late]) == {"added": 1, "same": 1}
    assert store.carry_over([late]) == {"added": 0, "same": 1}
    card = store.cards()[0]
    assert card["answer"]["id"] == mine["id"]
    assert [e["source_id"] for e in card["changed_from"]] == ["old-1"]
    assert [e["id"] for e in store.unsent()] == [mine["id"]], "a carried row is not news for the lead"


# ─── One event per request ───────────────────────────────────────────


def test_the_same_request_again_is_the_same_event(store):
    store.put_card(make_card())
    rid = request_id()
    first = say(store, request_id=rid, text=" yes, but later ")
    again = say(store, request_id=rid, text="yes, but later")
    assert again == first
    assert len(store.answers_since(0)) == 1


def test_a_request_id_can_not_carry_something_else(store):
    store.put_card(make_card())
    store.put_card(make_card("q2"))
    rid = request_id()
    say(store, request_id=rid)
    for other in ({"choice": "no"}, {"card": "q2"}, {"text": "more"}, {"actor": "somebody"}):
        refused("bad_request", say, store, **{"choice": "yes", "request_id": rid, **other})
    assert len(store.answers_since(0)) == 1


def test_a_late_retry_hears_which_answer_stands(store):
    store.put_card(make_card())
    rid = request_id()
    first = say(store, request_id=rid)
    second = say(store, "no", seen=first["id"])
    back = store.say(card="q1", actor="kim", request_id=rid, choice="yes", seen=0, rev=1)
    assert (back["event"]["id"], back["standing"]["id"]) == (first["id"], second["id"])


def test_words_that_came_with_the_lost_click_are_not_saved_twice(store):
    """He wrote, clicked, got no reply and sent the words alone. That click had arrived with them."""
    store.put_card(make_card())
    store.put_card(make_card("q2"))
    rid = request_id()
    first = say(store, text="why not", request_id=rid)

    def words(text="why not", **more):
        return store.say(**{"card": "q1", "actor": "kim", "request_id": request_id(), "text": text, "after": [rid], **more})

    # Another click without a reply may stand behind it: that one never arrived.
    for after in ([rid], [rid, request_id()], [request_id(), rid]):
        assert (words(after=after)["event"]["id"], words(after=after)["standing"]["id"]) == (first["id"], first["id"])
    assert len(store.answers_since(0)) == 1
    for more in ({"text": "and when"}, {"card": "q2"}, {"actor": "somebody"}, {"after": [request_id()]}, {"after": []}):
        assert words(**more)["event"]["kind"] == "comment", more
    assert len(store.answers_since(0)) == 6


def test_the_reply_to_words_names_the_clicks_that_had_arrived(store):
    """An answer that something else stands beside, and one that is no answer at all, as well."""
    store.put_card(make_card(by_hand=True))
    store.put_card(make_card("q2"))
    ids = [request_id() for _ in range(4)]
    part = say(store, choice="part", request_id=ids[0])
    old = say(store, request_id=ids[1])
    say(store, choice="no", request_id=request_id(), seen=old["id"])
    say(store, card="q2", request_id=ids[2])
    words = {"card": "q1", "actor": "kim", "request_id": request_id(), "text": "and when", "after": ids}
    for _ in range(2):  # and the same to a retry of the words
        assert [e["id"] for e in store.say(**words)["came"]] == [part["id"], old["id"]]
    assert store.say(**{**words, "actor": "somebody", "request_id": request_id()})["came"] == []


def test_an_answer_is_never_taken_for_the_click_before_it(store):
    store.put_card(make_card())
    rid = request_id()
    first = say(store, text="why not", request_id=rid)
    second = store.say(card="q1", actor="kim", request_id=request_id(), choice="no", text="why not", seen=first["id"], rev=1,
                       after=[rid])
    assert (second["event"]["choice"], second["standing"]["id"]) == ("no", second["event"]["id"])


def test_two_writers_never_both_win(store, monkeypatch):
    """Both look at the same moment; the check and the insert must see one state."""
    store.put_card(make_card())
    met = threading.Barrier(2, timeout=0.5)
    real = Store.__dict__["_answer"].__func__

    def both_look(cls, db, card):
        row = real(cls, db, card)
        try:
            met.wait()
        except threading.BrokenBarrierError:
            pass  # right: the second one still waits for the first to finish
        return row

    monkeypatch.setattr(Store, "_answer", classmethod(both_look))

    def one(choice):
        try:
            return say(store, choice)["choice"]
        except Refused as e:
            return e.code

    with ThreadPoolExecutor(2) as pool:
        out = list(pool.map(one, ["yes", "no"]))
    assert sorted(out) in (["changed", "yes"], ["changed", "no"])
    assert len(store.answers_since(0)) == 1


def test_an_answer_is_read_back_after_the_commit(store, monkeypatch):
    """A commit that did not happen must not be reported as saved."""
    store.put_card(make_card())

    @contextmanager
    def lost(self):
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.execute("ROLLBACK")

    monkeypatch.setattr(Store, "_write", lost)
    with pytest.raises(RuntimeError, match="not found after the commit"):
        say(store)


def test_a_write_waits_for_the_disk(store):
    with store._db() as db:
        assert db.execute("PRAGMA synchronous").fetchone()[0] == 2  # FULL
        assert db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"


def test_a_refused_write_leaves_nothing_and_no_lock(store):
    store.put_card(make_card())
    refused("bad_choice", say, store, "maybe")
    assert store.answers_since(0) == [] and store.unsent() == []
    say(store)


def test_only_the_account_itself_can_read_the_database(store):
    with store._db() as db:
        db.execute("SELECT * FROM cards").fetchall()
        for f in store.path.parent.glob("board.db*"):
            assert f.stat().st_mode & 0o077 == 0, f.name
    assert store.path.parent.stat().st_mode & 0o077 == 0


def test_opening_the_same_database_again_changes_nothing(store):
    store.put_card(make_card())
    e = say(store)
    assert Store(store.path).cards()[0]["answer"]["id"] == e["id"]


# ─── Cards ───────────────────────────────────────────────────────────


def test_added_same_changed(store):
    assert store.put_card(make_card()) == "added"
    assert store.put_card(make_card()) == "same"
    assert store.put_card(make_card(what="clearer")) == "changed"
    assert store.put_card(make_card(what="clearer"), position=1) == "changed"
    card = store.cards()[0]
    assert (card["what"], card["position"], card["rev"]) == ("clearer", 1, 2), "a new place is no new wording"


def test_an_answered_card_keeps_its_words(store):
    store.put_card(make_card())
    say(store)
    refused("answered", store.put_card, make_card(what="something else"))
    refused("answered", store.close_card, "q1", "why")
    assert store.put_card(make_card()) == "same"
    assert store.cards()[0]["what"] == "what it is"


def test_a_closed_card_comes_back_when_it_is_added_again(store):
    store.put_card(make_card())
    store.close_card("q1", "settled elsewhere")
    assert store.cards()[0]["state"] == "closed"
    refused("closed", say, store)
    assert store.put_card(make_card()) == "changed"
    assert store.cards()[0]["state"] == "open"
    refused("no_card", store.close_card, "nope", "why")


def test_order_is_position_then_age(store):
    store.put_card(make_card("b"), at=2)
    store.put_card(make_card("a"), at=1)
    store.put_card(make_card("first"), at=3, position=1)
    assert [c["id"] for c in store.cards()] == ["first", "a", "b"]


BAD = {
    "not an object": ["a", "list"],
    "no id": {k: v for k, v in make_card().items() if k != "id"},
    "id with capitals": make_card("Q1"),
    "id with a path": make_card("../q1"),
    "id too long": make_card("q" * 65),
    "empty title": make_card(title="  "),
    "no what": {k: v for k, v in make_card().items() if k != "what"},
    "number as a title": make_card(title=5),
    "one option": make_card(options=[{"id": "yes", "label": "x"}]),
    "seven options": make_card(options=[{"id": f"o{i}", "label": "x"} for i in range(7)]),
    "option without words": make_card(options=[{"id": "yes", "label": ""}, {"id": "no", "label": "x"}]),
    "option twice": make_card(options=[{"id": "yes", "label": "x"}, {"id": "yes", "label": "y"}]),
    "recommends nothing we offer": make_card(recommended="maybe"),
    "source without https": make_card(sources=[{"label": "x", "url": "javascript:alert(1)"}]),
    "empty long part": make_card(more=[{"title": "x", "text": " "}]),
    "a field nobody knows": make_card(state="done"),
}


@pytest.mark.parametrize("card", BAD.values(), ids=BAD.keys())
def test_a_card_that_does_not_explain_itself_is_refused(store, card):
    refused("bad_card", store.put_card, card)
    assert store.cards() == []


ODD = {
    "recommended is a list": make_card(recommended=[]),
    "sources is a number": make_card(sources=5),
    "more is a number": make_card(more=5),
    "a source without a label": make_card(sources=[{"url": "https://x.test"}]),
    "number is an object": make_card(number={"a": 1}),
    "due is not a number JSON knows": make_card(due=math.nan),
    "the steps are a list": make_card(how=["open it", "press it"]),
    "by hand is a word": make_card(by_hand="yes"),
    "id ends with a line break": make_card("q1\n"),
    "option id ends with a line break": make_card(options=[{"id": "yes\n", "label": "x"}, {"id": "no", "label": "y"}],
                                                  recommended="no"),
}


@pytest.mark.parametrize("card", ODD.values(), ids=ODD.keys())
def test_a_card_with_odd_types_is_refused_too(card):
    refused("bad_card", check_card, card)


def test_what_only_he_can_do_keeps_its_steps(store):
    store.put_card(make_card(by_hand=True, how="1. Open the settings.\n2. Switch it on."))
    card, = store.cards()
    assert (card["by_hand"], card["how"]) == (True, "1. Open the settings.\n2. Switch it on.")


MAIL = "Some.One+tag@mail.example.com"
WITH_MAIL = {
    **{name: {name: f"用 {MAIL} 登录"} for name in ("title", "what", "how", "if_yes", "if_nothing", "recommend", "group")},
    "option yes": {"options": [{"id": "yes", "label": f"用{MAIL}"}, {"id": "no", "label": "不同意"}]},
    "sources": {"sources": [{"label": "the page", "url": "https://x.test"}, {"label": MAIL, "url": "https://x.test"}]},
    "more, its title": {"more": [{"title": MAIL, "text": "x"}]},
    "more, its text": {"more": [{"title": "x", "text": "y"}, {"title": "x", "text": f"<{MAIL}>"}]},
}


@pytest.mark.parametrize("name", WITH_MAIL)
def test_a_mail_address_he_would_not_see_is_refused(store, name):
    """The service shows [邮箱] in its place, so "sign in with ..." would tell him nothing."""
    e = refused("bad_card", store.put_card, make_card(**WITH_MAIL[name]))
    assert e.detail.startswith(name.split(",")[0] + ":") and "the company mail address" in e.detail
    assert "example.com" not in e.detail
    store.put_card(make_card())
    refused("bad_card", store.put_card, make_card(**WITH_MAIL[name]))
    assert (store.cards()[0]["rev"], store.cards()[0]["what"]) == (1, "what it is"), "a change is refused as well"


def test_only_a_mail_address_is_one(store):
    assert store.put_card(make_card(what="Ask @lee at 5 @ the office, 你的公司邮箱, a@b")) == "added"
    old = {"id": "old", "title": f"用 {MAIL} 登录", "what": MAIL}
    assert store.put_card(old, source="old") == "added", "an old question is carried over as it was"


def test_a_carried_question_and_a_new_one_do_not_share_an_id(store):
    store.put_card(make_card())
    with pytest.raises(Refused):
        store.put_card({"id": "q1", "title": "an old question without options"}, source="old")


# ─── What a lane may do ──────────────────────────────────────────────


def test_a_lane_takes_the_answer_it_read(store):
    store.put_card(make_card())
    refused("no_answer", store.follow_up, "q1", "taken", None, "l", 1)
    first = say(store)
    second = say(store, "no", seen=first["id"], text="wait")
    stale = refused("changed", store.follow_up, "q1", "taken", None, "l", first["id"])
    assert "不同意" in stale.detail and "wait" in stale.detail and str(second["id"]) in stale.detail
    store.follow_up("q1", "taken", None, "l", second["id"], read=second["id"])
    assert store.cards()[0]["state"] == "taken"
    refused("taken", say, store, "yes", seen=second["id"])
    refused("empty", store.follow_up, "q1", "done", "  ", "l", second["id"])
    store.follow_up("q1", "done", "it is live", "l", second["id"])
    card = store.cards()[0]
    assert (card["state"], card["done"]["text"], card["done"]["actor"]) == ("done", "it is live", "l")
    refused("taken", say, store, "yes", seen=second["id"])


def test_a_card_belongs_to_its_lane(store):
    store.put_card(make_card("q1", lane="a"))
    with pytest.raises(Refused, match="lane a"):
        store.put_card(make_card("q1", lane="b", title="Something else?"))
    assert store.put_card(make_card("q1", lane="a", title="Said better?")) == "changed"


def test_two_lanes_do_not_take_the_same_answer(store):
    store.put_card(make_card())
    e = say(store)
    store.follow_up("q1", "taken", None, "lane-a", e["id"])
    with pytest.raises(Refused):
        store.follow_up("q1", "taken", None, "lane-b", e["id"])


# ─── His words ───────────────────────────────────────────────────────


def test_text_limits(store):
    store.put_card(make_card())
    refused("empty", say, store, None, text=" \n ")
    refused("empty", say, store, None)
    refused("too_long", say, store, None, text="字" * (MAX_TEXT + 1))
    assert len(say(store, None, text="字" * MAX_TEXT)["text"]) == MAX_TEXT
    for bad in ("", "short", "x" * 65, "with a space"):
        refused("bad_request", say, store, request_id=bad)


@pytest.mark.parametrize("text", ["nul \x00 inside", "👍🏽 好", "a\u2028b", "it's; \"quoted\" -- 100%"])
def test_words_come_back_as_he_wrote_them(store, text):
    store.put_card(make_card())
    say(store, None, text=text)
    assert store.cards()[0]["comments"][0]["text"] == text


# ─── Readings ────────────────────────────────────────────────────────


def test_a_failed_reading_keeps_the_last_good_one(store):
    store.put_snapshot("lanes", {"n": 1}, at=100)
    store.fail_snapshot("lanes", "x" * 999)
    s = store.snapshots()["lanes"]
    assert (s["body"], s["at"], len(s["error"])) == ({"n": 1}, 100, 300)
    assert s["tried_at"] > 100
    store.put_snapshot("lanes", {"n": 2})
    assert store.snapshots()["lanes"]["error"] is None


def test_two_changes_of_one_reading_both_count(store):
    def add(n):
        store.change_snapshot("directions", lambda body: {"items": [*((body or {}).get("items", [])), n]})

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(add, range(16)))
    assert sorted(store.snapshots()["directions"]["body"]["items"]) == list(range(16))


def test_plain_sentences(store):
    store.put_plain({"k1": "一", "k2": "二"})
    store.put_plain({"k1": "新"})
    assert store.get_plain(["k1", "k2", "k3"]) == {"k1": "新", "k2": "二"}
    assert store.get_plain([]) == {}


@pytest.mark.skipif(os.geteuid() == 0, reason="root writes everywhere")
def test_a_folder_that_can_not_be_written_is_an_error(tmp_path):
    (tmp_path / "locked").mkdir(mode=0o500)
    with pytest.raises(OSError):
        Store(tmp_path / "locked/data/board.db")
