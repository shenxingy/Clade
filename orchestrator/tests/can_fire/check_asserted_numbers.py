"""check-asserted-numbers.py's mutations, loaded into test_self_tests_can_fire.py's MUTATIONS.

Each one removes one guard and the script's --self-test must turn red. The first
five predate the rule-facts ledger and moved here from the inline table with it.
The rest guard the path-scoped rules half: the wider net inside configs/rules/
(and only there), one finding per figure, the RULE_FACTS ledger's NEW and STALE
verdicts, --strict and --derive's exit codes, and the git-history derivation of
detector.md's "0 of 825". The self-test drives the ledger through main() on a
fixture tree, so a guard removed from main()'s call sites is seen, not only one
removed from a helper.

Not mutated, and why: _module_regex's AST walk (every derivation fixture goes
through it, so breaking it fails the fixture as a whole rather than one guard),
and print_rules (text output; the self-test reads --json).
"""

from __future__ import annotations

S = "configs/scripts/check-asserted-numbers.py"

MUTATIONS: dict[str, list[tuple[str, str, str]]] = {S: [
    ("the self-scope requirement — third-party numbers get reported as ours",
     "if kind in SELF_SCOPED_KINDS and not (in_rules or SELF_SCOPE_RE.search(window)):",
     "if False:"),
    ("the fire-rate pattern",
     '("rate", re.compile(r"fires on (?:~|roughly |about )?(\\d+(?:\\.\\d+)?)\\s?%")),',
     ""),
    ("the Workflow run-population pattern",
     '("workflow-runs", re.compile(r"\\b(\\d[\\d,]*) parallel (?:Workflow )?runs\\b")),',
     ""),
    ("the Workflow agents-and-hours pattern",
     '("agent-hours", re.compile(r"\\b(\\d{1,3}(?:,\\d{3})+|\\d+) agents, (\\d+(?:\\.\\d+)?) ?h\\b")),',
     ""),
    ("the Workflow makespan-share pattern",
     '("makespan-share", re.compile(r"\\b(\\d+(?:\\.\\d+)?)\\s?% of (?:all )?makespan\\b")),',
     ""),
    ("the rule-file self-scope waiver — detector.md's '0 of 825' goes unseen again",
     "not (in_rules or SELF_SCOPE_RE",
     "not (False or SELF_SCOPE_RE"),
    ("the wider net leaks out of configs/rules/ into every document",
     "patterns = PATTERNS + RULE_PATTERNS if in_rules else PATTERNS",
     "patterns = PATTERNS + RULE_PATTERNS"),
    ("the rule-file percent pattern — measured-claims.md's '43%' goes unseen again",
     '("percent", re.compile(r"(?<![\\w.])\\d+(?:\\.\\d+)?\\s?%")),',
     ""),
    ("the spelled-count pattern's count-noun arm",
     'rf"\\b{_SPELLED} (?:of(?: (?:its|the|our)\\b|$)|times\\b|[a-z-]+s (?:were|have|had)\\b)"',
     'rf"(?!x)x"'),
    ("the spelled-count pattern's 'found N' arm",
     'rf"|\\bfound {_SPELLED}\\b", re.I)),',
     'rf"", re.I)),'),
    ("one figure, one finding — a window-share is reported twice",
     "if any(match.start() < end and start < match.end() for start, end in taken):",
     "if False:"),
    ("a derived rule fact loses its derivation command",
     '            f["derived_by"] = _DERIVE_CMD + row["derive"]',
     "            pass"),
    ("STALE detection — a row the rule no longer states passes",
     "        if value not in text:",
     "        if False:"),
    ("an unregistered rule fact is never NEW",
     '        return not f.get("rule_fact")',
     "        return False"),
    ("main() never consults the ledger",
     "    stale = classify_rules(findings, root, registry)",
     "    stale = []"),
    ("--strict ignores a STALE row",
     "return 1 if (args.strict and (new or stale)) else 0",
     "return 1 if (args.strict and new) else 0"),
    ("--derive reports every derivation reproduced",
     'status = "reproduced" if got == value else "MISMATCH"',
     'status = "reproduced"'),
    ("--derive exits 0 when a derivation could not run",
     'return 2 if ("CANNOT-DERIVE" in statuses or not results) else 0',
     "return 0"),
    ("--derive accepts an unknown name and runs nothing",
     "        if unknown:\n",
     "        if False:\n"),
    ("the old detector's matches are never counted — '0 of N' whatever it saw",
     "matched += bool(old.search(line))",
     "matched += 0"),
    ("the tests/*.sh filter — a non-shell file joins the population",
     'if not re.fullmatch(r"tests/[^/]+\\.sh", name):',
     "if False:"),
]}
