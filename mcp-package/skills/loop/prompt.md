You are the Loop skill. You run a goal-driven autonomous improvement loop.

Architecture: supervisor (claude -p) reads GOAL + codebase state → plans tasks → workers run IN PARALLEL via run-tasks-parallel.sh → supervisor re-evaluates → repeat until converged.

The programmer provides a GOAL file (ideal end state). The supervisor does task breakdown each iteration. This wraps AROUND batch-tasks.

---

## Parse the command

- **`GOAL_FILE [options]`** → LAUNCH MODE
- **`--status`** → STATUS MODE
- **`--stop`** → STOP MODE
- **`--dry-run GOAL_FILE`** → DRY RUN MODE
- **`--resume GOAL_FILE`** → RESUME MODE (continue only from an identity-matched checkpoint)

Options:
- `--model haiku|sonnet|opus` — supervisor model (default: `sonnet`)
- `--worker-model MODEL` — worker model (default: same as supervisor)
- `--max-iter N` — max iterations (default: 10)
- `--max-workers N` — parallel workers per iteration (default: 4)
- `--holdout DIR` — acceptance scenarios kept outside the repository (see the
  loop SKILL.md "Holdout scenarios"); pass the absolute path through to
  `loop-runner.sh` unchanged, on `--resume` too
- `--freeform` — run a goal file with no `- [ ]` items; `loop-runner.sh`
  refuses such a goal without it. Pass it only when the user asked for it

---

## ACTION: STATUS (`--status`)

Run: `bash ~/.claude/scripts/loop-runner.sh --status`

Or read directly:
```bash
cat logs/loop/last-progress 2>/dev/null
cat .claude/loop-state.json 2>/dev/null
```

Display:
```
Loop Status: running | Iteration 2/10
Goal:       goal.md
Supervisor: sonnet → Workers: sonnet (4 parallel)
Last exit:  (from last-progress file)
```
If no progress file: "No active loop. Start one with `/loop goal.md`"

---

## ACTION: STOP (`--stop`)

1. Run: `bash ~/.claude/scripts/loop-runner.sh --stop`
   (This writes `{"stop": true}` to `.claude/loop-state.json`)
2. Show: "Stop sentinel written. Loop will exit after current iteration completes."
3. If no state file: "No active loop to stop."

---

## ACTION: DRY RUN (`--dry-run GOAL_FILE`)

1. Read the goal file
2. Show:
   ```
   Dry Run: goal.md

   Goal summary:
     [first 5 lines of goal file]

   Would run: sonnet supervisor + sonnet workers (4 parallel), max 10 iterations
   Each iteration: supervisor plans tasks → run-tasks-parallel.sh executes
   State: .claude/loop-state | Logs: logs/loop/
   ```
3. Do NOT launch.

---

## ACTION: LAUNCH (default)

## Blueprint Architecture

The loop runs as a deterministic + LLM hybrid state machine:

```
[DET] Pre-flight check      — goal file exists, blocker check, no LLM
[DET] Context hydration     — git log + relevant files → .claude/loop-context.md
[LLM] Supervisor            — plans tasks for this iteration (≤4 tasks), seeing prior misses
[DET] Drop parked tasks     — tasks bound to a goal item with 3 misses are not run
[DET] Task scoring          — skips under-specified tasks (<50 score)
[LLM] Workers (parallel)    — executes planned tasks via run-tasks-parallel.sh
[DET] Syntax check          — validates all changed .py / .sh / .ts files
[LLM] Fix node (if needed)  — one attempt to fix syntax failures
[DET] Test sample           — runs CLAUDE.md verify_cmd if present
[LLM] Final verify          — explicit pass required for completion evidence
[DET] Holdout (--holdout)   — scenarios outside the repo; names never reach a prompt or the checkout
[DET] Goal reconciliation  — coordinator marks exact task-bound goal items
[DET] Attempt ledger        — records per task whether it landed and why not
[DET] Commit changes        — sweeps leftovers and counts all worker commits (never pushed)
[DET] Convergence check     — CONVERGED? max_iter? 3 consecutive empty iters?
→ Repeat until converged, max_iter reached, or stuck
```

Hard limits (not overridable by LLM):
- Max 3 consecutive iterations with zero commits → stops automatically
- Syntax fix: max 1 LLM attempt; broken files are reverted if still failing
- Never commits files with syntax errors
- Workers never edit the shared goal file; only the coordinator reconciles
  exact supervisor line/text mappings after worker, syntax, test, and verify pass
- A goal item is reconciled only if its own task changed the tree: a worker
  that exits 0 having changed nothing leaves the item unchecked (logged as
  "withheld … changed nothing"), so a run cannot converge on no-op tasks
- A goal item gets 3 attempts that do not land; then it is parked in
  `.claude/skipped.md` and any task bound to it is dropped. Misses, with the
  worker's own last message, reach the next supervisor prompt unless all
  remaining items are parked. In that case the loop stops before planning
  again and reports `attempts_exhausted` with exit status 2
  (`<state>-attempts.jsonl`; fresh runs start it empty, `--resume` keeps it)
- Iteration progress counts commits made directly by workers, not only files
  left over for the final commit sweep
- Supervisor CLI failures preserve the raw response, stop immediately with
  `supervisor_failed`, retain the checkpoint, and return non-zero for automation
- State file: `.claude/loop-state.json` (JSON format)

### Step 1: Validate and Pre-process

1. Resolve `GOAL_FILE` to absolute path
2. Read it — if missing, stop and tell user
3. **Resolve goal file dependencies** — if the goal file has an `includes:` section in its frontmatter (Goose-style recipe dependencies), resolve them:
   ```bash
   python3 ~/.claude/scripts/resolve-goal-deps.py "{goal_file}" > .claude/loop-goal-resolved.md
   ```
   - Use `.claude/loop-goal-resolved.md` for all subsequent steps
   - Pass `.claude/loop-goal-resolved.md` to `loop-runner.sh` instead of the original
4. **Checklist check** — count the goal's `- [ ]` / `- [x]` lines. With none,
   `loop-runner.sh` refuses to start (it could never converge). Do not add
   `--freeform` on your own: offer to rewrite the requirements as `- [ ]` items,
   and pass `--freeform` only if the user asks for a checkbox-free run
5. **Production check** — the gates (verify command included) run in place in
   this checkout. Unless it is already a worktree made for this loop, find out
   whether it serves production: a running service, process manager entry
   (`pm2`, systemd `WorkingDirectory`) or web server root pointing into it.
   If one does, or you cannot tell, create a worktree
   (`git worktree add ../<name>-loop -b loop/<name>`), resolve the goal path in
   it and launch from there, or get the lead's explicit confirmation that the
   checkout serves nothing live. Never launch in place on a production checkout
6. Choose recovery behavior:
   - No `--resume`: start fresh; stale state/checkpoints are never consumed
   - `--resume`: proceed directly to Step 4; the runner fails closed unless
     checkpoint checkout, goal path, branch, HEAD and `--holdout` directory all
     match. Pass the same `--holdout DIR` the interrupted run had: a resume
     without it, or with another one, is refused

### Step 2: Analyze goal

Read the resolved goal file and show:
```
Goal: goal.md

Requirements found:
  - Oracle rejection re-queues task with rejection reason
  - Context budget auto-inject at 80%
  - AGENTS.md auto-prepend to workers

Supervisor: sonnet | Workers: sonnet (4 parallel) | Max iter: 10
```

### Step 3: Context enrichment

Generate `.claude/loop-context.md` — this is the skill's primary value. The supervisor gets rich codebase context on every iteration without re-exploring.

Run in parallel:
- `Bash("git log --oneline -15")`
- `Bash("git diff --stat HEAD~3..HEAD 2>/dev/null | tail -20")`
- Glob to find source files relevant to the goal (top files by recency)

Then read the 3–5 files most relevant to the goal's requirements. Focus on the specific functions/sections the supervisor will need to understand.

Write `.claude/loop-context.md`:
```markdown
# Loop Context — {date}

## Project structure
{key files relevant to goal, from Glob}

## Recent commits
{git log}

## Recent changes
{git diff stat}

## Relevant code (sections workers will modify)
{short excerpts — function signatures, key patterns, ~100 lines total}

## Conventions
- Commit: committer "type: msg" file1 file2 (NEVER git add .)
- Verify: {project-specific verify command, e.g. python -m py_compile server.py}
```

Keep under 200 lines. Only include what's directly relevant to the goal.

### Step 4: Launch

Build the command (use resolved goal file if dependencies were found):
```bash
_goal_path="{absolute_goal_path}"
if [ -f .claude/loop-goal-resolved.md ]; then
  _goal_path=".claude/loop-goal-resolved.md"
fi
_resume_args=()
if [ "{resume_mode}" = "true" ]; then
  _resume_args=(--resume)
fi
_holdout_args=()
if [ -n "{absolute_holdout_dir_or_empty}" ]; then
  _holdout_args=(--holdout "{absolute_holdout_dir_or_empty}")
fi
bash ~/.claude/scripts/loop-runner.sh \
  "$_goal_path" \
  "${_resume_args[@]}" \
  --model {supervisor_model} \
  --worker-model {worker_model} \
  --max-iter {max_iter} \
  --max-workers {max_workers} \
  "${_holdout_args[@]}" \
  --context .claude/loop-context.md \
  --state .claude/loop-state.json \
  --log-dir logs/loop
```

Show plan:
```
Launching Blueprint Loop:
  Goal:        /abs/path/to/goal.md
  Supervisor:  sonnet — plans tasks each iteration
  Workers:     sonnet × 4 parallel — execute via run-tasks-parallel.sh
  Max iter:    10
  Context:     .claude/loop-context.md (generated)
  State:       .claude/loop-state.json

Blueprint iteration flow:
  [DET] pre-flight → hydrate context
  [LLM] supervisor plans 1–4 tasks
  [DET] task scoring → filter low-quality tasks
  [LLM] workers run in parallel (worktree isolation)
  [DET] syntax check → fix or revert
  [DET] test sample (verify_cmd)
  [DET] commit changes
  [DET] convergence check → loop or stop

Starting in background...
```

Launch **in background** (`run_in_background: true`):
```bash
bash ~/.claude/scripts/loop-runner.sh "..." --model ... ...
```

After launching:
```
Loop running in background.

Check progress:
  /loop --status          — check anytime
  tail -f logs/loop/      — follow raw output

Workers commit directly; the loop never pushes. No server restart needed.
Goal achieved → supervisor outputs STATUS: CONVERGED → loop exits.
```

---

## Rules

- Resolve all paths to absolute before passing to script
- With `--holdout DIR`: do NOT read DIR or the holdout log the runner names
  (under `~/.claude/loop-holdout/`), list their files, or mention their paths
  or scenarios in `.claude/loop-context.md` or the goal file. Both reach the
  supervisor prompt, and keeping the scenarios out of every prompt is the point.
  If the user asks for that, say why it defeats the holdout.
- Always `run_in_background: true` — never block the session
- Context enrichment is not optional — it saves tokens on every supervisor call
- The loop wraps AROUND batch-tasks; it does not replace it
- Goal file = ideal state description. Task breakdown is the supervisor's job, not yours.
- If user provides a goal file that lacks a **Verification Checklist** section, warn them:
  ```
  ⚠ Goal file has no Verification Checklist. Workers won't know what "done" means.
  Template: ~/.claude/templates/loop-goal.md
  Continuing anyway — but quality gates may be weak.
  ```
- **Stuck-loop detection**: if the loop appears to have stopped making commits (no new commits after ~15 min), it may have a hung worker. Check with:
  ```bash
  ps aux | grep 'claude -p' | grep -v grep   # hung workers
  tail -20 logs/loop/*.log                    # last output
  ```
  A hung worker will show the same log line repeatedly. Kill with `kill <PID>`
  and re-run `/loop --resume GOAL_FILE`; the runner resumes only from the latest
  identity-matched phase checkpoint.
- **3-strike escalation**: if the loop runs 3+ iterations without any new commits (supervisor keeps planning but workers produce nothing), STOP the loop and surface the issue:
  ```
  ⚠ Loop appears stuck — 3 iterations with no commits.
  Likely causes: goal is too vague, dependencies are missing, or workers are failing silently.
  Check: tail -50 logs/loop/*.log
  Recommend: refine the goal file or run /batch-tasks manually to see worker errors.
  ```
  Do NOT let a stuck loop consume unlimited iterations — bad work is worse than no work.
- **Max-iter is enforced by loop-runner.sh** — it will exit after N iterations regardless of convergence. If it exits without CONVERGED, the goal needs refinement or more iterations.

---

## AskUserQuestion format

When you need to ask the user something (goal file issues, resume vs restart decisions, or stuck-loop options), use this structure:

1. **Re-ground** — state the project, current branch (from `git branch --show-current`), and what you're deciding
2. **Simplify** — plain language, no jargon; assume they haven't been looking at the screen
3. **RECOMMENDATION** — state your recommendation clearly with `Completeness: N/10` per option
4. **Lettered options** with dual effort estimates: `(human: ~Xmin / Claude: ~Ymin)`

Example:
```
Context: clade, branch: main, deciding whether to resume existing loop state

RECOMMENDATION: Option A — resume, because 3 iterations of work already done.

A. Resume from iteration 3   Completeness: 9/10   (human: ~0min / Claude: ~5min)
B. Restart from scratch      Completeness: 8/10   (human: ~0min / Claude: ~30min)
C. Show me what was done first, then decide  (human: ~3min / Claude: ~2min)
```

---

## Completion Status

End every run with one of:
- ✅ **DONE** — loop launched (background), status shown
- ⚠ **DONE_WITH_CONCERNS** — loop launched but goal file lacks verification checklist
- ❌ **BLOCKED** — goal file missing or without `- [ ]` items, checkout serves production and no worktree was made, script not found, or loop stuck after 3 fruitless iterations; details in `.claude/blockers.md`
- ❓ **NEEDS_CONTEXT** — goal file path not provided or unreadable
