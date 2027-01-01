"""Shared parts of the board's tests. No test touches a real folder or the network."""
from __future__ import annotations

import itertools
import json
import os
import sys
import types

import pytest
from fastapi.testclient import TestClient

from board import __main__ as cli, config, extra
from board.app import create_app
from board.config import Config
from board.store import Store

PROOF = "proof-for-the-tests-" + "0" * 24
ORIGIN = "https://board.test"
FIRST_LINE = "12-24 09:00 PT, lead: a line somebody else wrote\n"
_numbers = itertools.count(1)


def headers(login: str = "", **more: str) -> dict[str, str]:
    """What a proxy sends on for a person, the owner when none is named, plus what the browser adds to a click."""
    login = login or os.environ.get("BOARD_OWNER", "kim")
    return {"X-Board-Proxy-Proof": PROOF, "X-Board-Login": login, "Origin": ORIGIN, **more}


def make_card(cid: str = "q1", **more) -> dict:
    return {
        "id": cid, "title": f"title of {cid}", "what": "what it is", "if_yes": "what yes does",
        "if_nothing": "what silence does", "recommend": "yes, because", "recommended": "yes",
        "options": [{"id": "yes", "label": "同意"}, {"id": "no", "label": "不同意"}], **more,
    }


def request_id() -> str:
    return f"request-{next(_numbers)}"


def click(client, card: str = "q1", choice: str | None = "yes", *, seen: int = 0, rev: int = 1, **more):
    """One POST as the page sends it; `more` overwrites or adds fields."""
    body = {"card": card, "request_id": request_id(), "choice": choice, "seen": seen, "rev": rev, **more}
    return client.post("/api/say", json=body)


def log_lines(cfg) -> list[str]:
    """What stands in the shared log after the line that was there before."""
    text = cfg.log_path.read_text()
    assert text.startswith(FIRST_LINE), "the log was truncated or overwritten"
    return text[len(FIRST_LINE):].splitlines(keepends=True)


@pytest.fixture(autouse=True)
def own_folders(tmp_path, monkeypatch):
    """Whatever a test forgets, a default leads into a made-up home: never to the real board, nor to the real sessions."""
    home = tmp_path / "board-home"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(config, "HOME", home)
    monkeypatch.setenv("BOARD_DATA", str(home / "data"))
    monkeypatch.setenv("BOARD_LOG", str(home / "shared/log.md"))
    monkeypatch.setenv("BOARD_PATROL", str(home / "no-list.py"))
    monkeypatch.setenv("BOARD_OWNER", "kim")
    monkeypatch.setenv("BOARD_READERS", "lee sam pat")
    monkeypatch.setenv("BOARD_TIME_ZONE", "Europe/Paris")
    monkeypatch.setenv("BOARD_PROXY_PROOF_FILE", str(home / "proof"))
    monkeypatch.setenv("BOARD_ORIGIN", ORIGIN)
    monkeypatch.setenv("BOARD_LANGUAGE", "zh")
    for name in ("BOARD_PORT", "BOARD_LOGIN_HEADER", "BOARD_SETTINGS", "BOARD_EXTRA"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def settings_file(tmp_path, monkeypatch):
    """Write lines into a settings file that everything after it goes by."""
    def write(*lines: str) -> str:
        f = tmp_path / "made-up.env"
        f.write_text("".join(f"{x}\n" for x in lines))
        monkeypatch.setenv("BOARD_SETTINGS", str(f))
        return str(f)
    return write


@pytest.fixture
def beside(monkeypatch):
    """A made-up package beside the board. What a test does not name is as if there were none."""
    def make(**names) -> types.ModuleType:
        assert set(names) <= set(extra.NAMES)
        module = types.ModuleType("made_up_beside")
        for name in extra.NAMES:
            setattr(module, name, names.get(name, getattr(extra, name)))
        monkeypatch.setitem(sys.modules, module.__name__, module)
        monkeypatch.setenv("BOARD_EXTRA", module.__name__)
        return module
    return make


@pytest.fixture
def cfg(own_folders) -> Config:
    """Settings with the proof in place and a shared log that already has a line."""
    c = Config()
    c.log_path.parent.mkdir(parents=True)
    c.log_path.write_text(FIRST_LINE)
    c.proof_file.write_text(PROOF + "\n")
    c.proof_file.chmod(0o600)
    return c


@pytest.fixture
def store(cfg) -> Store:
    return Store(cfg.db_path)


@pytest.fixture
def run(cfg, monkeypatch, capsys):
    """`board <words>` in this process: (exit code, what it prints, what it says about an error)."""
    def one(*words: str) -> tuple[int, str, str]:
        monkeypatch.setattr(sys, "argv", ["board", *words])
        try:
            code = cli.main()
        except SystemExit as e:
            code = e.code
        out = capsys.readouterr()
        return code, out.out, out.err
    return one


@pytest.fixture
def card_file(tmp_path):
    def write(content, name: str = "card.json") -> str:
        f = tmp_path / name
        f.write_text(content if isinstance(content, str) else json.dumps(content, ensure_ascii=False))
        return str(f)
    return write


@pytest.fixture
def app(cfg):
    return create_app(cfg)


@pytest.fixture
def client(app) -> TestClient:
    """Kim's browser behind a proxy. No background task runs: only a click tells the lead."""
    return TestClient(app, headers=headers(), raise_server_exceptions=False)


@pytest.fixture
def anybody(app) -> TestClient:
    """A caller who brings no header at all."""
    return TestClient(app, raise_server_exceptions=False)
