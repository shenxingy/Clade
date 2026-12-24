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
| Blog lock audit | [Weekly dependency audit](ci-gates.md) | Maintainers | Review the unfixed Pillow notice by 2027-01-24 or when a fix appears, whichever comes first. |
| Harness friction and the execution queue | [Goal](goals/2026-12-13-harness-friction.md) · [Queue](../TODO.md#execution-queue) | Owner and agent sessions | Private compaction reminders and the current-work rollout landed. Review quality evidence before changing the context window or moving global rules. The queue tracks guardian parity and independent verification. |
| Leading many sessions at once | `/status fleet` ([`agent-patrol.py`](../configs/scripts/agent-patrol.py)) | Agent sessions | The patrol is built, and `/tasks` has a [local queue](reference/shared-tasks.md) that needs no Beads service, with claims that end by themselves. A guide for whoever leads comes next. |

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
