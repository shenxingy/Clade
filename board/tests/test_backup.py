"""The daily copy: whole, counted, and never in the way of the live database."""
from __future__ import annotations

import sqlite3

import pytest

from board import __main__ as cli
from board import backup
from board.config import Config
from board.notes import Notes
from board.store import Store

CARD = {
    "id": "q1", "title": "t", "what": "w", "if_yes": "y", "if_nothing": "n", "recommend": "r",
    "options": [{"id": "yes", "label": "Yes"}, {"id": "no", "label": "No"}],
}


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    monkeypatch.setenv("BOARD_DATA", str(tmp_path / "data"))
    c = Config()
    store = Store(c.db_path)
    store.put_card(CARD)
    store.say(card="q1", actor="kim", request_id="request-1", choice="yes", rev=1)
    Notes(store).press(do="add", actor="kim", request_id="request-2", items=["water the ferns"])
    return c


def test_a_copy_holds_the_answer_and_can_be_opened(cfg, tmp_path):
    other = tmp_path / "other-disk"
    assert backup.main(["--also", str(other)]) == 0
    first = list((cfg.data_dir / "backups").iterdir())
    second = list(other.iterdir())
    assert len(first) == len(second) == 1
    for f in (*first, *second):
        assert backup.counts(f) == {"cards": 1, "events": 1, "notes": 1, "note_events": 1}
        assert f.stat().st_mode & 0o077 == 0
    assert Store(first[0]).cards()[0]["answer"]["choice"] == "yes"


def test_a_damaged_file_is_no_copy(tmp_path):
    bad = tmp_path / "bad.db"
    bad.write_bytes(b"not a database, just text that is long enough" * 50)
    with pytest.raises(sqlite3.DatabaseError):
        backup.counts(bad)


def test_only_old_copies_of_its_own_name_are_removed(cfg):
    folder = cfg.data_dir / "backups"
    folder.mkdir()
    for n in range(backup.KEEP + 5):
        (folder / f"board-20260101-{n:06d}.db").write_bytes(b"")
    (folder / "board-keep-me.db").write_bytes(b"mine")
    backup.thin(folder)
    left = sorted(p.name for p in folder.iterdir())
    assert "board-keep-me.db" in left
    assert len(left) == backup.KEEP + 1
    assert "board-20260101-000004.db" not in left and "board-20260101-000005.db" in left


def test_another_database_is_no_copy_and_an_old_one_without_notes_is(cfg, tmp_path):
    other = tmp_path / "other.db"
    with sqlite3.connect(other) as db:
        db.execute("CREATE TABLE cards(id)")
    with pytest.raises(ValueError, match="not a database of the board"):
        backup.counts(other)
    with sqlite3.connect(other) as db:
        db.execute("CREATE TABLE events(id)")
    assert backup.counts(other) == {"cards": 0, "events": 0}


def test_the_command_makes_the_copy_and_counts_it(cfg, capsys):
    assert cli.run(["backup"]) == 0
    (made,) = (cfg.data_dir / "backups").iterdir()
    assert capsys.readouterr().out == f"{made} {backup.counts(made)}\n"
    assert cli.run(["backup", "--check", str(made)]) == 0
    assert len(list((cfg.data_dir / "backups").iterdir())) == 1, "a look makes no copy"
