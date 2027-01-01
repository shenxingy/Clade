"""The way in without a proxy: one person, on this machine.

The board makes a random key at its first start and keeps it in the data folder,
for its own account only. Every request for data has to bring the key, so another
account of the machine, or a page of another site, gets nothing.

`board open` prints an address. It holds no key: only a code that is good once and
for ten minutes. The page takes the code out of the address, hands it in for the
key and keeps the key in the browser. A browser may remember an address for ever,
and a code that is used up opens nothing.

What this does not keep out:

* A program that runs under the same account can read the key, as it can read
  everything else of that account.
* A port belongs to whoever takes it first. While the board is stopped, another
  account of the machine can listen at its address, and a browser that knows the
  board hands that page the key it keeps; a proxy hands it its proof in the same
  way. `board open` asks for a sign of its own board first (`is_ours`) and makes no
  code for anybody else, but a browser and a proxy do not ask. Where other people
  have accounts, keep the board running. When in doubt a new key alone is not
  enough, for the page that stood there can leave a script in the browser: take
  another port with it.
"""
from __future__ import annotations

import contextlib
import hashlib
import hmac
import json
import os
import re
import secrets
import socket
import stat
import time
from pathlib import Path

from .config import Config, SettingsError

CODE_LIFE = 600  # seconds
ANSWER_IN, ANSWER_SIZE = 5, 4096  # seconds and bytes for the sign of the board that runs
CODE = re.compile(r"[A-Za-z0-9_-]{43}")


def key(cfg: Config) -> str:
    """The key of this board; the first call makes it. Two calls at once get the same one."""
    path = cfg.data_dir / "key"
    if not os.path.lexists(path):
        cfg.data_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        new = cfg.data_dir / f".key.{secrets.token_hex(8)}"
        with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(secrets.token_urlsafe(32) + "\n")
            f.flush()
            os.fsync(f.fileno())
        try:
            os.link(new, path)  # whole or not at all, and never in the place of one that is there
        except FileExistsError:
            pass
        finally:
            new.unlink()
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise SettingsError(f"{path} must be a file of yours that nobody else can read (chmod 600)")
    found = path.read_text().strip()
    if not CODE.fullmatch(found):
        raise SettingsError(f"{path} holds no key of the board; move it away and the next start makes a new one")
    return found


def _place(cfg: Config, code: str) -> Path:
    return cfg.data_dir / "codes" / hashlib.sha256(code.encode()).hexdigest()


def new_code(cfg: Config) -> str:
    """A code that opens the board once. On the disk stands only its fingerprint."""
    code = secrets.token_urlsafe(32)
    place = _place(cfg, code)
    place.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    for old in place.parent.iterdir():
        with contextlib.suppress(FileNotFoundError):  # used in this moment
            if time.time() - old.stat().st_mtime > CODE_LIFE:
                old.unlink()
    os.close(os.open(place, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
    return code


def use_code(cfg: Config, code: object) -> bool:
    """True once for each code, for as long as it is good. Of two who bring the same one, one gets in."""
    if not isinstance(code, str) or not CODE.fullmatch(code):
        return False
    place = _place(cfg, code)
    try:
        made = place.stat().st_mtime
        place.unlink()
    except OSError:
        return False
    return 0 <= time.time() - made <= CODE_LIFE


def sign(secret: str, origin: str, question: str) -> str:
    """The answer to a question that only a holder of the key can give. It tells nothing of the key, and it is good for this
    address on this machine alone: one fetched from a board at another port, or on a machine with the same folder, is wrong."""
    return hmac.new(secret.encode(), f"whose board\n{socket.gethostname()}\n{origin}\n{question}".encode(), hashlib.sha256).hexdigest()


def is_ours(cfg: Config) -> bool | None:
    """Is it this board that answers at its address? None when nothing does. What listens there learns only a random
    question, and has five seconds and four kilobytes for everything it says."""
    question, right, until = secrets.token_urlsafe(32), key(cfg), time.monotonic() + ANSWER_IN
    try:
        line = socket.create_connection(("127.0.0.1", cfg.port), timeout=ANSWER_IN)
    except OSError:
        return None
    try:
        with line:
            line.sendall(f"GET /api/whose?question={question} HTTP/1.0\r\nHost: 127.0.0.1:{cfg.port}\r\n\r\n".encode())
            said = b""
            while len(said) < ANSWER_SIZE and (left := until - time.monotonic()) > 0:
                line.settimeout(left)
                more = line.recv(ANSWER_SIZE)
                if not more:
                    break
                said += more
            else:
                return False
        head, _, body = said.partition(b"\r\n\r\n")
        given = json.loads(body)["sign"] if head.split(b" ")[1:2] == [b"200"] else ""
        return isinstance(given, str) and hmac.compare_digest(given.encode(), sign(right, cfg.origin, question).encode())
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return False


def has_key(given: list[str], right: str) -> bool:
    return len(given) == 1 and hmac.compare_digest(given[0].encode(), right.encode())
