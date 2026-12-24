---
name: tasks
description: "Coordinate dependency-aware project tasks across independent Codex, Claude Code, Kimi and human sessions, through a queue in this clone or a Beads service. Use for shared plans, claiming work or taking the next task, limits on unfinished work, task handoffs, acceptance and agent monitoring snapshots."
---

# Clade for Codex

This workflow runs **directly in Codex**. Do not launch the `claude` CLI or
delegate the workflow to Clade's MCP bridge.

Codex compatibility rules:

- Plugin skills are namespaced. Invoke this workflow explicitly as
  `$clade:tasks`; a bare `$name` does not select the installed Clade plugin.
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

<command-metadata>
name: tasks
contract: clade.tasks/v1
completion-status: DONE | DONE_WITH_CONCERNS | BLOCKED
</command-metadata>

Resolve this skill's `scripts/tasks.py` as TASKS_PY. Use the current Python
interpreter; no nested model CLI or MCP execution bridge is needed.
Global `--repo` and `--timeout` arguments go before the subcommand. All output
but `board`'s is JSON. Exit 2 means failure, not an empty queue.

## Connect and identify

First run `snapshot`. If this repository has no binding, start a local queue
(`bind --local`) when all sessions run on this machine, or follow
`references/service.md` when they do not. **`"source": "local"` in the snapshot:
read `references/local-queue.md` and work by it. It replaces the parts on
identity, claiming, heartbeat and crashed holders below; the rest holds for
both.** The other sections describe a Beads binding.

A binding is private and lives in the Git common
directory: every worktree shares it. Each separate clone must bind explicitly
to a workspace targeting the same live project database. The operator supplies
the expected project ID. Credentials and service addresses stay outside Git.

Create one identity per independent session/attempt:

```bash
python3 "$TASKS_PY" session --runtime codex
python3 "$TASKS_PY" session --runtime claude --parent-session PARENT_SESSION_ID
python3 "$TASKS_PY" session --runtime kimi
python3 "$TASKS_PY" session --runtime human
```

Retain the returned `session_id` as TASK_SESSION. A child agent gets a fresh ID
and its caller's parent ID; it never inherits its caller's ownership identity.
IDs are correlation data, not user authentication. Sharing service credentials
is sharing write authority within that personal/trusted-team service.

## Plan and claim

Translate the goal into small reviewable outputs, explicit acceptance criteria,
dependencies and literal owned files/directories. Use `references/plan.json`.
`depends_on` means the named task must be accepted first. List only real
dependencies: independent tasks should remain independent, and so should a task
that only consumes an interface another task or session is building, once the
plan pins that interface (see "Pin the seam instead of chaining" in the
fast-run skill's planning guide). Coordinate overlaps across existing plans
before importing; the built-in scope validator checks overlaps within this plan
and is not a filesystem lock or resource scheduler.

```bash
python3 "$TASKS_PY" plan --session "$TASK_SESSION" --file plan.json --dry-run
python3 "$TASKS_PY" plan --session "$TASK_SESSION" --file plan.json
python3 "$TASKS_PY" ready
python3 "$TASKS_PY" claim TASK_ID --session "$TASK_SESSION"
```

Import is atomic. Retrying the same plan returns its IDs; changing the content
under an existing plan ID is refused. Choose a new ID for a revised/new graph.
Claiming a specific task uses Beads' atomic *ready claim*, so blockers and the
winning assignee are evaluated together. Read the claim result before editing.
After an uncertain timeout inspect `show TASK_ID`; do not blindly repeat a
write or create a replacement local database.

For code work use `/worktree` and `/delivery`. Pass the exact task reference to
delivery start alongside its existing branch/base/owner arguments:

```text
--project-id PROJECT_ID --task-id TASK_ID --session-id TASK_SESSION
```

These are separate from an orchestrator `attempt_id`. One mutable worktree per
writer remains required. The task helper does not create or merge worktrees.

## Work, hand off and review

Refresh `heartbeat TASK_ID --session "$TASK_SESSION"` while working. No
background reclaimer is enabled. Lease expiry is a stale observation, not
permission to steal work; human assignments are not recycled automatically.

For a cooperating handoff, preserve code through delivery, then:

```bash
python3 "$TASKS_PY" handoff TASK_ID --session "$TASK_SESSION" \
  --to-session NEW_SESSION_ID --expected-status in_progress \
  --context 'Checkpoint, remaining work and exact resume instructions'
```

The recipient calls `claim` with its fresh registered session ID to attach
its runtime metadata. An unexpected owner/status change rejects the old worker.
For a crashed holder, the operator first inspects its worktree/checkpoints and
uses Beads' explicit holder-guarded reassignment with a fresh session ID; this
adapter does not automatically reclaim tasks.

Submit a clean committed checkout after running the real verification:

```bash
python3 "$TASKS_PY" submit TASK_ID --session "$TASK_SESSION" \
  --head FULL_COMMIT_SHA --verification 'exact command' --result 'observed result' \
  --delivery-id DELIVERY_ID
```

`--delivery-id` is optional for a human/manual checkpoint. When present it must
match this task, project, session and commit in the local delivery record.
The helper records the provided evidence; it does not run that command or
certify the prose result. A submitted task stays blocked pending review.

A different reviewing session checks the acceptance criteria and exact commit:

```bash
python3 "$TASKS_PY" accept TASK_ID --session REVIEW_SESSION_ID \
  --holder WORKING_SESSION_ID --head FULL_COMMIT_SHA --review 'evidence checked'
```

Use `request-changes` with the same arguments to return it to the working
session. Each submission has a new review holder, so a stale review cannot
accept a later submission even when the original worker and status match.
Acceptance releases dependencies; it does not grant push/PR/merge authority.
If acceptance requires merged code, verify that through delivery before accepting.

## Observe

`snapshot`, `ready`, `show TASK_ID` and `history TASK_ID` use strict read-only
Beads calls (a local queue has `board` too, the same on one screen). `snapshot` carries project/task/session/parent identity, progress
states, heartbeat observations and commit/delivery links. It omits private
workspace and connection configuration. Report unavailable/stale observations
honestly; do not equate missing heartbeat with a dead agent.

Finish with the actual task IDs, state and verification evidence. Follow
`/delivery` for repository changes, including checkpointing task-owned files.

## Additional skill reference

# Shared tasks

Run the workflow in `prompt.md` using this skill's `scripts/tasks.py`.
The bound queue holds task state; Git holds code; Markdown explains decisions and
context. The helper does not launch agents or models. Each runtime uses it directly.

- All sessions on this machine: [a local queue](references/local-queue.md), one
  command and no service. It also hands out the next task, waits for one, ends
  the claim of a session that is gone, and limits unfinished work.
- Several machines or people: [the Beads service](references/service.md).
- For planning, use [the plan example](references/plan.json).
- For Web monitoring integration, read [the observation contract](references/monitoring.md).

Use one live backend per project. Give each independent execution a fresh
session ID. Readiness and claims come from the queue; a Markdown checkbox, local
Git branch or old handoff is not a current ownership grant.

Task acceptance and Git publication are separate. Preserve existing repository
verification, review and delivery authority. Only record checks actually run.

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
