"""The Claude Code sessions of this machine, from Clade's `agent-patrol.py`: names, states and since when.

What a session said last, what its job is called and what an error said stay where they are: any of it can hold a
key or a private word, and the page may have more readers than the sessions do. Codex is left out, because of its
sessions the list knows only when each was last seen.
"""
from __future__ import annotations

import json
import subprocess
import sys

from ..config import Config, SettingsError
from ..language import say
from ..store import Store

SCHEMA = "clade.patrol/v1"
# What the list calls it, and the part of the page it stands in. The sentence is `session_<state>` in text/.
STATES = {"working": "working", "silent": "working", "own-job": "idle", "free": "idle", "unknown": "idle", "asks": "asks",
          "blocked": "asks", "cut-off": "stuck", "ended": "stuck", "usage-limit": "resting", "finished": "finished"}


def _patrol(cfg: Config) -> str:
    if not cfg.patrol.is_file():
        raise SettingsError(f"no list of the sessions at {cfg.patrol}; it comes with Clade, and BOARD_PATROL names another place")
    return subprocess.run([sys.executable, str(cfg.patrol), "--json"], capture_output=True, text=True, timeout=90,
                          check=True, stdin=subprocess.DEVNULL).stdout


def read(store: Store, cfg: Config) -> dict:
    found = json.loads(_patrol(cfg))
    if found["schema"] != SCHEMA:
        raise ValueError("another schema")
    missed = any(x.startswith("Claude Code sessions of ") for x in found["not_measured"])
    # A session without a window that does nothing can stand in the list for months: nobody waits for it.
    rows = [r for r in found["sessions"] if r["runtime"] == "claude"
            and (r["state"] == "working" or not r["detail"].startswith("background session"))]
    if missed and not rows:
        raise ValueError("no session could be read")
    lanes = []
    for r in rows:
        state = r["state"] if r["state"] in STATES else "unknown"
        name = r["where"] or r["name"]
        lanes.append({"name": name, "state": STATES[state], "doing": say("session_" + state.replace("-", "_"), name=name), "named": True,
                      "since": r["since"]})
    return {"lanes": sorted(lanes, key=lambda x: x["name"]), "incomplete": missed}
