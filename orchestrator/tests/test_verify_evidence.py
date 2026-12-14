"""Operator-held digests bind a complete, offline attempt history."""

from contextlib import closing
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest

from task_queue import TaskQueue


VERIFIER = Path(__file__).resolve().parents[1] / "verify_evidence.py"


def check(snapshot, expected, attempt="trial"):
    return subprocess.run(
        [sys.executable, str(VERIFIER), str(snapshot), "--attempt", attempt,
         "--expected-digest", expected],
        capture_output=True, text=True, timeout=10,
    )


def snapshot_of(queue, path):
    with closing(sqlite3.connect(queue._db_path)) as source, closing(sqlite3.connect(path)) as target:
        source.backup(target)


async def test_pinned_snapshot_distinguishes_two_consistent_histories(task_queue, tmp_path):
    task = await task_queue.add("Retain an independent receipt")
    initial = await task_queue.create_evidence_attempt(task["id"], attempt_id="trial", recorded_at=1.0)
    other_dir = tmp_path / "separate"
    other_dir.mkdir()
    snapshot_of(task_queue, other_dir / "tasks.db")
    other = TaskQueue(other_dir)
    for queue, label in [(task_queue, "original"), (other, "replacement")]:
        await queue.append_evidence_bundle(
            "trial", lifecycle_state="running", recorded_at=2.0, evidence={"marker": label},
        )
    original = await task_queue.get_evidence_history("trial")
    replacement = await other.get_evidence_history("trial")
    assert original[0] == replacement[0] == initial
    assert original[-1]["digest"] != replacement[-1]["digest"]
    receipt = original[-1]["digest"]
    path = tmp_path / "backup?#1.db"
    snapshot_of(task_queue, path)
    before = path.read_bytes()
    files = set(tmp_path.iterdir())
    result = check(path, receipt)
    assert result.returncode == 0 and "revision 2" in result.stdout
    assert check(path, initial["digest"]).returncode == 1
    assert check(path, receipt, attempt="missing").returncode == 1
    assert path.read_bytes() == before and set(tmp_path.iterdir()) == files
    assert check(path, "").returncode == 1
    for sidecar in ("wal", "journal"):
        marker = Path(f"{path}-{sidecar}")
        marker.touch()
        assert check(path, receipt).returncode == 1
        marker.unlink()
    alternate = tmp_path / "alternate.db"
    snapshot_of(other, alternate)
    assert check(alternate, replacement[-1]["digest"]).returncode == 0
    result = check(alternate, receipt)
    assert result.returncode == 1
    assert "replacement" not in result.stdout + result.stderr
    assert "original" not in result.stdout + result.stderr


async def test_history_is_checked_even_with_matching_tip(task_queue, tmp_path):
    task = await task_queue.add("Check missing predecessor")
    await task_queue.create_evidence_attempt(task["id"], attempt_id="trial")
    tip = await task_queue.append_evidence_bundle("trial", lifecycle_state="running")
    snapshot = tmp_path / "incomplete.db"
    with closing(sqlite3.connect(task_queue._db_path)) as db:
        db.execute("ATTACH DATABASE ? AS snapshot", (str(snapshot),))
        db.execute("CREATE TABLE snapshot.evidence_bundles AS SELECT * FROM main.evidence_bundles WHERE revision > 1")
    assert check(snapshot, tip["digest"]).returncode == 1


@pytest.mark.parametrize("kind", ["missing", "invalid"])
def test_does_not_create_or_repair_a_snapshot(tmp_path, kind):
    snapshot = tmp_path / "fixture.db"
    if kind != "missing":
        snapshot.write_bytes(b"private unreadable data")
    before = {p: p.read_bytes() for p in tmp_path.iterdir()}
    result = check(snapshot, "sha256:" + "0" * 64)
    assert result.returncode == 1 and "private" not in result.stderr
    assert before == {p: p.read_bytes() for p in tmp_path.iterdir()}
