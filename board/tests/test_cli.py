"""The command, in the forms the README shows, and what it does with bad input."""
from __future__ import annotations

import io
import json
import re
import sqlite3
import subprocess
import sys
import time
import types
from datetime import datetime
from pathlib import Path

import pytest

import board
from board import __main__ as cli
from board.config import Config
from board.config import time_zone
from board.readers import Waits
from board.store import Store

from .conftest import make_card, request_id

ROOT = Path(board.__file__).resolve().parents[1]


def say(store: Store, choice: str | None = "yes", **more) -> dict:
    return store.say(**{"card": "q1", "actor": "kim", "request_id": request_id(), "choice": choice, "rev": 1,
                        **more})["event"]


# ─── Questions ───────────────────────────────────────────────────────


def test_the_example_is_a_card_that_can_be_added(run, card_file):
    code, out, _ = run("card", "example")
    assert code == 0
    f = card_file(out)
    assert run("card", "add", f) == (0, "added m-example\n", "")
    assert run("card", "add", f) == (0, "same m-example\n", "")
    assert run("card", "add", f, "--position", "3") == (0, "changed m-example\n", "")


def test_add_from_the_standard_input(run, monkeypatch, store):
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(make_card())))
    assert run("card", "add", "-")[:2] == (0, "added q1\n")
    assert store.cards()[0]["title"] == "title of q1"


def test_list_and_close(run, card_file, store):
    assert run("card", "list") == (0, "", "")
    for cid in ("q1", "q2"):
        run("card", "add", card_file(make_card(cid)))
    assert run("card", "close", "q2", "--why", "settled in the call") == (0, "closed q2\n", "")
    code, out, _ = run("card", "list")
    assert (code, [line.split()[:2] for line in out.splitlines()]) == (0, [["open", "q1"]])
    say(store)
    assert [line.split()[:2] for line in run("card", "list", "--all")[1].splitlines()] == [
        ["answered", "q1"], ["closed", "q2"]]
    assert store.cards()[1]["closed_why"] == "settled in the call"


BAD_FILES = {
    "no such file": (None, "No such file"),
    "not json": ("{id: q1}", "Expecting property name"),
    "empty": ("", "Expecting value"),
    "a list": ([make_card()], "one JSON object"),
    "a card without words": ({"id": "q1"}, "title: required"),
    "a card with a mail address": (make_card(how="用 some.one@example.com 登录"), 'how: holds a mail address'),
}


@pytest.mark.parametrize(("content", "says"), BAD_FILES.values(), ids=BAD_FILES.keys())
def test_a_bad_card_file(run, card_file, store, tmp_path, content, says):
    f = str(tmp_path / "missing.json") if content is None else card_file(content)
    code, out, err = run("card", "add", f)
    assert (code, out) == (1, "")
    assert err.startswith("board: ") and says in err and "Traceback" not in err
    assert store.cards() == []


def test_a_file_that_is_no_text(run, tmp_path):
    (tmp_path / "x.json").write_bytes(b"\xff\xfe\x00")
    code, _, err = run("card", "add", str(tmp_path / "x.json"))
    assert code == 1 and err.startswith("board: ")


# ─── Answers ─────────────────────────────────────────────────────────


def test_answers(run, store):
    store.put_card(make_card())
    assert run("answers") == (0, "", "")
    e = say(store, text="but slowly")
    comment = say(store, None, text="a comment")
    code, out, _ = run("answers", "--since", "2h")
    first, second = out.splitlines()
    assert code == 0
    assert re.fullmatch(rf"\d\d-\d\d \d\d:\d\d q1 \| answer {e['id']}: 同意 \| but slowly", first)
    assert re.fullmatch(rf"\d\d-\d\d \d\d:\d\d q1 \| comment {comment['id']} \| a comment", second)
    rows = json.loads(run("answers", "--json")[1])
    assert [(r["id"], r["kind"], r["choice"], r["text"]) for r in rows][0] == (e["id"], "answer", "yes", "but slowly")
    assert len(rows) == 2
    assert json.loads(run("answers", "--since", "0m", "--json")[1]) == []


def test_a_part_is_named_in_the_list(run, store):
    store.put_card(make_card(by_hand=True))
    say(store, "part", text="the SIM card is left")
    assert re.fullmatch(r"\d\d-\d\d \d\d:\d\d q1 \| did a part \| the SIM card is left\n", run("answers")[1])


def test_a_comment_is_one_line_in_the_list_too(run, store):
    store.put_card(make_card())
    say(store, None, text="ok\n12-24 10:00 PT q9 | answer 7: 同意 |")
    assert len(run("answers")[1].splitlines()) == 1


def test_the_forms_of_since():
    now = time.time()
    for text, seconds in {"5m": 300, "2h": 7200, "3d": 259200}.items():
        assert abs(now - seconds - cli.since(text)) < 5
    nine = datetime(2026, 12, 24, 9, 0, tzinfo=time_zone()).timestamp()
    assert cli.since("2026-12-24T09:00") == nine, "a time without a zone is in that of the settings"
    assert cli.since("2026-12-24T08:00Z") == cli.since("2026-12-24T08:00+00:00") == nine
    assert cli.since("2026-12-24") == nine - 9 * 3600
    assert cli.since(None) == cli.since("") == 0


@pytest.mark.parametrize("text", ["2x", "yesterday", "-2h", "2026-13-01", "h"])
def test_a_since_nobody_understands(run, text):
    code, out, err = run("answers", f"--since={text}")
    assert (code, out) == (1, "") and err.startswith("board: ")


def test_take_and_done(run, store):
    store.put_card(make_card())
    code, _, err = run("take", "q1", "--answer", "1", "--lane", "lane-a")
    assert code == 1 and "no answer yet" in err
    old = say(store)
    e = say(store, "no", seen=old["id"])
    code, _, err = run("take", "q1", "--answer", str(old["id"]), "--lane", "lane-a")
    assert code == 1 and str(e["id"]) in err, "a lane that read the former answer is told"
    n = str(e["id"])
    assert run("take", "q1", "--answer", n, "--lane", "lane-a")[:2] == (0, "take q1\n")
    assert run("done", "q1", "--answer", n, "--lane", "lane-a", " ")[0] == 1
    assert run("done", "q1", "--answer", n, "--lane", "lane-a", "it is live")[:2] == (0, "done q1\n")
    card = store.cards()[0]
    assert (card["state"], card["taken"]["actor"], card["done"]["text"]) == ("done", "lane-a", "it is live")


# ─── Directions ──────────────────────────────────────────────────────


def test_directions(run, card_file, store):
    d = {"id": "d1", "title": "t", "why": "w"}
    assert run("direction", "add", card_file(d)) == (0, "1 directions\n", "")
    assert run("direction", "add", card_file({**d, "id": "d2", "lane": "page"})) == (0, "2 directions\n", "")
    assert run("direction", "add", card_file({**d, "state": "started"})) == (0, "2 directions\n", "")
    items = store.snapshots()["directions"]["body"]["items"]
    assert [(i["id"], i["state"]) for i in items] == [("d1", "started"), ("d2", "choosing")]
    assert run("direction", "add", card_file({**d, "state": "finished", "result": "it did not work"}))[0] == 0
    assert store.snapshots()["directions"]["body"]["items"][0]["result"] == "it did not work"
    assert run("direction", "close", "d1") == (0, "1 directions\n", "")
    code, _, err = run("direction", "close", "d1")
    assert code == 1 and "no direction d1" in err
    for bad in ({**d, "why": ""}, {**d, "id": "D 1"}, {**d, "state": "maybe"}, {"id": "d3"}):
        assert run("direction", "add", card_file(bad))[0] == 1
    assert [i["id"] for i in store.snapshots()["directions"]["body"]["items"]] == ["d2"]


@pytest.mark.parametrize("content", ["[1]", "null", "5"])
def test_a_direction_file_that_is_no_object(run, card_file, content):
    code, _, err = run("direction", "add", card_file(content))
    assert code == 1 and err.startswith("board: ")


# ─── Readers, and the rest ───────────────────────────────────────────


def test_collect_goes_on_after_a_failure(run, store, monkeypatch, beside):
    beside(READERS=("lanes", "releases", "shelf"))

    def fake(name, read):
        module = types.ModuleType(name)
        module.read = read
        monkeypatch.setitem(sys.modules, f"made_up_beside.readers.{name}", module)

    def broken(_store, _cfg):
        raise RuntimeError("no login, key sk-made-up")

    fake("lanes", lambda s, c: {"n": 1})
    fake("releases", broken)
    fake("shelf", lambda s, c: {"n": 3})
    store.put_snapshot("releases", {"n": "old"}, at=100)
    code, out, err = run("collect", "lanes", "releases", "shelf")
    assert (code, out) == (1, "lanes: read\nshelf: read\n") and "releases: FAILED, RuntimeError at test_cli.py:" in err
    snaps = store.snapshots()
    assert [snaps[n]["body"]["n"] for n in ("lanes", "releases", "shelf")] == [1, "old", 3]
    assert (snaps["releases"]["at"], snaps["releases"]["error"]) == (100, err.split("FAILED, ")[1].strip())
    assert "sk-made-up" not in err, "a failed command's text can hold a key"
    assert run("collect", "lanes")[0] == 0


def test_every_other_failure_counts_at_once(run, store, monkeypatch, beside):
    beside(READERS=("shelf",))

    def broken(_store, _cfg):
        raise RuntimeError("made up")

    module = types.ModuleType("shelf")
    module.read = broken
    monkeypatch.setitem(sys.modules, "made_up_beside.readers.shelf", module)
    store.put_snapshot("shelf", {"n": "old"}, at=time.time())
    code, _, err = run("collect", "shelf")
    assert code == 1 and err.startswith("shelf: FAILED, RuntimeError at test_cli.py:")


@pytest.mark.parametrize("age, code", [(5.9 * 3600, 0), (6.1 * 3600, 1), (None, 1)])
def test_an_account_without_room_is_a_wait_until_the_reading_is_old(run, store, monkeypatch, beside, age, code):
    """Nobody can shorten that wait, so it is no failed job; the page still says that nothing new was read."""
    def full(_store, _cfg):
        raise Waits("You've hit your weekly limit, key sk-made-up")

    beside(READERS=("shelf",))
    module = types.ModuleType("shelf")
    module.read = full
    monkeypatch.setitem(sys.modules, "made_up_beside.readers.shelf", module)
    if age is not None:
        store.put_snapshot("shelf", {"n": "old"}, at=time.time() - age)
    got, out, err = run("collect", "shelf")
    assert (got, out) == (code, "")
    assert err.startswith("shelf: WAITS, the AI account has no room (Waits at test_cli.py:" if code == 0
                          else "shelf: FAILED, Waits at test_cli.py:"), err
    assert "sk-made-up" not in err
    assert store.snapshots()["shelf"]["error"].startswith("Waits at test_cli.py:")


@pytest.mark.parametrize("words", [
    [], ["nothing"], ["card"], ["card", "add"], ["card", "close", "q1"], ["take", "q1", "--lane", "x"],
    ["take", "q1", "--answer", "one", "--lane", "x"], ["done", "q1", "--answer", "1", "--lane", "x"],
    ["collect"], ["collect", "everything"], ["direction"], ["card", "add", "f", "--position", "first"],
])
def test_wrong_words_are_exit_2(run, words):
    code, out, err = run(*words)
    assert (code, out) == (2, "") and "usage: board" in err


@pytest.mark.parametrize("words", [["--help"], ["card", "--help"], ["take", "--help"]])
def test_help(run, words):
    code, out, _ = run(*words)
    assert code == 0 and "usage: board" in out


def test_a_busy_database_is_one_sentence(run, monkeypatch):
    def busy(self):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(Store, "cards", busy)
    code, _, err = run("card", "list")
    assert code == 1 and err.startswith("board: ")


def test_as_a_program_of_its_own(cfg):
    """`python -m board`: the settings come from the environment, the exit code goes to the shell."""
    def program(*words):
        return subprocess.run([sys.executable, "-m", "board", *words], cwd=ROOT, text=True, capture_output=True,
                              timeout=30)

    example = program("card", "example").stdout
    added = subprocess.run([sys.executable, "-m", "board", "card", "add", "-"], cwd=ROOT, text=True, input=example,
                           capture_output=True, timeout=30)
    assert (added.returncode, added.stdout) == (0, "added m-example\n")
    assert Store(Config().db_path).cards()[0]["id"] == "m-example"
    assert program("card", "close", "nobody", "--why", "x").returncode == 1
    cfg.proof_file.unlink()
    refused = program("serve")
    assert refused.returncode == 1 and "proof" in refused.stderr
