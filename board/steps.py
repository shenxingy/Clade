"""Read only explicit steps from the local task inbox. Never return message text."""
from __future__ import annotations

from datetime import datetime
from functools import lru_cache
import json
import os
from pathlib import Path
import stat

STEPS = ("editing", "checking", "on_dev", "live")
INBOX = Path(".local/state/clade/orchestration/messages.jsonl")


def reports() -> dict:
    """A missing, invalid or unreadable file must never take the board down."""
    try:
        path = Path.home() / INBOX
        parent = path.parent.lstat()
        if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.getuid() or parent.st_mode & 0o077:
            return {}
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode):
            return {}
        return _read(path, info.st_dev, info.st_ino, info.st_size, info.st_ctime_ns)
    except (OSError, ValueError, TypeError, OverflowError, RecursionError):
        return {}


@lru_cache(maxsize=1)
def _read(path: Path, device: int, inode: int, size: int, changed: int) -> dict:
    # Cache only the projection, and only while the same file is unchanged.
    directory = os.open(Path.home(), os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in INBOX.parent.parts:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory)
            os.close(directory)
            directory = child
        parent = os.fstat(directory)
        if parent.st_uid != os.getuid() or parent.st_mode & 0o077:
            return {}
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    finally:
        os.close(directory)
    latest = {}
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1
                or stat.S_IMODE(info.st_mode) != 0o600
                or (info.st_dev, info.st_ino, info.st_size, info.st_ctime_ns) != (device, inode, size, changed)):
            return {}
        for line in iter(lambda: stream.readline(65537), b""):
            if len(line) > 65536 or not line.endswith(b"\n"):
                return {}
            row = json.loads(line)
            if not isinstance(row, dict):
                return {}
            if (row.get("type") != "agent_message" or row.get("kind_source") != "declared"
                    or row.get("project") != "board" or not row.get("message_id")
                    or row.get("kind") not in ("order", "question", "answer", "refusal", "result", "correction")):
                continue
            task, sender = row.get("task"), row.get("from")
            if not isinstance(task, str) or not task.startswith("note-") or not isinstance(sender, str):
                continue
            step = row.get("step")
            if row.get("private") is not False or step not in STEPS:
                latest.pop((task, sender), None)
                continue
            at = datetime.fromisoformat(row.get("timestamp"))
            if at.tzinfo is None:
                return {}
            latest[task, sender] = (at.timestamp(), step)
    return latest
