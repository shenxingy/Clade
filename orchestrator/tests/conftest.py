"""Shared fixtures for orchestrator tests."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio

# Add orchestrator dir to path
sys.path.insert(0, str(Path(__file__).parent.parent))

# Mock worker modules before they get imported anywhere (prevents real Claude CLI calls
# from _score_task being scheduled during import_from_proposed tests).
# Pure functions (_extract_tldr_sections) are loaded from the real module so they
# can be tested directly in test_worker_modules.py.
#
# Six of those pure functions moved to repo_map.py when worker_tldr was split, so
# repo_map gets the same treatment: real bodies for the deterministic helpers,
# a stub for _generate_code_tldr (mocked for tree-walk speed, not to avoid an
# LLM call — it makes none). Dropping either mock silently changes what a large
# part of the suite exercises.
import importlib.util as _ilu

_rm_spec = _ilu.spec_from_file_location(
    "repo_map_real",
    Path(__file__).parent.parent / "repo_map.py",
)
_rm_real = _ilu.module_from_spec(_rm_spec)
_rm_spec.loader.exec_module(_rm_real)  # type: ignore[union-attr]

_mock_repo_map = MagicMock()
_mock_repo_map._generate_code_tldr = MagicMock(return_value="")
_mock_repo_map._extract_tldr_sections = _rm_real._extract_tldr_sections
_mock_repo_map._extract_entity_name = _rm_real._extract_entity_name
_mock_repo_map._prune_tldr_to_entities = _rm_real._prune_tldr_to_entities
_mock_repo_map._parse_fault_entity_names = _rm_real._parse_fault_entity_names
_mock_repo_map._keyword_filter_tldr = _rm_real._keyword_filter_tldr
_mock_repo_map._span_evict_tldr = _rm_real._span_evict_tldr
# worker_tldr._localize_tldr_for_task calls this one through the module, and
# test_pure_judge_flags drives that coroutine against the REAL worker_tldr — an
# auto-MagicMock here makes its centrality comparison raise TypeError.
_mock_repo_map._pagerank_centrality = _rm_real._pagerank_centrality
sys.modules.setdefault("repo_map", _mock_repo_map)

# worker_tldr keeps only the two coroutines that spend money.
_mock_worker_tldr = MagicMock()
_mock_worker_tldr._score_task = AsyncMock(return_value=None)
_mock_worker_tldr._localize_tldr_for_task = AsyncMock(return_value="")
sys.modules.setdefault("worker_tldr", _mock_worker_tldr)

_wr_spec = _ilu.spec_from_file_location(
    "worker_review_real",
    Path(__file__).parent.parent / "worker_review.py",
)
_wr_real = _ilu.module_from_spec(_wr_spec)
_wr_spec.loader.exec_module(_wr_real)  # type: ignore[union-attr]

_mock_worker_review = MagicMock()
_mock_worker_review._write_pr_review = AsyncMock(return_value="")
_mock_worker_review._write_progress_entry = AsyncMock(return_value="")
_mock_worker_review._format_oracle_rejection = _wr_real._format_oracle_rejection
sys.modules.setdefault("worker_review", _mock_worker_review)

_mock_worker = MagicMock()
_mock_worker.SwarmManager = MagicMock()
_mock_worker.WorkerPool = MagicMock()
sys.modules.setdefault("worker", _mock_worker)

from task_queue import TaskQueue  # noqa: E402 — must come after sys.modules patch


@pytest.fixture
def tmp_claude_dir(tmp_path: Path) -> Path:
    """Temporary .claude directory with SQLite DB."""
    d = tmp_path / ".claude"
    d.mkdir()
    return d


@pytest_asyncio.fixture
async def task_queue(tmp_claude_dir: Path) -> TaskQueue:
    """Initialized TaskQueue backed by a temporary SQLite DB."""
    tq = TaskQueue(tmp_claude_dir)
    await tq._ensure_db()
    return tq


# ─── Sharding the self-test mutation suite ───
# test_self_tests_can_fire.py runs every --self-test once per mutation, and by
# 2026-12-08 that was 930-1,110 s in one job on a loaded local-CI host, against
# a 900 s step timeout that killed five otherwise-green gates. ci.yml runs it as
# CAN_FIRE_SHARD=1/3, 2/3 and 3/3 in three jobs (no `strategy:` matrix, which
# ci-local.py cannot reproduce). Shard k keeps that file's collected items whose
# index is k-1 modulo n, so one script's mutations spread across every shard and
# the slow fast-run ones are not all in one. Items of other files are untouched.
# tests/test_can_fire_shards.py proves the shards are disjoint and cover the file.
CAN_FIRE_FILE = "test_self_tests_can_fire.py"


def pytest_collection_modifyitems(config, items):
    import os
    import re

    spec = os.environ.get("CAN_FIRE_SHARD", "")
    if not spec:
        return
    m = re.fullmatch(r"(\d+)/(\d+)", spec)
    if not m or not 1 <= int(m.group(1)) <= int(m.group(2)):
        raise pytest.UsageError(f"CAN_FIRE_SHARD must be k/n with 1 <= k <= n, not {spec!r}")
    k, n = int(m.group(1)), int(m.group(2))
    keep, drop, index = [], [], 0
    for item in items:
        if Path(str(item.fspath)).name != CAN_FIRE_FILE:
            keep.append(item)
            continue
        (keep if index % n == k - 1 else drop).append(item)
        index += 1
    if drop:
        config.hook.pytest_deselected(items=drop)
        items[:] = keep
