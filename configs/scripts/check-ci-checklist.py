#!/usr/bin/env python3
"""Assert docs/ci-gates.md's pre-commit checklist covers every gate CI enforces.

`docs/ci-gates.md` (part of CLAUDE.md until 2026-11-16) tells a contributor
to run a numbered list "to ensure CI will pass". Nothing checked that claim,
and it has now drifted twice:

  2026-08-22 (`df802c3`)  the list covered 4 of CI's 7 gates
  2026-08-29              7 of 11 syntax-check gates, 0 of 17 shell suites,
                          and no mention of validate-plugin.yml at all

Both times the fix was to edit prose, and the file's closing instruction — "If
you add a CI step, add it here in the same commit" — was the only thing holding
the invariant. That is a convention, not a control, which is why a third
recurrence was a matter of time.

The check is deliberately coarse: it compares the set of INVOKED ARTEFACTS
(script paths, test files, eval entrypoints, and a few named commands) rather
than command strings, because a checklist entry legitimately differs from its
CI counterpart in flags, working directory, and shell quoting. What must not
differ is *which gates exist*.

Exit 0 when every CI-enforced artefact appears in the checklist, item 12's
`for t in` loop lists exactly the suites the shell-test jobs run, and every
script, suite and eval either side names is in the tree, 1 otherwise.
"""

from __future__ import annotations

import os
import re
import shlex
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW_DIR = REPO_ROOT / ".github" / "workflows"
CHECKLIST_DOC = REPO_ROOT / "docs" / "ci-gates.md"
CHECKLIST_REL = "docs/ci-gates.md"
CHECKLIST_HEADING = "## CI (GitHub Actions)"

# Workflows that cannot run on a contributor's machine, so the checklist has
# nothing to say about them. Both trigger on `pull_request_target` and act on
# the GitHub API rather than the working tree.
SKIP_WORKFLOWS = {
    "pr-honeypot-check.yml": "runs on the PR body via the GitHub API",
    "vouch-gate.yml": "acts on the PR author via the GitHub API",
}

# Jobs that need credentials a contributor is not expected to have. They print
# SKIP and exit 0 without them, so they are not part of a local pre-commit run.
SKIP_JOBS = {
    "real-api-loop": "key-gated live-API tier (workflow_dispatch/weekly only)",
    "provider-live-anthropic": "key-gated read-only catalog smoke",
    "provider-live-openai": "key-gated read-only catalog smoke",
    "dependency-audit": "weekly/dispatch only — advisories land without a code change",
}

# Artefacts CI invokes, recognised by shape. Each pattern's first group is the
# identity compared against the checklist.
ARTEFACT_PATTERNS = (
    re.compile(r"(configs/scripts/[A-Za-z0-9_.-]+\.(?:py|sh))"),
    re.compile(r"(tests/[A-Za-z0-9_.-]+\.sh)"),
    re.compile(r"(evals/[A-Za-z0-9_.-]+\.py)"),
    re.compile(r"\b(py_compile)\b"),
    re.compile(r"\b(pytest)\b"),
    re.compile(r"(claude plugin validate)"),
    re.compile(r"\b(ruff)\b"),
    # Added the same commit as the mypy step, per the rule stated directly
    # below — the ruff step is the recorded precedent for what happens when a
    # new kind of gate lands without its pattern: this script stayed green with
    # the checklist missing it.
    re.compile(r"\b(mypy)\b"),
    # The web-lint job's gate. `npm run lint` runs eslint through the
    # package.json script, so the word `eslint` never appears in ci.yml and a
    # pattern on it would match nothing — the ruff blind spot again.
    re.compile(r"(npm run lint)"),
    # The board job. `pytest` alone is the identity of another suite above.
    re.compile(r"(pytest board)/tests\b"),
    # The guard candidate is built and exercised separately from installed hooks.
    re.compile(r"\b(go mod verify|gofmt -l|go vet|go test|python3 build\.py|sha256sum -c SHA256SUMS)\b"),
    re.compile(r"\b(unittest discover -s tests)\b"),
)

# ARTEFACT_PATTERNS is an ALLOWLIST, and that is this check's own blind spot:
# a CI step invoking a tool no pattern above names is invisible here, so the
# gate reports "covers all N gates" while the new step goes undocumented. It
# happened the day the ruff step landed — `ruff check --config ...` matched
# nothing, and this script stayed green with the checklist missing it. Adding a
# new KIND of gate to CI therefore means adding its pattern here in the same
# commit. Parsing arbitrary shell to do better is not worth it; noticing that
# the list is a list is.


def _job_blocks(text: str) -> dict[str, str]:
    """Split a workflow into {job name: body}. Jobs are two-space keys."""
    starts = [(m.group(1), m.start()) for m in re.finditer(r"^  ([a-z][\w-]*):\s*$", text, re.M)]
    blocks: dict[str, str] = {}
    for i, (name, start) in enumerate(starts):
        end = starts[i + 1][1] if i + 1 < len(starts) else len(text)
        blocks[name] = text[start:end]
    return blocks


def _artefacts(text: str) -> set[str]:
    found: set[str] = set()
    for pattern in ARTEFACT_PATTERNS:
        found.update(m.group(1) for m in pattern.finditer(text))
    return found


def ci_artefacts() -> dict[str, set[str]]:
    """Every artefact CI enforces on push/PR, grouped by "workflow:job"."""
    enforced: dict[str, set[str]] = {}
    for workflow in sorted(WORKFLOW_DIR.glob("*.yml")):
        if workflow.name in SKIP_WORKFLOWS:
            continue
        text = workflow.read_text(encoding="utf-8")
        for job, body in _job_blocks(text).items():
            if job in SKIP_JOBS:
                continue
            found = _artefacts(body)
            if found:
                enforced[f"{workflow.name}:{job}"] = found
    return enforced


def checklist_artefacts() -> set[str]:
    text = CHECKLIST_DOC.read_text(encoding="utf-8")
    start = text.find(CHECKLIST_HEADING)
    if start == -1:
        print(f"check-ci-checklist: '{CHECKLIST_HEADING}' section missing from {CHECKLIST_REL}",
              file=sys.stderr)
        raise SystemExit(1)
    end = text.find("\n## ", start + len(CHECKLIST_HEADING))
    section = text[start:end if end != -1 else len(text)]
    return _artefacts(section) | set(looped_suites(section))


def looped_suites(section: str) -> list[str]:
    """The suites the checklist's `for t in` loop (item 12) runs, as paths.

    The checklist loops over suite names rather than spelling out 46 paths:
      for t in loop checks skill-routing ...; do bash "tests/test-$t.sh"
    Every such loop in the section counts, so a second loop would be read as
    part of the same list.
    """
    suites: list[str] = []
    for match in re.finditer(r"for t in ([^;]+); do", section):
        for name in match.group(1).replace("\\", " ").split():
            suites.append(f"tests/test-{name}.sh")
    return suites


def _is_shell_test_job(name: str) -> bool:
    """Shell Tests is split across every job whose id starts with `shell-tests`
    (shell-tests, shell-tests-ci-local, shell-tests-compat, shell-tests-sync)."""
    return name == "shell-tests" or name.startswith("shell-tests-")


# Coverage asks whether a suite is NAMED anywhere in the section, and the
# section names suites in prose as well as in the loop: item 12's own comment
# names tests/test-mutant-dispatch.sh, and the jobs-at-once paragraph names
# tests/test-ci-local-parallel.sh. So dropping `ci-local-parallel` from the loop
# still passed, while the loop — the one line a contributor actually runs, and
# the list item 12 calls "every suite the shell-test jobs run" — no longer ran
# it. This compares the loop itself with the shell-test jobs, both ways.
def loop_drift() -> list[str]:
    """Suites a shell-tests* job runs that the loop leaves out, and suites the
    loop runs that no shell-tests* job does."""
    workflow = WORKFLOW_DIR / "ci.yml"
    if not workflow.exists():
        return []
    run_by: dict[str, list[str]] = {}
    for job, body in _job_blocks(workflow.read_text(encoding="utf-8")).items():
        if not _is_shell_test_job(job):
            continue
        for suite in re.findall(r"tests/[A-Za-z0-9_.-]+\.sh", body):
            run_by.setdefault(suite, []).append(f"ci.yml:{job}")
    if not run_by:
        return []

    text = CHECKLIST_DOC.read_text(encoding="utf-8")
    start = text.find(CHECKLIST_HEADING)
    end = text.find("\n## ", start + len(CHECKLIST_HEADING))
    looped = set(looped_suites(text[start:end if end != -1 else len(text)]))

    problems = [
        f"  {suite} — run by {', '.join(sorted(set(jobs)))}, missing from the loop"
        for suite, jobs in sorted(run_by.items()) if suite not in looped
    ]
    problems += [
        f"  {suite} — in the loop, but no shell-tests job runs it"
        for suite in sorted(looped - set(run_by))
    ]
    return problems


# A documented command that cannot execute is worse than a missing one: it
# reads as covered. `CLAUDE.md` carried
# `configs/scripts/checks.sh shellcheck …` for months — mode 100644, no `bash`
# prefix, so it exited 126 every time — while this script reported the gate
# covered, because coverage compares which artefacts are NAMED, not whether the
# line runs.
INTERPRETERS = {"bash", "sh", "zsh", "python", "python3", "node", "env", "sudo"}


def unrunnable_commands() -> list[str]:
    """Documented lines that invoke a repo file directly without an interpreter."""
    text = CHECKLIST_DOC.read_text(encoding="utf-8")
    start = text.find(CHECKLIST_HEADING)
    if start == -1:
        return []
    end = text.find("\n## ", start + len(CHECKLIST_HEADING))
    section = text[start:end if end != -1 else len(text)]

    problems: list[str] = []
    for raw in section.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("|"):
            continue
        try:
            first = shlex.split(line)[0]
        except ValueError:
            continue
        if Path(first).name in INTERPRETERS:
            continue
        if not first.startswith(("configs/", "tests/", "orchestrator/", "./")):
            continue
        target = REPO_ROOT / first
        if not target.exists():
            problems.append(f"  {first} — documented but does not exist")
        elif not os.access(target, os.X_OK):
            problems.append(
                f"  {first} — not executable, so this line exits 126; "
                f"prefix it with `bash` or chmod +x"
            )
    return problems


# A named file must also exist. Coverage compares which artefacts are NAMED, so
# a suite that CI runs and the checklist lists, but that is not in the tree,
# kept this script green while CI's own `bash tests/test-x.sh` step would fail
# (noted in the #208 review). Paths are relative to the directory they run
# from: the repository root, except evals/, which every caller reaches through
# `cd orchestrator`.
ARTEFACT_HOMES = {"evals": "orchestrator"}


def missing_files(enforced: dict[str, set[str]], documented: set[str]) -> list[str]:
    """Script, suite and eval paths that CI or the checklist names, absent from the tree."""
    named: dict[str, list[str]] = {}
    for where, artefacts in sorted(enforced.items()):
        for artefact in artefacts:
            named.setdefault(artefact, []).append(f"run by {where}")
    for artefact in documented:
        named.setdefault(artefact, []).append(f"listed in {CHECKLIST_REL}")

    problems: list[str] = []
    for artefact, by in sorted(named.items()):
        if "/" not in artefact:  # a named command (pytest, ruff), not a file
            continue
        home = REPO_ROOT / ARTEFACT_HOMES.get(artefact.split("/", 1)[0], "")
        if not (home / artefact).is_file():
            problems.append(f"  {artefact} — {', '.join(by)}, but no such file")
    return problems


def prose_counts() -> tuple[list[str], int]:
    """The counts docs/ci-gates.md states in prose about ci.yml's own jobs, as
    (problems, how many it found and checked).

    Both had drifted by 2026-09-02 — "18 suites" against a list of 19 two lines
    below it, and "11 gates" against 17 in the workflow — and both are exactly
    the kind of number a reader trusts and never rechecks. This script already
    parses both sides; comparing them costs nothing.

    A count reworded out of its pattern is skipped, so it is no longer checked:
    the Shell Tests split's rewording did that to both suite counts, and this
    passed on any number. The success line says how many it checked, and
    test_doc_pinned_gates.py pins that number on the live tree.
    """

    problems: list[str] = []
    checked = 0
    workflow = WORKFLOW_DIR / "ci.yml"
    if not workflow.exists():
        return problems, checked
    text = workflow.read_text(encoding="utf-8")
    checklist = CHECKLIST_DOC.read_text(encoding="utf-8")

    def _job(name: str) -> str:
        if f"\n  {name}:" not in text:
            return ""
        after = text.split(f"\n  {name}:", 1)[1]
        return re.split(r"\n  [a-z][a-z0-9-]*:\n", after)[0]

    gates = [
        n
        for n in re.findall(r"^      - name: (.+)$", _job("syntax-check"), re.M)
        if n.strip() != "Set up Python"
    ]
    # The suite count docs/ci-gates.md states must be summed across every
    # shell-tests* job, not read off the one job that kept the plain name.
    suites: list[str] = []
    for job_name, body in _job_blocks(text).items():
        if _is_shell_test_job(job_name):
            suites.extend(re.findall(r"^      - name: Run ", body, re.M))

    for count, pattern, what in (
        (len(gates), r"`syntax-check` \((\d+) gates\)", "syntax-check gates"),
        (len(suites), r"shell-test jobs run — all (\d+)", "shell-tests suites"),
        (len(suites), r"\((\d+) suites total across the four\)", "shell-tests suites"),
    ):
        if not count:
            continue
        found = re.search(pattern, checklist)
        if not found:
            continue
        checked += 1
        if int(found.group(1)) != count:
            problems.append(
                f"{CHECKLIST_REL} says {found.group(1)} {what}; ci.yml has {count}"
            )
    return problems, checked


def main() -> int:
    if not CHECKLIST_DOC.is_file():
        print(f"check-ci-checklist: {CHECKLIST_REL} is missing, so CI's gates cannot "
              "be checked against it", file=sys.stderr)
        return 1

    drifted, counts_checked = prose_counts()
    if drifted:
        print(
            f"check-ci-checklist: {CHECKLIST_REL} states counts about ci.yml that ci.yml "
            "contradicts — these are numbers a reader trusts and never rechecks:",
            file=sys.stderr,
        )
        for line in drifted:
            print(f"  {line}", file=sys.stderr)
        return 1

    unrunnable = unrunnable_commands()
    if unrunnable:
        print(
            f"check-ci-checklist: the {CHECKLIST_REL} pre-commit checklist documents "
            "commands that cannot run:",
            file=sys.stderr,
        )
        for line in unrunnable:
            print(line, file=sys.stderr)
        return 1

    enforced = ci_artefacts()
    documented = checklist_artefacts()

    absent = missing_files(enforced, documented)
    if absent:
        print(
            f"check-ci-checklist: CI or the {CHECKLIST_REL} checklist names files that "
            "are not in the tree, so the step that runs them fails:",
            file=sys.stderr,
        )
        for line in absent:
            print(line, file=sys.stderr)
        return 1

    unlooped = loop_drift()
    if unlooped:
        print(
            f"check-ci-checklist: the `for t in` loop under item 12 of {CHECKLIST_REL} "
            "is not the list of suites the shell-test jobs run, so running it is not "
            "running them:",
            file=sys.stderr,
        )
        for line in unlooped:
            print(line, file=sys.stderr)
        return 1

    missing: list[tuple[str, str]] = []
    for where, artefacts in sorted(enforced.items()):
        for artefact in sorted(artefacts - documented):
            missing.append((where, artefact))

    if not missing:
        total = len({a for group in enforced.values() for a in group})
        counts = (f", and the {counts_checked} counts it states about ci.yml match it"
                  if counts_checked else "")
        print(
            f"check-ci-checklist: {CHECKLIST_REL} covers all {total} CI-enforced gates, "
            f"every documented command is runnable{counts} ✓"
        )
        return 0

    print(
        f"check-ci-checklist: CI enforces gates the {CHECKLIST_REL} pre-commit checklist "
        "does not mention, so a local run can be green against a checklist that "
        "does not cover the build:",
        file=sys.stderr,
    )
    for where, artefact in missing:
        print(f"  {artefact}  (enforced by {where})", file=sys.stderr)
    print(
        f"\nAdd them under '{CHECKLIST_HEADING}' in {CHECKLIST_REL}, in the same commit "
        "as the CI change.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
