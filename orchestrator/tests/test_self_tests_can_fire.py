"""Ask every --self-test whether it can still go red.

This repository has now shipped SIX instruments that could not fire, and the
failure mode is always the same: a clean run and a broken run print the same
sentence, so the gate reads as evidence while measuring nothing.

  red-phase-audit.py     reported 0% because the harness could not fire
  workflow-scorecard.py  matched the `>/` of `2>/dev/null`, so every session
                         reported zero polls and it read as discipline; its
                         main mode had no self-test at all until 2026-10-23
  check-skill-contracts  accepted the bare word, and flag names are common
                         English, so /brief passed with its --all handling gone
  generate_hero.py       `for lic in (...): assert lic not in SAFE_LICENSES` is
                         vacuously true when the tuple is EMPTY — deleting the
                         entire licence allowlist still printed PASSED
  cognitive_load.py      fenced its fixture under a heading the fixture already
                         contained, so it asserted on an empty section
  check-sibling-facts    exercised only the extractor; three mutations of the
                         survivor search all left it green

Each entry below removes ONE guard and requires the script's own --self-test to
notice. A mutation that stays green is not a style complaint: it names a
property the instrument claims and does not check.

Adding a self-test to a script means adding its mutations here, or in
can_fire/<script>.py beside this file (see "Per-script mutation files").
"""

from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]

# ─── Restore journal for in-place mutations ───
# A mutation is written into the real script (a self-test may re-enter it by module name, as workflow-scorecard.py
# imports scorecard_ledger, so a sibling copy is not the same program). The original goes to JOURNAL first; a run that
# is killed between the write and the restore (a CI step timeout, 2026-11-04: artifact-lint.py was left with
# `if missing_head:` -> `if False:`, and the next run failed on a "moved" anchor and a broken self-test) leaves the
# journal entry, and the next run restores it here, at import, before any anchor is read. .gitignore keeps it out.
JOURNAL = REPO / ".self-test-mutation"


def _restore_journal(journal: Path = JOURNAL, repo: Path = REPO) -> list[str]:
    """Put back every original a killed run left in the journal; returns the restored relative paths."""
    restored = []
    for orig in sorted(journal.rglob("*.orig")) if journal.is_dir() else []:
        rel = orig.relative_to(journal).with_suffix("")
        (repo / rel).write_bytes(orig.read_bytes())
        orig.unlink()
        restored.append(str(rel))
    return restored


RESTORED_AT_IMPORT = _restore_journal()

# workflow-scorecard.py's three verdict blocks, verbatim, so one mutation can
# reorder them. Spelled out rather than sliced from the file: an anchor that
# moves must fail loudly here, not silently match something else.
_SCORECARD_STRAGGLER = (
    '    if stats["outlived_frac"] >= _OUTLIVED_FLAG:\n'
    "        found.append(\n"
    '            f"straggler, pipeline() or finer units — one agent outlived its "\n'
    "            f\"siblings for {stats['outlived_frac'] * 100:.0f}% of the makespan\"\n"
    "        )\n"
)
_SCORECARD_SERIAL = (
    '    if stats["serial_frac"] >= _SERIAL_FLAG:\n'
    '        stage = stats.get("longest_serial") or {}\n'
    "        found.append(\n"
    "            f\"serial stage {stage.get('name', '?')} alone \"\n"
    "            f\"{stage.get('alone_s', 0.0) / 60:.0f} min, shorten or overlap it\"\n"
    "        )\n"
)
_SCORECARD_LOW_UTIL = (
    '    if stats["util_vs_peak"] < _UTIL_FLOOR:\n'
    "        found.append(\n"
    "            f\"low util, not enough queued work to keep the {stats['peak']} \"\n"
    '            f"slots it reached busy"\n'
    "        )\n"
)

# script -> [(what the mutation removes, exact source before, exact source after)]
MUTATIONS: dict[str, list[tuple[str, str, str]]] = {
    "configs/scripts/check-sibling-facts.py": [
        ("the per-fact exemption becomes global",
         "if rel in wanted[fact]:",
         "if rel in {f for fs in wanted.values() for f in fs}:"),
        ("the word boundary around a fact",
         'probes = {fact: re.compile(r"(?<![\\w-])" + re.escape(fact) + r"(?![\\w-])", re.I)',
         "probes = {fact: re.compile(re.escape(fact))"),
        ("case-insensitive survivor search",
         're.escape(fact) + r"(?![\\w-])", re.I)',
         're.escape(fact) + r"(?![\\w-])")'),
        ("the git failure check",
         "if proc.returncode:",
         "if False:"),
        ("the diff's own additions are chased again",
         'if fact in added.get(f, ""):',
         "if False:"),
        ("a deleted file inherits the previous file's name",
         'current = tail[2:] if tail.startswith("b/") else ""',
         'current = tail[2:] if tail.startswith("b/") else current'),
        ("REPO is the script's own checkout, not the caller's repository",
         "REPO = _caller_repo()\n",
         "REPO = Path(__file__).resolve().parents[2]\n"),
        ("cwd instead of the caller's git top level",
         "    return Path(out).resolve()\n",
         "    return where.resolve()\n"),
        ("outside any repository, fall back to the script's own checkout",
         "    if proc.returncode or not out:\n        return where.resolve()\n",
         "    if proc.returncode or not out:\n        return Path(__file__).resolve().parents[2]\n"),
        ("the tree is walked on disk again, into nested linked worktrees",
         'return [rel for rel in out.split("\\0") if rel]',
         'return [str(p.relative_to(REPO)) for p in REPO.rglob("*")]'),
        ("not a git repository gets the shallow-clone advice",
         'if "not a git repository" in str(exc).lower():',
         "if False:"),
    ],
    "configs/scripts/blog/cognitive_load.py": [
        ("noise stripping before the section split",
         "rows = measure(split_sections(strip_noise(text)), jargon)",
         "rows = measure(split_sections(text), jargon)"),
        ("CJK from the word pattern",
         '_WORD_RE = re.compile(r"[A-Za-z][A-Za-z\'’-]*|[\\u4e00-\\u9fff\\u3040-\\u30ff]")',
         '_WORD_RE = re.compile(r"[A-Za-z][A-Za-z\'’-]*")'),
        ("word boundaries from the jargon match",
         'present = {term for term in jargon\n                   if re.search(r"(?<![\\w-])" + re.escape(term) + r"(?![\\w-])", lowered)}',
         "present = {term for term in jargon if term in lowered}"),
        ("the fenced-code stripper",
         'text = re.sub(r"```.*?```", " ", text, flags=re.S)',
         "text = text"),
        ("the short-section floor",
         "if count < MIN_SCORABLE_WORDS:",
         "if False:"),
    ],
    "configs/scripts/load_untrusted_root.py": [
        ("symlink refusal",
         'flags = os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOFOLLOW", 0)',
         "flags = os.O_RDONLY | os.O_NONBLOCK"),
        ("nonce freshness",
         "nonce = nonce or secrets.token_hex(16)",
         'nonce = nonce or "a" * 32'),
        ("the size cap",
         "if st.st_size > max_bytes:",
         "if False:"),
        ("the regular-file check",
         "if not _stat.S_ISREG(st.st_mode):",
         "if False:"),
        ("the strong injection patterns",
         "    strong = [src for src, rx in _STRONG_RX if rx.search(text)]",
         "    strong = []"),
        ("the whitespace bound on the system: pattern",
         r'r"^[ \t]{0,8}(?:system|assistant)\s*:",',
         r'r"^\s*(?:system|assistant)\s*:",'),
    ],
    "configs/scripts/blog/lint_prose.py": [
        ("the capsule-opener set the spec names",
         'TRANSITION_WORDS = sorted(CAPSULE_OPENERS | {t.lower() for t in TRANSITION_WORDS',
         'TRANSITION_WORDS = sorted(set() | {t.lower() for t in TRANSITION_WORDS'),
        ("re.MULTILINE from the key-insight tell",
         "    re.I | re.M,   # without re.M, `^` meant start-of-DOCUMENT, so the tell was",
         "    re.I,          # without re.M, `^` meant start-of-DOCUMENT, so the tell was"),
        ("paragraph-scoped Here counting",
         'heres = sum(1 for para in re.split(r"\\n\\s*\\n", prose)',
         'heres = sum(1 for para in re.split(r"\\n", prose)'),
        ("the listicle precondition",
         "if first_list and listicle:",
         "if first_list:"),
        ("three signals leave the advisory bucket",
         'ADVISORY = {\n    "paragraph_shape_flatness",\n    "paragraph_sentence_flatness",\n    "opening_word_repetition",\n    "symmetric_list_bloat",\n}',
         'ADVISORY = {\n    "symmetric_list_bloat",\n}'),
    ],
    "configs/scripts/blog/blog_render.py": [
        ("entity resolution before counting words",
         "    text = _html.unescape(text)",
         "    text = text"),
        ("fence awareness in the h1 strip",
         'elif not fenced and not dropped and re.match(r"#\\s+\\S", stripped):',
         'elif not dropped and re.match(r"#\\s+\\S", stripped):'),
        ("single-escaping of link URLs",
         "lambda m: f'<a href=\"{m.group(2)}\">{m.group(1)}</a>', out)",
         "lambda m: f'<a href=\"{_html.escape(m.group(2), quote=True)}\">{m.group(1)}</a>', out)"),
        ("fence detection in the fallback converter",
         'if line.startswith("```") or line.startswith("~~~"):',
         'if line.startswith("\\u0000"):'),
        ("the nested-list warning",
         '"nested list": re.compile(r"^(?:\\t| {2,})(?:[-*+]|\\d+[.)])\\s+", re.M),',
         '"nested list": re.compile(r"^(?:\\t| {99,})(?:[-*+]|\\d+[.)])\\s+", re.M),'),
    ],
    "configs/scripts/blog/blog_preflight.py": [
        ("CJK from the word pattern Gate 5 audits",
         '_WORD_RE = re.compile(r"[A-Za-z][A-Za-z\'’-]*|[\\u4e00-\\u9fff\\u3040-\\u30ff]")',
         '_WORD_RE = re.compile(r"[A-Za-z][A-Za-z\'’-]*")'),
        ("the mandatory-agent check",
         "        return _blocked(\"1 capability discovery\",",
         "        return _passed(\"1 capability discovery\","),
        ("the hero requirement",
         'missing.append("hero image (" + "/".join(HERO_NAMES) + ")")',
         "pass"),
        ("the BLOCKING: true branch",
         'if verdict.lower() == "true":',
         "if False:"),
        ("the canonical requirement",
         "problems.append(\"<link rel=canonical> is not set\")",
         "pass"),
        ("the og:image requirement",
         'problems.append("og:image is not set — the social-preview asset is load-bearing")',
         "pass"),
        ("the halt-on-first-block rule",
         'if results[-1]["status"] == "block":',
         "if False:"),
        ("JSON-LD required-field validation",
         'problems.append(f"BlogPosting is missing required field {field!r}")',
         "pass"),
    ],
    "configs/scripts/blog/generate_hero.py": [
        ("the GIF refusal",
         'if ctype == "image/gif":',
         "if False:"),
        ("the licence allowlist",
         'SAFE_LICENSES = ("cc0", "pdm", "by", "by-sa")',
         "SAFE_LICENSES = ()"),
        ("non-commercial licences enter the allowlist",
         'SAFE_LICENSES = ("cc0", "pdm", "by", "by-sa")',
         'SAFE_LICENSES = ("cc0", "pdm", "by", "by-sa", "by-nc")'),
        ("aspect-ratio weighting",
         "fit = max(0.0, 1.0 - abs(ratio - TARGET_RATIO) / TARGET_RATIO)",
         "fit = 1.0"),
        ("relevance weighting",
         "relevance = hits / max(len(query_terms), 1)",
         "relevance = 1.0"),
        ("source authority",
         'authority = next((v for k, v in SOURCE_AUTHORITY.items() if k in provider), 0.6)',
         "authority = 1.0"),
        ("query relaxation",
         "    for i in range(len(terms)):",
         "    for i in range(1):"),
        ("stopword filtering in the query",
         "if w not in STOPWORDS and len(w) > 2]",
         "if len(w) > 2]"),
    ],
    # The four below were the entire `known_gap` until 2026-09-15: every script
    # CI runs under the banner "can the harness go red?", exempted from the file
    # that asks exactly that. Two of them needed work before a mutation could
    # reach them, and both gaps were in the guard that mattered most.
    "configs/scripts/red-phase-audit.py": [
        ("the requirement that the added test PASSED at its base commit",
         "fired = total > 0 and passed > 0",
         "fired = total > 0"),
        ("the fire decision entirely",
         "fired = total > 0 and passed > 0",
         "fired = False"),
        # These two guards are the reason the script is trustworthy: its first
        # version passed an unrecognised argument to pytest, so every commit
        # reported 0 passed and the 0% fire rate read as good news. Inline in
        # run_at_base they were unreachable from --self-test and BOTH could be
        # deleted with it staying green. classify_pytest_output() exists so the
        # self-test can drive them directly.
        ("the pytest usage-error guard",
         'if "unrecognized arguments" in out or "usage:" in out.lower()[:400]:',
         "if False:"),
        ("the no-result-line guard",
         'if not re.search(r"\\d+ (passed|failed|error|skipped)", out):',
         "if False:"),
        ("the healthy-run passed-count parse",
         'm_pass = re.search(r"(\\d+) passed", out)',
         "m_pass = None"),
    ],
    "configs/scripts/workflow-scorecard.py": [
        ("the run lost its launch shape", 'stats["shape"] = by_lead[lead].get(directory.name, "unknown")',
         'stats["shape"] = "unknown"'),
        ("the repeat requirement — the FIRST status read becomes a poll",
         "if seen[key] > 1:",
         "if seen[key] > 0:"),
        ("the poll counter",
         "polls += 1",
         "polls += 0"),
        # The main mode had NO self-test until 2026-10-23: `== 99` on the
        # lone-agent check and `if False:` on the straggler verdict both still
        # printed PASSED. Everything below goes through scan_workflow().
        ("per-message usage keying — each record counted as an API call (the 1.9x double count)",
         'key = message.get("id") or f"record-{number}"',
         'key = f"record-{number}"'),
        ("output as the max over one message's records — streamed partials summed",
         'call.output = max(call.output, usage.get("output_tokens") or 0)',
         'call.output += usage.get("output_tokens") or 0'),
        ("the running-set check that credits lone time to an agent",
         "if len(running) == 1:",
         "if len(running) == 99:"),
        ("the serial/outlived test — every lone agent called a straggler",
         'kind = "outlived" if overlapped else "serial"',
         'kind = "outlived"'),
        ("the verdict order — straggler listed after low util",
         _SCORECARD_STRAGGLER + _SCORECARD_SERIAL + _SCORECARD_LOW_UTIL,
         _SCORECARD_SERIAL + _SCORECARD_LOW_UTIL + _SCORECARD_STRAGGLER),
        ("every verdict that holds — only the first one kept",
         "        return found\n",
         "        return found[:1]\n"),
        # The thresholds are held from both sides by the wf_edge_hit run (exactly
        # 0.15 and 0.25) and wf_edge_miss (0.145 and 0.245). Bracketing them
        # loosely let 0.10, 0.16, 0.01 and 0.45 all stay green.
        ("the 0.15 straggler threshold, raised — an outlived share of exactly 15% goes unflagged",
         "_OUTLIVED_FLAG = 0.15",
         "_OUTLIVED_FLAG = 0.16"),
        ("the 0.15 straggler threshold, lowered — a 14.5% outlived share gets flagged",
         "_OUTLIVED_FLAG = 0.15",
         "_OUTLIVED_FLAG = 0.14"),
        ("the straggler threshold is inclusive (outlived >= 0.15)",
         'if stats["outlived_frac"] >= _OUTLIVED_FLAG:',
         'if stats["outlived_frac"] > _OUTLIVED_FLAG:'),
        ("the 0.25 serial threshold, raised — a serial share of exactly 25% goes unflagged",
         "_SERIAL_FLAG = 0.25",
         "_SERIAL_FLAG = 0.26"),
        ("the 0.25 serial threshold, lowered — a 24.5% serial share gets flagged",
         "_SERIAL_FLAG = 0.25",
         "_SERIAL_FLAG = 0.24"),
        ("the serial threshold is inclusive (serial >= 0.25)",
         'if stats["serial_frac"] >= _SERIAL_FLAG:',
         'if stats["serial_frac"] > _SERIAL_FLAG:'),
        ("the 0.55 util floor, lowered — a run at 53% of its peak reads as busy",
         "_UTIL_FLOOR = 0.55",
         "_UTIL_FLOOR = 0.5"),
        # The advice is the point of the verdict. Comparing only the text before
        # the first comma let both of these stay green.
        ("the straggler advice — pipeline() or finer units",
         'f"straggler, pipeline() or finer units — one agent outlived its "',
         'f"straggler, add more agents — one agent outlived its "'),
        ("the serial-stage advice — the misdiagnosis item (2) removed, put back",
         "f\"{stage.get('alone_s', 0.0) / 60:.0f} min, shorten or overlap it\"",
         "f\"{stage.get('alone_s', 0.0) / 60:.0f} min, use pipeline()\""),
        ("null cost for an unknown model — it is priced at zero instead",
         "return None  # unpriced, never a guess",
         "return 0.0  # unpriced, never a guess"),
        ("a sequential run gets that verdict alone",
         'if stats["peak"] <= 1:',
         "if False:"),
        ("ends before starts at one instant — back-to-back agents counted as concurrent",
         "events.sort(key=lambda event: (event[0], event[1]))",
         "events.sort(key=lambda event: (event[0], -event[1]))"),
        ("the cache-TTL gap in the long-gap miss share",
         "gap > _CACHE_TTL_S",
         "gap > 10 * _CACHE_TTL_S"),
        ("a failed agent's outcome",
         'entry["outcome"] = "failed"',
         'entry["outcome"] = "ok"'),
        ("a null result — the silent usage-limit null reads as ok",
         'entry["outcome"] = "ok" if result is not None else "null result"',
         'entry["outcome"] = "ok"'),
        ("meta.json's label wins over the journal's",
         'run.label = meta.get("description") or entry.get("label")',
         'run.label = entry.get("label") or meta.get("description")'),
        ("the <synthetic> exclusion — a usage-limit notice counted as an API call",
         'if message.get("model") == _SYNTHETIC:',
         "if False:"),
        ("fast mode priced as null — it would be billed at standard rates",
         'if not model or speed not in (None, "standard"):',
         "if not model:"),
        ("the dated-snapshot strip — a dated Haiku 4.5 snapshot id goes unpriced",
         'return _RATES.get(_SNAPSHOT_DATE.sub("", model.replace("[1m]", "")))',
         'return _RATES.get(model.replace("[1m]", ""))'),
        ("1-hour cache writes at their own rate — priced as 5-minute writes",
         'self.write_1h = (split.get("ephemeral_1h_input_tokens") or 0) if isinstance(split, dict) else 0',
         "self.write_1h = 0"),
        ("the 20k context floor of a long-gap cache miss",
         "and context > _MISS_MIN_CONTEXT",
         "and context > 0"),
        ("the half-rewritten condition of a long-gap cache miss",
         "and call.cache_create > _MISS_SHARE * context",
         "and True"),
        # The table and the summary are rendered by the self-test too.
        ("the straggler line names the agent credited with the outlived time",
         "f\"{pad} straggler: {top['name']}{phase} ran alone",
         "f\"{pad} straggler: {row['slowest_tag']}{phase} ran alone"),
        ("Largest tail names the agent credited with the outlived time",
         'culprit = (worst["top_outlived"] or {}).get("name", "one agent")',
         'culprit = worst["slowest_tag"]'),
        ("Largest tail ranks only flagged runs — an unflagged one used to suppress the line",
         'flagged = [r for r in parallel_rows if r["outlived_frac"] >= _OUTLIVED_FLAG]',
         "flagged = parallel_rows"),
        ("Largest tail ranks by minutes lost, not by fraction",
         'worst = max(flagged, key=lambda r: r["makespan_s"] * r["outlived_frac"])',
         'worst = max(flagged, key=lambda r: r["outlived_frac"])'),
        ("the Longest serial stage line",
         'staged = [r for r in parallel_rows if r["longest_serial"]]',
         "staged = []"),
        ("Longest serial stage picks the longest",
         "longest = max(staged,",
         "longest = min(staged,"),
        # The ledger and outcome checks live in scorecard_ledger.py and drive
        # main(). These remove the call from main() itself, which a check that
        # called record_ledger() directly would never see.
        ("main() records the ledger — --ledger falls through to the table",
         "    if args.ledger is not None:\n",
         "    if False:\n"),
        ("main() emits the outcome windows — --outcome falls through to the table",
         "    if args.outcome:\n        return emit_outcomes(scanned)",
         "    if False:\n        return emit_outcomes(scanned)"),
        ("main() reads the ledger back — --ledger-summary falls through to a scan",
         "    if args.ledger_summary is not None:\n",
         "    if False:\n"),
        ("the summary's flags are the verdicts' thresholds, passed from one place",
         "args.json, _OUTLIVED_FLAG, _UTIL_FLOOR)",
         "args.json, 0.25, _UTIL_FLOOR)"),
        ("--recorded-before without --ledger-summary is refused, not ignored",
         "    if args.recorded_before is not None and args.ledger_summary is None:\n        parser.error(",
         "    if False:\n        parser.error("),
    ],
    # The transcript reader workflow-scorecard.py and scorecard_ledger.py
    # import, split out on 2026-11-06 with default_roots() and config_dir().
    # Its --self-test runs the self-tests of the scripts that import it; what
    # it does on its own is pinned by test_transcripts.py.
    "configs/scripts/transcripts.py": [
        ("the scan reads the config dir it writes the ledger into",
         "    if all(configured.resolve() != root.resolve() for root in roots):\n        roots.append(configured)",
         "    if False:\n        roots.append(configured)"),
        # config_dir() moved here from scorecard_ledger.py with these two.
        ("CLAUDE_CONFIG_DIR is honoured — the ledger lands in ~/.claude",
         'override = os.environ.get("CLAUDE_CONFIG_DIR", "")',
         'override = ""'),
        ("an empty CLAUDE_CONFIG_DIR means ~/.claude, not the working directory",
         "return Path(override).expanduser() if override else Path.home() / \".claude\"",
         "return Path(override).expanduser() if override is not None else Path.home() / \".claude\""),
        # Both stayed green while workflow-scorecard.py was the only consumer;
        # keep-sessions.py's self-test reads a second profile and a record
        # holding U+2028, so each turns it red.
        ("every profile's projects/ is a root — a session under ~/.claude-profiles/<p> is not found",
         '        roots.extend(sorted(p / "projects" for p in profiles.iterdir() if p.is_dir()))',
         "        pass"),
        ("records split on \\n only — splitlines() breaks a record holding U+2028 in two",
         "        for line in handle:\n            if not line.strip():",
         "        for line in handle.read().splitlines(True):\n            if not line.strip():"),
    ],
    # Split out of workflow-scorecard.py on 2026-10-23 with its self-test. That
    # self-test had no mutations here before the move.
    "configs/scripts/codex_children.py": [
        ("grandchildren — a child that delegates again is still work the parent caused",
         "        queue.extend((grandchild, level + 1) for grandchild in edges.get(thread_id, ()))\n",
         ""),
        ("the headless-only filter — interactive threads counted as `codex exec`",
         'if _source_kind(record.get("source")) != "exec":',
         "if False:"),
    ],
    # workflow-scorecard.py --ledger / --outcome. Its --self-test runs
    # workflow-scorecard.py's, whose ledger and outcome checks drive main().
    "configs/scripts/scorecard_ledger.py": [
        ("the ledger's check — an end already recorded is appended again",
         "            if run_id in batch or _key(row) in present:",
         "            if run_id in batch:"),
        ("one row per run id in one pass — a copy under a second root appended twice",
         "            batch.add(run_id)\n",
         ""),
        ("a row is a run's END — a resumed run's later end skipped as already present",
         '    return row.get("run_id"), row.get("ended_at")',
         '    return row.get("run_id"), None'),
        ("the LAST launch decides — a resumed run read as ended by its first launch",
         "        task = launches[-1][0]\n        if task not in self.notified:",
         "        task = launches[0][0]\n        if task not in self.notified:"),
        ("append, never rewrite — the file reopened for writing",
         'with path.open("a+", encoding="utf-8") as handle:',
         'with path.open("w+", encoding="utf-8") as handle:'),
        ("a fresh line after a fragment — the first new row glued onto a cut-off line",
         'fresh = "" if not existing or existing.endswith("\\n") else "\\n"',
         'fresh = ""'),
        ("a run that may still be running is not recorded",
         ".isoformat(), task\n    return None\n",
         ".isoformat(), task\n    return \"unknown\", \"\", None\n"),
        ("the 24 h quiet threshold, lowered — 23 h of quiet counts as ended",
         "_SETTLE_QUIET_S = 24 * 3600",
         "_SETTLE_QUIET_S = 22 * 3600"),
        ("the 24 h quiet threshold, raised — 25 h of quiet still counts as running",
         "_SETTLE_QUIET_S = 24 * 3600",
         "_SETTLE_QUIET_S = 26 * 3600"),
        ("a terminal task-notification ends a run",
         "lead.notified.setdefault(task_id.group(1), (status.group(1), at))",
         "pass"),
        ("blocked is not an end",
         "if task_id and status and status.group(1) in _TERMINAL:",
         "if task_id and status:"),
        ("failed is an end",
         '_TERMINAL = frozenset({"completed", "failed", "killed"})',
         '_TERMINAL = frozenset({"completed", "killed"})'),
        ("a queued_command is read — queued notifications and queued owner messages",
         "            return \"queued\", attachment.get(\"prompt\")\n        return None\n",
         "            return None\n        return None\n"),
        ("the one role check — an assistant record read as the owner",
         '    if record.get("type") == "user" and isinstance(message, dict):',
         "    if isinstance(message, dict):"),
        ("per-agent detail stays out of a ledger row",
         'kept = {key: value for key, value in row.items() if key != "agent_rows"}',
         "kept = dict(row)"),
        ("the outcome window's upper bound is inclusive — a message at exactly 6 h dropped",
         "if at <= done or at > close:",
         "if at <= done or at >= close:"),
        ("the outcome window opens when the run ends — a message typed mid-run kept",
         "if at <= done or at > close:",
         "if at > close:"),
        ("the 6-hour window, widened — a message at 6 h 1 min kept",
         "OUTCOME_WINDOW_S = 6 * 3600",
         "OUTCOME_WINDOW_S = 7 * 3600"),
        ("a tool result is the harness, not the owner",
         'if any(isinstance(block, dict) and block.get("type") == "tool_result" for block in content):\n'
         "        return None",
         "if False:\n        return None"),
        ("a meta record is the harness, not the owner",
         'if record.get("isMeta") or record.get("isCompactSummary"):',
         'if record.get("isCompactSummary"):'),
        ("injected markup (a leading <) is not the owner",
         'if not typed or typed.startswith("<") or typed.startswith(_HARNESS_PREFIXES):',
         "if not typed or typed.startswith(_HARNESS_PREFIXES):"),
        ("the harness prefixes are not the owner",
         'if not typed or typed.startswith("<") or typed.startswith(_HARNESS_PREFIXES):',
         'if not typed or typed.startswith("<"):'),
        ("a queued command counts only when a human typed it",
         'if not isinstance(origin, dict) or origin.get("kind") != "human":',
         "if not isinstance(origin, dict):"),
        ("pasted blocks become [pasted]",
         'typed = _PASTED.sub("[pasted]", text).strip()',
         "typed = text.strip()"),
        ("each message once — a queued message written again as a user record",
         "        if typed in seen:\n            continue\n",
         ""),
        ("redaction — a key in an owner message printed whole",
         '"text": _mask(typed)[:_MESSAGE_CHARS],',
         '"text": typed[:_MESSAGE_CHARS],'),
        ("redact, then cut — cutting first leaves a key too short to match, head intact",
         '"text": _mask(typed)[:_MESSAGE_CHARS],',
         '"text": _mask(typed[:_MESSAGE_CHARS]),'),
        ("the 300-character cut",
         "_MESSAGE_CHARS = 300",
         "_MESSAGE_CHARS = 3000"),
        ("a run in flight gets no outcome window",
         "        if run_end(directory, lead) is None:\n            in_flight += 1",
         "        if False:\n            in_flight += 1"),
        ("a window still open is skipped, not emitted half-full",
         "if now < done + datetime.timedelta(seconds=OUTCOME_WINDOW_S):",
         "if False:"),
        ("a gone lead transcript is counted as unknowable",
         "        if lead is None:\n            gone += 1\n            continue\n",
         ""),
        ("a resumed run's earlier end gets a window — the owner's reaction to it dropped",
         "        found.append((opens, min(opens + datetime.timedelta(seconds=OUTCOME_WINDOW_S), relaunched)))",
         "        pass"),
        ("the relaunch closes the earlier end's window — a mid-run message kept",
         "min(opens + datetime.timedelta(seconds=OUTCOME_WINDOW_S), relaunched)",
         "opens + datetime.timedelta(seconds=OUTCOME_WINDOW_S)"),
        ("an earlier end opens at its own last agent stop, not at the notification",
         "    before = [stop for stop in stops if stop <= ended]",
         "    before = []"),
        ("the summary reads the LAST row per run id — a resumed run's first row kept",
         "        latest[run_id] = row",
         "        latest.setdefault(run_id, row)"),
        ("a missing ledger is said, not summarised as 0 runs",
         'text = path.read_text(encoding="utf-8")\n    except OSError:\n        return None\n',
         'text = path.read_text(encoding="utf-8")\n    except OSError:\n        return [], 0\n'),
        ("the summary's recorded-before cut",
         "        if recorded_before is not None and recorded >= recorded_before:\n            continue",
         "        if False:\n            continue"),
        ("the summary skips a row this script did not write",
         " or not isinstance(row.get(\"makespan_s\"), (int, float)):",
         ":"),
        ("the summary's parallel-only population",
         '    parallel = [row for row in rows if row.get("peak", 0) > 1]',
         "    parallel = list(rows)"),
        ("the summary's shares weighted by makespan",
         '        return sum(row[field] * row["makespan_s"] for row in parallel) / makespan if makespan else 0.0',
         "        return sum(row[field] for row in parallel) / len(parallel) if parallel else 0.0"),
        ("the summary counts a run ON the outlived flag",
         '"outlived_flagged": sum(row["outlived_frac"] >= outlived_flag for row in parallel),',
         '"outlived_flagged": sum(row["outlived_frac"] > outlived_flag for row in parallel),'),
        ("the summary counts a run ON the merged-tail flag",
         '"tail_flagged": sum(row["tail_alone"] >= outlived_flag for row in parallel),',
         '"tail_flagged": sum(row["tail_alone"] > outlived_flag for row in parallel),'),
        ("the summary does not count a run ON the util floor",
         '"low_util": sum(row["util_vs_peak"] < util_floor for row in parallel),',
         '"low_util": sum(row["util_vs_peak"] <= util_floor for row in parallel),'),
    ],
    "configs/scripts/check-skill-contracts.py": [
        # The historical bug itself. It stayed green here until the bad-skill
        # fixture was given the bare word to match on — a control that cannot
        # fail on the defect the gate was written for is not a control.
        ("the literal --flag requirement (the original bare-word bug)",
         'if f"--{flag}" not in body:',
         "if flag not in body:"),
        ("the flag check entirely",
         'if f"--{flag}" not in body:',
         "if False:"),
        ("the front-matter path existence check",
         "if not (directory / rel).exists():",
         "if False:"),
    ],
    "configs/scripts/check-runnable-paths.py": [
        ("the existence check — every referenced path resolves",
         "if candidate.exists():",
         "if True:"),
    ],
    "configs/scripts/erosion-trend.py": [
        ("the boolean-operand arm — a collapsed `and` chain scores as one branch",
         "score += len(child.values) - 1",
         "score += 0"),
        ("BoolOp counting entirely",
         "if isinstance(child, ast.BoolOp):",
         "if False:"),
        ("every other branching construct",
         "elif isinstance(child, _BRANCHING):",
         "elif False:"),
        ("the unparseable-source skip — a syntax error would score as clean",
         "        return None\n\n    functions = [n for n in ast.walk(tree)",
         "        return {}\n\n    functions = [n for n in ast.walk(tree)"),
    ],
    "configs/scripts/check-skill-listing.py": [
        ("the bundled-skill reserve — the budget reads 8,000 chars larger than it is",
         "    listing = total + reserved\n",
         "    listing = total\n"),
        ("the 1536-char description cap",
         "    if len(desc) > DESC_CAP:\n",
         "    if False:\n"),
        ("descending usage order — a never-used skill would outrank a used one",
         "    candidates.sort(key=lambda n: -scores[n])",
         "    candidates.sort(key=lambda n: scores[n])"),
        ("the name-only override",
         '    forced = {s["name"] for s in skills if overrides.get(s["name"]) == "name-only"}',
         "    forced = set()"),
        ("the 0.1 score floor — a skill unused for a year would decay to nothing",
         "max(0.5 ** (days / 7), 0.1)",
         "0.5 ** (days / 7)"),
        # --transcript: the real listing read from a session's skill_listing attachment
        ("the entry-name boundary — `- alpha` would match `- alpha-two`",
         '        if end == len(content) or content[end] == "\\n" or content.startswith((": ", " ("), end):',
         "        if True:"),
        ("the display-alias boundary — `- ship-local (ship):` falls back to a line scan",
         'content.startswith((": ", " ("), end)',
         'content.startswith(": ", end)'),
        ("the sidechain skip — a subagent's listing replaces the session's",
         ' or rec.get("isSidechain"):',
         ":"),
        ("additions append — a mid-session addition replaces the whole listing",
         '            if att.get("isInitial", True) is not False or current is None:',
         "            if True:"),
        ("the override exemption — a name-only-by-override Clade skill counts as dropped",
         '            if group == "clade" and overrides.get(name) != "name-only":',
         '            if group == "clade":'),
        ("main-thread transcripts only — a newer subagent transcript is read",
         'root.glob("*/*.jsonl")',
         'root.glob("**/*.jsonl")'),
        ("a transcript without a listing is passed over",
         '        if listing and listing["entries"]:\n            return listing, searched',
         "        if True:\n            return listing, searched"),
        ("no listing is NOT MEASURED — it would read as a pass",
         '        print(json.dumps({"ok": None, "verdict": "not-measured", "searched": where}) if as_json else msg)\n        return 2',
         '        print(json.dumps({"ok": None, "verdict": "not-measured", "searched": where}) if as_json else msg)\n        return 0'),
        ("an `off` override is not a missing skill",
         'clade_names - listed if overrides.get(n) != "off")',
         "clade_names - listed)"),
        ("truncation detection — a description cut at the cap reads as whole",
         '        elif text.endswith("…"):',
         "        elif False:"),
        ("fit per budget — an over-budget listing reads as fitting",
         '"fits": total <= b,',
         '"fits": True,'),
        ("--reserved reaches --transcript — the flat 8,000 is reported whatever was asked",
         "args.skills, overrides, args.reserved, fraction, args.json)",
         "args.skills, overrides, RESERVED_CHARS, fraction, args.json)"),
        ("--fraction reaches --transcript — the overrides file's fraction is used instead",
         "    if fraction_override is not None:\n        fraction = fraction_override\n    clade_names",
         "    clade_names"),
    ],
}


# ─── check-workflow-script.py ─────────────────────────────────────────
# Its own block rather than a row in the dict above, so a concurrent edit to
# that table rebases cleanly. Each mutation removes one guard the Workflow
# preflight claims; its --self-test drives every control through hook_main /
# check_paths, the entry points the hook and the CLI use.
MUTATIONS["configs/scripts/check-workflow-script.py"] = [
    ("sizing for one call", "    if len(parallel) == 1:", "    if False:"),
    ("multi-barrier threshold", "    if len(parallel) == 1:", "    if len(parallel) <= 2:"),
    ("streamed stages", 'any(fr.callee == "pipeline" for fr in calls)', "False"),
    ("barrier with a reason", "    if s.barrier_reason:", "    if False:"),
    ("a blank barrier reason does not count", r'barrier:\s*\S', r'barrier:\s*'),
    ("unit sizing", "largest first. Split units", "Split units"),
    ("job detachment", "Detach long external jobs and return", "Return"),
    ("the logged-cut exemption — an owned truncation would be reported",
     "    if cut_is_logged(s):\n        return []",
     "    if False:\n        return []"),
    ("the cut-words test — any log() would excuse a silent cut",
     "            if CUT_WORDS.search(text):",
     "            if True:"),
    ("metadata keys — a label slice would read as a prompt",
     "            if key in META_KEYS:",
     "            if False:"),
    ("the log() context — a slice inside log() would read as a prompt",
     "            if callee in LOG_CALLEES:\n                return False",
     "            if False:\n                return False"),
    ("the cut-shape test — a chunk walk would read as a cut",
     'if inner[0].text == "0" and len(inner) >= 3 and inner[1].text == ",":',
     "if True:"),
    ("template interpolation — a helper-built prompt would be missed",
     '        if fr.kind in ("${", "`"):\n            composite = True',
     '        if fr.kind in ("${", "`"):\n            pass'),
    ("the workflow's own return value — a final result would read as a prompt",
     "        if fid < 0 and _statement_starts_with_return(s, anchor):",
     "        if False:"),
    ("receiver tracing through a variable",
     "        return _assigned_from_stringify(s, t.text), k",
     "        return False, k"),
    ("result tracing through an assignment",
     'if before is not None and before.text == "=" and first_k >= 2 and depth < 2:',
     "if False:"),
    ("string literals are text, not code",
     """            if ch in "'\\"":""",
     """            if ch in "\\"":"""),
    ("the dunder-sentinel value pattern",
     '    ("dunder sentinel", re.compile(r"^__[A-Z][A-Z0-9_]*__$")),\n',
     ""),
    ("the '(see …)' pointer pattern",
     '    ("\'(see …)\' pointer", re.compile(r"^\\(see\\b[^)]*\\)?$", re.I)),\n',
     ""),
    ("dunder values are upper case only (__init__ is data)",
     're.compile(r"^__[A-Z][A-Z0-9_]*__$")),',
     're.compile(r"^__[A-Za-z][A-Za-z0-9_]*__$")),'),
    ("sentinel keys are the measured shapes, not any __ prefix",
     'PLACEHOLDER_KEY = re.compile(r"^(?:__(?:[Ss]ee',
     'PLACEHOLDER_KEY = re.compile(r"^(?:__[A-Za-z]\\w*|__(?:[Ss]ee'),
    ("the sentinel-key check",
     "            if isinstance(leaf, str) and PLACEHOLDER_KEY.match(leaf):",
     "            if False:"),
    ("the stringified-args warning",
     "        if isinstance(parsed, (dict, list)):",
     "        if False:"),
    ("deny wins over warn",
     "def _render(deny: List[Finding], warn: List[Finding]) -> str:\n    if deny:",
     "def _render(deny: List[Finding], warn: List[Finding]) -> str:\n    if False:"),
    ("stage isolation — a crash in script resolution would drop the deny",
     "    except Exception:\n        return\n    deny.extend(d)",
     "    except ZeroDivisionError:\n        return\n    deny.extend(d)"),
    ("args first — a deadline in the script stage would drop the deny",
     "    _run_stage(lambda: check_args(tool_input), deny, warn)\n    try:\n"
     "        _arm_deadline(_deadline_s(env))\n"
     "        _run_stage(lambda: _script_stage(tool_input, payload, env), deny, warn)\n",
     "    try:\n"
     "        _arm_deadline(_deadline_s(env))\n"
     "        _run_stage(lambda: _script_stage(tool_input, payload, env), deny, warn)\n"
     "        _run_stage(lambda: check_args(tool_input), deny, warn)\n"),
    ("the stale-cache rejection — a weeks-old reading would warn",
     "    if age > QUOTA_MAX_AGE_S or age < -60:",
     "    if age < -60:"),
    ("the 7-day threshold",
     "SEVEN_DAY_WARN = 90.0",
     "SEVEN_DAY_WARN = 101.0"),
    ("the 5-hour threshold",
     "FIVE_HOUR_WARN = 85.0",
     "FIVE_HOUR_WARN = 101.0"),
    ("the previous-window rejection",
     "        if left is not None and left <= 0:\n            continue",
     "        if False:\n            continue"),
    ("the config-dir fallback for a saved workflow name",
     'for base in (Path(cwd) / ".claude" / "workflows", config_dir(env) / "workflows"):',
     'for base in (Path(cwd) / ".claude" / "workflows",):'),
    # ── fix round 2 (2026-10-23 review): each guard below stayed green
    #    before its control existed. Truncation: which calls account for a cut.
    ("cut accounting limited to log()/console.* — a cut word in a prompt would excuse the script",
     'if fr.kind == "(" and fr.callee in CUT_LOG_CALLEES and fr.close_tok > fr.open_tok:',
     'if fr.kind == "(" and fr.close_tok > fr.open_tok:'),
    ("phase() is not cut accounting — phase('Drop …') would excuse the script",
     'CUT_LOG_CALLEES = LOG_CALLEES - {"phase"}',
     "CUT_LOG_CALLEES = LOG_CALLEES"),
    # Truncation reach: methods, receivers, sinks.
    ("the .slice(-N) tail cut",
     'if method == "slice" and inner[0].text == "-" and len(inner) == 2 and inner[1].kind in ("num", "ident"):',
     "if False:"),
    (".substring and .substr",
     'if t.kind != "ident" or t.text not in ("slice", "substring", "substr"):',
     'if t.kind != "ident" or t.text not in ("slice",):'),
    ("the .toString() receiver",
     'if callee in ("JSON.stringify", "String") or callee.endswith(".toString") or callee == "toString":',
     'if callee in ("JSON.stringify", "String"):'),
    ("a variable assigned from String(",
     'if rhs.startswith("JSON.stringify(") or rhs.startswith("String("):',
     'if rhs.startswith("JSON.stringify("):'),
    ("push/unshift/concat as a sink",
     'if callee.split(".")[-1] in APPEND_CALLEES:\n                composite = True',
     'if callee.split(".")[-1] in APPEND_CALLEES:\n                pass'),
    ("an array literal as a sink",
     '                return False, "index"\n            composite = True',
     '                return False, "index"\n            pass'),
    ("'+' concatenation as a sink",
     'composite = bool((before and before.text in ("+", "+=")) or (after and after.text == "+"))',
     "composite = False"),
    # Truncation exclusions and lexing.
    ("the index-access exclusion",
     '            if fr.is_index:\n                return False, "index"',
     '            if False:\n                return False, "index"'),
    ("the condition exclusion",
     'elif callee in STATEMENT_KEYWORDS:\n                return False, "condition"',
     'elif False:\n                return False, "condition"'),
    ("the agent() options exclusion",
     'return False, "agent() options"',
     'return True, "agent() options"'),
    ("line comments are skipped",
     'if src.startswith("//", i):',
     "if False:"),
    ("block comments are skipped",
     'if src.startswith("/*", i):',
     "if False:"),
    ("regex literals are lexed as one token",
     'if ch == "/" and self._regex_allowed():',
     "if False:"),
    ("a line break ends a return statement (ASI)",
     "            if s.line_of(t.end) != s.line_of(later.start) and \\\n"
     "                    t.text not in _CONT_END and later.text not in _CONT_START:\n"
     "                return False",
     "            if False:\n                return False"),
    ("an object key is not a read — only after { or ,",
     'return nxt.text == ":" and prev is not None and prev.text in ("{", ",")',
     "return False"),
    ("a ternary's ':' is a read — the key test needs the { or , before it",
     'return nxt.text == ":" and prev is not None and prev.text in ("{", ",")',
     'return nxt.text == ":"'),
    ("an assignment target is not a read",
     '    if nxt.text == "=":\n        return True\n',
     ""),
    # Placeholder args.
    ("the dunder sentinel matches a whole leaf only",
     're.compile(r"^__[A-Z][A-Z0-9_]*__$")',
     're.compile(r"^__[A-Z][A-Z0-9_]*__")'),
    ("every placeholder leaf is reported, not only the first",
     '                                    kind + " " + json.dumps(_short(leaf, 40)), "deny"))\n',
     '                                    kind + " " + json.dumps(_short(leaf, 40)), "deny"))\n'
     '                break\n'),
    ("a JSON-encoded string is decoded before matching",
     "        elif isinstance(parsed, str):\n            value = parsed",
     "        elif False:\n            value = parsed"),
    ("the deny excerpt is bounded — 500-char keys would push the instruction out",
     '                deny.append(Finding("placeholder-args", 0, _short(path, 120),\n'
     '                                    kind + " "',
     '                deny.append(Finding("placeholder-args", 0, path,\n'
     '                                    kind + " "'),
    ("the deny reason is fitted to DENY_BUDGET",
     'reason = _fit("\\n".join(lines), DENY_BUDGET)',
     'reason = "\\n".join(lines)'),
    # Hook contract.
    ("the tool_name filter",
     'payload.get("tool_name") != "Workflow"',
     "False"),
    ("the '..' guard on a saved workflow name",
     'if isinstance(name, str) and name and ".." not in name and not name.startswith("/"):',
     "if isinstance(name, str) and name:"),
    ("cwd resolved inside the script stage — a removed directory would cost the deny",
     "    deny: List[Finding] = []\n    warn: List[Finding] = []\n    # Args FIRST",
     "    _hook_cwd(payload, env)\n    deny: List[Finding] = []\n    warn: List[Finding] = []\n    # Args FIRST"),
    ("the deadline is armed",
     "        _arm_deadline(_deadline_s(env))\n",
     "        pass\n"),
    ("the deadline handler raises",
     "        _ARMED[0] = False\n        raise _Deadline()",
     "        _ARMED[0] = False"),
    ("CLADE_PREFLIGHT_DEADLINE is read",
     'v = float(env.get("CLADE_PREFLIGHT_DEADLINE", "") or HOOK_DEADLINE_S)',
     "v = HOOK_DEADLINE_S"),
    # Quota: the numbers, at their boundaries.
    ("the 10-minute freshness bound, loosened",
     "QUOTA_MAX_AGE_S = 600 ",
     "QUOTA_MAX_AGE_S = 3500 "),
    ("the 10-minute freshness bound, tightened",
     "QUOTA_MAX_AGE_S = 600 ",
     "QUOTA_MAX_AGE_S = 500 "),
    ("the 7-day threshold, raised",
     "SEVEN_DAY_WARN = 90.0",
     "SEVEN_DAY_WARN = 93.0"),
    ("the 7-day threshold, lowered",
     "SEVEN_DAY_WARN = 90.0",
     "SEVEN_DAY_WARN = 89.5"),
    ("the 5-hour threshold, raised",
     "FIVE_HOUR_WARN = 85.0",
     "FIVE_HOUR_WARN = 88.0"),
    ("the 5-hour threshold, lowered",
     "FIVE_HOUR_WARN = 85.0",
     "FIVE_HOUR_WARN = 84.5"),
    ("a cache with no _at says nothing",
     '    at = data.get("_at")\n',
     '    at = data.get("_at", time.time())\n'),
    ("a cache stamped in the future says nothing",
     "    if age > QUOTA_MAX_AGE_S or age < -60:",
     "    if age > QUOTA_MAX_AGE_S:"),
    ("a non-numeric utilization says nothing",
     "        if not isinstance(util, (int, float)):\n            continue",
     "        if not isinstance(util, (int, float)):\n            util = 100"),
]


# ─── context-policy.py ────────────────────────────────────────────────
# Its own block, like check-workflow-script.py's above. Each mutation removes
# one guard the context policy claims; its --self-test (the controls live in
# configs/scripts/context_policy_selftest.py, which imports nothing from it)
# runs the MUTATED script's `apply` and `--check` through its CLI against fake
# `claude` binaries. tests/test-context-policy-install.sh mutates the rest
# (write path, line scan, probe, sidecar, status) against its own suite.
MUTATIONS["configs/scripts/context-policy.py"] = [
    ("the version floor — an unverified Claude Code gets the key",
     "    too_old = version < lo\n",
     "    too_old = False\n"),
    ("ownership by equality — opt-out would delete a value the user edited",
     '    elif st["wrote"] is not None and not same_int(cur, st["wrote"]):',
     "    elif False:"),
    ("user_removed — a key the user deleted would be re-added",
     '    if why or st["user_removed"]:',
     "    if why:"),
    ("skip_when env — a settings env override would not make Clade step aside",
     'found += [f"{name} env.{k}" for k in skip["env"] if k in senv]',
     "found += []"),
    ("the retire comparison — retirement only above retire_from, not at it",
     "retired = retire is not None and version >= retire",
     "retired = retire is not None and version > retire"),
    ("the version regex — any X.Y.Z line would read as Claude Code",
     r'VERSION_LINE = re.compile(r"^(\d+)\.(\d+)\.(\d+)\b.*\(Claude Code\)")',
     r'VERSION_LINE = re.compile(r"(\d+)\.(\d+)\.(\d+)")'),
    ("user_owned — a value the user took over, then deleted, would be re-added",
     '    if (st["wrote"] is not None or st["user_owned"]) and cur is None:',
     '    if st["wrote"] is not None and cur is None:'),
    ("fail closed — an unparseable managed-settings file would shadow nothing",
     "isinstance(data, dict) else None",
     "isinstance(data, dict) else {}"),
    ("managed-settings.d — a drop-in that disables compaction would be ignored",
     "files += [p, *(os.path.join(drop, n) for n in names)]",
     "files += [p]"),
    ("server tuning — Clade's value would override a window Anthropic caches in .claude.json",
     '        if obj(cfg.get("autoCompactWindowsCache")):',
     "        if False:"),
]


# ─── pr-verification-gaps.py ──────────────────────────────────────────
# /retro's rollup of the PR body lines `Review depth:` and `Could not verify:`.
# Its --self-test drives main() on fixtures and a fake gh; one guard per entry.
MUTATIONS["configs/scripts/pr-verification-gaps.py"] = [
    ("HTML comments are not read", '    text = _COMMENT.sub("", text)', "    text = text"),
    ("a line opening in inline code quotes the format", 'r"^[\\s>*-]*(review depth', 'r"^[\\s>*`-]*(review depth'),
    ("an unclosed <!-- hides the rest of the body", '(?:-->|\\Z)"', '-->"'),
    ("fenced code is not read", "        if not fenced:", "        if True:"),
    ("the first line of a label counts", "found.setdefault(match.group(1).lower(), match.group(2).strip())",
     "found[match.group(1).lower()] = match.group(2).strip()"),
    ("a <placeholder> is unfilled, not a value", 'return not value or value.startswith("<") or "|" in value',
     "return not value"),
    ("the skills' own `a | b` format line is unfilled", ' or "|" in value', ""),
    ("a trailing (reason) is not part of the item", "    if match and match.start() > 0:", "    if False:"),
    ("items ignore case", "return label.lower(), label, reason", "return label, label, reason"),
    ("items ignore * and backtick emphasis", '_EMPHASIS.sub("", text).split()', "text.split()"),
    ("items ignore trailing punctuation", '.split()).rstrip(" .,:")', ".split())"),
    ("an item counts once per PR", "if key and key not in seen:", "if key:"),
    ("'none' is not an item", 'items = [item for item in items if item["key"] != "none"]', "items = items"),
    ("the window's lower bound — gh's search returns the first day whole", "and start <= merged <= now:",
     "and merged <= now:"),
    ("an item recurs from 2 PRs, not 1", "_RECURS = 2", "_RECURS = 1"),
    ("--top cuts the recurring list", '"recurring": recurring[:top]', '"recurring": recurring'),
    ("a tie goes to the gap seen most recently", 'items.sort(key=lambda e: e["last_merged"], reverse=True)',
     'items.sort(key=lambda e: e["item"].lower())'),
    ("an item keeps its first wording", 'sorted(pulls, key=lambda r: r["merged_at"])',
     'sorted(pulls, key=lambda r: r["merged_at"], reverse=True)'),
    ("'read in full', spaced, is read-in-full", "read[- ]in[- ]full", "read-in-full"),
    ("a pending review backs no claim", ' and review.get("state") != "PENDING"', ""),
    ("the author's own review backs no claim", "if reviewer and reviewer != author and", "if reviewer and"),
    ("the author matches in any case", "author = _login(pr).lower()", "author = _login(pr)"),
    ("'none' with a forge review is reported", 'and row["reviewed_by_other"]]', "and False]"),
    ("no could-not-verify line reads NOT MEASURED", '    if not gaps["stated"]:', "    if False:"),
    ("no depth line reads NOT MEASURED", '    if not depth["stated"]:', "    if False:"),
    ("the coverage caveat names the PRs without the line", '        if gaps["stated"] < total:', "        if False:"),
    ("gh reads merged PRs", '"--state", "merged", ', ""),
    ("gh reads from the window's first day", '"--search", f"merged:>={start:%Y-%m-%d}",', ""),
    ("an unauthenticated gh is named", 'if re.search(r"gh auth login|not logged|HTTP 401|authentication", proc.stderr',
     'if re.search(r"$^", proc.stderr'),
    ("NOT MEASURED exits 1", 'so nothing can be stated.")\n    return 1', 'so nothing can be stated.")\n    return 0'),
    ("a missing gh is NOT MEASURED", 'raise GhError("gh is not installed or not on PATH") from exc', "raise"),
]

# ─── Per-script mutation files ────────────────────────────────────────
# This file reached 1,431 of its 1,500 lines (test_conventions.py) with one
# block per script, so a script that gains --self-test puts its mutations in
# can_fire/<script>.py beside this file instead, as
# MUTATIONS = {"configs/scripts/<script>.py": [...]}. They are loaded by path
# (this file is also executed by path, below, so a package import would not
# resolve) and join MUTATIONS, so every test here covers them. A file that
# defines no MUTATIONS, or names a script listed already, fails the import.
# A file may also define NO_OP_CONTROLS in the same shape: edits its script's
# self-test must stay GREEN on, the control that a red mutation was not red for
# an unrelated reason (test_a_no_op_mutation_keeps_the_self_test_green). And it
# may define ONLY, the scenario that catches each mutation (Scenario selection,
# below).
CAN_FIRE_DIR = Path(__file__).with_name("can_fire")


def _can_fire_modules(directory: Path):
    for path in sorted(directory.glob("*.py")):
        spec = importlib.util.spec_from_file_location(f"_can_fire_{path.stem}", path)
        assert spec is not None and spec.loader is not None, path
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        yield path, module


def _load_mutation_files(directory: Path = CAN_FIRE_DIR) -> dict[str, list[tuple[str, str, str]]]:
    found: dict[str, list[tuple[str, str, str]]] = {}
    for path, module in _can_fire_modules(directory):
        extra = getattr(module, "MUTATIONS", None)
        assert isinstance(extra, dict) and extra, f"{path} defines no MUTATIONS dict"
        for script, muts in extra.items():
            assert script not in MUTATIONS and script not in found, f"{script} has mutations in two places"
            found[script] = muts
    return found


MUTATIONS.update(_load_mutation_files())


def _load_no_op_controls(directory: Path = CAN_FIRE_DIR) -> dict[str, list[tuple[str, str, str]]]:
    """A can_fire file may also define NO_OP_CONTROLS: mutations its script's self-test must stay GREEN
    on. Without one, a self-test that goes red on ANY edit passes every mutation above."""
    found: dict[str, list[tuple[str, str, str]]] = {}
    for _, module in _can_fire_modules(directory):
        for script, controls in (getattr(module, "NO_OP_CONTROLS", None) or {}).items():
            assert script in MUTATIONS, f"{script} has no-op controls and no mutations"
            found.setdefault(script, []).extend(controls)
    return found


NO_OP_CONTROLS = _load_no_op_controls()


# ─── Scenario selection ───
# A can_fire file may also define ONLY: {script: {mutation name: (scenario, ...)}}, the
# scenarios of the script's self-test that catch each mutation. The mutation then runs
# `<script> --self-test --only a,b` and must turn one of THOSE red: the script must print
# `FAIL <scenario> (` for it. A red run that names none of them is not a catch: `--only`
# refuses a scenario the self-test does not have (fast-run exits 2), and a crash before any
# scenario ran names none either. When the named scenarios stay green, the full self-test
# runs once with the mutation still applied, to tell the two cases apart: the catch moved
# to another scenario (point the entry there), or nothing catches the mutation any more.
# A script either names a scenario for every mutation or for none
# (test_a_script_that_names_scenarios_names_one_for_every_mutation).
#
# Why: fast-run's self-test runs its scenarios all at once, about 68 CPU-seconds for a
# full run and 0.1 to 3.3 for one scenario alone (measured 2026-12-01), and each of its
# mutations ran it whole. In hosted CI run 46660668631 this file was the longest job,
# 1,563 s against 695 s for the next, and fast-run's 111 tests took 1,129 s of it.
FAILED_SCENARIO = re.compile(r"^FAIL (\S+) \(", re.M)


def _load_only(directory: Path = CAN_FIRE_DIR,
               mutations: dict[str, list[tuple[str, str, str]]] | None = None) -> dict[str, dict[str, tuple[str, ...]]]:
    mutations = MUTATIONS if mutations is None else mutations
    found: dict[str, dict[str, tuple[str, ...]]] = {}
    for path, module in _can_fire_modules(directory):
        for script, table in (getattr(module, "ONLY", None) or {}).items():
            assert script in mutations, f"{path.name}: ONLY names {script}, which has no mutations"
            names = {name for name, _, _ in mutations[script]}
            for name, scenarios in table.items():
                assert name in names, f"{path.name}: ONLY names {name!r}, which is not a mutation of {script}"
                assert (isinstance(scenarios, tuple) and scenarios
                        and all(isinstance(s, str) and s.isidentifier() for s in scenarios)), (
                    f"{path.name}: ONLY must give {name!r} a non-empty tuple of scenario names, not {scenarios!r}")
            found.setdefault(script, {}).update(table)
    return found


ONLY = _load_only()


def _cases():
    for script, muts in MUTATIONS.items():
        only = ONLY.get(script, {})
        for name, old, new in muts:
            yield pytest.param(script, name, old, new, only.get(name, ()), id=f"{Path(script).stem}:{name[:40]}")


def _drop_bytecode(target: Path) -> None:
    """A self-test may import the file under test as a module (fast-run's suite imports
    fast_run_engine), and Python reuses a cached .pyc whose recorded source mtime, in whole
    seconds, and size both match. So a mutated run that ends within the second can leave the next
    mutation of the file, if that one leaves it the same size, running the previous one's code.
    On 2026-12-01 a gate saw "the slots cap how many workers run at once" pass alone that way: the
    mutation before it leaves fast_run_engine.py at the same 81,124 bytes. A mutated run therefore
    starts with the file's cached bytecode deleted and writes none, which also keeps a mutated
    .pyc from being read by a later run of the restored file."""
    for pyc in (target.parent / "__pycache__").glob(f"{target.stem}.*.pyc"):
        pyc.unlink(missing_ok=True)


def _run_mutated(script, name, old, new, args=(), repo: Path = REPO, journal: Path = JOURNAL):
    target = repo / script
    source = target.read_text(encoding="utf-8")
    assert old in source, (
        f"the mutation anchor for {name!r} no longer appears in {script}. "
        f"The code moved; update the anchor, do not delete the case — an "
        f"unanchored mutation silently stops testing.")

    orig = journal / f"{script}.orig"
    orig.parent.mkdir(parents=True, exist_ok=True)
    orig.write_bytes(target.read_bytes())
    try:
        target.write_text(source.replace(old, new, 1), encoding="utf-8")
        _drop_bytecode(target)
        result = subprocess.run([sys.executable, str(target), "--self-test", *args],
                                capture_output=True, text=True, timeout=180,
                                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    finally:
        target.write_bytes(orig.read_bytes())
        orig.unlink()
    return result


def _caught(result: subprocess.CompletedProcess, only: tuple[str, ...]) -> bool:
    """A run catches a mutation by going red; a selected run only by failing a scenario it selected."""
    if result.returncode == 0:
        return False
    return not only or bool(set(FAILED_SCENARIO.findall(result.stdout)) & set(only))


def _mutation_verdict(script, name, old, new, only: tuple[str, ...] = (),
                      table: dict[str, dict[str, tuple[str, ...]]] | None = None,
                      repo: Path = REPO, journal: Path = JOURNAL) -> str | None:
    """None when the mutation turns the self-test red, else what to fix. A script in `table`
    (ONLY unless given) names a scenario for its other mutations, so this one must name one too."""
    table = ONLY if table is None else table
    args = ("--only", ",".join(only)) if only else ()
    result = _run_mutated(script, name, old, new, args, repo, journal)
    if _caught(result, only):
        caught_by = sorted(set(FAILED_SCENARIO.findall(result.stdout)))
        if script in table and not only:
            return (f"{script}: {name!r} is caught, but names no scenario in ONLY in can_fire/, and the "
                    f"script's other mutations do. Add " + (
                        f"{name!r}: ({caught_by[0]!r},)" if caught_by else
                        "the scenario it fails (this run named none)") + f".\n{result.stdout[-600:]}")
        return None
    if only:
        full = _run_mutated(script, name, old, new, (), repo, journal)
        if full.returncode != 0:
            caught_by = sorted(set(FAILED_SCENARIO.findall(full.stdout)))
            return (f"{script}: {name!r} was not caught by {', '.join(only)}, which its ONLY entry in "
                    f"can_fire/ names, but the full self-test catches it "
                    f"({', '.join(caught_by) or 'in a run that names no scenario'}). Point the entry at a "
                    f"scenario that fails.\n{result.stdout[-600:]}{result.stderr[-300:]}")
    return (f"{script} --self-test PASSES with {name} removed.\n"
            f"That property is claimed and not checked.\n{result.stdout[-600:]}")


@pytest.mark.parametrize("script,name,old,new,only", list(_cases()))
def test_removing_a_guard_turns_the_self_test_red(script, name, old, new, only):
    verdict = _mutation_verdict(script, name, old, new, only)
    assert verdict is None, verdict


@pytest.mark.parametrize("script,name,old,new", [
    pytest.param(script, name, old, new, id=f"{Path(script).stem}:{name[:40]}")
    for script, controls in NO_OP_CONTROLS.items() for name, old, new in controls])
def test_a_no_op_mutation_keeps_the_self_test_green(script, name, old, new):
    result = _run_mutated(script, name, old, new)
    assert result.returncode == 0, (
        f"{script} --self-test goes RED on a no-op ({name}), so its red mutations prove nothing.\n"
        f"{result.stdout[-600:]}{result.stderr[-600:]}")


def test_a_killed_runs_mutation_is_restored_from_the_journal(tmp_path):
    """A run killed mid-mutation leaves the original in the journal; the next run puts it back."""
    repo, journal = tmp_path / "repo", tmp_path / "repo" / ".self-test-mutation"
    (repo / "configs/scripts").mkdir(parents=True)
    (journal / "configs/scripts").mkdir(parents=True)
    (repo / "configs/scripts/x.py").write_text("if False:\n    pass\n")       # the mutant a kill left behind
    (journal / "configs/scripts/x.py.orig").write_text("if guard:\n    pass\n")
    assert _restore_journal(journal, repo) == ["configs/scripts/x.py"]
    assert (repo / "configs/scripts/x.py").read_text() == "if guard:\n    pass\n"
    assert not list(journal.rglob("*.orig"))
    assert _restore_journal(journal, repo) == []


def test_importing_this_file_restores_the_journal():
    """The restore runs at import, before any anchor is read: a fresh interpreter importing this file puts back an
    original a killed run left. The canary lives inside the ignored journal dir, so the tree never changes."""
    canary = JOURNAL / "canary" / "x.txt"
    orig = JOURNAL / ".self-test-mutation" / "canary" / "x.txt.orig"
    canary.parent.mkdir(parents=True, exist_ok=True)
    orig.parent.mkdir(parents=True, exist_ok=True)
    canary.write_text("mutant\n")
    orig.write_text("original\n")
    try:
        code = ("import importlib.util as u, sys; s = u.spec_from_file_location('m', sys.argv[1]); "
                "m = u.module_from_spec(s); s.loader.exec_module(m); print(m.RESTORED_AT_IMPORT)")
        out = subprocess.run([sys.executable, "-c", code, __file__], capture_output=True, text=True, timeout=60)
        assert out.returncode == 0, out.stderr
        assert ".self-test-mutation/canary/x.txt" in out.stdout
        assert canary.read_text() == "original\n" and not orig.exists()
    finally:
        canary.unlink(missing_ok=True)
        orig.unlink(missing_ok=True)


def test_a_mutation_file_must_define_mutations(tmp_path):
    (tmp_path / "empty.py").write_text("NOTHING = 1\n")
    with pytest.raises(AssertionError, match="defines no MUTATIONS"):
        _load_mutation_files(tmp_path)


def test_a_script_cannot_have_mutations_in_two_places(tmp_path):
    (tmp_path / "again.py").write_text(
        "MUTATIONS = {'configs/scripts/artifact-lint.py': [('x', 'a', 'b')]}\n")
    with pytest.raises(AssertionError, match="in two places"):
        _load_mutation_files(tmp_path)


def test_no_op_controls_must_name_a_mutated_script(tmp_path):
    (tmp_path / "ctl.py").write_text(
        "MUTATIONS = {'configs/scripts/none.py': [('x', 'a', 'b')]}\n"
        "NO_OP_CONTROLS = {'configs/scripts/none.py': [('y', 'a', 'b')]}\n")
    with pytest.raises(AssertionError, match="no-op controls and no mutations"):
        _load_no_op_controls(tmp_path)


def test_only_must_name_a_mutated_script(tmp_path):
    (tmp_path / "sel.py").write_text("MUTATIONS = {'a.py': [('x', 'o', 'n')]}\nONLY = {'b.py': {'x': ('s',)}}\n")
    with pytest.raises(AssertionError, match="which has no mutations"):
        _load_only(tmp_path, {"a.py": [("x", "o", "n")]})


def test_only_must_name_a_mutation_of_its_script(tmp_path):
    (tmp_path / "sel.py").write_text("MUTATIONS = {'a.py': [('x', 'o', 'n')]}\nONLY = {'a.py': {'y': ('s',)}}\n")
    with pytest.raises(AssertionError, match="which is not a mutation of a.py"):
        _load_only(tmp_path, {"a.py": [("x", "o", "n")]})


@pytest.mark.parametrize("scenarios", ["()", "'s'", "('two words',)", "['s']"])
def test_only_must_give_a_tuple_of_scenario_names(tmp_path, scenarios):
    (tmp_path / "sel.py").write_text(f"MUTATIONS = {{'a.py': [('x', 'o', 'n')]}}\nONLY = {{'a.py': {{'x': {scenarios}}}}}\n")
    with pytest.raises(AssertionError, match="non-empty tuple of scenario names"):
        _load_only(tmp_path, {"a.py": [("x", "o", "n")]})


def test_a_selected_run_catches_only_by_failing_a_scenario_it_selected():
    def run(rc, out):
        return subprocess.CompletedProcess([], rc, out, "")
    assert _caught(run(1, "FAIL mine (0.4 s)\n    detail\n"), ("mine",))
    assert _caught(run(1, "PASS other (0.1 s)\nFAIL mine (0.4 s)\n"), ("other", "mine"))
    assert not _caught(run(0, "PASS mine (0.4 s)\n"), ("mine",))
    assert not _caught(run(0, "FAIL mine (0.4 s)\n"), ("mine",))         # green is green, whatever it prints
    assert not _caught(run(0, "PASS mine (0.4 s)\n"), ())
    assert not _caught(run(1, "FAIL other (0.4 s)\n"), ("mine",))
    assert not _caught(run(2, "fast-run self-test: no scenario ['mine']\n"), ("mine",))
    assert not _caught(run(1, "Traceback (most recent call last):\n  ...\nFAIL mine\n"), ("mine",))
    assert _caught(run(1, "Traceback (most recent call last):\n"), ())   # no selection: red is enough


# A self-test with two scenarios, `first` and `second`, under the --only contract. GUARD is the
# property; CATCHER is the scenario that notices it gone.
_FAKE_SELF_TEST = '''import sys
GUARD = "intact"
CATCHER = "first"
names = sys.argv[sys.argv.index("--only") + 1].split(",") if "--only" in sys.argv else ["first", "second"]
if set(names) - {"first", "second"}:
    print(f"no scenario {sorted(set(names) - {'first', 'second'})}")
    sys.exit(2)
red = [n for n in names if GUARD != "intact" and n == CATCHER]
for n in names:
    print(f"{'FAIL' if n in red else 'PASS'} {n} (0.0 s)")
sys.exit(1 if red else 0)
'''


@pytest.mark.parametrize("only,moved", [
    (("first",), False),
    (("second", "first"), False),
    (("second",), True),
    (("nope",), True),     # a scenario the self-test does not have: refused, exit 2, not a catch
    ((), False),
])
def test_a_catch_that_moved_is_told_from_no_catch(tmp_path, only, moved):
    (tmp_path / "fake.py").write_text(_FAKE_SELF_TEST)
    verdict = _mutation_verdict("fake.py", "guard", 'GUARD = "intact"', 'GUARD = "gone"', only,
                                repo=tmp_path, journal=tmp_path / "journal")
    if moved:
        assert verdict is not None and verdict.startswith(f"fake.py: 'guard' was not caught by {only[0]},"), verdict
        assert "but the full self-test catches it (first). Point the entry" in verdict, verdict
    else:
        assert verdict is None, verdict
    assert (tmp_path / "fake.py").read_text() == _FAKE_SELF_TEST and not list((tmp_path / "journal").rglob("*.orig"))


def test_a_selecting_scripts_unnamed_mutation_is_told_the_line_to_add(tmp_path):
    (tmp_path / "fake.py").write_text(_FAKE_SELF_TEST)
    kwargs = dict(repo=tmp_path, journal=tmp_path / "journal")
    selecting = {"fake.py": {"another guard": ("second",)}}
    verdict = _mutation_verdict("fake.py", "guard", 'GUARD = "intact"', 'GUARD = "gone"', (), selecting, **kwargs)
    assert verdict is not None and "Add 'guard': ('first',)." in verdict, verdict
    assert _mutation_verdict("fake.py", "guard", 'GUARD = "intact"', 'GUARD = "gone"', (), {}, **kwargs) is None
    # ONLY is the table unless one is given, and fake.py is not in it.
    assert _mutation_verdict("fake.py", "guard", 'GUARD = "intact"', 'GUARD = "gone"', (), **kwargs) is None


@pytest.mark.parametrize("only", [("first",), ()])
def test_a_mutation_nothing_catches_is_claimed_and_not_checked(tmp_path, only):
    (tmp_path / "fake.py").write_text(_FAKE_SELF_TEST)
    verdict = _mutation_verdict("fake.py", "a comment", "import sys\n", "import sys  # nothing\n", only,
                                repo=tmp_path, journal=tmp_path / "journal")
    assert verdict is not None and "PASSES with a comment removed" in verdict, verdict


def test_a_script_that_names_scenarios_names_one_for_every_mutation():
    """A mutation left out would run the whole self-test, and the job would slow back down one
    mutation at a time. Its own test fails as well, with the line to add, but only once the
    mutation has run; this one names every missing entry without running any."""
    missing = {script: [n for n, _, _ in MUTATIONS[script] if n not in table] for script, table in ONLY.items()}
    missing = {script: names for script, names in missing.items() if names}
    assert not missing, (
        f"these mutations name no scenario in their can_fire file's ONLY: {missing}. Apply one, run the "
        f"script's --self-test, and name a scenario it prints FAIL for.")


# A self-test that imports its own file as a module, as fast-run's suite imports fast_run_engine,
# after pinning that file's mtime: whatever second the harness wrote it in, a cached .pyc recorded
# for a file of the same size and that mtime then matches it.
_SELF_IMPORTING = '''import os
import sys
GUARD = "intact"
NOTE = "aaaaa"
if __name__ == "__main__":
    os.utime(__file__, (1700000000, 1700000000))
    import selfimport
    print(f"{'PASS' if selfimport.GUARD == 'intact' else 'FAIL'} first (0.0 s)")
    sys.exit(0 if selfimport.GUARD == "intact" else 1)
'''


def test_a_mutated_run_never_runs_cached_bytecode(tmp_path, monkeypatch):
    import py_compile
    monkeypatch.delenv("PYTHONDONTWRITEBYTECODE", raising=False)   # the harness must not need it set
    target = tmp_path / "selfimport.py"
    # The previous mutation's bytecode, as a run that ended within the second leaves it: compiled
    # from a file of the same size, at the mtime the next run's file will have.
    target.write_text(_SELF_IMPORTING.replace('GUARD = "intact"', 'GUARD = "broken"'))
    os.utime(target, (1700000000, 1700000000))
    py_compile.compile(str(target), cfile=importlib.util.cache_from_source(str(target)), doraise=True)
    target.write_text(_SELF_IMPORTING)
    result = _run_mutated("selfimport.py", "a note", 'NOTE = "aaaaa"', 'NOTE = "bbbbb"',
                          repo=tmp_path, journal=tmp_path / "journal")
    assert result.returncode == 0, f"the mutated run ran another version's cached bytecode:\n{result.stdout}"
    assert not list((tmp_path / "__pycache__").glob("selfimport.*.pyc")), (
        "a mutated run left bytecode that a later run of the restored file could take for its own")
    assert target.read_text() == _SELF_IMPORTING


def test_the_journal_is_ignored_by_git():
    out = subprocess.run(["git", "-C", str(REPO), "check-ignore", "-q", str(JOURNAL / "configs/scripts/x.py.orig")])
    assert out.returncode == 0, ".self-test-mutation/ must be in .gitignore"


# These modules all forward --self-test to fast_run_selftest.main.
# Keep the full, unfiltered control on the CLI. Each other entry point
# must run a real scenario and report it (a silent exit 0 is a failure).
# Declare the shims explicitly: a new module runs its full suite by default.
_FAST_RUN_SHIMS = {
    f"configs/scripts/fast_run_{name}.py"
    for name in ("agents", "base", "engine", "git", "ledger", "plan", "procs")
}


def test_shared_suite_has_a_full_control():
    assert "configs/scripts/fast-run.py" in MUTATIONS
    assert _FAST_RUN_SHIMS <= MUTATIONS.keys()
    for script in _FAST_RUN_SHIMS:
        assert "fast_run_selftest.main(sys.argv[1:])" in (REPO / script).read_text(), script


@pytest.mark.parametrize("script", sorted(MUTATIONS))
def test_the_unmutated_self_test_passes(script):
    args = [sys.executable, str(REPO / script), "--self-test"]
    if script in _FAST_RUN_SHIMS:
        args.extend(["--only", "plan_rules"])
    result = subprocess.run(args, capture_output=True, text=True, timeout=180)
    assert result.returncode == 0, result.stdout + result.stderr
    if script in _FAST_RUN_SHIMS:
        assert "PASS plan_rules (" in result.stdout, result.stdout + result.stderr
    elif script == "configs/scripts/fast-run.py":
        assert "PASS plan_rules (" in result.stdout and "PASS happy_path_with_a_dependency (" in result.stdout


def test_every_script_with_a_self_test_is_covered():
    """A script that gained --self-test and no mutations is untested by this file."""
    have = set(MUTATIONS)
    missing = []
    for path in sorted((REPO / "configs" / "scripts").rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        rel = str(path.relative_to(REPO))
        if rel in have:
            continue
        if "--self-test" in path.read_text(encoding="utf-8", errors="replace"):
            missing.append(rel)
    # EMPTY, and it stays empty. This set held four scripts: the three CI runs
    # under the banner "can the harness go red?" (red-phase-audit,
    # workflow-scorecard, check-skill-contracts) plus check-runnable-paths,
    # which CI runs as a plain gate and never with --self-test. So the exemption
    # list was a strict superset of the self-tests CI exercises — the meta-gate
    # exempting the gates it exists to police, which is the same recursion as
    # every instrument named in this file's docstring. (An earlier phrasing said
    # "exactly the four scripts CI runs"; that is off by one and was refuted on
    # 2026-09-16 — the set identity does not hold, the recursion does.) An empty escape hatch is the point: a
    # one-entry list is a parking space with a precedent. A script that gains
    # --self-test now gains mutations in the same commit, or this test fails.
    known_gap: set[str] = set()
    unexpected = sorted(set(missing) - known_gap)
    assert not unexpected, (
        f"these scripts have a --self-test that nothing proves can fire: {unexpected}. "
        f"Add their mutations to MUTATIONS.")
