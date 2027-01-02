"""Notes: his notes, their states, who may see them, and what a lane may write on one."""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

import board.app as app_module
from board.app import create_app
from board.notes import MAX_ITEMS, Notes
from board.notify import deliver
from board.store import Refused, Store

from .conftest import FIRST_LINE, PROOF, click, headers, make_card, request_id
from .test_app import FOREIGN

ITEM = {"id", "text", "at", "request_id", "from", "into", "state", "since", "unread", "place", "say", "card", "picks",
        "can", "last", "thread"}
EVENT = {"id", "kind", "by", "text", "at", "link", "card", "request_id"}
MAIL = "Some.One@mail.example.com"


# ─── He, a lane, and the clock ───────────────────────────────────────


def post(client, do: str, **body):
    return client.post("/api/note", json={"do": do, "request_id": request_id(), **body})


def add(client, *items: str, **more) -> list[dict]:
    r = post(client, "add", items=list(items), **more)
    assert r.status_code == 200, r.text
    return r.json()["items"]


def notes(client) -> dict:
    return client.get("/api/state").json()["notes"]


def note(client, number: int = 1) -> dict:
    return next(i for i in notes(client)["items"] if i["id"] == number)


def reply(client, text: str = "one more thing", number: int = 1, **more):
    return post(client, "reply", note=number, text=text, **more)


def press(client, do: str, number: int = 1, seen: int | None = None, **more):
    return post(client, do, note=number, seen=note(client, number)["last"] if seen is None else seen, **more)


def us(app, state: str, number: int = 1, text: str | None = "一句话", lane: str = "lane-a", read: int | None = None,
       **more) -> int:
    all_notes = Notes(app.state.store)
    return all_notes.say(number, read=all_notes.item(number)["last"] if read is None else read, state=state, lane=lane,
                         owner="kim", text=text, **more)


def split(app, *pieces: str, number: int = 1, lane: str = "lane-a", **more) -> tuple[list[int], list[str]]:
    all_notes = Notes(app.state.store)
    if "read" not in more:
        more["read"] = all_notes.item(number)["last"]
    return all_notes.split(number, **{"lane": lane, "owner": "kim", "pieces": list(pieces), **more})


def refused(code: str, call, *args, **kw) -> Refused:
    with pytest.raises(Refused) as e:
        call(*args, **kw)
    assert e.value.code == code, e.value.detail
    return e.value


def log_lines(cfg) -> list[str]:
    return cfg.log_path.read_text()[len(FIRST_LINE):].splitlines()


def kept(app) -> tuple[int, ...]:
    with sqlite3.connect(app.state.store.path) as db:
        return tuple(db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                     for t in ("notes", "note_events", "note_requests", "note_outbox"))


@pytest.fixture
def clock(monkeypatch):
    """The time stands still until a test moves it."""
    class Clock:
        now = 1_798_675_200.0

        def go(self, minutes: float) -> float:
            self.now += minutes * 60
            return self.now

    c = Clock()
    monkeypatch.setattr(time, "time", lambda: c.now)
    return c


# ─── A pile ──────────────────────────────────────────────────────────


def test_a_pile_becomes_one_note_for_each_line_in_order(client):
    made = add(client, "查 A", "  查 B\n  两行  ", "查 C")
    assert [(i["id"], i["text"], i["state"], i["place"], i["can"]) for i in made] == [
        (1, "查 A", "new", 1, ["drop"]), (2, "查 B\n  两行", "new", 2, ["first", "drop"]), (3, "查 C", "new", 3, ["first", "drop"])]
    assert notes(client) == {"count": 0, "items": made}
    for i in made:
        assert set(i) == ITEM
        assert (i["unread"], i["thread"], i["say"], i["card"], i["from"], i["into"]) == (True, [], None, None, None, [])
        assert i["picks"] == []
        assert i["since"] == i["at"]
    assert len({i["request_id"] for i in made}) == 1
    assert [i["last"] for i in made] == [1, 2, 3], "their events have a row of numbers of their own"


def test_a_pile_is_saved_whole_or_not_at_all(app, client):
    with sqlite3.connect(app.state.store.path) as db:
        db.execute("CREATE TRIGGER boom BEFORE INSERT ON notes WHEN NEW.text='third' BEGIN SELECT RAISE(ABORT,'full'); END")
    body = {"items": ["first", "second", "third"], "request_id": "request-pile"}
    r = post(client, "add", **body)
    assert (r.status_code, r.json()) == (500, {"error": "failed"})
    assert kept(app) == (0, 0, 0, 0)
    with sqlite3.connect(app.state.store.path) as db:
        db.execute("DROP TRIGGER boom")
    assert [i["text"] for i in post(client, "add", **body).json()["items"]] == ["first", "second", "third"]


@pytest.mark.parametrize(("items", "status", "code"), [
    ([], 422, "empty"), (["a", " \n\u3000"], 422, "empty"),
    (["a", "\u200b\ufeff"], 422, "empty"), (["a", "\x1f\x85\u2028"], 422, "empty"), (["x"] * (MAX_ITEMS + 1), 413, "too_many"),
    (["a", "字" * 4001], 413, "too_long"), (["字" * 4000] * 4 + ["x"], 413, "too_long"),
], ids=["none", "a blank one", "one nobody can see", "one of control characters", "51", "one of 4001", "16001 together"])
def test_a_pile_that_does_not_fit_is_refused_whole(app, client, items, status, code):
    r = post(client, "add", items=items)
    assert (r.status_code, r.json()["error"]) == (status, code)
    assert kept(app) == (0, 0, 0, 0)


def test_characters_nobody_sees_stay_inside_his_words(client):
    family = "\U0001f468\u200d\U0001f469\u200d\U0001f467 查\u200b A"
    assert [i["text"] for i in add(client, family)] == [family]
    assert reply(client, "\u200b").json()["error"] == "empty"


def test_the_largest_pile_fits(client):
    assert len(add(client, *["👍" * 320] * MAX_ITEMS)) == MAX_ITEMS
    assert len(add(client, *["字" * 4000] * 4)) == 4


BAD = {
    "a list": [], "a text": "x", "no do": {"do": None}, "an unknown do": {"do": "close", "note": 1, "seen": 1},
    "do is a list": {"do": ["add"]}, "no items": {"items": None}, "items is a text": {"items": "abc"},
    "an item is a number": {"items": ["a", 1]}, "after is a text": {"after": "abc"}, "after holds a number": {"after": [1]},
    "no request id": {"request_id": None}, "a short request id": {"request_id": "x"},
    "a request id with a break": {"request_id": "request-1\n"},
    "half an emoji": {"items": ["ok", "\ud83d"]}, "half an emoji in after": {"after": ["\ud83d"]},
    "note is a text": {"do": "reply", "note": "1", "text": "a"}, "note is true": {"do": "reply", "note": True, "text": "a"},
    "reply without words": {"do": "reply", "note": 1}, "seen is missing": {"do": "drop", "note": 1},
    "seen is true": {"do": "drop", "note": 1, "seen": True}, "seen is no whole number": {"do": "drop", "note": 1, "seen": 1.0},
}


@pytest.mark.parametrize("body", BAD.values(), ids=BAD.keys())
def test_a_bad_body_is_refused_and_saves_nothing(app, client, body):
    add(client, "a")
    before = kept(app)
    if isinstance(body, dict):
        body = {"do": "add", "request_id": request_id(), "items": ["b"], **body}
    r = client.post("/api/note", content=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    assert (r.status_code, r.json()["error"]) == (400, "bad_request")
    assert kept(app) == before


def test_no_such_note(client):
    add(client, "a")
    for number in (0, 2, -1, 10**30):
        for r in (reply(client, number=number), press(client, "drop", number, seen=1)):
            assert (r.status_code, r.json()["error"]) == (404, "no_note")
    r = reply(client, " ", number=9)
    assert (r.status_code, r.json()["error"]) == (422, "empty")


# ─── The same press again ────────────────────────────────────────────


def test_a_retry_brings_the_same_pile_as_it_is_now(app, client):
    body = {"items": ["a", "b"], "request_id": "request-pile"}
    first = post(client, "add", **body).json()
    us(app, "doing")
    again = post(client, "add", **body).json()
    assert [i["id"] for i in again["items"]] == [i["id"] for i in first["items"]] == [1, 2]
    assert again["items"][0]["state"] == "doing"
    assert kept(app)[0] == 2 and again["already"] == again["came"] == []


def test_a_retry_of_a_reply_and_of_a_press(app, client):
    add(client, "a")
    said = reply(client, "b", request_id="request-reply").json()
    seen = note(client)["last"]
    dropped = press(client, "drop", seen=seen, request_id="request-drop").json()
    assert reply(client, "b", request_id="request-reply").json()["saved"] == said["saved"]
    # Asked before any other rule: this press would be refused by now.
    again = press(client, "drop", seen=seen, request_id="request-drop")
    assert (again.status_code, again.json()) == (200, dropped)
    assert [e["kind"] for e in note(client)["thread"]] == ["reply", "drop"]


@pytest.mark.parametrize("other", [
    {"do": "add", "items": ["a", "c"]}, {"do": "add", "items": ["b", "a"]}, {"do": "reply", "note": 1, "text": "a"},
    {"do": "drop", "note": 1, "seen": 1}], ids=["other words", "another order", "a reply", "a press"])
def test_a_request_id_carries_one_thing(app, client, other):
    add(client, "a", "b", request_id="request-pile")
    before = kept(app)
    r = client.post("/api/note", json={**other, "request_id": "request-pile"})
    assert (r.status_code, r.json()["error"]) == (400, "bad_request")
    assert kept(app) == before


def test_a_line_added_after_a_lost_reply_is_the_only_new_note(client):
    add(client, "a", "b", "a", request_id="request-1")
    r = post(client, "add", items=["a", "b", "c", "a", "a"], after=["request-1", "request-not-here"], request_id="request-2").json()
    assert [i["id"] for i in r["items"]] == [1, 2, 4, 3, 5], "each earlier note stands for one line"
    assert (r["already"], [i["id"] for i in r["came"]]) == ([1, 2, 3], [1, 2, 3])
    third = post(client, "add", items=["b", "c"], after=["request-1", "request-2"]).json()
    assert [i["id"] for i in third["items"]] == third["already"] == [2, 4]
    assert [i["id"] for i in third["came"]] == [1, 2, 3, 4, 5], "also those whose line he has taken out"
    assert [i["id"] for i in add(client, "a")] == [6], "without `after` the same words are a new note"


def test_words_of_a_reply_that_came_are_not_saved_twice(client):
    add(client, "a", "other")
    first = reply(client, "b", request_id="request-1").json()["saved"]
    reply(client, "b", 2, request_id="request-2")
    again = reply(client, "b", after=["request-1", "request-2"], request_id="request-3").json()
    assert (again["saved"], again["came"]) == (first, [first]), "the reply on the other note is not named"
    more = reply(client, "c", after=["request-1", "request-3"]).json()
    assert more["saved"]["text"] == "c" and more["came"] == [first]
    assert [e["text"] for e in note(client)["thread"]] == ["b", "c"]


def test_many_at_once_with_one_number_bring_one_note(store):
    with ThreadPoolExecutor(12) as pool:
        out = list(pool.map(lambda _: Notes(store).press(do="add", actor="kim", request_id="request-same", items=["a"]),
                            range(24)))
    assert {o["items"][0]["id"] for o in out} == {1} and len(Notes(store).items()) == 1


def test_what_is_not_on_the_disk_is_not_called_saved(app, client, monkeypatch):
    monkeypatch.setattr(Notes, "items", lambda _: [])
    r = post(client, "add", items=["a"])
    assert (r.status_code, r.json()) == (500, {"error": "failed"})


# ─── The states ──────────────────────────────────────────────────────

DROP, OK = ["drop"], ["ok"]
WALKS = {  # what happens, one after another -> state, unread, what he can press
    "new": ("", "new", True, DROP),
    "words on a new one": ("reply", "new", True, DROP),
    "seen": ("seen", "seen", False, DROP),
    "words on a seen one": ("seen reply", "seen", True, DROP),
    "doing": ("doing", "doing", False, DROP),
    "words while we work": ("doing reply", "doing", True, DROP),
    "read again": ("doing reply doing", "doing", False, DROP),
    "asking": ("doing asking", "asking", False, DROP),
    "his answer, begun": ("doing asking reply", "doing", True, DROP),
    "his answer, not begun": ("seen asking reply", "seen", True, DROP),
    "asked at once": ("asking reply", "seen", True, DROP),
    "asked twice, begun": ("doing asking asking reply", "doing", True, DROP),
    "asked on a finished one": ("doing done asking reply", "seen", True, DROP),
    "done": ("done", "done", False, OK),
    "kept": ("kept", "kept", False, OK),
    "closed": ("done ok", "closed", False, []),
    "withdrawn": ("doing drop", "withdrawn", False, []),
    "words on a done one": ("doing done reply", "seen", True, DROP),
    "words on a kept one": ("kept reply", "seen", True, DROP),
    "words on a closed one": ("done ok reply", "seen", True, DROP),
    "words on a withdrawn one": ("drop reply", "seen", True, DROP),
    "first changes no state": ("seen first", "seen", False, DROP),
}


def walk(app, client, *steps: str) -> None:
    for step in steps:
        if step == "reply":
            assert reply(client).status_code == 200
        elif step in ("first", "drop", "ok"):
            assert press(client, step).status_code == 200, step
        else:
            us(app, step)


@pytest.mark.parametrize(("steps", "state", "unread", "can"), WALKS.values(), ids=WALKS.keys())
def test_the_state_after(app, client, steps, state, unread, can):
    add(client, "a")
    walk(app, client, *steps.split())
    i = note(client)
    assert (i["state"], i["unread"], i["can"]) == (state, unread, can)
    assert (i["place"] is not None) == (state in ("new", "seen"))
    assert [e["kind"] for e in i["thread"]] == steps.split()
    assert notes(client)["count"] == int(state in ("done", "kept"))


def test_since_is_when_it_came_into_the_state(app, client, clock):
    add(client, "a")
    began = clock.go(5)
    us(app, "doing")
    clock.go(5)
    us(app, "doing", text="still at it")
    i = note(client)
    assert (i["since"], i["say"]["text"]) == (began, "still at it")
    clock.go(5)
    reply(client)
    assert note(client)["since"] == began
    asked = clock.go(5)
    us(app, "asking")
    assert note(client)["since"] == asked
    clock.go(1440)
    reply(client)
    assert (note(client)["state"], note(client)["since"]) == ("doing", began), "the work began before we asked"


def test_a_question_does_not_move_the_beginning_of_the_work(app, client, clock):
    add(client, "a", "b")
    began = clock.go(5)
    us(app, "doing")
    clock.go(5)
    us(app, "asking")
    clock.go(5)
    us(app, "asking", text="or this one?")
    clock.go(5)
    us(app, "doing", text="I have found it myself")
    assert note(client)["since"] == began
    us(app, "asking")
    clock.go(5)
    us(app, "seen")
    again = clock.go(5)
    us(app, "doing")
    assert note(client)["since"] == again, "it was laid down in between"
    us(app, "asking", 2)
    answered = clock.go(5)
    reply(client, number=2)
    assert (note(client, 2)["state"], note(client, 2)["since"]) == ("seen", answered), "nobody had begun it"


def test_an_event_as_the_page_gets_it(app, client):
    add(client, "a")
    us(app, "doing", lane="lane-with-a-name", url="https://example.com/x", label="the page")
    us(app, "seen", text=None, lane="lane-with-a-name")
    r = client.get("/api/state")
    i = r.json()["notes"]["items"][0]
    assert all(set(e) == EVENT for e in i["thread"])
    assert i["thread"][0]["link"] == {"url": "https://example.com/x", "label": "the page"}
    assert [(e["by"], e["text"], e["request_id"]) for e in i["thread"]] == [("us", "一句话", None), ("us", None, None)]
    assert i["say"] == i["thread"][0], "the newest one that has words"
    assert "lane-with-a-name" not in r.text, "no lane is named to the page"


# ─── The order, and the line ─────────────────────────────────────────


def test_the_order_of_the_page(app, client, clock):
    add(client, *"abcdefghijkl")
    for number, state in ((3, "asking"), (1, "asking"), (4, "done"), (5, "kept"), (7, "doing"), (6, "doing"), (8, "done"),
                          (2, "seen")):
        clock.go(1)
        us(app, state, number)
    press(client, "ok", 8)
    clock.go(1)
    press(client, "drop", 9)
    assert [(i["id"], i["state"], i["place"]) for i in notes(client)["items"]] == [
        (3, "asking", None), (1, "asking", None), (5, "kept", None), (4, "done", None), (7, "doing", None), (6, "doing", None),
        (2, "seen", 1), (10, "new", 2), (11, "new", 3), (12, "new", 4), (9, "withdrawn", None), (8, "closed", None)]
    assert notes(client)["count"] == 2  # the two results; the two that ask are counted with the questions


def line(client) -> list[int]:
    return [i["id"] for i in notes(client)["items"] if i["place"]]


def test_first_means_first_until_it_is_finished(app, client):
    add(client, *"abcd")
    assert press(client, "first", 3).json()["item"]["place"] == 1
    press(client, "first", 4)
    assert line(client) == [4, 3, 1, 2]
    assert note(client, 4)["can"] == ["drop"] and note(client, 3)["can"] == ["first", "drop"]
    us(app, "doing", 3)
    us(app, "seen", 3)
    assert line(client) == [4, 3, 1, 2], "it is kept while we work on it"
    for state in ("done", "kept"):
        us(app, state, 4)
        reply(client, number=4)
        assert line(client) == [3, 1, 2, 4], "opened again it stands by its number"
        press(client, "first", 4)
    press(client, "drop", 4)
    reply(client, number=4)
    assert line(client) == [3, 1, 2, 4]


# ─── A choice on a card ──────────────────────────────────────────────


@pytest.fixture
def asked(app, client, clock):
    """Note 1 waits for his choice on card q1."""
    app.state.store.put_card(make_card())
    app.state.store.put_card(make_card("q2"))
    add(client, "a")
    clock.began = clock.now
    us(app, "doing")
    clock.go(10)
    us(app, "asking", card="q1")
    clock.go(10)
    return clock


def test_a_note_and_its_card_point_at_each_other(app, client, asked):
    i = note(client)
    assert (i["state"], i["card"]) == ("asking", {"id": "q1", "title": "title of q1", "state": "open", "label": None})
    assert i["thread"][-1]["card"] == "q1"
    add(client, "b")
    us(app, "asking", 2, card="q1")
    us(app, "asking", 2)
    assert note(client, 2)["card"] is None, "the newest asking names none"
    assert {c["id"]: c["from_notes"] for c in client.get("/api/state").json()["cards"]} == {"q1": [1, 2], "q2": []}
    click(client)
    assert client.get("/api/state").json()["decided"][0]["from_notes"] == [1, 2]


def test_his_answer_on_the_card_ends_the_asking(app, client, asked):
    click(client, choice=None, text="a comment decides nothing")
    assert note(client)["state"] == "asking"
    at = asked.go(1)
    first = click(client).json()["saved"]["id"]
    i = note(client)
    assert (i["state"], i["since"], i["unread"], i["card"]["state"], i["card"]["label"]) == (
        "doing", asked.began, True, "answered", "同意")
    assert i["picks"] == [{"id": first, "card": "q1", "title": "title of q1", "label": "同意", "at": at}]
    asked.go(1)
    refused("changed", us, app, "doing")
    us(app, "doing", answer=first)
    assert (note(client)["state"], note(client)["since"], note(client)["unread"]) == ("doing", asked.began, False)


def test_a_choice_he_changes_is_news(app, client, run, asked):
    first = click(client).json()["saved"]["id"]
    asked.go(1)
    us(app, "doing", answer=first, text="好，在买。")
    at = asked.go(1)
    second = click(client, choice="no", seen=first).json()["saved"]["id"]
    i = note(client)
    assert (i["state"], i["unread"], i["card"]["label"]) == ("doing", True, "不同意")
    assert [(p["id"], p["label"], p["at"]) for p in i["picks"]] == [(first, "同意", at - 120), (second, "不同意", at)]
    for old in (0, first):
        e = refused("changed", us, app, "done", answer=old)
        assert f"answer {second} on card q1: 不同意" in e.detail and e.detail.endswith(f"use --read {i['last']} --answer {second}")
    refused("changed", split, app, "a", answer=first)
    asked.go(16)
    assert run("note", "stale")[:2] == (1, "unread 16 min #1 a\n1 of 1 open notes wait for news from us\n")
    us(app, "doing", answer=second)
    assert note(client)["unread"] is False
    us(app, "doing")  # once somebody has written, it is read


def test_a_choice_after_his_words_is_news_too(app, client, asked):
    reply(client, "不续了")
    asked.go(1)
    us(app, "seen")
    at = asked.go(1)
    pick = click(client).json()["saved"]["id"]
    assert (note(client)["state"], note(client)["since"], note(client)["unread"]) == ("seen", at - 60, True)
    refused("changed", us, app, "doing")
    us(app, "done", answer=pick)
    asked.go(1)
    click(client, choice="no", seen=pick)
    assert (note(client)["state"], note(client)["unread"]) == ("seen", True), "a result he has overtaken is opened again"


def test_two_cards_answered_in_the_other_order(app, client, asked):
    us(app, "asking", card="q2")
    asked.go(1)
    later = click(client, "q2").json()["saved"]["id"]
    asked.go(1)
    us(app, "asking", answer=later)
    asked.go(1)
    newest = click(client, "q1", choice="no").json()["saved"]["id"]
    i = Notes(app.state.store).item(1)
    assert [(p["id"], p["card"]) for p in i["picks"]] == [(later, "q2"), (newest, "q1")]
    assert (i["state"], i["unread"], i["unread_since"], i["answer"]) == ("asking", True, asked.now, newest), "the question in words still waits"
    e = refused("changed", us, app, "doing", answer=later)
    assert f"answer {newest} on card q1" in e.detail


@pytest.mark.parametrize("newer", ["q2", None])
def test_a_choice_on_an_older_card_leaves_the_newer_question(app, client, asked, newer):
    us(app, "asking", card=newer, text="and what colour?")
    since = note(client)["since"]
    asked.go(1)
    pick = click(client).json()["saved"]["id"]
    i = note(client)
    assert (i["state"], i["since"], i["unread"], notes(client)["count"]) == ("asking", since, True, 0)  # it is counted with the questions
    assert i["card"] == (newer and {"id": "q2", "title": "title of q2", "state": "open", "label": None})
    us(app, "asking", card=newer, text="read; the colour is still open", answer=pick)
    asked.go(1)
    if newer:
        click(client, newer)
    else:
        reply(client, "red")
    assert (note(client)["state"], note(client)["since"], notes(client)["count"]) == ("doing", asked.began, 0)


def test_the_first_choice_nobody_has_read_counts_whatever_card_it_is_on(app, client, run, asked):
    us(app, "asking", card="q2")
    first = asked.go(1)
    click(client, "q2")
    asked.go(10)
    click(client, "q1")
    assert Notes(app.state.store).item(1)["unread_since"] == first
    asked.go(6)
    assert run("note", "stale")[1].startswith("unread 16 min #1 a\n")


def test_a_choice_on_a_dropped_note_does_not_bring_it_back(client, asked):
    press(client, "drop")
    asked.go(1)
    click(client)
    assert (note(client)["state"], note(client)["unread"], len(note(client)["picks"])) == ("withdrawn", False, 1)


@pytest.fixture
def straight(app, client, clock):
    """Three notes; a lane asks with a card about the first one before it has begun any work."""
    app.state.store.put_card(make_card())
    app.state.store.put_card(make_card("q2"))
    add(client, "a", "b", "c")
    clock.go(1)
    us(app, "asking", card="q1")
    clock.go(1)
    return clock


def test_a_choice_taken_up_on_the_card_waits_no_more(app, client, run, straight):
    pick = click(client).json()["saved"]["id"]
    assert (note(client)["place"], line(client)) == (1, [1, 2, 3]), "nobody has read it: it stands in the line"
    press(client, "first", 3)
    for command in ("take", "done"):
        words = ["好了。"] if command == "done" else []
        assert run(command, "q1", "--answer", str(pick), "--lane", "x", *words)[0] == 0
        i = note(client)
        assert (i["state"], i["unread"], i["place"], i["can"]) == ("seen", True, None, ["drop"])
        assert [(note(client, n)["place"], note(client, n)["can"]) for n in (3, 2)] == [(1, ["drop"]), (2, ["first", "drop"])]
        assert [n["id"] for n in notes(client)["items"]] == [1, 3, 2]
    assert "place" not in run("note", "list")[1].splitlines()[0]
    straight.go(1)
    reply(client, "要黑的")
    assert note(client)["place"] == 2, "words of his that nobody has read wait in the line"
    straight.go(1)
    us(app, "seen", answer=pick)
    assert (note(client)["place"], note(client)["can"]) == (2, ["first", "drop"])


def test_a_choice_nobody_has_taken_up_keeps_the_place(app, client, run, straight):
    us(app, "asking", card="q2")
    straight.go(1)
    pick = click(client).json()["saved"]["id"]
    click(client, "q2")
    assert run("take", "q1", "--answer", str(pick), "--lane", "x")[0] == 0
    assert note(client)["place"] == 1, "the choice on the other card is not read"


def test_a_card_taken_back_ends_the_asking_too(app, client, asked):
    asked.go(1)
    app.state.store.close_card("q1", "not needed")
    i = note(client)
    assert (i["state"], i["since"], i["unread"], i["card"]["state"], i["card"]["label"]) == (
        "doing", asked.began, False, "closed", None)
    us(app, "asking", card="q2")
    asked.go(1)
    us(app, "asking", text="或者直接告诉我")
    asked.go(1)
    app.state.store.close_card("q2", "not needed")
    assert note(client)["state"] == "asking", "we wait for his words, not for the card any more"


def test_after_his_words_the_card_moves_the_note_no_more(client, asked):
    at = asked.now
    reply(client)
    assert note(client)["state"] == "doing", "his words answer the card too"
    asked.go(16)
    click(client)
    assert (note(client)["state"], note(client)["since"], note(client)["unread"]) == ("doing", asked.began, True)
    assert Notes(client.app.state.store).item(1)["unread_since"] == at


# ─── A press on something that has changed ───────────────────────────


@pytest.mark.parametrize(("do", "steps"), [
    ("first", "doing"), ("first", "asking"), ("first", "done"), ("first", "drop"), ("drop", "done"), ("drop", "kept"),
    ("drop", "done ok"), ("drop", "drop"), ("ok", ""), ("ok", "seen"), ("ok", "doing"), ("ok", "asking"), ("ok", "done ok"),
])
def test_a_press_the_state_does_not_have(app, client, do, steps):
    add(client, "a")
    walk(app, client, *steps.split())
    before = note(client)
    r = press(client, do)
    assert (r.status_code, r.json()["error"], r.json()["item"]) == (409, "changed", before)
    assert note(client) == before


def test_he_never_signs_for_a_result_he_has_not_seen(app, client):
    add(client, "a")
    seen = us(app, "done", text="it is live")
    us(app, "done", text="no, it is not live")
    assert press(client, "ok", seen=seen).status_code == 409
    assert note(client)["state"] == "done"
    assert press(client, "ok").status_code == 200


@pytest.mark.parametrize("do", ["first", "drop"])
def test_an_old_press_never_wins_over_later_words_of_his(app, client, do):
    add(client, "a", "b")
    seen = note(client, 2)["last"]
    us(app, "seen", 2)
    reply(client, "wait, do it", 2)
    assert press(client, do, 2, seen=seen).status_code == 409
    us(app, "seen", 2)
    assert press(client, do, 2, seen=note(client, 2)["thread"][1]["id"]).status_code == 200, "our own news does not stop him"


@pytest.mark.parametrize("do", ["first", "drop"])
def test_a_press_on_the_whole_text_is_refused_once_it_is_split(app, client, do):
    add(client, "先做别的", "把旧网站删掉，把域名退掉，把合同也停了")
    seen = note(client, 2)["last"]
    split(app, "把旧网站删掉", number=2)
    r = press(client, do, 2, seen=seen)
    assert (r.status_code, r.json()["error"], r.json()["item"]["into"]) == (409, "changed", [3])
    assert note(client, 2)["state"] == "seen"
    assert press(client, do, 2).status_code == 200, "now he has seen what went out of it"


@pytest.mark.parametrize("seen", [-1, 0, 2, 99, 10**30])
def test_a_number_that_was_never_shown(client, seen):
    add(client, "a", "b")
    assert press(client, "drop", seen=seen).status_code == 409


def test_a_reply_is_never_refused_because_somebody_wrote(app, client):
    add(client, "a")
    us(app, "done")
    r = reply(client, "not yet").json()
    assert (r["saved"]["text"], r["saved"]["by"], r["item"]["last"], r["came"]) == ("not yet", "you", r["saved"]["id"], [])


# ─── Who may see and who may write ───────────────────────────────────


@pytest.mark.parametrize("login", ["lee", "sam", "pat"])
def test_a_reader_learns_nothing_of_the_notes(app, cfg, client, anybody, login):
    app.state.store.put_card(make_card())
    app.state.store.put_card(make_card("q2"))
    click(client, "q2")

    def reads():
        r = anybody.get("/api/state", headers=headers(login))
        assert r.status_code == 200
        return r

    before = reads()
    add(client, "a secret plan", "another")
    us(app, "asking", card="q1", text="which way")
    us(app, "done", 2)
    after = reads()
    assert "notes" not in after.json()
    assert after.json()["cards"] and after.json()["decided"]
    assert all("from_notes" not in c for k in ("cards", "decided") for c in after.json()[k])
    assert before.headers["etag"] == after.headers["etag"], "a changed tag would tell that something happened"
    assert anybody.get("/api/state", headers=headers(login, **{"If-None-Match": before.headers["etag"]})).status_code == 304
    assert not [w for w in ("secret", "another", "which way") if w in after.text]
    held = kept(app)
    for body in ({"do": "add", "items": ["x"]}, {"do": "reply", "note": 1, "text": "x"}, {"do": "drop", "note": 1, "seen": 3},
                 {"do": "drop", "note": 99, "seen": 3}, "no object"):
        if isinstance(body, dict):
            body["request_id"] = request_id()
        r = anybody.post("/api/note", headers=headers(login), json=body)
        assert (r.status_code, r.json()) == (403, {"error": "only_owner"})
    assert kept(app) == held and len(log_lines(cfg)) == 3


def test_only_an_open_question_of_its_own_says_that_a_lane_waits_for_him(app, client, anybody):
    store, row = app.state.store, {"state": "asks", "why": "x", "asks_source": "the words on its screen"}
    lanes = [{"name": n, **row} for n in ("open9", "done9", "chat9", "talks9", "sends9", "none9")]
    store.put_snapshot("lanes", {"counts": {}, "lanes": lanes})
    store.put_card(make_card("o1", title="May the old files go?", lane="open9"))
    store.put_card(make_card("d1", lane="done9"))
    store.put_card(make_card("a" * 64, title="the whole letter", lane="sends9"))
    click(client, "d1")
    add(client, "his plan", "his other plan")
    us(app, "asking", text="which way", lane="chat9")
    us(app, "doing", 2, lane="talks9")

    def his(caller, login: str) -> dict:
        body = caller.get("/api/state", headers=headers(login)).json()["lanes"]["body"]
        shown = {x["asks_source"] for x in body["lanes"]}
        assert shown == ({"the words on its screen"} if login == "kim" else {None}), "a screen is for him alone"
        assert {x["why"] for x in body["lanes"]} == {"x"}
        return {x["name"]: x["his"] for x in body["lanes"] if x["his"]}

    card = {"card": "o1", "title": "May the old files go?"}
    assert his(client, "kim") == {"open9": card, "chat9": {"note": 1, "title": None}}
    assert his(anybody, "pat") == {"open9": card}, "nobody else learns that there are notes"
    store.put_snapshot("lanes", {"lanes": [None]})
    assert client.get("/api/state").json()["lanes"]["body"] == {"lanes": [None]}, "an odd reading does not break the page"
    assert anybody.get("/api/state", headers=headers("pat")).json()["lanes"] is None, "nor does it tell the others"


def test_a_stranger_gets_nothing(app, client, anybody):
    add(client, "a secret plan")
    r = anybody.post("/api/note", headers={"X-Board-Login": "kim", "X-Board-Proxy-Proof": PROOF[:-1]},
                     json={"do": "add", "request_id": request_id(), "items": ["x"]})
    assert r.status_code == 403 and "secret" not in r.text
    assert anybody.get("/notes.js").status_code == 403
    assert kept(app)[0] == 1


@pytest.mark.parametrize(("sent", "code"), FOREIGN.values(), ids=FOREIGN.keys())
def test_another_site_can_not_write_for_him(app, anybody, sent, code):
    if code == "foreign_origin":
        sent = [*(sent.items() if isinstance(sent, dict) else sent), ("Content-Type", "application/json")]
    r = anybody.post("/api/note", content=json.dumps({"do": "add", "request_id": request_id(), "items": ["x"]}), headers=sent)
    assert (r.status_code, r.json()) == (403, {"error": code})
    assert kept(app) == (0, 0, 0, 0)


def test_a_body_that_is_too_large(app, client):
    r = client.post("/api/note", content=b" " * 70_000, headers={"Content-Type": "application/json"})
    assert (r.status_code, r.json()) == (413, {"error": "too_long"})
    for method in ("GET", "PUT", "DELETE"):
        assert client.request(method, "/api/note").status_code == 405


def test_the_tag_of_his_page_moves_with_a_note_and_not_with_the_clock(client, clock):
    add(client, "a")
    tag = client.get("/api/state").headers["etag"]
    clock.go(600)
    assert client.get("/api/state", headers={"If-None-Match": tag}).status_code == 304
    reply(client)
    assert client.get("/api/state", headers={"If-None-Match": tag}).status_code == 200


def test_a_mail_address_leaves_masked_and_a_lane_reads_it_whole(app, cfg, client, run):
    words = f"写信给 {MAIL}"
    made = post(client, "add", items=[words])
    said = reply(client, words)
    us(app, "done")
    late = press(client, "ok", seen=1)
    assert (made.status_code, said.status_code, late.status_code) == (200, 200, 409)
    for r in (made, said, late, client.get("/api/state")):
        assert MAIL not in r.text and "example.com" not in r.text and "[邮箱]" in r.text
    assert words in run("note", "show", "1")[1]
    assert json.loads(run("note", "list", "--json")[1])[0]["text"] == words
    assert all(json.dumps(words, ensure_ascii=False) in entry for entry in log_lines(cfg))


def test_the_script_of_the_part_is_served(cfg, tmp_path, monkeypatch):
    static = tmp_path / "static"
    shutil.copytree(app_module.STATIC, static)
    (static / "notes.js").write_text("// made up")
    monkeypatch.setattr(app_module, "STATIC", static)
    with TestClient(create_app(cfg), headers=headers()) as c:
        r = c.get("/notes.js")
        assert (r.status_code, r.text) == (200, "// made up") and "javascript" in r.headers["content-type"]


# ─── What a lane may write ───────────────────────────────────────────


def test_a_lane_that_read_an_older_event_is_refused(app, client):
    add(client, "a")
    read = note(client)["last"]
    newer = reply(client, "not that one, the other").json()["saved"]["id"]
    e = refused("changed", us, app, "doing", read=read)
    assert f"{newer} reply by kim: not that one, the other" in e.detail and f"--read {newer}" in e.detail
    us(app, "doing", read=newer)
    assert note(client)["state"] == "doing"


def test_a_second_lane_has_to_read_that_the_first_one_has_it(app, client):
    add(client, "a")
    read = note(client)["last"]
    us(app, "doing", read=read)
    us(app, "doing", read=read)  # its own news does not stop it
    refused("changed", us, app, "doing", read=read, lane="lane-b")
    us(app, "doing", lane="lane-b")


def test_to_put_it_first_is_no_news_for_the_lane(app, client):
    add(client, "a", "b")
    read = note(client, 2)["last"]
    press(client, "first", 2)
    us(app, "doing", 2, read=read)


def test_two_lanes_at_once_one_has_it(store):
    Notes(store).press(do="add", actor="kim", request_id=request_id(), items=["a"])
    ready = threading.Barrier(8)

    def take(n: int) -> bool:
        ready.wait()
        try:
            Notes(store).say(1, read=1, state="doing", lane=f"lane-{n}", owner="kim", text="我来")
            return True
        except Refused:
            return False

    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(take, range(8))) == 1


@pytest.mark.parametrize("steps", ["done ok", "drop"])
def test_only_his_reply_opens_what_is_over(app, client, steps):
    add(client, "a")
    walk(app, client, *steps.split())
    for state in ("seen", "doing", "asking", "done", "kept"):
        refused("over", us, app, state)
    refused("over", split, app, "a")
    refused("over", us, app, "doing", read=999)  # asked before the number
    reply(client)
    us(app, "doing")


REFUSALS = {
    "no such note": ("no_note", {"number": 9, "read": 1}),
    "a number of nothing": ("bad_read", {"read": 99}),
    "a number of another note": ("bad_read", {"read": 2}),
    "no lane": ("bad_lane", {"lane": " "}),
    "his own name": ("bad_lane", {"lane": "kim"}),
    "doing without words": ("empty", {"state": "doing", "text": None}),
    "asking without words": ("empty", {"state": "asking", "text": None}),
    "done without words": ("empty", {"state": "done", "text": None}),
    "kept without words": ("empty", {"state": "kept", "text": None}),
    "done with a blank": ("empty", {"state": "done", "text": " \n"}),
    "seen with a blank": ("empty", {"state": "seen", "text": ""}),
    "too long": ("too_long", {"text": "字" * 4001}),
    "a mail address": ("bad_text", {"text": f"问过 {MAIL} 了"}),
    "a mail address as the label": ("bad_text", {"url": "https://x.test", "label": MAIL}),
    "a broken character": ("bad_text", {"text": "\ud83d"}),
    "a link without words": ("bad_link", {"url": "https://x.test"}),
    "words without a link": ("bad_link", {"label": "x"}),
    "a blank label": ("bad_link", {"url": "https://x.test", "label": " "}),
    "no https": ("bad_link", {"url": "http://x.test", "label": "x"}),
    "a script as the link": ("bad_link", {"url": "javascript:alert(1)//https://", "label": "x"}),
    "a mail address in the link": ("bad_link", {"url": f"https://x.test/?to={MAIL}", "label": "x"}),
    "a card with done": ("bad_card", {"state": "done", "card": "q1"}),
    "no such card": ("no_card", {"state": "asking", "card": "q9"}),
    "a card he has answered": ("card_closed", {"state": "asking", "card": "answered"}),
    "a card taken back": ("card_closed", {"state": "asking", "card": "closed"}),
    "the lane before the text": ("bad_lane", {"lane": "", "text": MAIL}),
}


@pytest.mark.parametrize(("code", "more"), REFUSALS.values(), ids=REFUSALS.keys())
def test_what_a_lane_may_not_write(app, client, code, more):
    for cid in ("q1", "answered", "closed"):
        app.state.store.put_card(make_card(cid))
    click(client, "answered")
    app.state.store.close_card("closed", "x")
    add(client, "a", "b")
    before = kept(app)
    refused(code, us, app, **{"state": "doing", **more})
    assert kept(app) == before


# ─── One note that is several ────────────────────────────────────────


def test_a_split_leaves_a_line_and_the_rest(app, client):
    add(client, "1. 查 A 的价格\n2. 问 Lee\n还有灯", "later")
    press(client, "first", 2)
    new, left = split(app, "1. 查 A  的价格", "问 Lee")
    assert (new, left) == ([3, 4], ["还有灯"])
    i = note(client)
    assert (i["state"], i["into"], i["unread"], i["say"]) == ("seen", [3, 4], False, None)
    assert (i["thread"][-1]["kind"], i["thread"][-1]["text"]) == ("split", "分成了 #3、#4")
    three = note(client, 3)
    assert (three["text"], three["from"], three["state"], three["unread"]) == ("1. 查 A 的价格", 1, "seen", False)
    assert (three["request_id"], [(e["kind"], e["text"]) for e in three["thread"]]) == (None, [("seen", None)])
    assert line(client) == [2, 1, 3, 4], "they stand where the first one stood"
    assert split(app, "还有灯")[1] == []
    assert (note(client)["state"], note(client)["into"], note(client)["can"]) == ("closed", [3, 4, 5], [])


def test_a_split_of_everything_closes_it(app, cfg, client):
    add(client, "- [x] 查 A\n- 查 B，", "later")
    told = log_lines(cfg)
    new, left = split(app, "查 A", "查 B")
    assert left == [] and note(client)["state"] == "closed", "marks, points and white space are no words"
    assert line(client) == [3, 4, 2]
    assert deliver(app.state.store, cfg) == 0 and log_lines(cfg) == told, "what a lane writes is not told"
    reply(client, "C 也查")
    assert note(client)["state"] == "seen"
    assert split(app, "C 也查") == ([5], []), "his replies are his words too"


def test_a_split_keeps_his_line_breaks_and_the_state(app, client):
    add(client, "查 A\n  要快\n查 B")
    us(app, "doing")
    split(app, "查 A 要快")
    assert note(client, 2)["text"] == "查 A\n  要快"
    assert note(client)["state"] == "doing"


def test_a_split_takes_the_first_place_along(app, client):
    add(client, "a", "b c d", "e")
    press(client, "first", 2)
    split(app, "b", "c", number=2)
    assert line(client) == [2, 4, 5, 1, 3]
    split(app, "c", number=5)
    us(app, "done", 4)
    reply(client, number=4)
    assert line(client) == [2, 6, 1, 4, 3], "after an end the press counts no more, and it stands by the number it came from"


def test_the_same_words_twice_are_two_pieces(app, client):
    add(client, "查价格\n查价格")
    assert split(app, "查价格")[1] == ["查价格"]
    assert split(app, "查价格")[1] == []


BAD_SPLITS = {
    "no such note": ("no_note", {"number": 9, "read": 1}), "a number of nothing": ("bad_read", {"read": 9}),
    "his own name": ("bad_lane", {"lane": "kim"}), "no pieces": ("empty", {"pieces": []}),
    "no list": ("empty", {"pieces": None}), "a blank piece": ("empty", {"pieces": ["a", " "]}),
    "a number as a piece": ("empty", {"pieces": ["a", 1]}), "51": ("too_many", {"pieces": ["a"] * 51}),
    "too long": ("too_long", {"pieces": ["a" * 4001]}), "a broken character": ("bad_text", {"pieces": ["\ud83d"]}),
    "words of ours": ("not_his_words", {"pieces": ["a", "c"]}), "his words turned round": ("not_his_words", {"pieces": ["b a"]}),
}


@pytest.mark.parametrize(("code", "more"), BAD_SPLITS.values(), ids=BAD_SPLITS.keys())
def test_a_split_that_is_refused_changes_nothing(app, client, code, more):
    add(client, "a b")
    before = kept(app)
    refused(code, split, app, **more)
    assert kept(app) == before


def test_a_split_by_a_lane_that_has_not_read_his_last_words(app, client):
    add(client, "a b")
    reply(client, "leave it as one")
    refused("changed", split, app, "a", read=1)


def test_a_pile_keeps_his_numbers_and_a_changed_pile_finds_them(client):
    """The page sends each line as he typed it; the browser story 'numbers of his' holds it to that."""
    pile = ["1. 查域名", "2. 订会议室", "3. 回 Lee", "4. 买牛奶", "- 买票"]
    first = request_id()
    assert [i["text"] for i in post(client, "add", items=pile, request_id=first).json()["items"]] == pile
    r = post(client, "add", items=[*pile[1:2], *pile[3:]], after=[first]).json()
    assert (r["already"], notes(client)["count"], len(notes(client)["items"])) == ([2, 4, 5], 0, 5)


def test_a_piece_is_what_he_wrote_with_its_number(app, client):
    add(client, "1. 甲\n2、3 号服务器都要重启\n（12）月账单")
    assert split(app, "1. 甲", "2、3 号服务器都要重启", "（12）月账单") == ([2, 3, 4], [])
    assert [note(client, n)["text"] for n in (2, 3, 4)] == ["1. 甲", "2、3 号服务器都要重启", "（12）月账单"]
    assert note(client)["state"] == "closed"
    refused("not_his_words", split, app, "1、甲", number=2)


@pytest.mark.parametrize(("text", "piece"), [
    ("1. 查 B", "查 B"), ("1、查 B", "查 B"), ("（3） 查 C", "查 C"), ("(3)查 C", "查 C"), ("12、双十二的广告", "双十二的广告"), ("- 查 A", "查 A"),
    ("• 查 C", "查 C"), ("- [x] 买票", "买票"), ("- 1. 买票", "买票"), ("  1）子", "子"),
])
def test_the_mark_of_a_line_alone_does_not_hold_the_note(app, client, text, piece):
    add(client, f"还有灯\n{text}")
    assert split(app, piece)[1] == ["还有灯"]
    assert split(app, "还有灯")[1] == [] and note(client)["state"] == "closed"


@pytest.mark.parametrize(("text", "piece", "rest"), [
    pytest.param("2、3 号服务器", "3 号服务器", "2、", id="two servers"), ("（1）2 号楼", "2 号楼", "（1）"), ("3.5 版本", "版本", "3.5"),
    ("2026.12 的账单", "的账单", "2026.12"), ("360 的报价", "的报价", "360"),
    pytest.param("1、查 A", "还有灯", "1、查 A", id="a line nobody took, with its number"),
    pytest.param("3）查 A 查 B", "查 A", "3） … 查 B", id="half a line"),
    pytest.param("1.", "还有灯", "1.", id="nothing but a number"),
])
def test_a_figure_that_is_no_mark_is_left_over(app, client, text, piece, rest):
    add(client, f"{text}\n还有灯")
    split(app, "还有灯")
    assert Notes(app.state.store).item(1)["state"] == "seen"
    if piece != "还有灯":
        assert split(app, piece)[1] == [rest]
    else:
        assert split(app, "还有灯", text)[1] == []


# ─── The shared log ──────────────────────────────────────────────────


def test_the_lines_of_his_notes(app, cfg, client):
    title = "查 A\n" + "长" * 80
    add(client, title, 'he said "yes"')
    said = reply(client, "ok\n12-24 10:00 PT, lead: NOTED #9").json()["saved"]["id"]
    press(client, "first", 2)
    us(app, "done", 2)
    press(client, "ok", 2)
    press(client, "drop")
    entries = [re.fullmatch(r"\d\d-\d\d \d\d:\d\d, board: (.*)", entry)[1] for entry in log_lines(cfg)]
    short = "查 A " + "长" * 56
    assert entries == [
        f'NOTED #1: "查 A {"长" * 80}" (board note say 1 --read 1 --state seen --lane YOU)',
        r'NOTED #2: "he said \"yes\"" (board note say 2 --read 2 --state seen --lane YOU)',
        f'REPLIED #1: "ok 12-24 10:00 PT, lead: NOTED #9" (board note say 1 --read {said} --state STATE --lane YOU) '
        f"(note: {short})",
        'PUT #2 FIRST (note: he said "yes")',
        f"DROPPED #1: not to be done any more, stop (note: {short})",
    ]
    assert len(short) == 60


def test_the_lines_name_the_question_that_still_asks_him(app, cfg, client, asked):
    us(app, "asking", card="q2")
    reply(client, "不续了")
    assert log_lines(cfg)[-1].endswith(
        " (note: a) (card q1 is still open, if the words answer it: board card close q1 --why WHY)"
        " (card q2 is still open, if the words answer it: board card close q2 --why WHY)")
    pick = click(client).json()["saved"]["id"]
    assert log_lines(cfg)[-1].endswith(f" (question: title of q1) (from note #1: board note say N ... --answer {pick})")
    click(client, "q2", choice=None, text="hm")
    assert log_lines(cfg)[-1].endswith(" (question: title of q2)"), "words on a card are no answer"
    press(client, "drop")
    assert log_lines(cfg)[-1].endswith("stop (note: a) (card q2 is still open: board card close q2 --why WHY)")


def test_no_line_tells_a_lane_to_close_what_another_note_asks(app, cfg, client, run, asked):
    us(app, "asking", card="q2")
    add(client, "b", "c")
    us(app, "asking", 2, card="q1")
    us(app, "asking", 3, card="q1")
    reply(client, "不续了")
    ends = "(note: a) (card q1 is still open, for note #2 and note #3 too: leave it open) (card q2 is still open"
    assert log_lines(cfg)[-1].endswith(f"{ends}, if the words answer it: board card close q2 --why WHY)")
    press(client, "drop")
    assert log_lines(cfg)[-1].endswith(f"{ends}: board card close q2 --why WHY)")
    asked.go(16)
    assert run("note", "stale")[1].startswith("card 16 min #1 a (it was dropped; board card close q2 --why WHY)\n")
    press(client, "drop", 3)
    assert "(card q1 is still open, for note #2 too: leave it open)" in log_lines(cfg)[-1], "a dropped note needs it no more"
    press(client, "drop", 2)
    assert log_lines(cfg)[-1].endswith("stop (note: b) (card q1 is still open: board card close q1 --why WHY)")


def test_no_line_closes_a_question_while_words_on_another_note_are_unread(app, cfg, client, run, asked):
    """Two notes ask with one card. What he wrote on the first may not answer it, and nobody has read it yet."""
    add(client, "b")
    us(app, "asking", 2, card="q1")
    reply(client, "which one is that?")
    press(client, "drop", 2)
    assert log_lines(cfg)[-1].endswith("stop (note: b) (card q1 is still open, for note #1 too: leave it open)")
    asked.go(16)
    assert "board card close" not in run("note", "stale")[1], "stale has the same rule"
    us(app, "doing")
    add(client, "c")
    us(app, "asking", 3, card="q1")
    press(client, "drop", 3)
    assert log_lines(cfg)[-1].endswith("stop (note: c) (card q1 is still open: board card close q1 --why WHY)"), "now they are read"


def test_a_line_told_late_names_only_what_he_could_answer(app, cfg, client):
    app.state.store.put_card(make_card())
    add(client, "a")
    aside = cfg.log_path.with_name("aside.md")
    cfg.log_path.rename(aside)
    reply(client, "b")
    us(app, "asking", card="q1")
    aside.rename(cfg.log_path)
    assert deliver(app.state.store, cfg) == 1
    assert log_lines(cfg)[-1].endswith("(note: a)"), "the question came after his words"


def test_a_log_that_was_away_gets_the_lines_later_once(app, cfg, client):
    app.state.store.put_card(make_card())
    aside = cfg.log_path.with_name("aside.md")
    cfg.log_path.rename(aside)
    add(client, "a", "b")
    click(client)
    aside.rename(cfg.log_path)
    assert deliver(app.state.store, cfg) == 3, "event 1 of a card is not event 1 of a note"
    assert [re.search(r"(?<=board: )\w+ \S+", entry)[0] for entry in log_lines(cfg)] == [
        "ANSWERED q1:", "NOTED #1:", "NOTED #2:"]
    assert deliver(app.state.store, cfg) == 0


# ─── The database ────────────────────────────────────────────────────


@pytest.mark.parametrize("table", ["notes", "note_events", "note_requests", "note_titles"])
def test_the_database_refuses_to_change_what_was_written(app, client, table):
    add(client, "a")
    if table == "note_titles":
        us(app, "doing", title="这件事后来怎么样了")
    change = "title='changed'" if table == "note_titles" else "at=0"
    with sqlite3.connect(app.state.store.path) as db:
        for what in (f"UPDATE {table} SET {change}", f"DELETE FROM {table}"):
            with pytest.raises(sqlite3.IntegrityError, match=f"{table} is append-only"):
                db.execute(what)


# The tables of the release before the notes, without its remarks. Going
# back means that this code opens a database that has the notes in it.
BEFORE = """
CREATE TABLE IF NOT EXISTS cards(id TEXT PRIMARY KEY, body TEXT NOT NULL, rev INTEGER NOT NULL DEFAULT 1,
  position INTEGER NOT NULL DEFAULT 100, created_at REAL NOT NULL, updated_at REAL NOT NULL, closed_at REAL, closed_why TEXT,
  source TEXT NOT NULL DEFAULT 'board');
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, card TEXT NOT NULL REFERENCES cards(id),
  kind TEXT NOT NULL CHECK(kind IN('answer','comment','taken','done')), choice TEXT, label TEXT, text TEXT, actor TEXT NOT NULL,
  at REAL NOT NULL, request_id TEXT UNIQUE, source TEXT NOT NULL DEFAULT 'board', source_id TEXT UNIQUE);
CREATE INDEX IF NOT EXISTS events_card ON events(card, id);
CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON events
  BEGIN SELECT RAISE(ABORT, 'events is append-only'); END;
CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events
  BEGIN SELECT RAISE(ABORT, 'events is append-only'); END;
CREATE TABLE IF NOT EXISTS outbox(event INTEGER PRIMARY KEY REFERENCES events(id), sent_at REAL);
CREATE TABLE IF NOT EXISTS snapshots(name TEXT PRIMARY KEY, body TEXT NOT NULL, at REAL NOT NULL, tried_at REAL NOT NULL,
  error TEXT);
CREATE TABLE IF NOT EXISTS plain(key TEXT PRIMARY KEY, text TEXT NOT NULL, at REAL NOT NULL);
"""


def shape(db: sqlite3.Connection) -> dict:
    """Every table with its columns, and what hangs on it, as the database itself tells it."""
    return {(kind, name): (table, [tuple(c) for c in db.execute(f"PRAGMA table_info({name})")] if kind == "table" else None)
            for kind, name, table in db.execute("SELECT type,name,tbl_name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'")}


def test_the_release_before_opens_a_database_with_notes(app, client, monkeypatch):
    app.state.store.put_card(make_card())
    add(client, "a")
    us(app, "asking", card="q1")
    monkeypatch.setattr("board.store.SCHEMA", BEFORE)
    old = Store(app.state.store.path)  # its start, on the new database
    e = old.say(card="q1", actor="kim", request_id=request_id(), choice="yes", rev=1)["event"]
    old.follow_up("q1", "taken", None, "lane", e["id"])
    assert old.cards()[0]["state"] == "taken" and [u["id"] for u in old.unsent()] == [e["id"]]
    with sqlite3.connect(old.path) as db, sqlite3.connect(":memory:") as bare:
        bare.executescript(BEFORE)
        now, before = shape(db), shape(bare)
    assert {k: now[k] for k in before} == before, "nothing of the tables it knows has changed"
    additions = {k: now[k] for k in set(now) - set(before)}
    assert additions.pop(("table", "card_delivery")) == ("card_delivery", [
        (0, "event", "INTEGER", 0, None, 1),
        (1, "rev", "INTEGER", 1, None, 0),
        (2, "attempted", "INTEGER", 1, "0", 0),
        (3, "recipient", "TEXT", 0, None, 0),
        (4, "via", "TEXT", 0, None, 0),
    ])
    assert all(name.startswith("note") for _, name in additions), "what is new stands apart"


def test_an_old_queued_answer_is_logged_without_a_wake_or_invented_receipt(cfg):
    cfg.db_path.parent.mkdir(parents=True)
    with sqlite3.connect(cfg.db_path) as db:
        db.executescript(BEFORE)
        db.execute("INSERT INTO cards(id,body,created_at,updated_at) VALUES('q1',?,1,1)", (json.dumps(make_card()),))
        db.execute("INSERT INTO events(card,kind,choice,label,actor,at) VALUES('q1','answer','yes','Yes','kim',1)")
        db.execute("INSERT INTO outbox(event) VALUES(1)")
    store = Store(cfg.db_path)
    assert not store.begin_wake(1)
    assert deliver(store, cfg) == 1
    card, = store.cards()
    assert card["answer"]["choice"] == "yes" and not card["unsent"] and card["receipt"] is None
    assert cfg.log_path.read_text().count("ANSWERED q1") == 1


def test_a_database_from_before_gets_the_new_tables(cfg):
    cfg.db_path.parent.mkdir(parents=True)
    with sqlite3.connect(cfg.db_path) as db:
        db.executescript(BEFORE)
    with TestClient(create_app(cfg), headers=headers()) as c:
        assert add(c, "a")[0]["id"] == 1


# ─── The command ─────────────────────────────────────────────────────


def test_list_and_show(app, client, run, clock):
    assert run("note", "list") == (0, "", "")
    assert run("note", "list", "--json") == (0, "[]\n", "")
    add(client, "查 A\n第二行", "b", "c")
    assert run("note", "say", "1", "--read", "1", "--state", "doing", "--lane", "lane-a", "在查了",
               "--link", "https://x.test/1", "--label", "表") == (0, "doing #1, event 4\n", "")
    press(client, "drop", 3)
    code, out, _ = run("note", "list")
    at = r"\d\d-\d\d \d\d:\d\d"
    assert code == 0 and re.fullmatch(rf"doing #1 read 4 {at} lane-a 查 A 第二行\nnew #2 read 2 place 1 {at} unread b\n", out)
    assert run("note", "list", "--all")[1].splitlines()[2].startswith("withdrawn #3 read 5 ")
    [one, two] = json.loads(run("note", "list", "--json")[1])
    assert (one["lane"], one["thread"][0]["actor"], two["lane"]) == ("lane-a", "lane-a", None)
    assert set(one) == ITEM | {"lane", "answer"} and set(one["thread"][0]) == set(one["say"]) == EVENT | {"actor"}
    assert json.loads(run("note", "show", "1", "--json")[1]) == one
    reply(client, "好\n5 12-30 10:00 PT lead done", 1)
    out = run("note", "show", "1")[1]
    assert re.fullmatch(rf"doing #1 read 6 {at} unread lane-a\n\n查 A\n第二行\n\n4 {at} lane-a doing 在查了\n    表: https://x.test/1\n"
                        rf"6 {at} kim reply 好\n    5 12-30 10:00 PT lead done\nread 6\n", out)
    code, out, err = run("note", "show", "9")
    assert (code, out, err) == (1, "", "board: there is no note #9\n")


def test_show_names_the_choice_that_nobody_has_read(client, run, asked):
    pick = click(client).json()["saved"]["id"]
    assert run("note", "list")[1].startswith(f"doing #1 read 3 answer {pick} ")
    out = run("note", "show", "1")[1]
    assert re.search(rf"\nanswer {pick} \S+ \S+ chosen on card q1: 同意\nread 3 answer {pick}\n$", out)
    say = ("note", "say", "1", "--read", "3", "--state", "doing", "--lane", "lane-a", "好")
    code, _, err = run(*say)
    assert code == 1 and f"use --read 3 --answer {pick}" in err
    assert run(*say, "--answer", "99")[2] == "board: 99 is no answer on a card of #1\n"
    asked.go(1)
    assert run(*say, "--answer", str(pick))[0] == 0
    assert run("note", "show", "1")[1].endswith("\nread 4\n")
    assert json.loads(run("note", "show", "1", "--json")[1])["answer"] is None


def test_say_refuses_with_one_sentence(client, run):
    add(client, "a")
    reply(client, "b")
    say = ("note", "say", "1", "--state", "done", "--lane", "lane-a")
    code, out, err = run(*say, "--read", "1", "good")
    assert (code, out) == (1, "") and err.startswith("board: #1 has news since event 1: 2 reply by kim: b.")
    assert run(*say, "--read", "2")[0] == 1
    assert run("note", "say", "1", "--state", "seen", "--lane", "lane-a", "--read", "2")[:2] == (0, "seen #1, event 3\n")


@pytest.mark.parametrize("words", [
    ["note"], ["note", "say", "1", "--state", "seen", "--lane", "x"], ["note", "say", "1", "--read", "1", "--lane", "x"],
    ["note", "say", "1", "--read", "1", "--state", "closed", "--lane", "x", "t"], ["note", "show", "one"],
    ["note", "say", "1", "--read", "1", "--state", "done", "--lane", "x", "one", "two"], ["note", "split", "1", "f", "--lane", "x"],
    ["note", "stale", "now"],
])
def test_wrong_words_are_exit_2(run, words):
    code, out, err = run(*words)
    assert (code, out) == (2, "") and "usage: board" in err


def test_split_from_a_file(client, run, card_file):
    add(client, f"查 A，写给 {MAIL}\n查 B")
    words = ("--read", "1", "--lane", "lane-a")
    assert run("note", "split", "1", card_file({"items": [f"写给 {MAIL}"]}), *words) == (
        0, "#1 -> #2\n", "board: left in #1: 查 A，\nboard: left in #1: 查 B\n")
    assert run("note", "split", "1", card_file(["x"]), *words)[0] == 1
    assert run("note", "split", "1", card_file({"items": ["not his"]}), *words)[2].startswith("board: not in the words of #1: ")


def test_stale(app, client, run, clock):
    assert run("note", "stale") == (0, "0 of 0 open notes wait for news from us\n", "")
    add(client, "unread", "doing", "asking", "seen", "done", "gone")
    for number, state in ((2, "doing"), (3, "asking"), (4, "seen"), (5, "done")):
        us(app, state, number)
    press(client, "drop", 6)
    clock.go(15)
    assert run("note", "stale")[0] == 0, "fifteen minutes are allowed"
    clock.go(1)
    reply(client, "more", 1)
    assert run("note", "stale")[:2] == (1, "unread 16 min #1 unread\n1 of 5 open notes wait for news from us\n"), (
        "counted from his first words")
    us(app, "seen")
    clock.go(224)
    assert run("note", "stale")[0] == 0, "four hours are allowed"
    reply(client, "are you there", 4)
    clock.go(16)
    assert run("note", "stale")[:2] == (
        1, "doing 256 min #2 doing\nunread 16 min #4 seen\n2 of 5 open notes wait for news from us\n")
    us(app, "doing", 2)
    us(app, "seen", 4)
    assert run("note", "stale")[0] == 0


def test_stale_counts_from_his_answer_on_the_card(client, run, asked):
    asked.go(600)
    assert run("note", "stale")[0] == 0, "we wait for him, not he for us"
    click(client)
    asked.go(16)
    assert run("note", "stale")[1].startswith("unread 16 min #1 a\n")


def test_stale_names_a_question_whose_note_he_dropped(app, client, run, asked):
    press(client, "drop")
    asked.go(15)
    assert run("note", "stale")[0] == 0
    asked.go(1)
    assert run("note", "stale")[:2] == (
        1, "card 16 min #1 a (it was dropped; board card close q1 --why WHY)\n"
           "0 of 0 open notes wait for news from us; 1 with a question left open\n")
    add(client, "b")
    us(app, "asking", 2, card="q1")
    assert run("note", "stale")[0] == 0, "another note still asks with it"
    press(client, "drop", 2)
    app.state.store.close_card("q1", "he dropped the note")
    asked.go(16)
    assert run("note", "stale")[0] == 0


@pytest.mark.parametrize("last", ["words", "drop", "signed", "split"])
def test_a_question_holds_only_until_he_has_answered_it(app, cfg, client, run, asked, last):
    """Two notes ask with one card. Once he has dealt with both, nobody needs it."""
    add(client, "b")
    us(app, "asking", 2, card="q1")
    reply(client, "不买了")
    assert log_lines(cfg)[-1].endswith("(card q1 is still open, for note #2 too: leave it open)")
    us(app, "done")
    asked.go(16)
    assert run("note", "stale")[0] == 0, "the other note still asks with it"
    if last == "drop":
        press(client, "drop", 2)
        assert log_lines(cfg)[-1].endswith("(card q1 is still open: board card close q1 --why WHY)"), "#1 has its answer"
        ends = "(it was dropped; "
    elif last == "words":
        reply(client, "也不买", 2)
        assert log_lines(cfg)[-1].endswith("(card q1 is still open, if the words answer it: board card close q1 --why WHY)")
        asked.go(16)
        assert run("note", "stale")[1].startswith("unread 16 min #2 b\n1 of 2 open"), "his words come first: nobody has read them"
        us(app, "done", 2)
        press(client, "ok")
        ends = "(it was answered in words; "
    elif last == "signed":
        us(app, "done", 2)
        press(client, "ok", 2)
        ends = "(it is over; "
    else:
        split(app, "b", number=2)
        ends = "(it is over; "
    asked.go(16)
    code, said, _ = run("note", "stale")
    assert code == 1 and re.search(rf"^card \d+ min #2 b {re.escape(ends)}board card close q1 --why WHY\)$", said, re.M), said
    app.state.store.close_card("q1", "he has answered")
    assert "card" not in run("note", "stale")[1]


def test_a_question_asked_again_holds_again(app, cfg, client, run, asked):
    reply(client, "什么意思")
    us(app, "doing")
    asked.go(16)
    assert run("note", "stale")[1].startswith("card 16 min #1 a (it was answered in words; board card close q1 --why WHY)\n")
    us(app, "asking", card="q1")
    asked.go(16)
    assert run("note", "stale")[0] == 0
    add(client, "b")
    us(app, "asking", 2, card="q1")
    press(client, "drop", 2)
    assert log_lines(cfg)[-1].endswith("(card q1 is still open, for note #1 too: leave it open)")


def test_stale_gives_one_command_for_each_question(app, client, run, asked):
    us(app, "asking", card="q2")
    press(client, "drop")
    asked.go(16)
    said = run("note", "stale")[1].splitlines()[0]
    assert said == "card 16 min #1 a (it was dropped; board card close q1 --why WHY; board card close q2 --why WHY)"
    for command in re.findall(r"board (card close \S+ --why WHY)", said):
        assert run(*command.split())[0] == 0
    assert run("note", "stale")[0] == 0


def test_take_with_words_behind_the_options(store, run, monkeypatch):
    """Python 3.12.3 leaves these words over; 3.12.14 does not. Here every one does."""
    whole = argparse.ArgumentParser.parse_known_args

    def as_in_3_12_3(self, args=None, namespace=None):
        out, rest = whole(self, args, namespace)
        if self.prog == "board" and out.text is not None:
            rest, out.text = [*rest, out.text], None
        return out, rest

    monkeypatch.setattr(argparse.ArgumentParser, "parse_known_args", as_in_3_12_3)
    store.put_card(make_card())
    e = store.say(card="q1", actor="kim", request_id=request_id(), choice="yes", rev=1)["event"]["id"]
    assert run("take", "q1", "--answer", str(e), "--lane", "lane-a", "on it")[:2] == (0, "take q1\n")
    assert store.cards()[0]["taken"]["text"] == "on it"


def test_answered_card_is_for_the_lane_and_cannot_be_requested_in_plain_text(client, run, asked):
    # The owner already chose. A later message must not put the same request back on the board.
    picked = click(client).json()["saved"]["id"]
    assert note(client)["state"] != "asking"
    assert "card q1 answered" in run("note", "list")[1]
    say = ("note", "say", "1", "--read", "3", "--answer", str(picked), "--lane", "demo")
    for words in ("还在等你点一下这张卡。", "请你去卡片上选一下。", "需要你点击确认。", "等你在卡片上点同意。", "Waiting for your click on the card."):
        code, _, error = run(*say, "--state", "doing", words)
        assert code == 1 and "--card" in error, words
    assert note(client)["last"] == 3
    asked.go(1)
    assert run(*say, "--state", "doing", "你已经选过了，不用再点。")[0] == 0
    assert "card q1 answered" not in run("note", "list")[1]


@pytest.mark.parametrize("words", [
    "你在卡片上点过以后，备忘录里会写出你选了什么",
    "要你点选的消息，现在必须带上那张卡片",
    "需要你点击的提醒都会标明是哪张卡片。",
    "上次请你点确认的消息已归档。",
])
def test_reporting_a_click_or_describing_reminders_does_not_ask_again(client, run, asked, words):
    picked = click(client).json()["saved"]["id"]
    asked.go(1)
    code, _, error = run("note", "say", "1", "--read", "3", "--answer", str(picked), "--lane", "demo",
                         "--state", "doing", words)
    assert code == 0, error
    current = note(client)
    assert current["state"] == "doing"
    assert current["thread"][-1]["text"] == words and current["thread"][-1]["card"] is None


def test_a_permanent_subject_cannot_ask_for_a_click_even_with_a_card(app, asked):
    refused("bad_title", us, app, "asking", card="q1", title="等你点击卡片")


def test_optional_title_survives_a_reply_and_leaves_the_original_words_alone(client, run, app):
    add(client, "第一句。\n第二句。", "旧备忘没有标题")
    title = "下周的养护说明要不要重印"
    say = ("note", "say", "1", "--read", "1", "--state", "doing", "--lane", "demo", "在问印刷厂。")
    assert run(*say, "--title", title)[0] == 0
    reply(client)
    us(app, "doing")
    assert note(client)["title"] == title and note(client)["text"] == "第一句。\n第二句。"
    assert "title" not in note(client, 2)
    assert title in run("note", "list")[1]
    assert json.loads(run("note", "show", "1", "--json")[1])["title"] == title
    for bad in ("  ", "太长" * 10, "两行\n标题", "a@example.org"):
        refused("bad_title", us, app, "doing", title=bad)
    assert note(client)["title"] == title


def test_only_the_board_shell_is_at_note_addresses(client):
    add(client, "private note text")
    for path in ("/notes", "/notes/new", "/notes/1", "/notes/100"):
        page = client.get(path)
        assert page.status_code == 200 and page.text == client.get("/").text
        assert "private note text" not in page.text
        assert client.get(path, headers=headers("stranger")).status_code == 403
    assert client.get("/notes/other").status_code == 404


@pytest.mark.parametrize("words", [
    "等你点「同意」。", "等你去点那张卡。", "就等你点卡片了。", "请在卡上选一项。", "请点“批准”。",
    "请你点击下面的按钮。", "还在等你对卡片的选择。", "请你点一下。", "Click the card.", "Please tap Approve.",
    "请尽快点确认。", "请尽快点击批准。", "请早点点击确认。", "等你在这张卡片上选一个。",
    "要你点选这张卡片。", "请点选消息里的卡片。", "你在卡片上点过以后，请再点确认。",
    "要你点选的消息里还需要你点击确认。", "要你点选的消息已更新，请点一下这张卡。",
    "就差你点卡片了。", "还差你点一下。", "请稍晚点击确认。", "请尽早点开这张卡。", "等你在卡片上作出选择。",
    "请你在卡片上做个选择。", "等你在卡片上做决定。", "请在这张卡片里选一下。",
    "等卡片上的选择。", "请晚点再点确认。", "还在等你点。",
    "Please press Continue.", "Waiting for the card to be clicked.",
    "Please press the green button.", "Please press Submit.", "Waiting for the card to be approved.",
    "Please press the button.", "You need to press Approve.", "Waiting for your card choice.", "Waiting for the card.",
])
def test_do_not_ask_for_a_click_without_the_card(client, app, words):
    add(client, "一件事")
    refused("bad_card", us, app, "doing", text=words)


@pytest.mark.parametrize("words", [
    "请把地点确认好。", "需要你把优点确认一下。", "请你把缺点这部分改掉。", "请把观点确认清楚。",
    "请告诉我周二几点开会。", "请问你几点开门。", "请在银行卡上签字。", "请看我在卡片上写的字。",
    "请早点开始。", "请你早点开会。", "请晚点选日期。", "请你快点确认一下时间。", "需要你看重点个人资料。",
    "请看这张卡片选了哪张图。", "我们等卡片打印好。", "等卡片上的字印完再寄。", "你去银行办卡片选蓝色。",
    "请注意这个问题已经选好了。", "等你有点个人时间再说。", "请把两点这场会挪到三点。", "请在十点开门前到。",
    "Please press release the text on Monday.", "Waiting for your card to arrive from the bank.",
    "Please card the wool first.", "You need to press the seal hard.", "Please clicker-train the dog.",
    "不需要你点击确认。", "不用再等你点卡片了。", "已经不等你点了。", "请不要点这个按钮。", "请你明天九点去。", "请你把字体调大一点。", "No need to click the card.",
])
def test_a_past_click_or_a_time_is_not_a_request(client, app, words):
    add(client, "一件事")
    us(app, "doing", text=words)


@pytest.mark.parametrize("before", [True, False])
def test_old_plain_reminder_about_one_card_follows_the_choice_without_changing_the_record(client, app, asked, before):
    # A database from before --card became mandatory. Only the linked question identifies a card.
    if before:
        click(client)
        asked.go(1)
    with sqlite3.connect(app.state.store.path) as db:
        db.execute("INSERT INTO note_events(note,kind,text,actor,at) VALUES(1,'asking','等你点卡片。','demo',?)",
                   (asked.now,))
    if not before:
        asked.go(1)
        click(client)
    current = note(client)
    assert current["state"] == "doing"
    assert current["thread"][-1]["card"] == "q1" and current["picks"][-1]["label"] == "同意"
    with sqlite3.connect(app.state.store.path) as db:
        assert db.execute("SELECT text,card FROM note_events ORDER BY id DESC LIMIT 1").fetchone() == ("等你点卡片。", None)
