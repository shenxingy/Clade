"""The one seam to a package beside the board: complete, or the program stops."""
from __future__ import annotations

import re
import sqlite3
import sys
import types

import pytest
from fastapi.testclient import TestClient

from board import extra
from board.app import STATIC, create_app
from board.config import SettingsError, setting
from board.store import Refused

from .conftest import click, headers, log_lines, make_card


def test_nothing_named_means_nothing_added(run, monkeypatch):
    assert extra.load().READERS == ("lanes",) and extra.load().__name__ == ""
    assert run("collect", "anything")[0] == 2
    monkeypatch.setenv("BOARD_EXTRA", "")
    assert extra.load().READERS == ("lanes",)


def test_a_lane_asks_and_answers_with_no_package(run, store, client):
    store.put_card(make_card())
    number = click(client).json()["saved"]["id"]
    assert run("take", "q1", "--answer", str(number), "--lane", "a") == (0, "take q1\n", "")
    client.post("/api/note", json={"do": "add", "request_id": "request-of-notes", "items": ["a"]})
    code, out, err = run("note", "say", "1", "--read", "1", "--lane", "a", "--state", "asking", "red or blue?")
    assert (code, err) == (0, "") and out.startswith("asking #1, event ")


def test_a_package_that_is_not_there_stops_every_command(run, card_file, monkeypatch, cfg):
    monkeypatch.setenv("BOARD_EXTRA", "no_such_package")
    for words in (("card", "list"), ("card", "add", card_file(make_card())), ("answers",)):
        code, out, err = run(*words)
        assert (code, out) == (1, "") and "no_such_package can not be loaded" in err
    with pytest.raises(SettingsError):
        create_app(cfg)


@pytest.mark.parametrize("name", extra.NAMES)
def test_a_package_that_lacks_one_name_stops_the_program(beside, run, name):
    delattr(beside(), name)
    code, _, err = run("card", "list")
    assert code == 1 and f"lacks {name}" in err


def test_a_variable_can_not_switch_off_what_the_file_names(beside, settings_file, monkeypatch):
    """One session with another variable would put a question past the check of everybody."""
    beside(HELP="the package")
    settings_file("BOARD_EXTRA=made_up_beside")
    for value in ("", "another_one"):
        monkeypatch.setenv("BOARD_EXTRA", value)
        assert extra.load().HELP == "the package"


def test_the_settings_of_the_package_may_stand_in_the_file(beside, settings_file):
    beside(SETTINGS=("BOARD_ITS_OWN",))
    settings_file("BOARD_ITS_OWN=x", "BOARD_EXTRA=made_up_beside")
    assert setting("BOARD_ITS_OWN") == "x"
    settings_file("BOARD_ITS_OWN=x", "BOARD_ANOTHER=y", "BOARD_EXTRA=made_up_beside")
    with pytest.raises(SettingsError, match="line 2: BOARD_ANOTHER is no setting"):
        setting("BOARD_ITS_OWN")


def test_a_new_card_is_shown_to_the_package_inside_the_write(beside, store):
    seen = []

    def check(card, snapshot):
        seen.append((card["id"], snapshot("list"), snapshot("nothing")))
        if card["id"] == "no":
            raise Refused("made_up", "not this one")
        return {**card, "what": "with a word of the package"}

    beside(check_card=check)
    store.put_snapshot("list", {"n": 1})
    assert store.put_card(make_card("yes")) == "added"
    with pytest.raises(Refused, match="not this one"):
        store.put_card(make_card("no"))
    assert seen == [("yes", {"n": 1}, None), ("no", {"n": 1}, None)]
    seen.clear()
    assert [(c["id"], c["what"]) for c in store.cards()] == [("yes", "with a word of the package")]
    assert store.put_card(make_card("yes")) == "same"
    store.put_card(make_card("no"), source="elsewhere")  # carried over: it was asked long ago
    assert [name for name, *_ in seen] == ["yes"]


def test_the_package_looks_at_a_new_card_before_the_write_and_knows_fields_of_its_own(beside, store):
    def look(card):
        with sqlite3.connect(store.path, timeout=0) as other:
            other.execute("BEGIN IMMEDIATE")  # nobody waits behind it
        if card.get("mood") == "bad":
            raise Refused("made_up", "not in this mood")

    beside(new_card=look, CARD_FIELDS=("mood",))
    with pytest.raises(Refused, match="not in this mood"):
        store.put_card(make_card("no", mood="bad"))
    assert store.put_card(make_card("yes", mood="good")) == "added" and store.cards()[0]["mood"] == "good"
    with pytest.raises(Refused, match="unknown fields: colour"):
        store.put_card(make_card("no", colour="red"))
    store.put_card(make_card("carried", mood="bad"), source="elsewhere")


def test_the_page_gets_the_readings_as_the_package_leaves_them(beside, app, client):
    def change(snapshots, cards):
        snapshots["made_up"]["body"] = {"cards": len(cards)}

    app.state.store.put_card(make_card())
    app.state.store.put_snapshot("made_up", {"cards": 0})
    app.state.store.put_snapshot("another", {})
    assert not {"made_up", "another"} & set(client.get("/api/state").json()), "a reading that nobody names stays here"
    beside(before_page=change, SNAPSHOTS=("made_up",))
    page = client.get("/api/state").json()
    assert page["made_up"]["body"] == {"cards": 1} and "another" not in page


def test_no_reading_of_the_package_takes_the_place_of_the_questions(beside, app, client):
    version = client.get("/api/state").json()["page"]
    beside(SNAPSHOTS=("cards", "me", "page"))
    app.state.store.put_card(make_card())
    app.state.store.put_snapshot("cards", {"cards": 0})
    page = client.get("/api/state").json()
    assert [c["id"] for c in page["cards"]] == ["q1"] and page["me"]["login"] == "kim"
    assert page["page"] == version and version


@pytest.mark.parametrize("wrong", [KeyError, TypeError, AttributeError])
def test_a_reading_the_package_can_not_read_hides_no_question(beside, app, client, wrong):
    def change(snapshots, cards):
        raise wrong("odd")

    beside(before_page=change)
    app.state.store.put_card(make_card())
    page = client.get("/api/state")
    assert page.status_code == 200 and [c["id"] for c in page.json()["cards"]] == ["q1"]


# ─── The page ─────────────────────────────────────────────────────────


@pytest.fixture
def package_page(beside, tmp_path, cfg):
    """The page with files of the package beside the board; `files` stand in its folder `static`."""
    def make(*names: str, files: dict[str, str] | None = None, **more) -> TestClient:
        static = tmp_path / "package" / "static"
        static.mkdir(parents=True, exist_ok=True)
        for name, text in (files if files is not None else dict.fromkeys(names, "/* made up */")).items():
            (static / name).write_text(text)
        beside(PAGE=names, **more).__file__ = str(static.parent / "__init__.py")
        return TestClient(create_app(cfg))
    return make


def test_the_page_loads_the_files_of_the_package_before_its_own(client, package_page):
    before = client.get("/", headers=headers()).text
    assert client.get("/more.js").status_code == 404
    page = package_page("more.css", "more.js", files={"more.css": "a{}", "more.js": "let a;"})
    html = page.get("/", headers=headers()).text
    assert html == before.replace('<script src="/app.js" defer>', '<link rel="stylesheet" href="/more.css">\n<script src="/more.js" data-part defer></script>\n<script src="/app.js" defer>')
    assert html.index("/app.css") < html.index("/more.css"), "it can change the look of the board"
    for name, text, kind in (("more.css", "a{}", "text/css"), ("more.js", "let a;", "text/javascript")):
        got = page.get(f"/{name}", headers=headers("pat"))
        assert (got.status_code, got.text, got.headers["content-type"].split(";")[0]) == (200, text, kind)
        assert page.get(f"/{name}").status_code == 403, "only who may read the board"


WHOLE = "(window.boardFiles ||= []).push(document.currentScript.src);"


def test_a_file_of_the_page_says_in_its_last_line_that_it_came_whole(client):
    """Without that line the page says that something is missing: app.js looks for the address of each `data-part`."""
    assert re.findall(r'<script src="/([a-z]+)\.js" data-part', client.get("/", headers=headers()).text) == ["notes"]
    assert (STATIC / "notes.js").read_text(encoding="utf-8").splitlines()[-1].startswith(WHOLE)


def test_a_page_left_open_learns_of_a_new_file_of_the_package(package_page):
    def version(text):
        return package_page("more.js", files={"more.js": text}).get("/api/state", headers=headers()).json()["page"]
    assert version("one") == version("one") != version("two")


@pytest.mark.parametrize("name", ["app.js", "notes.js", "app.css"])
def test_the_package_can_not_take_the_place_of_a_file_of_the_page(package_page, name):
    with pytest.raises(SystemExit, match=name):
        package_page(name)


@pytest.mark.parametrize("name", ["../secret.js", "a.html", "a b.js", '"><x>.js', "a.js\n"])
def test_a_file_with_an_odd_name_never_gets_into_the_page(package_page, name):
    with pytest.raises(SystemExit, match="can not be put into the page"):
        package_page(name, files={})


def test_a_file_of_the_package_that_is_not_there_stops_the_program(package_page):
    with pytest.raises(FileNotFoundError):
        package_page("more.js", files={})


def test_the_package_adds_addresses_and_takes_none(package_page, store):
    def add(app, got, cfg):
        app.get("/api/more")(lambda: {"cards": len(got.cards()), "owner": cfg.owner})
        app.get("/api/state")(lambda: {"cards": "none of yours"})
        app.get("/")(lambda: "another page")

    page = package_page(add_routes=add)
    page.app.state.store.put_card(make_card())
    assert page.get("/api/more", headers=headers("pat")).json() == {"cards": 1, "owner": "kim"}
    assert page.get("/api/more").status_code == 403, "the door stands before it"
    assert len(page.get("/api/state", headers=headers()).json()["cards"]) == 1
    assert "<title>" in page.get("/", headers=headers()).text


# ─── Commands and words ───────────────────────────────────────────────


def test_a_command_of_the_package(beside, run, cfg):
    def add(sub):
        p = sub.add_parser("greet")
        p.add_argument("name")
        p.set_defaults(run=lambda args, got: print(args.name, got == cfg) or 3)

    beside(add_commands=add, HELP="  board greet NAME   says a name\n")
    assert run("greet", "Ann") == (3, "Ann True\n", "")
    assert "says a name" in run("--help")[1]


def test_the_package_speaks_to_the_lane(beside, run, store, client):
    beside(after_answer=lambda s, card, answer: f"{card} {answer}: write it down", after_question=lambda s, text: [f"asked: {text}"])
    store.put_card(make_card())
    number = click(client).json()["saved"]["id"]
    assert run("take", "q1", "--answer", str(number), "--lane", "a") == (0, "take q1\n", f"q1 {number}: write it down\n")
    client.post("/api/note", json={"do": "add", "request_id": "request-of-notes", "items": ["a"]})
    say = ("note", "say", "1", "--read", "1", "--lane", "a", "--state")
    assert run(*say, "asking", "red or blue?")[2] == "asked: red or blue?\n"
    assert run(*say, "doing", "red")[2] == ""


def test_the_words_of_a_line(beside, app, client, cfg):
    beside(LOG_WORDS={"for": " FOR the lead", "who": "ANN "})
    app.state.store.put_card(make_card())
    click(client)
    assert re.fullmatch(r"\d\d-\d\d \d\d:\d\d, board FOR the lead: ANN ANSWERED q1: .*\n", log_lines(cfg)[-1])


def test_a_failure_in_the_package_is_told_by_its_place(beside, run, monkeypatch, tmp_path):
    """The kind and the line of the package's own code, never the text: that can hold a key."""
    folder = tmp_path / "package"
    folder.mkdir()
    (folder / "clock.py").write_text("def read(store, cfg):\n    raise ValueError('key sk-made-up')\n")
    beside(READERS=("clock",)).__file__ = str(folder / "__init__.py")
    module = types.ModuleType("clock")
    exec(compile((folder / "clock.py").read_text(), str(folder / "clock.py"), "exec"), module.__dict__)
    monkeypatch.setitem(sys.modules, "made_up_beside.readers.clock", module)
    assert run("collect", "clock") == (1, "", "clock: FAILED, ValueError at clock.py:2\n")
