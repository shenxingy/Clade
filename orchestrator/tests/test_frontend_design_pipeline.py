"""Cross-platform interface-pipeline distribution and detector tests."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[2]
CANONICAL = REPO_ROOT / "configs" / "skills" / "frontend-design"
PLUGIN = REPO_ROOT / "plugins" / "clade" / "skills" / "frontend-design"
MCP = REPO_ROOT / "mcp-package" / "skills" / "frontend-design"


def _load_detector():
    path = CANONICAL / "scripts" / "detect_interface_platform.py"
    spec = importlib.util.spec_from_file_location("interface_platform_detector", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_detector_prefers_desktop_shell_over_shared_web_runtime(tmp_path: Path) -> None:
    (tmp_path / "package.json").write_text(
        json.dumps({"dependencies": {"electron": "1", "react": "1"}}),
        encoding="utf-8",
    )
    (tmp_path / "index.html").write_text("<!doctype html>", encoding="utf-8")

    result = _load_detector().detect(tmp_path)

    assert result["schema"] == "clade.interface-platform/v1"
    assert result["primary"] == "electron"
    assert [item["platform"] for item in result["candidates"]][:2] == [
        "electron",
        "web",
    ]


def test_detector_finds_web_runtime_in_a_shallow_monorepo(tmp_path: Path) -> None:
    web = tmp_path / "apps" / "dashboard"
    web.mkdir(parents=True)
    (web / "package.json").write_text(
        json.dumps({"dependencies": {"react": "1"}}), encoding="utf-8"
    )
    (web / "vite.config.ts").write_text("export default {}", encoding="utf-8")

    result = _load_detector().detect(tmp_path)

    assert result["primary"] == "web"
    assert any(
        "apps/dashboard/package.json" in signal
        for signal in result["candidates"][0]["signals"]
    )


@pytest.mark.parametrize(
    ("files", "expected"),
    [
        ({"Product.xcodeproj/project.pbxproj": ""}, "apple-native"),
        ({"app/src/main/AndroidManifest.xml": "<manifest />"}, "android-native"),
        ({"Product/App.xaml": "<Application />"}, "windows-native"),
        ({"pubspec.yaml": "flutter:\n  uses-material-design: true\n"}, "flutter"),
        ({"src-tauri/tauri.conf.json": "{}"}, "tauri"),
    ],
)
def test_detector_recognizes_platform_markers(
    tmp_path: Path, files: dict[str, str], expected: str
) -> None:
    for relative, content in files.items():
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    assert _load_detector().detect(tmp_path)["primary"] == expected


def test_pipeline_contract_and_resources_ship_to_every_distribution() -> None:
    prompt = (CANONICAL / "prompt.md").read_text(encoding="utf-8")
    for required in (
        "## Seven-phase pipeline",
        "## Scope lane",
        "Design Read",
        "references/design-direction-profiles.md",
        "HTML is allowed as a clearly labelled **visual hypothesis only**",
        "platform skeleton",
        "product brain",
        "brand expression",
        "## Required handoff",
    ):
        assert required in prompt

    # What this actually guards is that the copies match the canonical skill.
    # Naming every file instead made adding a reference a test failure — the
    # same doc-drift shape this repo keeps rediscovering, and it fired the day
    # brand-differentiation.md was added. So derive the set, and keep a floor
    # underneath it so an empty or gutted canonical directory still fails.
    expected_references = {
        path.name for path in (CANONICAL / "references").glob("*.md")
    }
    expected_scripts = {path.name for path in (CANONICAL / "scripts").glob("*.py")}

    required_references = {
        "platform-android.md",
        "platform-apple.md",
        "platform-cross-platform.md",
        "platform-presentation.md",
        "platform-web.md",
        "platform-windows.md",
        "ui-ux-benchmark.md",
        "design-direction-profiles.md",
        # The owner's standing design brief. It was hand-typed at this skill for
        # five months while the skill held none of it; losing the file again is
        # the failure worth pinning.
        "brand-differentiation.md",
    }
    assert required_references <= expected_references
    assert expected_scripts == {"detect_interface_platform.py"}

    # The Codex plugin also carries the render matrix, a declared resource
    # copied byte for byte from configs/scripts/ (regen-codex-plugin.py), since
    # a plugin cannot reach ~/.claude/scripts/.
    declared = {"render-matrix.py"}
    for distributed in (CANONICAL, PLUGIN, MCP):
        assert {
            path.name for path in (distributed / "references").glob("*.md")
        } == expected_references
        assert {
            path.name for path in (distributed / "scripts").glob("*.py")
        } == expected_scripts | (declared if distributed == PLUGIN else set())
    render_matrix = REPO_ROOT / "configs" / "scripts" / "render-matrix.py"
    assert (PLUGIN / "scripts" / "render-matrix.py").read_bytes() == render_matrix.read_bytes()

    plugin_skill = (PLUGIN / "SKILL.md").read_text(encoding="utf-8")
    for trigger in (
        "responsive/mobile web",
        "iOS/iPadOS/macOS",
        "Android",
        "Windows",
        "Electron/Tauri",
        "优化网页/界面/UI",
    ):
        assert trigger in plugin_skill


def test_direction_profiles_are_named_tunable_and_versioned() -> None:
    profiles = (
        CANONICAL / "references" / "design-direction-profiles.md"
    ).read_text(encoding="utf-8")

    for required in (
        "clade.design-direction/v1",
        "composition",
        "motion",
        "density",
        "system-native",
        "product-quiet",
        "editorial-story",
        "soft-premium",
        "industrial",
        "playful",
        "kinetic-campaign",
        "civic-trust",
        "dense-operations",
        "taste:minimalist-ui",
        "taste:high-end-visual-design",
        "taste:industrial-brutalist-ui",
    ):
        assert required in profiles

    assert "safety, accessibility" in profiles
