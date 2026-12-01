#!/usr/bin/env python3
"""fast_run_agents.py — how the fast-run dispatcher starts Claude Code, Codex and Kimi workers.

Each worker is a separate headless process with its own session, in its own git
worktree. Per-session subagent limits therefore never bound the run's width: that
is set by the dispatcher's slots, its memory admission and the plan's DAG.

  claude  claude -p --dangerously-skip-permissions --verbose --output-format
          stream-json --include-partial-messages [--effort E] [--model M] < prompt
          (partial messages stream every token, so a long model turn is visible
          progress and never reads as a stall)
  codex   codex exec -C WORKTREE --dangerously-bypass-approvals-and-sandbox --json
          -o LAST [-c model_reasoning_effort="E"] [-m M] - < prompt
  kimi    kimi -p PROMPT --output-format stream-json [-m M] < /dev/null
          (prompt mode already runs every tool without asking, and kimi 2.7.3
          refuses --auto beside -p: "Cannot combine --prompt with --auto".
          Kimi has no effort control; the record says so instead of pretending)

These are the same unattended permission modes the repository's other runners
use (run_tasks_common.sh, codex-orchestrate). The dispatcher never trusts the
worker's own account of its work: it checks the tree, the scope and the verify
command itself (fast_run_engine.py).

Stdlib only.
"""

from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path
from typing import Any

PREFERENCE = ("claude", "codex", "kimi")
CODEX_EFFORT = {"low": "low", "medium": "medium", "high": "high", "xhigh": "xhigh", "max": "xhigh"}
# Read only from the END of a failed attempt's log, where a fatal error is printed:
# a task about rate limiting may print these words in its own tool output.
RATE_LIMIT = re.compile(
    r"(?i)(rate[ _-]?limit|usage limit|too many requests|\b429\b|quota (?:exceeded|exhausted)"
    r"|hit your (?:usage )?limit|overloaded_error|\b529\b|insufficient_quota|limit reached)")
AUTH = re.compile(
    r"(?i)(not logged in|please (?:run )?/?login|authentication (?:failed|error|required)"
    r"|invalid (?:api|x-api)[ -]key|\b401\b|unauthori[sz]ed|credentials? (?:expired|missing|not found))")
# Session variables of the parent agent that must not leak into a worker: a nested
# `claude -p` refuses to start under CLAUDECODE (run-tasks-parallel.sh unsets it too).
DROP_ENV = ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SSE_PORT")
KIMI_ARG_LIMIT = 96 * 1024


def executable(runtime: str, commands: dict[str, list[str]]) -> list[str] | None:
    """The argv prefix that starts `runtime`: a configured template, else the binary on PATH."""
    if runtime in commands:
        return list(commands[runtime])
    path = shutil.which(runtime)
    return [path] if path else None


def available(commands: dict[str, list[str]], slots: dict[str, int]) -> dict[str, list[str]]:
    found = {}
    for name in PREFERENCE:
        if slots.get(name, 0) > 0:
            exe = executable(name, commands)
            if exe:
                found[name] = exe
    return found


def _fill(template: list[str], values: dict[str, str]) -> list[str]:
    return [part.format(**values) if "{" in part else part for part in template]


def command(runtime: str, exe: list[str], *, worktree: Path, prompt_file: Path, prompt_text: str,
            last_message: Path, effort: str | None, model: str | None,
            templated: bool) -> tuple[list[str], Path | None]:
    """(argv, stdin file) for one worker attempt."""
    if templated:
        values = {"prompt_file": str(prompt_file), "worktree": str(worktree),
                  "last_message": str(last_message), "effort": effort or ""}
        return _fill(exe, values), prompt_file
    if runtime == "claude":
        argv = [*exe, "-p", "--dangerously-skip-permissions", "--verbose",
                "--output-format", "stream-json", "--include-partial-messages"]
        if effort:
            argv += ["--effort", effort]
        if model:
            argv += ["--model", model]
        return argv, prompt_file
    if runtime == "codex":
        argv = [*exe, "exec", "-C", str(worktree), "--dangerously-bypass-approvals-and-sandbox",
                "--json", "-o", str(last_message)]
        if effort:
            argv += ["-c", f'model_reasoning_effort="{CODEX_EFFORT[effort]}"']
        if model:
            argv += ["-m", model]
        return [*argv, "-"], prompt_file
    if runtime == "kimi":
        # kimi takes its brief as an argument, and Linux refuses one over 128 KiB (MAX_ARG_STRLEN):
        # past a safe size it gets a pointer to the brief file instead.
        if len(prompt_text.encode("utf-8")) > KIMI_ARG_LIMIT:
            prompt_text = (f"Your full brief is in {prompt_file}; it is too long to pass as an argument. "
                           "Read the whole file first and follow it exactly.")
        argv = [*exe, "-p", prompt_text, "--output-format", "stream-json"]
        if model:
            argv += ["-m", model]
        return argv, None
    raise ValueError(f"unknown runtime {runtime}")


def effort_applied(runtime: str, effort: str | None) -> str:
    if effort is None:
        return "runtime default"
    return "not controllable on kimi" if runtime == "kimi" else effort


def worker_env(base: dict[str, str], *, task_id: str, worktree: Path, shadow: Path,
               report: Path) -> dict[str, str]:
    """The one place a worker's environment is filtered: the engine passes its own unfiltered."""
    env = {k: v for k, v in base.items() if k not in DROP_ENV}
    env.update({
        # committer.sh never pushes and the correction/revert detectors record
        # nothing while this is set: no human is in a worker's session.
        "CLADE_WORKER_TASK_ID": task_id,
        "CLADE_WORKER_WORKTREE": str(worktree),
        "CLADE_WORKER_SHADOW_DIR": str(shadow),
        "CLADE_FAST_RUN_REPORT": str(report),
        # An unattended rebase, amend or pager never waits for a terminal.
        "GIT_EDITOR": "cat", "GIT_SEQUENCE_EDITOR": "cat", "GIT_PAGER": "cat",
        "GIT_TERMINAL_PROMPT": "0",
    })
    return env


def classify(log_tail: str) -> str | None:
    """'rate_limit' | 'auth' | None, from the last lines of a FAILED attempt's log."""
    lines = log_tail.strip().splitlines()[-30:]
    text = "\n".join(lines)
    if RATE_LIMIT.search(text):
        return "rate_limit"
    if AUTH.search(text):
        return "auth"
    return None


# ─── The worker's brief ───────────────────────────────────────────────

def render_prompt(spec: Any, ctx: dict[str, Any]) -> str:
    """The whole brief a worker gets. `spec` is a fast_run_plan.TaskSpec."""
    owns = "\n".join(f"  - {path}" for path in spec.owns)
    commit = ("`committer \"type(scope): message\" <file> <file>...` (stages only the files you name)"
              if ctx.get("committer") else "`git add <file>...` then `git commit -m \"type(scope): message\"`")
    lines = [
        "You are one worker in a fast-run (快跑) batch: an unattended run that a dispatcher started.",
        "Nobody is watching this session and nobody will answer a question. Finish the task, or",
        "report exactly what blocks it, then exit.",
        "",
        f"## Task {spec.key}: {spec.title}",
        "",
        spec.description.strip(),
        "",
        f"Acceptance: {spec.acceptance.strip()}",
        "",
        "## Where you work",
        "",
        f"- Worktree (your current directory): {ctx['worktree']}",
        f"- Branch: {ctx['branch']}, cut from origin/{ctx['base']} at {ctx['base_sha'][:12]}.",
        f"  Run `git fetch origin {ctx['base']}` first if you need the newest {ctx['base']}.",
        "- Files you own. Change ONLY these; a commit that touches any other path is rejected:",
        owns,
        "",
        "## What the dispatcher checks after you exit (it does not take your word for it)",
        "",
        f"1. The branch has your commits on top of origin/{ctx['base']}, and the tree is clean:",
        "   nothing modified, nothing untracked.",
        "2. Every changed path is one of the files you own.",
        f"3. It runs, in this worktree, and needs exit 0:  {spec.verify}",
        "",
        "Then it opens the pull request, runs the repository's full gate once and merges it.",
        "Do NOT push, open a pull request or merge; do not rebase or rewrite pushed history",
        f"(add commits, or merge origin/{ctx['base']} in).",
        "",
        "## Rules",
        "",
        f"- Commit with {commit}, Conventional Commit style. Never `git add .` or `-A`.",
        "- Follow this repository's own instructions (CLAUDE.md / AGENTS.md) for everything else.",
        "- Run the verify command yourself before you finish, and fix until it passes.",
        f"- When you finish, write a 3-10 line report to {ctx['report']}: what changed and how you",
        "  verified it. That file is outside the worktree, so it never dirties the tree.",
        "- If you cannot finish without a human (a decision, credentials, access you do not have),",
        f"  make the FIRST line of {ctx['report']} read `BLOCKED: <what you need>` and exit.",
        "  Do not write .claude/blockers.md yourself; the dispatcher does that.",
    ]
    if ctx.get("attempt", 1) > 1:
        lines += [
            "",
            f"## This is attempt {ctx['attempt']}",
            "",
            "The previous attempt did not pass the dispatcher's checks. What it found:",
            "",
            str(ctx.get("feedback") or "(no detail recorded)").strip(),
            "",
            "The worktree keeps what earlier attempts committed:",
            str(ctx.get("history") or "(no commits yet)").strip(),
            "An attempt that was stopped can also leave uncommitted changes: read `git status` first,",
            "keep what belongs to the task and delete the rest.",
            "Continue from that work; start over only where it is wrong.",
            f"If what failed is not caused by your change (it fails on origin/{ctx['base']} too, or the",
            "machine failed), do not work around it: commit nothing, and make the FIRST line of your",
            "report `BLOCKED: <what fails, and your evidence>`. After a failed verify, gate or merge, an",
            "attempt that commits nothing is not tested again on the same commit: the task waits for the owner.",
        ]
    if ctx.get("note"):
        lines += ["", "## Note from the owner", "", str(ctx["note"]).strip()]
    return "\n".join(lines) + "\n"


if __name__ == "__main__" and "--self-test" in sys.argv[1:]:
    import fast_run_selftest  # noqa: E402
    sys.exit(fast_run_selftest.main(sys.argv[1:]))
