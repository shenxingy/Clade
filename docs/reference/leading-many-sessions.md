**English**（中文版尚未提供 — [README 中文版](../../README.zh-CN.md)）

← Back to [README](../../README.md)

# Leading many sessions at once

For whoever hands work to five or more agent sessions and has to get the results
out: a person, or a session that leads others. For work you can cut into tasks
with a verify command up front, let [`/fast-run`](fast-run.md) lead instead. The
evidence behind each rule, with its sources, is in the
[research note](../research/2026-12-24-leading-many-agents.md).

## Contents

- [The one thing to watch](#the-one-thing-to-watch)
- [Start](#start)
- [The round](#the-round)
- [A task somebody else can finish](#a-task-somebody-else-can-finish)
- [Reading](#reading)
- [Landing](#landing)
- [Rules, notes and questions](#rules-notes-and-questions)
- [Which questions still need an answer?](#which-questions-still-need-an-answer)
- [The leader stops too](#the-leader-stops-too)

## The one thing to watch

**How long does finished work wait before it is in use?** More sessions make more
finished work. They do not make more delivered work once a later stage is full:
the reader, the checks, the merge, the release. When finished work piles up, do
not hand out more. Send the free sessions to the stage that is full, or leave them
idle. An idle session costs nothing; a finished change that waits half a day goes
stale, meets conflicts and is tested twice.

## Start

```bash
python3 "$TASKS_PY" bind --local --lands-on origin/main   # one queue for the clone
python3 "$TASKS_PY" limits --to-review 4 --to-land 6      # stop before stock builds up
```

`$TASKS_PY` is the `/tasks` skill's `scripts/tasks.py`; the commands are in its
[local queue guide](../../configs/skills/tasks/references/local-queue.md). Name
the repositories and machines once in `~/.clade/patrol.json`, then `/status fleet`
shows them all.

Each session takes its work itself: `next`, and with nothing to do
`next --wait SECONDS`. In Claude Code run that in the background; its end wakes
the session, with a task or, when the time is over, without one. Elsewhere run it
in the foreground with a short limit, a few minutes, and call it again: a waiter
left behind there can take a task for a session that has gone and hold it for one
lease. Do not
write tasks into windows, and keep no second list of who does what. Two lists
disagree within the hour, and the same work is then done twice.

## The round

Run `/status fleet`. It takes seconds and no model, so it can run every few
minutes; look yourself when it shows something. Work from the top:

1. **Needs you.** An open dialog, an answer cut off by an error, a session that
   ended in the middle of its work. Nobody else sees these, and they do not go
   away. Minutes matter here, not the hourly look.
2. **A full stage** in the task queue: clear it before anything new begins.
3. **Finished and free.** Check the result (not the sentence that announces it),
   then close the session or let it take the next task.
4. **Silent or unknown.** Read the end of that session before you judge. A long
   thought and a dead line look the same from outside. Unknown means that its
   signs disagree or cannot be read: give it no work and do not close it.
5. **Pull requests** that have been green for long: why has it not landed?

Once an hour ask the other question: does the finished work bring the goal
nearer, or only the list?

Do not ask sessions how they are. It costs them a turn, and the answer is what
they meant to do. Read the state from the queue, Git and the patrol.

## A task somebody else can finish

- One result, one owner. Name the files it changes (`--owns`), so that the queue
  does not hand out two tasks that collide.
- Acceptance another session can check: a command and what it must show.
- What is out of bounds, and what form the answer has.
- Small enough to be read in one go. One task on which everyone meets the same
  fault is one task, whatever the number of sessions; cut it differently first.

## Reading

- Nobody accepts their own work. `next --review` never hands a session its own.
- First reading: everything at once, each finding with its kind and where else it
  can be. Later readings: only what changed since.
- After the third "fix first" stop reading. The author writes down another way.
- Scale it to the risk. A wording fix needs one quick look by another session,
  which is also what the queue asks before it accepts; money, access, deletion and
  migrations need a full reading, and a person.

## Landing

- Each task lands by itself, by the session that wrote it, when its own checks are
  green ([`/create-pr`, `/merge-pr`](../../configs/skills/delivery/SKILL.md)).
  One person or session that opens or merges everything becomes the queue.
- Do not collect finished work into a large batch. One red check then holds all of
  it, and every repair tests all of it again.
- A release takes a fixed commit. It does not close the main branch for the others.
- Test main after the merge (`mainline-ci.py`), and repair forward.

## Rules, notes and questions

- A rule that must hold sits in a tool: a limit in the queue, a check in the gate.
  A rule in a text is followed until the text is long.
- Give each rule a reason and an end. Do not change one twice in a day; sessions
  still work by the older one.
- One page per task, rewritten to the present state. A log that everybody appends
  to is read by everybody, and soon that reading is the work.
- A question to the leader names the decision, a recommendation and what happens
  without an answer. The asker goes on with the rest. A question nobody answered
  comes back louder, not only once.

## Which questions still need an answer?

Use [task-messages.py](../../configs/scripts/task-messages.py) on one machine.
It shares the relay hook's local message file. The regular install puts it in
the scripts directory. The Codex plugin ships it beside the tasks helper.
From a checkout, try the following with invented names in a scratch home.

```bash
(
HOME=$(mktemp -d) || exit 1
export HOME
messages=configs/scripts/task-messages.py
export CLADE_MESSAGE_LOG="$HOME/notes.log"   # optional existing text log
(umask 077 && touch "$CLADE_MESSAGE_LOG")

echo 'Which format should we export?' | python3 "$messages" send \
  --from editor --to lead --project atlas --task export --kind question --id format-1
python3 "$messages" read --mine lead --unanswered

echo 'Use CSV.' | python3 "$messages" send \
  --from lead --to editor --project atlas --task export --kind answer --reply-to format-1
python3 "$messages" read --mine lead --unanswered   # []
)
```

A send puts a record in a local inbox. It never types in a window, starts a
model, executes an order or changes a claim. Read without `--unanswered` to see
all messages addressed to you, or add `--sent` to follow questions you asked.
Filter either view with `--project` and `--task`. Use the queue's project and task
IDs. Lane names correlate messages and give no authority to act.

Report the current step with `--step editing`, `--step checking`, `--step on_dev`
or `--step live`. Omit it when unknown. The step is metadata in both logs.
A step never changes a claim or closes a question. For a board note, use
`--project board --task note-3` for note 3 and send from the lane that
just took the work. A later report without a step clears the word.

A question stays open until a declared answer names its `message_id`, reverses
the route and matches both project and task. An order, correction, result or
refusal leaves it open. Stop the refused action. If work itself answered the
question, send an answer pointing to the evidence. An older hook observation
gets a stable ID for its position in the append-only file. A guessed answer
or an answer without a reply ID cannot settle anything. Omit missing project
or task fields when replying to an old question. An unknown recipient cannot
appear in a named inbox.

Send 1–4096 characters on standard input. Use `--private` for metadata only.
Private sessions, private project trees and replies to private questions
also withhold the body. The sender checks conversation markers in parent
directories and privacy lists in the default, named and active profiles.
Both files keep only redacted text otherwise. Use a separate private channel for sensitive details. The JSON lines
live in `~/.local/state/clade/orchestration/messages.jsonl` (0600). Keep the
existing log and sender running during rollout. For a parallel text entry,
set `CLADE_MESSAGE_LOG` or pass `--log` with an absolute path to a separate,
existing 0600 file you own. No text log is chosen implicitly. Neither path
accepts a linked file.

Supply a unique `--id` once per send and reuse it with the same input on retry.
The receipt reports whether the message already existed and whether the text
copy was written. If that copy failed after the inbox write, the retry fills
the gap even from a replacement session, preserving the original session ID
and time. A corrupt inbox or incomplete line returns exit 2. Preserve the file
and reconcile it with the old log before relying on any empty result.
Unset the text log option to stop mirroring. The old log remains usable.

### Which sessions can the lead review for closure?

Run `python3 configs/scripts/task-messages.py close-check < snapshot.json` on the
same account as the inbox. Keep the input and the output private. A small
snapshot with invented identifiers looks like this.

```json
{
  "protected_panes": ["%90"],
  "lanes": [
    {"lane": "reed", "pane": "%91", "session_id": "trial-7", "managed": true,
     "accepted": true, "idle": true, "dialog": false, "jobs": 0,
     "questions": 0, "unpushed": 0, "unread": 0, "duties": []}
  ]
}
```

Supply the current pane and session IDs together. Protect personal windows and
mark only team sessions as managed. Use patrol and a fresh check of the pane,
child jobs and any detached work. Count outstanding questions in the old log,
unpublished changes and work still awaiting review. Only the recipient can
confirm acceptance. Omit facts you cannot verify. Unknowns keep a lane on hold.

List every future duty. A duty stays with this lane until a different successor
has agreed to take it, for example `{"successor":"fern","accepted":true}`.
The successor stays on hold in the same batch. The command also checks the
local inbox for unanswered questions in either direction. A missing inbox
holds every lane. Only before rollout, when you have confirmed this account
has never used typed messages, add `--inbox-unused`. An existing inbox is
always checked. An unreadable or corrupt one stops the report.

The command reads no terminal
and relies on the supplied observations for everything outside that inbox.

`review` means the lead can look again. `hold` gives the reasons. Save the
result with its snapshot and time, and recheck before any decision. This
command cannot close, resume, type in or start a session.

## The leader stops too

A leading session runs out of memory, meets a usage limit, or hangs on a dialog
like any other, and its lanes keep working toward nobody. Let something else watch
it: a timer that runs `/status fleet` and tells a person when the leader is under
NEEDS YOU, or a second session with that one duty.
