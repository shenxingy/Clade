"""Settings of the board: the environment first, then the settings file, then a default for one person on one machine.

The settings file is `board.env` in the folder that holds the package, so each
release brings its own, or the file that BOARD_SETTINGS names. Lines are
NAME=value; nothing is expanded but a leading ~ in a path. A file that is there
and can not be read, sets nothing, or has a line of another form or a name that is
no setting, stops the program: going on with the defaults could open another
database or let in other people. Without any setting the program works: one
person, this machine, an empty board, see door.py.
Nothing here is secret: the proxy proof is a file (0600) whose path is a setting.
"""
from __future__ import annotations

import importlib
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

HOME = Path.home()
BESIDE = Path(__file__).resolve().parents[1] / "board.env"
EXTRA = "BOARD_EXTRA"  # the package beside this one, see extra.py
# Every setting there is, besides those that this package names in its SETTINGS.
# BOARD_SETTINGS and BOARD_ROOT are none: only the environment may say those.
NAMES = frozenset("""
    BOARD_DATA BOARD_PORT BOARD_LOG BOARD_LANGUAGE BOARD_TIME_ZONE BOARD_PATROL BOARD_OWNER
    BOARD_PROXY_PROOF_FILE BOARD_ORIGIN BOARD_LOGIN_HEADER BOARD_READERS
""".split()) | {EXTRA}
_LINE = re.compile(r"(BOARD_[A-Z_]+)=(.*)")


class SettingsError(ValueError):
    """The settings file can not be used. Nobody may go on with the defaults instead."""


def from_file() -> dict[str, str]:
    """What the settings file says; empty only when there is none and nobody named one."""
    named = os.environ.get("BOARD_SETTINGS")
    path = Path(named).expanduser() if named else BESIDE
    if not named and not os.path.lexists(path):  # a link that leads nowhere is a file that can not be read
        return {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as e:
        raise SettingsError(f"the settings file {path} can not be read: {e}") from e
    out: dict[str, str] = {}
    at: dict[str, int] = {}
    for n, line in enumerate(lines, 1):
        if not line.strip() or line.startswith("#"):
            continue
        m = _LINE.fullmatch(line.rstrip())
        if not m or m[1] in out:
            raise SettingsError(f"{path} line {n} must be BOARD_NAME=value, each name once")
        out[m[1]], at[m[1]] = m[2], n
    if not out:
        raise SettingsError(f"the settings file {path} sets nothing")
    for name in out.keys() - known(out):
        raise SettingsError(f"{path} line {at[name]}: {name} is no setting")
    return out


def beside(said: dict[str, str]) -> ModuleType | None:
    """The package that the settings name. The file goes before the environment here, unlike everywhere else, so
    that a variable of one session can not switch the package off for the board it uses."""
    package = said.get(EXTRA) or os.environ.get(EXTRA, "")
    try:
        return importlib.import_module(package) if package else None
    except ImportError as e:
        raise SettingsError(f"{EXTRA}={package} can not be loaded: {e}") from e


def known(said: dict[str, str]) -> frozenset[str]:
    return NAMES | set(getattr(beside(said), "SETTINGS", ()))  # a package without that name is refused by extra.load()


def setting(name: str, default: str = "") -> str:
    """One setting. A name that is set to nothing in the environment stays nothing."""
    said = from_file()  # read also when the environment answers: a broken file never stays unnoticed
    if name not in known(said):
        raise SettingsError(f"{name} is not on the list of settings, so no file could set it")
    return os.environ.get(name, said.get(name, default))


def folder(name: str, default: Path) -> Path:
    return Path(setting(name) or default).expanduser()


def time_zone() -> ZoneInfo | None:
    """The zone of every time that the board writes or shows; None is that of the machine, and on the page that of the browser."""
    name = setting("BOARD_TIME_ZONE")
    try:
        return ZoneInfo(name) if name else None
    except (ZoneInfoNotFoundError, ValueError) as e:
        raise SettingsError(f"BOARD_TIME_ZONE={name} is no time zone of this machine; one looks like Europe/Paris") from e


def port() -> int:
    said = setting("BOARD_PORT", "8750")
    if not (said.isascii() and said.isdigit() and 1024 <= int(said) <= 65535):
        raise SettingsError(f"BOARD_PORT={said} is no port between 1024 and 65535")
    return int(said)


@dataclass(frozen=True)
class Config:
    """Where things are, who may read and who may answer."""

    data_dir: Path = field(default_factory=lambda: folder("BOARD_DATA", HOME / ".local/share/clade-board"))
    # The service listens on 127.0.0.1 alone; there is no setting for another address.
    port: int = field(default_factory=port)
    # One line for each thing the owner says. A file that the settings name has to be there; the board makes only its own.
    named_log: str = field(default_factory=lambda: setting("BOARD_LOG"))
    # Clade's list of all agent sessions of this machine.
    patrol: Path = field(default_factory=lambda: folder("BOARD_PATROL", HOME / ".claude/scripts/agent-patrol.py"))
    # Exactly one login may answer.
    owner: str = field(default_factory=lambda: setting("BOARD_OWNER", "owner"))
    # Behind a proxy: the proof it adds to every request it forwards, the address people use, the header in which the
    # proxy names the person, and who may read besides the owner. Without a proof file none of it counts, see door.py.
    proof_file: Path | None = field(default_factory=lambda: folder("BOARD_PROXY_PROOF_FILE", Path()) if setting("BOARD_PROXY_PROOF_FILE") else None)
    proxy_origin: str = field(default_factory=lambda: setting("BOARD_ORIGIN"))
    login_header: str = field(default_factory=lambda: setting("BOARD_LOGIN_HEADER", "X-Board-Login"))
    readers: frozenset[str] = field(default_factory=lambda: frozenset(setting("BOARD_READERS").split()))

    @property
    def db_path(self) -> Path:
        return self.data_dir / "board.db"

    @property
    def log_path(self) -> Path:
        return Path(self.named_log).expanduser() if self.named_log else self.data_dir / "events.log"

    @property
    def origin(self) -> str:
        return self.proxy_origin if self.proof_file else f"http://127.0.0.1:{self.port}"

    @property
    def people(self) -> frozenset[str]:
        """Who may read. The owner always, whatever the list says."""
        return self.readers | {self.owner}

    def proof(self) -> str:
        """The proxy proof, read on each start; empty when there is none, or when others can read it."""
        try:
            if self.proof_file is None or self.proof_file.stat().st_mode & 0o077:
                return ""
            return self.proof_file.read_text().strip()
        except OSError:
            return ""
