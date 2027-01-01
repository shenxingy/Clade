"""The words of the board: whole in every language, and the same table for the page and the service."""
from __future__ import annotations

import json
import re
import types

import pytest
from fastapi.testclient import TestClient

from board import language
from board.app import STATIC, create_app
from board.config import Config, SettingsError
from board.store import check_card

from .conftest import click, headers, make_card

TABLES = {n: json.loads((language.HERE / f"{n}.json").read_text(encoding="utf-8")) for n in language.languages()}
SCRIPTS = "".join((STATIC / f).read_text(encoding="utf-8") for f in ("app.js", "notes.js"))
HAN = re.compile(r"[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef]")


def forms(text) -> list[str]:
    return list(text.values()) if isinstance(text, dict) else [text]


def names(text) -> set[str]:
    return {n for f in forms(text) for n in re.findall(r"\{([a-z]+)\}", f)}


def test_every_language_has_the_same_texts():
    assert set(TABLES) == {"en", "zh"}
    first = TABLES["en"]
    for name, table in TABLES.items():
        assert list(table) == list(first), name
        for key, text in table.items():
            assert all(isinstance(f, str) for f in forms(text)), (name, key)
            assert not isinstance(text, dict) or set(text) == {"one", "other"}, (name, key)
            assert names(text) == names(first[key]), (name, key)
            assert key == "gap" or all(f.strip() for f in forms(text)), (name, key)


def test_no_word_of_another_language_is_left():
    assert [k for k, t in TABLES["en"].items() if any(HAN.search(f) for f in forms(t))] == []
    code = re.sub(r"/\*.*?\*/|(?<![:'\"])//[^\n]*", "", SCRIPTS, flags=re.S)
    left = [line.strip() for line in code.splitlines() if HAN.search(line)]
    assert len(left) == 4 and all("[。.]" in x or "[，,]" in x for x in left), left


def test_the_page_asks_only_for_texts_that_exist():
    used = set(re.findall(r"\btxn?\(\s*'(\w+)'", SCRIPTS)) | set(re.findall(r"\bTEXT\.(\w+)", SCRIPTS))
    used |= set(re.findall(r"\{\{(\w+)\}\}", (STATIC / "index.html").read_text(encoding="utf-8")))
    assert len(used) >= 200 and used <= set(TABLES["en"])


def test_every_text_is_used():
    """One that nobody asks for by its name belongs to a family: tx(`view_${...}`)."""
    code = SCRIPTS + (STATIC / "index.html").read_text(encoding="utf-8")
    code += "".join(p.read_text(encoding="utf-8") for p in [*STATIC.parent.glob("*.py"), *STATIC.parent.glob("readers/*.py")])
    families = tuple(set(re.findall(r"\btx\(`(\w+_)\$\{", code)) | {"again_", "fail_", "saved_", "session_"})  # built in a condition
    assert [k for k in TABLES["en"] if not re.search(rf"\b{k}\b", code) and not k.startswith(families)] == []


def test_the_patterns_and_lists_fit():
    for name, t in TABLES.items():
        for key in ("keep_whole", "product_first", "typed_for_him"):
            re.compile(t[key])
        assert len(t["months"].split(" ")) == 12 and len(t["quotes"]) == 4, name
        assert all(t["urgency"].split("|")), name


def test_the_page_gets_the_table_of_the_service(client):
    r = client.get("/text.js")
    assert r.headers["content-type"].startswith("text/javascript")
    texts, zone = re.fullmatch(r"window\.boardText = (.*);\nwindow\.boardZone = (.*);\n", r.text).groups()
    assert json.loads(texts) == TABLES["zh"] and json.loads(zone) == "Europe/Paris"
    page = client.get("/").text
    assert page.index('src="/text.js"') < page.index('src="/notes.js"') < page.index('src="/app.js"')
    assert "{{" not in page and '<html lang="zh-CN">' in page and "需要你" in page


def test_a_board_in_english(cfg, monkeypatch):
    monkeypatch.setenv("BOARD_LANGUAGE", "en")
    app = create_app(Config())
    app.state.store.put_card(make_card(what="see the letter", by_hand=True))
    with TestClient(app, headers=headers()) as c:
        part = click(c, choice="part")
        assert part.status_code == 200 and part.json()["saved"]["label"] == "Did a part"
        page, manifest = c.get("/").text, c.get("/manifest.webmanifest")
        assert not HAN.search(page) and '<html lang="en">' in page and "Needs you" in page
        assert manifest.json()["name"] == "Needs you" and manifest.json()["lang"] == "en"
        assert manifest.headers["content-type"] == "application/manifest+json"
        refused = c.get("/", headers=headers("stranger"))
        assert refused.status_code == 403 and "You cannot open this page" in refused.text and not HAN.search(refused.text)


def test_without_a_setting_it_is_english(monkeypatch):
    monkeypatch.delenv("BOARD_LANGUAGE")
    assert language.say("view_need") == "Needs you"


def test_a_language_that_is_not_there_stops_the_start(cfg, monkeypatch):
    monkeypatch.setenv("BOARD_LANGUAGE", "../zh")
    with pytest.raises(SettingsError, match="there are en, zh"):
        create_app(Config())


def test_other_words_are_another_page(cfg, monkeypatch):
    """A page left open in the old words has to learn that it is an old one."""
    def version() -> str:
        with TestClient(create_app(Config()), headers=headers()) as c:
            return c.get("/api/state").json()["page"]
    first = version()
    monkeypatch.setenv("BOARD_LANGUAGE", "en")
    assert version() != first


def test_text_from_outside_is_not_markup(client, monkeypatch):
    monkeypatch.setitem(language.table(), "refused_person", "<b>ask</b>")
    assert "&lt;b&gt;ask" in client.get("/", headers=headers("stranger")).text


@pytest.fixture
def package(tmp_path, monkeypatch):
    """A package beside the board with its own words."""
    def make(**words) -> None:
        (tmp_path / "text").mkdir()
        (tmp_path / "text/zh.json").write_text(json.dumps(words))
        module = types.ModuleType("made_up_words")
        module.__file__ = str(tmp_path / "__init__.py")
        monkeypatch.setattr(language, "beside", lambda _: module)
        language._table.cache_clear()
    yield make
    language._table.cache_clear()


def test_a_package_replaces_single_texts(package):
    package(only_owner="ask the made-up owner")
    assert language.say("only_owner") == "ask the made-up owner"
    assert language.say("ok") == TABLES["zh"]["ok"]


def test_a_package_can_not_add_a_text(package):
    package(only_ownr="a slip")
    with pytest.raises(SettingsError, match="no text only_ownr"):
        language.table()


@pytest.mark.parametrize("name", TABLES)
def test_the_sample_card_is_one_the_board_takes(monkeypatch, name):
    monkeypatch.setenv("BOARD_LANGUAGE", name)
    card = language.example()
    check_card(card)
    assert bool(HAN.search(json.dumps(card, ensure_ascii=False))) == (name == "zh")
