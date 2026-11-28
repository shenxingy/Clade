# Now

What is in flight in this repository, one line per workstream. Pointers only:
the plan, issue or PR a line names carries the detail. Clade's session hooks
inject about the first 2,000 bytes at session start and carry them through a
compaction, so keep it short.

Many sessions may edit this file at once. Change only your own workstream's
line, in your own branch, when it starts, lands or stops, in the same PR when
you can; its progress belongs in the plan or issue the line names. Remove a
hold when it expires and a decision once it is made; do not leave either
standing. A merge conflict here means two branches changed neighbouring
lines: keep both.

| Workstream | Where it lives | Owner | State |
|---|---|---|---|
| <what is being done> | <PR, branch, plan path or issue> | <who> | <in review / blocked on X / waiting for Y until DATE> |

## Needs a decision

| Decision | Who decides | Where it is discussed |
|---|---|---|
| <what the work is waiting on> | <who> | <issue, PR, ADR or thread> |

## Holds

| Hold | Until | Who lifts it |
|---|---|---|
| <what must not happen yet> | <DATE or event> | <who> |

## Not current

- Roadmap: <where the committed roadmap lives, such as the issue tracker or ROADMAP.md>.
- Ideas: <where uncommitted ideas live>. Nothing there is planned.
- History: `git log`, merged PRs, and plans marked done.
