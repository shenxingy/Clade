"""docs/artifacts/ holds published pages frozen as of their date (docs/artifacts/README.md).

Two of them carry an artifact-review.md that records the SHA256 of the page it
judged; editing the page — say, retrofitting a lint rule written later — leaves
that review describing a file that no longer exists. These tests keep both
halves of the README true: a reviewed page still hashes to what its review
records, and every page directory is listed in the README's table.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

import pytest

ARTIFACTS = Path(__file__).resolve().parents[2] / "docs" / "artifacts"
# "`index.html`, SHA256 `<hex>`" or "`index.html`: SHA256 `<hex>`"; a review
# that records a revision more than once records the current one last.
_RECORDED = re.compile(r"`index\.html`[,:]? SHA256 `([0-9a-f]{64})`")


def recorded_hash(review: str) -> str | None:
    found = _RECORDED.findall(review)
    return found[-1] if found else None


def _reviewed_pages() -> list[Path]:
    return sorted(p.parent for p in ARTIFACTS.glob("*/artifact-review.md"))


def test_some_page_is_bound_by_a_review():
    # The parametrized test below is vacuous if the glob finds nothing.
    assert len(_reviewed_pages()) >= 2


@pytest.mark.parametrize("page", _reviewed_pages(), ids=lambda p: p.name)
def test_a_reviewed_page_still_hashes_to_what_its_review_records(page):
    want = recorded_hash((page / "artifact-review.md").read_text(encoding="utf-8"))
    assert want, f"{page.name}/artifact-review.md records no SHA256 for index.html"
    got = hashlib.sha256((page / "index.html").read_bytes()).hexdigest()
    assert got == want, (
        f"{page.name}/index.html changed after its review (recorded {want[:12]}, now {got[:12]}). "
        "These pages are frozen history (docs/artifacts/README.md): revert the edit, or publish "
        "a new page with its own review.")


def test_the_last_recorded_hash_is_the_current_one():
    review = ("- Artifact: `index.html`, SHA256 `" + "a" * 64 + "`.\n"
              "Current artifact revisions:\n- `index.html`: SHA256 `" + "b" * 64 + "`.\n")
    assert recorded_hash(review) == "b" * 64
    assert recorded_hash("no hash here") is None


def test_every_page_directory_is_listed_in_the_readme():
    readme = (ARTIFACTS / "README.md").read_text(encoding="utf-8")
    pages = sorted(p.parent.name for p in ARTIFACTS.glob("*/index.html"))
    assert pages, "docs/artifacts/ holds no page"
    missing = [name for name in pages if f"(`{name}/`)" not in readme and f"[`{name}/`]" not in readme]
    assert not missing, f"docs/artifacts/README.md does not list {missing}: add a row for each frozen page"
