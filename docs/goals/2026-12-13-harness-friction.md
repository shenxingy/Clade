**English**（中文版尚未提供 — [README 中文版](../../README.zh-CN.md)）

← Back to [README](../../README.md)

# Goal: four harness frictions — compaction, waiting, Workflow tails, session opening

> **Role: the active goal for four problems measured on 2026-12-12 and 12-13.**
> It says what is wrong, what to change, and what "fixed" looks like in numbers.
> The owner asked for it on 2026-12-13. Its open work is the section
> "2026-12-13 harness-friction goal" in [`TODO.md`](../../TODO.md), the single
> source of open work: tick items there. [`NOW.md`](../NOW.md) names the
> workstream in flight. When every target below is measured, record the outcome
> at the top of this file; from then on it is history.

## Observation window on 2026-12-14

At 20:13 UTC there were 11 main-thread summary events since installation
at 08:16 UTC. Scoring requires the first 20 summaries, including at least
18 that state both the goal and delivery state. Event counts alone cannot
establish that. The seven-day waits for poll and fan-out measurements
are still open. Keep the [targets](#what-fixed-looks-like) unchanged.

## Contents

- [Bottom line](#bottom-line)
- [Needs the owner](#needs-the-owner)
- [What fixed looks like](#what-fixed-looks-like)
- [How the numbers were measured](#how-the-numbers-were-measured)
- [W0 — Measure first](#w0--measure-first)
- [W1 — Long sessions lose state at compaction](#w1--long-sessions-lose-state-at-compaction)
- [W2 — Agents poll instead of waiting for a signal](#w2--agents-poll-instead-of-waiting-for-a-signal)
- [W3 — Workflow runs end on one straggler](#w3--workflow-runs-end-on-one-straggler)
- [W4 — Every session opens heavy: relocate, never delete](#w4--every-session-opens-heavy-relocate-never-delete)
- [A session once this is fixed](#a-session-once-this-is-fixed)
- [Order](#order)
- [Not in this goal](#not-in-this-goal)
- [Sources](#sources)

## Bottom line

Fix four measured frictions in Clade, in the order W0 → W1 and W2 → W3 → W4.
W0–W3 need nothing from the owner and start now. W4 waits on two of the
owner's decisions ([Needs the owner](#needs-the-owner)).

Four problems, each measured over the 30 days to 2026-12-13 on the author's
machine (scope in [How the numbers were measured](#how-the-numbers-were-measured)):

1. **Long sessions lose state at compaction.** 176 interactive sessions
   compacted 1,813 times. 37 of them compacted 11 times or more, and the 75
   sessions with three or more hold 96% of those compactions. Clade gives the
   summarizer no instructions, and the restored note's task slot is always
   empty.
2. **Agents poll instead of waiting for a signal.** 21,159 of 145,753
   main-thread Bash calls (14.5%) were status polls. The turns that issued them
   processed 13.3% of all main-thread context tokens, at a median 234k tokens
   per turn.
3. **Workflow runs end on one straggler.** 82.0 of 650.8 hours of makespan
   (12.6%, 479 runs) was one agent running alone while slots sat idle. 191 runs
   lost 15% or more, and scripts with two or more `parallel()` barriers lost
   24.0%.
4. **Every session opens heavy.** A fresh session in this repository holds 81.4k
   tokens before any work, and an interactive session's first reply carries a
   median 106.3k. Every model call re-reads that opening.

The order is W0 (instruments, so that "fixed" can be checked) → W1 and W2 (the
largest effect, all reversible) → W3 → W4 (owner-gated, checked by replay).
Everything here adds or moves. Nothing is deleted (#238).

## Needs the owner

- **To start W0–W3: nothing.** They are reversible additions. Agent sessions
  build them in order, one PR each.
- **W4, two decisions.**
  1. Yes or no on the replay spend. A 3-agent pilot first (about $9–18 at list
     price), then about 40 agents for four groups at one repetition (about
     $115–235). Both are paid from subscription quota, not dollars. Without a
     yes, the relocations wait.
  2. A yes on each relocation PR, which lists exactly what moves where. Without
     it, that group stays where it is.
- **Outside this repository.** Two pieces of work happen outside it:
  - the private tail of the deployed global file (the machine map and
    CI-hardware table, about 6.5k characters) moves into private files under
    the same rules;
  - NOW.md is added to the five shared repositories that get most of the
    owner's prompts (W1.4).

  Both are agent work, done once the owner says go.

## What fixed looks like

Each target is measured with the instrument named, on the same definitions as
the baseline.

| # | Metric and its scope | Baseline | Fixed | Instrument |
|---|---|---|---|---|
| W1 | Main-thread compactions whose summary gets Clade's instructions | none: `pre-compact.sh` prints two HTML comments | every one | hook test, then a sample of summaries |
| W1 | Restores whose task section holds the owner's own words | 0 of 25 checked (2026-09-18 → 10-26) | every restore of a session that has an owner message | W1.2's tests, then a sample |
| W1 | Interactive sessions that compact 11 times or more, at the same compaction window | 21% (37 of 176) | at most 6% | `context-census.py` (W0.1) |
| W1 | Hand-off nudges followed by `/handoff` or a session end within 30 min | no nudge exists; `/handoff` ran 4 times | at least half | nudge log |
| W2 | Poll-like share of main-thread Bash calls | 14.5% (21,159 of 145,753) | at most 5% | `workflow-scorecard.py --polls --summary` (W0.2) |
| W2 | Repeat polls of one target within 15 minutes, per 30 days | 5,701 | at most 1,000 | same |
| W2 | Poll turns' share of main-thread processed context tokens | 13.3% | at most 5% | same |
| W3 | Outlived share of Workflow makespan | 12.6% (479 runs) | at most 9% (≥ 100 runs after W3) | `workflow-scorecard.py` |
| W3 | Runs losing 15% or more to stragglers | 40% (191 of 479) | at most 25% | same |
| W3 | Multi-barrier `parallel()`-only launches with no warning or stated reason | 27 of 479 | none | preflight log |
| W4 | Fresh session opening at this repository's root | 81.4k tokens | at most 70k | `claude -p "/context"` |
| W4 | Deployed global instruction file | 48.6k characters (~18k tokens) | at most 30k characters | `wc -m` |
| W4 | Interactive first-reply context, median | 106.3k tokens (176 sessions) | at most 99k (≥ 100 sessions) | `context-census.py` (W0.1) |
| W4 | Replay result for each moved group | — | no group loses more than the floor | replay harness, instruction arm (W4.0) |

## How the numbers were measured

- **Window.** Main-thread transcript records dated 2026-11-11 or later that
  were still on disk on 2026-12-13: 586 main transcripts across the author's
  five Claude Code profiles on one host. Claude Code deletes a transcript 30
  days after its last write, so the first days of the window are partly gone.
  Subagent transcripts are excluded unless a line says otherwise.
- **Session kinds.** A session is headless when its entrypoint is `sdk-cli` and
  interactive otherwise: 176 interactive and 398 headless sessions had a record
  in the window.
- **Prompts.** A prompt is a main-thread user record whose origin is human,
  counted once per record and filed under the repository the session ran in.
  A session started inside a worktree files under the worktree, so a
  repository's count is a lower bound.
- **Polls.** A poll is a Bash call matching the polling shapes: `sleep`, an
  `until` or `while … sleep` loop, `watch`, `gh pr|run checks|view|status|watch`,
  a `tail` of a `.log`/`.out`/`.output` file, or a `cat` of a `.output` file. Its
  target is the file, the PR or run number, or the normalized command. A repeat
  is the same target polled in the same session within the previous 15 minutes.
- **Processed context tokens.** The input + cache-read + cache-creation tokens
  of each assistant message, counted once per message id. Most of it is cache
  reads, so this measures volume processed, not price.
- **Workflow figures.** `workflow-scorecard.py --since 30 --json`, run on
  2026-12-12: 479 runs started 2026-11-15 → 12-11, each joined to the script it
  was launched with. "Outlived" is the scorecard's term: time one agent runs
  alone after the siblings it started with have finished.
- **Opening.** `claude -p "/context"` in a fresh session at this repository's
  root, on 2026-12-12.
- **Provenance.** The scripts and their outputs are frozen outside the
  repository, on the author's machine, in
  `~/.local/share/clade/harness-friction-baseline-2026-12-13/`. The [W0 replay](#w0-replay) compares the instruments on a shared cutoff.

## W0 — Measure first

**Why.** "Fixed" needs the same numbers read the same way later. Transcripts
expire after 30 days, and the baselines above came from one-off scripts.

**Deliverables**

- **W0.1 `context-census.py`, per session.** For each main session:
  - compactions, bucketed 0 / 1 / 2 / 3–5 / 6–10 / 11+, interactive and
    headless apart;
  - span, first-reply context, and `/handoff` and `/pickup` uses;
  - tool-result text by tool, and Bash output by size and by command.

  The script already counts compactions per scope and main-session input
  volume.
- **W0.2 `workflow-scorecard.py --polls --summary`, across sessions.** Polls by kind,
  repeats within 15 minutes, and the poll turns' processed tokens and their
  share, interactive and headless apart. The poll matcher lives in one module
  that the W2 hook also imports, so the hook and the measurement cannot
  disagree.
- **W0.3 `workflow-scorecard.py`, script shape.** A `shape` field on each run
  (pipeline only, `parallel()` only with one call or with two or more, both, or
  serial), read from the script the run was launched with. The ledger keeps
  it, and a weekly list names the 10 worst runs with the unit that ran alone.
- Each new mode ships a `--self-test`, and `test_self_tests_can_fire.py`
  removes each guard in turn to prove it can go red.

**Done when**

- Run on one day beside the frozen scripts, each instrument reproduces the
  frozen figures on the same transcripts, and the PR explains any difference.
- A dated baseline row is in each ledger, so the comparison no longer depends
  on transcripts that expire. The Workflow run ledger has had nothing appended
  since its 2026-10-24 seed, and scheduling it is an open owner item in
  `TODO.md`, so W0 writes the baseline row by hand either way.

### W0 replay

On 2026-12-13 the original script and the new instruments agreed on the
same 33 days, from 2026-11-11 00:00 UTC through 2026-12-14 00:00 UTC
(exclusive). The original study kept its output and scripts but no immutable
transcript snapshot or exact end instant. The replay saw 587 files instead
of 586. The difference from the original totals is **not** a measured
improvement. Use a fixed end time on both sides of future comparisons.

| Metric | Original study | Same-window replay, both implementations |
|---|---:|---:|
| Interactive sessions / compactions / 11+ | 176 / 1,813 / 37 | 176 / 1,810 / 37 |
| Headless sessions / compactions | 398 / 76 | 398 / 76 |
| Bash share of tool-result characters | 85.0% | 85.0% |
| Polls / Bash calls | 21,159 / 145,753 | 21,097 / 145,293 |
| Repeated targets within 15 minutes | 5,701 | 5,688 |
| Poll-turn share of processed tokens | 13.3% | 13.3% |

Run from the checkout, with the clock pinned for a comparison. Omit
`--now` and use `--since 30` for a rolling month. Keep the raw JSON private.

```sh
python3 configs/scripts/context-census.py --main-only --since 33 --now 2026-12-14T00:00:00Z --json
python3 configs/scripts/workflow-scorecard.py --polls --summary --since 33 --now 2026-12-14T00:00:00Z --json
python3 configs/scripts/workflow-scorecard.py --since 7
```

The census includes `sessions` and `session_summary`. Add `--snapshot` to
save a dated copy including the poll totals. In the scorecard, plain
`--polls` retains the per-job repeat report for existing callers.
`--summary` uses the December command patterns, including the first
matching call, and counts a message's tokens once across streamed blocks.
The matcher is a heuristic. Check false positives before using it to deny
a command.

A private replay ledger holds 479 ends. A second import appended zero rows.
Reading it back reproduced the same five groups and ten worst runs. The
dated census and poll snapshots live beside it. No scheduler was enabled.

Joining the original 479 run records to their launches reproduced all five
rows in W3, including the 27 multi-barrier runs at 24.0%. The weekly table
ranks the ten largest losses by seconds and names each run's leading
straggler. `--ledger` retains the shape and `--ledger-summary` groups the
latest ends. Old rows without a shape stay unknown. Inline scripts and
session workflow scripts are available by default. For other file-backed
launches pass one `--script-file PATH` per trusted JavaScript file. Missing
or changed files limit retrospective measurements. The classifier counts
calls lexically, including comments, as in the original study.

## W1 — Long sessions lose state at compaction

**What is wrong (measured)**

- **Compaction fires at about 317k tokens.** All 1,889 compactions in the
  window were automatic: median preTokens 317,875, p10 316,620, p90 322,858.
  This repository's context-window policy (#175, a trial) sets
  `autoCompactWindow` to 350000, and Claude Code keeps a 33k buffer below it.
- **It concentrates in long interactive sessions.** 176 interactive sessions
  compacted 1,813 times. 52 never compacted, and 37 compacted 11 times or more.
  The 75 sessions with three or more hold 1,743 of them (96%). Interactive
  sessions ran a median 13.2 hours from first to last record (p90 96.9 h, max
  478.9 h). Headless sessions compacted 76 times in all.
- **The summarizer gets no instructions.** Claude Code uses a PreCompact hook's
  standard output as instructions for the summary, up to 10,000 characters.
  Clade's `pre-compact.sh` prints two HTML comments there.
- **The task slot is always empty.** `pre-compact.sh` records a task only from
  `.claude/current-task.md`, and nothing writes that file. As the hook's
  header records, all 25 restores checked (2026-09-18 → 10-26) carried no task.
  The fix is queued in `TODO.md` ("Put what the user asked into the compaction
  note, mechanically") and not built.
- **The hand-off rule does not fire.** `/handoff` ran 4 times in the window.
  The global file's rule, "context ~80% full → run `/handoff`", is prose, and
  nothing prompts it at the right moment.
- **Command output fills the window, and most of it is reads.** Tool results
  put 371.7M characters into main threads:
  - Bash output is 85.0% of that, MCP tools 7.2% and Read 6.4%.
  - By command, `sed` is 24.0%, `git` 15.1%, `cat` 10.7%, `grep` 10.1% and
    `python3` 9.5%.
  - By size, results of 1–20k characters carry 83% of the Bash text. Results
    over 20k carry 7.5%.
  - Poll output is small. It was 5.5% of tool-result text when measured on
    2026-12-12, over records dated 2026-11-11 onward. A poll costs its turn
    (W2), not its output.
- **Where the owner works most, there is no NOW.md.** The owner typed 1,503
  prompts in the window. 1,357 of them (90%) went to five repositories, and
  none of the five has a `docs/NOW.md`. This repository was sixth, with 64
  prompts, and has one. In those five, a new or compacted session can learn
  what is in flight only from the conversation.

**Fix**

- **W1.1 Summary instructions.** `pre-compact.sh` prints the block below in
  place of the two comments. It is fixed, at most 2,000 characters, and printed
  for the main thread only. The snapshot file it writes stays as it is.
- **W1.2 The owner's own words in the note.** Build the queued `TODO.md` item
  exactly as specified there:
  - take only typed user records (`type` user, string content, not `isMeta`,
    not a tool result);
  - escape role labels, and mask the text through `redact.py`;
  - bound its size;
  - add the fixed line saying that work the user has not asked for is out of
    scope.

  This fills the Current Task slot. The `.gitignore` decision for
  `compact-state.md` comes first.
- **W1.3 A hand-off nudge at a natural boundary.**
  - `pre-compact.sh` counts compactions per session, under the runtime
    directory.
  - When `land-pr.py` or `gh pr merge` succeeds in a session that has
    compacted twice or more, a PostToolUse hook adds one line: "This session
    has compacted N times and just landed #PR: run /handoff, then /clear or
    start a new session."
  - The restore after the third compaction carries the same line, once.
  - It never fires in a subagent or a dispatched worker.
- **W1.4 NOW.md in the five most-prompted repositories, on the owner's go.**
  Each file comes from `configs/templates/NOW.md` and goes in through that
  repository's own PR. These repositories are shared, so the PR also adopts
  the template's rule: each writer changes only their own workstream's line.
  `session-context.sh` and `pre-compact.sh` already read `docs/NOW.md`, or a
  root `NOW.md`, in any repository.
- **W1.5 Reading volume: decide after W0.** If main-thread reading still
  dominates once W1.1–W1.3 are in, design a nudge that sends broad reads to
  `Explore` or `wf-reader`. Nothing is built before the number says so.

The W1.1 block, as a draft:

```text
Compaction instructions from Clade (main thread).
Keep, in the user's own words where possible:
- the current goal and its acceptance criteria;
- every decision the user made or approved, with its reason, and every correction;
- numbers with their population and scope;
- delivery state: repository or directory, branch, PR number, merged or not,
  deployed or not, and what is still untested;
- paths of files created or changed, and the next step.
Drop command output, poll and status-check results, and file contents that are
on disk (name the path instead). Keep a failed approach as one line: what
failed and why. Work the user has not asked for in this session is out of scope.
```

**Done when**

- A test runs the real hook on a main-thread input and finds the block on
  standard output, under 2,000 characters. On an `agent_id` input it prints
  nothing. Deleting the block's `echo` turns the test red.
- In the first 20 main-thread compactions after install, at least 18 summaries
  state the goal and the delivery state.
- Every restore of a session that has an owner message shows that message
  verbatim in the task section. W1.2's own tests cover the provenance rules.
- Over 30 days, at most 6% of interactive sessions compact 11 times or more
  (from 21%, 37 of 176). The comparison holds the compaction window fixed: if
  the #175 trial changes `autoCompactWindow`, this target is re-based first.
- The nudge log shows `/handoff`, or a session end within 30 minutes, after at
  least half the nudges.
- A fresh session in each of the five repositories shows a "Current work"
  block.

## W2 — Agents poll instead of waiting for a signal

**What is wrong (measured)**

- **How many.** 21,159 of 145,753 main-thread Bash calls (14.5%) were polls.
  18,962 of them (90%) were in interactive sessions.
- **By kind.** A `tail` of a log 7,869. `gh` status 4,889. Reading a background
  task's `.output` 4,386. `sleep` chained to something else 3,261. `until` or
  `while` loops 747. Other 7.
- **Repeats.** 5,701 polls (26.9%) repeated a target already polled in the same
  session within 15 minutes: 34% of log tails, 33% of `gh` checks and 27% of
  `.output` reads.
- **What each one costs.** Each poll is a full model turn. The 20,585 assistant
  messages that issued polls processed 4.72B context tokens, 13.3% of the
  main-thread total of 35.46B. The median was 234k tokens per turn (p90 301k),
  because long sessions sit near the compaction line.
- **What already exists.**
  - This Claude Code build refuses a bare foreground `sleep`.
  - A background task notifies the session when it ends.
  - The Monitor tool wakes the agent on a matching output line.
  - `pre-tool-guardian.sh` warns a subagent whose wait can outlast 270
    seconds.
  - `land-pr.py` and mainline-ci make waiting on hosted CI unnecessary.

  The rules already say "never poll checks", and the main thread polled
  anyway. Prose did not hold.

**Fix**

- **W2.1 A wait-guard.** A PreToolUse hook on Bash, for the main thread and
  headless workers. Subagents keep `pre-tool-guardian.sh`'s 270-second rule.
  - It uses W0.2's matcher.
  - It remembers each target's last poll per session, under the runtime
    directory, never at a fixed `/tmp` path.
  - On a repeat, or on a foreground loop, it adds the matching line from the
    table below.

  | The poll | What to do instead |
  |---|---|
  | Re-reading a background task's `.output` | Nothing: the task sends a notice when it ends. End the turn or do other work, then read the output once, after the notice. |
  | `tail` of the same log again | Monitor with `tail -F <log> \| grep --line-buffered '<pattern>'`, which wakes the agent on that line only. |
  | `gh pr checks` or `gh run view` again | Hosted CI is the receipt: gate with `ci-local.py`, land with `land-pr.py`, and mainline-ci tests main. Where hosted CI is the only gate, check once, at its typical duration. |
  | A foreground `until`/`while … sleep` loop, or a `sleep` of 30 s or more chained to a command | Monitor with the `until` condition, or `run_in_background`. The notice resumes the turn. |

- **W2.2 Warn for 7 days, then decide.** Label 50 fires.
  - If at least 90% were real polls, deny a repeat poll of one target within 5
    minutes. The deny names the alternative from the table, and `friction-rank.py`
    shows the refusal family.
  - Otherwise fix the matcher and warn for another week.

**Done when**

- **Tests.**
  - Each row fires on its shape.
  - The hook stays silent on a first check, a `run_in_background` call and a
    subagent.
  - Removing each guard turns its test red.
  - The hook adds under 50 ms per call and fails open.
- **Targets**, 30 days after W2.2:
  - polls are at most 5% of main-thread Bash calls (from 14.5%);
  - repeats within 15 minutes are at most 1,000 (from 5,701);
  - poll turns are at most 5% of processed context tokens (from 13.3%).
- `friction-rank.py` shows no new refusal family that the owner calls wrong.

## W3 — Workflow runs end on one straggler

**What is wrong (measured, 479 runs started 2026-11-15 → 12-11)**

- **How much.** 82.0 of 650.8 hours of makespan (12.6%) was outlived time:
  one agent running alone while slots its siblings had used sat idle. 191 runs
  (40%) lost 15% or more, 61.9 hours in all.
- **Concentration.** The 10 worst runs hold 32% of the outlived time, the 25
  worst 51% and the 50 worst 68%.
- **By script shape.** Shape is counted by the calls written in the script:

  | Shape | Runs | Outlived | Runs ≥ 15% |
  |---|---|---|---|
  | `parallel()` only, 2+ calls | 27 | 24.0% | 44% |
  | `parallel()` only, 1 call | 148 | 16.2% | 51% |
  | both | 125 | 13.9% | 40% |
  | `pipeline()` only | 134 | 11.9% | 39% |
  | serial (no fan-out) | 45 | 1.2% | 4% |

- **By size.**

  | Agents in the run | Runs | Outlived |
  |---|---|---|
  | 1–4 | 140 | 13.7% |
  | 5–8 | 103 | 18.3% |
  | 9–16 | 90 | 18.2% |
  | 17+ | 146 | 9.2% |

  When units outnumber slots, the queue packs them.
- **The longest tails come from single long units.** A data unit ran alone for
  323 of its 335 minutes, a re-anchor unit 216 of 228, a lane 186 of 230, a fix
  unit 147 of 177 and a land unit 120 of 281.
- **By phase.** The alone time of each run's worst straggler is Fix 8.9 h,
  Review 8.0 h, Finish 7.2 h, Build 6.3 h, Data 5.6 h and Land 4.3 h.

**Fix**

- **W3.1 Warn on multi-barrier scripts.** `workflow-preflight.sh` warns, and
  never denies, when a script makes two or more `parallel()` calls and no
  `pipeline()` call.
  - A `// barrier: <reason>` comment saying why every result is needed at once
    silences it.
  - The warning gives the measured cost and shows the `pipeline()` form.
  - Over the 479 recorded launches it would have fired on 27 (5.6%).
- **W3.2 The sizing rule, at the moment of writing.** Every fan-out warning,
  one `parallel()` call included, carries the rule:
  - cut more units than slots;
  - start the largest first (longest-processing-time first, Graham 1969);
  - split any unit expected to run over twice the median;
  - detach long external jobs.
- **W3.3 Detach so the job outlives the agent.** This finishes the guidance half
  of the open `TODO.md` item "Foreground waits longer than 5 minutes expire the
  subagent prompt cache".
  - Start a long job with `nohup` or `systemd-run`. On 2.1.283, a subagent's
    `run_in_background` jobs end with its final response.
  - The unit returns the job handle and the result path.
  - A later stage, or the lead, collects the result.
- **W3.4 Review the worst runs weekly.** W0.3's weekly list of the worst runs
  and their lone units is read each week. The next script fixes the shape that
  caused each one.

**Done when** (at least 100 runs launched 7 days or more after W3.1 and W3.2
land)

- Outlived time is at most 9% of makespan (from 12.6%).
- At most 25% of runs lose 15% or more to stragglers (from 40%).
- No `parallel()`-only launch with two or more calls goes out without a warning
  or a stated barrier reason (preflight log).

## W4 — Every session opens heavy: relocate, never delete

**What is wrong (measured)**

- **The opening.** A fresh session at this repository's root holds 81.4k of its
  350k-token window before the first prompt (`claude -p "/context"`,
  2026-12-12):

  | Part | Tokens |
  |---|---|
  | Memory files | 47.4k |
  | · this repository's CLAUDE.md | 20.9k |
  | · the global file | 18k |
  | · a machine-level file | 4.4k |
  | · the auto-memory index | 3.8k |
  | · a global rules file | 0.2k |
  | Skill listing | 18.5k |
  | MCP server instructions | 4.8k |
  | Messages | 3.8k |
  | Custom agents | 3.5k |
  | System prompt | 2.7k |
  | MCP tools | 0.7k |

- **The first reply.** An interactive session's first reply carries a median
  106.3k tokens (p10 93.9k, p90 120.3k; 176 sessions).
- **Every call re-reads it.** There were 158,870 main-thread assistant messages
  in the window, so each 1k tokens off the opening is about 159M fewer
  processed tokens per 30 days in main threads alone. That is 0.45% of the
  35.46B, before subagents, and each 1k also puts compaction off a little
  longer.
- **Sections needed only now and then.** The deployed global file
  (`~/.claude/CLAUDE.md`) is 48.6k characters: the public template
  `configs/CLAUDE.md` (32.4k) plus a private tail (16.2k). Four template
  sections matter only during one activity:

  | Section in `configs/CLAUDE.md` | Characters | Needed when | Moves to | Stays in place |
  |---|---|---|---|---|
  | CI — run it on hardware you already own | 7,341 | running or reading a gate | the `/green` skill and `docs/ci-gates.md`. `ci-local.py`'s own summary already names PARTIAL, FLAKY and NOTHING RAN | about 5 lines: the local run is the gate; run `ci-local.py`; PARTIAL, FLAKY and NOTHING RAN are not green; never chain it behind `echo` |
  | Merge, then test | 3,452 | landing a PR | the merge skill and `land-pr.py`'s own messages | 3 lines: gate once on the head; land with `land-pr.py`; never re-gate because main moved |
  | Workflow scripts (inside Adaptive Delegation) | 2,947 | writing a Workflow script | a rules file the lead reads before writing one, plus the preflight warnings | the pointer, and the `pipeline()`-over-`parallel()` rule |
  | README & Docs | 2,059 | touching a README or `docs/` | a path-scoped rule in `configs/rules/` | — |

  Together they are 15.8k characters, about 14k once the pointers are left
  behind.
- **This repository's CLAUDE.md.** It is 54.8k characters over 599 lines. Key
  Commands (12.9k) and Architecture (11.6k) are mostly history and rationale.
  The open `TODO.md` item "CLAUDE.md mixes incident history into current
  instructions" is moving that out one group per PR; #413 did the first.

**Fix (one group per PR, each reversible)**

- **W4.0 The instruction arm of the replay.** Built with no model calls. The
  model-tier A/B harness (`docs/research/model-tier-ab/`; protocol in
  `docs/research/2026-10-23-workflow-effort-and-reader-ab.md`) gains an arm.
  - The arm runs each of the harness's 8 known-answer fixes in a headless
    session whose config directory holds a variant global file: the full file,
    or the file minus one group.
  - It keeps the same grader and leak check.
  - `test_model_tier_ab_harness.py` covers it.
- **W4.1–W4.4 One PR per group in the table, README & Docs first** (the
  smallest risk). Each PR:
  - moves the block verbatim to its new home and leaves a one-line pointer;
  - carries a test proving the new home arrives when it is needed: a skill in
    the listing, a rule glob, a hook's output;
  - runs the replay on the full file and on the file minus this group.
- **W4.5 This repository's CLAUDE.md.** The history move continues under its
  existing item, one group per PR. Any check or test that pins a moved passage
  moves with it. `check-ci-checklist.py` and `check-arch-map.py` did that when
  the CI and architecture sections left this file on 2026-11-16.
- **W4.6 The private tail, outside this repository.** The machine map and the
  CI-hardware table move into private files that the skills needing them
  already read. The line that defines what "artifact" means stays always
  loaded.

**How quality is protected**

- **Nothing is deleted.** Every moved block keeps a pointer, and arrives when it
  is needed:
  - a skill, when it is invoked;
  - a path-scoped rule, when a matching file is touched (`rule-injector.sh`
    had made 1,283 deliveries by 2026-11-26);
  - a hook, when its action happens.
- **What must always hold becomes enforcement, not prose.** `ci-local.py`'s exit
  codes, `land-pr.py`'s checks and `committer`'s push rules already enforce most
  of the CI and merge sections. A prose rule is followed about 64% of the time
  (arXiv:2605.10039, as cited in this repository's CLAUDE.md). A check runs
  every time.
- **One group at a time, replayed before and after.** A group whose removal
  loses more than the preset floor (two net solves, ledgered 2026-11-05) moves
  back.
- **The replay's blind spot.** The replay measures how accurately code is
  fixed. It cannot see delivery rules such as CI and merging. For those, the
  guard is the enforcement above plus a week of watching:
  - `friction-rank.py` for a new refusal family;
  - `correction-detector` for a correction that names the moved rule;
  - `harness-usage.py` for the new home firing.
- **The honest expectation.** The measured benefit is room and cost, not
  quality. That paper found no effect from file size, so a shorter file is not
  expected to raise adherence. It is expected to keep the same adherence with
  fewer tokens.

**Done when**

- A fresh session here opens at no more than 70k tokens (from 81.4k).
  - About 7.5k tokens come off the global file. That is the four sections net
    of their pointers (about 14k characters) plus the private tail (about
    6.5k).
  - At least 4k tokens come off this repository's file, which ends at no more
    than 44k characters (from 54.8k).
- The deployed global file is at most 30k characters (from 48.6k).
- The interactive first-reply median is at most 99k tokens over at least 100
  sessions (from 106.3k).
- Every moved group passed the replay within the floor. Its new home fired in
  the following week whenever its activity happened.
- No correction in the 14 days after a move names the moved rule.

## A session once this is fixed

1. You open a session with `/pickup`, or with one line naming the deliverable.
   It starts at about 70k tokens here, and its "Current work" block says what
   is in flight.
2. Broad reading goes to `Explore` or `wf-reader`. The main thread keeps the
   conclusions.
3. When something runs long, the agent starts it in the background or under
   Monitor and ends its turn. You see one line saying what it waits for, not a
   stream of `tail` and `gh pr checks`.
4. A PR is gated locally and landed with `land-pr.py`, and mainline-ci tests
   main afterwards. Nothing waits on hosted CI.
5. A Workflow run is a pipeline with more units than slots, largest first, and
   long external jobs are detached. The run ends soon after its slowest real
   unit, not hours later.
6. When a PR lands in a session that has compacted twice, the agent says so and
   suggests `/handoff` and a new session.
7. If a compaction does happen, the summary keeps your goal in your words, the
   decisions, the numbers with their scope and the delivery state. The restored
   note shows your last messages verbatim.

## Order

| Step | Work | Waits on | PRs |
|---|---|---|---|
| 1 | W0.1–W0.3 instruments and baseline rows | — | 2 |
| 2 | W1.1 summary instructions | — (can run beside step 1) | 1, small |
| 3 | W2.1 wait-guard in warn mode | W0.2's matcher | 1 |
| 4 | W1.2 the owner's words in the note | the `.gitignore` decision | 1 |
| 5 | W1.3 hand-off nudge | — | 1 |
| 6 | W3.1–W3.2 preflight warnings | W0.3 | 1 |
| 7 | W3.3 detach guidance | — | 1 |
| 8 | W2.2 warn → deny | 7 days of W2.1 fires, 50 labelled | 1, small |
| 9 | W1.4 NOW.md in five repositories | the owner's go | 5, one per repository |
| 10 | W4.0 replay arm | — | 1 |
| 11 | W4.1–W4.6 relocations | the owner's yes, W4.0, the spend | 1 per group |

Every PR goes the usual way:

1. a worktree branch;
2. tests, with a mutation per guard;
3. `ci-local.py` green on the exact head;
4. `/create-pr`;
5. `land-pr.py`;
6. `./install.sh` once it is merged.

## Not in this goal

- **Measuring output quality or rework.** The owner closed it on 2026-12-12.
- **Deleting or retiring any hook, skill or rule** (#238, #245). Relocation only.
  A preventive guard is never retired for firing zero times.
- **The PreCompact prompt-hook removal.** It is an open owner decision in
  `TODO.md`, and this goal leaves it alone.
- **The context-window trial (#175).** Its own `TODO.md` item decides the
  default. W0.1's numbers feed it.
- **The skill listing (18.5k tokens).** It is tracked under "2026-09-20 skill
  listing budget follow-ups".
- **Paid APIs.** None. The replay spends subscription quota, and only on the
  owner's yes.

## Sources

- Claude Code documentation, all on code.claude.com:
  - [Hooks](https://code.claude.com/docs/en/hooks): a PreCompact hook's output
    becomes instructions for the summary.
  - [Context window](https://code.claude.com/docs/en/context-window): what
    survives a compaction.
  - [Tools reference](https://code.claude.com/docs/en/tools-reference): the
    Monitor tool.
  - [Scheduled tasks](https://code.claude.com/docs/en/scheduled-tasks):
    Monitor "avoids polling altogether".
- R. L. Graham, "Bounds on multiprocessing timing anomalies", SIAM Journal on
  Applied Mathematics, 1969. Starting the longest job first bounds makespan
  within 4/3 of optimal.
- This repository's research:
  - [Harness weight](../research/2026-11-14-harness-weight.md): relocate one
    group at a time, delete nothing.
  - [Workflow effort and reader A/B](../research/2026-10-23-workflow-effort-and-reader-ab.md):
    the replay set and its harness.
  - [Agent orchestration efficiency](../research/2026-09-02-agent-orchestration-efficiency.md):
    the straggler measure.
