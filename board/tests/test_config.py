"""The settings: where each one comes from, and that a broken file is never passed over."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import board
from board.config import Config, SettingsError, setting, time_zone


def test_the_environment_wins_then_the_file_then_the_default(settings_file, monkeypatch):
    for name in ("BOARD_OWNER", "BOARD_READERS", "BOARD_PATROL"):
        monkeypatch.delenv(name)
    default = Config().login_header
    settings_file("# a remark", "", "BOARD_OWNER=kim", "BOARD_READERS=kim lee", "BOARD_PATROL=~/a = b.py")
    c = Config()
    assert (c.owner, c.readers, c.login_header) == ("kim", {"kim", "lee"}, default)
    assert c.patrol == Path.home() / "a = b.py"
    monkeypatch.setenv("BOARD_OWNER", "lee")
    monkeypatch.setenv("BOARD_READERS", "")  # nobody: must not fall back to the people in the file
    assert (Config().owner, Config().readers) == ("lee", frozenset())


@pytest.mark.parametrize("text", ["BOARD_OWNER kim", "BOARD_OWNER=a\nBOARD_OWNER=b", "export BOARD_OWNER=a", " BOARD_OWNER=a", "OWNER=a"])
def test_a_line_of_another_form_stops_the_program(settings_file, text):
    settings_file(text)
    with pytest.raises(SettingsError, match="must be BOARD_NAME=value"):
        Config()


@pytest.mark.parametrize("name", ["BOARD_READER", "BOARD_DATE", "BOARD_ROOT", "BOARD_SETTINGS"])
def test_a_name_that_is_no_setting_stops_the_program(settings_file, name):
    """With a letter forgotten, the default would let in its own people without a word."""
    settings_file("BOARD_OWNER=kim", f"{name}=kim")
    with pytest.raises(SettingsError, match=f"line 2: {name} is no setting"):
        Config()


@pytest.mark.parametrize("text", ["", "# only a remark\n\n"])
def test_a_file_that_sets_nothing_stops_the_program(settings_file, text):
    settings_file(text)
    with pytest.raises(SettingsError, match="sets nothing"):
        Config()


def test_without_any_setting_it_is_a_board_for_one_person_on_this_machine(monkeypatch):
    for name in [n for n in os.environ if n.startswith("BOARD_")]:
        monkeypatch.delenv(name)
    c, home = Config(), Path.home()
    assert (c.data_dir, c.log_path) == (home / ".local/share/clade-board", home / ".local/share/clade-board/events.log")
    assert (c.origin, c.owner, c.people, c.proof_file, time_zone()) == ("http://127.0.0.1:8750", "owner", {"owner"}, None, None)
    assert setting("BOARD_LANGUAGE", "en") == "en"


@pytest.mark.parametrize("said", ["80", "0", "65536", "87x", "", "8750 ", "\u0668\u0667\u0665\u0660"])
def test_a_port_that_is_none_stops_the_program(monkeypatch, said):
    monkeypatch.setenv("BOARD_PORT", said)
    with pytest.raises(SettingsError, match="no port between"):
        Config()


@pytest.mark.parametrize("said", ["Nowhere/Town", "../../etc/passwd", "/etc/localtime"])
def test_a_zone_that_is_none_stops_the_program(monkeypatch, said):
    monkeypatch.setenv("BOARD_TIME_ZONE", said)
    with pytest.raises(SettingsError, match="no time zone"):
        time_zone()


def test_the_owner_may_always_read():
    assert Config(owner="ann", readers=frozenset({"bob"})).people == {"ann", "bob"}


def test_the_code_can_not_ask_for_a_setting_that_no_file_could_set():
    with pytest.raises(SettingsError, match="BOARD_NEW is not on the list"):
        setting("BOARD_NEW")


def test_a_file_that_was_named_must_be_there(settings_file):
    Path(settings_file("BOARD_OWNER=kim")).unlink()
    with pytest.raises(SettingsError, match="can not be read"):
        Config()


def test_a_broken_file_is_told_also_when_the_environment_answers(settings_file, monkeypatch, run):
    monkeypatch.setenv("BOARD_OWNER", "kim")
    settings_file("nonsense")
    with pytest.raises(SettingsError):
        setting("BOARD_OWNER")
    code, out, err = run("card", "list")
    assert code != 0 and out == "" and "nonsense" not in err and "line 1" in err


def test_the_file_beside_the_code_is_read_by_itself(tmp_path):
    """As in a release: no variable is set, the package lies beside its board.env."""
    (tmp_path / "board").mkdir()
    for name in ("__init__.py", "config.py"):
        shutil.copy(Path(board.__file__).parent / name, tmp_path / "board" / name)
    (tmp_path / "board.env").write_text("BOARD_OWNER=kim\n")
    env = {k: v for k, v in os.environ.items() if not k.startswith("BOARD_")}

    def owner():
        return subprocess.run([sys.executable, "-P", "-c", "from board.config import Config; print(Config().owner)"], text=True,
                              capture_output=True, cwd="/", env={**env, "PYTHONPATH": str(tmp_path)})
    assert owner().stdout == "kim\n"
    (tmp_path / "board.env").unlink()
    (tmp_path / "board.env").symlink_to(tmp_path / "gone")
    assert owner().stdout == "" and "can not be read" in owner().stderr, "a link that leads nowhere is no missing file"
