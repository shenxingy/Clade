# fast-run (快跑): a task graph to merged pull requests

← Back to [README](../../README.md)

`configs/scripts/fast-run.py` takes a plan (a `/tasks` dependency graph whose
tasks also name a verify command) and runs it to merged pull requests with no
human in the loop. The lead session (Claude Code, Codex or Kimi) writes the plan
and starts it; a dispatcher daemon outside the chat does the rest, so the work
does not stop when the chat does. In a chat, say `快跑` (or `/fast-run` in
Claude Code, `$clade:fast-run` in Codex, `/skill:fast-run` in Kimi Code): the
[fast-run skill](../../configs/skills/fast-run/SKILL.md) cuts the goal into a
plan, validates it and starts it with the commands below.

- [Quick start](#quick-start)
- [The plan](#the-plan)
- [What happens to one task](#what-happens-to-one-task)
- [A red base](#a-red-base)
- [How it keeps going](#how-it-keeps-going)
- [How wide it runs](#how-wide-it-runs)
- [Effort](#effort)
- [Settings](#settings)
- [Where things live](#where-things-live)
- [Giving a run up](#giving-a-run-up)
- [What proves it works](#what-proves-it-works)
- [Not yet](#not-yet)

## Quick start

```bash
F=configs/scripts/fast-run.py
python3 $F validate plan.json        # the checks start runs, plus the width per dependency level
python3 $F start plan.json           # import the graph, launch the daemon, return at once
python3 $F status                    # every task's phase, and what needs you (newest run)
python3 $F unblock --run ID --task KEY --note "the token is in the vault now"
python3 $F unblock --run ID --task KEY --own docs/facts.json --note "the script count is yours too"
python3 $F stop --run ID             # stop the daemon and its jobs; the work stays in the worktrees
python3 $F resume --run ID           # start a stopped or crashed run again
python3 $F abandon --run ID          # give a stopped run up: its files stop blocking new runs
python3 $F list                      # this repository's runs
```

Every command takes `--repo` (any checkout of the repository; default the
current directory). `start` and `validate` take `--slots claude=4,codex=4,kimi=2`;
`start` also takes `--ledger auto|beads|local`, `--remote`, `--foreground` and
`--no-systemd`; `unblock` takes `--own PATH` (repeatable), `--reset-attempts` and
`--clear-runtimes`. A refusal exits 2 and says what to change.

## The plan

A fast-run plan is a [`/tasks` plan](shared-tasks.md) — `plan_id` and `tasks`,
each task with `key`, `title`, `description`, `acceptance`, `depends_on`, `owns`
and `priority` — with five more fields per task:

| Field | Meaning |
|---|---|
| `verify` | Required. The command the **dispatcher** runs in the task's worktree once the worker exits; exit 0 is the task's own acceptance. A worker saying "done" is never read as done. |
| `runtime` | `claude`, `codex`, `kimi` or `any` (default `any`: claude, then codex, then kimi, by free slots). |
| `kind` | `implement` (default), `fix`, `review`, `docs`, `verify`, `collect`, `inventory`, `classify`. Sets the effort; see [Effort](#effort). |
| `effort` | An explicit override: `low`, `medium`, `high`, `xhigh` or `max`. |
| `timeout_minutes` | The wall-clock cap of one worker attempt (default 60, at most 480). |

The plan may also carry a one-line `goal` and a `settings` object. The title must
be a Conventional Commit subject (it becomes the pull request's title). `owns`
lists literal paths relative to the repository root; a directory covers what is
inside it. The extras are stripped before the graph reaches `tasks.py`, whose own
compiler refuses cycles, unknown dependencies and two tasks that own the same
path without a dependency between them, so tasks running at once never share a
file. `start` also refuses a plan that owns a file an unfinished run in the same
repository still holds, unless that run was [given up](#giving-a-run-up).

[`fast-run-plan.example.json`](fast-run-plan.example.json) is a complete plan;
`orchestrator/tests/test_fast_run.py` validates it against `tasks.py`'s compiler.

## What happens to one task

Each task gets its own worktree, cut from the current default branch once every
dependency has merged, on branch `fast-run/<run_id>/<key>`. A task moves through
these phases:

| Phase | What happens |
|---|---|
| `waiting` | A dependency has not merged yet. |
| `queued` | Ready; waits for a runtime slot, memory, or a backoff. |
| `preparing` | The project's `Env bootstrap` command (its CLAUDE.md line) runs in the new worktree. Ignored environment directories such as `.venv` and `node_modules` are linked from the main checkout and excluded from git. |
| `working` | A headless worker runs the brief: `claude -p`, `codex exec` or `kimi -p`. |
| `verifying` | The dispatcher checks the tree, then runs `verify`. |
| `gate_wait`, `gating` | Before any push, the repository's full gate runs on the submitted commit, `ci-local.py --json` by default. |
| `base_wait` | The gate failed on named steps, and the commit the branch was built on is being gated too, once per run: [a red base](#a-red-base). |
| `landing` | Push the gated commit and open or update its pull request with the gate result. Transient publication errors retry here with the same record. Then `land-pr.py` merges the pull request into the current default branch. A merge the forge refuses (exit 18), or a land that fails on a passing forge error, waits here and is landed again with the same gate record, for up to `land_refused_minutes`. |
| `merged` | Accepted in the ledger; the worktree and branches are removed; dependents become ready. |
| `blocked` | Needs a human: the reason and the exact `unblock` command are in `blockers.md`. |
| `failed` | `max_attempts` attempts did not pass. |

After the worker exits, however it exited, the dispatcher checks the worktree
itself: commits on top of the base, nothing modified or untracked, and every
changed path inside `owns`. Then it runs `verify`, and the gate, and `land-pr.py`.
Each of those can send the task back, and each failure becomes the next
attempt's brief, quoting what failed: the out-of-scope paths, the verify output,
the gate's failing step, the merge conflict. A failing step is quoted as its
record keeps it: the end of its output, then any lines above that look like a
failure, so a suite's failed case reaches the worker when it is far above the
summary.

A FLAKY gate (green only on a rerun) goes back like a red one, also when the
same run was PARTIAL. A PARTIAL gate (lanes this host cannot run) blocks unless
the plan sets `allow_partial`; it then lands with `land-pr.py --allow-partial`.
A red gate first asks whether the base fails the same steps
([a red base](#a-red-base)). One gate per head: a conflict
resolution is a new head and gets a new gate, and nothing is re-gated because
main moved. Nor is a head tested again after it failed: an attempt that commits
nothing after a failed verify, gate or merge is not verified, gated or landed a
second time.

`land-pr.py`'s exit decides what follows a land that did not merge. A conflict
(17) or a failed merge check (22) goes back to a worker. A git or gh failure (20)
or a merge the forge never confirmed (19) is retried until three lands have run, unless
its output names an error that passes on its own (the forge answering `HTTP 5xx` or
`Bad Gateway`, a timeout, a dropped connection): that land waits like a refused merge,
below, and its `land-refused` event carries `transient: true`. A merge
the forge refused (18: a required check still running, a review not yet given, a
branch rule that admits merges only at certain times) is landed again with the
same gate record, after `backoff_seconds` doubling up to `backoff_cap_seconds`,
and runs no worker, verify or gate. It blocks only once the forge has kept
refusing for `land_refused_minutes`, and the reason quotes the forge's last
answer; 0 blocks on the first refusal. Each refusal is a `land-refused` event in
`events.jsonl` that carries the numbers that decided it (`refusal`, `elapsed`,
`delay`, `window`, `retry`), the one that blocks too. Refusals do not use up the
three tries of 19 and 20. An `unblock` restarts the refusal clock, as does a new gate. Any
other exit blocks; after a record that certifies nothing (16) the `unblock` gates the
head again instead of landing the same record. Each land first reads the pull request, and one the forge has merged
anyway (`gh pr merge` answered 502, say, and later lands were refused) is accepted then;
its dependents are queued in the same tick, so the run never finishes with them waiting.
And before a run ends, each pull request whose land blocked is read once more: one the
forge merged at the gated head after the block is accepted, and its dependents run.

## A red base

A gate that fails on named steps (a `ci-local.py` record names
`<workflow> › <job> › <step>`; a configured gate command is one step, "the gate
command") may be failing on the base too, and then no attempt of the task can
pass. So with `check_base` on, the dispatcher fetches the base branch and gates
`merge-base(head, <remote>/<base>)` with the same gate: once per base commit per
run, in a detached worktree under `<worktree_root>/<run_id>/.bases/`, holding a
gate slot and shed like a gate, its record in `gates/base-<sha12>.json`. Every
task that failed on that commit waits for the one result in `base_wait`.

Before reserving a base slot, the default gate checks the latest
`mainline-ci.py` result under the shared Git directory (`clade-mainline/`).
The branch, Git tree and platform must match. The original ci-local log must
confirm the verdict and name any failing steps. A rerun must agree. Missing,
incomplete or conflicting evidence falls back to the normal base gate.
Custom gates and the candidate's own gate always run independently.

- **The base passes, or the base gate could not say** (it timed out, it was
  killed from outside, by a signal as the OOM killer kills or with its whole
  process group, its env bootstrap failed, or its record is unreadable): the
  task goes back to a worker as before, with a line saying why the base could
  not be checked.
- **The task fails a step the base passes:** the task goes back, and the
  brief says which of its steps fail on the base too and which pass there, so
  are its own.
- **Every step the task fails fails on the base too**, whether the base fails
  just those or more (the task's change may fix the others): the task is held:
  blocked, not sent back, so no attempt goes on a failure it cannot fix, and
  the next brief tells the worker to merge the base and report `BLOCKED` if it
  still fails them. Once a merge fixes the base, the task's next gate shows
  any failure of its own. A red base is reported once, however many tasks it
  holds: one `red-base` event and one entry in the repository's
  `.claude/blockers.md`, each naming every step the base fails, and the run's
  `blockers.md` lists every task it holds under that base, each with its
  `unblock` command.

A merge in the run moves the base: the dispatcher fetches its tip and gates it
once, for every task it holds. A tip that no longer fails a held task's steps
sends the task back to `queued`, told to merge the base. A tip that still fails
them keeps the task held, now on that tip, which shares the earlier report; a
tip whose gate could not say keeps it held where it was. Neither reports again,
except for a task whose hold went straight to a re-check because the base had
moved before it was held: it has no report yet, so its red base is reported
then, once. A merge that lands while a tip is being gated is not missed: a task
whose verdict comes from a tip the base has since moved past is checked again
on the newest tip. A fetch that fails after a merge is tried again while a task
is held, backing off from `backoff_seconds` up to `backoff_cap_seconds`, 8
times (`BASE_REFETCH_TRIES`, about 20 minutes with the defaults). The run does
not end while one is due; once they are spent, the held tasks wait for the next
merge or an `unblock`.

`unblock` releases a held task at once, including one waiting on a re-check.
If that task carries the re-check's base gate, the gate goes on for another
task waiting on the same tip; with none, it is stopped, and the task goes back
once the stop lands. A run that is stopping as a base's env bootstrap ends
starts no gate on it; the next run prepares that base again. `check_base:
false` sends every red gate straight back, as before.

## How it keeps going

- **A rejected attempt** is retried within about a second; a crash or non-zero
  exit backs off from `backoff_seconds`, doubling up to `backoff_cap_seconds`.
- **A stalled worker** (no log output, no worktree change and almost no CPU for
  `stall_seconds`) is stopped, and the next attempt is told so.
- **A rate limit** in the last 30 lines of a failed log cools that runtime down
  (`rate_limit_cooldown_seconds`, doubling per repeat, capped at an hour) and
  moves the task on without spending an attempt. **A failed login** marks the
  runtime unavailable for the run; the task moves to another runtime, or blocks
  naming the login when none is left.
- **Two failures in a row on one runtime** move the next attempt to another
  runtime with a free slot, through a ledger handoff.
- **A worker that writes `BLOCKED: <reason>`** as its report's first line stops
  the task for a human. Independent tasks keep running; only its dependents wait.
- **A task that needs a file outside its `owns`**, such as a test, a lockfile, a
  generated file or a count the repository states about itself, comes back from
  the scope check, or its worker reports `BLOCKED:` naming the file. A run's
  plan is fixed, and a follow-up run for that file is refused while the task
  stays unfinished, so the owner widens the task instead: `unblock --own PATH`
  lets it change PATH for the rest of the run. The scope check, the next brief
  and the PR body read the widened list, and the PR body names what the owner
  added. `--own` is refused while an unfinished task that may run at the same
  time holds the path: one of this run that no dependency orders with this task,
  or one of another run. The run holds the path from the moment the unblock is
  queued. The `/tasks` ledger keeps the plan's `owns`, so a session coordinating
  through `/tasks` alone does not see the added path.
- **A worker that exits 0 with no new commit** after a failed verify, gate or
  merge stops the task the same way, with its report as the reason: the usual
  cause lies outside the task, such as a test that fails on the base too, or a
  broken machine. `unblock` lets that same commit run once more. A worker that
  crashed, or was stopped, before committing goes back with the same failure.
  A failure that does not repeat gets no second run either: a pass on a rerun
  of the same commit is a flaky pass, which fast-run sends back as it does a
  FLAKY gate.
- **A dispatcher crash or reboot** loses nothing: state is written every tick,
  and a restarted daemon re-adopts jobs that are still running (by pid, process
  start time and boot id) instead of starting them again. Under systemd the
  daemon restarts itself (`Restart=on-failure`); five unclean starts in 30
  minutes stop it as `crash-looping`, with a blocker.

Attempts are capped at `max_attempts`; launches that spend no attempt (rate
limits, sheds, restarts) are capped at three times that.

## How wide it runs

Width is the number of ready tasks, capped by the free slots of each runtime
(`slots`), by memory admission and, for verify and gate jobs, by load. A job is
admitted only while MemAvailable (and the room under the user's cgroup limit)
stays above `memory_floor_gib` after the job's estimate: a default per job kind
until three peaks are measured, then the largest of the last ten. Below the
floor the youngest of the run's jobs is stopped and requeued without penalty,
at most one every 30 seconds, never a land job, and the last job only below half
the floor. Each worker, prepare and verify job runs in its own `systemd-run
--user` scope with `MemoryMax=worker_memory_max_gib` and `MemorySwapMax=0` where a
user manager works; `CLADE_FAST_RUN_SCOPES=0` turns scopes off.
`CLADE_FAST_RUN_FIXED_HOST`, a JSON object with `mem_available` and `cgroup_room`
in bytes and `load_per_cpu`, replaces what the daemon measures; the self-test
sets it, and the daemon's log names it when it is set.

## Effort

Effort is a table, not a judgement made mid-run, and it is never lowered to go
faster:

| `kind` | Effort |
|---|---|
| `implement`, `fix`, `review`, `docs` | the runtime's own configured default |
| `verify` | `medium` |
| `collect`, `inventory`, `classify` | `low` |

An explicit `effort` wins. Codex has no `max`, so `max` is sent as `xhigh`. Kimi
has no effort flag; its PR body says so.

## Settings

Settings come from the defaults, then the private config (`~/.clade/fast-run.json`,
or the file `$CLADE_FAST_RUN_CONFIG` names), then the plan's `settings`, then
`--slots`. The private config is where host-specific values belong (CLI paths,
models, a gate command), so they stay out of the repository.

An explicit private limit on a runtime's slots, gate slots, worker memory or
load per CPU still caps the result after CLI overrides. An explicit memory
floor sets the minimum free memory. A plan may tighten these bounds. For
worker memory, zero requests no limit and a finite host limit still wins.
The dispatcher checks these bounds again on restart before admitting new jobs.
It leaves running jobs alone.

| Setting | Default | Meaning |
|---|---|---|
| `slots` | `{"claude": 4, "codex": 4, "kimi": 2}` | Workers per runtime at once; 0 turns a runtime off. |
| `gate_slots` | 2 | Gates running at once. |
| `stall_seconds` | 300 | Quiet time that marks a job stalled. |
| `max_attempts` | 4 | Attempts per task. |
| `poll_seconds` | 5.0 | The dispatcher's tick. |
| `backoff_seconds` | 10.0 | First delay after a crashed or non-zero attempt. |
| `backoff_cap_seconds` | 300.0 | Longest such delay. |
| `memory_floor_gib` | 8.0 | MemAvailable kept free; below it the youngest job is shed. |
| `worker_memory_max_gib` | 24 | MemoryMax of each worker, prepare and verify scope; 0 sets none. |
| `max_load_per_cpu` | 3.0 | Verify and gate jobs wait above this load. |
| `rate_limit_cooldown_seconds` | 300 | First cooldown of a rate-limited runtime. |
| `gate` | `"ci-local"` | Or `{"command": "<shell command>"}`, run in the worktree. |
| `allow_partial` | false | Land a PARTIAL gate instead of blocking on it. A step that passed only on a rerun still goes back to a worker. |
| `check_base` | true | Gate a red gate's base commit once per run, and hold the tasks that fail only what the base fails ([a red base](#a-red-base)); false sends every red gate straight back. |
| `verify_timeout_minutes` | 30 | Cap of one verify run. |
| `gate_timeout_minutes` | 180 | Cap of one gate run. |
| `land_timeout_minutes` | 30 | Cap of one `land-pr.py` run. |
| `land_refused_minutes` | 60 | How long a merge the forge refuses (`land-pr.py` exit 18), or a land that fails on a passing forge error (19 or 20 naming a 5xx, a timeout or a dropped connection), is landed again before the task blocks; 0 blocks at once. |
| `worktree_root` | `<repo>-fast-run` beside the repository | Where task worktrees go. |
| `models` | none | A model per runtime, passed as its `--model`/`-m`. |
| `commands` | none | Command overrides: `claude`, `codex`, `kimi`, `tasks_helper`, `gh`, `land`, `ci_local`, `git`. |

## Where things live

A run lives in `<git common dir>/clade/fast-run/<run_id>/`, shared by every
worktree of the repository:

| Path | Holds |
|---|---|
| `manifest.json` | The plan, settings, base branch and task ids, fixed at start. |
| `state.json` | Every task's phase, attempts and job; written atomically each tick. |
| `events.jsonl` | One line per event, append-only. |
| `status.json`, `summary.md`, `blockers.md` | What `status` prints; the verdict first; what needs you, with the commands. |
| `attempts/<key>/` | Each attempt's brief, log and report. |
| `gates/`, `land/`, `pr/` | Gate records and logs (a base commit's as `base-<sha12>.json`), land logs, pull request bodies. |
| `env.json` | The environment captured at start (mode 600), deleted when the run finishes. |
| `ledger.json` | The local ledger, when the repository is not bound to Beads. |
| `abandoned.json` | Written once by `abandon`: when, and what each released task held and left behind. |

With `--ledger auto` a repository bound to Beads through `/tasks` gets its
tasks, claims, handoffs and acceptances there, so other sessions see them; any
other repository gets the local ledger, which applies the same guards. That
includes a repository with a local `/tasks` queue (`bind --local`): the queue
hands any ready task to whoever asks, and a run's tasks belong to its dispatcher.

## Giving a run up

A stopped run keeps holding the files of every task it has not merged, so
`start` refuses any plan that overlaps them, and `unblock --own` any path among
them. `abandon --run ID` gives such a run up:

- It is refused while the run's daemon is alive (`stop` it first), and while a
  job the run started still runs with no daemon over it, as a crashed daemon's
  scoped jobs can: `resume` the run, then `stop` it, then abandon. It holds the
  daemon lock while it writes, so no dispatcher starts in between.
- It writes `abandoned.json` in the run directory. From then on neither overlap
  check reads the run: not its tasks' files, and not, in a repository bound to
  Beads, its tasks in `/tasks`. `tasks.py` has no command that releases a
  claim, so those stay claimed there and other sessions still see them.
- It changes nothing else. Worktrees, branches and pull requests stay where they
  are, and it prints each task's, to keep or remove by hand.
- An abandoned run cannot be resumed or unblocked, and a dispatcher started on
  it (a supervisor restart that was already due) exits at once. What is left of
  it goes in a new plan.
- Running it again changes nothing and prints the same report.

`status` and `list` show the run as abandoned.

## What proves it works

`python3 configs/scripts/fast-run.py --self-test` runs every end-to-end scenario
and unit group at once, in seconds: real git, worktrees, ledger, jobs and
liveness, with `fast_run_fakes.py` standing in for the agent CLIs, gh,
`land-pr.py` and `ci-local.py`; the red-base scenarios are in
`fast_run_selftest_base.py`. Every dispatcher in it, the detached daemon
`unblock` starts included, measures a fixed host, so it passes on a busy host
and under a 4 GiB cgroup cap. `orchestrator/tests/can_fire/fast_run.py`
removes the dispatcher's guards one at a time and requires the self-test to go
red for each, beside no-op edits that must keep it green.
`orchestrator/tests/test_fast_run.py` checks that the real `land-pr.py`,
`ci-local.py`, `gh` and agent CLIs accept the command lines the dispatcher
builds; the gh and agent CLI checks are skipped where those are not installed.

Not proved by those: a real agent finishing a real task (that needs a live
account and is run by hand), and systemd scopes (checked only where a user
manager answers). On macOS, where the daemon runs as a detached process, the
self-test passes, including the one detached daemon that `unblock` starts, and
so does `test_fast_run.py` apart from its codex and kimi checks, which need
those CLIs (Darwin 25.6, Python 3.14.2, 2026-11-28).

## Not yet

- Remote gate hosts, quota-aware dispatch, launchd on macOS, notifications.
