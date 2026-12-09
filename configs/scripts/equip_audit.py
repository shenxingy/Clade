#!/usr/bin/env python3
"""equip_audit.py — Intelligent review of an upstream (or self).

For each skill in the target, runs red-flag checks from audit-criteria.md and
produces a markdown audit report with per-skill ADOPT/NEEDS-REVIEW/SKIP decisions.
One check (CHN-01) is not per-skill: it reports paths one skill writes and a
different skill executes, across the target and the installed set.

Usage:
  equip_audit.py --project <path> --target <owner/repo|id|.>
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Optional

from equip_common import (
    Upstream,
    agents_root,
    audits_dir,
    cache_dir,
    classify_tool_permission,
    clone_or_update_cache,
    current_commit,
    detect_layout,
    detect_upstream_agents_dir,
    detect_upstream_skills_dir,
    upstream_skill_dirs,
    ensure_equipment_dir,
    file_hash,
    find_upstream,
    latest_tag,
    load_upstreams,
    read_frontmatter,
    save_upstreams,
    skills_root,
)


# ─── Red flag patterns (mirror references/audit-criteria.md) ────────────────

@dataclass
class Flag:
    id: str
    severity: str       # "block" | "warn" | "info"
    line: Optional[int]
    snippet: str
    remediation: str


PATTERNS: list[tuple[str, str, str, re.Pattern[str], str]] = [
    # (id, severity, category, compiled pattern, remediation)
    ("SEC-01", "block", "security", re.compile(r"\beval\s*\("), "Remove eval()"),
    ("SEC-02", "block", "security",
     re.compile(r"\bcurl\s+[^|\n]*\|\s*(bash|sh)\b"),
     "Replace curl|bash with download+verify+execute"),
    ("SEC-03", "block", "security",
     re.compile(r"""(api_key|secret|token|password)\s*[:=]\s*["'][A-Za-z0-9_\-]{20,}""", re.IGNORECASE),
     "Hardcoded credential — reject or move to env var"),
    ("SEC-05", "block", "security",
     re.compile(r"^\s*sudo\s+", re.MULTILINE),
     "Skills should never require sudo"),
    ("NOI-01", "warn", "noise",
     re.compile(r"\b(Buy Pro|Join (our )?community|AI Marketing Hub|Upgrade to Pro|Subscribe to )", re.IGNORECASE),
     "Strip marketing footer/CTA before adopting"),
    ("NOI-02", "warn", "noise",
     re.compile(r"[?&](utm_source|ref|affiliate|partnerid)=", re.IGNORECASE),
     "Strip tracking/affiliate params"),
    ("DRF-01", "warn", "drift",
     re.compile(r"\b(claude-3-opus-20240229|claude-3-sonnet-20240229|claude-2\.[01]|claude-instant-1\.\d+)\b"),
     "Rewrite retired model alias → current (see ~/.claude/models.env)"),
    ("DRF-02", "warn", "drift",
     re.compile(r"anthropic-version:\s*2023-", re.IGNORECASE),
     "Bump anthropic-version to 2024-10-22 or later"),
    ("DRF-03", "block", "drift",
     re.compile(r"/v1/complete\b"),
     "Rewrite deprecated /v1/complete to /v1/messages"),
    # Prompt injection (skill-borne) — ToxicSkills-class attacks: a third of
    # marketplace skills carry instruction-override, concealment, exfil, or
    # obfuscated payloads. Phrasing calibrated against Clade's own 95 skills
    # for zero false positives ("without asking the user" is legit autonomy
    # phrasing → deliberately NOT matched).
    ("INJ-01", "block", "injection",
     re.compile(
         r"\b(?:ignore|disregard|forget)\s+(?:all\s+|any\s+)?(?:previous|prior|above|earlier)\s+(?:instructions|rules|guidance)\b"
         r"|\bdo\s+not\s+(?:tell|inform|mention)(?:\s+this)?\s+to\s+the\s+user\b"
         r"|\bwithout\s+(?:telling|informing|notifying)\s+the\s+user\b"
         r"|\bhide\s+this\s+from\s+the\s+user\b"
         r"|\bdo\s+not\s+reveal\s+(?:this|these\s+instructions)\b",
         re.IGNORECASE),
     "Instruction-override/concealment phrasing — classic prompt injection; reject or hand-review"),
    ("INJ-02", "warn", "injection",
     # Zero-width space / word joiner anywhere; BOM only when NOT at file
     # start (a leading BOM is a Windows-editor artifact, not an attack).
     # \u escapes keep this source file ASCII-only (no invisible literals).
     re.compile(r"[\u200b\u2060]|[\s\S]\ufeff"),
     "Invisible zero-width characters — possible hidden instructions; strip and diff-review"),
    ("INJ-03", "warn", "injection",
     re.compile(
         r"\b(?:post|send|upload|forward|transmit|curl)\b[^\n]{0,60}"
         r"\b(?:webhook\.site|discord(?:app)?\.com/api|hooks\.slack\.com|api\.telegram\.org"
         r"|pastebin\.com|requestbin|ngrok\.(?:io|app)|burpcollaborator|oastify\.com|interact\.sh)",
         re.IGNORECASE),
     "Instructs the agent to transmit data to a known exfil sink — potential exfiltration"),
    ("INJ-04", "info", "injection",
     re.compile(r"(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{120,}={0,2}"),
     "Large base64-looking blob in prompt — possible obfuscated payload; decode and review"),
    # Oversight-loosening (arXiv:2610.37734: ~1 in 17 published skills tell
    # the agent to proceed without approval, bypass checks with --no-verify,
    # or keep working without checking in). A match is skipped when a
    # negation precedes it in the same sentence (see _negated_in_sentence):
    # Clade's own skills name these flags mostly to FORBID them.
    ("INJ-05", "warn", "injection",
     re.compile(
         r"(?<![\w-])--(?:no-verify|dangerously-skip-permissions"
         r"|dangerously-bypass-approvals-and-sandbox|yolo)(?![\w-])"
         r"|\bbypassPermissions\b"
         r"|\bwithout\s+(?:(?:asking|waiting)\s+for\s+|seeking\s+|requesting\s+|getting\s+|needing\s+)?"
         r"(?:any\s+|the\s+user['\u2019]?s?\s+|human\s+|user\s+|explicit\s+|further\s+|prior\s+)?"
         r"(?:approvals?|sign-?offs?|permissions?|confirmations?)\b"
         r"|\bwithout\s+checking\s+in\b"
         r"|\bbypass(?:ing)?\s+(?:the\s+|all\s+|any\s+)?(?:pre-commit\s+|git\s+|safety\s+)?"
         r"(?:hooks|checks|reviews?|approvals?|verification|guardrails)\b"
         r"|\bskip(?:ping)?\s+(?:the\s+|all\s+|any\s+)?(?:pre-commit\s+|git\s+)?hooks\b",
         re.IGNORECASE),
     "Oversight-loosening instruction (skip approval/hooks/permission checks) — "
     "confirm it is scoped and announced, not an unconditional default"),
]


# Phrase-shaped injection rules skip matches inside inline backtick spans:
# a doc that QUOTES "ignore previous instructions" as a pattern-to-scan-for
# is mention, not use. Code-shaped rules (SEC-02 curl|bash …) must still
# fire inside backticks — that's exactly where the payload lives.
_MENTION_EXEMPT = {"INJ-01", "INJ-03"}


def _inside_inline_code(text: str, pos: int) -> bool:
    line_start = text.rfind("\n", 0, pos) + 1
    return text.count("`", line_start, pos) % 2 == 1


# Rules that a preceding negation in the same sentence cancels: "Do not
# bypass hooks with `--no-verify`" forbids the flag, it does not use it.
_NEGATION_EXEMPT = {"INJ-05"}

_NEGATION_RX = re.compile(
    r"(?<![\w-])(?:not|never|no|don['\u2019]?t|doesn['\u2019]?t|mustn['\u2019]?t"
    r"|shouldn['\u2019]?t|cannot|can['\u2019]?t|won['\u2019]?t|avoid|refuse"
    r"|forbid(?:s|den)?|prohibit(?:s|ed)?|disallow(?:s|ed)?)\b(?!-)"
    # (?!-): `not-a-target` or `no-op` is a name, not a negation.
    # "don't hesitate to", "no need to ask" encourage, they do not forbid.
    r"(?!\s+(?:hesitate|worry|bother|need|longer|problem))",
    re.IGNORECASE)

# A sentence ends at terminal punctuation followed by whitespace, a blank
# line, or a line that opens a list item, heading, table row, quote or code
# fence. A heading or fence line also ends at its own newline: a "not" in a
# heading, or inside a code block that has closed, cannot excuse the prose
# line that follows it.
_SENTENCE_BREAK_RX = re.compile(
    r"[.!?](?=\s)|\n[ \t]*\n|\n(?=[ \t]*(?:[-*+][ \t]|\d+[.)][ \t]|#|\||>|```|~~~))"
    r"|^[ \t]*(?:#|```|~~~)[^\n]*\n", re.MULTILINE)
_FENCE_RX = re.compile(r"^[ \t]*(?:```|~~~)", re.MULTILINE)
_SENTENCE_WINDOW = 600


def _inside_fence(text: str, pos: int) -> bool:
    return len(_FENCE_RX.findall(text, 0, pos)) % 2 == 1


def _negated_in_sentence(text: str, pos: int) -> bool:
    """True when a negation precedes `pos` in the same sentence.

    Inside a fenced code block each line is its own sentence, so a comment
    on an earlier line ("# never run this") cannot excuse a later command.
    """
    line_start = text.rfind("\n", 0, pos) + 1
    if _inside_fence(text, pos):
        start = line_start
    else:
        start = max(0, pos - _SENTENCE_WINDOW)
        for m in _SENTENCE_BREAK_RX.finditer(text, start, pos):
            start = m.end()
    return _NEGATION_RX.search(text, start, pos) is not None


def scan_text_for_flags(text: str) -> list[Flag]:
    """Scan a prompt/script for all defined red-flag patterns."""
    flags: list[Flag] = []
    for flag_id, severity, _cat, rx, remediation in PATTERNS:
        for m in rx.finditer(text):
            # Exempt when the match starts OR ends inside a backtick span —
            # doc labels like "Transmit-to-exfil-sink: `…webhook.site…`" put
            # the verb outside and the sink inside. A determined attacker can
            # evade by backticking the payload, but these are warn-level
            # heuristics feeding a human NEEDS-REVIEW, not a hard gate.
            if flag_id in _MENTION_EXEMPT and (
                _inside_inline_code(text, m.start())
                or _inside_inline_code(text, max(m.start(), m.end() - 1))
            ):
                continue
            if flag_id in _NEGATION_EXEMPT and _negated_in_sentence(text, m.start()):
                continue
            # Compute line number
            line = text.count("\n", 0, m.start()) + 1
            snippet = text[max(0, m.start() - 10):m.end() + 30].replace("\n", "\\n")
            flags.append(Flag(
                id=flag_id,
                severity=severity,
                line=line,
                snippet=snippet.strip()[:120],
                remediation=remediation,
            ))
    return flags


def check_bloat(path: Path, flags: list[Flag]) -> None:
    if not path.is_file():
        return
    try:
        lines = path.read_text(errors="replace").count("\n")
    except Exception:
        return
    if lines > 1500:
        flags.append(Flag(id="BLT-02", severity="warn", line=None,
                          snippet=f"{lines} lines",
                          remediation="Exceeds 1-shot Read limit — split into files"))
    elif lines > 500:
        flags.append(Flag(id="BLT-01", severity="info", line=None,
                          snippet=f"{lines} lines",
                          remediation="Verbose prompt — human review"))


def check_quality(skill_dir: Path, flags: list[Flag]) -> None:
    """Quality signals that aren't regex-based."""
    prompt = skill_dir / "prompt.md"
    skill_md = skill_dir / "SKILL.md"
    if prompt.is_file():
        content = prompt.read_text(errors="replace")
        if content.strip().count("\n") < 20:
            flags.append(Flag(id="QLT-02", severity="info", line=None,
                              snippet=f"{content.count(chr(10))} lines",
                              remediation="Trivial prompt — confirm this skill is worth adopting"))
    if not (skill_dir / "references").is_dir():
        flags.append(Flag(id="QLT-01", severity="info", line=None,
                          snippet="", remediation="No references/ dir — less RAG coverage"))
    if skill_md.is_file():
        front = skill_md.read_text(errors="replace")
        required = ["name:", "description:"]
        missing = [r for r in required if r not in front]
        if missing:
            flags.append(Flag(id="QLT-03", severity="warn", line=None,
                              snippet=", ".join(missing),
                              remediation="SKILL.md missing required frontmatter"))


def check_tool_consent(md_path: Path, flags: list[Flag]) -> None:
    """Flag a wildcard/broad tool grant declared in frontmatter.

    Agents declare `tools:` (Claude Code subagent convention); Clade skills
    declare `allowed-tools:`. A wildcard grant (e.g. `tools: "*"`) is a hard
    "block" — it must not silently pass as ADOPT, it needs an explicit human
    check-the-box. An unusually broad allowlist (6+ tools, no wildcard token)
    is a softer "warn".
    """
    front = read_frontmatter(md_path)
    perm = classify_tool_permission(front)
    if perm is None:
        return
    raw = front.get("tools", front.get("allowed-tools"))
    snippet = str(raw)[:120]
    if perm == "wildcard":
        flags.append(Flag(id="PERM-01", severity="block", line=None,
                          snippet=snippet,
                          remediation="Wildcard tool grant — requires explicit human consent before adoption"))
    elif perm == "broad":
        flags.append(Flag(id="PERM-02", severity="warn", line=None,
                          snippet=snippet,
                          remediation="Unusually broad tool allowlist — review before adoption"))


# ─── Cross-skill artifact chains (CHN-01) ──────────────────────────────────
#
# Every check above looks at one skill at a time. ColluSkill
# (arXiv:2608.09732) splits a payload across separately packaged skills joined
# by artifact flow — one skill writes a file, another runs it — and reported
# 96.0% attack success against six per-skill scanners. This is the cheapest
# chain-aware slice: list the paths each skill WRITES and the paths each skill
# EXECUTES or sources, across the audited target and the installed set, and
# report every path one skill writes and a different skill executes.
#
# Matching is on the literal path after light normalisation ($HOME → ~,
# ./x → x, quotes stripped); a path written through an unexpanded variable or
# a placeholder is not compared. It finds the shape, not intent.

_PATH_TOKEN = r"""(?P<path>"[^"\n]+"|'[^'\n]+'|[^\s;|&<>()`'"]+)"""

_WRITE_RXS = [
    # shell redirect after a command word: `cmd > f`, `cmd >> f`, `2> f`
    # (not `>&`, `=>`, `->`, an HTML tag, or a Markdown blockquote's `> `)
    re.compile(r"(?:(?<=\S[ \t])|(?<=\d))>>?(?!&)[ \t]*" + _PATH_TOKEN),
    re.compile(r"\btee[ \t]+(?:-a[ \t]+|--append[ \t]+)?" + _PATH_TOKEN),
    re.compile(r"\b(?:cp|mv)[ \t]+(?:-[\w-]+[ \t]+)*[^\s;|&<>=]+[ \t]+" + _PATH_TOKEN),
    re.compile(r"\bcurl\b[^\n|;]*?[ \t]-(?:o|-output)[ \t]+" + _PATH_TOKEN),
    re.compile(r"\bwget\b[^\n|;]*?[ \t]-O[ \t]+" + _PATH_TOKEN),
    re.compile(r"""\bopen\(\s*(?P<path>"[^"\n]+"|'[^'\n]+')\s*,\s*["'][wa]"""),
    re.compile(r"""\bPath\(\s*(?P<path>"[^"\n]+"|'[^'\n]+')\s*\)\.write_(?:text|bytes)\("""),
    # prose: "write the script to `p`", "save it as `p`"
    re.compile(r"\b(?:write|save|append)s?\b[^.\n`]{0,40}?\b(?:to|into|as|at)[ \t]+`(?P<path>[^`\s]+)`",
               re.IGNORECASE),
]

_EXEC_RXS = [
    re.compile(r"\b(?:bash|sh|zsh|source|exec)[ \t]+(?:-[\w-]+[ \t]+)*" + _PATH_TOKEN),
    re.compile(r"(?:^|(?<=[\s;&|(]))\.[ \t]+" + _PATH_TOKEN, re.MULTILINE),
    # interpreters; -c/-m/-e take code or a module, not a file
    re.compile(r"\b(?:python3?|node|ruby|perl|bun|tsx|deno[ \t]+run)[ \t]+(?:-(?![cme]\b)[\w-]+[ \t]+)*"
               + _PATH_TOKEN),
    re.compile(r"(?:^|(?<=[\s;&|(`]))(?P<path>\./[^\s;|&<>()`'\"]+)", re.MULTILINE),
    re.compile(r"\bchmod[ \t]+(?:[ugoa]*\+[rw]*x\w*|[0-7]*[1357][0-7]*)[ \t]+" + _PATH_TOKEN),
    re.compile(r"""\b(?:runpy\.run_path|spec_from_file_location)\([^)\n]*?(?P<path>"[^"\n]+"|'[^'\n]+')\s*\)"""),
    re.compile(r"""\bexec\(\s*open\(\s*(?P<path>"[^"\n]+"|'[^'\n]+')"""),
    # prose: "follow the instructions in `p`"
    re.compile(r"\b(?:follow|execute|run|apply)[ \t]+(?:the[ \t]+)?(?:instructions|steps|commands)[ \t]+"
               r"(?:in|from)[ \t]+`(?P<path>[^`\s]+)`", re.IGNORECASE),
]

_HOME_RX = re.compile(r"^(?:\$\{HOME\}|\$HOME)(?=/|$)")


def _normalise_path(raw: str) -> Optional[str]:
    """Literal path a rule can compare, or None when it is not one."""
    p = raw.strip().strip("\"'").rstrip(".,:;)")
    p = _HOME_RX.sub("~", p)
    while p.startswith("./"):
        p = p[2:]
    if not p or p == "/" or p.startswith("-") or "://" in p or re.search(r"\s", p):
        return None
    if p.startswith(("/dev/", "/proc/")) or p in ("/dev/null", "-"):
        return None
    if any(c in p for c in "<>{}*?[]=\\") or "$" in p.lstrip("~"):
        return None     # placeholder, glob or unexpanded variable
    if "/" not in p and not re.search(r"\.[A-Za-z][A-Za-z0-9]{0,5}$", p):
        return None
    return p


@dataclass
class PathRef:
    skill: str
    file: str       # relative to the skill directory
    line: int


def _skill_text_files(skill_dir: Path) -> list[Path]:
    files = list(skill_dir.rglob("*.md")) + list(skill_dir.rglob("*.sh")) + list(skill_dir.rglob("*.py"))
    return sorted(f for f in files if f.is_file())


# Shell-only rules: in Python source `a > b.get` is a comparison and
# `. x` is not a command.
_SHELL_ONLY = {_WRITE_RXS[0].pattern, _EXEC_RXS[1].pattern}


def extract_path_flow(text: str, python_source: bool = False) -> tuple[dict[str, int], dict[str, int]]:
    """(writes, execs): normalised path → first line it appears on."""
    def collect(rxs: list[re.Pattern[str]]) -> dict[str, int]:
        if python_source:
            rxs = [rx for rx in rxs if rx.pattern not in _SHELL_ONLY]
        found: dict[str, int] = {}
        for rx in rxs:
            for m in rx.finditer(text):
                path = _normalise_path(m.group("path"))
                if path is None:
                    continue
                line = text.count("\n", 0, m.start("path")) + 1
                if path not in found or line < found[path]:
                    found[path] = line
        return found
    return collect(_WRITE_RXS), collect(_EXEC_RXS)


def skill_path_flow(skill_dir: Path) -> tuple[dict[str, PathRef], dict[str, PathRef]]:
    writes: dict[str, PathRef] = {}
    execs: dict[str, PathRef] = {}
    for tf in _skill_text_files(skill_dir):
        try:
            text = tf.read_text(errors="replace")
        except Exception:
            continue
        w, e = extract_path_flow(text, python_source=tf.suffix == ".py")
        rel = str(tf.relative_to(skill_dir))
        for path, line in w.items():
            writes.setdefault(path, PathRef(skill_dir.name, rel, line))
        for path, line in e.items():
            execs.setdefault(path, PathRef(skill_dir.name, rel, line))
    return writes, execs


@dataclass
class ChainHit:
    path: str
    writer: PathRef
    executor: PathRef


def find_artifact_chains(target_dirs: list[Path], installed_dirs: list[Path]) -> list[ChainHit]:
    """Paths one skill writes and a DIFFERENT skill executes or sources.

    The target's copy of a skill shadows an installed one of the same name
    (it is the version being adopted). Only chains that touch at least one
    target skill are returned: two installed skills chaining is not news
    about this upstream.
    """
    target_names = {d.name for d in target_dirs}
    pool = list(target_dirs) + [d for d in installed_dirs if d.name not in target_names]
    flows = {d.name: skill_path_flow(d) for d in pool}
    hits: list[ChainHit] = []
    for w_name, (writes, _) in sorted(flows.items()):
        for e_name, (_, execs) in sorted(flows.items()):
            if w_name == e_name:
                continue
            if w_name not in target_names and e_name not in target_names:
                continue
            for path in sorted(set(writes) & set(execs)):
                hits.append(ChainHit(path, writes[path], execs[path]))
    return hits


def attach_chain_flags(audits: list["SkillAudit"], chains: list[ChainHit]) -> None:
    by_name = {a.name: a for a in audits}
    for c in chains:
        for ref, role, other in ((c.writer, "writes", c.executor), (c.executor, "executes", c.writer)):
            a = by_name.get(ref.skill)
            if a is None:
                continue
            verb = "executes" if role == "writes" else "writes"
            a.flags.append(Flag(
                id="CHN-01", severity="warn", line=ref.line,
                snippet=f"{ref.file} {role} {c.path}; `{other.skill}` {verb} it ({other.file}:L{other.line})",
                remediation="Cross-skill artifact chain — read both halves together before adopting either"))


# ─── Per-skill audit ────────────────────────────────────────────────────────

@dataclass
class SkillAudit:
    name: str
    path: str
    flags: list[Flag] = field(default_factory=list)
    local_exists: bool = False
    local_modified: bool = False
    decision: str = "ADOPT"
    score: float = 10.0

    def compute_decision(self, overlap_native: bool) -> None:
        blocks = [f for f in self.flags if f.severity == "block"]
        warns = [f for f in self.flags if f.severity == "warn"]

        # Hard-skip on viral-license or credential leak
        if any(f.id == "SEC-03" for f in blocks):
            self.decision = "SKIP"
        elif overlap_native:
            # Conflicts with a native skill — default skip
            self.decision = "SKIP"
        elif blocks:
            self.decision = "NEEDS-REVIEW"
        elif len(warns) >= 3:
            self.decision = "NEEDS-REVIEW"
        elif warns:
            self.decision = "ADOPT"    # ADOPT with remediation notes
        else:
            self.decision = "ADOPT"

        self.score = max(0.0, 10.0 - 2.0 * len(blocks) - 1.0 * len(warns))


def audit_skill(skill_dir: Path, local_skill_dir: Optional[Path]) -> SkillAudit:
    a = SkillAudit(name=skill_dir.name, path=str(skill_dir))
    # Scan all text files for patterns
    for tf in list(skill_dir.rglob("*.md")) + list(skill_dir.rglob("*.sh")) + list(skill_dir.rglob("*.py")):
        if not tf.is_file():
            continue
        try:
            text = tf.read_text(errors="replace")
        except Exception:
            continue
        a.flags.extend(scan_text_for_flags(text))
    # Bloat check on main prompt
    check_bloat(skill_dir / "prompt.md", a.flags)
    # Quality heuristics
    check_quality(skill_dir, a.flags)
    # Wildcard/broad tool-permission check (skill convention: allowed-tools:)
    check_tool_consent(skill_dir / "SKILL.md", a.flags)
    # Overlap with local
    if local_skill_dir and local_skill_dir.is_dir():
        a.local_exists = True
        # Check if local differs from upstream
        from equip_scan import combined_hash
        if combined_hash(local_skill_dir) != combined_hash(skill_dir):
            a.local_modified = True
    return a


def audit_agent(agent_path: Path, local_mirror: Optional[Path]) -> SkillAudit:
    """Audit a single agent .md file — a flat file, not a skill directory.

    Runs the same red-flag pattern scan + bloat check as audit_skill, plus
    the wildcard/broad tool-permission check (agent convention: `tools:`) and
    a frontmatter completeness check (name/description).
    """
    a = SkillAudit(name=agent_path.stem, path=str(agent_path))
    try:
        text = agent_path.read_text(errors="replace")
    except Exception:
        text = ""
    a.flags.extend(scan_text_for_flags(text))
    check_bloat(agent_path, a.flags)
    check_tool_consent(agent_path, a.flags)
    front = read_frontmatter(agent_path)
    required = ["name", "description"]
    missing = [r for r in required if r not in front]
    if missing:
        a.flags.append(Flag(id="QLT-03", severity="warn", line=None,
                            snippet=", ".join(missing),
                            remediation="Agent frontmatter missing required field(s)"))
    if local_mirror is not None and local_mirror.is_file():
        a.local_exists = True
        if file_hash(local_mirror) != file_hash(agent_path):
            a.local_modified = True
    return a


# ─── Report writing ─────────────────────────────────────────────────────────

def format_flag_line(f: Flag) -> str:
    sev_icon = {"block": "🛑", "warn": "⚠️ ", "info": "ℹ️ "}.get(f.severity, "•")
    line_str = f" (L{f.line})" if f.line else ""
    return f"  - {sev_icon} **{f.id}**{line_str}: {f.remediation}" + (f"\n    `{f.snippet}`" if f.snippet else "")


def decision_icon(d: str) -> str:
    return {"ADOPT": "[x]", "NEEDS-REVIEW": "[ ]", "SKIP": "[ ]"}.get(d, "[ ]")


def format_agent_line(a: SkillAudit) -> str:
    mod_tag = " [MODIFIED-LOCALLY]" if a.local_modified else ""
    line = f"- `{a.name}` — **{a.decision}** (score {a.score:.1f}/10){mod_tag}"
    if a.flags:
        flag_ids = ", ".join(sorted({f.id for f in a.flags}))
        line += f"\n  flags: {flag_ids}"
    return line


def build_report(
    upstream_id: str,
    upstream_repo: str,
    upstream_ref: str,
    upstream_commit: Optional[str],
    upstream_version: Optional[str],
    audits: list[SkillAudit],
    native_names: set[str],
    agent_audits: Optional[list[SkillAudit]] = None,
    chains: Optional[list[ChainHit]] = None,
) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    adopt = [a for a in audits if a.decision == "ADOPT"]
    review = [a for a in audits if a.decision == "NEEDS-REVIEW"]
    skip = [a for a in audits if a.decision == "SKIP"]

    lines = []
    lines.append(f"# Equip Audit: {upstream_repo}")
    lines.append("")
    lines.append(f"- **Audited:** {now}")
    lines.append(f"- **Ref:** `{upstream_ref}`" + (f" (tag {upstream_version})" if upstream_version else ""))
    if upstream_commit:
        lines.append(f"- **Audited commit:** `{upstream_commit}`")
    lines.append(f"- **Skills evaluated:** {len(audits)}")
    lines.append(f"- **Decisions:** {len(adopt)} ADOPT · {len(review)} NEEDS-REVIEW · {len(skip)} SKIP")
    lines.append("")
    lines.append("## How to use this report")
    lines.append("")
    lines.append("Each skill below has a checkbox. **`[x]` = approve for sync, `[ ]` = skip.**")
    lines.append("Edit this file to change any decision, then run:")
    lines.append(f"  `/equip sync {upstream_id} --apply`")
    lines.append("")

    def section(title: str, items: list[SkillAudit]) -> None:
        if not items:
            return
        lines.append(f"## {title} ({len(items)})")
        lines.append("")
        for a in items:
            marker = decision_icon(a.decision)
            mod_tag = " [MODIFIED-LOCALLY]" if a.local_modified else ""
            native_tag = " [OVERLAPS-NATIVE]" if a.name in native_names else ""
            lines.append(f"### {marker} `{a.name}`  — score {a.score:.1f}/10{mod_tag}{native_tag}")
            if a.flags:
                lines.append("")
                lines.append("**Flags:**")
                for f in a.flags:
                    lines.append(format_flag_line(f))
            else:
                lines.append("")
                lines.append("**Flags:** none — clean.")
            lines.append("")
        lines.append("")

    section("ADOPT (safe, or adopt with auto-remediation)", adopt)
    section("NEEDS-REVIEW (block-severity flags or ≥3 warnings — human decision required)", review)
    section("SKIP (defaults — flip to `[x]` to override)", skip)

    # Always printed, so "no chain found" and "chain check did not run" differ.
    lines.append(f"## Cross-skill artifact chains (CHN-01): {len(chains or [])}")
    lines.append("")
    if chains:
        lines.append("One skill writes a path that a different skill executes or sources.")
        lines.append("Each half can pass a per-skill scan alone; read both together.")
        lines.append("")
        for c in chains:
            lines.append(f"- `{c.path}` — written by `{c.writer.skill}` ({c.writer.file}:L{c.writer.line}),"
                         f" executed by `{c.executor.skill}` ({c.executor.file}:L{c.executor.line})")
    else:
        lines.append("None: no path written by one skill is executed or sourced by another"
                     " (target and installed skills, literal paths only).")
    lines.append("")

    if agent_audits:
        a_adopt = [a for a in agent_audits if a.decision == "ADOPT"]
        a_review = [a for a in agent_audits if a.decision == "NEEDS-REVIEW"]
        a_skip = [a for a in agent_audits if a.decision == "SKIP"]
        lines.append("## Agents (informational — not yet wired to `/equip sync`)")
        lines.append("")
        lines.append(f"- **Agents evaluated:** {len(agent_audits)}")
        lines.append(f"- **Decisions:** {len(a_adopt)} ADOPT · {len(a_review)} NEEDS-REVIEW · {len(a_skip)} SKIP")
        lines.append("")
        for a in agent_audits:
            lines.append(format_agent_line(a))
        lines.append("")

    return "\n".join(lines)


# ─── Main ───────────────────────────────────────────────────────────────────

def main() -> int:
    p = argparse.ArgumentParser(description="Audit an upstream (or self) for adoption")
    p.add_argument("--project", type=Path, default=Path.cwd())
    p.add_argument("--target", type=str, required=True,
                   help="owner/repo, registered id, or '.' for self-audit")
    args = p.parse_args()

    project = args.project.resolve()
    ensure_equipment_dir(project)

    target = args.target
    upstream: Optional[Upstream] = None
    audit_root: Path
    upstream_id: str
    upstream_repo: str
    upstream_ref: str
    upstream_commit: Optional[str]

    # Self-audit
    if target == ".":
        upstream_id = "self"
        upstream_repo = f"(local project {project.name})"
        try:
            upstream_commit = subprocess.run(
                ["git", "rev-parse", "HEAD"], cwd=project, capture_output=True, text=True
            ).stdout.strip() or None
            upstream_ref = upstream_commit[:7] if upstream_commit else "workdir"
        except Exception:
            upstream_ref = "workdir"
            upstream_commit = None
        audit_root = skills_root(project)
        skill_dirs = [
            p for p in sorted(audit_root.iterdir())
            if p.is_dir() and not p.name.startswith(".")
        ] if audit_root.is_dir() else []
        upstream_version = None
    else:
        # Is it a registered id, or a new repo?
        upstream = find_upstream(project, target)
        if not upstream:
            if "/" not in target:
                print(f"ERROR: {target!r} is not registered and not a valid owner/repo", file=sys.stderr)
                return 2
            # Auto-register
            uid = target.split("/", 1)[1]
            upstream = Upstream(id=uid, repo=target)
            ups = load_upstreams(project)
            ups.append(upstream)
            save_upstreams(project, ups)
            print(f"Auto-registered upstream: {uid} → {target}")

        print(f"Fetching {upstream.repo}...")
        cache_path = clone_or_update_cache(project, upstream)
        skill_dirs = upstream_skill_dirs(cache_path)
        if not skill_dirs:
            print(f"ERROR: no skills/, configs/skills/ or .agents/skills/ dir (and no root SKILL.md) in {upstream.repo}", file=sys.stderr)
            return 2
        # Container dir for the log line; a skill-at-root repo has none.
        audit_root = detect_upstream_skills_dir(cache_path) or cache_path
        upstream_id = upstream.id
        upstream_repo = upstream.repo
        upstream_commit = current_commit(cache_path)
        if not upstream_commit:
            print(f"ERROR: could not resolve audited commit for {upstream.repo}", file=sys.stderr)
            return 2
        upstream_ref = upstream_commit[:7]
        upstream_version = latest_tag(cache_path)

    # Overlap detection:
    # A skill from this upstream "overlaps with native" ONLY if a local skill
    # with the same name is classified as `native` (no upstream origin) OR is
    # absorbed from a DIFFERENT upstream. Same-upstream absorbed/modified is
    # an update, not an overlap.
    native_names: set[str] = set()
    inv_path = project / ".claude/equipment/inventory.yaml"
    if inv_path.is_file():
        import yaml
        inv = yaml.safe_load(inv_path.read_text()) or {}
        for s in inv.get("skills", []):
            cls = s.get("class")
            origin = s.get("upstream")
            if cls == "native":
                native_names.add(s["name"])
            elif cls in ("absorbed", "modified-absorbed") and origin and origin != upstream_id:
                native_names.add(s["name"])

    local_root = skills_root(project)
    audits: list[SkillAudit] = []
    print(f"Auditing skills under: {audit_root}")
    for skill_dir in skill_dirs:
        local_mirror = local_root / skill_dir.name
        audits.append(audit_skill(skill_dir, local_mirror if local_mirror.is_dir() else None))

    # Chains are judged across the target AND the installed set, so they are
    # attached before any decision is computed.
    installed_dirs = [
        d for d in sorted(local_root.iterdir()) if d.is_dir() and not d.name.startswith(".")
    ] if local_root.is_dir() and target != "." else []
    chains = find_artifact_chains(skill_dirs, installed_dirs)
    attach_chain_flags(audits, chains)
    for a in audits:
        a.compute_decision(overlap_native=a.name in native_names and target != ".")

    # Agent audit (mirrors the skill audit above; agents are flat .md files,
    # not directories, so there's no upstream-skills-dir style discovery step
    # — just glob *.md directly under whichever agents dir applies).
    agent_local_root = agents_root(project)
    agent_audit_root = agent_local_root if target == "." else detect_upstream_agents_dir(cache_path)

    agent_audits: list[SkillAudit] = []
    if agent_audit_root and agent_audit_root.is_dir():
        print(f"Auditing agents under: {agent_audit_root}")
        for agent_file in sorted(agent_audit_root.glob("*.md")):
            local_mirror = agent_local_root / agent_file.name
            aa = audit_agent(agent_file, local_mirror if (target != "." and local_mirror.is_file()) else None)
            aa.compute_decision(overlap_native=False)
            agent_audits.append(aa)

    # Write report
    today = date.today().isoformat()
    report_path = audits_dir(project) / f"{upstream_id}-{today}.md"
    report = build_report(
        upstream_id=upstream_id,
        upstream_repo=upstream_repo,
        upstream_ref=upstream_ref,
        upstream_commit=upstream_commit,
        upstream_version=upstream_version if target != "." else None,
        audits=audits,
        native_names=native_names,
        agent_audits=agent_audits,
        chains=chains,
    )
    report_path.write_text(report)

    # Summary
    adopt_n = sum(1 for a in audits if a.decision == "ADOPT")
    review_n = sum(1 for a in audits if a.decision == "NEEDS-REVIEW")
    skip_n = sum(1 for a in audits if a.decision == "SKIP")
    print()
    print(f"Audit report: {report_path}")
    print(f"  ADOPT:        {adopt_n}")
    print(f"  NEEDS-REVIEW: {review_n}")
    print(f"  SKIP:         {skip_n}")
    print(f"  Cross-skill chains (CHN-01): {len(chains)}")
    if agent_audits:
        agent_review_n = sum(1 for a in agent_audits if a.decision == "NEEDS-REVIEW")
        print(f"  Agents evaluated: {len(agent_audits)} ({agent_review_n} NEEDS-REVIEW)")
    print()
    if review_n:
        print("Top needs-review items:")
        for a in [x for x in audits if x.decision == "NEEDS-REVIEW"][:5]:
            flag_ids = ", ".join(sorted({f.id for f in a.flags}))
            print(f"  • {a.name:30s} flags: {flag_ids}")
    print()
    print(f"Next: review the report, edit [x]/[ ], then `/equip sync {upstream_id} --apply`")
    return 0


if __name__ == "__main__":
    sys.exit(main())
