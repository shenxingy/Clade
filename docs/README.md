**English**（中文版尚未提供 — [README 中文版](../README.zh-CN.md)）

← Back to [README](../README.md)

# Docs index

Every page and folder under `docs/`, sorted by the role it plays today:

- **Current** — describes the code as it is now. When the code changes, the page
  changes with it.
- **Reference** — background, methods and studies. Accurate when written, and
  not updated with each change.
- **History** — finished plans, archived progress and point-in-time pages.
  Kept for the record. Nothing here describes open work.

Open work lives in [`TODO.md`](../TODO.md) and nowhere else. What is in flight
right now is in [NOW](NOW.md). `configs/scripts/check-roadmap-authority.py`
fails when an entry under `docs/` is missing from this index, or when a plan
in [`plans/`](plans/) or a goal in [`goals/`](goals/) has no role line at its
top.

## Contents

- [Current](#current)
- [Reference](#reference)
- [History](#history)

## Current

| Page | What it covers |
|---|---|
| [Getting started](getting-started.md) · [中文](getting-started.zh-CN.md) | Choosing a surface, installing, first workflow, updates, troubleshooting |
| [How it works](how-it-works.md) | Hooks, agents, skills, correction learning, model selection |
| [Configuration](configuration.md) | Settings, thresholds, custom hooks, agents and skills, context-window policy |
| [When to use what](when-to-use-what.md) | Which skill to reach for, and the skill catalog |
| [Native Codex support](codex.md) · [中文](codex.zh-CN.md) | The Codex plugin: lifecycle, hooks, migration, update recovery |
| [Kimi Code compatibility](kimi.md) | How the Kimi bridge runs Clade's hooks and skills, and the protocol evidence |
| [Self-learning mechanisms](learning-mechanisms.md) | Commit lessons, corrections and the rules they produce |
| [CI gates](ci-gates.md) | What each workflow runs, why each gate exists, how to run one by hand |
| [Overnight autonomous operation](autonomous-operation.md) | Task queues, parallel sessions and context relay for unattended runs |
| [Maximize throughput](throughput.md) | Habits and settings that raise how much one person gets done |
| [Compatibility retirement](COMPATIBILITY-RETIREMENT.md) | The evidence needed before a persisted or public field is deleted |
| [README media](readme-media.md) | What the README's diagrams show and how to check them |
| [Now](NOW.md) | The work in flight, as pointers into `TODO.md` |
| [Harness-friction goal](goals/2026-12-13-harness-friction.md) | The active goal for four measured frictions (compaction, polling, Workflow tails, session opening): the fix for each and the numbers that say it is fixed; open items in `TODO.md` |
| [Work by task](plans/task-board.html) | Proposal in Chinese for following a note through the existing work tab. |
| [`layers.json`](layers.json) | Which surfaces are load-bearing and which are dormant (`check-layers.py`) |
| [`facts.json`](facts.json) | Counts the docs state about the repository, and how each is derived (`doc-align.py`) |
| [GUI-first local workspace](design/gui-first-web.md) | Design decisions for the optional browser workspace |
| [fast-run (快跑)](reference/fast-run.md) · [example plan](reference/fast-run-plan.example.json) | The dispatcher that runs a task graph to merged pull requests |
| [Leading many sessions](reference/leading-many-sessions.md) | For whoever hands work to five or more sessions: the round, limits on unfinished work, reading, landing |
| [Shared project tasks](reference/shared-tasks.md) | `/tasks`: one task queue for Codex, Claude Code, Kimi and people, in the clone or in Beads |

The orchestrator layer is dormant (see `layers.json`): its pages are kept
accurate, but nothing in the normal workflow runs it.

| Page | What it covers |
|---|---|
| [Orchestrator web UI](orchestrator.md) | The optional FastAPI control plane and its startup path |
| [Orchestrator architecture map](orchestrator-architecture.md) | Its import DAG and key files (`check-arch-map.py`) |
| [MCP setup](mcp-setup.md) | Serving Clade's skills to external MCP clients |

## Reference

| Page | What it covers |
|---|---|
| [Structural close ladder](structural-close-ladder.md) | Escalation templates for a defect shape that keeps coming back |
| [Who to learn from](who-to-learn-from.md) | The watch-list of people, labs and repositories worth studying |
| [Migrating from Hermes Agent](MIGRATE_FROM_HERMES.md) | How Clade and Hermes Agent fit together |
| [Research index](research/README.md) | The completed deep-dives under [`research/`](research/), each with its own status |
| [Evaluation standard](reference/EVALUATION-STANDARD.md) | The method for weighing outside research against Clade's own approach |
| [Model selection guide](reference/models.md) | Which Claude model fits which job |
| [Hooks research](reference/hooks.md) | Early study of the hook system (findings integrated) |
| [Batch tasks research](reference/batch-tasks.md) | Early study behind `/batch-tasks` (findings integrated) |
| [Power users](reference/power-users.md) | How heavy users run agents (findings integrated) |
| [Solo dev velocity playbook](reference/solo-dev-velocity-playbook.md) | Notes on solo development speed (findings integrated) |
| [OpenClaw velocity analysis](reference/openclaw-dev-velocity-analysis.md) | A case study of one project's development speed (findings integrated) |

## History

| Page | What it records |
|---|---|
| [Align-with-elites goal](goals/align-elites.md) | The 2026-06 loop goal that made the CLI layer the product center; done |
| [Phase 10 portfolio mode](plans/2026-03-01-portfolio-mode.md) | The 2026-03 plan for cross-project orchestration; done, with differences noted at its top |
| [Archive](archive/README.md) | Finished plans and research that has been absorbed, with its own index |
| [Progress archive](progress-archive/2026-09.md) | Entries moved out of `PROGRESS.md`, one file per month in [`progress-archive/`](progress-archive/) |
| [Release 0.2.0](releases/v0.2.0.md) | Release notes for native Codex support; later releases are in `CHANGELOG.md` |
| [Rendered pages](artifacts/clade-change-ledger/index.html) | Point-in-time HTML reports under [`artifacts/`](artifacts/), each dated by its content |
