"""The service: who gets in, what a click does, what leaves, and what survives a crash."""
from __future__ import annotations

import fcntl
import json
import os
import re
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

import board
import board.app as app_module
from board.app import HEADERS, create_app, who
from board.notify import deliver
from board.store import Store

from .conftest import FIRST_LINE, ORIGIN, PROOF, click, headers, log_lines, make_card, request_id

ROOT = Path(board.__file__).resolve().parents[1]
NOT_ROOT = pytest.mark.skipif(os.geteuid() == 0, reason="root writes everywhere")


# ─── Who gets in ─────────────────────────────────────────────────────

GOOD = ("X-Board-Proxy-Proof", PROOF)
KIM = ("X-Board-Login", "kim")
STRANGERS = {
    "nothing at all": [],
    "forged login without the proof": [KIM],
    "wrong proof": [("X-Board-Proxy-Proof", PROOF[:-1] + "1"), KIM],
    "half the proof": [("X-Board-Proxy-Proof", PROOF[:-1]), KIM],
    "empty proof": [("X-Board-Proxy-Proof", ""), KIM],
    "proof with foreign letters": [("X-Board-Proxy-Proof", b"\xff\xfe"), KIM],
    "two proofs, the right one first": [GOOD, ("X-Board-Proxy-Proof", "other"), KIM],
    "two logins, kim first": [GOOD, KIM, ("X-Board-Login", "somebody")],
    "no login": [GOOD],
    "empty login": [GOOD, ("X-Board-Login", "")],
    "login not in the list": [GOOD, ("X-Board-Login", "somebody")],
    "a machine that the proxy knows": [GOOD, ("X-Board-Login", "internal")],
    "nearly kim": [GOOD, ("X-Board-Login", "Kim")],
    "two names in one header": [GOOD, ("X-Board-Login", "kim,lee")],
}
PATHS = ["/", "/app.js", "/app.css", "/icon.svg", "/fonts/InstrumentSans-Regular.ttf", "/api/state", "/api/nothing",
         "/nothing", "/docs", "/openapi.json", "/healthz/"]


@pytest.mark.parametrize("sent", STRANGERS.values(), ids=STRANGERS.keys())
def test_a_stranger_is_refused_everywhere(app, anybody, sent):
    app.state.store.put_card(make_card(title="a secret question"))
    for path in PATHS:
        r = anybody.get(path, headers=sent, follow_redirects=False)
        assert r.status_code == 403, path
        assert "secret" not in r.text and PROOF not in r.text
        assert r.headers["cache-control"] == "no-store"
    r = anybody.post("/api/say", headers=[*sent, ("Origin", ORIGIN)],
                     json={"card": "q1", "request_id": request_id(), "choice": "yes", "rev": 1})
    assert r.status_code == 403
    assert app.state.store.cards()[0]["state"] == "open"


@pytest.mark.parametrize("content", [None, "", "\n", "too-short"])
def test_without_a_real_proof_the_service_does_not_start(cfg, content):
    cfg.proof_file.unlink()
    if content is not None:
        cfg.proof_file.write_text(content)
    with pytest.raises(SystemExit, match="proof"):
        create_app(cfg)


def test_no_proof_never_equals_an_empty_header(cfg):
    """The second guard, should the first one ever go."""
    sent = [(b"x-board-proxy-proof", b""), (b"x-board-login", b"kim")]
    login, why = who(Request({"type": "http", "headers": sent}), cfg, "")
    assert login is None and why


def test_healthz_says_only_that_it_lives(anybody):
    r = anybody.get("/healthz")
    assert (r.status_code, r.json()) == (200, {"ok": True})


@pytest.mark.parametrize("login", ["lee", "sam", "pat"])
def test_the_other_three_read_and_can_not_write(app, cfg, anybody, login):
    app.state.store.put_card(make_card())
    r = anybody.get("/api/state", headers=headers(login))
    assert r.status_code == 200
    assert r.json()["me"] == {"login": login, "can_answer": False}
    assert [c["id"] for c in r.json()["cards"]] == ["q1"]
    for body in ({"choice": "yes"}, {"text": "a comment"}):
        r = anybody.post("/api/say", headers=headers(login),
                         json={"card": "q1", "request_id": request_id(), "rev": 1, **body})
        assert (r.status_code, r.json()["error"]) == (403, "only_owner")
    assert app.state.store.answers_since(0) == []
    assert log_lines(cfg) == []


def without(name: str) -> dict:
    return {k: v for k, v in headers().items() if k != name}


FOREIGN = {
    "foreign origin": (headers(Origin="https://evil.test"), "foreign_origin"),
    "our name inside a foreign one": (headers(Origin=ORIGIN + ".evil.test"), "foreign_origin"),
    "plain http": (headers(Origin=ORIGIN.replace("https", "http")), "foreign_origin"),
    "no origin": (without("Origin"), "foreign_origin"),
    "origin null": (headers(Origin="null"), "foreign_origin"),
    "two origins": ([*headers().items(), ("Origin", "https://evil.test")], "foreign_origin"),
    "cross-site": (headers(**{"Sec-Fetch-Site": "cross-site"}), "foreign_origin"),
    "same-site is not same-origin": (headers(**{"Sec-Fetch-Site": "same-site"}), "foreign_origin"),
    "a form": (headers(**{"Content-Type": "application/x-www-form-urlencoded"}), "not_json"),
    "plain text": (headers(**{"Content-Type": "text/plain"}), "not_json"),
    "no content type": (headers(), "not_json"),
}


@pytest.mark.parametrize(("sent", "code"), FOREIGN.values(), ids=FOREIGN.keys())
def test_another_site_can_not_click_for_him(app, anybody, sent, code):
    app.state.store.put_card(make_card())
    raw = json.dumps({"card": "q1", "request_id": request_id(), "choice": "yes", "rev": 1})
    if code == "foreign_origin":
        sent = [*(sent.items() if isinstance(sent, dict) else sent), ("Content-Type", "application/json")]
    r = anybody.post("/api/say", content=raw, headers=sent)
    assert (r.status_code, r.json()) == (403, {"error": code})
    assert app.state.store.cards()[0]["state"] == "open"


def test_a_real_click_passes_all_of_it(app, anybody):
    app.state.store.put_card(make_card())
    raw = json.dumps({"card": "q1", "request_id": request_id(), "choice": "yes", "rev": 1})
    r = anybody.post("/api/say", content=raw, headers=headers(
        **{"Sec-Fetch-Site": "same-origin", "Content-Type": "Application/JSON; charset=utf-8"}))
    assert r.status_code == 200


def test_no_other_method_and_no_cors(client):
    for method in ("GET", "PUT", "DELETE", "PATCH", "OPTIONS"):
        r = client.request(method, "/api/say")
        assert r.status_code == 405
        assert not [h for h in r.headers if h.startswith("access-control")]
    assert client.post("/api/state").status_code == 405


# ─── What the page gets ──────────────────────────────────────────────


def test_an_empty_database(client):
    body = client.get("/api/state").json()
    assert (body["cards"], body["decided"]) == ([], [])
    assert (body["lanes"], body["directions"]) == (None, None)
    assert body["me"] == {"login": "kim", "can_answer": True}
    assert abs(body["now"] - time.time()) < 60


def test_the_shape_the_contract_promises(app, client):
    s = app.state.store
    for i, cid in enumerate(("open", "answered", "taken", "done", "closed")):
        s.put_card(make_card(cid), position=i)
    s.close_card("closed", "settled")
    for cid in ("answered", "taken", "done"):
        assert click(client, cid, text="words").status_code == 200
    answers = {c["id"]: c["answer"]["id"] for c in s.cards() if c["answer"]}
    s.follow_up("taken", "taken", None, "lane", answers["taken"], read=answers["taken"])
    s.follow_up("done", "done", "it is live", "lane", answers["done"], read=answers["done"])
    body = client.get("/api/state").json()
    assert [c["id"] for c in body["cards"]] == ["open"], "a closed question waits for nobody"
    assert [c["id"] for c in body["decided"]] == ["done", "taken", "answered"], "newest answer first"
    done, taken, answered = body["decided"]
    assert [c["can_change"] for c in (body["cards"][0], answered, taken, done)] == [True, True, False, False]
    assert set(answered["answer"]) == {"id", "kind", "choice", "label", "text", "actor", "at", "source", "request_id", "by_assistant"}
    assert (done["done"]["text"], done["done"]["actor"], taken["taken"]["actor"]) == ("it is live", "lane", "lane")
    assert (answered["taken"], answered["done"]) == (None, None)
    assert (body["cards"][0]["rev"], body["cards"][0]["comments"]) == (1, [])


def test_a_reading_that_never_worked_does_not_break_the_page(app, client):
    app.state.store.fail_snapshot("lanes", "tmux is gone")
    app.state.store.put_snapshot("directions", None)
    body = client.get("/api/state").json()
    assert (body["lanes"]["body"], body["lanes"]["error"]) == (None, "tmux is gone")
    assert body["directions"]["body"] is None


def test_a_large_state(app, client):
    s = app.state.store
    for i in range(150):
        s.put_card(make_card(f"q{i}", what="长" * 2000))
    s.put_snapshot("shelf", {"issues": [{"key": f"TASK-{i}", "title": "x" * 200} for i in range(3000)]})
    r = client.get("/api/state")
    assert r.status_code == 200 and len(r.json()["cards"]) == 150
    assert client.get("/api/state", headers={"If-None-Match": r.headers["etag"]}).status_code == 304


def test_the_questions_stand_by_urgency_each_group_in_one_piece(app, client):
    for cid, group, due in (("a", "这几天", None), ("b", "手上的", None), ("c", "可以等的", None), ("d", "今天", None),
                            ("e", "这几天", "2026-12-28"), ("f", "可以等的", None), ("g", "你刚答过，要补一句的", None), ("h", None, None), ("i", "先看这几条", None)):
        app.state.store.put_card(make_card(cid, **{k: v for k, v in (("group", group), ("due", due)) if v}))
    assert "".join(c["id"] for c in client.get("/api/state").json()["cards"]) == "digeacfbh"


def test_the_page_knows_its_own_click_by_its_number(app, client):
    """The words come back masked, so nothing else can tell his lost click from another one."""
    app.state.store.put_card(make_card())
    said = click(client, text="ask somebody@example.com", request_id="request-of-his").json()
    again = click(client, "q1", "no", request_id="request-later").json()
    card = client.get("/api/state").json()["decided"][0]
    assert said["saved"]["request_id"] == again["answer"]["request_id"] == card["answer"]["request_id"] == "request-of-his"
    assert "somebody" not in str(card)


def test_etag(app, client, anybody):
    app.state.store.put_card(make_card())
    first = client.get("/api/state")
    tag = first.headers["etag"]
    for sent in (tag, "W/" + tag):  # a proxy marks it weak when it compresses
        again = client.get("/api/state", headers={"If-None-Match": sent})
        assert (again.status_code, again.content, again.headers["etag"]) == (304, b"", tag)
    other = anybody.get("/api/state", headers=headers("lee", **{"If-None-Match": tag}))
    assert other.status_code == 200, "another person's page is another page"
    assert click(client).status_code == 200
    assert client.get("/api/state", headers={"If-None-Match": tag}).status_code == 200


def test_the_headers_are_on_every_answer(app, client, anybody):
    app.state.store.put_card(make_card())
    tag = client.get("/api/state").headers["etag"]
    answers = {
        200: client.get("/"), 304: client.get("/api/state", headers={"If-None-Match": tag}),
        403: anybody.get("/"), 404: client.get("/api/state/", follow_redirects=False), 405: client.get("/api/say"),
        409: click(client, rev=7), 400: client.post("/api/say", json=[]),
    }
    for code, r in {**answers, 0: anybody.get("/healthz"), 1: click(client)}.items():
        assert code in (0, 1, r.status_code)
        for name, value in HEADERS.items():
            assert r.headers.get_list(name) == [value], (code, name)
    csp = HEADERS["Content-Security-Policy"]
    assert "default-src 'none'" in csp and "frame-ancestors 'none'" in csp and "script-src 'self';" in csp
    assert "unsafe" not in csp and "http" not in csp and "*" not in csp
    assert (HEADERS["Cache-Control"], HEADERS["X-Content-Type-Options"]) == ("no-store", "nosniff")


def test_a_page_left_open_learns_that_it_is_an_old_one(cfg, tmp_path, monkeypatch):
    """The tag has to change with it: a page that is told 'nothing new' would never look."""
    static = tmp_path / "static"
    shutil.copytree(app_module.STATIC, static)
    monkeypatch.setattr(app_module, "STATIC", static)

    def reading():
        with TestClient(create_app(cfg)) as c:
            got = c.get("/api/state", headers=headers("kim"))
            return got.json()["page"], got.headers["etag"]

    first = reading()
    assert first[0] and reading() == first
    (static / "app.css").write_text("/* other */")
    second = reading()
    assert second[0] != first[0] and second[1] != first[1]


def test_the_headers_are_on_a_failure_too(app, client, monkeypatch):
    monkeypatch.setattr(app.state.store, "cards", lambda: 1 / 0)
    r = client.get("/api/state")
    assert r.status_code == 500
    assert r.headers["cache-control"] == "no-store" and r.json()["error"]


def test_a_reading_with_a_number_json_does_not_know(app, client):
    with suppress(ValueError):  # refusing it is right as well
        app.state.store.put_snapshot("lanes", {"share": float("nan")})
    assert client.get("/api/state").status_code == 200


# ─── No mail address leaves ──────────────────────────────────────────

MAIL = "Some.One+tag@mail.example.com"


def test_no_mail_address_leaves(app, client, monkeypatch):
    s = app.state.store
    monkeypatch.setattr("board.store.check_card", lambda card, carried: card)  # a card from before the command refused it
    s.put_card(make_card(what=f"写给{MAIL}的信", sources=[{"label": MAIL, "url": f"https://x.test/?to={MAIL}"}],
                         more=[{"title": "x", "text": f"<{MAIL}>, {MAIL}."}]))
    s.put_snapshot("lanes", {"lanes": [{"doing": f"asks {MAIL}", "deep": [[{"x": MAIL}]]}]})
    s.fail_snapshot("lanes", f"login of {MAIL} is gone")
    saved = click(client, text=f"ask {MAIL} first")
    stale = click(client, "q1", "no")  # 409 carries the answer that stands
    assert (saved.status_code, stale.status_code) == (200, 409)
    page = client.get("/api/state")
    for r in (saved, stale, page):
        assert "example.com" not in r.text and "Some.One" not in r.text
        assert "[邮箱]" in r.text
    assert page.json()["lanes"]["error"] == "login of [邮箱] is gone"
    assert s.cards()[0]["answer"]["text"] == f"ask {MAIL} first", "his own words stay whole in the database"
    assert '"mail_mask": "[邮箱]"' in client.get("/text.js").text, "the page must know what stands in the place of an address"


def test_no_mail_address_leaves_as_a_key(app, client):
    app.state.store.put_snapshot("shelf", {"by_status": {MAIL: 3}})
    assert "example.com" not in client.get("/api/state").text


# ─── What a click may be ─────────────────────────────────────────────


@pytest.fixture
def five(app, client):
    """One card in each state; returns the answer each one shows."""
    s = app.state.store
    for cid in ("open", "answered", "taken", "done", "closed"):
        s.put_card(make_card(cid))
        if cid not in ("open", "closed"):
            assert click(client, cid).status_code == 200
    s.close_card("closed", "settled elsewhere")
    seen = {c["id"]: c["answer"]["id"] if c["answer"] else 0 for c in s.cards()}
    s.follow_up("taken", "taken", None, "lane", seen["taken"])
    s.follow_up("done", "taken", None, "lane", seen["done"])
    s.follow_up("done", "done", "it is live", "lane", seen["done"])
    return seen


@pytest.mark.parametrize(("card", "code", "error"), [
    ("open", 200, None), ("answered", 200, None), ("taken", 409, "taken"), ("done", 409, "taken"),
    ("closed", 409, "closed"), ("nobody", 404, "no_card"), ("", 404, "no_card"),
])
def test_a_click_on_a_card_in_each_state(client, five, card, code, error):
    r = click(client, card, "no", seen=five.get(card, 0))
    assert (r.status_code, r.json().get("error")) == (code, error)
    if error == "taken":  # the page names the answer that is acted on; it may not have read it yet
        assert (r.json()["answer"]["id"], r.json()["answer"]["choice"]) == (five[card], "yes")


@pytest.mark.parametrize("card", ["open", "answered", "taken", "done", "closed"])
def test_a_comment_is_welcome_on_each_of_them(app, cfg, client, five, card):
    before = {c["id"]: c["state"] for c in app.state.store.cards()}
    r = click(client, card, None, text="one more thing", rev=0)
    assert r.status_code == 200 and r.json()["saved"]["kind"] == "comment"
    after = {c["id"]: c for c in app.state.store.cards()}
    assert [e["text"] for e in after[card]["comments"]] == ["one more thing"]
    assert {k: c["state"] for k, c in after.items()} == before, "a comment decides nothing"
    assert f"COMMENTED {card}: \"one more thing\"" in log_lines(cfg)[-1]


@pytest.mark.parametrize(("words", "left"), [
    ("the SIM card", 'what is left "the SIM card"'), (None, "nothing was said about what is left")])
def test_a_part_leaves_the_card_open_and_tells_the_lead(app, cfg, client, words, left):
    app.state.store.put_card(make_card("hand", by_hand=True, how="1. Open the settings."))
    r = click(client, "hand", "part", text=words)
    assert r.status_code == 200 and r.json()["standing"] is None
    assert {k: r.json()["saved"][k] for k in ("kind", "choice", "label", "text")} == {
        "kind": "comment", "choice": "part", "label": "做了一部分", "text": words}
    page = client.get("/api/state").json()
    assert [c["id"] for c in page["cards"]] == ["hand"] and page["decided"] == []
    assert f"board: DID PART OF hand, the card stays open: {left} (question:" in log_lines(cfg)[-1]


def test_a_comment_on_no_card(client):
    assert click(client, "nobody", None, text="x").status_code == 404


def test_an_option_that_is_not_there(app, client):
    app.state.store.put_card(make_card())
    for choice in ("maybe", "", "同意", "YES"):
        r = click(client, choice=choice)
        assert (r.status_code, r.json()["error"]) == (422, "bad_choice")


def test_the_click_names_the_words_he_read(app, cfg, client):
    """A lane changes what "yes" means while the page is open on his phone."""
    s = app.state.store
    s.put_card(make_card(options=[{"id": "yes", "label": "spend 5"}, {"id": "no", "label": "no"}]))
    read = client.get("/api/state").json()["cards"][0]
    s.put_card(make_card(options=[{"id": "yes", "label": "spend 500"}, {"id": "no", "label": "no"}]))
    r = click(client, rev=read["rev"])
    assert (r.status_code, r.json()["error"]) == (409, "reworded")
    assert s.answers_since(0) == [] and log_lines(cfg) == []
    r = click(client, rev=client.get("/api/state").json()["cards"][0]["rev"])
    assert (r.status_code, r.json()["saved"]["label"]) == (200, "spend 500")


def test_a_click_without_the_version_is_not_guessed(app, client):
    app.state.store.put_card(make_card())
    r = client.post("/api/say", json={"card": "q1", "request_id": request_id(), "choice": "yes"})
    assert (r.status_code, r.json()["error"]) == (409, "reworded")


OK_BODY = {"card": "q1", "request_id": "request-of-a-bad-body", "choice": "yes", "seen": 0, "rev": 1}
BAD_BODIES = {
    "nothing": b"", "not json": b"card=q1&choice=yes", "broken json": b'{"card": "q1"', "not utf-8": b'{"card":"\xff"}',
    "a list": [OK_BODY], "a string": "q1", "null": None, "a number": 5,
    "no card": {k: v for k, v in OK_BODY.items() if k != "card"},
    "no request_id": {k: v for k, v in OK_BODY.items() if k != "request_id"},
    "card is a number": {**OK_BODY, "card": 1}, "card is null": {**OK_BODY, "card": None},
    "card is a list": {**OK_BODY, "card": ["q1"]}, "choice is a number": {**OK_BODY, "choice": 1},
    "choice is true": {**OK_BODY, "choice": True}, "text is a list": {**OK_BODY, "text": ["a"]},
    "request_id is a number": {**OK_BODY, "request_id": 12345678}, "request_id is short": {**OK_BODY, "request_id": "a"},
    "after is a number": {**OK_BODY, "after": 7}, "after is a string": {**OK_BODY, "after": "request-of-his"},
    "after is null": {**OK_BODY, "after": None}, "after holds a number": {**OK_BODY, "after": ["a", 7]},
    "seen is true": {**OK_BODY, "seen": True}, "seen is false": {**OK_BODY, "seen": False},
    "seen is 0.0": {**OK_BODY, "seen": 0.0}, "seen is 1.5": {**OK_BODY, "seen": 1.5},
    "seen is a string": {**OK_BODY, "seen": "0"}, "seen is null": {**OK_BODY, "seen": None},
    "rev is true": {**OK_BODY, "rev": True}, "rev is 1.0": {**OK_BODY, "rev": 1.0},
    "seen is not a number": b'{"card":"q1","request_id":"request-nan","choice":"yes","seen":NaN,"rev":1}',
    "a number of 5000 digits": b'{"card":"q1","request_id":"request-big","choice":"yes","rev":1,"seen":' + b"9" * 5000
                               + b"}",
    "half an emoji in the comment": b'{"card":"q1","request_id":"request-half","text":"\\ud83d"}',
    "half an emoji in the click before": b'{"card":"q1","request_id":"request-after","text":"x","after":["\\ud83d"]}',
    "half an emoji in the request_id": b'{"card":"q1","request_id":"request-\\ud83d","text":"x"}',
}


def post_raw(client, body) -> httpx.Response:
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    return client.post("/api/say", content=raw, headers={"Content-Type": "application/json"})


@pytest.mark.parametrize("body", BAD_BODIES.values(), ids=BAD_BODIES.keys())
def test_a_bad_body_is_refused_and_saves_nothing(app, client, body):
    app.state.store.put_card(make_card())
    r = post_raw(client, body)
    assert (r.status_code, r.json()["error"]) == (400, "bad_request")
    assert app.state.store.answers_since(0) == []


@pytest.mark.parametrize("body", [b'{"card":"\\ud83d","request_id":"request-card","text":"x"}', b"[" * 60_000],
                         ids=["half an emoji in the card", "60000 open brackets"])
def test_a_strange_body_is_refused_too(client, body):
    assert post_raw(client, body).status_code in (400, 404)


def test_seen_that_was_never_shown(app, client):
    """A number the page can not have shown never wins over an answer that stands."""
    app.state.store.put_card(make_card())
    first = click(client).json()["saved"]["id"]
    for seen in (-1, 0, first + 1, 10**30):
        r = click(client, choice="no", seen=seen)
        assert (r.status_code, r.json()["answer"]["id"]) == (409, first)


def test_too_long(app, client):
    app.state.store.put_card(make_card())
    r = click(client, "q1", None, text="字" * 4001)
    assert (r.status_code, r.json()["error"]) == (413, "too_long")
    r = click(client, "q1", None, text="x" * 70_000)
    assert (r.status_code, r.json()["error"]) == (413, "too_long")

    def endless():
        for _ in range(100):
            yield b" " * 1024

    r = client.post("/api/say", content=endless(), headers={"Content-Type": "application/json"})
    assert r.status_code == 413, "a body without a length is counted as it comes"
    assert app.state.store.answers_since(0) == []
    assert click(client, "q1", None, text="👍" * 4000).status_code == 200


# ─── The shared log ──────────────────────────────────────────────────

NASTY = {
    "line breaks": "a\nb\r\nc", "a forged line": "ok\n12-24 10:00 PT, lead: ANSWERED q9: 同意",
    "unicode breaks": "a\u2028b\u2029c\u0085d", "form feed and friends": "a\x0b\x0c\x1c\x1d\x1eb",
    "terminal codes and nul": "a\x1b[2Jb\x00c\x07", "quotes": 'he said "yes" \\', "emoji": "👍🏽 好",
}


@pytest.mark.parametrize("text", NASTY.values(), ids=NASTY.keys())
def test_a_comment_makes_exactly_one_line(app, cfg, client, text):
    app.state.store.put_card(make_card(title="t\nitle", options=[{"id": "yes", "label": "o\nk"},
                                                                 {"id": "no", "label": "x"}]))
    for choice in (None, "yes"):
        assert click(client, "q1", choice, text=text).status_code == 200
    raw = cfg.log_path.read_text()
    lines = raw[len(FIRST_LINE):].splitlines()  # splits on every break Unicode knows
    assert len(lines) == 2 and raw.endswith("\n")
    assert all(re.match(r"\d\d-\d\d \d\d:\d\d, board: ", line) for line in lines)
    assert not [c for c in raw.replace("\n", "") if ord(c) < 32]


def test_the_line_says_what_the_lead_needs(app, cfg, client):
    app.state.store.put_card(make_card())
    e = click(client, text="but slowly").json()["saved"]
    [line] = log_lines(cfg)
    assert f'ANSWERED q1: 同意 [yes], with words "but slowly" (answer {e["id"]};' in line
    assert f"--answer {e['id']} --lane YOU --read {e['id']}" in line and "(question: title of q1)" in line


def test_a_missing_folder_loses_nothing(app, cfg, client):
    """Saved, 200, and the line comes once the folder is back. No new log is made."""
    app.state.store.put_card(make_card())
    aside = cfg.log_path.parent.with_name("aside")
    cfg.log_path.parent.rename(aside)
    assert click(client, text="in the dark").status_code == 200
    assert client.get("/api/state").json()["decided"][0]["unsent"] is True
    assert not cfg.log_path.parent.exists()
    aside.rename(cfg.log_path.parent)
    assert log_lines(cfg) == []
    assert deliver(app.state.store, cfg) == 1
    assert ["in the dark" in line for line in log_lines(cfg)] == [True]
    assert client.get("/api/state").json()["decided"][0]["unsent"] is False
    assert deliver(app.state.store, cfg) == 0


def test_a_missing_log_is_never_created(app, cfg, client):
    app.state.store.put_card(make_card())
    cfg.log_path.unlink()
    assert click(client).status_code == 200
    assert list(cfg.log_path.parent.iterdir()) == []
    cfg.log_path.write_text(FIRST_LINE)
    assert click(client, "q1", None, text="second").status_code == 200
    assert ["ANSWERED" in line for line in log_lines(cfg)] == [True, False], "both, in their order"


@NOT_ROOT
def test_a_log_that_can_not_be_written(app, cfg, client):
    app.state.store.put_card(make_card())
    cfg.log_path.chmod(0o400)
    assert click(client).status_code == 200
    cfg.log_path.chmod(0o600)
    assert log_lines(cfg) == []
    assert deliver(app.state.store, cfg) == 1


def test_a_last_line_somebody_left_open(app, cfg, client):
    app.state.store.put_card(make_card())
    cfg.log_path.write_text(FIRST_LINE + "an open line")
    assert click(client).status_code == 200
    first, second = log_lines(cfg)
    assert first == "an open line\n" and "ANSWERED" in second


@pytest.mark.parametrize("error", [sqlite3.OperationalError("locked"), KeyError("title"), OSError("full")])
def test_whatever_the_telling_does_a_saved_click_is_saved(app, client, monkeypatch, error):
    app.state.store.put_card(make_card())

    def fails(*_):
        raise error

    monkeypatch.setattr(app_module, "deliver", fails)
    assert click(client).status_code == 200


def test_two_tellers_write_one_line(app, cfg, client, monkeypatch):
    """Both would read the same untold event; the second has to wait for the first."""
    app.state.store.put_card(make_card())
    with monkeypatch.context() as m:
        m.setattr(app_module, "deliver", lambda *_: 0)
        assert click(client).status_code == 200
    met = threading.Barrier(2, timeout=0.5)
    real = Store.unsent

    def both_read(self):
        rows = real(self)
        with suppress(threading.BrokenBarrierError):
            met.wait()
        return rows

    monkeypatch.setattr(Store, "unsent", both_read)
    with ThreadPoolExecutor(2) as pool:
        told = list(pool.map(lambda _: deliver(app.state.store, cfg), range(2)))
    assert sum(told) == 1 and len(log_lines(cfg)) == 1


def test_a_crash_between_line_and_mark_tells_twice_not_never(app, cfg, client, monkeypatch):
    app.state.store.put_card(make_card())

    def dies(*_):
        raise RuntimeError("killed here")

    with monkeypatch.context() as m:
        m.setattr(Store, "mark_sent", dies)
        assert click(client).status_code == 200
        for _ in range(3):
            with pytest.raises(RuntimeError):
                deliver(app.state.store, cfg)
    assert len(log_lines(cfg)) == 1, "this process knows what it has written"
    monkeypatch.setattr("board.notify._told", {})  # another process does not
    assert deliver(app.state.store, cfg) == 1
    first, second = log_lines(cfg)
    assert first == second


def test_a_question_taken_back_keeps_his_words_in_sight(app, client):
    s = app.state.store
    for cid in ("silent", "spoken"):
        s.put_card(make_card(cid))
    click(client, "spoken", None, text="ask me again in January", rev=0)
    for cid in ("silent", "spoken"):
        s.close_card(cid, "settled elsewhere")
    decided = client.get("/api/state").json()["decided"]
    assert [(c["id"], c["state"], c["answer"], c["can_change"]) for c in decided] == [("spoken", "closed", None, False)]
    assert decided[0]["comments"][0]["text"] == "ask me again in January"


def test_what_an_assistant_typed_for_him_is_marked(app, client):
    app.state.store.put_card(make_card())
    click(client, "q1", None, text="浇水壶已经装满。\n（助手代写，操作也是）", rev=0)
    # his own words, also when they name the line the assistants sign with
    for text in ("助手说得对", "以后不要再让助手代写，我自己来", "（助手代写）这句以后不要写"):
        click(client, "q1", None, text=text, rev=0)
    comments = client.get("/api/state").json()["cards"][0]["comments"]
    assert [c["by_assistant"] for c in comments] == [True, False, False, False]


def test_a_proof_others_can_read_is_no_proof(cfg):
    cfg.proof_file.chmod(0o640)
    with pytest.raises(SystemExit):
        create_app(cfg)


def test_the_service_tells_on_its_own_when_it_starts(app, cfg, monkeypatch):
    app.state.store.put_card(make_card())
    app.state.store.say(card="q1", actor="kim", request_id=request_id(), choice="yes", rev=1)
    with TestClient(app):
        until = time.time() + 10
        while not log_lines(cfg) and time.time() < until:
            time.sleep(0.02)
    assert len(log_lines(cfg)) == 1


# ─── The real process ────────────────────────────────────────────────


class Server:
    """`board serve` as systemd runs it, on a free port of the loopback."""

    def __init__(self, cfg) -> None:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.url = f"http://127.0.0.1:{self.port}"
        self.log = cfg.data_dir.parent / "server.log"
        self.proc: subprocess.Popen | None = None

    def start(self) -> None:
        with self.log.open("ab") as out:
            self.proc = subprocess.Popen([sys.executable, "-m", "board", "serve"], cwd=ROOT, stdout=out, stderr=out,
                                         env={**os.environ, "BOARD_PORT": str(self.port)})
        until = time.time() + 20
        while time.time() < until:
            with suppress(httpx.TransportError):
                if httpx.get(self.url + "/healthz", trust_env=False).status_code == 200:
                    return
            assert self.proc.poll() is None, self.log.read_text()
            time.sleep(0.03)
        raise AssertionError("the server did not start: " + self.log.read_text())

    def kill(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.send_signal(signal.SIGKILL)
            self.proc.wait(10)

    def post(self, timeout: float = 20, **body) -> httpx.Response:
        full = {"card": "q1", "request_id": request_id(), "seen": 0, "rev": 1, **body}
        return httpx.post(self.url + "/api/say", json=full, headers=headers(), timeout=timeout, trust_env=False)

    def state(self, timeout: float = 20) -> dict:
        r = httpx.get(self.url + "/api/state", headers=headers(), timeout=timeout, trust_env=False)
        assert r.status_code == 200
        return r.json()


@pytest.fixture
def server(cfg, store):
    store.put_card(make_card())
    s = Server(cfg)
    s.start()
    yield s
    s.kill()


def wait_for_line(cfg, count: int = 1) -> list[str]:
    until = time.time() + 10
    while len(log_lines(cfg)) < count and time.time() < until:
        time.sleep(0.02)
    time.sleep(0.2)  # and no second one after it
    return log_lines(cfg)


def test_an_answer_survives_kill_9_right_after_the_200(server, cfg):
    r = server.post(choice="yes", text="keep this")
    server.kill()
    assert r.status_code == 200
    server.start()
    [card] = server.state()["decided"]
    assert card["answer"] == r.json()["saved"] and card["answer"]["text"] == "keep this"
    assert len(wait_for_line(cfg)) == 1, "told before the kill, and not again after it"


def test_a_line_that_could_not_be_written_comes_after_the_restart(server, cfg):
    aside = cfg.log_path.with_name("aside.md")
    cfg.log_path.rename(aside)
    assert server.post(choice="yes", text="told later").status_code == 200
    server.kill()
    aside.rename(cfg.log_path)
    assert log_lines(cfg) == []
    server.start()
    [line] = wait_for_line(cfg)
    assert "told later" in line


def test_words_that_came_with_the_lost_click_come_back_as_that_click(app, client):
    app.state.store.put_card(make_card())
    first = click(client, text="why not", request_id="request-of-his").json()["saved"]
    said = click(client, choice=None, text="why not", after=["request-of-his"]).json()
    assert said["saved"] == said["standing"] == first and said["came"] == [first]
    more = click(client, choice=None, text="and when", after=["request-of-his", "request-not-here"]).json()
    assert (more["saved"]["kind"], more["standing"], more["came"]) == ("comment", first, [first])
    assert click(client, choice=None, text="and who").json()["came"] == []


def test_a_kill_before_the_reply_and_a_retry_make_one_event(server, cfg):
    """The answer is on the disk, the phone never hears it, and sends the same click again."""
    rid = request_id()

    def lost():
        with suppress(httpx.TransportError):
            server.post(choice="yes", request_id=rid)

    with open(cfg.data_dir / "tell.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)  # holds the server between the save and the reply
        t = threading.Thread(target=lost)
        t.start()
        until = time.time() + 10
        while not server.state()["decided"] and time.time() < until:
            time.sleep(0.02)
        server.kill()
        t.join(10)
    server.start()
    r = server.post(choice="yes", request_id=rid)
    assert r.status_code == 200 and r.json()["saved"]["id"] == r.json()["standing"]["id"]
    assert len(Store(cfg.db_path).answers_since(0)) == 1
    assert len(wait_for_line(cfg)) == 1


def test_a_hanging_log_does_not_hold_the_reply(server, cfg):
    with open(cfg.data_dir / "tell.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        assert server.post(choice="yes", timeout=5).status_code == 200
    assert len(wait_for_line(cfg)) == 1


def test_twenty_times_the_same_click_is_one_event(server, cfg):
    rid = request_id()
    with ThreadPoolExecutor(20) as pool:
        out = list(pool.map(lambda _: server.post(choice="yes", text="once", request_id=rid), range(20)))
    assert [r.status_code for r in out] == [200] * 20
    assert len({r.json()["saved"]["id"] for r in out}) == 1
    assert len(Store(cfg.db_path).answers_since(0)) == 1
    assert len(wait_for_line(cfg)) == 1


def test_two_screens_one_wins_and_the_other_hears_it(server, cfg):
    with ThreadPoolExecutor(2) as pool:
        out = list(pool.map(lambda c: server.post(choice=c), ["yes", "no"]))
    won, lost = sorted(out, key=lambda r: r.status_code)
    assert (won.status_code, lost.status_code) == (200, 409)
    assert lost.json()["error"] == "changed" and lost.json()["answer"] == won.json()["saved"]
    mine = {"yes": "no", "no": "yes"}[won.json()["saved"]["choice"]]
    again = server.post(choice=mine, seen=lost.json()["answer"]["id"])
    assert again.status_code == 200 and again.json()["standing"]["choice"] == mine
    [card] = server.state()["decided"]
    assert card["answer"]["choice"] == mine and len(card["changed_from"]) == 1


def test_many_clicks_at_once_each_told_once(server, cfg):
    with ThreadPoolExecutor(20) as pool:
        out = list(pool.map(lambda i: server.post(text=f"comment-{i}."), range(40)))
    assert [r.status_code for r in out] == [200] * 40
    lines = wait_for_line(cfg, 40)
    assert len(lines) == 40
    assert all(sum(f"comment-{i}." in line for line in lines) == 1 for i in range(40))


def test_a_busy_database_does_not_stop_the_reading(server, cfg):
    """While a click waits for the lock, the page still loads: the loop is not blocked."""
    db = sqlite3.connect(cfg.db_path, isolation_level=None)
    db.execute("BEGIN IMMEDIATE")
    with ThreadPoolExecutor(1) as pool:
        waiting = pool.submit(server.post, choice="yes")
        time.sleep(0.4)
        assert server.state(timeout=4)["decided"] == []
        assert not waiting.done()
        db.execute("ROLLBACK")
        db.close()
        assert waiting.result(15).status_code == 200


def test_no_path_of_a_request_reaches_the_disk(server):
    """Raw requests: a client library would tidy the path up before it sends it."""
    def get(path: str) -> tuple[int, bytes]:
        lines = [f"GET {path} HTTP/1.1", "Host: board.test", "Connection: close",
                 *(f"{k}: {v}" for k, v in headers().items())]
        with socket.create_connection(("127.0.0.1", server.port), timeout=10) as s:
            s.sendall(("\r\n".join(lines) + "\r\n\r\n").encode())
            raw = b"".join(iter(lambda: s.recv(65536), b""))
        head, _, body = raw.partition(b"\r\n\r\n")
        return int(head.split()[1]), body

    for path in ("/fonts/../../app.py", "/fonts/..%2f..%2fapp.py", "/fonts/%2e%2e/%2e%2e/app.py", "/../app.py",
                 "/..%5capp.py", "//etc/passwd", "/fonts//etc/passwd", "/fonts/", "/fonts", "/app.py", "/static/index.html",
                 "/index.html", "/app.js%00.py", "/fonts/GeistPixel-Square.woff2/../../../store.py", "/.gitignore"):
        code, body = get(path)
        assert code == 404, path
        assert b"import" not in body and b"root:" not in body, path
    page = get("/")
    assert page[0] == 200 and get("/?file=../app.py&path=/etc/passwd") == page
    assert get("/api/state?login=lee")[1].count(b'"login":"kim"') == 1


def test_the_service_listens_on_the_loopback_only(server):
    table = Path("/proc/net/tcp")
    if not table.exists():
        pytest.skip("needs /proc")
    rows = [line.split() for line in table.read_text().splitlines()[1:]]
    listening = {r[1] for r in rows if r[3] == "0A" and int(r[1].split(":")[1], 16) == server.port}
    assert listening == {f"0100007F:{server.port:04X}"}


def test_a_private_card_reaches_nobody_but_the_owner(app, client):
    """Its number is the fingerprint of a text that waits for his yes; the others do not even learn that there is one."""
    app.state.store.put_card(make_card("0" * 64, title="a made-up private text"))
    app.state.store.put_card(make_card())
    assert len(client.get("/api/state").json()["cards"]) == 2
    other = client.get("/api/state", headers=headers("pat"))
    assert [c["id"] for c in other.json()["cards"]] == ["q1"] and "private text" not in other.text
