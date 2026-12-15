"""The self-test mutation shards: disjoint, together the whole file, and all of them in ci.yml.

conftest.py splits tests/test_self_tests_can_fire.py by CAN_FIRE_SHARD=k/n. A
shard rule that dropped or duplicated an item would still print green in every
job, so this collects the file whole and per shard and compares the ids; and
it reads ci.yml so a fourth shard added to the env but not to a job (or a job
removed) is a failure here, not a mutation that silently never runs.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
ORCH = TESTS.parent
CI_YML = ORCH.parent / ".github" / "workflows" / "ci.yml"
TARGET = "tests/test_self_tests_can_fire.py"


def _collect(shard: str | None) -> list[str]:
    env = {k: v for k, v in os.environ.items() if k != "CAN_FIRE_SHARD"}
    if shard is not None:
        env["CAN_FIRE_SHARD"] = shard
    proc = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", TARGET],
                          cwd=ORCH, env=env, capture_output=True, text=True, timeout=300)
    assert proc.returncode == 0, proc.stdout[-2000:] + proc.stderr[-2000:]
    return [line for line in proc.stdout.splitlines() if line.startswith(TARGET + "::")]


def _ci_shards() -> list[str]:
    return re.findall(r"CAN_FIRE_SHARD:\s*\"?(\d+/\d+)\"?", CI_YML.read_text(encoding="utf-8"))


def test_ci_runs_every_shard_once():
    shards = _ci_shards()
    assert shards, "ci.yml sets no CAN_FIRE_SHARD: the self-test mutation jobs are not sharded"
    n = {int(s.split("/")[1]) for s in shards}
    assert len(n) == 1, f"ci.yml mixes shard counts: {shards}"
    (n,) = n
    assert sorted(shards) == sorted(f"{k}/{n}" for k in range(1, n + 1)), shards


def test_shards_are_disjoint_and_cover_the_file():
    whole = _collect(None)
    assert len(whole) > 50, f"collected only {len(whole)} items from {TARGET}"
    n = int(_ci_shards()[0].split("/")[1])
    parts = [_collect(f"{k}/{n}") for k in range(1, n + 1)]
    seen = [i for p in parts for i in p]
    assert len(seen) == len(set(seen)), "an item runs in two shards"
    assert sorted(seen) == sorted(whole), "the shards do not add up to the whole file"
    assert all(p for p in parts), "a shard is empty"


@pytest.mark.parametrize("bad", ["0/3", "4/3", "x", "1-3"])
def test_a_malformed_shard_is_refused(bad):
    env = dict(os.environ, CAN_FIRE_SHARD=bad)
    proc = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", TARGET],
                          cwd=ORCH, env=env, capture_output=True, text=True, timeout=300)
    assert proc.returncode != 0 and "CAN_FIRE_SHARD" in proc.stdout + proc.stderr
