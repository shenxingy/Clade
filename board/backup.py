"""A copy of the database, opened and counted before it counts as a copy.

  board backup [--also DIR]    copy, check, keep the newest 60
  board backup --check FILE    open a copy and print what is in it

To go back to a copy: stop the service, move board.db* aside, copy the file to
board.db, start the service. README.md has the commands.
"""
from __future__ import annotations

import argparse
import re
import shutil
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path

from .config import Config, time_zone

KEEP = 60
COUNTED = ("cards", "events", "notes", "note_events")
NAME = re.compile(r"^board-\d{8}-\d{6}\.db$")


def counts(path: Path) -> dict[str, int]:
    """Prove that a file is a whole database, and say how much is in it."""
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError(f"{path}: damaged")
        there = {name for name, in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if not {"cards", "events"} <= there:
            raise ValueError(f"{path}: not a database of the board")
        return {t: db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in COUNTED if t in there}  # an old copy knows no notes
    finally:
        db.close()


def copy(source: Path, folder: Path, now: float | None = None) -> Path:
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    stamp = datetime.fromtimestamp(now or time.time(), time_zone()).strftime("%Y%m%d-%H%M%S")
    target = folder / f"board-{stamp}.db"
    part = folder / f".{target.name}.part"
    part.unlink(missing_ok=True)
    src = sqlite3.connect(f"file:{source}?mode=ro", uri=True, timeout=30)
    dst = sqlite3.connect(part)
    try:
        src.backup(dst)
        dst.execute("PRAGMA journal_mode=DELETE")
    finally:
        dst.close()
        src.close()
    counts(part)
    part.chmod(0o600)
    part.rename(target)
    return target


def thin(folder: Path) -> None:
    """Only files this program named are ever removed, and never the newest 60."""
    for old in sorted(p for p in folder.iterdir() if NAME.match(p.name))[:-KEEP]:
        old.unlink()


def options(p: argparse.ArgumentParser) -> None:
    p.add_argument("--also", type=Path, metavar="DIR", help="a second copy, best on another disk")
    p.add_argument("--check", type=Path, metavar="FILE", help="only open this copy and say what is in it")


def run(args: argparse.Namespace, cfg: Config) -> int:
    if args.check:
        print(args.check, counts(args.check))
        return 0
    folder = cfg.data_dir / "backups"
    made = copy(cfg.db_path, folder)
    thin(folder)
    print(made, counts(made))
    if args.also:  # another disk: a failure there is an error, after the first copy is safe
        args.also.mkdir(parents=True, exist_ok=True, mode=0o700)
        part = args.also / f".{made.name}.part"
        shutil.copyfile(made, part)
        part.chmod(0o600)
        if counts(part) != counts(made):
            raise ValueError("the second copy differs from the first")
        part.rename(args.also / made.name)
        thin(args.also)
        print(args.also / made.name)
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="board.backup")
    options(p)
    return run(p.parse_args(argv), Config())


if __name__ == "__main__":
    sys.exit(main())
