"""Codex-native plugin distribution and hook compatibility tests."""

from __future__ import annotations

import ast
import importlib.util
import json
import re
import subprocess
import shutil
import sys
from pathlib import Path

import yaml


REPO_ROOT = Path(__file__).resolve().parents[2]
PLUGIN_ROOT = REPO_ROOT / "plugins" / "clade"
GENERATOR = REPO_ROOT / "configs" / "scripts" / "regen-codex-plugin.py"


_PLUGIN_PYCACHE = PLUGIN_ROOT / "hooks" / "__pycache__"


def _load_module(name: str, path: Path):
    # Start from a known state so the assertion after the load means something.
    shutil.rmtree(_PLUGIN_PYCACHE, ignore_errors=True)
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


def test_codex_plugin_manifest_and_marketplace_are_wired() -> None:
    manifest = json.loads((PLUGIN_ROOT / ".codex-plugin" / "plugin.json").read_text())
    marketplace = json.loads(
        (REPO_ROOT / ".agents" / "plugins" / "marketplace.json").read_text()
    )
    assert manifest["name"] == "clade"
    assert re.fullmatch(
        r"0\.3\.1(?:\+codex\.[0-9A-Za-z.-]+)?",
        manifest["version"],
    )
    assert manifest["skills"] == "./skills/"
    assert manifest["interface"]["category"] == "Developer Tools"
    entry = next(plugin for plugin in marketplace["plugins"] if plugin["name"] == "clade")
    assert entry["source"]["path"] == "./plugins/clade"
    assert entry["policy"]["installation"] == "AVAILABLE"


def test_codex_plugin_skills_are_generated_and_provider_native() -> None:
    result = subprocess.run(
        [sys.executable, "configs/scripts/regen-codex-plugin.py", "--check"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    skills = list((PLUGIN_ROOT / "skills").glob("*/SKILL.md"))
    assert len(skills) == 32
    assert "tasks" in {path.parent.name for path in skills}
    assert "compute" in {path.parent.name for path in skills}
    assert "web-search" in {path.parent.name for path in skills}
    assert "green" in {path.parent.name for path in skills}
    assert "linear" in {path.parent.name for path in skills}
    assert "fast-run" in {path.parent.name for path in skills}
    merged = "\n".join(path.read_text(encoding="utf-8") for path in skills).lower()
    for forbidden in ("claude -p", "--dangerously-skip-permissions", "~/.claude/", ".claude/"):
        assert forbidden not in merged
    assert "agents.md (or claude.md" not in merged
    assert "&& claude" not in merged
    lifecycle = {"commit", "create-pr", "delivery", "merge-pr", "review-pr", "worktree"}
    assert lifecycle <= {path.parent.name for path in skills}
    for name in lifecycle:
        text = (PLUGIN_ROOT / "skills" / name / "SKILL.md").read_text()
        assert "core contract: `clade.delivery/v1`" in text
        assert "surface adapter: `codex/v1`" in text
        assert f"explicit invocation: `$clade:{name}`" in text
    assert "`$clade:delivery`" in (
        PLUGIN_ROOT / "skills" / "commit" / "SKILL.md"
    ).read_text()

    assert "core contract: `clade.execution/v1`" in (
        PLUGIN_ROOT / "skills" / "provider" / "SKILL.md"
    ).read_text()
    assert "core contract: `clade.status/v1`" in (
        PLUGIN_ROOT / "skills" / "status" / "SKILL.md"
    ).read_text()
    assert "missing progress or quota data as `0`" in (
        PLUGIN_ROOT / "skills" / "status" / "SKILL.md"
    ).read_text()


# ─── What Codex hands the model: frontmatter text and runtime names ───
#
# These read the GENERATED tree, which is what Codex loads, and parse its
# frontmatter with a YAML loader, which is how Codex reads it. Two defects
# shipped there: `next` reached the model as `\"What should I work on next?\"`
# (the source's YAML escapes were never decoded, then escaped again), and the
# blanket "Claude Code" -> "Codex" rewrite turned runtime lists and tables into
# duplicates ("independent Codex, Codex, Kimi and human sessions"; two
# `| Codex |` rows in linear, the first carrying `claude mcp add`).

_REPEATED_RUNTIME = re.compile(r"\bCodex(?:,| and| or)\s+Codex\b")
_RUNTIME_ROW_LABELS = frozenset({"Codex", "Claude Code", "Kimi Code"})


def _generator():
    return _load_module("clade_regen_codex_plugin", GENERATOR)


def _frontmatter(text: str) -> dict:
    assert text.startswith("---\n"), text[:40]
    return yaml.safe_load(text[4 : text.index("\n---\n", 4)])


def test_generated_skills_never_name_one_runtime_twice() -> None:
    offenders: list[str] = []
    runtime_rows = 0
    skills = sorted((PLUGIN_ROOT / "skills").glob("*/SKILL.md"))
    assert skills
    for path in skills:
        lines = path.read_text(encoding="utf-8").splitlines()
        table_labels: set[str] = set()
        for number, line in enumerate(lines, 1):
            if _REPEATED_RUNTIME.search(line):
                offenders.append(f"{path.parent.name}:{number}: {line.strip()}")
            if not line.startswith("|"):
                table_labels = set()
                continue
            label = line.split("|")[1].strip()
            if label not in _RUNTIME_ROW_LABELS:
                continue
            runtime_rows += 1
            if label in table_labels:
                offenders.append(f"{path.parent.name}:{number}: second `| {label} |` row")
            table_labels.add(label)
    assert offenders == [], "\n".join(offenders)
    # The table scan must have something to scan: linear's per-runtime setup
    # table has three rows. Without this an empty tree would pass.
    assert runtime_rows >= 3, runtime_rows


def test_generated_descriptions_parse_to_the_source_text() -> None:
    gen = _generator()
    names = gen._read_manifest()
    for name in names:
        source = _frontmatter(
            (REPO_ROOT / "configs" / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
        )
        generated = _frontmatter(
            (PLUGIN_ROOT / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
        )
        assert generated["name"] == name
        description = generated["description"]
        assert '\\"' not in description, f"{name}: {description}"
        assert description == gen._adapt_skill_text(name, source["description"]), name
    assert len(names) == 32
    next_description = _frontmatter(
        (PLUGIN_ROOT / "skills" / "next" / "SKILL.md").read_text(encoding="utf-8")
    )["description"]
    assert next_description.startswith('"What should I work on next?" — two modes.')


def test_runtime_names_are_rewritten_only_where_codex_is_not_already_named(
    tmp_path, monkeypatch
) -> None:
    """Drive the generator's real entry point on a probe skill."""
    gen = _generator()
    probe = tmp_path / "probe"
    probe.mkdir()
    (probe / "SKILL.md").write_text(
        "---\n"
        "name: probe\n"
        "description: across Claude Code, Codex and Kimi sessions\n"
        "---\n\n"
        "| Runtime | Setup |\n"
        "|---|---|\n"
        "| Claude Code | `claude mcp add x` |\n"
        "| Codex | `codex mcp add x` |\n\n"
        "Run it in Claude Code. A Claude session is fine.\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(gen, "SOURCE_ROOT", tmp_path)
    rendered = gen._render_skill("probe")
    # A list that already names Codex uses "Claude Code" for the other runtime.
    assert _frontmatter(rendered)["description"] == "across Claude Code, Codex and Kimi sessions"
    assert "| Claude Code | `claude mcp add x` |\n| Codex | `codex mcp add x` |" in rendered
    # Text that names only Claude Code is still rewritten.
    assert "Run it in Codex. A Codex session is fine." in rendered

    (probe / "SKILL.md").write_text(
        "---\nname: probe\n"
        'description: "\\"What next?\\" \'quoted\' — NOT the Claude Code built-in /x"\n'
        "---\n\nBody.\n",
        encoding="utf-8",
    )
    assert _frontmatter(gen._render_skill("probe"))["description"] == (
        "\"What next?\" 'quoted' — NOT the Codex built-in /x"
    )
    (probe / "SKILL.md").write_text(
        "---\nname: probe\ndescription: 'it''s \"here\"'\n---\n\nBody.\n",
        encoding="utf-8",
    )
    assert _frontmatter(gen._render_skill("probe"))["description"] == 'it\'s "here"'


def test_verify_description_names_no_codex_built_in_that_does_not_exist() -> None:
    # Codex has a /review built-in but no /verify (codex-rs tui/src/slash_command.rs,
    # rust-v0.157.1). The canonical text tells verify apart from Claude Code's
    # bundled /verify; rewritten, it pointed Codex at a command it does not have.
    description = _frontmatter(
        (PLUGIN_ROOT / "skills" / "verify" / "SKILL.md").read_text(encoding="utf-8")
    )["description"]
    assert "built-in /verify" not in description
    assert description.startswith("Verify project behavior anchors")
    assert 'walks the AGENTS.md "Features (Behavior Anchors)" list' in description


def test_generated_skills_route_nowhere_only_claude_code_can_reach() -> None:
    # review's description routed PR reviews to "the CC built-in": the
    # adapter rewrites "Claude Code" but not the abbreviation, so Codex was
    # sent to a command only Claude Code has.
    offenders = [
        f"{path.parent.name}:{number}: {line.strip()}"
        for path in sorted((PLUGIN_ROOT / "skills").glob("*/SKILL.md"))
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if re.search(r"\bCC\b", line)
    ]
    assert offenders == [], "\n".join(offenders)
    description = _frontmatter(
        (PLUGIN_ROOT / "skills" / "review" / "SKILL.md").read_text(encoding="utf-8")
    )["description"]
    assert "NOT the Codex built-in /review (single PR diff)" in description
    assert "route PR reviews to /review-pr or that built-in." in description


def test_retro_names_the_runtime_whose_tokens_it_counts() -> None:
    # outcome-scorecard.py --tokens reads Claude Code transcripts only. The
    # adapter rewrote the canonical "Claude Code tokens" to "Codex tokens",
    # which in the plugin claimed a figure the script never computes.
    script = (REPO_ROOT / "configs" / "scripts" / "outcome-scorecard.py").read_text(
        encoding="utf-8"
    )
    assert "``--tokens`` adds Claude Code\ntranscript usage" in script
    assert "Codex and Kimi\nusage is not counted" in script
    skill = " ".join(
        (PLUGIN_ROOT / "skills" / "retro" / "SKILL.md").read_text(encoding="utf-8").split()
    )
    assert "Codex tokens" not in skill
    assert (
        "with `--tokens` the host's Claude Code tokens per merged PR, per settled PR"
        " and per kept PR (Codex and Kimi usage is not counted)."
    ) in skill


def test_surface_overlays_ship_verbatim_and_every_listed_one_exists() -> None:
    # Decided 2026-12-08: the plugin keeps every overlay. delivery, provider
    # and status are native-core skills, so their SKILL.md is not adapted
    # either; delivery lists all four overlays by name, the controller takes
    # each as a --surface value, and claude-code.md describes Claude Code
    # correctly as written. Adapting it would retitle it "Codex surface
    # adapter"; dropping it would leave a listed path dangling.
    shipped = sorted((PLUGIN_ROOT / "skills").glob("*/surfaces/*.md"))
    assert {path.parent.parent.name for path in shipped} >= {"delivery", "provider", "status"}
    for path in shipped:
        skill = path.parent.parent.name
        canonical = REPO_ROOT / "configs" / "skills" / skill / "surfaces" / path.name
        assert path.read_bytes() == canonical.read_bytes(), f"{skill}/surfaces/{path.name}"
    listed = 0
    for skill_md in sorted((PLUGIN_ROOT / "skills").glob("*/SKILL.md")):
        for relative in re.findall(r"`(surfaces/[\w.-]+\.md)`", skill_md.read_text(encoding="utf-8")):
            listed += 1
            assert (skill_md.parent / relative).is_file(), f"{skill_md.parent.name}: {relative}"
    assert listed >= 4, listed


def test_artifact_helpers_run_outside_clade_without_claude_install(tmp_path) -> None:
    """Cross the distribution boundary: run the bundled helper from another project."""
    skill = PLUGIN_ROOT / "skills/artifact"
    text = (skill / "SKILL.md").read_text()
    assert "references/review.md" in text
    assert (skill / "references/review.md").is_file()
    for name in ("artifact-lint.py", "design-lint.py"):
        assert f"<plugin-root>/skills/artifact/scripts/{name}" in text
    # artifact-lint.py and design-lint.py import their sibling modules from
    # beside them, so they travel with them, byte for byte.
    for name in ("artifact-lint.py", "artifact_lint_eval.py", "design-lint.py",
                 "design_lint_common.py", "design_lint_source.py"):
        helper = skill / "scripts" / name
        assert helper.read_bytes() == (REPO_ROOT / "configs/scripts" / name).read_bytes()
    result = subprocess.run(
        [sys.executable, str(skill / "scripts/artifact-lint.py"), "--self-test"],
        cwd=tmp_path, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    (tmp_path / "a.css").write_text(".x { padding: 13px; }\n")
    result = subprocess.run(
        [sys.executable, str(skill / "scripts/design-lint.py"), "source", str(tmp_path), "--json"],
        cwd=tmp_path, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    checks = {f["check"]: f["severity"] for f in json.loads(result.stdout)["findings"]}
    assert checks["source.spacing.grid"] == "WARN"


def test_every_bundled_script_has_the_modules_it_starts_with() -> None:
    """A module of ours that a bundled script imports at its top lies beside it, or the script cannot start."""
    ours = {path.stem for path in (REPO_ROOT / "configs" / "scripts").glob("*.py")}
    needs = {(script, name) for script in (PLUGIN_ROOT / "skills").glob("*/scripts/*.py")
             for node in ast.parse(script.read_text(encoding="utf-8")).body if isinstance(node, (ast.Import, ast.ImportFrom))
             for name in ([node.module] if isinstance(node, ast.ImportFrom) else [n.name for n in node.names]) if name in ours}
    assert ("mainline-ci.py", "ci_local_runner") in {(script.name, name) for script, name in needs}
    missing = [f"{script.relative_to(PLUGIN_ROOT)} needs {name}.py" for script, name in sorted(needs)
               if not script.with_name(f"{name}.py").is_file()]
    assert not missing, missing


def test_fast_run_dispatcher_runs_from_the_plugin_without_a_clade_install(tmp_path) -> None:
    """The Codex skill runs the dispatcher bundled beside it: every module and helper it
    loads from its own directory travels with it, and tasks.py is found in the plugin's
    own tasks skill, with no ~/.claude install to fall back on."""
    skill = PLUGIN_ROOT / "skills" / "fast-run"
    scripts = skill / "scripts"
    text = (skill / "SKILL.md").read_text(encoding="utf-8")
    assert "<plugin-root>/skills/fast-run/scripts/fast-run.py" in text
    assert "<plugin-root>/skills/fast-run/scripts/ci-local.py" in text
    assert "references/planning.md" in text and (skill / "references" / "planning.md").is_file()
    # Everything the bundle imports or runs by path from beside itself is in it, read
    # off the bundled code rather than a list kept beside this test.
    needed = set()
    for source in scripts.glob("*.py"):
        code = source.read_text(encoding="utf-8")
        needed |= {f"{name}.py" for name in re.findall(r"^\s*import (fast_run_\w+|ci_local_\w+)\b", code, re.M)}
        needed |= set(re.findall(r'here / "([\w.-]+\.py)"', code))
    assert {"fast_run_engine.py", "land-pr.py", "ci-local.py", "ci_local_runner.py", "ci_local_triggers.py"} <= needed
    missing = sorted(name for name in needed if not (scripts / name).is_file())
    assert not missing, f"the bundled dispatcher loads files the plugin does not ship: {missing}"
    for helper in scripts.glob("*.py"):
        assert helper.read_bytes() == (REPO_ROOT / "configs" / "scripts" / helper.name).read_bytes()
    # The skill's own example plan, checked by the bundled copy from another project.
    plan_text = (skill / "references" / "planning.md").read_text(encoding="utf-8")
    plan = re.search(r"```json\n(.*?)\n```", plan_text, re.S)
    assert plan, "references/planning.md lost its example plan"
    (tmp_path / "plan.json").write_text(plan.group(1))
    repo, home = tmp_path / "repo", tmp_path / "home"
    home.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                    "commit", "-q", "--allow-empty", "-m", "init"], check=True)
    # validate refuses a plan that no installed runtime can run, and a hosted runner has
    # no claude, codex or kimi. So validate gets a PATH of its own, holding git and a
    # stand-in claude and nothing else: this host's PATH, which has the real ones, kept
    # the test green here while it failed on the runner.
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "git").symlink_to(shutil.which("git"))
    stand_in = bin_dir / "claude"
    stand_in.write_text("#!/bin/sh\nexit 0\n")
    stand_in.chmod(0o755)
    # No bytecode: a __pycache__ left in the plugin tree fails its --check.
    env = {"PATH": str(bin_dir), "HOME": str(home), "LANG": "C.UTF-8",
           "PYTHONDONTWRITEBYTECODE": "1"}
    result = subprocess.run(
        [sys.executable, str(scripts / "fast-run.py"), "validate", "--repo", str(repo), str(tmp_path / "plan.json")],
        cwd=tmp_path, env=env, capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "valid for tasks.py's compiler" in result.stdout
    assert re.search(r"runtimes: claude x[1-9]\d* \(", result.stdout), (
        "validate should find the stand-in claude and no other runtime:\n" + result.stdout)
    assert re.search(r"level 0: [2-9]\d* at once", result.stdout), (
        "the skill's example should show tasks running at once:\n" + result.stdout)


def test_tasks_helper_matches_canonical_and_runs_outside_clade(tmp_path) -> None:
    canonical = REPO_ROOT / "configs" / "skills" / "tasks" / "scripts" / "tasks.py"
    generated = PLUGIN_ROOT / "skills" / "tasks" / "scripts" / "tasks.py"
    assert generated.read_bytes() == canonical.read_bytes()
    result = subprocess.run(
        [sys.executable, str(generated), "--help"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_delivery_lifecycle_has_semantic_parity_across_distributions() -> None:
    lifecycle = {"commit", "create-pr", "delivery", "merge-pr", "review-pr", "worktree"}
    codex = {
        line.strip()
        for line in (PLUGIN_ROOT / "skills.list").read_text().splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }
    mcp = {
        line.strip()
        for line in (REPO_ROOT / "mcp-package" / "skills.list").read_text().splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }
    canonical = {
        path.name
        for path in (REPO_ROOT / "configs" / "skills").iterdir()
        if path.is_dir()
    }
    assert lifecycle <= codex
    assert lifecycle <= mcp
    assert lifecycle <= canonical


def test_all_codex_skills_end_with_delivery_completion_guard() -> None:
    skills = list((PLUGIN_ROOT / "skills").glob("*/SKILL.md"))
    for path in skills:
        text = path.read_text(encoding="utf-8")
        assert "## Delivery completion" in text, path
        assert "Never report `DONE` while task-owned changes are uncommitted." in text, path
        assert '"not committed/pushed/deployed" caveat after `DONE`' in text, path

    frontend = (PLUGIN_ROOT / "skills" / "frontend-design" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    assert frontend.rfind("## Delivery completion") > frontend.rfind(
        "## Completion Status"
    )


def test_execution_and_status_semantics_have_distribution_parity() -> None:
    semantic_core = {"provider", "status"}
    codex = {
        line.strip()
        for line in (PLUGIN_ROOT / "skills.list").read_text().splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }
    mcp = {
        line.strip()
        for line in (REPO_ROOT / "mcp-package" / "skills.list").read_text().splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }
    assert semantic_core <= codex
    assert semantic_core <= mcp


def test_codex_guardian_denies_and_rewrites_supported_commands() -> None:
    guardian = _load_module(
        "clade_codex_guardian", PLUGIN_ROOT / "hooks" / "pre_tool_guardian.py"
    )
    denied = guardian.evaluate("git push --force origin main")
    assert denied["hookSpecificOutput"]["permissionDecision"] == "deny"
    rewritten = guardian.evaluate("git push --force origin feature/native-codex")
    output = rewritten["hookSpecificOutput"]
    assert output["permissionDecision"] == "allow"
    assert "--force-with-lease" in output["updatedInput"]["command"]
    assert "--force-with-lease-with-lease" not in output["updatedInput"]["command"]
    assert guardian.evaluate("git push --force-with-lease origin feature/native-codex") is None
    lease_to_main = guardian.evaluate("git push --force-with-lease origin main")
    assert lease_to_main["hookSpecificOutput"]["permissionDecision"] == "deny"
    recursive_home = guardian.evaluate('rm --recursive --force "$HOME"')
    assert recursive_home["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert guardian.evaluate("git status --short") is None
    # The property is that THIS load writes no bytecode into the shipped
    # plugin, not that the directory happens to be absent. Asserting absence
    # alone made the test pass only on a fresh checkout: a __pycache__ left by
    # any earlier interpreter run (one here dated from a month before this was
    # written) failed it forever afterwards, on a machine where CI could never
    # reproduce it. Clear it first, then assert the loader did not recreate it.
    assert not _PLUGIN_PYCACHE.exists(), (
        f"{_PLUGIN_PYCACHE} was recreated by _load_module — sys.dont_write_bytecode "
        "is no longer taking effect, and the shipped plugin will accumulate .pyc files"
    )


def test_codex_hooks_use_supported_command_handlers() -> None:
    hooks = json.loads((PLUGIN_ROOT / "hooks" / "hooks.json").read_text())["hooks"]
    assert set(hooks) == {"SessionStart", "PreToolUse"}
    for groups in hooks.values():
        for group in groups:
            for hook in group["hooks"]:
                assert hook["type"] == "command"
                assert "${PLUGIN_ROOT}" in hook["command"]


def test_codex_session_start_matcher_covers_every_fresh_session_source() -> None:
    """A cleared Codex session got no context, and only this file can say so.

    Codex's ``SessionStartSource`` enum has exactly four values — ``startup``,
    ``resume``, ``clear``, ``compact`` (``codex-rs/hooks/src/events/session_start.rs``
    at ``rust-v0.153.4``; the schema builder at ``hooks/src/schema.rs`` emits the
    same four). ``fork`` is a Claude Code source and is not one of them, so
    listing it here would match nothing.

    The matcher omitted ``clear``, which is the source that discards the
    injected context while keeping the process alive — exactly the case the
    hook exists for. The Claude side learned this already and wrote the reason
    into ``configs/settings-hooks.json``; the lesson had not crossed to the
    plugin. Pinning the string is what makes the omission visible, because the
    surrounding test pins only which event names exist.
    """
    hooks = json.loads((PLUGIN_ROOT / "hooks" / "hooks.json").read_text())["hooks"]
    matchers = [group.get("matcher") for group in hooks["SessionStart"]]
    assert matchers == ["startup|resume|clear|compact"], (
        "SessionStart must fire on every source Codex emits; "
        f"found {matchers}"
    )


def _fixture_git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.email=t@t", "-c", "user.name=t", "-c", "init.defaultBranch=main", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
    )


def _codex_session_context(cwd: Path) -> str:
    result = subprocess.run(
        [sys.executable, str(PLUGIN_ROOT / "hooks" / "session_context.py")],
        input=json.dumps({"cwd": str(cwd)}),
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]


def test_codex_session_context_names_current_work_and_a_stale_checkout(tmp_path) -> None:
    """The Codex port carries the same two signals as session-context.sh.

    It never fetches, so "behind" is as of the clone's last fetch.
    """
    remote, upstream, clone = tmp_path / "remote.git", tmp_path / "upstream", tmp_path / "clone"
    _fixture_git(tmp_path, "init", "-q", "--bare", str(remote))
    _fixture_git(tmp_path, "init", "-q", str(upstream))
    _fixture_git(upstream, "commit", "-q", "--allow-empty", "-m", "base")
    _fixture_git(upstream, "push", "-q", str(remote), "HEAD:refs/heads/main")
    _fixture_git(tmp_path, "clone", "-q", "-b", "main", str(remote), str(clone))

    level = _codex_session_context(clone)
    assert "STALE CHECKOUT" not in level
    assert "Current work" not in level

    (clone / "docs").mkdir()
    (clone / "docs" / "NOW.md").write_text("# Now\n| NOW-SENTINEL ship the fix | alex |\n", encoding="utf-8")
    _fixture_git(upstream, "commit", "-q", "--allow-empty", "-m", "upstream only")
    _fixture_git(upstream, "push", "-q", str(remote), "HEAD:refs/heads/main")
    _fixture_git(clone, "fetch", "-q")

    text = _codex_session_context(clone / "docs")
    assert "Current work (docs/NOW.md)" in text
    assert "NOW-SENTINEL ship the fix" in text
    assert "STALE CHECKOUT: HEAD (" in text
    assert "is 1 commit(s) behind origin/main" in text

    (clone / "docs" / "NOW.md").write_text("x" * 2500 + "NOW-TAIL-SENTINEL", encoding="utf-8")
    text = _codex_session_context(clone)
    assert "[truncated: 2000 of 2517 bytes shown]" in text
    assert "NOW-TAIL-SENTINEL" not in text


def test_codex_session_context_emits_read_only_repository_guidance(tmp_path) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "AGENTS.md").write_text("# Test guidance\n", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(PLUGIN_ROOT / "hooks" / "session_context.py")],
        input=json.dumps({"cwd": str(tmp_path)}),
        capture_output=True,
        text=True,
        check=True,
    )
    output = json.loads(result.stdout)["hookSpecificOutput"]
    assert output["hookEventName"] == "SessionStart"
    assert "AGENTS.md" in output["additionalContext"]
    assert "Adaptive delegation" in output["additionalContext"]
    assert "Cross-vendor calls are explicit-only" in output["additionalContext"]
    assert "Delivery completion" in output["additionalContext"]
    assert "Never report DONE with task-owned uncommitted changes" in output[
        "additionalContext"
    ]
    assert "not a DONE caveat" in output["additionalContext"]
    assert "Uncommitted changes" in output["additionalContext"]
    assert not (tmp_path / ".clade").exists()


def test_generated_skill_cache_stamp_is_checked_and_idempotent(tmp_path, monkeypatch):
    generator = _load_module("clade_stamp_test", GENERATOR)
    root = tmp_path / "plugin"
    manifest = root / ".codex-plugin/plugin.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text('{"name":"clade","version":"0.3.1+codex.20261101110000"}\n')
    dest = root / "skills"
    source = tmp_path / "source"
    source.write_text("first")

    def render(path):
        path.mkdir(exist_ok=True)
        (path / "SKILL.md").write_bytes(source.read_bytes())

    monkeypatch.setattr(generator, "PLUGIN_ROOT", root)
    monkeypatch.setattr(generator, "DEFAULT_DEST", dest)
    monkeypatch.setattr(generator, "generate", render)
    monkeypatch.setattr(generator, "_read_manifest", lambda: ["example"])
    monkeypatch.setattr(sys, "argv", [str(GENERATOR)])
    assert generator.main() == 0
    original = manifest.read_bytes()
    assert generator.main() == generator.check() == 0
    assert manifest.read_bytes() == original
    source.write_text("second")
    render(dest)  # staged content matches the generator, but the cache key is stale
    assert generator.check() == 1
    monkeypatch.setattr(sys, "argv", [str(GENERATOR), str(tmp_path / "preview")])
    assert generator.main() == 0
    assert manifest.read_bytes() == original
    monkeypatch.setattr(sys, "argv", [str(GENERATOR)])
    assert generator.main() == generator.check() == 0
    assert manifest.read_bytes() != original
    assert json.loads(manifest.read_text())["version"].startswith("0.3.1+codex.")
