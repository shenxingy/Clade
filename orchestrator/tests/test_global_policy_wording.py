"""The global policy texts agree with each other and with the tools they name.

configs/CLAUDE.md, configs/AGENTS.md (canonical), configs/CODEX_AGENTS.md and
configs/KIMI_AGENTS.md each carry the "don't block" ladder in their own wording.
A rung changed in one copy and not the others is the sibling drift that
check-sibling-facts.py reports and nothing here used to fail on.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CONFIGS = ROOT / "configs"


# ─── The don't-block ladder ───────────────────────────────────────────────────


def _ladder(policy: str) -> str:
    text = (CONFIGS / policy).read_text(encoding="utf-8")
    if policy == "CLAUDE.md":
        start = text.index("**Don't block — climb the ladder**")
        return text[start:text.index("Never loop-retry", start)]
    match = re.search(r"^## Don't [Bb]lock$", text, re.MULTILINE)
    assert match, f"{policy}: no '## Don't block' section"
    rest = text[match.end():]
    end = re.search(r"^## ", rest, re.MULTILINE)
    return rest[: end.start() if end else len(rest)]


@pytest.mark.parametrize("policy", ["CLAUDE.md", "AGENTS.md", "CODEX_AGENTS.md", "KIMI_AGENTS.md"])
def test_every_ladder_treats_a_recurring_credential_blocker_as_a_mechanism_gap(policy: str) -> None:
    """A re-login parked as a blocker for the third time is a job running on a
    person's credentials. Every copy of the top rung says so, not only one."""
    ladder = " ".join(_ladder(policy).split()).lower()
    assert "mechanism gap" in ladder, f"{policy}: the ladder lost the recurring-credential clause"
    assert "service identity" in ladder, f"{policy}: the ladder no longer names the fix (a service identity)"


# ─── Merge, then test: test selection ────────────────────────────────────────


def _merge_then_test_section() -> str:
    text = (CONFIGS / "CLAUDE.md").read_text(encoding="utf-8")
    start = text.index("## Merge, then test")
    return " ".join(text[start:text.index("\n## ", start + 1)].split())


def test_template_selects_tests_from_the_diff_and_names_no_unconditional_full_gate() -> None:
    section = _merge_then_test_section()
    assert "Select tests from the diff" in section
    assert "a full run needs a stated reason" in section
    assert "run the full gate" not in section, (
        "the 'without a fresh green, run the full gate' rule was replaced by diff-based selection")


def test_the_narrowed_record_flag_the_template_names_is_one_land_pr_accepts() -> None:
    """The template sends a narrowed record through `land-pr.py --allow-narrowed`;
    a renamed or removed flag would leave the rule pointing at nothing."""
    section = _merge_then_test_section()
    named = set(re.findall(r"`land-pr\.py (--[a-z-]+)`", section))
    assert named, "the template no longer says how a narrowed record lands"
    land_pr = (CONFIGS / "scripts" / "land-pr.py").read_text(encoding="utf-8")
    accepted = set(re.findall(r'add_argument\(\s*"(--[a-z-]+)"', land_pr))
    assert named <= accepted, f"land-pr.py does not accept {sorted(named - accepted)}"
