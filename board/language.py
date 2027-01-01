"""The words of the board, in the language that BOARD_LANGUAGE names.

text/<language>.json holds every text that the page shows and that the board writes
itself: words with {names} in them, or {"one", "other"} when a number changes the
words. The page gets the same table as /text.js. A package beside the board may
replace single texts of a language with a file of the same name in its own folder
`text`. Log lines, commands and errors for assistants are English and stand in the code.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

from .config import SettingsError, beside, from_file, setting

HERE = Path(__file__).parent / "text"


def languages() -> list[str]:
    return sorted(p.stem for p in HERE.glob("??.json"))


def table() -> dict[str, str | dict[str, str]]:
    """Every text of the language. Read once: another language or another settings file needs a new start."""
    return _table(*(os.environ.get(n) for n in ("BOARD_LANGUAGE", "BOARD_SETTINGS", "BOARD_EXTRA")))


@lru_cache(maxsize=8)
def _table(*_: str | None) -> dict[str, str | dict[str, str]]:
    language = setting("BOARD_LANGUAGE", "en")
    if language not in languages():
        raise SettingsError(f"BOARD_LANGUAGE={language}: there is no such text; there are {', '.join(languages())}")
    out = json.loads((HERE / f"{language}.json").read_text(encoding="utf-8"))
    package = getattr(beside(from_file()), "__file__", None)
    own = Path(package).parent / "text" / f"{language}.json" if package else None
    if own and own.exists():
        other = json.loads(own.read_text(encoding="utf-8"))
        if unknown := sorted(set(other) - set(out)):
            raise SettingsError(f"{own}: the board has no text {', '.join(unknown)}")
        out.update(other)
    return out


def say(key: str, **names: object) -> str:
    """One text with its names filled in. For texts that no number changes: those are the page's."""
    text = table()[key]
    assert isinstance(text, str), key
    return text.format(**names) if names else text


def example() -> dict:
    """The card that `board card example` prints."""
    return json.loads((HERE / f"card.{setting('BOARD_LANGUAGE', 'en')}.json").read_text(encoding="utf-8"))
