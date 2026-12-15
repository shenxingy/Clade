---
name: fast-run
description: "快跑 — split the goal into tasks that each own their files and name a verify command, then hand the graph to the fast-run dispatcher: it runs headless Claude Code, Codex and Kimi workers at once, each in its own worktree, checks every attempt itself, gates and merges each task as its own pull request, and keeps going after this chat ends"
---

# Clade for Codex

This workflow runs **directly in Codex**. Do not launch the `claude` CLI or
delegate the workflow to Clade's MCP bridge.

Codex compatibility rules:

- Plugin skills are namespaced. Invoke this workflow explicitly as
  `$clade:fast-run`; a bare `$name` does not select the installed Clade plugin.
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

## Canonical Clade workflow

You are the 快跑 (fast-run) skill. You turn the goal into a fast-run plan,
start the dispatcher, and keep the run moving until every task has merged or
needs the owner.

## Input

- **The goal**: the argument, or else the goal already stated in this
  conversation. The single word 快跑 is enough when the conversation says what
  to build; never ask for a longer brief. Only when nothing names a goal, ask
  once, in one line, what to build.
- **The repository**: the current checkout. Every task lands on its default
  branch as its own pull request.

Saying 快跑 asks for workers from every installed runtime (Claude Code, Codex,
Kimi Code). The dispatcher starts them; this session never launches another
agent CLI itself. Limit runtimes only when the owner did.

## Process

### 1. Check the dispatcher and the forge

```bash
python3 <plugin-root>/skills/fast-run/scripts/fast-run.py --help
gh auth status
git remote get-url origin
```

`fast-run.py` missing: Clade is not installed for this runtime; say so and
stop. `gh` logged out or no `origin`: no task can land; say which, and stop.

### 2. Read what the plan depends on

- The repository's agent instructions: the test command, the `Env bootstrap:`
  line (the dispatcher runs it in every new worktree), the conventions.
- What the gate will run on every task:
  `python3 <plugin-root>/skills/fast-run/scripts/ci-local.py --list`. If it lists no job this host
  can run, the plan needs `"settings": {"gate": {"command": "<the repository's
  full test command>"}}`. If it lists lanes it cannot prove, every gate reads
  PARTIAL and every task blocks before landing; say so when you start the run,
  and set `"allow_partial": true` only when the owner has accepted that for this
  repository.
- The files the goal touches. Parallel read-only exploration is fine here.
- What is only local. Workers start from the remote's default branch, so
  uncommitted or unpushed work here is invisible to them: land it first, or
  leave what depends on it out of the plan.

### 3. Cut the work

Read [references/planning.md](references/planning.md) before writing a task.
In short: one task is one pull request that lands alone and leaves the default
branch green; tasks that run at once own different files; each has a `verify`
command that exits 0 only when it is done; a dependency means "starts after
that task merged", so a task that only consumes an interface another task
builds does not depend on it: pin the interface instead
([Pin the seam instead of chaining](references/planning.md#pin-the-seam-instead-of-chaining)).
Width is the number of independent file sets: never split work for its own
sake, and never fold independent work together to save launches. Leave
`effort` unset unless a task needs more than its `kind` gives.

### 4. Write and validate the plan

Write it outside the tracked tree, under a `plan_id` no earlier run in this
repository used (it becomes the run id):

```bash
PLANS="$(git rev-parse --path-format=absolute --git-common-dir)/clade/fast-run-plans"
mkdir -p "$PLANS"    # write "$PLANS/<plan_id>.json", e.g. rate-limit-20261128-2130
python3 <plugin-root>/skills/fast-run/scripts/fast-run.py validate "$PLANS/<plan_id>.json"
```

Exit 2 is a refusal that names what to change: fix the plan and validate
again. Exit 0 prints the tasks at each dependency level, the runtimes with
their slots, and each task's effort. When most tasks sit behind one, re-check
that each dependency is real:
[Pin the seam instead of chaining](references/planning.md#pin-the-seam-instead-of-chaining)
lists the real gates.

### 5. Start it

```bash
python3 <plugin-root>/skills/fast-run/scripts/fast-run.py start "$PLANS/<plan_id>.json"
```

Add `--slots claude=N,codex=N,kimi=N` only when the owner named limits; the
daemon admits workers by memory and load, so a slot the host cannot hold just
waits. `start` prints the run id and returns; from here the run does not need
this session.

For unpinned work with multiple free standard runtimes, the dispatcher
checks recent Claude and Kimi usage caches and reads Codex account limits
through codex-usage on POSIX (three-second timeout, once a minute at most).
It avoids an exhausted runtime when another has measured capacity. A pinned
task, a custom command or a lack of usable alternatives keeps normal routing.
No accounts or runtime slots are added.

Tell the owner, in their language and in a few lines: the run id, how many
tasks in how many levels, the widest level, the runtimes, and the command to
watch it (`python3 <plugin-root>/skills/fast-run/scripts/fast-run.py status --run <id>`). Then
"Nothing needed from you", or what is.

### 6. Keep it moving while this session lasts

- Check `status --run <id>` (`--json` for a machine-readable copy). If your
  runtime can watch a command in the background, watch that; otherwise check
  between other work, minutes apart, never in a tight loop.
- When status prints `Needs you:`, read that `blockers.md`. Each entry names a
  task, its reason and the exact `unblock` command. Run it for every blocker
  this conversation or the repository already answers, with `--note "<what
  changed>"`: the next attempt's brief quotes it. Add `--clear-runtimes` once a
  logged-out runtime is logged in again, and `--reset-attempts` only when the
  cause was outside the task (a broken base, a fixed flake).
- Never clear a blocker by weakening `verify` or the gate, or by editing a
  task's worktree yourself. While the run is live, do not edit a file a task
  owns in any checkout.
- A blocker only the owner can clear (a login, a credential, a product
  decision): tell the owner in one line, with the exact `unblock` command.
- `stop --run <id>` ends the daemon and keeps every worktree; `resume --run
  <id>` continues. `abandon --run <id>` gives a stopped run up for good: its
  files stop blocking new runs, and its worktrees, branches and pull requests
  stay for you to keep or remove.

### 7. When it finishes

The status line reads `finished`. Report the merged pull requests, each task
still blocked or failed with its reason, and the follow-ups the workers
reported (the run directory's `summary.md`).

## Output

- After step 5: the run id, the plan's shape and the watch command.
- At the end: merged pull requests, what needs the owner, and the run
  directory.

## Common issues

- **validate: "overlapping ownership needs a dependency".** Two tasks that can
  run at once own the same path. Make one depend on the other, or merge them.
- **start: "another fast-run run still holds files this plan owns".** Finish or
  `resume` that run first, `abandon` it if it is stopped and not coming back, or
  plan around its files.
- **blockers.md: "Runtime kimi: not logged in".** Its tasks moved to another
  runtime, or blocked when none was left. Log it in (`claude`, `codex login`,
  `kimi login`), then `unblock --clear-runtimes`.
- **A task keeps coming back with "changed paths are outside the files you
  own", or its worker reports `BLOCKED:` naming a file it does not own.** Its
  `owns` is too narrow, often a test, a lockfile, a generated file or a count
  the repository states about itself. When the task does need the path,
  `unblock --run <id> --task <key> --own <path> --note "<why>"` adds it for
  the rest of the run, after the overlap checks `start` makes. Do not start a
  follow-up run for those files instead: it is refused while this task stays
  unfinished.

## Additional skill reference

# 快跑 (fast-run)

Run the workflow in `prompt.md`; read `references/planning.md` before cutting
tasks.

One word starts it. The lead reads the goal from the conversation, cuts the
work into tasks that touch different files, and starts `fast-run.py`. A daemon
outside the chat gives every ready task its own worktree and worker, judges
each attempt itself (commits, a clean tree, scope, the task's `verify`, the
repository gate) and lands each task as its own pull request. A failure becomes
the next attempt's brief, so nothing waits on a person unless a task says
`BLOCKED:`.

## What it does

1. Turns the goal into a plan: tasks, the files each owns, a verify command
   each, and the dependencies between them.
2. Validates the plan with `tasks.py`'s compiler and starts the dispatcher.
3. Watches the run while this session lasts and clears the blockers it can.
4. Gives up a stopped run that is not coming back with `fast-run.py abandon
   --run <id>`, so its files stop blocking new runs; its worktrees, branches
   and pull requests stay as they are.

## Usage

Say 快跑 once the goal is in the conversation, or name it with the goal:
`/fast-run <goal>` in Claude Code, `$clade:fast-run <goal>` in Codex,
`/skill:fast-run <goal>` in Kimi Code.

## Delivery completion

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
