"""regen-skill-overrides.py: the built-in /ship must not shadow Clade's /ship.

Claude Code 2.1.334 refuses to load a user skill named `ship` while its own
built-in /ship (skill id `ship-local`) is on. The generated overrides file must
carry `"ship-local": "off"` exactly while Clade ships a `ship` skill, and the
generator must refuse a skill name no override can rescue (`steward`).
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "regen_skill_overrides", REPO / "configs" / "scripts" / "regen-skill-overrides.py")
regen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(regen)


def _skills(tmp_path: Path, *names: str) -> Path:
    for name in names:
        (tmp_path / name).mkdir()
        (tmp_path / name / "SKILL.md").write_text(f"---\nname: {name}\n---\n")
    return tmp_path


def test_committed_file_turns_off_the_builtin_ship():
    # The file install.sh merges, not the helper: this is what reaches settings.json.
    assert (REPO / "configs" / "skills" / "ship" / "SKILL.md").is_file()
    data = json.loads((REPO / "configs" / "settings-skill-overrides.json").read_text())
    assert data["skillOverrides"].get("ship-local") == "off"


def test_off_only_while_a_ship_skill_exists(tmp_path):
    without = json.loads(regen.render(_skills(tmp_path, "blog", "blog-write")))
    assert without["skillOverrides"] == {"blog-write": "name-only"}
    (tmp_path / "ship").mkdir()
    (tmp_path / "ship" / "SKILL.md").write_text("---\nname: ship\n---\n")
    with_ship = json.loads(regen.render(tmp_path))
    assert with_ship["skillOverrides"] == {"blog-write": "name-only", "ship-local": "off"}


def test_a_dir_without_skill_md_is_not_a_ship_skill(tmp_path):
    (tmp_path / "ship").mkdir()
    assert "ship-local" not in json.loads(regen.render(tmp_path))["skillOverrides"]


@pytest.mark.parametrize("name", ["steward", "ship-local"])
def test_unrescuable_builtin_name_is_refused(tmp_path, name):
    with pytest.raises(SystemExit, match=f"configs/skills/{name} cannot load"):
        regen.render(_skills(tmp_path, name))


def test_summary_counts_name_only_apart_from_offs():
    line = regen.summary(json.dumps({"skillOverrides": {"a-b": "name-only", "ship-local": "off"}}))
    assert line.startswith("1 name-only sub-skills, built-ins off: ship-local,")
