<command-metadata>
name: status
contract: clade.status/v1
completion-status: DONE | DONE_WITH_CONCERNS | BLOCKED
</command-metadata>

Build one compact status snapshot from sources available on the current
surface. Keep collection read-only.

## Required semantic fields

- `observed_at`
- task identity/state and progress `{completed,total,source}`
- Git branch, dirty state, checkpoint SHA, upstream divergence
- execution runtime, connection, inference provider, wire model, degradations
- usage/rate-limit observations with source and observed/reset timestamps
- freshness per source

Unknown is a first-class value:

- Never render missing progress or quota data as `0`, `0%`, unlimited, or done.
- Never infer a provider from a model prefix or a model from the runtime name.
- Mark estimates explicitly and show the evidence behind them.
- Distinguish stale data, unreachable sources, unsupported capabilities, and
  authoritative zero values.

## Collection order

1. Read conversation/runtime activity exposed by this surface.
2. Inspect local Git without mutation. Prefer the delivery controller's
   `git_context.py` when installed; otherwise use read-only Git commands.
   When the Git-common `clade/tasks/binding.json` exists, resolve the installed
   tasks skill directory as TASKS_ROOT. With `"backend": "local"` in it, skip the
   maintenance check: that queue has no service. Otherwise run
   `python3 "$TASKS_ROOT/scripts/maintenance.py" status` first. This reads
   maintenance observations without requiring the database, and reports stale
   health, missing/failed backups and restore verification. Treat an unmanaged
   or unsupported service as unknown, not healthy. Then run
   `python3 "$TASKS_ROOT/scripts/tasks.py" snapshot`. Use its project/task/
   session IDs, ownership, ready set and submission evidence. An unavailable
   backend is unavailable, not zero tasks. Do not run claim or heartbeat here.
3. Read Clade worker `status_snapshot` / `execution_envelope` if an
   orchestrator is reachable.
4. Query forge/CI only when a related PR is in scope.
5. Query native usage data only through the current surface adapter.

## Output

Keep the human view under 20 lines unless the user asks for JSON. Show:

```text
Work:       state · factual progress or unknown · freshness
Git:        branch · dirty/clean/unknown · checkpoint/upstream
Execution:  runtime · connection · inference provider · wire model
Limits:     authoritative windows, or unknown/unavailable with reason
Delivery:   PR/checks/merge state when in scope
Concern:    stale/hung/degraded evidence, if any
Next:       one concrete recommendation
```

Call work “hung” only when a source provides timestamps and no relevant change
has occurred past the repository/runtime threshold. Do not kill, restart,
commit, push, or merge from this read-only skill.

## Fleet view

For `/status fleet`, or any question about several sessions at once ("who is
idle", "is anything stuck", a round over all windows), run the patrol instead
of building this session's snapshot:

```bash
python3 ~/.claude/scripts/agent-patrol.py
```

It reads every Claude Code config directory and Codex home on this machine, plus
the repositories and machines given with `--repo` and `--host` or listed in
`~/.clade/patrol.json`. It calls no model, reads no screen, and starts, stops
and answers nothing. Report its blocks in its order, and say what each asks for:

- **NEEDS YOU** first. A dialog waits for an answer. `cut-off` means the last
  answer broke and the window will not go on by itself: send it a line. `ended`
  means the process is gone in the middle of its work: resume it with the
  command shown, or say that nobody has it now.
- **FREE** sessions get new work, or are closed. Do not find them work only to
  keep them busy while the stage after them is full. One marked `stopped in the
  middle of its turn` holds half-done work: read it before giving it anything.
- **FINISHED** is what the session says of itself, found by the pattern in the
  config. Check its result before closing it.
- **SILENT** is a question: read that session before calling it hung.
- **UNKNOWN** has sources that contradict each other or cannot be read. Run the
  patrol once more; if it stays, look at the session. Never close it on this.
- **WAITS FOR ITS OWN JOB** wakes by itself. Leave it alone.
- **TASK QUEUES** (a repository with a local `/tasks` queue): free sessions and
  ready tasks together mean the sessions do not take their work from the queue.
  `FULL` names the stage to clear before anything new is started.
- Repeat every **NOT MEASURED** line. A source that failed is not a zero.

What to do about it, for whoever leads: `docs/reference/leading-many-sessions.md`
in the Clade repository. This view may be longer than 20 lines. Answer a dialog, resume a session or
hand out work only when the user asked for that, not as part of the patrol.

## Completion

- `DONE`: snapshot is clear and all relevant sources were observed.
- `DONE_WITH_CONCERNS`: one or more sources are stale, unavailable, or
  degraded; name them.
- `BLOCKED`: even local/runtime state cannot be read; show the exact failure.
