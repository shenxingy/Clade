"""Readers: each looks at one source and returns what the page shows.

A reader raises when it could not read. The last good reading then stays on the
page with its own time, and the page says that the newer try failed.

What went wrong is stored and printed as a kind and a place in our code, never
as the error's own text: a failed command's text can hold a key.
"""
from __future__ import annotations

import importlib
import sys
import time
import traceback
from pathlib import Path

from .. import extra
from ..config import Config, SettingsError
from ..store import Store


WAIT = 6 * 3600  # so long a reading may be old before a wait counts as a failure


class Waits(Exception):
    """The source can not be read now, and nobody can do anything but wait."""


def place_of(e: BaseException) -> str:
    """'RuntimeError at releases.py:68': enough to find it, and nothing of its text."""
    here = [Path(__file__).resolve().parents[1]]
    if beside := getattr(extra.load(), "__file__", None):
        here.append(Path(beside).resolve().parent)
    ours = [f for f in traceback.extract_tb(e.__traceback__) if any(h in Path(f.filename).resolve().parents for h in here)]
    return type(e).__name__ + (f" at {Path(ours[-1].filename).name}:{ours[-1].lineno}" if ours else "")


def collect(store: Store, cfg: Config, names: list[str], quiet: bool = False) -> int:
    """Read each source by itself: one that fails does not stop the next."""
    bad = 0
    for name in names:
        try:
            body = importlib.import_module(f"{extra.load().__name__ or 'board'}.readers.{name}").read(store, cfg)
            store.put_snapshot(name, body)
            if not quiet:
                print(f"{name}: read")
        except Exception as e:  # noqa: BLE001 (any failure is shown on the page, and the exit code says so)
            store.fail_snapshot(name, place_of(e))
            if isinstance(e, Waits) and time.time() - store.snapshots()[name]["at"] < WAIT:
                print(f"{name}: WAITS, the AI account has no room ({place_of(e)})", file=sys.stderr)
                continue
            print(f"{name}: FAILED, {e if isinstance(e, SettingsError) else place_of(e)}", file=sys.stderr)  # those words are ours
            bad = 1
    return bad
