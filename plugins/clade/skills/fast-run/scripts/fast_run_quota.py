"""Advisory usage windows for unpinned fast-run work. No model calls or writes."""
from __future__ import annotations

import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
from typing import Any, TypeGuard


def _read(path: Path) -> dict[str, Any]:
    try:
        if path.is_file() and path.stat().st_size <= 2_000_000:
            data = json.loads(path.read_bytes())
            if isinstance(data, dict):
                return data
    except (OSError, ValueError, RecursionError):
        pass
    return {}


def _number(value: Any) -> TypeGuard[int | float]:
    return type(value) in (int, float) and abs(value) < 1e12 and math.isfinite(value)


def _window(used: Any, reset: Any, now: float) -> bool | None:
    if isinstance(reset, str):
        try:
            dt = datetime.datetime.fromisoformat(reset.replace("Z", "+00:00"))
            reset = dt.timestamp() if dt.tzinfo else None
        except (OverflowError, OSError, ValueError):
            return None
    if _number(used) and 0 <= used <= 100 and _number(reset) and reset > now:
        return bool(used >= 100)
    return None


def _claude(env: dict[str, str], home: Path, now: float) -> list[bool | None]:
    override = env.get("CLAUDE_CONFIG_DIR")
    profile = Path(override).expanduser() if override else home / ".claude"
    data = _read(profile / "usage-watch-cache.json")
    at = data.get("_at")
    if not _number(at) or not 0 <= now - at <= 300:
        return []
    # Same login fingerprint as claude-usage-watch.py, without refreshing,
    # deleting a stale cache or opening a credential file.
    for path in (profile / ".config.json", (profile if override else home) / ".claude.json"):
        acct = _read(path).get("oauthAccount")
        if not isinstance(acct, dict):
            continue
        uid, org = acct.get("accountUuid"), acct.get("organizationUuid")
        if isinstance(uid, str) and uid:
            key = uid + "\0" + (org if isinstance(org, str) else "")
            if hashlib.sha256(key.encode()).hexdigest()[:16] != data.get("_account"):
                return []
            return [_window(w.get("utilization"), w.get("resets_at"), now)
                    for w in (data.get("five_hour"), data.get("seven_day")) if isinstance(w, dict)]
    return []


def _codex_rows(env: dict[str, str]) -> list[Any]:
    # The source / installed scripts and the plugin have different parents.
    here = Path(__file__).resolve().parent
    root = here.parent.parent if here.parent.name == "fast-run" else here.parent / "skills"
    reader = root / "codex-usage/scripts/codex_usage.py"
    if os.name != "posix" or not reader.is_file():
        return []
    # Bound the app-server and its reader together, including partial lines.
    with subprocess.Popen([sys.executable, "-I", str(reader), "show", "--json"], env=env,
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, start_new_session=True) as proc:
        try:
            output, _ = proc.communicate(timeout=3)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            return []
        rows = json.loads(output) if proc.returncode == 0 else []
        return rows if isinstance(rows, list) else []


class Usage:
    def __init__(self) -> None:
        self.at: float | None = None
        self.rows: list[Any] = []

    def windows(self, runtime: str, env: dict[str, str], now: float) -> list[bool | None]:
        home = Path(env["HOME"]) if env.get("HOME") else Path.home()
        if runtime == "claude":
            return _claude(env, home, now)
        if runtime == "kimi":
            path = Path(env.get("KIMI_CODE_HOME") or home / ".kimi-code").expanduser()
            d = _read(path / ".clade-usage-cache.json")
            at, rows = d.get("fetched_at"), d.get("rows")
            if not (_number(at) and 0 <= now - at <= 300 and isinstance(rows, list)) or "error" in d:
                return []
            rows = [r for r in rows if isinstance(r, dict) and r.get("id") in ("limit5h", "limit7d", "monthTotal")]
        elif runtime == "codex":
            if self.at is None or not 0 <= now - self.at < 60:
                self.at, self.rows = now, []
                self.rows = _codex_rows(env)
            rows = [r for r in self.rows if isinstance(r, dict) and r.get("limit_id") == "codex"]
        else:
            return []
        return [_window(r.get("used_percent"), r.get("resets_at"), now) for r in rows]

    def prefer(self, names: list[str], env: dict[str, str], now: float) -> list[str]:
        """Remove exhausted choices only when an alternative has measured headroom."""
        if len(names) < 2:
            return names
        exhausted = set()
        available = False
        for name in names:
            try:
                windows = self.windows(name, env, now)
            except (ValueError, OSError, RecursionError, RuntimeError):
                continue
            if True in windows:
                exhausted.add(name)
            elif False in windows:
                available = True
        return [n for n in names if n not in exhausted] if available else names
