"""The board's own reader: which Claude Code sessions there are and what each does, and never what one said."""
from __future__ import annotations

import json
import subprocess
import time

import pytest
from fastapi.testclient import TestClient

import board.app
from board.app import create_app
from board.readers import collect, lanes
from .conftest import headers


def session(name: str, state: str, **more) -> dict:
    return {"runtime": "claude", "account": "a", "name": name, "id": f"id-{name}", "state": state, "since": 1000.0,
            "detail": f"detail of {name}", "last_words": f"words of {name}", "where": "", **more}


@pytest.fixture
def patrol(cfg):
    """A made-up list in the place of Clade's; the reader starts it as a program, as it does the real one."""
    def make(*sessions, missed=(), schema="clade.patrol/v1", raw=None):
        said = raw if raw is not None else json.dumps({"schema": schema, "sessions": sessions, "not_measured": list(missed)})
        cfg.patrol.write_text(f"import sys\nassert sys.argv[1:] == ['--json']\nprint({said!r})\n")
    return make


@pytest.mark.parametrize("state, part", lanes.STATES.items())
def test_each_state_has_a_part_and_a_sentence(store, cfg, patrol, state, part):
    patrol(session("shop", state))
    [row] = lanes.read(store, cfg)["lanes"]
    assert (row["name"], row["state"], row["since"]) == ("shop", part, 1000.0) and "shop" in row["doing"]


def test_nothing_that_a_session_said_is_kept(store, cfg, patrol):
    patrol(*(session(f"s{i}", state) for i, state in enumerate(lanes.STATES)))
    kept = json.dumps(lanes.read(store, cfg))
    assert "words of" not in kept and "detail of" not in kept and "id-" not in kept


def test_a_state_that_is_new_to_the_board_is_told_as_unknown(store, cfg, patrol):
    patrol(session("shop", "something-new"))
    assert lanes.read(store, cfg)["lanes"][0]["state"] == "idle"


def test_who_is_left_out(store, cfg, patrol):
    background = {"detail": "background session, done"}
    patrol(session("codex", "unknown", runtime="codex"), session("old", "unknown", **background),
           session("busy", "working", **background), session("b", "free", where="shop:2"), session("a", "free"))
    assert [x["name"] for x in lanes.read(store, cfg)["lanes"]] == ["a", "busy", "shop:2"]


def test_a_list_with_a_gap_says_so_and_an_empty_one_with_a_gap_is_no_reading(store, cfg, patrol):
    gap = ["Claude Code sessions of .claude: could not be asked"]
    patrol(session("shop", "free"), missed=gap)
    assert lanes.read(store, cfg)["incomplete"] is True
    patrol(session("shop", "free"), missed=["Codex usage: could not be asked"])
    assert lanes.read(store, cfg)["incomplete"] is False
    patrol(missed=gap)
    with pytest.raises(ValueError, match="no session"):
        lanes.read(store, cfg)
    patrol()
    assert lanes.read(store, cfg) == {"lanes": [], "incomplete": False}


@pytest.mark.parametrize("raw", ["", "nothing", "[]", '{"schema": "clade.patrol/v2", "sessions": [], "not_measured": []}'])
def test_another_answer_keeps_the_last_reading(store, cfg, patrol, run, raw):
    patrol(session("shop", "free"))
    assert run("collect", "lanes")[0] == 0
    patrol(raw=raw)
    code, _, err = run("collect", "lanes")
    assert code == 1 and err.startswith("lanes: FAILED")
    assert [x["name"] for x in store.snapshots()["lanes"]["body"]["lanes"]] == ["shop"] and store.snapshots()["lanes"]["error"]


def test_a_list_that_stops_with_an_error_is_no_reading(store, cfg):
    cfg.patrol.write_text("raise SystemExit(3)\n")
    with pytest.raises(subprocess.CalledProcessError):
        lanes.read(store, cfg)


def until(true) -> bool:
    for _ in range(200):
        if true():
            return True
        time.sleep(0.05)
    return False


def test_the_service_reads_by_itself_again_and_again(cfg, patrol, monkeypatch):
    monkeypatch.setattr(board.app, "READ_EVERY", 0.05)
    patrol(session("first", "free"))
    with TestClient(create_app(cfg), base_url=cfg.origin) as client:
        def names():
            return [x["name"] for x in (client.get("/api/state", headers=headers()).json()["lanes"] or {"body": {"lanes": []}})["body"]["lanes"]]
        assert until(lambda: names() == ["first"])
        patrol(session("second", "free"))
        assert until(lambda: names() == ["second"])


@pytest.mark.parametrize("why", ["a package", "no list"])
def test_when_the_service_does_not_read_by_itself(cfg, patrol, monkeypatch, beside, why):
    """A package beside the board has timers of its own. Without Clade's list nothing fails every two minutes."""
    asked = []
    monkeypatch.setattr(board.app, "collect", lambda *a, **k: asked.append(a))
    if why == "a package":
        patrol()
        beside()
    with TestClient(create_app(cfg)):
        time.sleep(0.3)
    assert asked == []


def test_without_clades_list_the_command_says_what_is_missing(store, cfg, capsys):
    assert collect(store, cfg, ["lanes"]) == 1
    said = capsys.readouterr().err
    assert str(cfg.patrol) in said and "BOARD_PATROL" in said
    assert "SettingsError" in store.snapshots()["lanes"]["error"] and str(cfg.patrol) not in store.snapshots()["lanes"]["error"]
