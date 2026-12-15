"""Check a frozen SQLite snapshot against an independently retained tip."""

from __future__ import annotations

import argparse
from contextlib import closing
from pathlib import Path
import sqlite3
import sys

from evidence_bundle import EvidenceValidationError, evidence_from_row, validate_evidence_chain


def verify_snapshot(snapshot: Path, attempt: str, expected_digest: str) -> int:
    """Verify the entire attempt and return the revision bound by the receipt."""

    path = snapshot.resolve(strict=True)
    if not path.is_file() or any(Path(f"{path}-{s}").exists() for s in ("wal", "journal")):
        raise EvidenceValidationError("expected a standalone SQLite backup")
    # Only use immutable mode on an offline backup. It neither creates shared
    # memory files nor attempts journal recovery on the source.
    with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro&immutable=1", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA trusted_schema=OFF")
        rows = db.execute(
            "SELECT * FROM evidence_bundles WHERE attempt_id = ? ORDER BY revision",
            (attempt,),
        )
        bundles = [evidence_from_row(row) for row in rows]
    validate_evidence_chain(bundles)
    if not bundles or bundles[-1].attempt_id != attempt or bundles[-1].digest != expected_digest:
        raise EvidenceValidationError("attempt does not match the independent receipt")
    return bundles[-1].revision


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="standalone, offline tasks.db backup")
    parser.add_argument("--attempt", required=True, help="attempt ID from the trusted receipt")
    parser.add_argument("--expected-digest", required=True, help="independent sha256:… tip")
    args = parser.parse_args()
    try:
        revision = verify_snapshot(args.snapshot, args.attempt, args.expected_digest)
    except (OSError, sqlite3.Error, ValueError, TypeError, IndexError, RecursionError, OverflowError):
        # Never echo untrusted payloads or paths in verification logs.
        print("Verification failed. Check the snapshot, attempt and independent receipt.", file=sys.stderr)
        return 1
    print(f"Verified through revision {revision} against the independent receipt.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
