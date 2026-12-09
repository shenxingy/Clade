#!/usr/bin/env python3
"""Inventory every hand-typed measurement this repository asserts about itself.

Five audit rounds fixed individual numbers and the count would not fall, because
the mechanism was never named: a measurement gets written into prose once and
nothing ever re-derives it. A re-verification pass on 2026-09-14 put numbers to
that. Of the self-measurements checked, these did not survive:

  "~17% of checked commits"   no invocation reproduces it (19/29/29/33% by
                              sample size); the commit that introduced it is
                              docs-only with no run output
  "241 commits"               not reproducible under any git range tried
                              (256/231/188/258/227)
  "115 of the last 133"       unreproducible: "purely additive" was never
                              defined, and two readings give 75 and 82 of 133
  "~94k lines"                the population named in the same sentence
                              measures 138,115
  "~0.03% of the window"      wrong by roughly two orders of magnitude
  "100% recall / 7.1%"        true when written, ungated, and silently false
                              the moment the corpus or the detector changed

Only the last one had a mechanism available to catch it, and nothing used it.

This script does NOT check whether a number is right — it cannot, and pretending
otherwise is the failure it exists to expose. It reports WHICH self-measurements
are asserted and WHETHER anything derives them, so an underived one is a visible
choice rather than an accident. Report-only by default; --strict exits non-zero
when a NEW underived assertion appears (the baseline below shrinks, never grows).

Path-scoped rules (configs/rules/*.md) get a wider net and a stricter ledger.
Every number in a rule is injected into a session as our own instruction, so
there the self-scope proximity test is waived, any percentage and a spelled
count ("Four of its own instruments") are inventoried too, and every fact found
must be registered in RULE_FACTS beside the command that re-derives it, or the
provenance it was read from. `--rules` prints that ledger; `--derive` runs the
derivations and exits 1 when one no longer reproduces the rule's figure.

Stdlib only: CI's syntax-check job installs no project dependencies.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

SKIP_DIRS = {".git", ".venv", "node_modules", "__pycache__", "dist", "build"}

# A self-measurement is a number this repository states ABOUT ITSELF. Third-party
# statistics (a vendor's benchmark, a cited paper) are somebody else's claim and
# are out of scope — hence the "here/this repo/our" proximity requirement.
SELF_SCOPE_RE = re.compile(
    r"\b(this repo(sitory)?|here|our own|in this tree|measured on this|of ours)\b", re.I
)

PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("rate", re.compile(r"fires on (?:~|roughly |about )?(\d+(?:\.\d+)?)\s?%")),
    ("recall", re.compile(r"(\d+(?:\.\d+)?)\s?% recall")),
    ("false-alarms", re.compile(r"(\d+(?:\.\d+)?)\s?% false alarms?")),
    ("corpus-size", re.compile(r"\b(\d+)-case\b")),
    ("coverage", re.compile(r"\b(\d+(?:\.\d+)?)\s?% of (?:what|test-diff|checked)")),
    ("count-of-n", re.compile(r"\b(\d+) of (?:the last )?(\d+)\b")),
    ("multiple", re.compile(r"\b(\d+(?:\.\d+)?)x more\b")),
    ("loc", re.compile(r"\b(\d+(?:\.\d+)?)k[- ]line\b")),
    ("window-share", re.compile(r"\b(\d+(?:\.\d+)?)\s?% of the window\b")),
    # The Workflow figures. "89 runs / 1,777 agents / 45% of makespan" stood in
    # five files until 2026-10-23, derived from transcripts Claude Code deletes
    # after 30 days; restated then from workflow-scorecard.py --ledger-summary
    # over the author's ledger, which no CI job can read, so they stay
    # underived here. These keep every restatement visible.
    ("workflow-runs", re.compile(r"\b(\d[\d,]*) parallel (?:Workflow )?runs\b")),
    ("agent-hours", re.compile(r"\b(\d{1,3}(?:,\d{3})+|\d+) agents, (\d+(?:\.\d+)?) ?h\b")),
    ("makespan-share", re.compile(r"\b(\d+(?:\.\d+)?)\s?% of (?:all )?makespan\b")),
]

# Kinds that count only when the text around them says the number is ours.
SELF_SCOPED_KINDS = {"count-of-n", "multiple", "loc"}

# ─── Path-scoped rules ──────────────────────────────────────────────────
# A rule file is short, injected into context at the moment a matching file is
# touched, and every figure in it is this repository speaking. So inside
# RULES_DIR the self-scope window is waived and two wider patterns run as well.
# They stay out of the repository-wide scan on purpose: measured on 2026-12-08,
# a bare "N% of" and a spelled count added 31 self-scoped hits elsewhere, and
# roughly a third were not our measurements at all (a vendor's skill-scan rate,
# a blog skill's slop thresholds, schema example copy) that the proximity
# heuristic let through.
RULES_DIR = "configs/rules/"
_SPELLED = r"(?:two|three|four|five|six|seven|eight|nine|ten)"
RULE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("percent", re.compile(r"(?<![\w.])\d+(?:\.\d+)?\s?%")),
    ("spelled-count", re.compile(
        rf"\b{_SPELLED} (?:of(?: (?:its|the|our)\b|$)|times\b|[a-z-]+s (?:were|have|had)\b)"
        rf"|\bfound {_SPELLED}\b", re.I)),
]

# Assertions known to be underived, each a deliberate standing choice rather than
# an oversight. This list SHRINKS. A new entry means either wiring a derivation
# or deleting the claim — not appending here.
BASELINE: set[tuple[str, str]] = {
    # (path, kind) — line numbers deliberately excluded: they churn.
    ("CHANGELOG.md", "count-of-n"),
    ("CHANGELOG.zh-CN.md", "count-of-n"),
    ("docs/research/2026-09-13-ai-legible-code-standards.md", "count-of-n"),
    ("docs/research/2026-09-13-ai-legible-code-standards.md", "coverage"),
    ("docs/research/2026-09-13-ai-legible-code-standards.md", "multiple"),
}

# What actually re-derives a number, and where. Everything else is a literal.
# The detector score is stated in the orchestrator's import DAG, which moved
# from CLAUDE.md to docs/orchestrator-architecture.md on 2026-11-16.
_DETECTOR_SCORE_TEST = ("orchestrator/tests/test_judge_diversity.py"
                        "::test_documented_detector_score_is_derived")
DERIVED_BY = {
    ("docs/orchestrator-architecture.md", "recall"): _DETECTOR_SCORE_TEST,
    ("docs/orchestrator-architecture.md", "false-alarms"): _DETECTOR_SCORE_TEST,
    ("docs/orchestrator-architecture.md", "corpus-size"): _DETECTOR_SCORE_TEST,
}

# DERIVED_BY for the path-scoped rules, one row per FACT rather than per kind:
# a rule file states several facts of one kind, and each needs its own answer.
# The key is (rule file, the text a pattern matched, or for a fact no pattern
# reaches, the literal as written). Each row says one of three things:
#   derived    `derive` names a DERIVATIONS entry; --derive re-runs it and the
#              result must equal the value. `source` is where it was measured.
#   underived  a dated observation nothing in the tree can re-run; `source` is
#              the commit or file it was read from, so it can be re-checked.
#   quoted     not a claim that the number is true: a quoted example of a
#              wrong figure, or of the form a claim should take.
# A rule fact a pattern finds and this map lacks is NEW (--strict fails on it);
# a row whose value no longer appears in its file is STALE. Neither can be
# baselined: the fix is a row here, or a corrected rule.
_DERIVE_CMD = "python3 configs/scripts/check-asserted-numbers.py --derive "
_RE_VERIFICATION = "check-asserted-numbers.py docstring (re-verification, 2026-09-14)"
RULE_FACTS: dict[tuple[str, str], dict[str, str]] = {
    ("configs/rules/detector.md", "0 of 825"): {
        "status": "derived", "derive": "detector-shell-assertions",
        "source": "4aa865d2 (judge_diversity.py's _ASSERT_RE comment)"},
    ("configs/rules/measured-claims.md", "43%"): {
        "status": "derived", "derive": "sibling-round-share",
        "source": "check-sibling-facts.py header: round 5, 10 of 23 findings"},
    ("configs/rules/measured-claims.md", "89.3%"): {
        "status": "quoted",
        "source": "an example of the form a claim should take; not a Clade measurement"},
    ("configs/rules/measured-claims.md", "Five self-measurements were"): {
        "status": "underived", "source": _RE_VERIFICATION},
    ("configs/rules/measured-claims.md", "17%"): {
        "status": "quoted", "source": _RE_VERIFICATION},
    ("configs/rules/measured-claims.md", "241 commits"): {
        "status": "quoted", "source": _RE_VERIFICATION},
    ("configs/rules/measured-claims.md", "115 of the last 133"): {
        "status": "quoted", "source": _RE_VERIFICATION},
    ("configs/rules/measured-claims.md", "94k lines"): {
        "status": "quoted", "source": _RE_VERIFICATION},
    ("configs/rules/measured-claims.md", "0.03% of the window"): {
        "status": "quoted", "source": _RE_VERIFICATION},
    ("configs/rules/tests.md", "Four of"): {
        "status": "underived", "source": "b081fb0e (2026-09-17): a count dated in the rule"},
    ("configs/rules/tests.md", "0%"): {
        "status": "quoted", "source": "the misleading output a zero-denominator rate prints"},
    ("configs/rules/tests.md", "found three"): {
        "status": "underived", "source": "#185's first commit: the first property runs found three"},
    ("configs/rules/shell-scripts.md", "four times"): {
        "status": "underived", "source": "b081fb0e (2026-09-17): one session's incident"},
}


def iter_markdown(root: Path):
    for path in sorted(root.rglob("*.md")):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        yield path


def scan(root: Path) -> list[dict]:
    findings: list[dict] = []
    for path in iter_markdown(root):
        rel = path.relative_to(root).as_posix()
        in_rules = rel.startswith(RULES_DIR)
        patterns = PATTERNS + RULE_PATTERNS if in_rules else PATTERNS
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for lineno, line in enumerate(lines, 1):
            # Self-scope is judged over a small window: the claim and its
            # sentence often wrap, and "here" lands on the next line as often
            # as on this one.
            window = " ".join(lines[max(0, lineno - 3):lineno + 2])
            taken: list[tuple[int, int]] = []
            for kind, pattern in patterns:
                match = pattern.search(line)
                if not match:
                    continue
                # One figure, one finding: "0.03% of the window" is a
                # window-share, not also a percent.
                if any(match.start() < end and start < match.end() for start, end in taken):
                    continue
                if kind in SELF_SCOPED_KINDS and not (in_rules or SELF_SCOPE_RE.search(window)):
                    continue
                taken.append(match.span())
                findings.append({
                    "file": rel,
                    "line": lineno,
                    "kind": kind,
                    "value": match.group(0).strip(),
                    "derived_by": DERIVED_BY.get((rel, kind)),
                    "text": line.strip()[:120],
                })
    return findings


def classify_rules(findings: list[dict], root: Path,
                   registry: dict[tuple[str, str], dict[str, str]]) -> list[dict]:
    """Attach each rule finding's RULE_FACTS row; return the rows gone STALE."""
    for f in findings:
        if not f["file"].startswith(RULES_DIR):
            continue
        row = registry.get((f["file"], f["value"]))
        f["rule_fact"] = row
        if row and row.get("derive"):
            f["derived_by"] = _DERIVE_CMD + row["derive"]
    stale = []
    for (rel, value), row in sorted(registry.items()):
        try:
            text = (root / rel).read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
        if value not in text:
            stale.append({"file": rel, "value": value, **row})
    return stale


def is_new(f: dict) -> bool:
    """An underived finding nobody chose to leave underived."""
    if f["file"].startswith(RULES_DIR):
        return not f.get("rule_fact")
    return not f["derived_by"] and (f["file"], f["kind"]) not in BASELINE


# ─── Derivations ────────────────────────────────────────────────────────
class CannotDerive(Exception):
    """The input a derivation needs is not here. Never a pass."""


def _git(root: Path, *args: str) -> str:
    try:
        proc = subprocess.run(["git", "-C", str(root), *args], capture_output=True,
                              text=True, errors="replace", timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise CannotDerive(f"git {args[0]}: {exc}") from exc
    if proc.returncode != 0:
        raise CannotDerive(f"git {' '.join(args)}: {proc.stderr.strip()[:160]}")
    return proc.stdout


def _module_regex(source: str, name: str) -> re.Pattern[str]:
    """The pattern a module binds to NAME with re.compile(<literal>), read by AST."""
    for node in ast.walk(ast.parse(source)):
        if (isinstance(node, ast.Assign) and isinstance(node.value, ast.Call)
                and any(isinstance(t, ast.Name) and t.id == name for t in node.targets)
                and node.value.args):
            return re.compile(ast.literal_eval(node.value.args[0]))
    raise CannotDerive(f"no {name} = re.compile(...) in that source")


# The parent of 4aa865d2, the commit that widened the detector: its tree is the
# one the rule's "0 of 825" was measured on.
DETECTOR_REV = "e0cc0e79023613fad7b006442b41eecbfe222469"
_SHELL_HELPER_RE = re.compile(r"\bassert_[a-z_]+")


def derive_shell_assertions(root: Path, rev: str) -> str:
    """How many tests/*.sh lines naming an assert_* helper the detector of REV matched."""
    try:
        _git(root, "cat-file", "-e", f"{rev}^{{commit}}")
    except CannotDerive:
        raise CannotDerive(f"commit {rev[:12]} is not in this clone (a shallow checkout?)") from None
    old =_module_regex(_git(root, "show", f"{rev}:orchestrator/judge_diversity.py"), "_ASSERT_RE")
    population = matched = 0
    for name in _git(root, "ls-tree", "--name-only", rev, "tests/").split():
        if not re.fullmatch(r"tests/[^/]+\.sh", name):
            continue
        for line in _git(root, "show", f"{rev}:{name}").splitlines():
            if _SHELL_HELPER_RE.search(line):
                population += 1
                matched += bool(old.search(line))
    if not population:
        raise CannotDerive(f"no tests/*.sh line at {rev[:8]} names an assert_* helper")
    return f"{matched} of {population}"


def derive_sibling_round_share(root: Path) -> str:
    """Round 5's sibling share, from the counts check-sibling-facts.py records."""
    path = root / "configs/scripts/check-sibling-facts.py"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise CannotDerive(str(exc)) from exc
    m = re.search(r"round 5:\s+(\d+) of (\d+)", text)
    if not m or not int(m.group(2)):
        raise CannotDerive("check-sibling-facts.py no longer records round 5's counts")
    return f"{round(100 * int(m.group(1)) / int(m.group(2)))}%"


DERIVATIONS = {
    "detector-shell-assertions": lambda root: derive_shell_assertions(root, DETECTOR_REV),
    "sibling-round-share": derive_sibling_round_share,
}


def run_derivations(root: Path, registry: dict[tuple[str, str], dict[str, str]],
                    derivations: dict, names: list[str] | None = None) -> list[dict]:
    results = []
    for (rel, value), row in sorted(registry.items()):
        name = row.get("derive")
        if not name or (names and name not in names):
            continue
        try:
            got = derivations[name](root)
            status = "reproduced" if got == value else "MISMATCH"
        except CannotDerive as exc:
            got, status = str(exc), "CANNOT-DERIVE"
        results.append({"file": rel, "value": value, "derive": name,
                        "got": got, "status": status})
    return results


def print_rules(findings: list[dict], stale: list[dict],
                registry: dict[tuple[str, str], dict[str, str]]) -> None:
    """The rule-facts ledger: every fact beside what re-derives it, or its source."""
    lines_of: dict[tuple[str, str], list[int]] = {}
    for f in findings:
        if f["file"].startswith(RULES_DIR):
            lines_of.setdefault((f["file"], f["value"]), []).append(f["line"])
    stale_keys = {(r["file"], r["value"]) for r in stale}
    unregistered = [f for f in findings if f["file"].startswith(RULES_DIR) and not f.get("rule_fact")]
    counts = {k: sum(1 for r in registry.values() if r["status"] == k)
              for k in ("derived", "underived", "quoted")}
    print(f"path-scoped rule facts: {len(registry)} registered ({counts['derived']} derived,"
          f" {counts['underived']} underived, {counts['quoted']} quoted),"
          f" {len(unregistered)} unregistered, {len(stale)} stale")
    for (rel, value), row in sorted(registry.items()):
        where = ",".join(map(str, lines_of.get((rel, value), []))) or "hand-registered"
        mark = "STALE" if (rel, value) in stale_keys else row["status"]
        how = _DERIVE_CMD + row["derive"] if row.get("derive") else row["source"]
        print(f"  {mark:<9} {rel}:{where}  \"{value}\"")
        print(f"            <- {how}")
    for f in unregistered:
        print(f"  NEW       {f['file']}:{f['line']}  {f['kind']}={f['value']}")
        print(f"            {f['text']}")
    if unregistered or stale:
        print("\nEvery rule fact needs a RULE_FACTS row: the derivation that re-runs it,")
        print("the source it was read from, or 'quoted'. A STALE row names text the rule")
        print("no longer states: correct the row, or the rule.")


def main(argv: list[str] | None = None, root: Path = REPO,
         registry: dict | None = None, derivations: dict | None = None) -> int:
    registry = RULE_FACTS if registry is None else registry
    derivations = DERIVATIONS if derivations is None else derivations
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--strict", action="store_true",
                    help="exit 1 on an underived assertion outside the baseline,"
                         " an unregistered rule fact, or a stale RULE_FACTS row")
    ap.add_argument("--rules", action="store_true",
                    help="print the path-scoped rules' facts beside what re-derives each")
    ap.add_argument("--derive", nargs="*", metavar="NAME",
                    help="re-run the rule facts' derivations (all, or the NAMEs given);"
                         " exit 1 on a mismatch, 2 when one could not run")
    ap.add_argument("--self-test", action="store_true",
                    help="prove this script can still report a finding")
    args = ap.parse_args(argv)

    if args.self_test:
        return self_test()

    if args.derive is not None:
        unknown = [n for n in args.derive if n not in derivations]
        if unknown:
            print(f"unknown derivation {', '.join(unknown)}; valid: {', '.join(sorted(derivations))}",
                  file=sys.stderr)
            return 2
        results = run_derivations(root, registry, derivations, args.derive)
        if args.json:
            print(json.dumps(results, indent=2))
        else:
            for r in results:
                print(f"  {r['status']:<13} {r['file']}  \"{r['value']}\"  [{r['derive']}]"
                      f"  got: {r['got']}")
            ran = sum(1 for r in results if r["status"] != "CANNOT-DERIVE")
            print(f"ran {ran}/{len(results)} derivations")
        statuses = {r["status"] for r in results}
        if "MISMATCH" in statuses:
            return 1
        return 2 if ("CANNOT-DERIVE" in statuses or not results) else 0

    findings = scan(root)
    stale = classify_rules(findings, root, registry)
    derived = [f for f in findings if f["derived_by"]]
    undederived = [f for f in findings if not f["derived_by"]]
    new = [f for f in undederived if is_new(f)]

    if args.json:
        print(json.dumps({
            "total": len(findings),
            "derived": len(derived),
            "underived": len(undederived),
            "new": new,
            "stale": stale,
            "findings": findings,
        }, indent=2))
    elif args.rules:
        print_rules(findings, stale, registry)
    else:
        print(f"self-measurements asserted in prose: {len(findings)}")
        print(f"  derived by something            : {len(derived)}")
        print(f"  underived                       : {len(undederived)}"
              f" ({len(BASELINE)} baselined, {len(new)} new)")
        for f in derived:
            print(f"  ok   {f['file']}:{f['line']}  {f['kind']}={f['value']}"
                  f"  <- {f['derived_by']}")
        for f in undederived:
            mark = "NEW " if is_new(f) else "base"
            print(f"  {mark} {f['file']}:{f['line']}  {f['kind']}={f['value']}")
            print(f"        {f['text']}")
        for r in stale:
            print(f"  STALE {r['file']}  \"{r['value']}\" is in RULE_FACTS but not in the rule")
        if new:
            print("\nA new underived self-measurement is a choice to make explicit:")
            print("  derive it, delete it, or add it to BASELINE with a reason")
            print("  (a rule fact: a RULE_FACTS row; see --rules).")

    return 1 if (args.strict and (new or stale)) else 0


def self_test() -> int:
    """One positive and one negative control, on a throwaway tree.

    The whole point of this script is that an instrument reporting a clean zero
    and an instrument that cannot fire look identical.
    """
    import tempfile

    failures = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "docs").mkdir()

        # NEGATIVE control: a third-party statistic must NOT be reported.
        (root / "docs" / "vendor.md").write_text(
            "Their benchmark shows 2.3x more verbose output than the baseline.\n",
            encoding="utf-8",
        )
        found = scan(root)
        if found:
            failures.append(f"negative control fired on a third-party number: {found}")

        # POSITIVE control: the same shape, scoped to this repo, must be reported.
        (root / "docs" / "ours.md").write_text(
            "Agent code in this repository is 2.3x more verbose than ours was.\n",
            encoding="utf-8",
        )
        found = scan(root)
        if not any(f["kind"] == "multiple" for f in found):
            failures.append(f"positive control did not fire: {found}")

        # POSITIVE control 2: a rate claim, which needs no self-scope window.
        (root / "docs" / "rate.md").write_text("It fires on ~17% of commits.\n",
                                               encoding="utf-8")
        found = scan(root)
        if not any(f["kind"] == "rate" for f in found):
            failures.append(f"rate control did not fire: {found}")

        # POSITIVE control 3: a Workflow figure with its population, the shape
        # the 2026-10-23 restatement uses. Each part is its own kind.
        (root / "docs" / "workflow.md").write_text(
            "Over 12 parallel runs (1,234 agents, 56 h), 7.5% of makespan was one agent.\n",
            encoding="utf-8",
        )
        kinds = {f["kind"] for f in scan(root)}
        for kind in ("workflow-runs", "agent-hours", "makespan-share"):
            if kind not in kinds:
                failures.append(f"workflow control did not report {kind}: {sorted(kinds)}")

    failures += _self_test_rules()

    if failures:
        for f in failures:
            print(f"SELF-TEST FAILED: {f}")
        return 1
    print("SELF-TEST PASSED: negative control silent, all three positive controls fired;"
          " rule facts inventoried, registered, staled and derived through main()")
    return 0


def _run_main(argv: list[str], root: Path, registry: dict, derivations: dict) -> tuple[int, str]:
    import contextlib
    import io

    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        rc = main(argv, root, registry, derivations)
    return rc, out.getvalue()


def _self_test_rules() -> list[str]:
    """Rule files: the wider net, the ledger and the derivations, through main()."""
    import tempfile

    failures: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        rules = root / "configs" / "rules"
        rules.mkdir(parents=True)
        (root / "docs").mkdir()
        rule = "configs/rules/r.md"
        # No self-scope word anywhere: in a rule file none is needed.
        (root / rule).write_text(
            "---\npaths: x\n---\n"
            "- the detector saw **0 of 825** real assertions.\n"
            "- 43% of one audit round's findings were siblings.\n"
            "- Four of\n  its own instruments failed.\n"
            "- the first runs found three defects.\n"
            "- the figure was ~0.03% of the window.\n",
            encoding="utf-8")
        # The same text outside RULES_DIR keeps the narrow, self-scoped net.
        (root / "docs" / "plain.md").write_text(
            "- the detector saw 0 of 825 real assertions.\n- 43% of runs were short.\n",
            encoding="utf-8")

        found = scan(root)
        got = sorted((f["kind"], f["value"]) for f in found if f["file"] == rule)
        want = sorted([("count-of-n", "0 of 825"), ("percent", "43%"),
                       ("spelled-count", "Four of"), ("spelled-count", "found three"),
                       ("window-share", "0.03% of the window")])
        if got != want:
            failures.append(f"rule-file inventory: want {want}, got {got}")
        if any(f["file"] == "docs/plain.md" for f in found):
            failures.append("the rule-file net leaked outside configs/rules/: "
                            f"{[f['value'] for f in found if f['file'] == 'docs/plain.md']}")

        def row(status: str, derive: str = "") -> dict[str, str]:
            return {"status": status, "source": "self-test", **({"derive": derive} if derive else {})}

        full = {(rule, "0 of 825"): row("derived", "fake"), (rule, "43%"): row("underived"),
                (rule, "Four of"): row("quoted"), (rule, "found three"): row("underived"),
                (rule, "0.03% of the window"): row("quoted")}
        rc, out = _run_main(["--strict", "--json"], root, full, {})
        report = json.loads(out)
        if rc != 0 or report["new"] or report["stale"]:
            failures.append(f"a fully registered rule file is not clean: rc={rc} new={report['new']}")
        if not any(f["value"] == "0 of 825" and f["derived_by"] for f in report["findings"]):
            failures.append("a derived rule fact did not carry its derivation command")

        rc, out = _run_main(["--strict", "--json"], root, {**full, (rule, "99 of 100"): row("quoted")}, {})
        if rc != 1 or [r["value"] for r in json.loads(out)["stale"]] != ["99 of 100"]:
            failures.append(f"a RULE_FACTS row the rule no longer states was not STALE: rc={rc}")

        partial = {k: v for k, v in full.items() if k[1] != "43%"}
        rc, out = _run_main(["--strict", "--json"], root, partial, {})
        if rc != 1 or [f["value"] for f in json.loads(out)["new"]] != ["43%"]:
            failures.append(f"an unregistered rule fact was not NEW: rc={rc}")

        def boom(_root: Path) -> str:
            raise CannotDerive("input missing")

        for label, fn, want_rc in (("reproduced", lambda _r: "0 of 825", 0),
                                   ("mismatch", lambda _r: "1 of 825", 1),
                                   ("cannot-derive", boom, 2)):
            rc, _ = _run_main(["--derive"], root, full, {"fake": fn})
            if rc != want_rc:
                failures.append(f"--derive on a {label} derivation exited {rc}, want {want_rc}")
        # Beside a valid name, so the refusal cannot hide behind "ran nothing".
        rc, _ = _run_main(["--derive", "fake", "nope"], root, full, {"fake": lambda _r: "0 of 825"})
        if rc != 2:
            failures.append(f"--derive with an unknown name exited {rc}, want 2")

        # The two real derivations, on inputs built here.
        (root / "configs" / "scripts").mkdir()
        (root / "configs" / "scripts" / "check-sibling-facts.py").write_text(
            "    round 5: 10 of 23   siblings\n", encoding="utf-8")
        try:
            share = derive_sibling_round_share(root)
        except CannotDerive as exc:
            share = f"CannotDerive: {exc}"
        if share != "43%":
            failures.append(f"sibling-round-share derived {share!r}, want '43%'")

        failures += _self_test_git_derivation(root / "git")
    return failures


def _self_test_git_derivation(repo: Path) -> list[str]:
    (repo / "orchestrator").mkdir(parents=True)
    (repo / "tests" / "lib").mkdir(parents=True)
    (repo / "orchestrator" / "judge_diversity.py").write_text(
        'import re\n_ASSERT_RE = re.compile(\n    r"\\bassert\\b"\n    r"|\\bexpect\\(")\n',
        encoding="utf-8")
    (repo / "tests" / "test-a.sh").write_text(
        "assert_eq a b\nassert_contains x y\nassert_eq c d  # assert c is d\necho done\n",
        encoding="utf-8")
    (repo / "tests" / "notes.md").write_text("assert_eq is the helper\n", encoding="utf-8")
    (repo / "tests" / "lib" / "h.sh").write_text("assert_eq() { :; }\n", encoding="utf-8")
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
           "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null"]
    try:
        for cmd in (["init", "-q"], ["add", "-A"], ["commit", "-q", "--no-verify", "-m", "fixture"]):
            subprocess.run(git + cmd, check=True, capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        return [f"could not build the git fixture for detector-shell-assertions: {exc}"]
    failures = []
    try:
        got = derive_shell_assertions(repo, "HEAD")
    except CannotDerive as exc:
        got = f"CannotDerive: {exc}"
    # Three helper lines in tests/*.sh; the old pattern sees only the one whose
    # comment says "assert". tests/notes.md and tests/lib/ are not counted.
    if got != "1 of 3":
        failures.append(f"detector-shell-assertions derived {got!r} on the fixture, want '1 of 3'")
    try:
        derive_shell_assertions(repo, "0" * 40)
        failures.append("a revision missing from the clone derived a value instead of CannotDerive")
    except CannotDerive:
        pass
    return failures


if __name__ == "__main__":
    sys.exit(main())
