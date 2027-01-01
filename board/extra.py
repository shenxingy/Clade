"""A second package beside this one: what it adds to the board, and nothing else reaches in.

BOARD_EXTRA names the package. Without it the board works by itself. With it every
name below must be there: a package that can not be loaded, or lacks one name, stops
the program. Going on without it would leave out a check that somebody relies on.
"""
from __future__ import annotations

from argparse import _SubParsersAction
from types import ModuleType, SimpleNamespace
from typing import Any, Callable

from .config import EXTRA, SettingsError, beside, from_file


# ─── What each name does, and what holds when there is no such package ──


def new_card(card: dict) -> None:
    """Look at a new card before the write, and raise `Refused`. What takes time belongs here: nobody waits behind it."""


def check_card(card: dict, snapshot: Callable[[str], Any]) -> dict:
    """The new card as the page is to show it, or `Refused`. Runs inside the write.

    `snapshot(name)` is the body of a stored reading, or None.
    """
    return card


def before_page(snapshots: dict[str, dict], cards: list[dict]) -> None:
    """Change the readings before the page gets them, for example set them against the questions of now."""


def add_commands(sub: _SubParsersAction) -> None:
    """Add commands. Each sets the default `run`, a function of (args, cfg) that returns the exit code."""


def after_answer(store: Any, card: str, answer: int) -> str | None:
    """A sentence for the lane that has just taken or finished this answer."""


def after_question(store: Any, text: str) -> list[str]:
    """Sentences for the lane that has just asked this under a note. The question is saved already."""
    return []


def add_routes(app: Any, store: Any, cfg: Any) -> None:
    """Add addresses of its own. Who may read is checked before any of them; who may see more is theirs to check."""


CARD_FIELDS: tuple[str, ...] = ()  # fields of a card that only it knows; `new_card` checks their shape
SETTINGS: tuple[str, ...] = ()  # its own settings, BOARD_...: the settings file may hold them, and `config.setting` reads them
SNAPSHOTS: tuple[str, ...] = ()  # readings that every reader's page gets, besides `lanes` and `directions`
PAGE: tuple[str, ...] = ()  # .css and .js in its folder `static`, in the order the page loads them; `static/app.js` says what they may add, and the line a script must end with
LOG_WORDS: dict[str, str] = {}  # replaces words of `notify.WORDS`
READERS: tuple[str, ...] = ("lanes",)  # modules in the package's folder `readers`, each with read(store, cfg); without a package the board's own
HELP = ""  # more lines for `board --help`

NAMES = ("new_card", "check_card", "before_page", "add_commands", "after_answer", "after_question", "add_routes",
         "CARD_FIELDS", "SETTINGS", "SNAPSHOTS", "PAGE", "LOG_WORDS", "READERS", "HELP")
_NONE = SimpleNamespace(**{name: globals()[name] for name in NAMES}, __name__="")


def load() -> ModuleType | SimpleNamespace:
    """The package that the settings name, or the empty one."""
    found = beside(from_file())
    if found is None:
        return _NONE
    missing = [name for name in NAMES if not hasattr(found, name)]
    if missing:
        raise SettingsError(f"{EXTRA}={found.__name__} lacks {', '.join(missing)}")
    return found
