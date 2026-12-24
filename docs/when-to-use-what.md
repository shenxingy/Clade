**English**（中文版尚未提供 — [README 中文版](../README.zh-CN.md)）

[Back to README](../README.md)

# When to Use What

Detailed guidance for choosing the right Clade skill for your situation.

## Table of Contents

1. [Direct Prompts](#direct-prompts)
2. [Research & Planning](#research--planning)
3. [Task Execution](#task-execution)
4. [Code Quality](#code-quality)
5. [Session Management](#session-management)
6. [System Maintenance](#system-maintenance)

---

## Direct Prompts

For most day-to-day work — bug fixes, small features, refactoring, codebase questions. Claude auto-detects complexity and enters plan mode when needed.

**Tip:** Be specific. "Add retry with exponential backoff to the API client" > "improve the API client".

## Research & Planning

### `/research TOPIC`
**When:** Before starting a complex feature or choosing a library.
- Searches the web, synthesizes findings, saves to `docs/research/<topic>.md`
- Useful for competitive analysis, API evaluation, architecture decisions
- Run before `/orchestrate` so the plan is grounded in real data

### `/model-research`
**When:** New Claude models drop, or periodically.
- Searches for latest benchmarks, pricing, and capability changes
- `--apply` updates the model guide, session context, and batch-tasks configs automatically

### `/next`
**When:** Wondering what to work on next.
- **Fast mode (default):** reads docs + git state, gives a one-shot top-pick + runner-up in ≤15 lines, no questions asked. Right for casual "下一步做什么" / "what's next?" queries.
- **Deep mode (`/next deep`):** multi-round interview from different angles — surfaces the best move when priorities are genuinely unclear and you want to think it through.
- Default to fast; escalate to deep only if the fast pick doesn't feel right.

### `/orchestrate`
**When:** Using the Orchestrator Web UI to plan large work.
- Asks clarifying questions, decomposes goal into tasks, writes `proposed-tasks.md`
- Workers pick up tasks from there; run inside the Web UI for best experience
- Better than `/batch-tasks` when the scope isn't fully defined yet

### `/map`
**When:** Onboarding to an unfamiliar codebase, or before dispatching agents.
- Generates a module dependency graph with a Mermaid diagram, plus key
  components and data flow. It reads the tree, not git history — there is no
  ownership output; `/landscape` is the skill that answers who owns what.
  For one report page of any other kind — a finding, a status, an RCA, a
  handoff — use `/artifact`: it carries the section spine, the figure and
  colour rules and the lint; `/landscape` is that skill's architecture spine
  at whole-system scale, and `/internal-deploy` only publishes what either
  produced
- Saved as `ARCHITECTURE.md` — not `.claude/AGENTS.md`, which the orchestrator
  writes through a different flow
- Run once at project start, re-run after major refactors

## Task Execution

### `/batch-tasks`
**When:** You have a structured TODO list.
- Multi-step implementations broken into discrete tasks
- Use `--parallel` when tasks don't share files
- Well-defined TODO.md entries get high scout scores; vague tasks may be skipped

### `/loop GOAL_FILE`
**When:** You want Claude to keep iterating until a goal is met.
- Supervisor plans tasks each iteration, workers execute in parallel via git worktrees
- Runs unattended — leave it overnight, check results in the morning
- Write a clear goal file first; vague goals produce endless loops
- `--holdout DIR` adds acceptance scenarios kept outside the repository, where a
  worker's commit cannot rewrite them; no prompt names them (see the loop skill)

### `快跑` (`/fast-run`)
**When:** The goal splits into pieces that touch different files, and you want them all built at once and merged without watching.
- The session cuts the goal into tasks, each with the files it owns and a verify command, and starts the [fast-run dispatcher](reference/fast-run.md)
- The dispatcher runs Claude Code, Codex and Kimi workers at once, each in its own worktree; it checks every attempt itself and lands each task as its own pull request
- It keeps going after the chat ends; only a task that needs a person stops, and only its dependents wait

### `/linear ABC-123`
**When:** The work is a Linear issue.
- Reads the issue through Linear's MCP server (Claude Code, Codex and Kimi Code each have a one-line setup)
- Runs it as one delivery on an `abc-123-…` branch; the PR body opens `Fixes ABC-123`, so Linear's GitHub integration moves the issue
- Drafts the report comment and posts it only after you say yes; it never changes the issue on its own

### `/worktree`
**When:** Running parallel Claude Code sessions on the same repo.
- Creates an isolated git worktree with its own branch so sessions don't conflict
- Useful for working on two features simultaneously, or running a loop while also coding

### `/start`
**When:** Beginning an autonomous session.
- Default (no args): morning briefing — safe, read-only
- `--run`: full autonomous session — orchestrate → loop → verify → repeat
- `--goal goal.md`: targeted mode — skip orchestrate, use a goal file directly
- `--patrol`: scan all your projects without making changes
- `--research`: auto-generate research topics from TODO/GOALS/BRAINSTORM
- Budget (`--budget 10`), time (`--hours 8`), and iteration (`--max-iter 5`) limits for safety
- Resume with `--resume`; stop gracefully with `--stop`

## Code Quality

### `/review`
**When:** Before releases, after a long sprint, or onboarding to a codebase.
- **Coverage-driven, not free-form**: walks every checkpoint in `VERIFY.md`, testing
  each scenario end-to-end and fixing failures in-session
- Converges only when every checkpoint is ✅ (pass) or ⚠ (known limitation) — no
  ⬜ (untested) or ❌ (fail) may remain
- Emits `REVIEW_RESULT` / `REMAINING` / `COVERAGE` so a loop can act on the outcome
- **NOT** the Claude Code built-in `/review`, which reviews a single PR diff. For a
  PR, use `/review-pr` or the built-in.

### `/review-pr NUMBER`
**When:** Before merging a pull request.
- Reads the PR diff and posts a structured review comment (Critical / Warning / Suggestion)
- Faster than a full `/review` when you just need eyes on a specific change

### `/merge-pr NUMBER`
**When:** Ready to merge.
- Locks the reviewed head, chooses merge/rebase/squash from live topology,
  commit semantics, and repository policy, then verifies cleanup
- Run after `/review-pr` gives the green light

### `/incident DESCRIPTION`
**When:** Something is broken in production.
- Diagnoses the issue, proposes a root cause, drafts a postmortem
- Adds follow-up tasks to TODO.md automatically
- Structured response is faster than free-form debugging under pressure

### `/investigate`
**When:** You hit a bug and need to find the root cause before fixing.
- Iron Rule: no fix without a confirmed hypothesis
- Uses scope lock and 3-strike escalation to prevent rabbit holes

### `/cso`
**When:** You need a security audit.
- Systematic OWASP + STRIDE review
- Covers attack surface, secrets archaeology, dependency supply chain, OWASP Top 10

## Session Management

### `/handoff`
**When:** Context is getting full (~80%) or before stopping work.
- Saves everything: what was done, what's pending, git state, exact next steps, gotchas
- Records each hypothesis with its evidence, status (current / UNCONFIRMED / ruled-out) and what would drop it, plus stop conditions and scope
- Enables the next session (or a fresh overnight agent) to resume without human re-briefing

### `/pickup`
**When:** Starting a new session.
- Reads the latest handoff file and presents a concise briefing
- Verifies git state matches the handoff
- Re-checks the handoff's current hypothesis against the repo, then starts the first Next Step without asking — or re-plans when the check contradicts it

### `/poke`
**When:** You hit `esc` during a long generation and want to confirm Claude isn't stuck.
- Prints a 3-line heartbeat: state (progressing/waiting/stuck/done), what it was doing, what's next
- Auto-continues if `progressing`; surfaces the block if `stuck` — never replans on its own
- Triggered by phrases like "卡住了吗" / "still working" / "are you stuck"

### `/status`
**When:** You started a background task / loop / agent earlier and want to check on it mid-session.
- Compact dashboard: in-conversation background handles, git state, orchestrator workers, recent PRs
- Different from `/brief` (overnight summary) and `/pickup` (resume from handoff) — `/status` is the "right now" view
- `/status fleet` when you lead several sessions at once: which one waits for you, was cut off or ended at work, which is free, and which only waits for its own job. It reads session lists and transcripts, calls no model, and takes seconds: `python3 ~/.claude/scripts/agent-patrol.py`
- Triggered by "现在啥情况了" / "what's going on" / "session dashboard"

### `/go`
**When:** Claude offered enumerated options (A/B/C, 1/2/3) with a recommendation, and you want to accept the recommendation without re-reading every option.
- Scans the most recent assistant message for a recommendation marker, then executes immediately
- One-line confirmation, then act — saves you from typing "按推荐的来" each time
- Still confirms once for destructive actions (file delete, `git reset --hard`, force-push, migrations)

### `/commit`
**When:** Ready to commit.
- Analyzes all uncommitted changes, splits into logical commits by module
- Does **not** push by default. Publication requires `--publish`, or a recorded
  task-request / repository-policy authority — see `configs/skills/commit/prompt.md` §6.
  `--candidate` binds verification to the final SHA; `--dry-run` previews.
  (`--no-push` never existed; `docs/how-it-works.md:82` had this right all along.)

### `/sync`
**When:** End of every coding session.
- Checks off completed TODO items, captures lessons in PROGRESS.md
- Run `/commit` after to commit everything split by module
- This builds institutional memory — skip it and you'll repeat past mistakes

### `/brief`
**When:** First thing in the morning after an overnight run.
- Shows commits from last 18h, queue status, recent lessons
- Lists next 3 open TODO items with one improvement suggestion

## System Maintenance

### `/audit`
**When:** Periodically, or when Claude ignores a rule.
- Finds rules in `corrections/rules.md` that should be promoted to CLAUDE.md or hooks
- Removes redundant or contradictory entries

### `/document-release`
**When:** After shipping a release.
- Updates README, CHANGELOG, CLAUDE.md, ARCHITECTURE, TODOs
- Ensures docs never drift from code

### `/pipeline`
**When:** Checking background pipeline health.
- Shows HEALTHY / DEGRADED / DEAD per project
- `watch` mode alerts on status changes via Telegram

### `slt`
**When:** Controlling the statusline display.
- `slt` cycles through modes: symbol → percent → number → bar → off
- `slt theme` lists themes; `slt theme <name>` sets one
- `slt eta off` hides the task-time segment (`20m workflow`); `slt eta on` shows it

## Content families

Moved out of the README on 2026-08-29 — it is a landing page, not a
reference manual (`configs/CLAUDE.md`).

## Blog & Content (30 skills)

| Skill | What it does |
|-------|-------------|
| `/blog` | Full lifecycle — brief → outline → write → SEO check |
| `/blog-write` | Write SERP-informed articles from scratch |
| `/blog-rewrite` | Optimize existing posts for quality and SEO |
| `/blog-audit` | Full-site health scan (thin content, meta, cannibalization) |
| + 26 more | analyze · audio · brand · brief · calendar · cannibalization · chart · cluster · discourse · factcheck · flow · geo · google · image · locale-audit · localize · multilingual · notebooklm · outline · persona · repurpose · schema · seo-check · strategy · taxonomy · translate |

## SEO (25 skills)

| Skill | What it does |
|-------|-------------|
| `/seo` | Full SEO audit suite |
| `/seo-technical` | Crawlability, indexability, Core Web Vitals |
| `/seo-page` | Deep single-page analysis |
| `/seo-content` | E-E-A-T and content quality scoring |
| + 21 more | audit · backlinks · cluster · competitor-pages · content-brief · dataforseo · drift · ecommerce · flow · geo · google · hreflang · image-gen · images · local · maps · plan · programmatic · schema · sitemap · sxo |

## Paid Ads (23 skills)

| Skill | What it does |
|-------|-------------|
| `/ads` | Multi-platform ads audit suite |
| `/ads-google` | Google Ads — Quality Score, PMax, bidding |
| `/ads-meta` | Meta Ads — Pixel/CAPI, creative fatigue, Advantage+ |
| `/ads-create` | Create new ad campaigns from brief |
| + 19 more | amazon · apple · attribution · audit · budget · competitor · creative · dna · generate · landing · linkedin · math · microsoft · photoshoot · plan · server-side-tracking · test · tiktok · youtube |

## Email (6 skills)

| Skill | What it does |
|-------|-------------|
| `/email-write` | Compose high-converting emails (PAS, AIDA, BAB frameworks) |
| `/email-audit` | Deliverability audit — SPF, DKIM, DMARC, blacklists, health score |
| `/email-sequence` | Design automation sequences (welcome, nurture, re-engagement) |
| + 3 more | check · plan · review |
