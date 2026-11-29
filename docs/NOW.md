# Now

← Back to [README](../README.md)

**Role:** what is in flight in this repository, as pointers. Open work and its
priority live in [`TODO.md`](../TODO.md), the single source of open work, so
this file carries no checkboxes (`check-roadmap-authority.py`). Clade's session
hooks inject about its first 2,000 bytes at session start and carry them
through a compaction.

Change only your own workstream's line, in your own branch, when it starts,
lands or stops, in the same PR when you can. Remove a hold when it expires and
a decision once it is made. A merge conflict here means two branches changed
neighbouring lines: keep both.

| Workstream | Where it lives | Owner | State |
|---|---|---|---|
| fast-run (快跑) dispatcher: PR 1 of 2, the dispatcher and its claude, codex and kimi workers | `feat/fast-run-dispatcher`; [reference](reference/fast-run.md) | the owner | PR 1 in review; PR 2 (the `快跑` entry points) next, in [`TODO.md`](../TODO.md) |

## Needs a decision

| Decision | Who decides | Where it is discussed |
|---|---|---|
| The decisions and approvals only the owner can give | the owner | [`TODO.md`](../TODO.md), "Needs the owner" |

## Holds

| Hold | Until | Who lifts it |
|---|---|---|
| (none) | | |

## Not current

- Backlog: [`TODO.md`](../TODO.md). An item there is not the current task until
  a line here or the user says so.
- Why the system exists: [`VISION.md`](../VISION.md). Undecided ideas:
  [`BRAINSTORM.md`](../BRAINSTORM.md).
- History: `git log`, merged PRs, [`PROGRESS.md`](../PROGRESS.md),
  [`IMPLEMENTATION_PLAN.md`](../IMPLEMENTATION_PLAN.md) (a completed plan) and
  [`docs/archive/`](archive/).
