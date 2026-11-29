---
title: "Fast-run (快跑): how others run many coding agents at once, and the dispatcher Clade built"
date: 2026-11-28
review_date: 2027-02-28
status: needs_work
summary: >
  The owner wanted one word to start as many agents as the work allows, across
  Claude Code, Codex and Kimi, with no stalls and no hand-written briefs. The
  first `$fast-dev` skill was prose rules inside the chat: it stopped when the
  chat stopped, and a redesign with more prose was rejected. Every system found
  that scales past the 3-5 sessions a person can watch moves control out of the
  chat: a tracker or ledger holds the task graph, a daemon launches a worker per
  ready task in its own workspace, and the daemon, not the worker, decides
  whether the work is done. Clade built that over its existing pieces: `/tasks`
  (Beads) for the graph, worktrees, `ci-local.py` and `land-pr.py`, and a
  `快跑` skill in each runtime writes the plan and starts the dispatcher.
integrated_items:
  - "configs/scripts/fast-run.py and fast_run_*.py: plan → per-task worktree → headless claude/codex/kimi worker → dispatcher-side scope, clean-tree and verify checks → one gate per head → land-pr.py (docs/reference/fast-run.md)"
  - "Symphony's retry shape: a rejected attempt continues within about a second; a crash backs off from 10 s, doubling to a 5 min cap; a quiet worker is stopped after 5 min"
  - "Declared file ownership checked up front (tasks.py's compiler) and dependents released only after a merge, the partition NP-Bench measured"
  - "configs/skills/fast-run: the 快跑 entry point in Claude Code (/fast-run), Codex ($clade:fast-run; the plugin bundles the dispatcher) and Kimi (/skill:fast-run); the delegation rules in configs/CLAUDE.md, CODEX_AGENTS.md and KIMI_AGENTS.md send parallel writes to it"
needs_work_items:
  - "An `abandon` command for a run that will never finish"
  - "Quota-aware dispatch: read each runtime's remaining quota instead of waiting for a rate-limit error"
  - "Gates on another host, launchd on macOS, notifications"
reference_items:
  - "Merge queues (Gas Town's Refinery, Bors-style batching): not adopted; the owner's policy is one gate per head and a post-merge main run (configs/CLAUDE.md, 'Merge, then test')"
  - "In-tool swarms (Kimi AgentSwarm, Claude Code agent teams, Codex subagents): kept for read-heavy fan-out inside one session; they cannot outlive it"
---

# Fast-run (快跑): many coding agents at once

← Back to [Research Index](README.md)

## Verdict

Parallel agents speed up delivery only when three things hold, and every
system that scales past a handful of sessions arranges for all three outside
the chat:

1. **The work is cut into tasks that touch different files**, decided before
   any agent starts. One task that every agent needs (Anthropic's C compiler
   on the Linux kernel) gains nothing from more agents.
2. **Something other than the worker decides when a task is done**: tests, a
   verifier, a gate. Workers report success that did not happen.
3. **A process that does not depend on a chat** launches, watches, retries and
   merges. A person can watch three to five sessions; past that the person is
   the bottleneck.

Clade had the first two as separate tools (`/tasks` for the graph and its file
overlap check, `ci-local.py` and `land-pr.py` for the gate and merge) and
nothing for the third. `fast-run.py` is the third.

## What the tools ship by default

| Tool | Default parallelism | Workspace per worker |
|---|---|---|
| Claude Code | Subagents and workflows on request (`ultracode` or "use a workflow"); agent teams suggest starting with 3-5 teammates and 5-6 tasks each; `/batch` splits one change into 5-30 worktree subagents | Worktrees for `/batch`; agent-team teammates share one tree |
| Codex | Delegates when asked or when AGENTS.md says to; the prompt text switches between "explicit request only" and "proactive" by effort | No; "be more careful with parallel write-heavy workflows" |
| Kimi Code | `/swarm` only when typed; AgentSwarm runs up to 128 subagents and its reminder says not to conserve agents | Only in the experimental Tower mode |

All three keep the workers inside the session that started them, and each
calls only its own vendor's model. Claude Code's agents page says it directly:
to involve another tool, expose it as an MCP server.

## Systems that go past five

- **OpenAI Symphony** (open-source spec, 2026): the issue tracker is the
  control plane. Every ready issue gets an agent in its own workspace; only
  unblocked issues start; the orchestrator is the only component that changes
  scheduling state. Defaults: 10 agents at once, stall timeout 5 min, retry
  after a normal exit in about 1 s, after an abnormal one from 10 s doubling to
  5 min. OpenAI reports landed PRs up 500% in three weeks for some of its teams
  (their figure, no population given).
- **Gas Town** (Steve Yegge): a mayor session, a Beads ledger, workers in
  worktrees, watchdogs that find stuck workers, a merge queue that runs the
  gates, and a scheduler that respects API limits. Claims 20-30 agents where
  4-10 had been chaotic (self-reported).
- **Cursor** (2026-01): flat agents with locks collapsed ("twenty agents would
  slow down to the effective throughput of two or three"). What worked:
  planners that split work, workers that do not coordinate, a judge per cycle.
- **Anthropic's C compiler** (16 agents, about 2,000 sessions): no
  orchestrator, lock files per task, a near-perfect verifier. Parallelism
  stopped helping when the work became one task, until a reference compiler
  split it again.
- **Cognition** (2026-04): parallel writers still mostly fail; what works is
  several agents contributing while writes stay single-threaded per change.

## Evidence that it delivers

- Faros AI, telemetry on 10,000+ developers in 1,255 teams (2025): high AI
  adoption came with 98% more merged PRs, 91% longer PR review and 9% more bugs
  per developer. Their Q3 2026 report: 69% more tasks per developer, 67% more
  restarted work, 300% more time in QA. More output, and review becomes the
  constraint.
- NP-Bench (one author, 9 scenarios, 2026): declaring each agent's files up
  front and merging along the producer-consumer graph took clean integrations
  from 1 of 9 to 9 of 9 and merge conflicts from 13 to 0. Small, but it is the
  partition `tasks.py` already enforces.
- Practitioners who run several sessions by hand (Boris Cherny, Peter
  Steinberger, Simon Willison) report the same ceiling: review, not generation.

## What Clade built, and why each piece

| Need | Built as | Source of the shape |
|---|---|---|
| A graph that no chat owns | The plan is a `/tasks` plan; a Beads ledger when the repository is bound, else a local ledger with the same guards | Symphony (tracker as control plane), Gas Town (Beads) |
| Tasks that cannot collide | `owns` paths checked by `tasks.py`'s compiler; a new run cannot take files an unfinished run holds | NP-Bench, Cursor |
| Done means verified | The dispatcher checks commits, a clean tree and scope, runs the task's `verify`, then the full gate once per head | C compiler, Faros |
| Never stalls | A daemon under `systemd --user`; stall, rate-limit and crash handling; a failure becomes the next brief; `BLOCKED:` stops only that task and its dependents | Symphony, Gas Town watchdogs |
| Width chosen, not guessed | Ready tasks capped by per-runtime slots, memory admission and load | Gas Town scheduler; the owner's compute policy |
| Effort never lowered | A table by task kind: implementation keeps the runtime's default | The owner's standing rule |
| All three runtimes | Headless adapters: `claude -p`, `codex exec`, `kimi -p` | Each tool's own headless mode |

## Run on 2026-11-28

A plan of three one-file tasks, one per runtime, on a scratch repository with
a bare local remote: the real `claude`, `codex` and `kimi` CLIs did the work,
and the real `ci-local.py` gated each head; `gh` and `land-pr.py` were the
self-test's fakes, which merge into the bare remote. The claude and codex tasks
merged in 80 s. The kimi task failed all four attempts with `error: Cannot
combine --prompt with --auto`: kimi 2.7.3's prompt mode already runs every tool
without asking and refuses `--auto` beside `-p`, which `--help` does not say.
After dropping `--auto` and running `unblock`, it merged in about 3.5 min. The
same run found that `unblock` restarted attempt numbering and overwrote the
earlier attempts' logs; files are now named by a counter that is never reset.

Not run yet: a real GitHub repository with the real `gh` and `land-pr.py`, a
plan larger than three tasks, and a Beads-bound ledger.

## Sources

- Claude Code docs: agents overview, agent teams, workflows (code.claude.com/docs)
- Codex docs: subagents (developers.openai.com/codex/subagents); codex-rs `multi_agent.rs`
- Kimi Code docs: swarm and Tower; agent-core-v2 `agent-swarm.ts`
- OpenAI: "Symphony" announcement and SPEC.md (github.com/openai/symphony); "Harness engineering"
- Gas Town README (github.com/steveyegge/gastown)
- Cursor: "Scaling agents" (cursor.com/blog/scaling-agents, 2026-01-14)
- Anthropic: "Building a C compiler with a team of parallel Claudes"; "How we built our multi-agent research system"
- Cognition: "Devin can now manage a team of Devins" (2026-03-19); "Multi-agents: what's actually working" (2026-04-22)
- Faros AI: AI productivity paradox report (2025); "The speed trap" (Q3 2026)
- NP-Bench, arXiv 2610.07261
