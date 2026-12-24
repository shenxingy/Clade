---
name: status
description: Show a provider-neutral, freshness-aware snapshot of active Agent work, Git delivery, execution identity, and usage limits. Use for “what's going on right now”, what is running, progress updates, active runtime/provider/model, or stuck-work checks. `/status fleet` covers every agent session on the machine (who stands still, who is free, who waits for an answer, 巡查所有会话).
---

# Status

Render one `clade.status/v1` snapshot. Separate observed facts from estimates,
attach source/freshness, and preserve unknown values as unknown. Read
`prompt.md` for the core contract and only the current runtime file under
`surfaces/` for collection mechanics. For more than one session, use its
"Fleet view", not one snapshot per session.
