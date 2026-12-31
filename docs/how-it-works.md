**English**（中文版尚未提供 — [README 中文版](../README.zh-CN.md)）

← Back to [README](../README.md)

# How It Works

## Table of Contents

1. [Hooks (automatic behaviors)](#hooks-automatic-behaviors)
2. [Agents (specialized sub-agents)](#agents-specialized-sub-agents)
3. [Skills (slash commands)](#skills-slash-commands)
4. [Correction Learning Loop](#correction-learning-loop)
5. [Status Line](#status-line)
6. [Scripts (task runners)](#scripts-task-runners)
7. [Automatic Model Selection](#automatic-model-selection)

---

## Hooks (automatic behaviors)

| Hook | Trigger | What it does |
|------|---------|-------------|
| `session-context.sh` | SessionStart | Injects git state, the repository's current-work file (`docs/NOW.md`, see below), the next backlog item labelled as backlog, a recent handoff framed as a snapshot, model guidance, correction rules and the owner's decisions of record whose scope matches the directory (`~/.claude/decisions-of-record.md`, at most 600 bytes). A checkout it cannot pull up to its upstream is named `⚠ STALE CHECKOUT`, with HEAD's date and the commit count |
| `pre-tool-guardian.sh` | PreToolUse (Bash) | Blocks dangerous commands (force-push, rm -rf, migrations outside dev mode). Inside a subagent, warns — never blocks — when a foreground wait (`until … sleep`, `sleep 600`, `tail -f`, …) can outlive the subagent prompt cache (5 minutes by default), and on any call when the command holds a shell trap with a silent wrong result (`lib/bash-tool-traps.sh`: a self-matching `pgrep -f`, a `while read` loop whose body eats its input, and under zsh an unbraced `$name:r` modifier, an unsplit `$VAR`, a variable named `path`). Fails closed: wired with `"onFailure": "block"`, so on Claude Code 2.1.295+ a guardian that crashes or times out (15 s) refuses the call instead of letting it run unchecked |
| `linter-config-guard.sh` | PreToolUse (Edit/Write) | Guards linter config files from accidental overwrite |
| `workflow-preflight.sh` | PreToolUse (Workflow) | Runs `check-workflow-script.py --hook` on the launch. **Denies** args that carry a placeholder sentinel instead of data (`"__FILL__"`, `{"__see": …}`, `"(see packet file)"`, a lone `...`): 10 of 324 launches on one host did and one ran to "completed" on it; replayed over all 370 launches in that host's transcripts (2026-09-22 → 10-23), it denies 9 of those 10 plus one later placeholder launch, and no real data. **Warns** (the launch proceeds) when a stringified prior result is `.slice()`d into a prompt with no `log()` naming the cut, when `args` is a JSON-encoded string, and when the profile's usage cache is under 10 minutes old and reads 7-day ≥ 90% or 5-hour ≥ 85% — refreshing that cache first with `claude-usage-watch.py --refresh-only`, because the status line rarely writes it. Reads inline `script`, `scriptPath` and saved `name` launches. Fails open on every error |
| `wf-reader-guard.sh` | PreToolUse (Bash), **wf-reader only** | Makes the `wf-reader` agent's Bash read-only by control: wired in that agent's frontmatter (never in `settings-hooks.json`), it denies every call that is not on a read allowlist — `cat`/`head`/`tail`/`grep`/`ls`/…, `sed -n` print scripts, `find`/`rg`/`sort`/`uniq`/`file` without their write or exec options, read-only `git`, output only to `/dev/null` — and every `$(…)`, interpreter and redirect to a file. Run as `bash … \|\| exit 2`, so a missing script blocks instead of letting the call through. Not enforced where hooks are off — `disableAllHooks` in any settings file (a repository's included), a managed `allowManagedHooksOnly`, or a managed `strictPluginOnlyCustomization` covering hooks — and the agent still loads there |
| `ask-while-live.sh` | PreToolUse (AskUserQuestion) | Refuses AskUserQuestion while a background task this session launched is still running (Workflow, background Bash, async Agent, Monitor), and tells Claude to ask in plain text and end its turn. The question parks the session until you answer, so the task's completion notice cannot wake it: 4 of 26 questions in 59 Workflow sessions were open when a run finished, and 7 completions sat unread for 36.5 h. Reads the transcript (launches from each tool's structured result; ends from `<task-notification>`, TaskStop, TaskOutput, a Monitor's expiry); a task launched before the live process started is treated as gone. Main thread only (`agent_id` → silent) |
| `wait-guard.sh` | PreToolUse (foreground Bash) | Suggests a completion notice, Monitor or the CI workflow on repeated status reads within 15 minutes and on polling loops. Warnings only. Skips subagents and background calls. |
| `monitor-preflight.sh` | PreToolUse (Monitor, background Bash) | **Warns, never denies**, before a watcher that could fail without anyone seeing it: a Monitor call, or a background Bash call with a loop and a `sleep` (a foreground Bash call exits at a string match, spawning nothing). It flags a loop with no unconditional state line before it or at the top of its body, errors swallowed into a default (`2>/dev/null`, `|| true`, `|| echo 0`, `|| echo '[]'`), an inline `python -c` / `python - <<` probe, grep over prose where gh/kubectl/systemctl/curl or a JSON file has a structured field, and `pgrep -f` or `ps | grep` matching the watcher's own command line. Any finding adds one line: run the probe once in the foreground first, and prove an alert reaches a human. Each kind is explained in full once per session, then named in one line. Exists because watchers and alarms that never fired, or fired into a file nobody read, kept being found by the owner asking |
| `revert-detector.sh` | PreToolUse (Bash), async | Records a git revert/reset against the session's edit shadow for correction pairing. Main thread only: a subagent's (`agent_id`) or dispatched worker's revert writes nothing. **Silent by design** — async hooks have no channel back into the turn, and the gate is that only an explicit "that's wrong" escalates to context |
| `permission-request.sh` | PermissionRequest | Handles elevated permission requests |
| `post-edit-check.sh` | PostToolUse (Edit/Write) | Per-file type check (tsc / pyright / mypy / cargo check / go vet / …) plus an uncommitted-file nudge; wakes Claude via asyncRewake **only on failure** (exit 2 + stderr) |
| `post-tool-use-lint.sh` | PostToolUse (Edit/Write) | Runs project verify_cmd; exits 2 on failure so Claude fixes it immediately |
| `post-tool-use-failure.sh` | PostToolUseFailure | Injects a recovery hint chosen by the failed call's own `error` (a Read over the token limit is told to read in parts, not that the file is missing; an error it does not recognise gets none), at most once per identical hint per thread (session + subagent) |
| `rule-injector.sh` | PostToolUse (Edit/Write **and Bash**) | Injects path-scoped rules from `.claude/rules/`, nested `<dir>/.claude/rules/` (globs relative to `<dir>`) and `~/.claude/rules/` when the edited file — or an existing file named in a Bash command (`cat`, `sed -i`, a heredoc write) — matches their `paths:` frontmatter (once per session per rule, and once per subagent via `agent_id`) |
| `edit-shadow-detector.sh` | PostToolUse (Edit/Write, Bash) + PreToolUse (Bash) + PostToolUseFailure (Bash) | Logs every file Claude writes to a session-keyed shadow, for correction pairing; async, data-only, no output. For a Bash command it snapshots the repository's dirty state (git status plus blob ids) before the command, sync, and records the paths that changed after it, whether the command exited zero (PostToolUse) or not (PostToolUseFailure); a command that changed more than 20 paths records none, and a main checkout with linked worktrees is skipped, because other sessions write there too (a linked worktree is recorded; an entry of a deleted worktree counts until `git worktree prune`). Claude Code only: the Codex and Kimi ports still hear Edit/Write alone |
| `worker-checkpoint.sh` | PostToolUse (Edit/Write **and Bash**) | One shadow-repo commit per agent write, so a failed attempt can say *when* it went wrong. Armed by `run-tasks-parallel.sh` on the terminal path and by orchestrator workers; inert unless `CLADE_WORKER_SHADOW_DIR` is set. It borrows the project's git objects, so it stores only what the worker added, and both launchers (`run-tasks-parallel.sh`, `fast-run`) remove it once the task is merged. It watches Bash too, because an agent that abandons the edit tool for a `python - <<EOF` heredoc is exactly the case a checkpointer exists for |
| `failure-detector.sh` | PostToolUse (Bash) | Tracks consecutive Bash failures; injects debugging pressure |
| `memory-sync.sh` | PostToolUse (Write/Edit) | Syncs memory files to NFS/GitHub when written |
| `correction-detector.sh` | UserPromptSubmit | Detects correction patterns; saves rules to corrections/rules.md. A phrase that closes a question (不要再提, 别再问, "don't mention", "I already told you") also appends an unreviewed line to `~/.claude/decisions-of-record.md`, scoped to the project |
| `prompt-tracker.sh` | UserPromptSubmit, **sync** | Fingerprints long prompts and, once per pattern, injects a note through `hookSpecificOutput.additionalContext` when the same standing brief is being typed again. Stores fingerprints only, never prompt text |
| `pre-compact.sh` | PreCompact | Saves a repository snapshot and a separate private user reminder for main-thread compaction. `post-compact-reinject.sh` re-injects it as orientation, and as a task to resume only when `.claude/current-task.md` recorded one |
| `stop-check.sh` | Stop | Blocks stop on uncommitted changes this session produced, or on `## Blocker` headings this session added to blockers.md (against the snapshot `session-baseline.sh` takes) |
| `verify-task-completed.sh` | TaskCompleted | Runs quality gate after task completion |
| `notify-telegram.sh` | Notification | Forwards Claude notifications to Telegram |
| `session-end-cleanup.sh` | SessionEnd | Removes <runtime>/claude-edit-shadows/session-<session_id>.jsonl when session terminates, and under Kimi that session's `--once-per-session` sentinels (<runtime>/kimi-session-context/<session_id>.<hook>.once) |

Only `stop-completeness-check` uses a model call. It checks whether the assistant stopped partway through work it could finish. Waiting on a necessary user decision is a valid stop. The compaction hooks use local scripts.

**`post-tool-use-lint.sh`** runs your project's `verify_cmd` after every file edit. On failure it writes `.claude/lint-feedback.md` and exits with code 2 — Claude sees the error output and fixes it in the next turn. Configure via `.claude/orchestrator.json`:

```json
{
  "verify_cmd": "python3 -m py_compile src/main.py"
}
```

Common values: `"tsc --noEmit"` (TypeScript), `"python3 -m py_compile <file>"` (Python), `"cargo check"` (Rust), `"go build ./..."` (Go). Leave unset to disable.

**`post-edit-check.sh`** type-checks the edited file in the background while Claude keeps working, and wakes Claude on the next turn via `asyncRewake` **only when the check fails** (exit 2, findings on stderr); a clean check exits 0 silently. It does not run `verify_cmd` and it does not run a test suite — type-checking a large codebase is the expensive thing it exists to move off the critical path. The project-level test gate is `verify-task-completed.sh`.

## Agents (specialized sub-agents)

| Agent | Model | Use case |
|-------|-------|----------|
| `code-reviewer` | Sonnet | Code review with persistent memory |
| `paper-reviewer` | Opus | Academic paper review — structured critique for LaTeX papers before submission, plus an integrity audit (score provenance, evaluation integrity, reference existence, method–code alignment, gain attribution) and a rebuttal plan |
| `debug-specialist` | Sonnet | Root cause analysis — traces execution paths, reads call chains, forms testable hypotheses. Spawned by `/investigate` |
| `security-auditor` | Sonnet | Deep security analysis of a file/module — OWASP Top 10, injection vectors, auth flaws. Spawned by `/cso` |
| `verify-app` | Sonnet | Runtime verification — adapts to project type (web, Rust, Go, Swift, Gradle, LaTeX) |
| `type-checker` | Haiku | Fast type/compilation check — auto-detects language (TS, Python, Rust, Go, Swift, Kotlin, LaTeX) |
| `test-runner` | Haiku | Test execution — auto-detects framework (pytest, jest, cargo test, go test, swift test, gradle, make) |
| `wf-reader` | Inherit | Lean agent type for Workflow readers: an explicit tool list without `Skill` (so no skill listing) and `omitClaudeMd: true` (so no CLAUDE.md). Read-only by control: a frontmatter PreToolUse hook runs `wf-reader-guard.sh` on every Bash call and denies all but a read allowlist (the plugin copy, `clade:wf-reader`, ignores frontmatter hooks and is read-only by instruction only; so is every copy wherever hooks are off — `disableAllHooks`, a managed `allowManagedHooksOnly` or `strictPluginOnlyCustomization` — though the agent still loads). Not adopted: no workflow uses it until the TODO.md adoption checks pass, the last a live smoke test that shows a write denied |

Claude auto-selects agents. Haiku agents are fast and cheap for mechanical checks; Sonnet agents reason deeper for reviews. `wf-reader` is the exception: its description keeps it out of auto-selection, and it is meant to be spawned only by a workflow `agent()` that names it as `agentType`.

## Skills (slash commands)

**`/handoff`** saves the entire session state to `.claude/handoff-{timestamp}.md`: what was accomplished, git state, blockers, the hypotheses the work rests on (with evidence, status and what would drop each, ruled-out ones included), stop conditions and scope, ordered next steps, and gotchas. Run this when context is ~80% full, before stopping work, or before handing off to a parallel agent. For 24 hours, `session-context.sh` shows it to the next session as a snapshot. Its header counts the commits that landed after it was written. `/pickup` restores it when the new request continues that work.

**`/pickup`** reads the latest handoff, verifies git state, and re-checks the handoff's current hypothesis against the repository before acting. Next Steps are proposals: if the check holds it starts the first one without asking; if the check contradicts the hypothesis it re-plans. Zero briefing required for the new session or agent. It also checks every PR and branch the handoff names, because a handoff can call a PR open after it has merged.

**Compaction reminders.** Claude Code can restore up to three recent user
messages (500 characters each) from the same session and working directory.
Only typed user text from a local main-thread transcript qualifies. The
redactor runs before storage. Quotes stay under
`~/.local/share/clade/private/compaction/` and never enter the project
snapshot. The hook checks private-session and private-project markers on
both save and restore. Reminders expire after two hours and the next save
cleans expired files. Redaction is pattern-based, so mark sensitive sessions
private before working with them.

**Current work (`docs/NOW.md`)** is a convention, not a skill. A repository can keep a short pointer file at `docs/NOW.md` or `NOW.md` at its root (template: `~/.claude/templates/NOW.md`): one line per workstream in flight, the decisions the work waits on, and the holds in force. Each session edits only its own workstream's line, in its own branch, because git merges two edited rows only when an unchanged row lies between them (measured with `git merge-file`): edits to adjacent rows, or two rows added at the end, conflict, and `merge=union` would merge them by keeping both versions of an edited row, with no conflict to say so. `session-context.sh` injects it ahead of the backlog line, dated by its last commit, and `pre-compact.sh` carries it through a compaction. The compact snapshot used to list the first ten open TODO items, which in a long TODO.md were the ten oldest. About 2,000 bytes are injected (`CLADE_NOW_BUDGET_BYTES`). When the file has not changed for 14 days (`CLADE_NOW_STALE_DAYS`), a note asks the session to confirm it with the user. Codex sessions get the same file from the plugin's session hook. A repository without the file sees no change.

**`/batch-tasks`** reads TODO.md, researches the codebase, generates detailed plans for each task, scores them on readiness (scout scoring), assigns the optimal model per task (haiku for mechanical, sonnet for standard, opus for complex), then executes via `claude -p`. Supports serial and parallel (git worktree) execution.

**`/sync`** reviews recent git history, checks off completed TODO items, and appends a session summary to PROGRESS.md. Does not commit — run `/commit` after to commit everything.

**`/commit`** creates repository-adaptive checkpoint commits for coherent work. It discovers branch ownership and repository policy through the shared delivery workflow, verifies the affected slice, and commits explicit files. `--publish` authorizes publishing the owned branch after green checkpoints; an active delivery or repository policy can also supply that authority. `--candidate` binds complete verification to the exact final SHA; `--dry-run` reports the plan without changing state.

**`/orchestrate`** now includes:
- **Step 0**: reads `PROGRESS.md` (last 3000 chars) + `.claude/AGENTS.md` before planning — avoids past mistakes and respects existing file ownership
- **Enhanced task template**: every task gets `verify_cmd`, `own_files`, `forbidden_files`, acceptance checklist, Context Management (`/compact` at 75%), and Commit Rules blocks auto-filled
- **Step 3.5**: auto-generates `.claude/AGENTS.md` from task `own_files` after writing `proposed-tasks.md` — workers see who owns what before starting

**`/batch-tasks`** now:
- **Reads AGENTS.md** before planning: injects file ownership into each task description; flags overlapping file claims for review
- **Scout scoring**: tasks scoring 0–49 are skipped (a GitHub Issue is created in their place); tasks scoring 50–79 are flagged with a `# WARNING` comment and run with caution; 80–100 run normally

**`/model-research`** searches the web for latest Claude model announcements, benchmarks, and pricing. Compares against the current guide and shows what changed. With `--apply`, updates `docs/reference/models.md`, the session-context model guidance, and batch-tasks model assignment criteria.

**`/worktree`** creates or inspects an isolated Git workspace with explicit ownership and delivery routing (`"task prompt"` | `--list` | `--preserve` | `--clean <delivery-id>`). It resolves a destination **outside the repository root** — deliberately not `.claude/worktrees/`, which Claude Code 2.1.236 claims as its own managed pool and deletes along with a session (see `orchestrator/worker.py:236-239`). Use when running parallel sessions on the same repo.

**`/research`** runs a structured deep-dive on a topic — web search, synthesize findings, save to `docs/research/<topic>.md`. Useful before starting a complex feature.

**`/map`** generates a codebase map: module dependency graph and key components, saved as `ARCHITECTURE.md` with a Mermaid module diagram. It reads the tree only — no git history, and no ownership data. For who-owns-what, use `/landscape`; for any single report page (finding, status, RCA, handoff) use `/artifact`, whose `references/` hold the section spine, figure and diagram rules and whose `artifact-lint.py` checks a page before it is published. (`.claude/AGENTS.md` is written by the orchestrator's own flow, not by `/map`.)

**`/incident`** activates incident response mode: diagnose the issue, propose a root cause, draft a postmortem, and add follow-up tasks to TODO.md.

**`/review-pr`** reads a PR diff and posts a structured review comment with Critical/Warning/Suggestion sections.

**`/merge-pr`** locks the exact reviewed head and chooses history semantics:
merge commit for live child topology, rebase for one coherent commit, and an
explicit decision for ambiguous multi-commit history. Squash is reserved for
disposable checkpoint history or repositories where it is the only method.
Cleanup verifies the landed result before deleting the feature branch.

**`/minimax-usage`** checks your Minimax Coding Plan usage. Configure `MINIMAX_CODING_API_KEY` and `MINIMAX_GROUP_ID` environment variables first.

**`/kimi-usage`** shows the Kimi Code managed-plan windows — the rolling 5-hour
limit, the weekly limit where the plan has one, and the monthly limit with its
kimi/code split — against the same 95% target pace the Claude Code status line
and `/codex-usage` use. `install.sh` also wires Kimi's footer (`[status_line]`
in `~/.kimi-code/tui.toml`) to the same indicator:

```text
Clade main  ● +3% (29d) · 5h 0% (5h)
```

Left to right: project directory and branch, then the long window's pace
(`●` and `+3%` — used% minus 95% of the elapsed share of the month, or of the
week when the plan has one — with time to reset), then the rolling 5-hour
window's used% and its reset. Kimi's own second footer line (`context: …`)
stays. The default slots are the same three every Clade surface shows; Kimi's
own `[status_line] items` list in `tui.toml` (`mode`, `model`, `cwd`, `git`)
picks and orders them — `goal`, `tasks` and `tips` are not in the snapshot
Kimi hands a custom command, so they cannot be drawn.

The data comes from Kimi Code's own documented local API (`kimi web`,
`GET /api/v1/oauth/usage`): a running instance is reused, otherwise one is
started on a loopback port for the call and shut down. The footer renders from
a cache inside Kimi's 300 ms budget and refreshes at most every five minutes
while the session is active. Nothing reads or refreshes the OAuth credential in
`~/.kimi-code/credentials/`. `/kimi-usage style off` hands footer line 1 back
to Kimi's built-in slots; `/kimi-usage setup off` removes the wiring.

## Correction Learning Loop

The most distinctive feature. Here's how it works:

```
You correct Claude          correction-detector.sh        Claude saves rule
("don't use relative   ──>  detects correction pattern ──>  to corrections/
  imports")                  via keyword matching             rules.md

Next session starts         session-context.sh            Claude follows
                       ──>  loads rules.md into      ──>  the rule without
                            system context                 being told again
```

Over time, Claude's behavior aligns to your style automatically. The quality gate (`verify-task-completed.sh`) also adapts — domains where Claude makes more errors get stricter checks.

Correction COUNTS are tracked per domain in `~/.claude/correction-stats.json`
— integers, incremented once per explicit correction by `correction-detector.sh`:
```json
{
  "frontend": 18,    // Web UI
  "devops": 30,      // CI, containers, infra
  "backend": 12,     // Server / API
  "ml": 4,           // ML/AI training code
  "security": 4,
  "schema": 0, "ios": 0, "android": 0, "systems": 0, "academic": 0,
  "unknown": 554     // Unclassified — never a domain, excluded from the gate
}
```
`verify-task-completed.sh` goes strict for a domain with at least 3 corrections
and at least half the worst real domain's count. There is no error *rate* here:
nothing records the denominator, so the comparison is between domains. Reading
these integers as 0–1 fractions is what the gate used to do, and it meant a
domain latched into strict mode permanently after its first correction.

## Status Line

The status line shows `dir branch 20m workflow ● (4d)`: the project directory,
its branch (red, no `git:(…)` label), the [task time](#task-time) (dim), the
quota pace indicator, then any drop-in segments. It carries no labels or state
words: a time means the session is busy, no time means it waits on you.

**It fits the pane.** Claude Code indents the line two columns, keeps two free and
cuts the rest with `…`, and it sets `COLUMNS` to the pane's width; on a 29-column
tmux split the old line showed `faceswap-platform-100 gi…` and never the task.
Where the line is too wide, the least useful piece goes first: drop-in segments,
the quota's reset time, the branch cut to 12 characters, the job the task waits
on, the directory cut to 14, the branch, and the quota. The task's time is never
dropped. The test suite's fixture (tests/test-statusline-eta.sh) at the widths
of one tmux layout:

| `COLUMNS` | Line |
|---|---|
| 94 | `faceswap-platform-100 feat/statusline-compact 20m workflow +53% (5d) amsg ✓104` |
| 70 | `faceswap-platform-100 feat/statusline-compact 20m workflow +53%` |
| 46 | `faceswap-plat… feat/status… 20m +53%` |
| 29 | `faceswap-plat… 20m +53%` |
| 24 | `faceswap-plat… 20m` |

Widths are counted in characters, so this needs a UTF-8 locale; in another the
count runs high and a piece drops early, never late.

### Display Modes

Five modes — cycle with `slt`, or set directly:

| Mode | Example | When to use |
|------|---------|-------------|
| `symbol` (default) | `🐥 (4d)` | Glance at emoji + color |
| `percent` | `🐥 +4% (4d)` | Emoji + delta vs 95% target |
| `number` | `+4% (4d)` | Delta only, no emoji |
| `bar` | `▓▓▓▓▓░░░░░ -8% (3d)` | 10-block usage bar + delta |
| `off` | *(nothing)* | Hide completely |

```bash
slt              # cycle: symbol → percent → number → bar → off → symbol
slt bar          # set bar mode
slt percent      # set specific mode
slt symbol
slt off
```

Mode is saved to `~/.claude/.statusline-mode` and persists across sessions.

### Metric: Delta vs 95% Target

The indicator shows `delta = usage% − elapsed% × 0.95`:

- **0%** = exactly on pace for 95% weekly utilization (the "excellent" target)
- **positive** = ahead of target (`+8%` means you've used 8% more than the target pace)
- **negative** = behind target (`−12%` means you're lagging behind)

A positive delta is not automatically good. The same `+5` that earns the top
badge means a different overshoot at every point in the window — `95 + 500/elapsed%`
projected, so 145% three days into a month and 101% on the last day. Once the
projection passes **125%** (the quota runs out with a fifth of the window still
to go) both the symbol and the colour report it as a failure, not as the top grade.

This is linear: 1pt delta always represents the same amount of token usage, regardless of the day of the week. (Unlike a projected-end% metric, which would count the same tokens as more significant early in the week.)

### Color Gradient

Color is based on projected week-end utilization — a separate calculation from the delta, and since the overpace guard landed it decides the symbol as well. Muted palette — low saturation so the indicator doesn't compete with the prompt:

| Color | Projected utilization | Meaning |
|-------|-----------------------|---------|
| Red | > 125% (and ahead of target) | Overpacing — quota gone before the window ends |
| Soft green | 100–125% | Fully used, lands just past target |
| Sage green | ~95% | Excellent — right on target |
| Amber | ~50% | Moderate usage |
| Soft red | ~0% | Very low usage |

### Themes

Switch emoji themes with `slt theme`:

| Theme | Emojis | Stage logic |
|-------|--------|-------------|
| `circles` | ○ ◑ ● ◉ | fill level |
| `bird` | 🥚🐣🐥🦢 | ugly duckling → swan |
| `moon` | 🌑🌙🌛🌝 | new → full moon |
| `weather` | 🌩️🌧️🌤️🌈 | storm → rainbow |
| `mood` | 🫠😐😊🤩 | melting → ecstatic |
| `coffee` | 😴☕💪⚡ | tired → wired |
| `rocket` | 🌍🚀🛸⭐ | earth → star |
| `ocean` | 🫧🐠🐬🐋 | ripple → whale |
| `dragon` | 🥚🦎🐉👑 | egg → dragon king |

Each theme maps to four delta thresholds:

| Stage | Delta | Meaning |
|-------|-------|---------|
| level 0 | < −15%, or projected > 125% | Far behind target, **or** overpacing |
| level 1 | −15% to −5% | A bit behind |
| level 2 | −5% to +5% | On track |
| level 3 | > +5%, projected ≤ 125% | Ahead of target |

The scale is two-sided: level 0 is "wrong amount of quota for the time left",
and both under-use and a projected blowout are that.

```bash
slt theme           # list all themes (current marked with →)
slt theme rocket    # set theme + show stage breakdown
```

Theme is saved to `~/.claude/.statusline-theme` and persists across sessions.

### Time Remaining Format

| Remaining | Format | Example |
|-----------|--------|---------|
| > 48h | whole days | `6d`, `5d`, `3d` |
| 24h – 48h | one decimal place | `1.5d`, `1.2d` |
| 1h – 24h | hours | `18h`, `9h` |
| < 1h | minutes | `45m`, `12m` |

**How it works:** reads `seven_day.utilization` and `resets_at` and computes `delta = utilization% − elapsed% × 0.95`. The reading comes from the `rate_limits` Claude Code passes to the status line; when that is absent it calls `GET https://api.anthropic.com/api/oauth/usage` (same source as `/usage`) at most every 5 minutes and caches the whole response, five-hour window included — so the cache is refreshed only on that fallback path and can be far older than what the status line shows; check its `_at` before trusting it. Token and cache both live in the config dir Claude Code runs under — `$CLAUDE_CONFIG_DIR` when set to a non-empty path (a profile), `~/.claude` otherwise: its `.credentials.json` (on macOS, that dir's own Keychain item) and its `usage-watch-cache.json` — so a profile never shows the primary account's quota. The cache also records a truncated hash of the logged-in account (`oauthAccount` from that dir's `.claude.json`, `~/.claude.json` for the primary), and a re-login to another account inside one profile deletes it. No extra setup needed.

### Task Time

`configs/scripts/task-eta.py` says how long the task has run and what it waits
on. The examples are its self-test's, from a synthetic history:

| Line | When |
|------|------|
| `25m` | The task started 25 min ago and is busy |
| `10m workflow` | No turn is running; it waits on a Workflow (named before other jobs) |
| `12m monitor ≤8m left` | A Monitor's declared timeout bounds what is left |
| (nothing) | Idle: nothing running, so the session waits on you |

There is no `run`/`wait`/`idle` word, no job age and no remaining-time band
(owner, 2026-11-23: only what is needed). The job's kind shows only while no turn
runs; during a turn, the time alone says it is working.

**A task** runs from the latest human prompt (typed or queued) to now, and the
turns a background job's completion notice starts belong to it. **In flight**
means a Workflow, Agent, background Bash or Monitor launched during the last
three tasks, not seen to finish and under a day old; a Workflow launched before
your latest prompt still shows. A job finishes
at its completion notice, at a `TaskStop` (or `KillShell`) that names it, which
no notice follows, or at a Monitor's timeout; a launch whose call failed or was
refused never ran, so it is never in flight.

**No remaining-time range is printed.** The lookup behind it is the p25-p75 band
of the time that was left for past tasks (or jobs) that had run at least as
long, and `task-eta.py --stdin --json` still carries it. From 2026-11-20 the line
printed it only when the top of the band was at most 4x its bottom, and from
2026-11-23 not at all: the owner settled on not chasing time remaining (state a
budget in the conversation when a task has a hard limit). On the author's
history the band was almost never that narrow: on a
held-out week (2026-11-12..20, 221 tasks, 1,106 background jobs) tasks were 28x
wide at 1 min and 8x at 15 min, and single jobs 5-9x. Nothing narrowed it: not
the job's identity (its normalised command, subagent type or Workflow name), its
kind, the prompt's length or the task's phase. The reason is what happens after
a wait: the agent launches another round about half the time (54% in the fit
half, 67% in the test week), and nothing observable predicted which better than
about 60/40. The one hard number is a Monitor's timeout, which it cannot
outlive. Details: [the research note](research/2026-11-19-cc-eta-and-bottlenecks.md#2026-11-20-follow-up-what-would-narrow-it).

**The model** is fitted from this machine's own main-thread transcripts of the
last 30 days (`~/.claude/projects` and every `~/.claude-profiles/*/projects`) into
`task-eta-model.json` in the config dir. A profile under `~/.claude-profiles/`
whose `settings.json` points to the same file as `~/.claude/settings.json` uses
the model, lock and fit log in `~/.claude`. Those profiles scan the same roots.
A separate settings file or a custom config directory keeps its own model.
A custom directory can add another transcript root.

Only `--json` reads the model. The status line prints no band, so it never
opens the model or starts a fit. When the model is
missing or a day old, a `--json` call starts one detached low-priority refit
behind an `O_EXCL` lock (`task-eta-model.lock`, broken after an hour, by one
caller however many see it stale) and keeps going; each refit appends
a line to `task-eta-fit.log`. `python3 ~/.claude/scripts/task-eta.py --fit`
refits now. Nothing leaves the machine.

**It refreshes while you wait.** Claude Code runs the status line on events, and
those go quiet while the main thread waits on background work. `install.sh`
therefore sets `statusLine.refreshInterval` to 10 seconds, and keeps a value you
set yourself. Each refresh is one `python3` call that reads the end of the
transcript, not all of it, and from the second refresh on only what was appended
since the last: a small per-transcript cache in the per-user runtime dir
(`task-eta-tail/` under `$XDG_RUNTIME_DIR/clade`, else under `${TMPDIR:-/tmp}/clade-<uid>`)
records where the last read stopped and which lines of the window mattered. Its
answer is the uncached read's; the self-test compares the two after every line
of a growing transcript.

**It fails soft.** No python3, no transcript, a malformed line or a call over
one second prints nothing for this segment and leaves the rest of
the line alone. `slt eta off` hides it (saved in `~/.claude/.statusline-eta`);
`slt eta on` brings it back.

## Scripts (task runners)

| Script | What it does |
|--------|-------------|
| `run-tasks.sh` | Serial execution with timeout, retry, and rollback |
| `run-tasks-parallel.sh` | Parallel execution using git worktrees |

Both are called by `/batch-tasks` — you don't need to run them directly.

## Automatic Model Selection

The kit optimizes model usage at every level:

| Level | How it works |
|-------|-------------|
| **Session start** | `session-context.sh` injects model guidance — Claude will suggest switching to Opus for complex refactors |
| **Batch tasks** | Each task is assigned haiku/sonnet/opus based on complexity and cost-performance data |
| **Sub-agents** | Haiku for mechanical checks (type-check, tests), Sonnet for reasoning (review, verification) |
| **Staying current** | Run `/model-research --apply` when new models drop to update all selection logic |

Sonnet costs 60% of Opus per token ($3/$15 vs $5/$25 per MTok, verified 2026-08-29 against `orchestrator/config.py:_MODEL_RATES`). The kit defaults to Sonnet and only escalates to Opus when the task genuinely needs it. The benchmark spread that produced this rule was measured on the 4.6 generation and is recorded, with that scope stated, in [docs/reference/models.md](reference/models.md).

## Supported Languages

Auto-detected — hooks and agents adapt to your project:

| Language | Edit check | Type checker | Test runner |
|----------|-----------|-------------|-------------|
| TypeScript / JavaScript | tsc (monorepo-aware) | tsc | jest / vitest |
| Python | pyright / mypy | pyright / mypy | pytest |
| Rust | cargo check | cargo check | cargo test |
| Go | go vet | go vet | go test |
| Swift / iOS | swift build | swift build | swift test |
| Kotlin / Android / Java | gradlew | gradlew | gradle test |
| LaTeX | chktex | chktex | — |

All checks are opt-in by detection — if the tool isn't installed, the hook silently skips.

## Repository layout

Moved out of the README on 2026-08-29 (landing page, not a reference manual).

```
clade/
├── install.sh               # One-command deployment
├── uninstall.sh             # Removes what install.sh deployed
├── configs/                 # ← THE PRODUCT CENTER
│   ├── skills/              # 150 skill definitions
│   ├── hooks/               # 38 event hooks
│   ├── agents/              # 40 agent definitions
│   ├── output-styles/       # 2 output styles (system-prompt register; opt-in)
│   └── scripts/             # 46 shell + 103 Python utilities
├── plugins/clade/           # Native Codex plugin (32 generated core skills + hooks)
├── .agents/plugins/         # Codex marketplace manifest
├── orchestrator/            # ← THE EXECUTION ADAPTER
│   ├── server.py            # FastAPI app, routes, WebSocket
│   ├── worker.py            # WorkerPool, SwarmManager, task dispatch
│   ├── task_queue.py        # SQLite task queue + CRUD
│   ├── evidence_bundle.py   # Immutable lifecycle evidence + digest chains
│   ├── worker_evidence.py   # Worker/verifier/delivery evidence wiring
│   └── web/                 # ← THE OBSERVATION WINDOW
│       └── src/             # React + Vite UI (served from dist/)
├── docs/                    # Guides and research
├── adapters/openclaw/       # OpenClaw integration (mobile monitoring)
└── templates/               # settings.json + orchestrator-settings.example.json (generated)
```
