#!/usr/bin/env python3
"""Compose native Codex plugin skills from Clade's canonical skills.

Clade's Claude distribution executes ``prompt.md`` while Codex executes the
body of ``SKILL.md`` directly. This generator combines both files and copies
references/assets into the plugin. Delivery lifecycle skills use an explicit
Codex surface overlay; legacy skills still use the bounded compatibility layer
until they migrate to the same semantic composition contract.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
SOURCE_ROOT = REPO_ROOT / "configs" / "skills"
PLUGIN_ROOT = REPO_ROOT / "plugins" / "clade"
DEFAULT_DEST = PLUGIN_ROOT / "skills"
MANIFEST = PLUGIN_ROOT / "skills.list"

COMPATIBILITY_HEADER = """# Clade for Codex

This workflow runs **directly in Codex**. Do not launch the `claude` CLI or
delegate the workflow to Clade's MCP bridge.

Codex compatibility rules:

- Plugin skills are namespaced. Invoke this workflow explicitly as
  `$clade:{name}`; a bare `$name` does not select the installed Clade plugin.
- Read the nearest `AGENTS.md` files for repository instructions. If a project
  has only `CLAUDE.md`, treat it as legacy project guidance and read it too.
- Store new Clade working state under `.clade/` (or `~/.clade/` for personal
  state). Existing legacy Claude state may be read for migration, but do not
  create new vendor-specific state.
- A `/skill-name` reference means the corresponding Codex
  `$clade:skill-name` plugin skill, or the same workflow invoked naturally when
  explicit skill invocation is not available.
- Use Codex web, file, shell, image, and subagent capabilities when the source
  workflow names a vendor-specific tool. If a capability is unavailable, use
  the documented fallback instead of spawning another agent CLI.
- Paths such as `<plugin-root>/...` are relative to the installed Clade plugin
  containing this `SKILL.md`; resolve that root before invoking a helper.

"""

NATIVE_CORE_SKILLS = frozenset(
    {
        "commit",
        "create-pr",
        "delivery",
        "merge-pr",
        "provider",
        "review-pr",
        "status",
        "worktree",
    }
)
NATIVE_HEADER = """# Clade for Codex

This package composes the provider-neutral Clade core contract with the native
Codex surface adapter. Run the workflow directly in Codex; do not launch
another agent CLI or route it through Clade MCP.

Package provenance:

- core contract: `{contract}`
- surface adapter: `codex/v1`
- explicit invocation: `$clade:{name}`
- generated from: `configs/skills/<name>`
"""

DELIVERY_COMPLETION_FOOTER = """## Delivery completion

If this workflow changes files or external state:

- Inspect the real final state before responding, including `git status` for a
  repository task.
- Never report `DONE` while task-owned changes are uncommitted. Use or continue
  `$clade:delivery` and create a repository-compliant checkpoint or preserve
  the work when committing is unavailable.
- When the user request or trusted repository policy makes publication,
  deployment, or live verification part of the task, do not silently downgrade
  the result to local-only work.
- If a required delivery transition lacks authority, credentials, a destination,
  or reachable external state, report `BLOCKED` or `NEEDS_CONTEXT` rather than
  appending a "not committed/pushed/deployed" caveat after `DONE`.
"""

CORE_CONTRACTS = {
    "provider": "clade.execution/v1",
    "status": "clade.status/v1",
}

REPLACEMENTS = (
    ("`claude -p` session", "Codex session"),
    ("claude -p", "Codex"),
    ("--dangerously-skip-permissions", "the configured Codex permission policy"),
    ("~/.claude/", "~/.clade/"),
    (".claude/", ".clade/"),
    ("CLAUDE_PROJECT_DIR", "PWD"),
    # Keep generated commands and file lists syntactically valid. The
    # compatibility header above carries the legacy CLAUDE.md fallback rule.
    ("CLAUDE.md", "AGENTS.md"),
    ("Claude Code session", "Codex session"),
    ("Claude session", "Codex session"),
    ("Claude Code", "Codex"),
    ("Claude:", "Codex:"),
    ("Claude is", "Codex is"),
    ("&& claude", "&& codex"),
    ("Use the Agent tool with", "Use a Codex subagent when available with"),
    ("Use the Agent tool", "Use a Codex subagent when available"),
    ("WebSearch", "web search"),
    ("WebFetch", "web page fetch"),
    ("Read tool", "file-reading tools"),
    ("Write tool", "file-editing tools"),
    ("Edit tool", "file-editing tools"),
)

# The runtime-name rows above assume a Claude name means the runtime executing
# the skill. A block (a paragraph, list or table) that already names Codex uses
# it for the OTHER runtime, and rewriting it there merged two runtimes into one:
# "across independent Codex, Claude Code, Kimi and human sessions" became
# "Codex, Codex, Kimi", and linear's per-runtime setup table got two `| Codex |`
# rows, the first carrying `claude mcp add`. In such a block these are left as
# written; everywhere else they apply exactly as before.
RUNTIME_NAMES = frozenset(
    {"Claude Code session", "Claude session", "Claude Code", "Claude:", "Claude is"}
)

FORBIDDEN_NATIVE_TEXT = (
    "claude -p",
    "--dangerously-skip-permissions",
    "~/.claude/",
    ".claude/",
)

# A canonical skill may name a runtime-installed helper. Rewrite that path
# before the general Claude-to-Codex adaptation so the generated workflow uses
# the helper bundled inside its own plugin directory. The same hook carries a
# skill's text that would be false once rewritten (verify, below).
SKILL_TEXT_REPLACEMENTS = {
    "artifact": (
        ("~/.claude/scripts/artifact-lint.py", "<plugin-root>/skills/artifact/scripts/artifact-lint.py"),
        ("~/.claude/scripts/design-lint.py", "<plugin-root>/skills/artifact/scripts/design-lint.py"),
    ),
    "green": (
        (
            "~/.claude/scripts/ci-local.py",
            "<plugin-root>/skills/green/scripts/ci-local.py",
        ),
    ),
    "create-pr": (
        (
            "~/.claude/scripts/publish-check.py",
            "<plugin-root>/skills/create-pr/scripts/publish-check.py",
        ),
        (
            "~/.claude/scripts/gate_record.py",
            "<plugin-root>/skills/create-pr/scripts/gate_record.py",
        ),
    ),
    "fast-run": (
        (
            "~/.claude/scripts/fast-run.py",
            "<plugin-root>/skills/fast-run/scripts/fast-run.py",
        ),
        (
            "~/.claude/scripts/ci-local.py",
            "<plugin-root>/skills/fast-run/scripts/ci-local.py",
        ),
    ),
    "merge-pr": (
        (
            "~/.claude/scripts/land-pr.py",
            "<plugin-root>/skills/merge-pr/scripts/land-pr.py",
        ),
        (
            "~/.claude/scripts/branch-sweep.py",
            "<plugin-root>/skills/merge-pr/scripts/branch-sweep.py",
        ),
    ),
    "frontend-design": (
        (
            "~/.claude/scripts/render-matrix.py",
            "<plugin-root>/skills/frontend-design/scripts/render-matrix.py",
        ),
    ),
    "verify": (
        (
            "~/.claude/scripts/render-matrix.py",
            "<plugin-root>/skills/verify/scripts/render-matrix.py",
        ),
        # The canonical text tells this skill apart from Claude Code's bundled
        # /verify. Codex has a /review built-in but no /verify (codex-rs
        # tui/src/slash_command.rs, rust-v0.157.1), so the rewritten sentence
        # named a Codex command that does not exist.
        (
            " NOT the Claude Code built-in /verify (which runs the app to observe"
            " a single change working) — this one walks",
            " It walks",
        ),
    ),
    "status": (
        (
            "~/.claude/scripts/agent-patrol.py",
            "<plugin-root>/skills/status/scripts/agent-patrol.py",
        ),
    ),
    "retro": (
        (
            "~/.claude/scripts/outcome-scorecard.py",
            "<plugin-root>/skills/retro/scripts/outcome-scorecard.py",
        ),
        (
            "~/.claude/scripts/pr-verification-gaps.py",
            "<plugin-root>/skills/retro/scripts/pr-verification-gaps.py",
        ),
    ),
}

# Keep deterministic helpers canonical under configs/scripts/. The generated
# plugin receives byte-identical copies rather than a second hand-maintained
# implementation under the skill directory.
DECLARED_RESOURCES = {
    "artifact": (
        (REPO_ROOT / "configs/scripts/artifact-lint.py", Path("scripts/artifact-lint.py")),
        # artifact-lint.py imports its eval-claim and --contrast checks from beside it.
        (REPO_ROOT / "configs/scripts/artifact_lint_eval.py", Path("scripts/artifact_lint_eval.py")),
        (REPO_ROOT / "configs/scripts/artifact_lint_contrast.py", Path("scripts/artifact_lint_contrast.py")),
        (REPO_ROOT / "configs/scripts/design-lint.py", Path("scripts/design-lint.py")),
        # design-lint.py imports both from beside it.
        (REPO_ROOT / "configs/scripts/design_lint_common.py", Path("scripts/design_lint_common.py")),
        (REPO_ROOT / "configs/scripts/design_lint_source.py", Path("scripts/design_lint_source.py")),
    ),
    # The render matrix both skills run before a UI may be called verified.
    "frontend-design": (
        (REPO_ROOT / "configs/scripts/render-matrix.py", Path("scripts/render-matrix.py")),
    ),
    "verify": (
        (REPO_ROOT / "configs/scripts/render-matrix.py", Path("scripts/render-matrix.py")),
    ),
    "green": (
        (
            REPO_ROOT / "configs" / "scripts" / "ci-local.py",
            Path("scripts/ci-local.py"),
        ),
        # ci-local.py imports both from beside it.
        (
            REPO_ROOT / "configs" / "scripts" / "ci_local_runner.py",
            Path("scripts/ci_local_runner.py"),
        ),
        (
            REPO_ROOT / "configs" / "scripts" / "ci_local_triggers.py",
            Path("scripts/ci_local_triggers.py"),
        ),
        # ci-local.py saves its gate record through it, from beside it.
        (
            REPO_ROOT / "configs" / "scripts" / "gate_record.py",
            Path("scripts/gate_record.py"),
        ),
    ),
    "create-pr": (
        (
            REPO_ROOT / "configs" / "scripts" / "publish-check.py",
            Path("scripts/publish-check.py"),
        ),
        # `gate_record.py check` before the push; it reads records with
        # land-pr.py's read_record, loaded from beside it.
        (
            REPO_ROOT / "configs" / "scripts" / "gate_record.py",
            Path("scripts/gate_record.py"),
        ),
        (
            REPO_ROOT / "configs" / "scripts" / "land-pr.py",
            Path("scripts/land-pr.py"),
        ),
    ),
    # The dispatcher and everything it runs from beside itself: its modules,
    # the self-test and its fakes, and the gate and land helpers it calls by
    # path (fast_run_engine.py). tasks.py comes from the plugin's own tasks
    # skill (fast_run_ledger.helper_candidates).
    "fast-run": tuple(
        (REPO_ROOT / "configs" / "scripts" / script, Path("scripts") / script)
        for script in (
            "fast-run.py",
            "fast_run_agents.py",
            "fast_run_base.py",
            "fast_run_engine.py",
            "fast_run_fakes.py",
            "fast_run_git.py",
            "fast_run_ledger.py",
            "fast_run_plan.py",
            "fast_run_procs.py",
            "fast_run_quota.py",
            "fast_run_selftest.py",
            "fast_run_selftest_base.py",
            "fast_run_selftest_runs.py",
            "task_ledger.py",
            "ci-local.py",
            "ci_local_runner.py",
            "ci_local_triggers.py",
            "gate_record.py",
            "land-pr.py",
        )
    ),
    "merge-pr": (
        (
            REPO_ROOT / "configs" / "scripts" / "land-pr.py",
            Path("scripts/land-pr.py"),
        ),
        # Its self-test imports the cases from beside it.
        (
            REPO_ROOT / "configs" / "scripts" / "merge_then_test_cases.py",
            Path("scripts/merge_then_test_cases.py"),
        ),
        # --allow-narrowed asks it, beside land-pr.py, whether main is fresh green.
        (
            REPO_ROOT / "configs" / "scripts" / "mainline-ci.py",
            Path("scripts/mainline-ci.py"),
        ),
        # mainline-ci.py imports it from beside itself.
        (
            REPO_ROOT / "configs" / "scripts" / "ci_local_runner.py",
            Path("scripts/ci_local_runner.py"),
        ),
        (
            REPO_ROOT / "configs" / "scripts" / "branch-sweep.py",
            Path("scripts/branch-sweep.py"),
        ),
    ),
    # `/status fleet`; it reads transcripts through the module beside it.
    "status": (
        (
            REPO_ROOT / "configs" / "scripts" / "agent-patrol.py",
            Path("scripts/agent-patrol.py"),
        ),
        (
            REPO_ROOT / "configs" / "scripts" / "transcripts.py",
            Path("scripts/transcripts.py"),
        ),
        # It counts a repository's local task queue through this module.
        (
            REPO_ROOT / "configs" / "scripts" / "task_ledger.py",
            Path("scripts/task_ledger.py"),
        ),
    ),
    # The local queue behind `bind --local`; tasks.py looks for it beside itself first.
    "tasks": (
        (REPO_ROOT / "configs/scripts/task-messages.py", Path("scripts/task-messages.py")),
        (REPO_ROOT / "configs/scripts/redact.py", Path("scripts/redact.py")),
        (
            REPO_ROOT / "configs" / "scripts" / "task_ledger.py",
            Path("scripts/task_ledger.py"),
        ),
    ),
    "retro": (
        (
            REPO_ROOT / "configs" / "scripts" / "outcome-scorecard.py",
            Path("scripts/outcome-scorecard.py"),
        ),
        # Its self-test imports the fixtures from beside it.
        (
            REPO_ROOT / "configs" / "scripts" / "outcome_scorecard_fixtures.py",
            Path("scripts/outcome_scorecard_fixtures.py"),
        ),
        (
            REPO_ROOT / "configs" / "scripts" / "pr-verification-gaps.py",
            Path("scripts/pr-verification-gaps.py"),
        ),
    ),
}


def _read_manifest() -> list[str]:
    names: list[str] = []
    for raw in MANIFEST.read_text(encoding="utf-8").splitlines():
        name = raw.strip()
        if name and not name.startswith("#"):
            names.append(name)
    if len(names) != len(set(names)):
        raise ValueError("duplicate skill in plugins/clade/skills.list")
    return names


def _unquote_scalar(raw: str) -> str:
    r"""Decode a quoted YAML flow scalar to the text a YAML loader would give.

    Stripping the quote characters left the escapes in place, so the source's
    `"\"What should I work on next?\" — ..."` was re-encoded as `\\\"` and
    reached Codex as a literal backslash. A double-quoted scalar is decoded as
    JSON, which covers the escapes our skills use (`\"`, `\\`, `\uXXXX`); a
    YAML-only escape (`\x41`, `\_`) raises rather than ship mangled text.
    Plain and block scalars are returned unchanged.
    """
    if len(raw) >= 2 and raw[0] == raw[-1] == '"':
        try:
            return json.loads(raw, strict=False)
        except json.JSONDecodeError as exc:
            raise ValueError(f"unsupported escape in double-quoted YAML scalar: {raw}") from exc
    if len(raw) >= 2 and raw[0] == raw[-1] == "'":
        return raw[1:-1].replace("''", "'")
    return raw


def _split_frontmatter(text: str) -> tuple[dict[str, str], str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        return {}, text
    fields: dict[str, str] = {}
    current: str | None = None
    for line in lines[1:end]:
        if line and not line[0].isspace() and ":" in line:
            current, value = line.split(":", 1)
            fields[current] = value.strip()
        elif current and line.strip():
            fields[current] = f"{fields[current]} {line.strip()}".strip()
    unquoted = {key: _unquote_scalar(value) for key, value in fields.items()}
    return unquoted, "\n".join(lines[end + 1 :]).strip()


def _adapt(text: str) -> str:
    # Judge each blank-line-separated block on its own (RUNTIME_NAMES). No
    # REPLACEMENTS source spans a line break, so wherever a block names no
    # Codex this is the same as replacing over the whole text.
    blocks = re.split(r"(\n[ \t]*\n)", text)
    for index, block in enumerate(blocks):
        names_codex = "Codex" in block
        for old, new in REPLACEMENTS:
            if names_codex and old in RUNTIME_NAMES:
                continue
            block = block.replace(old, new)
        blocks[index] = block
    return "".join(blocks)


def _namespace_plugin_skill_refs(text: str) -> str:
    for skill_name in _read_manifest():
        text = text.replace(
            f"`${skill_name}`",
            f"`$clade:{skill_name}`",
        )
    return text


def _adapt_skill_text(name: str, value: str) -> str:
    """The text adaptation one skill's description and body go through."""
    for source, target in SKILL_TEXT_REPLACEMENTS.get(name, ()):
        value = value.replace(source, target)
    if name not in NATIVE_CORE_SKILLS:
        value = _adapt(value)
    return _namespace_plugin_skill_refs(value)


def _render_skill(name: str) -> str:
    source_dir = SOURCE_ROOT / name
    skill_md = source_dir / "SKILL.md"
    prompt_md = source_dir / "prompt.md"
    if not skill_md.is_file():
        raise FileNotFoundError(f"missing canonical skill: {skill_md}")

    fields, reference_body = _split_frontmatter(skill_md.read_text(encoding="utf-8"))
    description = fields.get("description", "").strip()
    if not description:
        raise ValueError(f"{name}: missing description")
    prompt_body = prompt_md.read_text(encoding="utf-8").strip() if prompt_md.is_file() else ""
    canonical = prompt_body or reference_body
    if not canonical:
        raise ValueError(f"{name}: no executable instructions")

    native_core = name in NATIVE_CORE_SKILLS

    def adapt(value: str) -> str:
        return _adapt_skill_text(name, value)

    header = (
        NATIVE_HEADER.format(
            contract=CORE_CONTRACTS.get(name, "clade.delivery/v1"),
            name=name,
        )
        if native_core
        else COMPATIBILITY_HEADER.format(name=name)
    )
    sections = [
        "---",
        f"name: {name}",
        f"description: {json.dumps(adapt(description), ensure_ascii=False)}",
        "---",
        "",
        header.rstrip(),
        "",
        "## Canonical Clade workflow",
        "",
        adapt(canonical),
    ]
    if native_core:
        overlay = source_dir / "surfaces" / "codex.md"
        if not overlay.is_file():
            overlay = SOURCE_ROOT / "delivery" / "surfaces" / "codex.md"
        sections.extend(
            (
                "",
                "## Codex surface adapter",
                "",
                overlay.read_text(encoding="utf-8").strip(),
            )
        )
    if prompt_body and reference_body:
        sections.extend(("", "## Additional skill reference", "", adapt(reference_body)))
    sections.extend(("", DELIVERY_COMPLETION_FOOTER.strip()))
    rendered = "\n".join(sections).rstrip() + "\n"
    for forbidden in FORBIDDEN_NATIVE_TEXT:
        if forbidden.lower() in rendered.lower():
            raise ValueError(f"{name}: generated Codex skill contains forbidden text: {forbidden}")
    return rendered


def _copy_resources(source_dir: Path, dest_dir: Path) -> None:
    for child in sorted(source_dir.iterdir()):
        if child.name in {"SKILL.md", "prompt.md", "README.md", "__pycache__"}:
            continue
        if child.suffix in {".pyc", ".pyo"}:
            continue
        target = dest_dir / child.name
        if child.is_dir():
            shutil.copytree(
                child,
                target,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"),
            )
        elif child.is_file():
            shutil.copy2(child, target)


def _copy_declared_resources(name: str, dest_dir: Path) -> None:
    for source, relative_target in DECLARED_RESOURCES.get(name, ()):
        if not source.is_file():
            raise FileNotFoundError(f"missing declared resource for {name}: {source}")
        target = dest_dir / relative_target
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)


def generate(dest: Path) -> None:
    """Build into a staging directory, then swap.

    This used to `rmtree(dest)` first and render inside the loop, so a skill
    that failed validation — `_render_skill` raises on forbidden text such as a
    `~/.claude/` path, which Codex does not have — left the tree holding 1 of
    26 skills and every test that reads a generated path failing with
    FileNotFoundError. The destination is only replaced once the whole set has
    been rendered successfully.
    """
    staging = dest.with_name(dest.name + f".staging.{os.getpid()}")
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    try:
        for name in _read_manifest():
            skill_dest = staging / name
            skill_dest.mkdir()
            (skill_dest / "SKILL.md").write_text(_render_skill(name), encoding="utf-8")
            _copy_resources(SOURCE_ROOT / name, skill_dest)
            _copy_declared_resources(name, skill_dest)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise

    if dest.exists():
        shutil.rmtree(dest)
    staging.rename(dest)


def _tree_hashes(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def cache_stamp(hashes: dict[str, str], *, update: bool) -> int:
    """Bind the installed build to its generated files, including in shallow clones."""
    manifest = PLUGIN_ROOT / ".codex-plugin" / "plugin.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    version = data["version"]
    payload = json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode()
    digest = hashlib.sha256(payload).hexdigest()[:16]
    if re.fullmatch(r"[^+]+\+codex\.[0-9]{14}\." + digest, version):
        return 0
    if not update:
        print("Codex plugin cache stamp is stale. Run configs/scripts/regen-codex-plugin.py "
              "and commit the plugin manifest.", file=sys.stderr)
        return 1
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    data["version"] = f"{version.split('+', 1)[0]}+codex.{stamp}.{digest}"
    manifest.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


def check() -> int:
    with tempfile.TemporaryDirectory(prefix="clade-codex-skills-") as tmp:
        expected = Path(tmp) / "skills"
        generate(expected)
        actual_hashes = _tree_hashes(DEFAULT_DEST) if DEFAULT_DEST.exists() else {}
        expected_hashes = _tree_hashes(expected)
        if actual_hashes == expected_hashes:
            return cache_stamp(expected_hashes, update=False)
        missing = sorted(expected_hashes.keys() - actual_hashes.keys())
        extra = sorted(actual_hashes.keys() - expected_hashes.keys())
        changed = sorted(
            path for path in actual_hashes.keys() & expected_hashes.keys()
            if actual_hashes[path] != expected_hashes[path]
        )
        print("Codex plugin skills are out of date; run configs/scripts/regen-codex-plugin.py", file=sys.stderr)
        for label, paths in (("missing", missing), ("extra", extra), ("changed", changed)):
            for path in paths:
                print(f"  {label}: {path}", file=sys.stderr)
        return 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("dest", nargs="?", type=Path, default=DEFAULT_DEST)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        return check()
    dest = args.dest.resolve()
    generate(dest)
    if dest == DEFAULT_DEST.resolve():
        cache_stamp(_tree_hashes(dest), update=True)
    print(f"Generated {len(_read_manifest())} Codex skills in {args.dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
