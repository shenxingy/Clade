"""`board.sh`, the first start on a machine of somebody else: its own Python environment, whole or not at all."""
from __future__ import annotations

import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]
# Stands in for a Python that can make an environment, without the network: what it makes is a way to our own Python,
# and `pip` writes down that it was asked.
MADE = f"""#!/bin/sh
if [ "$1 $2" = "-m pip" ]; then echo "$@" >> "$HOME/pip"; exit "$(cat "$HOME/pip-ends" 2>/dev/null || echo 0)"; fi
exec "{sys.executable}" "$@"
"""
PYTHON = f"""#!/bin/sh
if [ "$1 $2" = "-m venv" ]; then mkdir -p "$3/bin" && cp "$HOME/made" "$3/bin/python"; exit; fi
exec "{sys.executable}" "$@"
"""


@pytest.fixture
def home(tmp_path):
    for name, text in (("made", MADE), ("python", PYTHON)):
        (tmp_path / name).write_text(text)
        (tmp_path / name).chmod(0o755)
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin/board").symlink_to(os.path.relpath(HERE / "board.sh", tmp_path / "bin"))
    return tmp_path


def board(home: Path, *words: str, **env: str) -> subprocess.CompletedProcess:
    return subprocess.run([home / "bin/board", *words], cwd=home, text=True, capture_output=True, timeout=60,
                          env={"HOME": str(home), "PATH": os.environ["PATH"], "BOARD_PYTHON": str(home / "python"), **env})


def environments(home: Path) -> list[Path]:
    return list((home / ".cache/clade-board").iterdir())


def test_the_first_call_makes_the_environment_and_the_second_uses_it(home):
    (home / "board").mkdir()  # a folder of that name where it is called from is not the board
    (home / "board/__init__.py").write_text("raise SystemExit('the wrong board')")
    first = board(home, "card", "list")
    assert (first.returncode, first.stdout) == (0, "") and "the first start makes" in first.stderr
    assert str(HERE / "requirements.txt") in (home / "pip").read_text()
    second = board(home, "card", "example")
    assert second.returncode == 0 and '"id": "m-example"' in second.stdout and not second.stderr
    assert len((home / "pip").read_text().splitlines()) == 1 and len(environments(home)) == 1
    assert (home / ".local/share/clade-board/board.db").exists()


def test_a_first_start_that_fails_leaves_nothing_and_can_be_repeated(home):
    (home / "pip-ends").write_text("1")
    assert board(home, "card", "list").returncode == 1 and environments(home) == []
    (home / "pip-ends").unlink()
    assert board(home, "card", "list").returncode == 0


def test_two_first_starts_at_once_end_with_one_environment(home):
    with ThreadPoolExecutor() as pool:
        ends = [f.result() for f in [pool.submit(board, home, "card", "list") for _ in range(4)]]
    assert [e.returncode for e in ends] == [0] * 4, [e.stderr for e in ends]
    assert len(environments(home)) == 1


def test_an_environment_whose_python_is_gone_is_made_anew(home):
    board(home, "card", "list")
    (environments(home)[0] / "bin/python").unlink()
    (environments(home)[0] / "old").touch()
    assert board(home, "card", "list").returncode == 0
    assert len(environments(home)) == 1 and not (environments(home)[0] / "old").exists()


def test_without_a_python_that_is_new_enough_it_says_what_is_missing(home):
    (home / "python").write_text("#!/bin/sh\nexit 1\n")
    end = board(home, "card", "list")
    assert end.returncode == 1 and "Python 3.11" in end.stderr and "BOARD_PYTHON" in end.stderr
    assert not (home / ".cache").exists()
