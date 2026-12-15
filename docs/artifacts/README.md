**English** (no Chinese version yet — [README 中文版](../../README.zh-CN.md))

← Back to [README](../../README.md)

# Published pages, frozen as of their date

Each directory here is a repository copy of one report page as it was
published, kept so the research notes that cite it point at the exact bytes
their readers saw. They are **frozen history**: none is edited to meet a rule
written after it, including the `artifact-lint.py` checks.

| Page | Frozen as of | Cited from |
|---|---|---|
| [`ui-ux-decision-atlas/`](ui-ux-decision-atlas/index.html) | 2026-08-28 | — |
| [`clade-change-ledger/`](clade-change-ledger/index.html) | 2026-09-16 | [AI-legible code standards](../research/2026-09-13-ai-legible-code-standards.md) |
| [`code-standards-after-machineslop/`](code-standards-after-machineslop/index.html) | 2026-09-16 | [AI-legible code standards](../research/2026-09-13-ai-legible-code-standards.md) |
| [`latest-learning-20260930/`](latest-learning-20260930/index.html) | 2026-09-30 | [BRAINSTORM.md](../../BRAINSTORM.md) |
| [`learning-radar-20260930/`](learning-radar-20260930/index.html) | 2026-09-30 | [BRAINSTORM.md](../../BRAINSTORM.md) |

## Why they fail today's lint, and stay that way

All five fail `artifact-lint.py`'s `lead` check, which asks for a
`#bottom-line` block (the bottom line, then what the owner must do or decide)
directly under the headline. That check landed on 2026-11-22, after every page
here. The two `*-20260930` pages had no FAIL before it; the other three fail
older checks as well. See for yourself:

```bash
python3 configs/scripts/artifact-lint.py docs/artifacts/*/index.html --quiet
```

They are not retrofitted, for two reasons:

- **A lead written now is not the page's.** It would be today's summary of an
  argument made on the page's date, printed as if its author had led with it.
- **The two reviewed pages are bound by hash.** Each `*-20260930/artifact-review.md`
  records the SHA256 of the `index.html` it judged, and its lint verdict is a
  record of that day. Editing the page would leave the review describing a file
  that no longer exists. `orchestrator/tests/test_artifact_snapshots_frozen.py`
  fails if either page drifts from the hash its review records.

## Adding a page

A new page is written with the `/artifact` skill and passes the current lint
when it is copied here. Add its row to the table above in the same commit; the
test above fails on a directory the table does not list.
