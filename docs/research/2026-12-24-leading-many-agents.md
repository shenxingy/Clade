---
title: "Leading many agent sessions: where the time goes, what others publish, what Clade built"
date: 2026-12-24
review_date: 2027-03-24
status: integrated
summary: >
  One leader ran 96 agent sessions within 30 hours, up to 48 at once, by hand, with
  Clade's tools. Measured from transcripts and Git: the sessions did not lack
  work or diligence. Finished work waited, and stopped sessions stood unseen.
  Published systems that run many agents put the hand-out, the limits and the
  watching into a program and keep a person or a leading agent out of the path of
  each change. Clade now has a patrol (`/status fleet`), a queue in the clone with
  claims that end with their session or their lease (`/tasks`, `bind --local`)
  and a guide.
integrated_items:
  - "configs/scripts/agent-patrol.py: `/status fleet`, the state of every session from transcripts, processes, Git and the forge; no self-report, no screen"
  - "configs/scripts/task_ledger.py and `tasks.py bind --local`: hand-out and claim in one step, claims that end with a Claude Code session and by a lease elsewhere, limits per stage, and a wait that costs the agent no turns"
  - "docs/reference/leading-many-sessions.md: the guide for whoever leads"
  - "configs/skills/review-pr: later rounds read the difference, and the third Needs changes asks for another approach"
reference_items:
  - "A merge queue: not adopted, the policy of one gate per head and a post-merge main run stays (configs/CLAUDE.md, 'Merge, then test')"
  - "A planner of planners (Cursor): not needed below the number of sessions one queue can serve"
---

# Leading many agent sessions at once

← Back to [Research Index](README.md)

## Verdict

**More sessions helped until the first stage after them was full. From then on
they made stock.** What shortens the way from "done" to "in use" is, in this order:
small changes that land by themselves, a limit on unfinished work, and a program
that sees a stopped session within minutes. Better instructions to the sessions
came last.

## What we measured

One fleet, 30 hours in December 2026: 96 Claude Code sessions, 526 session hours,
one leading session, one machine, several repositories. At any one time a median
of 19 of them were open, 48 at most. States were derived from
transcripts; Codex sessions are not in the shares. A second reader recomputed
eight of the numbers from the raw sources and corrected five of them.

| State of a session | Share of 526 h |
|---|---|
| at work | 36.8% |
| its turn is over, a job of its own still runs | 23.6% |
| inside a turn, waiting for a job of its own | 15.1% |
| **waits until somebody writes** | **13.6%** |
| the line to the model fails and is tried again | 6.1% |
| stopped by a usage limit | 4.8% |

- **Waiting for somebody is short or very long.** The median of 248 waits was 4.2
  minutes. 42 of them lasted over 30 minutes and hold 53 hours together. In 35
  (46 hours) the session had delivered or asked and nobody had answered yet; in 3
  (3.4 hours) the line had broken its answer and nobody had noticed; in 4 (3.4
  hours) it had reached a usage limit. Ten more windows that a person or the
  leader worked in are not in these numbers; there, broken answers stood for
  another 14 hours.
- **The size of a batch decided the time to land.** While finished changes landed
  in small groups the median from done to the main branch was 2.0 hours (well
  over a hundred changes). The next two, large batches took a median of 11.3 hours
  (several dozen changes): about half before their pull request was open, half in checks that
  were repeated for all of them. In another repository with lighter checks, where
  sessions land their own changes, a pull request was open for a median of 0.25
  hours (over a hundred of them).
- **A claim in a text file does not hold.** 104 of 121 session logs carried the
  agreed claim line, and there were still 17 overlaps; 13 of those came from a
  board that was out of date or from two claims within minutes.
- **A rule nobody checks is not followed.** "Write IDLE when your list is empty"
  appeared in 14 of the same 121 logs.
- **Half of all readings ask for changes** (200 of 393 verdicts). The second
  reader earns its cost; the number of rounds is what to bring down.
- **The leader stopped too**, out of memory, and its sessions went on without one.
  It was noticed after half an hour, by chance.
- **How long is silence normal?** Of 4,714 stretches in which one of 106 sessions
  had work running and wrote nothing, 1.72% lasted 30 minutes or more, 0.53% an
  hour, 0.13% (6) two hours. A limit of 5 minutes would have cried wolf all day.
  So the queue asks whether the holder's process is alive, and uses a lease of 120
  minutes only where it cannot ask.

These are the numbers of one fleet. They say where its time went, not what a
change will save elsewhere.

## What others publish

Pages were opened on 2026-12-24. **Published** means a measurement or the
documentation of a product; **claim** means the authors say so without data. The
last column is our inference.

| Source | What it says | Kind | What we take from it |
|---|---|---|---|
| [Anthropic, Scaling agents](https://www.anthropic.com/institute/scaling-agents) | 14 internal tests: a team scaling factor of 0.38 to 0.91, by task. By the page's formula twice the agents then work 1.3 to 1.9 times as fast | published | the shared resource sets the speed |
| same | a team invented its own paperwork: 61,435 permission requests in a day and 11 more agents to handle them | published, one incident | take rules away as well |
| same | the median employee of its research team peaked at about 10 agents at once, the top tenth at 50 or more | published | our 19 at once, 48 at the peak, lie between the two: a load for one leader, not a record |
| [Anthropic, code review](https://claude.dev/blog/solving-code-review-at-anthropic/) | mean reviews to pass fell from 2.08 to 1.32 after several changes together, among them a cap of three rounds, after which the author is asked to reconsider | published; the share of each change is not | the rounds rule in `/review-pr` |
| [Anthropic, source control](https://www.anthropic.com/engineering/redesigning-source-control) | no merge queue in its monorepo, tests after the merge; its Claude Code team does describe one (page above) | claim | both land without a person in between |
| [Anthropic, C compiler](https://www.anthropic.com/engineering/building-c-compiler) | 16 agents, no orchestrator, a claim is a file that Git accepts once; one giant task put all 16 on the same fault | published | a claim must be atomic; cut the task first |
| [Cursor, Self-driving codebases](https://cursor.com/blog/self-driving-codebases) | a central integrator became the bottleneck and was removed; 20 equal agents over one shared file with locks delivered like 1 to 3; notes are rewritten, not appended | claim | nobody opens or merges for all; hand out, do not let sessions negotiate |
| [OpenAI, Symphony specification](https://raw.githubusercontent.com/openai/symphony/main/SPEC.md) | one program hands out work, looks every 30 s, has a limit per state; 5 minutes without an event is a stall; no run may wait for a person without end | published (a draft) | `next`, `limits` |
| [Gas Town, patrol](https://raw.githubusercontent.com/gastownhall/gastown/main/docs/design/polecat-lifecycle-patrol.md), [escalation](https://raw.githubusercontent.com/gastownhall/gastown/main/docs/design/escalation.md) | the state is worked out again on every round from records, Git and tmux; a question nobody confirms within 4 hours comes back one level higher | published (design papers) | the patrol trusts no self-report |
| [Google, Borg](https://static.googleusercontent.com/media/research.google.com/en//pubs/archive/43438.pdf), section 3.3 | a machine that misses several polls is marked down and its tasks move; when it is back, its copies are killed | published | the old holder's submission is refused |
| [Amazon SQS](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-visibility-timeout.html), [Sidekiq](https://github.com/sidekiq/sidekiq/wiki/Reliability) | a message taken is hidden for a time and then offered again; a job whose process lost its heartbeat is recovered | published | claims that end |
| [DORA, limits on work in process](https://dora.dev/capabilities/wip-limits/), [change approval](https://dora.dev/capabilities/streamlining-change-approval/) | a limit per stage; approval from outside the team slows delivery, and no evidence was found that it lowers failures | published | limits; sessions land their own changes |

**Not found published**, after looking for it: how the internal schedulers of the
large laboratories hand out work; how many sessions one leader can hold, measured;
waiting time per stage for a fleet of agents; the share of tokens spent on
coordination; how often a stall detector is wrong.

## What Clade built

| Loss | Answer |
|---|---|
| stopped sessions nobody saw | `/status fleet`: open dialogs, broken answers, usage limits, sessions that ended at work, each with the time since |
| two sessions on one task, tasks of dead sessions | `next` hands out and claims in one locked step; a claim ends with its Claude Code session, elsewhere when its lease runs out |
| free sessions waiting for a word | `next --wait`: in Claude Code in the background, where its end wakes the session; elsewhere in the foreground with a short limit |
| stock in front of a full stage | `limits` per stage; `next` names the full one |
| reading in circles | the rounds rule in `/review-pr` |
| the leader as the queue | the guide: sessions land their own changes |

Left out on purpose: another skill beside `/tasks` and `/status`, and any
automatic action on a session. The patrol shows; it does not press a key.

A service and a page were left out at first too. On 2026-12-31 one was added,
[`board/`](../../board/README.md), for the one thing the terminal did badly: a
question for the person who leads was lost between many windows. It holds
questions, answers and notes, and shows what the patrol reads. It starts by hand
and presses no key in a session either.

## What would change this

- The local queue has been tested with real processes, not yet run by a large
  fleet. Its events (`history`) give the waiting time per stage; compare that with
  the numbers above before calling it an improvement.
- If sessions are regularly shown SILENT and were only thinking, the 15 minutes
  are wrong.
