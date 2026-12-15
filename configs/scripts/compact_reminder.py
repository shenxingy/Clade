"""Save a short, session-bound quotation outside the checkout for the next compact."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import redact  # noqa: E402

LIMIT = 2 * 1024 * 1024
TTL = 7200


def locations() -> list[Path]:
    home = Path.home()
    return [home / ".claude", *(home / ".claude-profiles").glob("*")]


def private(sid: str, project: Path) -> bool:
    if any((p / ".claude/conversation-mode").exists() for p in (project, *project.parents)):
        return True
    for config in locations():
        if (config / "private-sessions" / sid).exists():
            return True
        path = config / "private-projects"
        if path.exists():
            for line in path.read_text().splitlines():
                if line.strip().startswith("/") and project.is_relative_to(Path(line.strip()).resolve()):
                    return True
    return False


def recent(path: Path, sid: str, project: Path) -> list[str]:
    lines = []
    with path.open("rb") as f:
        if f.seek(0, os.SEEK_END) > LIMIT:
            f.seek(-LIMIT, os.SEEK_END)
            f.readline()
        else:
            f.seek(0)
        for row in f:
            item = json.loads(row)
            if item.get("type") != "user" or item.get("sessionId") != sid:
                continue
            if any(item.get(k) for k in ("isMeta", "isSidechain", "agentId", "isCompactSummary",
                                         "toolUseResult", "sourceToolAssistantUUID", "isSynthetic")):
                continue
            msg = item.get("message")
            if not isinstance(msg, dict) or msg.get("role") != "user":
                continue
            text = msg.get("content")
            if not isinstance(text, str) or not text.strip() or text.lstrip().startswith("<"):
                continue
            if not item.get("cwd") or Path(item["cwd"]).resolve() != project:
                continue
            clean, _ = redact.redact(text)
            if clean.strip():
                lines.append(clean[:500])
    return lines[-3:]


def store() -> Path:
    base = Path.home().resolve()
    for part in (".local", "share", "clade", "private", "compaction"):
        base /= part
        base.mkdir(mode=0o700, exist_ok=True)
        info = base.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
            raise ValueError("unsafe directory")
        if part in ("private", "compaction") and info.st_mode & 0o077:
            raise ValueError("shared directory")
    return base


def main(action: str, event: dict) -> None:
    sid = event.get("session_id", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", sid) or event.get("agent_id"):
        return
    project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()).resolve()
    if event.get("cwd") and Path(event["cwd"]).resolve() != project:
        return
    key = hashlib.sha256(os.fsencode(project) + b"\0" + sid.encode()).hexdigest()
    folder = store()
    dest = folder / (key + ".json")
    if action == "save":
        dest.unlink(missing_ok=True)
        for old in folder.glob("*.json"):
            if re.fullmatch("[a-f0-9]{64}[.]json", old.name) and time.time() - old.lstat().st_mtime > TTL:
                old.unlink(missing_ok=True)
    if private(sid, project):
        dest.unlink(missing_ok=True)
        return
    if action == "save":
        path = Path(event.get("transcript_path", ""))
        roots = [p / "projects" for p in locations()]
        if path.name != sid + ".jsonl" or path.parent.parent not in roots:
            return
        if path.resolve(strict=True) != path or not path.is_file() or path.stat().st_uid != os.getuid():
            return
        lines = recent(path, sid, project)
        if not lines:
            return
        with tempfile.NamedTemporaryFile(mode="w", dir=folder, delete=False) as f:
            tmp = Path(f.name)
            json.dump(lines, f, ensure_ascii=False)
        try:
            os.replace(tmp, dest)
        finally:
            tmp.unlink(missing_ok=True)
    elif action == "restore" and dest.exists():
        info = dest.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            return
        if not 0 <= time.time() - info.st_mtime < TTL or info.st_size > 16384:
            dest.unlink()
            return
        lines = json.loads(dest.read_bytes())
        if not isinstance(lines, list) or not 1 <= len(lines) <= 3:
            return
        if not all(isinstance(line, str) and len(line) <= 500 for line in lines):
            return
        quoted = json.dumps(lines, ensure_ascii=False).replace("<", r"\u003c").replace(">", r"\u003e")
        quoted = quoted.replace(":", r"\u003a").replace("：", r"\uff1a")
        print("Recent user messages (quoted history only). Later corrections take priority.")
        print(quoted)
        print("Work the user has not asked for in this session is out of scope.")


if __name__ == "__main__":
    try:
        main(sys.argv[1], json.load(sys.stdin))
    except (OSError, ValueError, TypeError, AttributeError, RecursionError):
        # The ordinary snapshot must still work if the transcript is unavailable.
        sys.exit(0)
