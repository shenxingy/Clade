# A queue for the sessions on this machine

`bind --local` gives a clone one task queue without a service, a login or a
second program: a file in the Git common directory, shared by every worktree.
Use it when all sessions run on one machine. For several machines or people,
bind to Beads instead ([service setup](service.md)). A clone has one of the two.

```bash
python3 "$TASKS_PY" bind --local --lands-on origin/main
```

`--lands-on` is where finished work ends up (default `origin/HEAD`). The queue
marks a task as landed once its commit is in that ref **as this clone last
fetched it**.

## Who is asking

A Claude Code or Codex session is recognised by itself; leave `--session` out.
Give it a name for the board once: `session --name docs`. Three cases need an
identity of their own, from `session --runtime …`, passed as `--session`:

- a subagent (it runs under its caller's session ID, so without one it would
  share its caller's tasks);
- a Codex worker started from inside a Claude Code session, or the reverse;
- a person, or any other runtime.

## Working from the queue

```bash
python3 "$TASKS_PY" next                       # one task, claimed in the same step
python3 "$TASKS_PY" next --wait 14400          # or stay until there is one
python3 "$TASKS_PY" submit TASK_ID --head FULL_COMMIT_SHA --verification '…' --result '…'
python3 "$TASKS_PY" next --review              # a finished task of another session, to read
python3 "$TASKS_PY" accept TASK_ID --holder WORKING_SESSION --head FULL_COMMIT_SHA --review '…'
```

`next` hands out, in this order: your own unfinished task (`yours_already`), a
task whose session is gone (`had_before` names it: look at its branch before you
begin again), then the next ready one by priority and age. It never hands out a
task whose `owns` overlap a task in work or in review. With nothing to hand out
it exits 0 with `"task": null` and `why`. `still_reading` lists finished tasks
you took to read and have not answered: answer them, or give them back.

`claim TASK_ID` takes a named one instead, under the same rules; on a finished
task it takes the reading.

**Never sit idle, and never poll.** When `task` is null, start
`next --wait SECONDS` as a background command (Claude Code: `run_in_background`)
and end the turn. The command ends when it has claimed a task for you, and its
end wakes the session. Where a runtime cannot wait in the background, run it in
the foreground.

`--head none` hands in a task without a commit: a reading, a measurement, a page.
Nothing then names what was read, so only the session that took the reading can
answer it.

## When a claim ends

- The queue knows the process of a Claude Code session. When it ends, or another
  session runs in it (`/clear`), the task is free at once. While it runs, the
  claim stays, however long the session is quiet; the board marks it when its
  lease has run out.
- For everybody else, and seen from a sandbox with its own process numbers, the
  lease decides: 120 minutes, or `--lease-min`. Each change a session makes to
  the queue renews everything it holds. **Looking renews nothing** (`board`,
  `show`, `snapshot`, `ready`, `history`, `limits`): on a job longer than the
  lease, send `heartbeat TASK_ID` well before it ends.
- What a session left running before a `/clear`, a `next --wait` for one, is
  refused as soon as another session is in its window. Claude Code names the
  session that is there. Where it does not, the last one that came counts, and a
  session that comes back with `/resume` adds `--session ITS_ID`.
- A session that lost its task is refused at its next `heartbeat` or `submit`.
  It stops, and leaves its branch for the new holder.
- `release TASK_ID --reason '…'` gives a task back, or a reading. `--holder
  SESSION` takes one away from a session that stands still. Read that session
  first.

## Leading

```bash
python3 "$TASKS_PY" add 'Say what is wrong when the import fails' \
  --acceptance 'a broken file names its line; a test shows it' --owns src/import --priority 1
python3 "$TASKS_PY" board
python3 "$TASKS_PY" limits --to-review 4 --to-land 6
```

- `plan` imports a whole graph; `add` puts in one task (`--after TASK_ID` waits
  for another to be accepted); `drop` takes out one that nobody works on and no
  other task waits for.
- A limit caps a stage: `--doing`, `--to-review` (finished, not accepted),
  `--to-land` (accepted, not landed); `none` lifts it, `--doing 0` pauses the
  queue. While a stage is full `next` hands out nothing new and says which one,
  so the free sessions go to `next --review` or to the merge that is stuck. That
  is the purpose: work that waits for the next stage helps nobody yet.
- After a squash or rebase merge the commit is not in the target. Say it:
  `landed TASK_ID --head COMMIT_ON_THE_TARGET`.
- `history TASK_ID` has every step with its time and session, so how long work
  waited for a reader or a merge can be computed instead of remembered.
- `/status fleet` counts the queue beside the sessions that are free.

## Limits

One machine and a local disk (it relies on `flock`). Everyone who can write to
the repository can write to the queue; identities are for correlation, not for
access. `owns` is a rule between tasks of this queue, not a lock on files.
`/fast-run` keeps a ledger of its own for each run and does not read this queue.
`next --wait` renews what its session holds for as long as it waits. Outside
Claude Code it cannot see that its session has ended: a waiter left behind takes
a task for nobody and keeps it for one lease.
