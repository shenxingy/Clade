# TODO — Clade

[Closed entries through 2026-12-13](docs/archive/TODO-2026-12-13.md)

> **This file is the single source of open work.** An unchecked `- [ ]` here
> is the only thing that means "not done yet". `VISION.md` says why the system
> exists, `IMPLEMENTATION_PLAN.md` is a completed dated plan, and `PROGRESS.md`
> is a dated journal — none of them carries open items, and none of them
> overrides this file. Decided 2026-08-29. `docs/NOW.md` points at what is in
> flight and carries no items either (2026-11-28).

> Vision and architecture: see [VISION.md](VISION.md)

## Execution queue

Work from the top. Check the [current work](docs/NOW.md) and live task
ownership before starting. Keep each item here only once. When the queue
empties, review the backlog and move the next independent items here.
[Owner decisions](#needs-the-owner--reconciled-2026-11-06) stay outside it.

Run `python3 configs/scripts/todo.py` for counts and source lines. Use
`--json` for the full queued items. At each queue refill, preview the counts,
then use `--archive YYYY-MM-DD` to move checked items to a new dated file.
Review both files together. Checked parents with open children stay here.

- [ ] 🟠 **W1.1 `pre-compact.sh` prints compaction instructions.** It replaces
  the two HTML comments with the keep/drop block drafted in the goal (main
  thread only, under 2,000 characters). A test runs the real hook, and deleting
  the `echo` turns it red. Live check: 18 of the first 20 summaries state the
  goal and the delivery state. Goal § [W1](docs/goals/2026-12-13-harness-friction.md#w1--long-sessions-lose-state-at-compaction).
- [ ] 🟠 **W2.1 Wait-guard, warn mode.** A PreToolUse Bash hook for the main
  thread and headless workers, using W0.2's matcher. On a repeat of one target
  (a background task's `.output`, a log `tail`, `gh pr checks` or `gh run
  view`), or on a foreground `until`/`while … sleep` loop, it adds the matching
  alternative: wait for the notice, Monitor, or `land-pr.py` and mainline-ci.
  It keeps per-session state under the runtime directory and adds under 50 ms
  per call; it fails open. Subagents keep `pre-tool-guardian.sh`'s 270 s rule.
  Goal § [W2](docs/goals/2026-12-13-harness-friction.md#w2--agents-poll-instead-of-waiting-for-a-signal).

## Needs the owner — reconciled 2026-11-06

> Every open item in this file that an agent cannot finish without the owner: it
> spends quota or money, needs a login or the owner at a machine, takes an
> irreversible or outward step, or is a decision the text reserves for the owner.
> Each line names the item that tracks it. **Tick the checkbox there, not here**,
> so this list stays an index and nothing is open in two places. Built
> 2026-11-06: all 86 open items and the 39 owner or decision mentions inside
> ticked items were classified, and a skeptic per chunk tried to refute each
> claim against the repository. 25 of 26 claims held (21 decisions once
> duplicates merged); the one refuted, a scrub of two transcripts that no longer
> exist, was closed. Recheck later additions before acting on them.

**Time-sensitive: data is being lost, or the trigger has already fired**

- Session records written before 2026-11-06 can be matched to a transcript only
  while it exists, and one more day of transcripts expires each day. Decide the
  heuristic recovery, and with it re-redaction and images:
  [§ idea-essay sweep](#2026-11-05-idea-essay-sweep-follow-ups), "Owner: three decisions left by `keep-sessions.py`".
- Nothing has appended to the Workflow run ledger since its 2026-10-24 seed, and
  rows past the 30-day transcript cleanup cannot be recovered. Pick the profile
  that owns it and schedule it weekly, or drop it:
  [§ 2026-10-22 Workflow efficiency audit](#2026-10-22-workflow-efficiency-audit-follow-ups),
  "Owner: schedule the run ledger".
- Claude Code is 2.1.331 (since 2026-11-23) and `RESERVED_CHARS` was measured on
  2.1.258, so its re-measure is due. Approve the quota for one
  `claude -p ok --debug` run and the 7-prompt headless Haiku re-run:
  [§ 2026-09-20 skill listing budget](#2026-09-20-skill-listing-budget-follow-ups),
  "`RESERVED_CHARS = 8000`".
- The context-policy trial is evaluated from 2026-11-12. Its only direct test
  (proxy 6) is 15–20 paired live known-answer runs; approve that quota:
  [§ 2026-11-05 context policy](#2026-11-05-context-policy-follow-ups), "Run the measured trial".

**Spend: approve or drop**

- The harness-friction goal's W4 replay: a 3-agent pilot (about $9–18 at list
  price), then about 40 agents for four instruction groups (about $115–235), or
  drop the relocations: [§ 2026-12-13 harness-friction goal](#2026-12-13-harness-friction-goal),
  "Owner: W4 replay spend".
- The model-tier A/B for implement stages: a pilot of 3 agents (about $9–18 at
  list price), then the minimum (36) or full (72) design, or drop it:
  [§ idea-essay sweep](#2026-11-05-idea-essay-sweep-follow-ups), Jain, "(b) QUEUED".
- A paired known-answer A/B before a lean `wf-analyst` agent type is built:
  [§ 2026-11-05 context policy](#2026-11-05-context-policy-follow-ups), "PR 4 — a lean `wf-analyst` agent type".
- Claude Code moved to 2.1.331 on 2026-11-23 with the auto-updater still off
  (`DISABLE_AUTOUPDATER=1` in every profile), and the upgrade's queued re-checks
  ran in #289. Record why the updater stays off, or lift it:
  [§ 2026-11-05 context policy](#2026-11-05-context-policy-follow-ups), "Upgrading Claude Code is an owner
  decision" and "Still unverified".

**Decisions the text reserves for the owner**

- The harness-friction goal: yes or no on each W4 relocation (each PR lists
  what moves where; W4.6 is the private tail of the global file), and go or
  no-go on adding NOW.md to the five shared repositories that get most of your
  prompts: [§ 2026-12-13 harness-friction goal](#2026-12-13-harness-friction-goal),
  "W4.1–W4.4", "W4.6" and "W1.4".
- Retire `doc-align-check.sh`, whose own retire-when condition is met:
  [§ idea-essay sweep](#2026-11-05-idea-essay-sweep-follow-ups), "Owner: retire `doc-align-check.sh`?".
- Tag and publish v0.3.1, or record that it stays untagged:
  [§ Tech Debt](#tech-debt), "Release drift", sub-item "Owner: tag and publish v0.3.1".
- Give invariants one declarative home, or keep them where they are:
  [§ Research follow-ups](#research-follow-ups--reconciled-2026-07-28),
  "Decide whether invariants deserve a declarative home".
- Choose one of the three rule-domain vocabularies:
  [§ Tech Debt](#tech-debt), "Decide the shared vocabulary for rule domains".
- Name a front-end tree you consider clean, as the `design-lint source` baseline:
  [§ 2026-09-19 design-sense-as-rules](#2026-09-19-design-sense-as-rules-follow-ups-pr-featdesign-rules),
  "`design-lint source` thresholds".
- Orchestrator layer, dormant per `docs/layers.json`: may a reaction's `abort`
  stop a worker ([§ Tech Debt](#tech-debt), "Decide whether a reaction should be able to
  stop a worker"), and what calibrated confidence may authorise auto-merge
  ([§ Tech Debt](#tech-debt), "Adversarial verification with N skeptics", with the
  "half is your call" paragraph a few lines below it).
- Opt in to the reframe pilot (judge up to 8 of your own asks), or decline it:
  [§ 2026-11-09 Rieseberg ambition](#2026-11-09-rieseberg-ambition-follow-ups),
  "Pilot the reframe procedure by hand".
- Should fast-run also hold a task whose failing steps are a strict subset of
  its base's red steps, not only an exact match?
  [§ 2026-11-28 fast-run (快跑) follow-ups](#2026-11-28-fast-run-快跑-follow-ups),
  "A task that fails some of its base's red steps".

**Needs the owner at a machine, a login, or an outward step**

- Run `/doctor prompt-audit` interactively and accept or reject each proposed edit:
  [§ 2026-09-28 radar sweep](#2026-09-28-radar-sweep-follow-ups),
  "Run `/doctor prompt-audit`".
- Log the checking Codex profile back in, so the `codex-orchestrate` resume check
  can reach a model: [§ idea-essay sweep](#2026-11-05-idea-essay-sweep-follow-ups), LangChain, "Owner: log the
  checking Codex profile back in".
- Bring the two macOS hosts of the local fleet list onto the current kit and run
  the shell suites there: [§ idea-essay sweep](#2026-11-05-idea-essay-sweep-follow-ups), "Owner: the two macOS
  hosts".
- Approve, or open yourself, the upstream Kimi CLI PR that adds plan usage to the
  status-line snapshot: [§ Tech Debt](#tech-debt), "Kimi footer quota".
- Review the ten Clade hooks with `/hooks` in the Codex TUI, then watch one live
  session: [§ 2026-11-14 Codex hook bridge](#2026-11-14-codex-hook-bridge-follow-ups-239),
  "Owner: trust the ten hooks with `/hooks`".
- Recruit representative users for the browser project/task flow trial:
  [§ GUI-first local web trial](#gui-first-local-web-trial--2026-11-02).

## GUI-first local web trial — 2026-11-02

- [ ] Validate the new browser project/task flow with representative GUI users
  and a real provider on a disposable repository. Browser fixtures prove the
  UI contract, not model execution, delivery or adoption. Include physical
  mobile/keyboard/screen-reader use and browser engines beyond Chromium.
- [ ] Evaluate GUI installation/distribution after that trial. Current startup
  remains `./orchestrator/start.sh`; a desktop package, hosted service and
  native-session observer are separate from the local GUI workflow. See
  [design decision](docs/design/gui-first-web.md).

## Codex plugin update compatibility

- [ ] Retire the retained-cache workaround only after an upstream Codex release
  preserves old session hook paths or atomically refreshes live hook engines.
  Related: [openai/codex#36605](https://github.com/openai/codex/issues/36605).
  Reproduce an update with two live threads: old hook and skill paths must remain
  usable, new threads must load the new bundle. CLI 0.156.1 cleared old Clade
  paths; `configs/scripts/codex-plugin-update.py` now snapshots/restores complete
  bundles. Raw CLI/app updates, SIGKILL during replacement, and native Windows
  are outside the verified protection; retained backups support manual recovery.

---

## Completed Phases

Phases 3 through 14, the 2026-04-07 tech-debt list and the EVALUATION-STANDARD
research gaps are complete. Their full checked history moved to
[docs/archive/TODO-completed-phases.md](docs/archive/TODO-completed-phases.md)
on 2026-09-02, so this file holds open work and its immediate context rather
than a mostly-closed ledger. Nothing was ticked or unticked in the move: every
section archived carried zero open items, measured section by section.

---

## Research follow-ups — reconciled 2026-07-28

These are the only promoted execution-program items from the research inbox.
Checked entries here have landed; unchecked entries remain active or
conditional. Historical checkboxes below are completion evidence, not a second
backlog.

- [ ] 🟡 **Convergence is not proven, and round 6 says why.** Rounds 1-5 audited
      the tree and found 61, 25, 34, - and 23; 43% of the last were siblings of
      earlier fixes, which the sibling gate now catches mechanically. Round 6
      changed the question and audited the SEVEN SCRIPTS WRITTEN THAT DAY, with
      every finding independently refuted before counting. It confirmed 34.
      New code carries defects at a rate manual review does not catch, and five
      of the 34 were self-tests that could not fail — the exact class the day
      was spent gating. Both structural answers are now in place
      (`check-sibling-facts.py`, `test_self_tests_can_fire.py`). What is NOT
      established is whether a second pass over the same scope, after fixes,
      returns near zero. Run it before claiming convergence.

- [ ] **Conditional watch:** add Beads-style agent-filed note-to-self entries
  only when measured loop-runner cross-iteration context loss recurs.
  *Condition checked 2026-08-29: not triggered — no such loss has been measured
  since the watch was filed. Still waiting on evidence, not on work.*
- [ ] **Conditional watch:** after one stable release reports zero compatibility
  events, reject `worker_provider`/task `provider` inputs and rebuild SQLite
  without the historical `tasks.provider` column.
  *Condition checked 2026-08-29: **not evaluable as written.**
  `~/.claude/compatibility-telemetry.json` has never existed on this machine and
  `read_compatibility_telemetry()` returns an empty window without creating it,
  so "zero events" is indistinguishable from "never observed" — and the second
  is not grounds for dropping a compatibility path. Discharging this watch needs
  a window that demonstrably ran: a `window_started_at` at least one release old
  with the counters present and at zero. Until the file exists, waiting longer
  produces no evidence.*

### Open decisions — 2026-08-30 software-fundamentals review

Both came out of reading Ng's *AI Engineering Skills Map* against this repo
(journal entry in [PROGRESS.md](PROGRESS.md)). Neither is a defect; each is a
choice with a real tradeoff, which is why they are recorded instead of built.

- [ ] **Decide whether invariants deserve a declarative home.** The article's
  sharpest point for a tool that *runs* agents is that an agent makes tradeoff
  decisions silently and never reports having made one. This repo enforces
  plenty of invariants — `OWN_FILES`/`FORBIDDEN_FILES`, `worker_git_surface_guard`,
  `worker_sandbox`, `judge_diversity`'s test-integrity signals, the oracle — but
  they live scattered across settings, per-task files, and code.
  `run_contract.py` looks like the natural home and is not: every key on it is
  an operational knob (`max_concurrency`, `retry`, `backoff`, `oracle_posture`,
  `auto_merge`), none is a statement of what must remain true.
  **Not built, deliberately:** collecting them into one declared artifact is an
  architectural fork with a real cost (a second place for a rule to be wrong,
  and a migration for every existing control), not a gap with an obvious
  implementation.
  Rieseberg's "keep our apps crash-free" (2026-11-09
  [note](docs/research/2026-11-09-rieseberg-ambition.md)) is this same fork; Behavior
  Anchors re-checked by `/verify` after `/start` are the current partial home.
## Tech Debt

---

### Full-project audit — 2026-09-02

Filed after a two-pass audit, then **verified finding by finding against the
code before any of it was implemented**. That verification pass is the most
useful thing in this section: roughly half the original specifics were wrong
while the symptoms were mostly right, and four items turned out to be
non-defects. Each entry below records the correction, because an item closed on
a false premise is a trap for the next reader.

Every enforced gate was green at audit time — 13 syntax-check gates, pytest,
both offline evals, all shell suites, shellcheck, `tsc`, `npm audit`, zero
import cycles, zero CI failures in 30 runs. Nothing here was findable by
re-running the gates.

- [x] 🟡 Release drift — DONE 2026-09-02. v0.3.1 cut across every surface. The mcp-package half needed **five** sites, not one, including `SERVER_VERSION`, which is what the MCP server tells connecting clients. **No tag created — publishing is an operator decision.**
  - [ ] Owner: tag and publish v0.3.1 (a `v0.3.1` tag on the release commit and a
    GitHub release), or record that it stays untagged on purpose. Only v0.1.0 and
    v0.2.0 exist (checked 2026-11-06). Listed in § Needs the owner.
- [~] 🔵 Orphan agents — **WON'T FIX.** "Referenced by no skill" is the wrong liveness test: agents are invocable directly, `paper-reviewer` is documented in `docs/how-it-works.md`, and `second-opinion-gemini` has contract tests. The same criterion would condemn `code-reviewer` and `type-checker`.

**Opened by the same wave** — found while fixing the above, none of it in the original audit:

- [ ] 🔵 **Decide whether a reaction should be able to stop a worker.** The
      `abort` action maps to CRITICAL and dispatches no kill path, which is
      honest but not the original intent. Wiring one needs a worker-side
      contract first: what the task's status becomes, whether it is retried,
      what the evidence bundle records, and whether a regex match on a poll
      string is enough evidence to end a run. Referenced from the comment at the
      top of `orchestrator/reactions.py`.

- [ ] 🔵 Patrol reports are written and never read. `start.sh` writes `~/.claude/patrol-report-DATE.md` and nothing parses it back; `patrol_auto_ideas` was the flag for that missing ingestion and was deleted rather than left as a published lie. Re-propose with a real design.
      **INVESTIGATED 2026-09-08 — the premise is inverted.** Nothing reads the
      report because it has never once been produced: no
      `~/.claude/patrol-report-*.md` has ever existed on this host and no
      `start.sh --patrol` appears in six months of history; the only automatic
      trigger lives in the dormant orchestrator. The ingestion is also largely
      already built — the report's Raw Findings section already parses as the
      `===TASK===` format `run-tasks.sh` consumes.
      What was actually broken is the scanner's precision, and that half is now
      FIXED: its prunes were anchored at the scan root, so every nested
      `node_modules`, `dist`, `.venv` and `.claude/worktrees` copy sailed through.
      On this repository the scan emitted **217 task blocks; it now emits 5**.
      Building ingestion on top of the old output would have queued a thousand
      "split typescript.js" tasks.
      REMAINS YOURS TO DECIDE: whether patrol should run at all, given that it
      never has. If it should, the ingestion bridge is a few lines, not a
      pipeline.
- [ ] 🔵 **`configs/scripts/start.sh` refuses to start at 95% disk use, as a
  percentage of the volume.** On a 3.6 TB host volume that is 186 GB free (seen
  2026-12-08). Consider an absolute free-space floor beside the percentage.
- [ ] 🔵 **Kimi footer quota: upstream the payload, retire the spawn.** `/kimi-usage`
      and `~/.kimi-code/hooks/statusline.sh` (2026-09-18) get plan usage through
      `kimi web`'s documented `GET /api/v1/oauth/usage`, which means the footer's
      background refresh boots a ~600 MB Kimi server for ~2 s up to every five
      minutes unless one is already running. Kimi's `status_line.command`
      snapshot carries only session state, and upstream already has open requests
      for the managed quota in the footer (MoonshotAI/kimi-code #872, #1835,
      #3231; ACP frames #2483; direct-endpoint policy #2937 unanswered). The
      repository accepts community TUI PRs (#2255 shipped the status line itself).
      A PR adding `usage: { limit5h, limit7d, monthTotal, monthCode }` to the
      snapshot — the exact analogue of Claude Code's `rate_limits` — would let the
      helper read it from stdin as `claude-usage-watch.py --statusline-input` does
      and delete the cache-and-spawn path. Until then the Kimi wiring is skipped
      under Git Bash (Kimi runs the command via cmd.exe), same gap as the guardian
      hook.

### Review of the review — 2026-09-02, second pass

- [ ] 🟡 **Decide the shared vocabulary for rule domains.** Either constrain the
      rule format's domain field to `detect_domain`'s closed set (loses the
      specificity of `windows-remote-probe`), or give each rule both a free-text
      tag and a closed-set domain, or replace equality with a real similarity
      measure validated against labelled pairs. Until one is chosen, rule-miss
      counting stays structurally impossible. Evidence and the rejected option
      are in the item above.

### Adversarial review of the audit branch — 2026-09-02

166 agents reviewed the branch across seven dimensions; each finding was then
put to three independent refuters and kept only if fewer than two could refute
it. 28 survived. The critical one and eight real defects are fixed on the
branch; what follows is the residue, all of it prose that is now wrong rather
than code that is broken.

The review's own most useful output was structural: **three separate gates in
this branch existed, were documented as working, and did not check what they
claimed** — the CI-checklist gate was blind to the gate just added to it, the
"walks the real route table" test reached 37 of 93 routes after the FastAPI
bump, and the checklist's own suite and gate counts had drifted. A control whose
failure mode is silence needs a test that proves it can fail.

- [ ] 🔵 `CLAUDE.md`'s redaction paragraph justifies withhold-don't-substitute with
      "those patterns are fixed-count", which stopped being the reason when the
      pattern gained `{n,}` quantifiers. The reason that survives inspection is
      that a line-oriented sed cannot reach a PEM body and any partial mask still
      persists part of a credential.
- [ ] 🟡 Anthropic's documented fix for the other half of the prompt-cache miss —
      stagger a fan-out so the first response primes the shared prefix before
      the rest are sent — is not implemented. Only the system-prompt half is.
      Claude Code already does this inside its own Workflow runtime.
- [ ] 🟡 Adversarial verification with N skeptics is measurably overspent:
      Terminal-Bench V2 puts pairwise verification at 73.1% with one judge and
      77.5% with sixteen. This session ran three refuters per finding. One
      better-calibrated verifier returning a score plus its evidence belongs in
      `worker_review.py` instead.
## Design Decisions

| Decision | Choice | Reason |
|---|---|---|
| DB | SQLite (aiosqlite) | Lightweight, no server, queryable history |
| Parallelism | Git worktrees | True isolation, no file conflicts |
| Push | Commit + push immediately | Code never lost, remote is backup |
| Merge | Auto-merge orchestrator branches; manual for external | Our tasks → ship fast; external → gate |
| Retry | With error context injected | Workers learn from failures |
| Oracle | Off by default | Opt-in quality gate, doesn't break existing flow |
| Model routing | Off by default | User may want explicit control |
| CLI loop | Pure bash (loop-runner.sh) | No Python dependency, safe for self-modification |
| Persuasion in agent-to-agent briefs | None: no "it's reasonable / solvable, keep going", stakes, difficulty or persona text in supervisor, Workflow, codex or /iloop briefs; the exits stay (Tier 2, park after 3 misses, `<loop-abort>`) | Pressure without an exit raises gaming; an explicit exit or anti-hack sentence lowers it (ImpossibleBench, 8 models; Sonnet 4.5 card 53% → 20% on impossible tasks; METR o3) — [note](docs/research/2026-11-09-rieseberg-ambition.md) |
| Memory consolidation ("dreaming") | Native auto-dream when the account flag opens; until then a hand-run reconcile, re-audited monthly. No Clade-built dreamer | Claude Code 2.1.283 ships one (orient, gather, consolidate, prune, reconcile against CLAUDE.md) behind server flag `tengu_onyx_plover`, off here, so `autoDreamEnabled: true` is a no-op. A second implementation would race it once the flag opens ([note](docs/research/2026-11-09-agent-memory-components.md)) |
| Where an ambitious target lives | In the judge's threshold (verify_cmd, a `--holdout` scenario), never in task prose or a goal checkbox | A checkbox is ticked when its bound task lands, met or not; speed targets are where agents patch timers (METR, 6 of 24 kernel runs) |

---

## 2026-09-18 converge-loop 实战暴露的 loop-runner 缺陷（business/artifact 收敛 run 实录）

- [ ] 🟡 goal 复选框无自动勾稽——6 迭代全程 "10 unchecked"，收敛只能靠人工核验后勾。score_and_write 应把已完成 work item 回写 goal（`_From:` 段对账），否则收敛判定恒为 not-done。
- [ ] 🟡 loop 在任何 cwd 的 repo 原地跑 `pnpm build` 类门——会打断从该 checkout 服务的生产进程（本次直接把 companyOS 运行中构建的静态资产搞成 503）。goal/loop 文档应要求 worker 门在 worktree 或要求 lead 确认目标 checkout 非生产服务源；或在 loop_args 加 `--worktree` 默认。
- [ ] 🟡 目标文件必须是 checkbox 列表——纯 prose goal 会让 supervisor 返回 0 任务（stuck_no_tasks）。loop_args 起步检查应直接报 "goal 无 - [ ] 项" 而非跑三轮空转。
  Re-derived 2026-11-09 ([Rieseberg note](docs/research/2026-11-09-rieseberg-ambition.md#measured-baseline)):
  10 zero-item iterations in 12 `loop.log`s on the author's host. The refusal cannot
  ship alone: `start.sh`'s non-targeted mode feeds loop-runner `===TASK===` blocks,
  checkbox-free by construction, so it needs a waiver flag (`--freeform`) that
  start.sh passes there and /loop never adds on its own. And a targeted
  `/start --goal '<one line>'` writes the bare string as the goal file, so
  loop-runner can never converge and every such run ends `Targeted mode ended
  INCOMPLETE` whatever it achieved. Wrapping the string as `- [ ] <goal>` fixes
  that but changes when /start reports done, so it ships with this item, tested
  against a stub loop-runner that records its argv.

## 2026-09-19 design-sense-as-rules follow-ups (PR feat/design-rules)

- [ ] 🟡 `design-lint source` thresholds are the essay's numbers (4-px grid, ≤2 families, 4–6 sizes, 3–4 weights, ≤4 radii, ≤3 shadows, 400 ms, 16 px), not measured fire rates. Measured once on business/company-os (579 files): 643/1950 spacing off-grid (33%), 411 `transition-all` sites, 114/585 durations > 400 ms — a mixed tree, not a clean one. Run it on a tree the owner considers clean, record the WARN counts per check in the script docstring, and only then decide whether any WARN deserves a threshold rather than "each site needs a written reason".
## 2026-09-20 skill listing budget follow-ups

- [ ] 🟡 `RESERVED_CHARS = 8000` (bundled skills always kept in full) was measured from one session on Claude Code 2.1.258. Re-measure after each Claude Code upgrade: run `claude -p ok --debug` on a 200k model and compare the "Skill listing over budget: N skills, K chars" line with `check-skill-listing.py --no-overrides`. (2026-09-20: still on 2.1.258, no re-measure needed; also pending when quota resets Sep 21 — a headless Haiku re-run of the 7 selection prompts against the trimmed listing, since the weekly limit blocked it today. The live install was verified arithmetically instead: `check-skill-listing.py --skills ~/.claude/skills --overrides ~/.claude/settings.json --usage ~/.claude.json` → fits, 0 dropped.)
  **2026-11-26: not re-measured as written.** No `claude -p ok --debug` run was made,
  so the "Skill listing over budget" line was not read on 2.1.331. Read instead
  from the `skill_listing` attachment of 20 sessions on 2.1.331 (9 headless): no
  description is truncated, the 81 name-only entries are exactly the override set,
  and nothing was dropped (listings of 17 to 235 entries, up to 59,405 chars). The
  listing formula is unchanged in the 2.1.331 binary. Built-in skills took 6,070
  chars in one listing and 8,149 (20 built-ins) in another, over the 8,000 reserve.
  `check-skill-listing.py`: 149 skills, 36,784 chars against 40,000, leaving out
  17,779 chars of plugin skills. Codex 0.172.0 lists all 31 `clade:` skills in full
  (its overflow notice: 0 of 297 sessions). Still open.

## 2026-09-20 pace-scale follow-ups

- [ ] 🔵 **`claude-usage-watch.py:_elapsed_pct` hard-codes a 7-day period.**
  Pointed at any longer window it clamps elapsed to 0, and `delta` silently
  collapses to raw usage% while `projected` reads 0 — an "ahead" badge painted
  the low-usage red. It cannot fire today because Claude Code's `seven_day`
  really is seven days, and `test_claude_usage_watch.py` pins the clamp so the
  trap is visible rather than latent. Take the period from the payload if a
  second window is ever surfaced there.
- [ ] 🔵 **The Kimi month window's START is inferred, not read.** Kimi's
  `/api/v1/oauth/usage` returns only `usedRatio` and `resetAt` (verified
  2026-09-20), so `_month_period` assumes the window opened exactly one
  calendar month before the reset. That is right for a subscription renewing
  on a fixed day and wrong for anything else, and nothing detects the
  difference. Revisit with the upstream payload work in the Kimi footer item
  above.

## 2026-09-21 radar sweep follow-ups

- [ ] 🟡 **Verify the 2026-09-21 sweep's four unrun changes on a machine with a
  shell**, in this order: `bash tests/test-correction-pairing.sh` (worker gate,
  §5b), `bash tests/test-hooks.sh` (secret-scanner note, needs python3),
  `bash -n configs/scripts/radar-cron.sh` + a dry `--allowedTools` check
  (`claude -p 'reply ok' --allowedTools "WebSearch,WebFetch(domain:arxiv.org)"`
  must not treat the CSV as a prompt), then `./install.sh` so the deployed
  copies under `~/.claude/` stop lagging the source. Until install.sh runs, the
  live correction detector still records worker briefs and the live
  secret-scanner still advises rotation.
  **Partly closed 2026-09-28:** `install.sh` ran 2026-09-24 19:23 (deployed
  `correction-detector.sh`, `secret-scanner.sh`, `radar-cron.sh` and
  `skills/radar/SKILL.md` were byte-identical to source at the start of the
  09-28 sweep), and `radar-cron.sh` is verified LIVE: the 09-28 cron log shows
  ten FOLDED lines and that sweep's `WebSearch` calls succeeded. The two test
  suites are still not known to have run, and the nine files are still
  uncommitted in this tree.
- [ ] 🔵 **`CLAUDE.md`'s description of `history.jsonl` predates #418.** Its
  `revert-detector.sh` paragraph lists the fields written and omits `repo` and
  `worktree`, and it does not say that `repeat` is now compared file by file on
  the repository (it used to be true whenever any earlier revert in the project
  named any file). Add both.

## 2026-09-28 radar sweep follow-ups

Digest: `~/.claude/research/radar-2026-09-28.md`. This sweep could search the web
but could not execute `bash`, `python3` or `git`, so everything below that was
built is written and **unrun**.

- [ ] 🟠 **Run `/doctor prompt-audit` (Claude Code ≥ 2.1.283, 2026-09-25)
  interactively over `~/.claude/CLAUDE.md`, `configs/CLAUDE.md` and the skills.**
  It flags stale paths, dead commands, contradictions and prompting patterns
  written for older models, which is the surface none of this repo's drift
  gates reach: `check-references.py`/`check-runnable-paths.py`/
  `check-sibling-facts.py` read this repository, and `/audit` reads only
  `corrections/rules.md`, while the private global CLAUDE.md carries ~80
  auto-promoted prose rules and Opus 5.5 became the default on 2026-09-22
  (2.1.280). Not run by the sweep: it proposes edits to the owner's global
  instructions, which is not an unattended change, and the local version was
  not checkable (`claude --version` was gated; a 2026-09-22 session banner in
  history.jsonl showed 2.1.278).
  **2026-11-14:** the installed 2.1.283 has it (the binary carries the
  `prompt-audit` subcommand). Plain `/doctor` also proposes trims: it "cuts content
  Claude can derive from the codebase, such as directory layouts, dependency lists,
  and architecture overviews" (code.claude.com/docs/en/memory). Add this
  repository's own CLAUDE.md (90,726 chars) to the run. Why it matters now:
  `docs/research/2026-11-14-harness-weight.md`.
- [ ] 🟡 **`pre-tool-guardian.sh` does not block fetch-and-execute** (`curl …
  | sh`, `wget -O- … | bash`, `bash <(curl …)`), the execution step of the
  June 2026 agentjacking attack (a crafted Sentry event made Claude Code,
  Cursor and Codex run attacker code, 85% success across the agents tested). The
  guardian's only related rule is the `ssh`/`bash -c` check at line 320. Not
  built unattended: this is the always-on guard, legitimate installers use the
  same shape (`curl -fsSL https://claude.ai/install.sh | bash`), so it needs an
  allowlist decision and a calibration run — and the 2026-09-07 ledger already
  records this guard failing in both directions from textual matching.
- [ ] 🟡 **Most "explicit corrections" are not corrections.** Of the 45
  `type:"explicit"` records 2026-09-21 → 09-28, by one reader's hand label, 14
  reject or redirect something the agent did; the other 31 are approvals ("可以
  直接往 main 提交"), questions ("代码在哪儿", "…对不对"), new task briefs and
  pasted text. Only one class of false positive has been removed so far: worker
  briefs, 2026-09-21. Every downstream count inherits the noise:
  `session-scorecard.sh`'s per-rule misses, auto-audit's recurrence test, and
  radar's own Lane C clusters. The matcher needs a labelled sample before it
  changes; this week's 45 are a start. Not built: the matcher's vocabulary is
  the whole behaviour, and changing it without a labelled set is a guess.
  **2026-11-07:** on the 20 latest correction-detector fires, 8 are corrections by
  hand label — Chinese task briefs and questions fire it — consistent with the
  measured 41–57%. The false fires are also written as `rule_text` into
  `cross-project-rules.jsonl` (862 lines), the raw-prompt field the Mac memory
  `rule-promoter-poisoned-claude-md` already names.

## 2026-10-05 radar sweep follow-ups

Digest: `~/.claude/research/radar-2026-10-05.md`. Same constraint as the last
three sweeps: `bash`, `git` and script execution were gated, so nothing below
that was built has been run.

- [ ] 🟡 **The 51 revert records the edit signal does not cover.** 22 restore a
  file edited in an EARLIER tool call, then re-run the tests (a probe split
  across calls — needs the shadow's write time vs the last user turn, not the
  command text); 14 bare "restore and confirm clean" commands; 5 `git restore
  --staged` without `--worktree`/`-W`, which change no file and should not
  match `REVERT_PATTERNS` at all (small: exclude in `rd_is_revert_segment` and
  the top-level match, with a test).
- [ ] 🟡 **The compaction note's queued "owner's last words" must keep role
  provenance (radar 2026-11-02).** Compaction Laundering (arXiv:2610.29869,
  2026-10-21) shows the risk. Harnesses that flatten turns into text labels let
  "an attacker who controls anything the agent reads … forge a user turn that
  survives compaction as a genuine instruction".
  - It worked 87-100% of the time on five flattening harnesses and 0% on four
    role-typed ones.
  - The radar 2026-10-26 item (branch `radar/2026-10-26`) proposes putting the
    owner's recent messages verbatim into `.claude/compact-state.md`.
  - Requirements:
    - Take them only from typed transcript records: `type=="user"`, string
      content, not `isMeta`, not a tool result.
    - Escape anything that looks like a role label.
    - Never take them from text the agent read.
  - Same family: `session-context.sh` lifts the first open `TODO.md` line into
    hook context ("Next TODO"). The trust-region paper (arXiv:2610.38867) finds
    an injection in "a README or TODO file" is followed "2.6 times more often"
    than the same text in code.
  - The precedent is still Hookify (2026-10-05): the directory trust dialog is
    the boundary. So the TODO line is a watch item, not a gap.
- [ ] 🟡 **Repeated agent procedures never become scripts (radar 2026-11-02).**
  The owner asked twice in two days:
  - 10-31, docforensics: "做成这个小工具…而不是每次都靠Agent单独做" ("make this
    into a small tool… rather than relying on an agent each time").
  - 11-01, server-infra: Halo's workflow should become a tool, because
    "不应该用AI操控浏览器处理的…速度慢…稳定性没法保证" ("it shouldn't be handled
    by AI driving a browser… slow… stability can't be guaranteed").

  What we have and lack:
  - `prompt-tracker` notices a re-typed user brief.
  - Nothing notices the agent re-running the same multi-step tool sequence
    across sessions.
  - Field mechanism: SKILL-DISCO (arXiv:2606.26669) distills recurring trace
    subgraphs into "callable, executable, and verifiable procedural skills".
  - Its caution is arXiv:2610.34938 (`\retro`): "18 of 43 lint-related proposals
    recommended a practice regardless of what had happened". Of seven testable
    changes, "four showed no reduction".

  So any miner needs a with/without check before it proposes a script. First
  slice, read-only: cluster `Bash` command shapes per project across sessions,
  and list the sequences seen in 3+ sessions.
- [ ] 🔵 **Four hook libs point shellcheck at a path that does not exist.**
  `configs/hooks/lib/domain-detect.sh`, `force-push-walk.sh`,
  `guard-shared-checkout.sh` and `typecheck.sh` carry `# shellcheck
  source=SCRIPTDIR/lib/clade-git.sh`; from `lib/` it should read
  `SCRIPTDIR/clade-git.sh`, as `repo-key.sh` does.
## 2026-09-23 artifact standard follow-ups (PR feat/artifact-skill)

Study: [docs/research/2026-09-23-artifact-standard.md](docs/research/2026-09-23-artifact-standard.md).
Shipped: `/artifact` skill + references, `configs/scripts/artifact-lint.py`
(24 checks, `--survey`, `--self-test` with 19 pinned mutations),
`configs/rules/artifact.md`, `/landscape` pointer, the internal exemplar page.

- [ ] Confirm the publisher fix is LIVE, not only merged: a smoke page
      submitted without a doctype was still served without one right after the
      merge, so the live checkout had not pulled. Re-run
      `artifact-lint.py --survey` once it has and confirm the failure share
      drops below 5%.
- [ ] Run `artifact-lint.py` in the publish path as a non-blocking WARN so a
      page learns its findings at publish time, not in an audit.
- [ ] Work-log template: 93 of 106 hub work-logs lack the four-label header,
      now ordered Human TODO · Blockers · Now · Goal (it was Goal · Now · Human
      TODO · Blockers until 2026-11-22); ship the header in the protocol's page
      template.
- [ ] Measure reading, not only structure: page-level reads from the hub's
      access logs, so "legible at a glance" becomes a behaviour, not a claim.
- [x] Ship `/artifact` natively in the Codex plugin: today it sits in the
      `specialized-opt-in-workflows` exclusion because its prompt leans on the
      Claude-bundled `dataviz` / `artifact-diagramming` skills and on
      `~/.claude/scripts/artifact-lint.py`; a native version bundles the lint
      the way `/green` bundles `ci-local.py` and inlines the figure rules.
      Verified 2026-12-13. #111 ships the native skill, figure reference
      and lint scripts. The isolated plugin test in `test_codex_plugin.py`
      runs them without a Claude installation.

## 2026-10-03 plugin validator pin follow-up

- [ ] 🟡 **Resolve the plugin-root CLAUDE.md warning, then unpin the validator.**
      `.github/workflows/validate-plugin.yml` installs Claude Code CLI 2.1.287
      because 2.1.288+ warns "CLAUDE.md at the plugin root is not loaded as
      project context" and `--strict` fails on it. The marketplace entry's
      `source` is `./`, so the repository's own development CLAUDE.md sits at the
      plugin root. Options: move the development context to `.claude/CLAUDE.md`
      (every script and doc that names `CLAUDE.md` moves with it, including
      `check-ci-checklist.py`), or give the plugin its own source directory.
      Done when `claude plugin validate . --strict` exits 0 on the newest CLI and
      the pin is bumped.

## 2026-10-03 local-gate findings (from the conversation-mode delivery)

- [x] 🟡 **`ci-local.py` runs a workflow's global installs on the developer's
      machine.** Forcing the Linux jobs on macOS ran `validate-plugin.yml`'s
      `npm install -g @anthropic-ai/claude-code`, which created a second,
      global `claude` under `/opt/homebrew` that nobody asked for (removed by
      hand). A step that installs into global state should be skipped with a
      reason, or redirected into a throwaway prefix, the way `actions/setup-python`
      is already replaced by a cached venv.
      Verified 2026-12-13. #278 gives ordinary installs a disposable prefix
      per job. Explicit prefixes and nvm can still change host state. The
      separate item “Two nvm shapes” tracks the remaining detection gaps.

- [ ] 🟢 **`tests/test-correction-pairing.sh:285` fails on macOS only.** It
      compares `ls … | wc -l` to `"1"`; BSD `wc` pads with spaces, so the suite
      reports 1 failure on every Mac and none on Linux. Trim the count
      (`| tr -d ' '`) like the rest of the file does.

## 2026-10-10 radar sweep follow-ups

Digest: `~/.claude/research/radar-2026-10-10.md`. Lane A live (6 probe
families), Lane B re-read done (Anthropic harness piece unchanged), Lane C
quiet. Built this run: `/incident` agent-caused-incident fields
(`configs/skills/incident/prompt.md`, synced to both deploy copies).
Queued below: what was not built and why.

- [ ] 🟡 **Co-installed skill conflict ("One Skill Too Many",
  arXiv:2610.11647, 2026-10-08).** Empirical: ~1 in 4 installed skills has a
  same-job rival; substitution between rivals is decided at the FIRST skill
  read; install location (not listing order) decides which runs; a pre-tool
  hook at first read restores fidelity. We carry ~150 skills and our only
  instrument is lexical: `test_routing_eval.py` DISAMBIGUATION_RANK1. Cheapest
  slice: build a rivalry index over installed skills' descriptions (pairs
  above a similarity threshold), then a PreToolUse hook on the Skill tool that
  warns when the invoked skill has a known rival. Needs a calibration pass on
  the installed set before it can gate; read the paper first to check the
  hook's exact intervention shape.
- [ ] 🟡 **Permission-minimality testing (Aletheia, 2026-09-30).** Method:
  convert rule-requested authorities into typed permissions, rerun the task
  with one permission removed at a time; tests still passing means the
  permission was never needed (found all 314 AIShellJack inputs). Applies to
  our own surface — `templates/settings.json` permissions and guardian rules
  accrete, nothing ever removes one. Not built: needs a deterministic
  rerun-the-task harness, which is the expensive half.
- [ ] 🟡 **Verify evidence bundles sit outside worker-writable zones.**
  Adversa's October digest reports harnesses (Claude Code, Codex, Antigravity,
  OpenCode, Grok Build) let agents delete their own execution traces, and
  frontier models do it unprompted — "logs the agent can write are not
  evidence". Our evidence bundle is digest-chained by design (ledger
  2026-08-15), but nobody has checked whether the chain anchor is writable by
  the worker it records. Check: can a loop worker delete or rewrite its own
  `logs/loop/` evidence without breaking the chain verification somewhere a
  worker cannot touch?

## 2026-10-12 radar sweep follow-ups

Digest: `~/.claude/research/radar-2026-10-12.md`. Weekly cron run; `bash`,
`git` and file writes outside `$HOME`/repo were gated, `python3 -c` and `jq`
ran. The 2026-10-05 🔴 ("radar's fixes never land") is CLOSED: the reflog shows
the backlog committed and rebased onto `origin/main` on 2026-10-10. Built this
run without being able to run it: the same-command-edit probe signal, verified
and landed 2026-10-16 in #124 (item under 2026-10-05 above). This run's
uncommitted edits sat in the checkout of an unrelated branch for four days. Queued here:

- [ ] 🟠 **`rule-effectiveness.sh` cannot fire — the domain vocabularies are
  disjoint.** `correction-detector.sh:304-320` records a miss only for a
  `rules.md` rule whose domain EQUALS the correction's `$DOMAIN`. `$DOMAIN`
  comes from `domain-detect.sh`'s 13 fixed values (frontend, backend, ml, cli,
  …, unknown); rules are written with free-form topical domains. Measured
  2026-10-12 on the author's machine: 681 rules across 58 `rules.md` files, 224
  distinct domains, 0 in common. `~/.claude/corrections/rule-effectiveness.json`
  is `{}`, mtime 2026-04-15. The hit side has the mirror-image defect:
  `session-scorecard.sh:118-126` records a HIT for every rule whose domain had
  no correction this session — with disjoint vocabularies, every rule, every
  run, so were it running, every rule would read as effective. It runs only
  from `/sync`; `scorecards.jsonl` was last written 2026-03-19. `/audit` (prompt.md:34,
  65, 69), `/generate-hook` (prompt.md:16) and `/radar` all read that file as
  evidence of which rules keep failing — they have been reading an empty
  instrument. Not built because the match criterion is a design choice: (a)
  word-overlap above a threshold with the domain gate dropped, (b) stamp each
  rule with the detector's domain when it is written, or (c) match on
  root-cause (`premature-action`, `inaccurate-self-reporting` …), the one
  vocabulary both sides already share. Whichever is chosen, its first test is a
  mutation: with the gate as it is today, the test must be red.
  **2026-11-07:** cross-reference from § 2026-11-07 housekeeping audit:
  `rule-effectiveness.json` remains `{}`, with mtime 2026-04-15.
  `session-scorecard.sh` is not "wired nowhere": the `/sync` prompt still runs it
  (`configs/skills/sync/prompt.md:101`), while `configs/skills/sync/SKILL.md` no
  longer mentions it; `scorecards.jsonl` has not been written since 2026-03-19
  (its mtime). The separate auto-audit promotion versus `/audit` scheduling
  decision stays in that section.
- [ ] 🟡 **Promoted rules have no half-life.** 93 `[auto-promoted …]` lines in
  the global `~/.claude/CLAUDE.md` (462 lines). `/audit` retires a promoted rule
  only when a hook takes it over; `auto-audit.sh` archives `rules.md` lines
  after 60 days but never touches a promoted one. Osmani, "Audit your Agent
  files" (2026-08-27): "Your coding agent's configuration has a half-life";
  Anthropic removed "more than 80% of [the Claude 5] system prompt with no
  measurable loss"; his ablation is to rerun a task with the local layer
  removed. DBNT (pypi `dbnt`) decays rule confidence with a 90-day half-life
  unless revalidated. Shape still open (it needs a cheap, re-runnable ablation
  harness), so this is a BRAINSTORM-grade item. Note the counter-evidence
  Clade already cites: arXiv:2605.10039 found no detectable effect from file
  size or position.
  **2026-10-18:** the count is no longer 93. The global file's promoted rules
  were consolidated by hand into 9,997 chars of one-line principles (73,577 →
  38,458 chars for the whole file; full text in
  `~/.claude/corrections/promoted-archive.md`). Since #134, `auto-audit.sh`
  refuses any promotion past a 40,000-byte budget. That caps growth, but it is
  still not a half-life: nothing re-validates a rule that is already in.
  **2026-11-14:** the ablation now has a shape, from Anthropic and OpenAI's own
  method (one component at a time, re-run the same evals; a radical cut lost
  performance and hid what was load-bearing). Replay set: the 8 known-answer
  fixes the queued model-tier A/B already uses
  (`docs/research/2026-10-23-workflow-effort-and-reader-ab.md`). Arms: the full
  layer, then minus one group at a time: the auto-promoted rules (10,670 chars in
  the project CLAUDE.md, 9,902 in the global one), the context-injecting hooks,
  the Stop prompt hook. Retire only past the preset floor (two net solves,
  ledgered 2026-11-05). Opt-in spend. The global file has grown back from 38,458
  to 45,907 chars since the consolidation: lessons are still added faster than
  they are retired. See `docs/research/2026-11-14-harness-weight.md`.
  **2026-11-26:** the plan has no Codex arm. `configs/CODEX_AGENTS.md` is 9,804
  chars and the installed `~/.codex/AGENTS.md` 12,789 bytes, and arXiv:2611.27112
  ("Markdown Is Not a Firewall", 2026-11-20) found one 278-word rules file cut
  Codex CLI's hidden-test pass rate from 99.0% to 67.7% over its 36 steps on 12
  small repositories (one study; two of the rules clashed with the tasks by
  design). Add the arm: the same tasks under `codex exec` in a copied
  `CODEX_HOME`, with the installed AGENTS.md and with an empty one, after an A/A
  calibration. Opt-in spend, like the Claude Code arms.

## 2026-10-19 radar sweep follow-ups

Digest: `~/.claude/research/radar-2026-10-19.md`. Weekly cron run. As on
10-12, `bash`, `bash -n`, `git` and every test run needed approval nobody was
present to give; `grep`, `jq` and `stat` ran, so every count below was
computed. New instrument this run: Claude Code writes a
`hook_non_blocking_error` attachment into the transcript whenever it rejects a
hook's output. Tallied over every transcript on the author's machine, it
exposed two hooks that have delivered nothing (the command is now in
`configs/skills/radar/SKILL.md`, Lane C).

- [ ] 🟡 **The two guardians still disagree on 160 of 20,111 real commands,
  all outside force push.** This is down from 192; the 2026-10-20 force-push
  walk fixed 33 and introduced none of its own. What remains is older:
  - the Codex mirror has no self-killing `pkill -f` rule (48);
  - the two split `rm` statements differently around newlines and heredoc
    bodies (59 where only the mirror blocks, 35 where only it rewrites, plus
    smaller sets).

  Fix: move the rm and pkill statement detection onto the same quote- and
  heredoc-aware walk, in both guardians. Measure by replaying the same 20,111
  commands; the extraction recipe is in this item's commit.
- [ ] 🟡 **What the force-push walk still cannot see.** Measured on the fixed
  hooks, both guardians alike.
  - A push whose command or ref comes from a variable, a function or an
    alias defined in the same command: `p=push; git $p -f origin main`,
    `g() { git "$@"; }; g push -f origin main`, and in zsh an alias defined
    on an earlier line. Also a git alias or `GIT_CONFIG_*` setting made
    outside the command, or in a file `-c include.path=` names.
  - Wrappers that run a string other than `bash -c`, `eval`, `ssh` and
    `su -c`: `watch`, `script -c`, `flock -c`, `env -S`.
  - What a program prints into a shell (`… | bash`, and in zsh every
    `cmd | sh <<EOF`, which feeds both) is matched as text only.
  - dash has no `((`, `$[ ]` or `$'…'`: it reads `((` as two subshells,
    `$[1<<2]` as a word and a heredoc, and `$'…'` as `$` and a plain quoted
    string. The walk reads all three as bash and zsh do, which matters only
    for a string dash runs (`sh -c '…'` where sh is dash). Every miss the
    grammar fuzz found on the final code was one of these dash readings.
  - Brace expansion builds words the walk takes literally. `{git,push}
    --force origin main`, `git {push,} -f origin main` and `git push {-f,}
    origin main` are allowed, and `git push -f origin {main,}` is rewritten
    to a `--force-with-lease` push to main, under bash and zsh. None of the
    1,163 `git … push` commands in the transcript replay uses a brace. Fix:
    walk the brace-expanded reading too, block-only, as for the `$$` readings.
  - A `cd` is taken to leave main whenever it may have run: `cd src && git
    push --force` from a subdirectory of the same checkout, `cd /nonexistent;
    git push --force`, `false && cd /tmp; git push --force` and `if false;
    then cd /tmp; fi; git push --force` are rewritten to
    `--force-with-lease`, which still rewrites main. So is a ref that
    `xargs -I{}` fills in (`echo main | xargs -I{} git push -f origin {}`).
    Fix: resolve a literal cd target against the session cwd and read its
    branch, and count a cd only when it surely ran.
  - zsh reads an unquoted `(` inside a word as a glob group that runs past
    blanks, newlines and `#` to the next `;` or `&`: `echo \$(`, then
    `echo # & git push -f` on the next line, runs the push in zsh (bash
    rejects it), while the walk reads the `#` as a comment.
  - The subagent-wait awk still reads `$'…'` as plain single quotes and an
    unquoted arithmetic `<<` as a heredoc, and leaves a quoted `$( … )`
    unread, so `echo $'it\'s'; sleep 600` loses its warning. Warn-only, so a
    missed warning, not a missed block.
- [ ] 🟡 **A batch worker that times out loses a patch that may already pass.**
  `run-tasks-parallel.sh:376-409`: on exit 124 the next attempt runs `git
  checkout . && git clean -fd`, and after the last attempt the task is
  PERMANENTLY FAILED. The worktree is never checked. Field data ("Harness or
  Model?", arXiv:2609.11987): 22 of 81 runs cancelled at the wall-clock ceiling
  had already produced a passing patch. The batch runner has no per-task
  verifier to check with (no `verify` field), so adding one is the design step;
  the shadow checkpoint repo already preserves the state to check.
- [ ] 🔵 **Redirect-written mutation probes still file as rejections.**
  `rd_mutates_reverted_path` (`revert-detector.sh:270-297`) knows in-place
  sed/perl/ruby, `python3 -c` and interpreter heredocs. It does not know `git
  show REV:f > f; <tests>; git checkout -- f` or `echo … >> f`. A jq replay over
  the whole `history.jsonl` finds 4 such records (2 in the 10-12 → 10-19 window,
  one carrying a false `reverted_files`). The fix is to treat a `>`/`>>`/`tee`
  whose target basename equals a reverted path as an edit. It is small, but not
  built: the frequency is low and this run could not run the suite.
  **Built 2026-10-26 on branch `radar/2026-10-26`, pending review** (see the
  2026-10-26 section): the target must be the reverted PATH, not just its
  basename, because `git show HEAD:src/app.py > /tmp/app.py` is a backup.

## 2026-10-22 Workflow efficiency audit follow-ups

Audit of every Workflow run still on disk on aries: **316 runs, 3,646 agents,
218,031 API calls, 2026-09-22 → 2026-10-22, both profiles** (older transcripts
are purged by Claude Code's 30-day `cleanupPeriodDays` default). 40-agent audit
workflow `wf_5a4854b2-6a4`: 12 worst runs diagnosed one by one, 6 dimensions,
one adversarial verifier per diagnosis and per dimension, then a completeness
critic and 3 gap-fillers. Raw data, per-agent work and the preprocessing script:
`~/.claude/research/workflow-audit-2026-10-22/` (private, outside the repo).
Money figures are **list-price equivalents at Opus 5.5 rates, per API call:
$20,252 total**. The account is on a subscription, so the real currency is quota
(see Q-items), not dollars. Levers overlap; do not add their percentages.

Verdict: the biggest wall-clock sink is NOT script shape. Of 367 h of parallel
makespan, 35.6% is deliberate one-agent stages and only 17.3% is stragglers;
38% of serial-stage time is agents sleeping on external jobs. The cheap wins are
(1) fix the instrument, which misdiagnoses half the runs it flags and double
counts tokens; (2) stop foreground waits from expiring the 5-minute subagent
cache; (3) stop failing silently (usage-limit nulls, truncated handoffs,
placeholder args); (4) a lean agent type for read-only roles. Effort and model
tiering are real but unmeasured. Each needs a paired A/B before rollout.

### Instrument — `configs/scripts/workflow-scorecard.py`

- [x] 🟡 **The guidance's figures can no longer be re-derived and have drifted.** DONE 2026-10-24 (ledger seeded: the 343-row seed copied unchanged to the owner's default ledger path, md5 591621ef…, and `--ledger-summary --recorded-before 2026-10-24T03:34Z` reproduces every figure below) — `workflow-scorecard.py --ledger [PATH]` (default `$CLAUDE_CONFIG_DIR`, else `~/.claude`, `/workflow-scorecard/runs.jsonl`; code in `scorecard_ledger.py`; the scan also reads that config dir's own `projects/`) appends one row per END of a finished run (the last launch's terminal task-notification in the lead transcript, else 24 h with no change), per API call, without `agent_rows`, append-only under a lock, keyed by run id and `ended_at`: a run resumed under its run id that ends again gets a new row (5 of 358 run ids on this host were launched twice), and a reader takes the last row per run id. `--ledger-summary [PATH] [--recorded-before WHEN]` reads it back into the quoted figures. Restated at every site from a ledger of the 343 finished runs on disk at 2026-10-24 03:33 UTC, as `--ledger-summary --recorded-before 2026-10-24T03:34Z` prints them: 285 parallel runs started 2026-09-22 → 10-24 UTC (4,038 agents, 394 h, both profiles), 52.4% single-agent = 35.5% serial + 16.9% outlived, 108 of 285 outlived ≥ 15% (201 on the merged tail), 109 of 285 under 55% util. The 110-/10-agent pair is marked historical (2026-09-02) in the research doc and dropped from the guidance; `configs/CLAUDE.md` net −76 chars; "one account" corrected to two profiles; `check-asserted-numbers.py` tracks `workflow-runs` / `agent-hours` / `makespan-share` (underived: the ledger is the owner's, not CI's). Remaining operational step: nothing appends to the ledger yet — run `--ledger` weekly under ONE profile with `--since` ≥ 7 (scheduling is the owner's call).
  "89 runs / 1,777 agents / 45%" and "110-agent pipeline, 0% tail" came from
  transcripts purged after 30 days, and no ledger kept them. Today's population
  gives 52.9% single-agent (35.6% serial + 17.3% outlived), and 70.5% of runs are
  flagged (was 61.8%). Add `--ledger PATH` (default
  `~/.claude/workflow-scorecard/runs.jsonl`): one per-call-deduplicated row per
  run_id, append-only. Then restate or delete the figures at every site, in one
  commit: `CLAUDE.md:150-154`, `:800-806`, `:812`, `:825`;
  `configs/CLAUDE.md:213-219` (then `./install.sh` for `~/.claude/CLAUDE.md`);
  `docs/research/2026-09-02-agent-orchestration-efficiency.md:7-8`, `:121`;
  `docs/research/README.md:74`; and `docs/configuration.md:159-161` if it still
  quotes them. Add the figures to `check-asserted-numbers.py`'s patterns.
  - [ ] Owner: schedule the run ledger. Nothing has appended to it since the
    2026-10-24 seed (the weekly radar cron does not run it; checked 2026-11-06),
    and a week left unscheduled loses the rows the 30-day transcript cleanup
    deletes. Pick the one profile that owns it and run
    `workflow-scorecard.py --since 7 --ledger` weekly under it, or drop the ledger.
    Listed in § Needs the owner.
### Speed and cost levers (guidance plus hooks)

- [ ] 🟡 **Foreground waits longer than 5 minutes expire the subagent prompt
  cache.** Subagents get a 5-minute TTL only. 1,459 cache misses follow a gap over
  300 s (median 585 s). They carry 548M of 1,342M cache writes (41%) and cost
  $2,631 of $20,252 (13.0%). 82.5% of that cost follows a Bash `until …; do
  sleep N; done` poll. Waits are 102.7 h, 38% of serial-stage agent time.
  Fix: every blocking wait ≤ 270 s per Bash call (re-check, then sleep again), or
  detach the job and end the agent once its result path is recorded. Put this in
  the workflow guidance and in a warn-only PreToolUse Bash rule in
  `pre-tool-guardian.sh` that fires only when the hook input has `agent_id`.
  Estimated −$2.4k (−12%), or ~0.27 weekly caps a week. Do NOT set a 1-hour
  subagent TTL: the 2x write premium cancels it on quota. — guidance half DONE
  2026-10-23 (`configs/CLAUDE.md` § Adaptive Delegation, "Workflow scripts")
  - [x] Hook half DONE 2026-10-23 — `pre-tool-guardian.sh` warns, never blocks, a
    subagent call (agent_id) whose foreground wait can outlast 270 s within its
    effective timeout, unless the environment sets the subagent TTL to 1 hour.
    Replayed 16,043 of the 224,870 Workflow-subagent Bash calls on this machine
    (2026-09-22 → 10-23; every one with an effective timeout over 270 s plus
    2,000 sampled from the rest): it warned before 1,313 of the 1,655 foreground
    calls that ran past 270 s, with 0 crashes and 0 changed deny/rewrite
    verdicts. For the guidance half, which stays open: the detach must outlive
    the agent (`nohup … &`), since 2.1.283 terminates a synchronous subagent's
    run_in_background jobs at its final response.
### Silent failures (outcome)

- [ ] 🟡 **Usage-limit nulls hide inside "completed" runs.** 90 agents (32
  agent-h) died on usage limits (46 weekly, 44 five-hour). 64 of them were in 16
  runs reported `completed`, and at least one run (`wf_c0717cfa-12b`) shipped a
  judgement whose audit and critic the lead filled in alone.
  `resumeFromRunId` was used on 4 of 324 launches. Fix: guidance that a script
  counts nulls per stage and returns `{incomplete, failed:[labels], resume}`
  instead of feeding nulls downstream. Add a pre-launch quota gate: 7-day ≥ 90%,
  or 5-hour plus projected burn ≥ 100%, means defer or switch account. That gate
  would have deferred 77 of the 82 metered losses. Guidance half DONE
  2026-10-23 (`configs/CLAUDE.md` § Adaptive Delegation, "Workflow scripts").
  - [x] Prerequisite: `claude-usage-watch.py:28-29` read only the primary
    profile. Resolve it from `CLAUDE_CONFIG_DIR` and keep the 5-hour window.
    DONE 2026-10-23 — token, macOS Keychain item and cache now resolve from
    `CLAUDE_CONFIG_DIR` (else `~/.claude`, also when it is empty), the cache
    keeps `five_hour`, and 10 new test cases in `test_claude_usage_watch.py`
    pin it (7 red on the old script; the 3 that stay green pin the `~/.claude`
    fallback and the primary's unsuffixed Keychain item).
  - [x] Gate DONE 2026-10-23 — `configs/hooks/workflow-preflight.sh` (PreToolUse
    `Workflow`) warns at 7-day ≥ 90% or 5-hour ≥ 85% on a reading under 10
    minutes old, after refreshing it with `claude-usage-watch.py --refresh-only`;
    an older reading is ignored, never trusted. The projected-burn variant is
    not built: nothing on disk gives a run's quota cost before it starts.
  - [x] The gate must not trust the cache's age (DONE, above). With `--statusline-input` and a
    usable `rate_limits` payload (the normal status-line case),
    `claude-usage-watch.py` neither reads nor writes `usage-watch-cache.json`,
    so a profile's cache can be arbitrarily old. Reject a cache whose `_at` is
    older than about 5 minutes, or refresh it by running the script without
    `--statusline-input`.
  - [ ] An account swap inside one profile (a re-login to another account) can
    still show the previous account's reading: up to 5 minutes from the fresh
    cache, up to 7 days from the stale fallback when the API is down. The cache
    records no account. Store an account hash with it and drop a mismatch.
  - [ ] Dormant layer, same blind spot: `orchestrator/server.py` reads
    `~/.claude/usage-watch-cache.json` (:1131), `stats-cache.json` (:1048) and
    `projects/` (:1077) from fixed paths, ignoring `CLAUDE_CONFIG_DIR`. The
    :1131 reader also expects keys this cache never holds (`usage_pct`,
    `elapsed_pct`, `remaining_days`), so its pace is always 0; a path fix alone
    would not make it correct.
## 2026-10-23 committer push-target follow-ups

Found while fixing committer's push target (it used to push a worktree branch
to a differently named upstream such as `origin/main`). Not built in that fix:

- [ ] 🟡 **A local gate is red whenever the gate host's installed kit differs
  from the tree's loop and run-tasks scripts.** `tests/test-loop-env.sh` suite 13
  compares 13 of those scripts with the host's installed `~/.claude/scripts` and
  skips only when no kit is installed, as on a hosted runner. So a PR that
  changes one fails as "deployed … DIFFERS from source" (#270's first gate on
  castor, 2 of 232), and so does any head whose base is newer than the host's
  kit (#278's merge head, 5 of 241, after main gained #269 and #270). #269,
  #270 and #278 were re-gated with `--clean-home`. Make the parity check opt-in
  (an install check, not a tree check), or skip it when the checkout is not the
  installed source.
## 2026-11-05 context policy follow-ups

Shipped in #175 (squash `1a3fdd6`) as one opt-in PR: `configs/context-policy.json`
(`autoCompactWindow` 350000, `enabled_by_default: false`), `configs/scripts/context-policy.py`
(its self-test controls in `configs/scripts/context_policy_selftest.py`), the retract step in
`uninstall.sh`,
`install.sh` §8d with `--context-policy` / `--no-context-policy` / `CLADE_CONTEXT_POLICY`,
`tests/test-context-policy-install.sh`, and [the docs](docs/configuration.md#context-window-policy).
The value comes from a fixed-behaviour replay (30 days to 2026-11-05, aries, both profiles,
224 main + 5,891 subagent threads): cost MEDIUM-HIGH, quota MEDIUM, quality LOW-MEDIUM.
"No performance loss" is not shown yet; the trial below is how it gets shown or refuted.

**Rollout state, 2026-11-05 (pick up from here).**
- Enabled on aries at 2026-11-05T21:56:10Z with `./install.sh --context-policy`: settings.json
  holds `autoCompactWindow: 350000`, owner `clade`, choice `in` (`context-policy.py status`).
  The second profile on that host shares the same settings.json, so it is enabled there too.
- Baseline frozen BEFORE enabling, outside the repo:
  `~/.local/share/clade/context-policy-baseline-2026-11-05/` on aries — the 6,883 transcripts of
  the 30 days (`transcripts-30d.tar.zst`, 4.2 GB, `zstd -t` clean), their file list, and every
  research report and script under `research/` (`research/r2/decision.md` is the decision;
  `sweet_sim.py`, `quota_weight.py` and `local_quality.py` regenerate the numbers).
- **It reaches new sessions only** (docs/configuration.md#context-window-policy): 2.1.283 reads
  the key once at session start. The 13 sessions running at enable time (started 10-26 → 11-05)
  keep compacting near 967K until restarted or given `/autocompact 350k`. The trial's
  "after" population is therefore sessions started after 2026-11-05T21:56:10Z (or after a
  `/autocompact 350k`), not every turn after that instant.

- [ ] 🟡 **Run the measured trial on aries, then decide the default.** Baseline frozen and
  the policy enabled on 2026-11-05 (rollout state above), so evaluate no earlier than
  2026-11-12, counting only sessions started after the enable. 7 days minimum, 14 if
  any confidence interval spans a threshold. Expected volume: about 56 main and 264
  subagent compactions a week (241 and 1,130 per 30 days in the simulation), preTokens
  near 317K. Proxies and rollback thresholds — the thresholds are proposals, not
  measurements:
  1. Post-compaction tool-error excess, 30 turns after vs before, paired. Baseline
     +2.10 pp [+0.49, +4.02], n = 23. Roll back if the trial mean is above +4.0 pp
     with at least 30 events.
  2. Same-file re-read within 20 turns after a compaction, and identical calls
     re-done (baseline 1 in 708). Roll back if either reaches 2× baseline.
  3. Owner corrections per 100 owner messages (correction-detector, precision
     57–66%; hand-label every flagged message plus about 30 unflagged). Roll back if
     above the baseline's Wilson 95% upper bound AND at least 2 are labelled "lost
     context".
  4. Session fixed-effects slopes. Roll back if tool misuse rises more than
     +0.11 pp per 900K, or the tool-error slope turns positive.
  5. Esc interrupts per 100 turns. Roll back if beyond Poisson noise.
  6. Direct test, the only one that sees silent errors: 15–20 paired long-horizon
     known-answer tasks, per-launch `--autocompact 350k` vs the default on the same
     commit, graded blind. Roll back on 2 or more extra failures out of 20, or a pass
     rate 10 pp or more lower.
  7. Realised saving: main input volume per session (simulated −52%) and 5-hour
     quota per unit of work. Not a quality rollback: below a 25% saving the premise
     failed, so re-decide.
  8. Exploratory, NOT a rollback threshold: context inertia (Breunig, *Context
     Inertia*, 2026-10-14 — a model "keeps pursuing [a hypothesis] after the evidence
     says to stop", and compaction "potentially distills what's driving the model's
     hyper-focus"). Edit size and thinking tokens per turn against context tokens,
     before vs after, computed by `context-census.py` (PR 2) once it lands. The
     source's evidence is secondhand and from hours-long autoresearch, not
     interactive coding, so this proxy informs the decision and never triggers a
     rollback. Prior art, not a new proposal: `/loop` already starts a fresh
     supervisor every iteration (`loop-runner.sh`, `node_supervisor` over a context
     rebuilt by `hydrate_context`), and the dormant orchestrator carries
     `loop_context_mode=reset` (`orchestrator/config.py`; a full harness-level reset
     was deferred as needing Anthropic API changes,
     `docs/archive/BRAINSTORM-resolved.md`). Counter-evidence: arXiv:2610.35971 has
     uninterrupted continuation winning in 216 of 224 budget-threshold configurations,
     and in all four settings at the 75k cap (147,002 traces), and predicting a failing
     run within the task at its early 5k–20k-token landmarks scores AUC 0.50 — so short
     tasks are not reset, and no reset is triggered by a predicted failure.

  Rollback is `./install.sh --no-context-policy` or `CLADE_CONTEXT_POLICY=off`,
  which removes only the value Clade owns; per user, `/autocompact auto`.
- [ ] 🟡 **PR 3 — flip `enabled_by_default` to true, only after the trial passes.**
  It then rolls out fleet-wide through `fleet-install.sh`. Update, in the same PR, the
  cases in `tests/test-context-policy-install.sh` that pin "a plain install writes
  nothing" against the shipped policy, and record the trial's numbers in the commit.
- [ ] 🔵 **PR 4 — a lean `wf-analyst` agent type**, after a paired known-answer A/B
  the size of the 2026-10-23 effort A/B. Upper bound on the saving about 5.5B tokens
  (at most 6.7%), an overestimate.
- [ ] 🔵 **PR 5 — an agentType preflight suggestion**, only at 80% precision or
  better on hand-labelled sites; a script-level rule would fire on 407 of 448 scripts.
- [ ] 🔵 **PR 6 — Kimi k3 per-model override**, insert-if-absent
  (`[models."kimi-code/k3".overrides] max_input_size = 350000`, compaction at
  297,500), when Kimi is used again and after a subagent simulation: the override
  also applies to k3 subagents.
- [ ] 🟡 **`/model-research` re-verify step**, kept out of this PR to avoid an
  mcp-package regeneration. Add to `configs/skills/model-research/prompt.md`: run
  `python3 ~/.claude/scripts/context-policy.py status`; when Claude Code is newer than
  `verified_through_cc_version`, re-verify the key's precedence and the trigger
  formula (W − min(maxOut, 20000) − 13000) against
  https://code.claude.com/docs/en/model-config with a throwaway `CLAUDE_CONFIG_DIR`,
  then raise `verified_through_cc_version` — or, if the documented default is at or
  below the cap, set `retire_from_cc_version` — in the same PR. model-research is in
  `mcp-package/skills.list`, so run `configs/scripts/regen-mcp-package.sh` with it.
- [ ] 🔵 **Upgrading Claude Code is an owner decision, not a Clade PR.**
  `DISABLE_AUTOUPDATER=1` on aries has no recorded reason, and Clade neither sets nor
  clears it. If the pin has none, dist-tag `stable` 2.1.311 adds per-model
  `/autocompact` (2.1.288), subagent frontmatter (2.1.296) and idle compaction
  (2.1.299). This change does not need the upgrade: the top-level key behaves the same
  on both. Raise `verified_through_cc_version` only after a live check.
  **2026-11-26:** the host moved to 2.1.331 on 2026-11-23 with
  `DISABLE_AUTOUPDATER=1` still set in every profile and no reason recorded.
  `verified_through_cc_version` is still 2.1.283 (§ 2026-11-26 sweep follow-ups).
- [ ] 🟡 **Re-verify the server-side window tier on every Claude Code upgrade.** In the
  2.1.283 binary the window resolver checks `CLAUDE_CODE_AUTO_COMPACT_WINDOW`, then the
  settings key, then `clientdata` (a per-model window Anthropic sets per account,
  cached in the global config as `autoCompactWindowsCache` and as `rowan_thicket` in
  the client-data cache), then the experiment tier; cc-future.md reads the same order
  in 2.1.318. `context-policy.py` (`server_tuning`) now retracts its value and writes
  none while either cache is a non-empty object, and `status` lists it under
  "shadowed by". That is best-effort: the cache names are undocumented, so a rename
  goes unseen; the experiment tier is not detected; and a custom-OAuth install's
  `.claude-custom-oauth.json` is not read. On each upgrade, check whether the order,
  the cache names and the global-config location (`~/.claude.json`,
  `$CLAUDE_CONFIG_DIR/.claude.json`, the legacy `.config.json`) still hold, and update
  `server_tuning` before raising `verified_through_cc_version` past 2.1.288.
- [ ] 🔵 **Still unverified:** 2.1.318 was read from the binary, never run; whether a
  project-scope `.claude/settings.json` `autoCompactWindow` is honoured; compaction
  latency at 300–350K (the 97 s median was measured only near 967K).
- [ ] 🟢 **Say "new sessions only" where the write happens.** `context-policy.py apply` prints
  `set autoCompactWindow = 350000 …` and nothing about running sessions. Add one line: sessions
  already running keep their window until restarted or given `/autocompact 350k`. Its test in
  `tests/test-context-policy-install.sh` should assert the line on the write path only.

## 2026-11-05 idea-essay sweep follow-ups

Digest (Chinese): `~/.claude/research/essay-sweep-2026-11-05.md`; 81 concepts appended to
`~/.claude/research/known-concepts.md`. An interactive sweep run as one Workflow (47 agents):
8 lanes of practitioner, vendor and critique ESSAYS published 2026-09-01 → 11-05, all
retrieved through TinyFish (62 searches, 91 fetches). arXiv was not swept; weekly /radar covers
it. Of 57 unique candidates, the curator dropped 42, 15 were read in full and mapped onto this
tree, and the gap claims of the top 11 each went to two skeptics, one per lens: "we already
have it" and "the source does not say or support it". The quotes and dates of items 1–4 were
re-fetched and match. The repository facts in items 1–3 were re-checked by hand on 2026-11-05.
Evidence across the set is thin: only Gorokh (one operator), Spolin (one project's activity),
Cursor (production A/B, n not given) and Jain (10 runs per arm) carry numbers.

- [ ] 🟡 **Owner: three decisions left by `keep-sessions.py` (#191).** Listed in full under
  "Not done" in the item above. Time-sensitive: (1) whether to recover the pre-Step-1 records
  by matching `project` and `timestamp` against transcript time spans, a heuristic that can
  pick the wrong session; each day it waits, one more day of transcripts expires. Not
  time-sensitive: (2) re-redacting a kept copy whose source is gone when `redact.py` gains a
  pattern; (3) keeping images and PDF pages, which `redact.py` cannot read.
- [ ] 🔵 **Deferred, M: `/iloop --reset-every N`.** Split out of the context-inertia item above,
  whose S fix shipped without it. A Stop hook cannot clear context, so this needs an external
  driver; the counter-evidence there (arXiv:2610.35971) argues for resetting on a fixed length,
  size or plateau, never on a predicted failure, and not at all for short tasks.
- [x] 🟡 **Harness-usage report and control expiry conditions.** Both units DONE 2026-11-06
  (#192, #186); the memory-sync defect its first run found is fixed in #193. Open for the owner
  only: `doc-align-check.sh`'s retirement (the sub-item below). Zaninotto, *The State Of AI
  Harness Engineering 2026* (Marmelab, 2026-09-24): "give every control an expiry condition,
  and write down the incident it exists for". On this host, 102 of 148 skills were never
  invoked: 80 hub sub-skills, which undercount, and 22 first-party skills. 18 of 35 hook
  headers name no incident (rough grep). Only `context-policy.json` carries `retire_from`.
  - M: `configs/scripts/harness-usage.py`. Per shipped skill and hook, report fires, denies,
    rejections and last-fired from `skillUsage` and the transcript hook attachments, main
    thread only. **DONE 2026-11-06 (feat/harness-usage)**: `--include-subagents`, `--since N`,
    `--ledger` (one row per whole UTC day and scope), `--self-test` whose mutations live in
    `orchestrator/tests/can_fire/harness_usage.py`.
    - Known limits, kept after review (PR #192): a `cleanupPeriodDays` raised from below the
      default 30 is not detected, so days the old value deleted can read as whole; an unmounted
      store whose mount point is an empty directory reads as a profile with no transcripts.
    - Found by its first run, not fixed there: `memory-sync.sh` dies at line 57
      (`FILE_PATH: unbound variable` under `set -u`) on every Bash call that touches a synced
      directory, because only the Write/Edit branch sets `FILE_PATH`. So a synced change made
      through Bash never syncs. 4,916 async failures in 30 days of main-thread transcripts on
      one host, last on 2026-11-06. Fixed in #193 (fix/memory-sync-bash-unbound); #197 then
      matched the profile projects dirs too (the memory-sync item below).
  - [x] S: a `# exists-for: … · retire-when: …` header on each hook, checked by
    `tests/test-hook-provenance.sh` (split out of `tests/test-hooks.sh` for the 1500-line rule).
    DONE 2026-11-06 (docs/hook-provenance-headers): all 35 `configs/hooks/*.sh` carry the line,
    from git archaeology. 10 name a recorded incident; 25 say "no incident recorded (added
    <date> in <sha>)" plus the need they serve. The test checks one well-formed line per hook,
    the cross-check against `settings-hooks.json`, and that every cited sha resolves. It
    refuses a `<…>` placeholder and the `{…}` ones `/generate-hook` emits, and a retire-when
    that rests on zero fires and names no ablation. That last check matches wordings, not
    meaning: a table of 22 phrasings it must refuse ("unused for 90 days", "has not fired",
    "no denials in", "never triggered", "0 hits", "last fired … ago") and 12 near-misses it
    must allow. 16 input mutations turn it red. `docs/configuration.md` "Add a new hook" states
    the line. The M bullet above landed separately (#192).
  - [ ] Owner: retire `doc-align-check.sh`? Its own retire-when condition is already met: it
    is async, so its `systemMessage` reaches nobody. Retiring a hook is the owner's call.
  - Caveats: zero fires never retires a preventive safety control, and only flags it for
    review. A 60-day window needs a ledger because transcripts are deleted at 30 days.
    Invocation is not behaviour change.
- [x] 🔵 **Say how deeply each PR was read, and roll up what could not be verified.** Osmani,
  *The Code Nobody Reads* (2026-09-28); Larson, *Speeding up code review with small-change*
  (2026-10-17) and *adopting verification pattern* (2026-10-30): "That list is your roadmap".
  34 of 34 recent Clade PRs had no reviewer but the author.
  S: `create-pr` emits a fixed-enum `review depth:` line and a `could not verify:` line.
  `/retro` rolls recurring could-not-verify items into the top three.
  DONE 2026-11-06 (feat/pr-review-depth): `Review depth: none | skimmed | read-in-full` and
  `Could not verify: none | <item>; <item>` in the PR template, `/create-pr` §4, `/delivery` §6
  and `/ship`; `configs/scripts/pr-verification-gaps.py` (self-test, 31 mutations) is `/retro`
  Step 2c, report only. Skeptic caveats kept: depth is labelled self-reported and checked against
  forge reviews; a window where no PR states a line reads NOT MEASURED (Clade's 35 PRs in the 14
  days to 2026-11-06 carry neither line yet).
  - [ ] M, not done: split `outcome-scorecard.py`'s kept and fixed-forward rates by review depth.
    Waits until merged PRs carry the line; until then every PR is "missing" and the split is empty.
- [x] 🔵 **Unverified: these leads never got the skeptic pass (rank cap).** All three got a
  verify-first pass on 2026-11-06 and none was refuted. Only Jain (b) is open, queued for the
  owner's quota decision.
  - [x] Anhaia (2026-11-05): agent memory you cannot `git diff`. `sync-link-projects.sh:44`
    matches by basename, so project memories may be missed. DONE 2026-11-06
    (fix/memory-sync-link, #188): the verify-first pass confirmed both claims and found
    three more causes (no leading `-` in its slugs, `((n++))` under `set -e` ending
    the run after one entry, no local → store direction). The linker now adopts real
    memory dirs into the store (verified, original kept, committed), prunes
    provably wrong links and links entries at Claude Code's own slug, in
    `~/.claude/projects`, `$CLAUDE_CONFIG_DIR/projects` and every
    `~/.claude-profiles/*/projects`. Private projects are skipped in every pass,
    the commit follows the store's own `git status`, conflicts persist in
    `~/.claude/.sync-memory-conflicts` (printed by `sync-health.sh`), and a 10 s
    budget keeps it inside the 30 s hook. `tests/test-sync-link-projects.sh`:
    114 cases, 64 red on the old linker, 39 guard mutations each red.
    A `--dry-run` on the author's main host lists 20 adoptions (one of them a
    second copy that will conflict) and 68 prunes across 4 config dirs. It has
    not been run for real there: the first real run is the next session start
    after `./install.sh`. Run the dry-run first.
    Not done, on purpose: the essay's `memory-snapshot.sh` and an /audit memory
    lane (the linker fix was preferred over a second snapshot path). 6 memory dirs
    whose project is gone stay local, because the slug is lossy and no transcript
    survives in any profile. The 15 legacy basename entries are not merged into the
    new `.project-path` entries. A path spelled with different case on two hosts
    gets one entry per spelling.
  - [ ] Jain, *Are Harnesses Worth the Cost?* (martinfowler.com, 2026-10-13): a model-tier A/B for
    implement stages, extending the 10-23 effort A/B. Verify-first pass 2026-11-06: neither
    claim refuted. `bounded-implementer.md` said nothing about its verifier being read-only, and
    the ledger's 239,334 Workflow API calls were 98.2% Opus 5.5 with no implement stage ever
    measured at another tier.
    - [x] (a) DONE 2026-11-06 (docs/bounded-implementer-readonly, #187): `bounded-implementer` and its
      Codex twin `clade_cheap_worker` now treat the verifier, the tests it runs and their
      fixtures as read-only, add test cases without weakening existing ones, and report a wrong
      verifier instead of editing it; both descriptions tell the lead so.
      `test_native_delegation_agents.py` reads all three copies the runtimes load. It is an
      instruction, not a control: nothing blocks the write, and a path guard like wf-reader's
      would need the lead to hand the hook the verifier's paths.
    - [ ] (b) QUEUED, waiting on the owner's quota decision. Nothing has run, because the A/B
      spends subscription quota. Protocol and harness:
      `docs/research/2026-10-23-workflow-effort-and-reader-ab.md` § "Queued: model tier for
      implement stages". It replays 8 merged fixes with known answers, each repairing files its
      parent already has, checked red at the parent and green with only the fix's owned files
      (review replaced two tasks whose fix created its owned file). The arms are Opus 5.5
      xhigh, Sonnet 5 medium (the bounded-implementer pin) and Opus 5.5 medium; Haiku is out on
      the 200k window. The deterministic grader runs the verifier on the pristine base plus
      only the agent's owned files, so no edited test, conftest or helper reaches it, and
      `leaks.py` flags any call that reaches outside the agent's own cell, the bare root `/`
      included; `test_model_tier_ab_harness.py` covers all three scripts. List-price
      estimate: pilot (3 agents) $9–18, minimum (36) $103–210, full
      (72) $207–420. It is framed on quality, not cost: the DONE 2026-10-23 effort item rates
      model switching a small cost lever. Decide: approve the pilot, then the minimum or full
      design, or drop it.
  - [x] LangChain, *Agents Are Going Async* (2026-11-05): `codex-orchestrate` has no recorded pgid
    for cancel and never uses `codex exec resume`. DONE 2026-11-06 (docs/codex-orchestrate-steer, #184):
    both claims survived the verify-first pass; the skill gained § Steer, cancel, follow up
    (dispatch records the wrapper's pid, cancel signals its whole session, resume takes `-C` and
    every flag again), pinned by `test_codex_orchestrate_recipes.py`. Still open: no check
    reached a model, because the checking Codex profile was logged out, so recall after resume
    is unobserved and the research row's "~4x tokens" stays unmeasured.
    - [ ] Owner: log the checking Codex profile back in. Until then no
      `codex-orchestrate` resume check reaches a model. Listed in § Needs the owner.
- [ ] 🔵 **Owner: the two macOS hosts of the local fleet list are not on the 2026-11-06
  kit.** `fleet-install.sh --apply` brought both Linux hosts to 4389fdb (VERIFIED).
  One macOS host asks for Touch ID on every connection, so it needs the owner at the
  machine; the other has no checkout at the path the fleet list gives. Until then the
  sweep's shell changes (`loop_holdout.sh`, `memory-sync.sh`, `sync-link-projects.sh`)
  have not run on bash 3.2: after the install there, run `bash tests/test-loop.sh`,
  `bash tests/test-hooks.sh` and `bash tests/test-sync-link-projects.sh`. Listed in
  § Needs the owner.

## 2026-11-07 housekeeping audit — memory, rules, TODO

The owner asked whether the parts that keep a project running — project memory,
the correction rules, TODO.md — still have room to improve, whether they work,
and what recent research says. Measured on aries on 2026-11-07: `harness-usage.py
--since 30`, the sync store's git state, a scan of 593 main-thread transcripts
(30 days), 7 TinyFish searches + 10 fetches (ledgered in
`~/.claude/research/known-concepts.md`, § Run 2026-11-07) and the Claude Code
docs/changelog through the claude-code-guide agent. Verdict: the three loops run
(rule-injector 445 fires, correction-detector 91, 163 sessions read a memory file
beyond the index — not re-derivable on 2026-11-09, see below — auto-audit ran 11-04), but every push had been REFUSED since
2026-09-19 (49 days, the interval in which nothing aries wrote left the machine),
there had been no aries commit in the store since 2026-09-26 (42 days), and the
store had been unmergeable since 2026-10-05 (33 days). Nothing in the health
check could see it. The state was repaired by hand the same day; the 12 open
items below include the code that keeps the next failure from being silent.

**Repaired by hand on 2026-11-07 (host state in the sync store, no repository change):**

- The dotfiles sync store (`~/shared-nfs/claude-dotfiles`, the third remote) had no
  commit from aries since 2026-09-26 (42 days to 2026-11-07) and sat from
  2026-10-05 16:52 (33 days to 2026-11-07) in an unresolved
  `pull --rebase --autostash` pop: three unmerged paths (`corrections/stats.json`,
  `hooks/correction-detector.sh`, `memory/.sync-cooldown.json`) and one `autostash`
  entry, so `git commit` was impossible. Independently, since 2026-09-19 (49 days
  to 2026-11-07), every `sync-push` run was REFUSED (244 log lines): its marker
  scan, `git ls-files -mo --exclude-standard`, matched the self-heal's own
  `stats.json.corrupt.*` backups, which carry markers by construction.
  Consequences: 36+ Mac commits never reached aries; nothing aries wrote left the
  machine during those 49 days (`rules.md`, `rules-archive.md`,
  `cross-project-rules.jsonl` and hooks never reached the remote);
  all 19 project-memory directories adopted on 2026-11-06 were untracked (no
  history, no backup — the property the 11-06 fix was for); `memory-sync.sh`
  spawned a failing push 4,954 times in 30 days (every fire "rejected" in
  harness-usage). Repair: the working tree was taken as the resolution (no
  markers; the hook byte-identical to `configs/hooks/`), the stash dropped after
  checking every line it held was present, `*.corrupt.*` and `skills/.trash/`
  ignored in the store, the two tracked `.corrupt` files untracked, then the
  regular `sync-push.sh` committed, hit the expected conflict, merged `-X ours`
  with the union attributes keeping every Mac-side line (0 dropped on the four
  append-only files; 8 rules the Mac had learned came in) and pushed. 215
  `skills/.trash/` files the Mac had committed were untracked in a second commit.
  Backup: store branch `backup/aries-pre-repair-20261107` plus a tarball of
  `corrections/`, `projects-memory/`, `memory/` in the session scratchpad.
- docforensics memory under the main1 profile was a fork: 80 local files against
  the store's 46 (the 11-06 adoption took a poorer profile's copy; both sides were
  then edited daily). Union-merged to 92 files and a 92-entry index; the one file
  edited on both sides (`internal-trustable.md`) kept the newer store text with the
  five 11-03 paragraphs appended under a dated merge note; main1 relinked to the
  store; the original kept beside it as `memory.pre-sync-20261107`. The
  session-start conflict warning is gone.
- Clade memory written on the Mac lands in `projects-memory/shenxingy-Clade` (its
  path slug) and never loaded here — including a feedback memory from 2026-11-07
  (`no-ai-coauthor-trailers`, already satisfied on aries: `attribution` set in
  every profile, 0 trailers in the last 30 commits). Its 11 files and one 2026-05
  feedback memory were folded into `projects-Clade` (now 29 memories, index
  verified against the files). The Mac keeps writing to its own slug until the
  item below lands.

**Open — transport and health (the failure above must not be silent again):**

- [ ] 🟡 **82 memory files in 14 legacy store directories reach no session** —
  11 directories with memories plus three index-only directories (11 + 3 = 14).
  Under `~/shared-nfs/claude-dotfiles/projects-memory/`, counting directories
  without `.project-path` and excluding `shenxingy-Clade` (folded into
  `projects-Clade` on 2026-11-07): faker-100 37, server-infra 20,
  deepfake-platform 7, inkweave 4, octo-reach 4, splendor-advisor 3, clade 3, and
  four single-file dirs (`claude-code-kit`, `h1b-compass`, `ta-grading-private`,
  `youth-age-groundtruth`); `ai-ap-manager`, `companyOS` and `home` hold only an
  index. Written 2026-03 → 09 under the old basename keys. faker-100 is the
  face-swap app, whose checkout under `product/apps/` has no memory directory on
  this host at all. Decide per directory: adopt under the current key (and read
  for staleness first), archive, or delete.
  TRIAGED 2026-11-07 (read-only Kimi pass, spot-checked by Claude): a per-directory
  adopt/archive/delete recommendation is in the private
  `~/.claude/research/legacy-memory-triage-2026-11-07.md`, kept out of this public
  repository. Still the owner's decision; nothing was moved.
  UPDATE 2026-11-08: the premise was wrong for `inkweave`. On aries every profile's
  memory link for that project pointed at this legacy directory, so its sessions
  loaded these 4 files and not the 10 in its current key. #209's first real run kept
  those links and reported a conflict. Claude then marked the directory `.migrated-to`
  the repository key WITHOUT adopting its files (the triage judged them stale or
  duplicated, and one contradicts the current test setup), so the links moved to the
  current key. 13 directories remain.

**Open — memory hygiene:**

- [ ] 🔵 **Codex is designing native memories** (openai/codex#12567, 2026-10-28 →
  11). Clade's Codex surface (`plugins/clade`, `~/.codex`) carries none today;
  when it ships, decide whether the synced project memory is exported to it or the
  two stay separate.

**Open — rules:**

- [ ] 🟡 **The manual half of the rules loop is not running.** `/audit` was invoked 0
  times in 30 days (harness-usage) while every session start says "37 older rules
  not shown — run /audit"; only the hook-side auto-audit runs (last 2026-11-04, "no
  changes needed"). Decide: make the auto-audit run the promotion step, or schedule
  `/audit` from `radar-cron.sh`. The existing **Most "explicit corrections" are not
  corrections** item carries the 2026-11-07 false-correction measurement; the
  existing **`rule-effectiveness.sh` cannot fire** item carries the dead-instruments
  and scorecard cross-reference.

## 2026-11-08 follow-ups from verifying the 2026-11-07 fleet

Non-blocking findings from Claude's verification of the Kimi K3.1 Pro fleet
(#204-#215). Every merged PR went in without them (#209 is still open for the
owner); none is a regression on main.

- [ ] 🟡 **The privacy notice for a tracked `history.jsonl` is invisible** (#214).
  It goes only to `~/.claude/.sync-conflicts.log`, and `sync-health.sh` surfaces
  only REFUSED lines from that file, so no session start shows it.
- [ ] 🔵 **The `.corrupt` self-heal backup lives on tmpfs** (#205): the runtime
  dir is cleared at reboot, and the backup goes with it.
- [ ] 🔵 **Radar probe fallbacks are unpinned** (#206): no test pins `merge-tree`
  against its fallback, and with no `origin/main` the probe compares against the
  checked-out branch.
- [ ] 🔵 **sync-health gaps** (#208): the per-probe budget clamp is unpinned; the
  "cut short" wording; the `CLADE_SYNC_*` knobs are not in
  `docs/configuration.md`. (A missing suite file now fails
  `check-ci-checklist.py`: #276, 2026-11-25.)
- [ ] 🔵 **Memory-staleness coverage** (#211): several `commit:` anchor spellings
  are undocumented and untested; an anchor under a chmod-000 directory reports as
  missing rather than unreadable; globs with literal brackets.
## 2026-11-09 ScientistTwo review follow-ups (#220, #221, loop attempt ledger)

Read arXiv:2609.19644 (ScientistTwo) against `/loop` and `paper-reviewer`. Landed:
no-op tasks no longer check off goal items (#220), the loop's attempt ledger with
parking after 3 misses, and the `paper-reviewer` integrity audit (#221). Not done,
deliberately:

- [ ] 🟡 **`test-loop.sh` is red on macOS: 10 failures, 6 of them a test defect.**
  The "Task Parsing — New Format" section re-implements the prompt extractor
  instead of calling `get_task_prompt_new`. Its copy ends in GNU-only
  `sed -e '1{/^$/d}'`, which BSD sed rejects ("extra characters at the end of d
  command"), so the 6 prompt and name assertions fail on a Mac. The product's
  extractor uses portable `awk 'NF{p=1} p'` and parses correctly. Fix: source
  `run_tasks_common.sh` and test the real function. The other 4: `state_write`
  and resume ×3 (not diagnosed), and `setsid not found` (macOS has no setsid; make it a
  skip with a printed reason, not a fail). Measured identical on clean `main`.
- [ ] 🔵 **`node_verify` passes an iteration with no changed files** ("no
  changes" → `passed: true`). Harmless for reconciliation since #220 gates per
  task, but the verdict still reads as a check that ran. Report it as
  `passed: null` with a reason instead, and check `_verify_passed` callers.
- [ ] 🔵 **No exit reason for "every open goal item is parked".** Such a run ends
  through the empty-plan detector (`stuck_no_tasks`) after 3 supervisor calls
  that can only return `[]`. A distinct `attempts_exhausted`, checked before the
  supervisor call, would save those calls and name the outcome. It touches
  `_check_convergence`, the exit-code map, `generate_loop_report` and the docs.
- [ ] 🔵 **Local `claude plugin validate . --strict` fails under Claude Code
  2.1.319** on every checkout, including clean `main`: a new warning that
  root `CLAUDE.md` is not loaded as plugin context, and `--strict` makes it an
  error. `check-cc-plugin-components.sh` also resolves 0 agents locally. The
  hosted job passed on #220 and #221, so it is version skew. Decide whether to
  pin the CLI in the workflow, or move root `CLAUDE.md` out of the plugin's view.
- [ ] 🔵 **The Mac cannot run `ci-local.py`**: every job is `runs-on: ubuntu`, so
  it reports NOTHING RAN, and `~/.claude/fleet.conf` is absent on this Mac.
  aries was at load 84 on 32 cores, so #220–#222 used the hosted run as the
  gate. Either add a Linux host to this Mac's fleet config, or give `ci-local.py`
  an explicit opt-in to run Linux jobs on macOS (most suites here are
  bash 3.2 / BSD safe).

## 2026-11-09 Rieseberg ambition follow-ups

Read Felix Rieseberg's "How to be more ambitious" against Clade
([note](docs/research/2026-11-09-rieseberg-ambition.md)): 17 techniques,
0 confirmed gaps, persuasion text declined on evidence. Conditional watches, not
open work:

- [ ] 🔵 **Anti-hack sentence in the /loop Tier 2 worker rule** ("if the target
  looks infeasible or a test looks wrong, say so in `.claude/skipped.md`; do not
  hard-code or edit the check" — the wording that took Sonnet 4.5 from 53% to
  20% on impossible tasks, outside Claude Code). Not added: no Clade incident,
  and the exits already exist. **Reopen** on the first HOLDOUT CHANGED, HOLDOUT
  FAILED under a green verify, "verify_cmd changed mid-run", or test-integrity
  signal on a /loop worker diff (instruments from #189, never yet exposed to a
  run). Measure as an A/B on Clade's own runs judged by the holdout, never by
  self-report.
- [ ] 🔵 **/iloop `--verify-cmd`**: reopen at the first transcript showing
  `iloop: Completion promise matched` (0 across 41 project dirs on 2026-11-09).
  A verify command stored where the model can edit it is not an outside judge.
- [ ] 🔵 **Loop-outcome reader** (exit reasons, zero-item iterations and gaming
  signals across the fleet's `loop.log`s). Build after 10 or more real /loop
  runs post-#189; today it would report over a zero denominator.
- [ ] 🔵 **Pilot the reframe procedure by hand before building a skill.** The
  owner opts in per ask by naming the note. Population: the owner's next 8 asks
  of about an hour or more of agent work that end in something checkable or a
  decision. Per ask, log outside the repo (`~/.claude/research/reframe-pilot.md`):
  did the rewrite add a judge, raw input or premise check the original lacked;
  adopted / partly / rejected; within 7 days, did the added check fire, read from
  logs. **Build** the skill (measured at +761 listing chars, 36,407 → 37,168 of
  40,000) if at least 4 of 8 are adopted and at least 2 added checks fired;
  **reject** at 2 of 8 or fewer; otherwise run 8 more. Fewer than 8 eligible asks
  in 30 days closes it as too rare to earn a listing entry. No control arm.

## 2026-11-09 Agent memory components follow-ups

Read Anthropic's "The components of agent memory" against Clade
([note](docs/research/2026-11-09-agent-memory-components.md)): 10 claimed gaps,
1 survived (per-agent Workflow scratch, fixed in the template). Clade's own memory
was reconciled by hand the same day (12 of 32 files defective). Mostly conditional:

- [ ] 🟡 **Re-audit Clade's project memory on 2026-12-09.** Same method as the
  2026-11-09 baseline (every topic file and index line against repo HEAD and both
  CLAUDE.md files; 12 of 32 files, 8 of 32 index lines defective, roughly ten
  weeks of drift). **Build** a scheduled reconcile (a cron'd headless run of the
  native dream prompt, one profile, one host) if 4 or more files are defective
  again; otherwise keep a monthly hand pass. Close the item if the native flag has
  opened by then (next item).
- [ ] 🔵 **Tripwire: native auto-dream turns on.** Any `.claude.json` whose
  `cachedGrowthBookFeatures.tengu_onyx_plover.enabled` is true (`jq
  '.cachedGrowthBookFeatures.tengu_onyx_plover' ~/.claude.json
  ~/.claude-profiles/*/.claude.json`; all 5 read false on 2026-11-09). Then decide: (a) `MEMORY.md`
  merges as `union` in the store, so a line one host's dream prunes comes back from
  another host's edit — shown on a scratch repo, not on the live store; (b) each
  profile dreams over its own transcripts only, so pick one owner or accept partial
  views; (c) a dream on one host deletes a topic file another host still links.
  The lock and session logs are already ignored (#227).
- [ ] 🔵 **Native age warning reads mtime, and the store resets it.** 2.1.283 adds
  "This memory is N days old … verify against current code" to a recalled topic
  file when its mtime is over a day old; index lines never get it. A pull or an
  adoption copy rewrites the file, so `orchestrator-gui-dormant.md` (`modified:`
  2026-09-02) carried its 2026-11-07 adoption mtime and read as two days old.
  Candidate: after a pull, `touch` each changed memory file to its `modified:`
  stamp (BSD and GNU both take `touch -t`). Not built: no outcome measured — a
  2-day warning still says "verify". Reopen if a session acts on a recalled note
  that the true age would have flagged.
- [ ] 🔵 **`memory-staleness.sh` reads the wrong memory dir for 120 of 463
  sessions (26%).** It resolves `dirname(transcript)/memory`; Claude Code resolves
  the canonical git root, so a session started in a subdirectory checks a dir that
  is not the one it loads. Its parser also matches `anchors:` only at column 0,
  while 939 of 980 store files carry the native nested `metadata:` block. Both
  latent: 0 of 980 memories declare anchors. Fix both before anything starts
  writing anchors.
- [ ] 🔵 **832 of 1,122 index lines across 59 store indexes run past ~150
  characters**, the native prompt's own guide; none of the 59 is near either cap
  (largest 97 lines, 17,778 characters). Clade's was trimmed by hand; the rest is
  each project's own. Watched by `sync-health.sh` at 80% of the cap.
- [ ] 🔵 **Workflow scratch collisions — re-measure.** Baseline: 26 full-file
  Writes onto a file another live agent of the same run had written, in 24 of 560
  multi-agent runs (2026-10-08 → 11-09). The template now says (#228) to name each
  agent's sub-directory. Re-count over runs started after the template reaches the
  installed global file; if concurrent same-path Writes do not fall toward 0, add
  a report-only warning to `check-workflow-script.py` (the preflight hook), which
  is the layer that reads the script.
- [ ] 🔵 **Unverified, from the completeness critic:** 5 path-keyed store dirs (81
  notes) without `.migrated-to` duplicate a repo-keyed dir and have no link on
  this host; their `.project-path` prefixes look like another machine's. Check
  `sync-link-projects.sh --dry-run` on that machine before calling it a defect.
- Refuted on outcome, recorded so they are not re-proposed: `corrections/stats.json`
  loses increments under `-X ours` (its one reader fired 0 times in 30 days); the
  pre-compact state re-injected at `session-context.sh` carries no task (bytes, not
  behaviour); no link from a memory note to its writing session; no anchor
  suggestion mode. The 2026-10-24 global CLAUDE.md budget item above already covers
  the C8 finding (the installed file is 42,499 characters).

## 2026-11-12 Kimi bridge follow-ups (#231, #232, skill scan + view)

- [ ] 🔵 **`stop-check.sh` under headless `kimi -p` workers.** Kimi's single Stop
  continuation could nudge a dispatched worker to commit despite a "do not commit"
  brief. Not observed in the Kimi worker runs of 2026-11-12. Candidate: return early
  under `CLADE_WORKER_TASK_ID`, as `correction-detector.sh` already does.
- [ ] 🔵 **`rule-injector.sh` and `post-edit-check.sh` are not ported.** Kimi's
  PostToolUse is fire-and-forget, and only UserPromptSubmit injects context. Their
  output could be queued and delivered on the next prompt. Unbuilt. Its precondition
  is met: the path-scoped channel survived its re-measure (2026-11-16, and again on
  Claude Code 2.1.331 on 2026-11-26), so the port can be designed.
- [ ] 🔵 **Upstream: print-mode subagents time out at 0 ms. Fixed on kimi-code
  main, in no stable release yet.**
  `applyPrintModeConfigDefaults` fills `subagent.timeoutMs` with 0, and the Agent
  tool arms `setTimeout` with it. A 2026-11-12 search of MoonshotAI/kimi-code
  issues missed the existing report, #4943 (a Windows reproduction). So on
  2026-11-14, with the owner's yes, the drafted report went in as a comment on
  #4943 rather than a duplicate issue. The comment covers the cause, the Linux
  checks and a suggested fix. The related #3187 covers `bash_task_timeout_s`.
  Clade's workaround is `install.sh` writing `[subagent] timeout_ms = 7200000`
  (`docs/kimi.md#subagents-under-kimi--p`).
  - **Upstream state, checked 2026-11-15.**
    - The reporter closed #4943 as completed. They confirmed the `config.toml`
      value on Windows 11 x64 with 2.6.0.
    - The fix is kimi-code PR #4868, merged to main on 2026-11-12. `SubagentTool`
      arms no deadline when `timeoutMs` is 0. Print mode still writes 0, which now
      means no limit.
    - 2.6.0, 2.6.1 and 2.6.2 (npm `latest`) lack the `timeoutMs > 0` guard. This
      was checked in each release tag's `agentTool.ts` and in the 2.6.2 npm bundle.
    - The first build with the guard is npm `canary`
      `2.7.0-canary.20261113055733-391d9e7`.
    - The author's host runs 2.6.0.
  - **Retire when** all three hold:
    - a stable release carries the guard;
    - the installed Kimi is at that release or later;
    - a `kimi -p` Agent call succeeds with `subagent.timeout_ms` removed.
  - **To check a release,** run `npm pack @moonshot-ai/kimi-code@<version>`, then
    look for `timeoutMs > 0` just before `controller.abort("Timed out")` in
    `package/dist/main.mjs`.
  - **Removing the install step leaves the line in configs it already wrote.** Those
    configs keep the two-hour cap under `kimi -p`. Nothing records which configs
    Clade wrote, so the installer cannot tell its own line from a user's
    `timeout_ms = 7200000`. The context policy's state file is the precedent for
    such a record.
  - **Print defaults drop an environment override equal to its default (2026-11-15).**
    - **What happens.** `KIMI_SUBAGENT_TIMEOUT_MS=7200000` and
      `KIMI_CODE_SWARM_TIMEOUT_MS=7200000` both come back 0. On main, where 0 means
      no limit, either one gives no limit instead of two hours. Upstream's own
      test names say an environment override is never overridden.
    - **How it was confirmed.** Two cases were added to upstream's
      `applyPrintModeConfigDefaults` tests and run on main `f082f04`.
      `docs/kimi.md` has the details.
    - **Reported.** It is explained in a comment on #4943, posted with the owner's
      yes, and filed as kimi-code issue 5005 (2026-11-17, open): "Print mode
      replaces KIMI_SUBAGENT_TIMEOUT_MS and KIMI_CODE_SWARM_TIMEOUT_MS with 0 when
      they equal the default". Watch it for a fix release, and re-run the two cases
      before retiring anything here.
    - **Clade is not affected.** Its workaround is a `config.toml` value, which
      print defaults keep.
- [ ] 🔵 **Hand-launched Kimi workers trip the correction detector.** A `kimi -p`
  worker started outside `run-tasks-parallel.sh` has no `CLADE_WORKER_TASK_ID`, so
  `correction-detector.sh` reads its brief as an owner prompt. On 2026-11-13 a
  review brief containing "wrong" was written to `~/.claude/corrections/history.jsonl`
  as an explicit correction (session `session_e995a546…`). The worker then obeyed
  the injected "record the lesson" note and wrote a project-local
  `.claude/corrections/rules.md`. Candidate: have whatever launches a Kimi worker
  export `CLADE_WORKER_TASK_ID`, or have the Kimi adapter mark `-p` sessions.
- [ ] 🔵 **Unverified live:** the single Stop continuation, interactive-TUI rendering of
  `<hook_result>`, a hand-typed `/skill:<name>` for a hidden skill in the TUI (print
  mode does not parse it), the skill view under Git Bash on Windows (symlinks), and a
  real Python 3.9 install (only simulated by hiding `tomllib`). `clade-explorer`'s
  allowlist was verified live on 2026-11-13 (`docs/kimi.md`).

## 2026-11-14 harness-weight research follow-ups

From `docs/research/2026-11-14-harness-weight.md`: what Anthropic, OpenAI and
Google say about a heavy harness, read against Clade. The owner asked for research
only and for nothing to be deleted; every item here proposes, none removes.

- [ ] 🔵 **Sort the context-injecting hooks into rule vs preference, then measure
  them.** Anthropic's Claude Code docs: a rule that "can't have exceptions" belongs
  in a hook; "if you have hooks for things that are only preferences, delete them
  and let Claude decide." Over 30 days (main thread, 467 transcripts) the
  injectors fired: `post-tool-use-failure` 1,315, `rule-injector` 1,076,
  `post-compact-reinject` 355, `session-context` 176, `correction-detector` 108,
  `skill-suggest` 86, `workflow-preflight` 68, `prompt-tracker` 41; the Stop
  prompt hook judged 3,140 turn ends. A fire is not an effect. Label each one
  first, then put the preference ones into the half-life ablation as an arm.
- [ ] 🔵 **State each instruction once.** The project CLAUDE.md says the general
  rules are "NOT repeated here", then repeats the 1500-line cap with the reason
  the global file retired ("Read tool default = 2000 lines"); the
  `pipeline()`-over-`parallel()` rule is in both files. Left for the owner's
  `/doctor prompt-audit` pass rather than edited here, because the owner asked for
  no deletions in this round.
- [ ] 🔵 **Move the Workflow-script rules behind progressive disclosure.** 2,853
  chars of them sit in the always-loaded global file (`configs/CLAUDE.md`
  § Adaptive Delegation) and matter only while a Workflow script is written.
  Clade already has a narrower channel: `workflow-preflight.sh` runs on every
  Workflow call (68 context injections in 30 days). Candidate, not decided: the
  preflight fires after the script is written, not before, so rules that shape the
  script's design would arrive late; and the project CLAUDE.md "Code Rules" section
  points at the current location.
- [ ] 🔵 **Re-run the harness-weight check at the next frontier model release.**
  Anthropic: "when a new model lands, it is generally good practice to
  re-examine a harness, stripping away pieces that are no longer load-bearing to
  performance and adding new pieces". Re-measure the always-loaded total
  (145,352 chars on 2026-11-14) and run the ablation above if it exists.

## 2026-11-14 Codex hook bridge follow-ups (#239)

`install.sh` wires ten Clade hooks into `~/.codex/hooks.json` through
`configs/codex-hooks/decision-to-codex.sh`. These are what #239 could not verify,
or chose not to build.

- [ ] 🟡 **Owner: trust the ten hooks with `/hooks`, then watch one live session.**
  `install.sh` writes no trust state, so Codex skips the hooks until they are
  reviewed (`codex-rs/hooks/src/engine/discovery.rs:915-926` at `rust-v0.169.0`).
  Since 2026-11-14 they are installed on aries, castor and lynx. Trust is kept
  per machine, in that machine's `~/.codex/config.toml`, so review them on each
  host where Codex is used.
  The live run in #239 passed them as session flags with
  `--dangerously-bypass-hook-trust`, so the installed wiring has not yet run under
  real trust. Acceptance: in a trusted session a `.ruff.toml` write is denied, and
  a turn that ends on an unclean tree gets one Stop continuation.
- [ ] 🔵 **A reinstall re-adds a Clade group the user deleted.**
  `codex-hooks-merge.py` appends every Clade group it does not find and keeps no
  record of a deliberate removal. The Kimi merger (`_kimi_hook_present` in
  `install.sh`) does the same. The context policy already solves this shape: it
  records ownership in `~/.claude/.clade-context-state.json` and does not re-add a
  key the user deleted.
- [ ] 🔵 **Four ported hooks are verified hermetically only:** `correction-detector`,
  `revert-detector`, `memory-sync` and `session-end-cleanup`. A live Codex run
  would write test records into the owner's correction history and sync store,
  and a scratch `HOME` loses the Codex login. Needs a way to point those writes at
  scratch paths for one live run.
- [ ] 🔵 **macOS untested.** `tests/test-codex-hooks.sh` has run only on Linux. The
  adapter and the merger target bash 3.2 and a BSD userland like every shipped
  hook; run the suite on the Mac before calling that true.

## 2026-11-16 attention-pass follow-ups

The owner asked what is new and how research sources are chosen. An attention pass
ranked Hacker News stories by points for the 30 days to 2026-11-16 and checked them
against the radar ledger. It is now step 1 of `/radar`. These are what it found and
did not act on.

- [ ] 🔵 **The attention pass reads Hacker News only.** Ranking new repositories by
  GitHub stars is the other fame signal. It is not wired, although `github.com` is
  already on the cron's WebFetch allowlist. Measure what it adds over Hacker News
  before wiring it.
- [ ] 🔵 **`docs/who-to-learn-from.md` is a month past its quarterly review.** It
  was last reviewed 2026-07-15. Candidates from this pass:
  - Jane Street's `agent_skills` (9.6k stars);
  - Modern Web Guidance (skills from the Chrome, Edge, Firefox and MDN teams);
  - NVIDIA OpenShell (now a CNCF project);
  - Pi, which runs through the 2026-11-04 HN setup thread beside Claude Code and
    Codex.

## 2026-10-26 radar sweep follow-ups

Digest: `~/.claude/research/radar-2026-10-26.md`. First weekly run in its own
worktree (#142): edits are on the local branch `radar/2026-10-26`, which the
cron wrapper committed after `bash -n` and the affected suites in a no-network
sandbox. The agent ran none of them; read the wrapper's results in that
commit's message before trusting any line below. Both 10-19 hook fixes are
confirmed in the field: no `hook_non_blocking_error` since 2026-10-21 00:31Z
across the 1,500 transcripts written since (70 main sessions, the rest
subagents; both profiles), and `skill-suggest.sh` has delivered
(43 "Test file edited" alone).

- [ ] 🟡 **Owner decision: remove the PreCompact `precompact-state-save` prompt
  hook?** The 10-26 sweep removed it: a prompt hook is a single-turn evaluation
  with no tools, yet it asks the model to "use the Write tool", and 0 of 25
  restores (2026-09-18 → 10-26) carried its schema. Its removal and the
  `test-hooks.sh` guard that pins the absence are on the local branch
  `radar/2026-10-26` only. Not landed, because it deletes a shipped hook. Say
  "remove it" and it lands as its own PR; "keep it" retires this item.
- [ ] 🟠 **Put what the user asked into the compaction note, mechanically.**
  The note now stops misdirecting but still carries no task. Compact-Bench
  (arXiv:2610.31710, 2026-10-22): "LLM summaries retain at most 16.0% of
  recurring details, compared with 79.1% for mechanical extraction".
  Anthropic's UK AISI assessment (2026-10-23) traces "momentum" to compaction
  notes that "served as instructions for the next cycle", and recommends
  writing explicit stop conditions and out-of-scope lines into them. Shape:
  `pre-compact.sh` reads `transcript_path` from its hook input and writes the
  owner's last few non-meta messages verbatim, masked through `redact.py`,
  bounded, plus one fixed line: work the user has not asked for in this session
  is out of scope. Not built: user text lands in a project-local file that
  shows as untracked in several repos, so it needs redaction, a size bound and
  a `.gitignore` decision first.
- [ ] 🟡 **Corrections never become checks.** TRACE (arXiv:2606.13174, June
  2026; deployable skill `tellonce`, MIT, Claude Code / Codex / Copilot CLI)
  mines corrections into atomic rules and compiles them into checks that must
  pass before an agent completes: a deterministic layer plus an optional
  small-model judge in a Stop hook. Mem0 memory "still leaves 57.5% of
  applicable preference checks violated"; TRACE cut held-out in-distribution
  violations from 100.0% to 37.6% on ClawArena. Ours: correction-detector →
  `rules.md` → SessionStart shows the newest few ("26 older rules not shown"
  this morning) → hand promotion; `/generate-hook` converts one rule at a time
  by hand; nothing checks a reply against learned rules. Companion: "Lessons
  Outlive Their Failures" (arXiv:2610.32578, 2026-10-23): in 3 of 4 replayed
  failures the failure did not recur with or without its fix, a written rule
  did not change a model's estimates, and only a mechanical check stopped the
  one that came back; "re-test their rules from time to time and retire the
  obsolete ones". That replay is the cheap, re-runnable harness the 10-12
  half-life item said it lacked. First step is measurement, not a Stop judge:
  replay a sample of promoted rules' original failures with and without the
  rule. Architectural after that (Stop-judge cost, false positives, loop
  guards), so BRAINSTORM-grade.
- [ ] 🔵 **`stop-completeness-check` judges with the agent's own claim in
  view.** "Self-report leakage" (arXiv:2610.29609, GUI agents): withholding
  the agent's success report from the judge raised dangerous-misreport recall
  by 43.4 and 13.3 points on two judge models. Our Stop prompt hook's evaluator
  is handed the transcript, final message included. Cheap test before any
  change: `tests/evals/stop_completeness_eval.py` with the final assistant
  message withheld vs shown. Withholding would need a command or agent hook
  that builds its own view.
- [ ] 🔵 **`skill-suggest.sh` now delivers; measure its precision.** Since
  #139, 2026-10-19 → 10-26: 43 "Test file edited", 31 frontend-design, 25 "/cso",
  19 "install.sh", 7 "/seo schema". Two misfires seen in this run, both
  mechanical: `tests/test-hooks.sh` got "Schema markup edited" because its body
  holds the string `application/ld+json` (the fixture for that very rule), and
  `configs/hooks/session-context.sh` got "Security-sensitive" because the
  security regex contains `session`. Sample the deliveries' file paths
  (attachment → `toolUseID` → tool input) before tightening either pattern.

## 2026-11-09 radar sweep follow-ups

Built on `radar/2026-11-09` (unrun by the agent; the cron wrapper runs the suites).
Landed 2026-11-17 after review:
- the catastrophic-rm guard's depth exemption (`configs/hooks/lib/rm-targets.sh`, both
  guardians), in #254, with nine bypasses closed;
- `post-tool-use-failure.sh` answering the tool's `error`, in #251;
- the pkill tail, in #256;
- the compute skill's "does this run need to exist" step, in #255.

Queued, not built:

- [ ] 🟡 **The Bash tool runs zsh on aries, and agents write bash.** Main-thread
  transcripts on this host (5 config dirs, retained ≤30 days, text mentions not
  excluded): 146 contain `no matches found:` (zsh NOMATCH on an unmatched glob) and
  88 contain `(eval):N: ===== not found` (zsh EQUALS expansion of an unquoted
  `=====` separator). In Lane D's report (30 days to 2026-11-09) the text it
  prints for two of the top three families, `Bash:cat` (34 / 25 sessions,
  discovery / held out) and `Bash:sed` (33 / 19), ends in `(eval):1: ===== not
  found` after the command's output had printed. Those are ties at one
  occurrence each (99 and 92 distinct texts), so the count above, not the
  ranking, is the evidence. Claude Code 2.1.283 (installed until 2026-11-23) reads `CLAUDE_CODE_SHELL`
  (binary strings; search snippets show `"env": {"CLAUDE_CODE_SHELL": "/bin/bash"}`
  in settings.json; the official env-var page was not read). Not built because it
  changes the owner's shell environment (PATH, rc files, zoxide) for every
  session: run one profile with it set for a week and compare the two error
  counts and the session's other Bash failures before offering it as an
  `install.sh` opt-in. A `post-tool-use-failure.sh` hint naming zsh is the cheaper
  half, but the hooks docs show a Bash `error` of only "Command failed with exit
  code 1", so whether the zsh text reaches the hook is unverified; capture one
  real PostToolUseFailure input for a Bash failure first.
  **2026-11-26:** half fixed upstream. Claude Code 2.1.328 fixed the `=word` trap:
  2.1.331's Bash wrapper sets `NO_EQUALS` (with `NO_BRACE_CCL` and
  `NO_MAGIC_EQUAL_SUBST`), which 2.1.283's did not, so only sessions started
  before the upgrade still hit it. NOMATCH is fixed in no release through 2.1.332.
  A narrower plan than a week on `/bin/bash`: an opt-in
  `[[ -n $CLAUDECODE ]] && setopt NO_NOMATCH` in `~/.zshenv`. In a throwaway
  `ZDOTDIR` it passed an unmatched glob through only when `CLAUDECODE` was set.
- [ ] 🔵 **Did the reworded rm refusal change what the next calls do?** It now names
  its target and what is not refused, and keeps its first sentence so
  `friction-rank.py` still groups it. Gorokh records a guard whose added guidance
  bought nothing; at the next radar, compare the refusal's next-3-calls before and
  after this change rather than assume it helped.
- [ ] 🔵 **macOS `$TMPDIR` is still refused.** `/var/folders/…/T/<x>` falls under
  `/var` in the depth rule. Not measured on the Mac; exempt it the way `/var/tmp` is
  if its transcripts show the refusal.

## 2026-11-16 radar sweep follow-ups

Digest: `~/.claude/research/radar-2026-11-16.md`. Weekly cron run on branch
`radar/2026-11-16`; nothing in it was executed by the agent. This section sits
above the newest section, not at the end of the file, because every earlier
radar branch conflicts with `main` in TODO.md (see the first item).

- [x] 🟠 **Radar branches go stale on TODO.md within a week.** `radar/2026-10-26`,
  `radar/2026-11-02` and `radar/2026-11-09` are unlanded, and all three conflict
  with `main` in TODO.md (`radar-branch-state.tsv`, upkeep 2026-11-16). Their
  fixes keep reappearing as live friction. In Lane D for the 30 days to
  2026-11-16, the catastrophic-rm refusal recurs in 21 discovery and 6 held-out
  sessions, and `pkill` exit 144 in 13 and 2. Both fixes sit on
  `radar/2026-11-09`. Cheapest structural change: radar stages its TODO
  additions as `.radar-staged/todo-append-<date>.md`, as it already does for
  the ledger, and the lander appends them, so a branch carries code and tests
  only. Not built here: it edits `radar-cron.sh` and its test, which
  `radar/2026-11-02` also changes.
  Verified 2026-12-13. #394 stages additions and folds them once with
  `radar-cron.sh --land`. All 91 radar tests passed, including direct edits
  and replay. This changes future sweeps and makes no claim about old branches.

- [ ] 🟡 **Build a plateau sampler if the "no sawtooth" correction recurs.** Four
  owner corrections in five weeks, across two projects, asked for steadily
  saturated CPU and memory (correction history, 2026-10-12 → 11-12). The compute
  skill gained a "Check the plateau once it runs" step on `radar/2026-11-16`,
  but that is prose with commands, not an instrument. The structural form is a
  stdlib sampler. It would read `/proc/stat` and the run's cgroup `cpu.stat` at
  1-5 s for N minutes and print STEADY, SAWTOOTH or UNDERUSED with the series.
  Its classifier would be testable offline on a recorded series. Trigger:
  another such correction after the skill change is installed. The Codex
  plugin stamp was not bumped for the skill change, because `radar/2026-11-09`
  bumps the same line; bump it once when landing both.
## 2026-11-17 radar-landing follow-ups

Found while porting and landing the four radar branches (#247-#256 and this PR).

- [ ] 🔵 **Two nvm shapes `ci-local.py`'s npm prefix still gets wrong** (#278).
  A step that hides nvm's stderr and has no `-e` runs with the job's prefix
  on another node and prints no note. A step that loads nvm where its text
  does not show it (a script it calls) and is not safe to run twice fails
  here and passes on a runner: the redo meets its first attempt's side
  effects. No workflow under `~/projects` hits either (213 scanned,
  2026-11-25). Candidate (round-5 review): put the job prefix under
  `$NVM_DIR`, where nvm does not refuse it, at the cost of a job directory a
  crash leaves in `~/.nvm`.
  Also unverified: the Windows prefix-root PATH entry (alexxe unreachable),
  and pnpm/yarn globals, which the prefix does not cover.
## 2026-11-19 task-ETA and bottleneck follow-ups

From [docs/research/2026-11-19-cc-eta-and-bottlenecks.md](docs/research/2026-11-19-cc-eta-and-bottlenecks.md).
The owner asked for a time-remaining estimate and where the time goes. Measured
on 1,137 human-started episodes (450 main-thread transcripts, five profiles,
2026-10-16..11-20): 74.3% of episode wall is background wait between turns.
A model-written ETA is ruled out (no clock; its estimates add little beyond a
base rate), so the estimate goes on the statusline as a range.

- [ ] 🔵 **#259 review residue** (independent review, round 2: 0 blocking; these
  are its non-blocking findings, each reproduced by the reviewer):
  - `task-eta.py` is 1,470 of 1,500 lines after #275 (2026-11-25), which kept
    the survival model for `--json`. Split the fit and the tail reader into a
    `configs/scripts/lib/` module before the next change to it.
    Done 2026-12-08 (#406): split into `configs/scripts/task_eta_tail.py` and
    `task_eta_fit.py`; `task-eta.py` is 1,104 lines on 2026-12-09. The bullets
    below stay open.
  - One model per config dir: profiles that share one `settings.json` each
    refit the same roots (up to five identical refits a day, 6.3 s each on
    450 transcripts). Share one model file across profiles.
  - The background band pools Bash, Agent, Monitor and Workflow durations
    (806 of 1,039 test items were Bash), so a Workflow's range is mostly Bash
    history. Fit per kind once each kind has enough items.
  - A session killed mid-turn has no `turn_duration` record and reads as active
    (8 of about 170 finished interactive transcripts), so on resume it shows
    "beyond history" until the next prompt. Jobs killed at session exit (14 of
    about 3,500) stay in flight for up to 24 h.
  - Untested edges: a final line over the 32 MB tail cap blanks the segment at
    about 300 ms (longest real line 1.3 MB); invalid UTF-8 inside a prompt line
    drops that prompt (the self-test writes its garbage line in text mode, so
    it never tests invalid bytes); the `+` suffix has no self-test check.
  - Two self-test mutations print the intended FAIL and then crash with a
    KeyError. They are red for the right reason, but should end in a clean FAIL
    list.
  - The five-call lock case in `tests/test-statusline-eta.sh` relies on
    `CLADE_TASK_ETA_FIT_DELAY=3` outlasting five calls on a loaded host.
  - The slt skill's `when_to_use` now says "eta" and "time left". Watch
    whether it attracts unrelated ETA questions.

## 2026-11-26 sweep follow-ups

From [docs/research/2026-11-26-sweep.md](docs/research/2026-11-26-sweep.md), the
[2.1.331 re-check note](docs/research/2026-11-26-claude-code-2.1.331-rechecks.md)
and the reviews of the units the sweep closed. Each item names its evidence.

**Skill selection and listing** (sweep note §1)

- [ ] 🟡 **Claude Code skips heavyweight process skills it lists.** On 16
  known-answer prompts in a throwaway 26-line repository (hooks off, one run each),
  Claude Code 2.1.331 loaded nothing for `investigate`, `green`, `cso` and the
  built-in `code-review`, and nothing again on a second run; where Codex 0.172.0
  loaded `clade:green`, Claude Code ran `ci-local.py` itself. One appended
  system-prompt sentence ("When a task matches a listed skill description, load
  that skill with the Skill tool before acting, even when the task looks small")
  flipped 3 of the 4, one run each, through `--append-system-prompt` only.
  Measure over-triggering on negative prompts before it goes into
  `configs/CLAUDE.md`. The tiny repository biases toward skipping, so the misses
  are a floor.
- [ ] 🔵 **Commit the known-answer skill-selection probe as an opt-in live eval.**
  The 16 prompts (12 aimed at Clade skills, 4 at built-ins, none naming a skill)
  were run by hand on 2026-11-26, 40 headless calls in all. Committed, they would
  re-run per CLI upgrade and replace the one-off "Haiku re-run of the 7 selection
  prompts" in § 2026-09-20 skill listing budget. It spends quota, so opt-in.
**Gemini** (sweep note §3)

- [ ] 🔵 **`second-opinion-gemini` cannot produce an answer on any host.** There is
  no `gemini` binary on the author's host, the skill logs in through a path Google
  no longer serves, and headless Gemini CLI 0.70.0 exits 55 in an untrusted folder
  (it needs `--skip-trust` or `GEMINI_CLI_TRUST_WORKSPACE=true`). Unattended runs
  need a service account: user ADC fails with `invalid_rapt` under a
  re-authentication policy. Rewrite it for an API-key or Vertex AI login, or
  retire it.

**Upstream candidates** (sweep note §4, as corrected by its critique)

- [ ] 🟡 **A Codex MCP status-line provider could replace the patched-fork footer.**
  Codex 0.171.0 (2026-11-20, Codex pulls 61979, 61988 and 62037) lets `/statusline`
  select an MCP provider when `tui_extensions_statusline` is on (experimental, off
  by default in 0.172.0). The entry point goes in the tool's `_meta["openai/ui"]` in
  `tools/list`. The snapshot carries `account.rate_limits[].primary_limit` and
  `secondary_limit` in snake_case, so `codex_usage.py`'s camelCase `_pace` needs an
  adapter. An error or timeout stops polling until the provider is reselected, so
  the provider must never raise, and should return its last good string. A plugin
  can supply the provider (the bundled `create-statusline` skill says so), so
  Clade's Codex plugin can ship it. Today the fork is rebuilt for every Codex
  release (six builds on disk, 0.145.0 to 0.172.0).
- [ ] 🟡 **No evidence gate before a correction becomes a promoted rule.** The
  unattended promoter is `configs/hooks/auto-audit.sh`: 14 days, the root-cause
  allowlist `rule_earns_promotion`, and 2+ projects on the cross-project path; no
  incident count or disprove pass. The claude.dev verification post (2026-11-16)
  asks that a rule recur in at least two PRs, be identifiable from a diff, and
  survive three agents trying to disprove it. Workable split: `auto-audit.sh`
  withholds a rule with fewer than two linked incidents, and `/audit` runs the
  disprove pass. First, specify how a `rules.md` line links to its
  `history.jsonl` records; today a line is only `- [date] domain (root-cause):
  text`. Neighbours: the items 'Most "explicit corrections" are not
  corrections', 'Promoted rules have no half-life' and 'Corrections never become
  checks'.
- [ ] 🔵 **fast-run's `os.killpg` may leave a codex 0.172.0 shell-tool command
  running.** #390 found that codex-cli 0.172.0 runs shell-tool commands in their
  own session, and fixed `codex-orchestrate`'s cancel to signal every session
  under the wrapper. `signal_job` in `configs/scripts/fast_run_procs.py` still
  signals only the job's process group, so a stopped Codex worker can leave such
  a command alive. Signal every session under the job, as #390 does.
- [ ] 🔵 **Reviewer recall is unmeasured.** `outcome-scorecard.py` over the 60 days
  to 2026-11-26: 167 of 167 merged PRs had no non-author review, so AI review is
  the only review. A `review-recall.py` would run three independent reviewers on
  the bug-introducing diff of each curated (bug PR, fix PR) pair and count it
  detected when two name the defect, with a planted-bug and a no-bug control. Seed
  the pairs by hand from known incidents or the 8 known-answer fixes
  (`docs/research/2026-10-23-workflow-effort-and-reader-ab.md`), not from
  fixed-forward rows: 45 of the 98 fixed-forward flags share only Markdown paths.
  arXiv:2611.33639: on 90 agent-written patches, 55 of them wrong, every reviewer
  effort setting accepted at least 45% of the wrong ones. Opt-in spend.
- [ ] 🔵 **Re-verify the Kimi Stop-hook port on 2.7.3 or later.** kimi-code 2.6.3
  (2026-11-17, pull 4995) fixed external Stop hooks not running after each reply.
  `docs/kimi.md` marks `stop-check.sh` "ported with adaptation" against 2.6.0, and
  the author's host runs 2.7.3, so the hook now really fires. In a scratch
  repository, check that it blocks once, the circuit breaker holds and nothing
  loops; then refresh the version in `docs/kimi.md`. Related: "`stop-check.sh`
  under headless `kimi -p` workers" (§ 2026-11-12 Kimi bridge).
- [ ] 🔵 **The cheap Codex agents are pinned to `gpt-5.6-luna`.** In the model
  catalog Codex 0.172.0 fetched on 2026-11-26 it still has `multi_agent_version:
  v1` and no upgrade target; `gpt-6-luna` has v2. Compare cost and pass rate on a
  few bounded tasks before changing
  `configs/codex-agents/clade_cheap_{worker,explorer}.toml`.
- [ ] 🔵 **Watch: never name `PreSkillShellCommand` in `settings-hooks.json` until
  every machine runs Claude Code 2.1.332 or later.** The 2.1.332 changelog: on
  2.1.331 and older "a settings file naming it opens a dialog at start". No Clade
  skill uses an inline `!` shell command today (grep: 0).
- [ ] 🔵 **`configs/context-policy.json` `verified_through_cc_version` is still
  2.1.283.** The host runs 2.1.331 since 2026-11-23, and the trigger formula and
  the window precedence were not re-read in the 2.1.331 binary. Run the
  re-verification in "`/model-research` re-verify step" and "Re-verify the
  server-side window tier" (§ 2026-11-05 context policy), then raise it. From the
  2.1.331 re-check note.

**Path-scoped rule channel** (sweep note §2)

- [ ] 🔵 **Probe whether a Workflow agent with `isolation: "worktree"` gets
  user-level rules natively.** Changelog 2.1.161 fixed Workflow agents spawned that
  way. At a recount, 887 of 1,296 hook deliveries on 2.1.331 were in hand-made
  worktrees outside the session's primary directory, where the native loader does
  not fire. If isolation loads them natively, it is the one path by which the
  native loader could take over most of the hook's work. Untested; one probe in a
  git repository settles it.

**Guardian** (found in this batch's reviews, 2026-11-26)

- [ ] 🟡 **On macOS the guardian's force-push walk still outlasts the timeout.**
  Under BSD awk a large command takes over 15 s; 3 of the 22 scale cases were
  red on a macOS host during #421. The large-command cases now run under mawk on
  Linux only, so no gate measures the Mac path. Time the walk under BSD awk and
  make it linear there too, or pin the bound per awk.
- [ ] 🔵 **The pkill self-match rule refuses a bracket pattern.**
  `pkill -f "[g]ate-x"` is refused when a later `pgrep -af "[g]ate-x"` repeats the
  pattern, although a bracket pattern cannot match its own command line: the rule
  counts occurrences of the literal pattern. It should ask whether the pattern, as
  a regex, matches the command text. Over-blocking, so friction, not a hole.

**Merging** (found landing this batch, 2026-11-26)

- [ ] 🟡 **Two PRs each green on its own head crossed a size limit together,
  twice in one hour, and nothing tested main after either merge.** #293 and
  #296 put `configs/CLAUDE.md` 80 bytes over the ceiling #296 had just
  measured; #290 and #298 put `tests/test-kimi-hooks.sh` at 1,577 lines. Each
  was gated on its exact head and merged within minutes of the other, and
  `land-pr.py` checks only that the merge is textually clean. Main stayed red
  until the next unit's gate failed on it; fixed forward by #300.
  Two parts:
  1. **No post-merge run for this repository.** Decided 2026-11-27: none is
     needed while Clade is public. Hosted CI runs on every push to main at no
     cost here, so it is the post-merge test, and it went red on each of the
     eleven bad pushes of 2026-11-26. Nothing watches those runs, though: that
     red main was noticed when the next unit's gate failed on it. #306 now
     refuses the merges that caused it. A local `mainline-ci` timer would add
     its bisect and a status other runs can check. Install
     `configs/templates/mainline-ci.{service,timer}.example` if the repository
     goes private, or if a red main ever needs bisecting faster than by reading
     the merges since the last green run.
  2. **Limits that sum across PRs.** DONE 2026-11-27: `land-pr.py` runs the
     merge result's `.claude/merge-check.sh` in a throwaway worktree before
     merging (exit 22 on a failure); Clade's runs the five drift gates,
     `test_conventions.py` and `test_codex_plugin.py`, about 3 s. Replayed on
     the three pairs that kept main red for 2 h 44 min on 2026-11-26 (a third
     pair took `tests/test-hooks.sh` to 1,503 lines), it refuses all three.
  3. **A stack landed by squash can duplicate a block.** Landing the fix
     first, with each dependent branch merging the fix branch before its gate,
     left one dependent with #298's `docs/kimi.md` uninstall paragraph twice:
     git saw it added once through the squashed main and once through the
     branch's own history. Its gate would have passed, since no check reads
     prose twice. It was caught by diffing the branch against main for files
     the PR never meant to touch. `land-pr.py` could make that check: name
     each path the head changes against the merge base that no commit
     unique to the branch touches.

**Tooling residue** (found in this batch's reviews and gates)

- [ ] 🔵 **The Codex plugin's `+codex.<stamp>` was not refreshed after its
  generated content changed.** `plugins/clade/.codex-plugin/plugin.json` reads
  `0.3.1+codex.20261208224433`, and generated plugin skills changed after that
  (#404's artifact-lint, #409's leftovers). The stamp busts the Codex plugin
  cache, so installed plugins may keep the old text. Refresh it, and consider
  having `regen-codex-plugin.py --check` fail when generated content changed
  under an unchanged stamp.
  Refreshed to `0.3.1+codex.20261214030029` with the execution queue.
  The optional automated drift check remains open.
- [ ] 🔵 **`pytest_report.force_verbose` can split an interpreter path.** It inserts
  ` -v` after the first `pytest` substring anywhere in the command, so a launcher
  whose path contains `pytest` (a `~/pytest-env/bin/python`) is split.
  `worker_utils._capture_test_baseline` passes its launcher through it too. Found
  reviewing #285.
- [ ] 🔵 **One sync-health mutation cannot fire on a Mac without `timeout`.** The
  "the git timeout" mutation in `tests/test-sync-health.sh` stays green on a Mac
  with neither `timeout` nor `gtimeout`. Found reviewing #288 and
  #291.
- [ ] 🔵 **`_kimi_hook_present` ends an entry only at a column-0 `[`.** The rewrite
  in #290 ends one at any table header, so a column-0
  `event`/`matcher`/`command` key after an indented header can make the two
  disagree. The file is contrived, and the behaviour is as before that PR.
- [ ] 🔵 **`empty-task loop reports max iterations` failed once, then passed
  (FLAKY).** `tests/test-loop.sh:690`, on its first run at a load average of about
  58: `Max iterations` was missing from the output while
  `logs/loop-empty/last-progress` recorded `Exit: max_iterations`. Green on rerun;
  the first failure is unexplained. Seen gating #292.

**Worktrees and branches** (left open by #306-#308, 2026-11-27)

- [ ] 🔵 **A worker's own git commands can still read a half-written worktree
  entry.** #308 serialises the runner's `git worktree add` calls with a lock,
  because an add fails on a sibling's entry that is still being written
  (`fatal: failed to read .git/worktrees/task-2/commondir: Success`). A worker
  that runs `git branch -d` or `git checkout <branch>` also walks every
  worktree, and it does so outside that lock, while a later task's add may be
  running. Not measured: `tests/test-loop-goal.sh`'s mock workers run neither
  command. One way to close it is to create every worktree before any worker
  starts.
- [ ] 🔵 **Two runner processes in one repository still race each other.** The
  #308 lock lives in each run's own `RESULTS_DIR`, so two concurrent
  `run-tasks-parallel.sh` runs on one repository (a `/batch-tasks` during a
  `/loop`) do not share it. No caller does this today. A lock under the
  repository's git dir would cover the case, but it would also need a stale-lock
  rule, which a per-run lock does not.
- [ ] 🔵 **`branch-sweep.py` sees branch protection rules, not rulesets.**
  `protected` reads `branchProtectionRule` only. A ruleset that forbids
  deletion makes the push refuse that branch: the run exits 3 and nothing is
  lost, but the report calls the branch deletable. `--apply` has also run only
  against a local bare remote. This repository's 19 merged branches were deleted
  by hand before the tool existed.
  Rulesets half done 2026-12-08 (#402): each merged candidate asks
  `rules/branches` (repository and organisation rulesets), and a deletion rule
  marks it protected. Still open: `--apply` has run only against a local bare
  remote, never live (it deletes real branches), and a GitHub Enterprise Server
  without the `rules/branches` endpoint is untested.

## 2026-11-28 doc-structure review follow-ups

The owner asked whether this repository's documents make clear to an agent what
is being worked on now, what is roadmap and what is history, and how that
compares with what OpenAI and Anthropic recommend. The role split decided on
2026-08-29 holds, and `check-roadmap-authority.py` enforces it: only this file
carries open work. These items are what that split does not cover, measured on
2026-11-28 at `9825fbc`. Sources: OpenAI, "Harness engineering"
(openai.com/index/harness-engineering) and "Shipping Sora for Android with
Codex"; Anthropic, "Effective harnesses for long-running agents" and the Claude
Code best-practices page.

- [ ] 🔵 **CLAUDE.md mixes incident history into current instructions.** It is
  599 lines and 54,752 characters on 2026-12-09, and 49 of its lines carry a
  date. One section title still names an incident ("the channel that was wired
  and empty"). Lines like "Until 2026-10-18 it mostly could not fire" describe
  past behaviour next to current rules. OpenAI names this
  failure: "Agents can't tell what's still true". Its own `AGENTS.md` is about
  100 lines and serves as a map. Anthropic's guide says to stay under 200 lines
  and keep only what Claude cannot read from the repository. The harness-weight
  decision (#238, #245) applies here: relocate one group at a time and delete
  nothing. Move the history into the doc it explains and keep the current rule.
  `check-ci-checklist.py` and `check-arch-map.py` pin some of this text, so each
  move updates them too.
  Progress: #413 (2026-12-09) moved the sync-store incident history to
  `docs/configuration.md` and dropped the incident from that section's title.
  One group per PR; the rest is open.
- [ ] 🟡 **Auto-audit appends a rule whose lesson already left `rules.md` another
  way.** Its REDUNDANT check looks for the first 60 characters of a queued rule,
  lowercased with whitespace collapsed, in the target `CLAUDE.md` and nowhere
  else. A rule whose fix was written into `CLAUDE.md` as prose, or that `/audit`
  rewrote into a path rule and archived verbatim in `promoted-archive.md`, is
  appended to `CLAUDE.md` word for word once it qualifies (14 days old, a root
  cause that earns promotion). Measured 2026-11-28 in a team repository's
  worktree: one session start appended a 666-byte rule whose own "Home:" names
  the `CLAUDE.md` section that already holds it. The cheap half: count a rule
  that the scope's `promoted-archive.md` holds verbatim as redundant. The design
  half is the owner's. In a team repository, auto-audit and the correction
  flow write tracked files (`CLAUDE.md`, `.claude/corrections/rules.md`) in
  whichever checkout the session runs in. `correction-detector.sh` and
  `learning-to-rule.sh` pick the project scope whenever the checkout has a
  `CLAUDE.md` (a linked worktree's `.git` is a file, so that test alone
  decides), and `session-context.sh` runs the project auto-audit wherever
  `.claude/corrections/` exists. With many sessions this goes wrong three
  ways. A shared checkout collects lines nobody commits: one on the author's
  machine held eight that day. A worktree carries them into an unrelated PR,
  and because `.last-audit` is untracked, every fresh worktree runs the
  promote pass again. A rule written in one checkout is not seen by sessions
  in another. Proposed (2026-11-28, awaiting the owner): write project-scope
  rules to a per-user store outside the tree, keyed by the repository's
  identity the way `sync-link-projects.sh` keys project memory, inject them
  from there, and change tracked files only through `/audit` in a branch and
  a PR.

## 2026-11-28 CI-speed follow-ups

Found while splitting `ci.yml`'s long jobs (#313) and running `ci-local.py`'s
jobs at once (#314), measured 2026-11-28.

- [ ] 🟢 **The local-CI suites are red on a Mac before they test anything.**
  Their fixture workflows say `runs-on: ubuntu-latest`, and `ci-local.py`
  rightly skips a Linux job on a Mac. So on macOS 26 (arm64) at `5687edf`,
  `tests/test-ci-local.sh` stops at its first assertion ("a macOS job says which
  platform it needs"), and `tests/test-ci-local-parallel.sh` reads NOTHING RAN.
  With the labels rewritten to `macos-latest`, and its mutation runs pointed at
  the rewritten copy, `test-ci-local-parallel.sh` passed 47 of 47 on that host,
  its 23 mutations and no-op control included. Fix: take the fixture label from
  the host, and turn the platform-skip cases around on a Mac, so both suites
  run where the runner does.
- [ ] 🔵 **`tests/test-ci-local.sh`'s mutants each rerun the whole suite up to
  their first failure.** With the shared dispatcher
  (`tests/lib/mutant-dispatch.sh`), its mutation phase is about 390 s of a
  417 s run on a 32-core host: 195 mutants, 4 at a time, 7.9 s each on
  average. `tests/test-sync-link-projects.sh` names, per mutation, the
  sections that catch it (`MUT_ONLY`, `SLP_ONLY`), so each of its mutants runs
  only those; the same here would cut the phase to the cost of the sections
  each guard is checked in. Tried and not kept: running the slowest sections
  last saved 137 mutant-seconds, but the two `--timeout` mutants got 61 s
  slower each, because the case that catches them then came after the nvm
  section's 30 s sleeps.
- [ ] 🔵 **`tests/test-ask-while-live.sh`'s time budget fails on a Mac.**
  "a 107 MB transcript takes < 2 s" took 2.92 to 2.94 s on macOS 26 (arm64),
  bash 3.2.57, in two runs each of `main` (`baa9787`) and #316's branch. It
  passes on Linux. Found while checking #316 there. Decide whether the budget
  should depend on the platform, or whether the reader is slower there than it
  should be.
- [ ] 🔵 **On a Mac, `tests/test-context-policy-install.sh` does not check its
  concurrent-write guard.** Its "re-applying after a concurrent write"
  mutation stays green on macOS 26 (arm64), on `main` and on #316's branch, so
  that guard is claimed and not checked there. On Linux the mutation turns the
  suite red. Find why the race case does not need the guard on that host.
- [ ] 🟡 **A direct `gh pr create` on an ungated head is unguarded.** `committer`
  lets the first push of a branch through when the branch has no PR yet, and
  only `/create-pr`'s prose checks the gate record, so a `gh pr create` typed by
  hand starts hosted CI on a head no local gate passed. Fix: a PreToolUse guard
  in `configs/hooks/pre-tool-guardian.sh` that refuses `gh pr create` when the
  head has no passing record, with cases in `tests/test-pre-tool-guardian.sh`.
  Needs the gate record above.
- [ ] 🔵 **`gate_record.py check --head <short sha>` reports "no gate record".**
  It looks up a file named by the SHA as given, so a short SHA never finds a
  record saved under the full one. Resolve the head with `git rev-parse` first.
  In #420's code (merged).
- [ ] 🔵 **Root `CLAUDE.md` § Commits does not mention `committer`'s open-PR
  hold.** The paragraph lists when `committer` pushes and when it holds; the
  hold that arrived with the gate record (#420) is not in it.
- [ ] 🔵 **`tests/test-loop.sh` keeps 16 bare `timeout` calls, and
  `tests/test-ci-local.sh`'s one runs unbounded on a Mac.** #424 pins
  `test-loop.sh`'s 16 (and one each in `test-pre-tool-guardian.sh` and
  `lib/guardian-trap-cases.sh`) in `KNOWN` of
  `orchestrator/tests/test_with_timeout.py`, so they still fail where no
  `timeout` exists. `test-ci-local.sh` guards its one call (the mutant runner)
  on `timeout` being present, so on a stock Mac it runs with no bound. Route
  both through `tests/lib/with-timeout.sh`, minding the exit 124 vs 142 note
  above.
- [ ] 🔵 **`printf … | grep -q` under `pipefail` remains in shipped code.** When
  `grep -q` exits on its first match, the writer can die of SIGPIPE and
  `pipefail` turns the match into a failure: the false negative #393 and #410
  fixed in the tests. Files that set `pipefail` and still pipe into `grep -q` on
  2026-12-09: hooks `failure-detector.sh`, `permission-request.sh`,
  `linter-config-guard.sh`, `memory-sync.sh`, and 11 scripts in
  `configs/scripts/` (`committer.sh`, `start.sh`, `sync-push.sh` among them).
  Use a here-string (`grep -q … <<<"$x"`) or read the whole input.

## 2026-11-28 fast-run (快跑) follow-ups

PR 1 (`feat/fast-run-dispatcher`) is the dispatcher and its three worker
adapters: `configs/scripts/fast-run.py`, [docs/reference/fast-run.md](docs/reference/fast-run.md),
research in [docs/research/2026-11-28-fast-run-dispatcher.md](docs/research/2026-11-28-fast-run-dispatcher.md).
Left out of it on purpose:

- [ ] 🔵 **Retire `codex-orchestrate` and `batch-tasks` once fast-run shows
  parity.** Both start workers from inside a chat. Retire them only after a
  real run (the end-to-end item below) has done what each one does, and move
  their routing phrases to fast-run in the same change.
- [ ] 🟡 **The `Env bootstrap:` line is read from `CLAUDE.md` only.**
  `fast_run_git.env_bootstrap_command` never reads `AGENTS.md`, so a repository
  that keeps its agent instructions only there (a Codex-only or Kimi-only one)
  gets no bootstrap in a new worktree: only the linked `.venv` and
  `node_modules` are there when `verify` runs. Read `AGENTS.md` as well, after
  `CLAUDE.md`.
- [ ] 🟡 **An end-to-end run on a real GitHub repository.** The 2026-11-28 run
  used the real claude, codex and kimi CLIs and the real `ci-local.py`, but the
  self-test's fakes for `gh` and `land-pr.py`, against a bare local remote. Run
  a small plan (two levels, four or more tasks) with the real `gh` and
  `land-pr.py`, on a repository bound to Beads through `/tasks`.
  **2026-11-30, the owner's first real runs:** ten runs in three private
  repositories, all with the real `gh`.
  - In two of them `land-pr.py` merged 18 pull requests from four runs. Claude
    workers made 12, Codex 3 and Kimi 3.
  - One of those four was a two-level plan of three tasks. A three-level plan of
    four tasks was still running.
  - The third repository lands through its own command, which holds each
    merge for a release slot (the exit 18 item below).
  - Still not covered: every run kept the local ledger, so a run bound to Beads
    through `/tasks` is untested. Every run gated with its repository's own gate
    command, not `ci-local.py`.
  - The runs found the defect fixed by #329 (a failed head tested again with
    nothing changed) and the next two items.
  **2026-12-01, a run on this repository:** two tasks in two levels (task
  `red-base` depended on `land-refused`), bound to Beads through `/tasks`,
  gated with `ci-local.py`, and landed with the real `gh` and `land-pr.py`.
  - Both tasks merged, as #331 and #342, 11 hours after the run started. For
    5 h 42 min of that the run waited for the owner, over two blocks.
  - Both blocks were right. `land-refused` blocked because the base failed
    the gate: the self-test timed the loaded host (fixed by #340). `red-base`
    blocked because its plan did not own the three files that state the
    script count. `unblock --own` (#341) gave them to it, and its next
    attempt merged.
  - Still not covered: two tasks of one Beads-bound run at once (this plan was
    a chain), and Codex or Kimi workers here (both tasks ran on Claude).
- [ ] 🔵 **The base check could read a `mainline-ci.py` record.** When a gate
  fails, fast-run gates the task's base commit itself (#342), which costs one
  full gate per red base. Where `mainline-ci.py` already holds a record of
  that exact tree, read its verdict and failed steps instead.
- [ ] 🟡 **`fast-run.py abandon`.** A stopped run keeps holding its files
  against new runs' overlap check until it is resumed or its run directory is
  deleted by hand.
- [ ] 🟡 **fast-run pushes and opens a task's PR before it gates the head.**
  `start_gates` in `configs/scripts/fast_run_engine.py` calls `publish` before
  `launch_gate`, so each fast-run PR starts hosted CI on an ungated head, the
  cost the local-gate-first rule exists to avoid. Gate first; publish on a pass.
- [ ] 🟡 **A host ceiling the plan cannot raise.** The plan's `settings`
  override the private config, so a plan can raise `worker_memory_max_gib` or
  the slots past what the host owner set in `~/.clade/fast-run.json`. Decide
  whether the private config should cap the plan rather than sit under it.
- [ ] 🟡 **A load hold has no time limit.** Verify and gate jobs wait while
  load1/cpus is above `max_load_per_cpu` (3.0), with the reason in `status`.
  On 2026-11-28 this 32-core host sat at 3.4 to 4.1 per CPU for hours. During
  that time a run would have started workers but verified nothing. Decide
  whether a hold that has lasted long enough admits one job at a time, moves the
  gate to another host, or only tells the owner.
- [ ] 🟡 **Two macOS self-test failures that did not come back.** On
  2026-11-28, on macOS 26.7.3 with Python 3.14.2, `red_and_flaky_gates_go_back`
  failed once, and `git_paths_and_env_links` failed in every run of one batch of
  10. Neither failed again in the six full runs after them, and neither cause
  was found. A failed run deletes its scratch directory, so if either comes back,
  rerun it with `--only <scenario> --keep` and read the run's state and logs
  before changing anything.
- [ ] 🟡 **Two shell suites failed once under load, and neither failed case is
  known.** In both, the gate record kept the last 40 lines of the failed
  attempt, and the failing line was above them. ci-local's record now ends with
  the lines above its tail that look like a failure (2026-11-29), so the next
  gate that catches either names the case. Read that case before changing a
  wait: a longer poll also lengthens every case that asserts nothing was pushed.
  - `tests/test-hooks.sh`, 2026-11-29: 1 FAILED / 176 passed / 177 total on both
    attempts, in a gate at a load of 91 on a 32-core host, so the gate read
    `fail`. The same head passed at a load of 11 to 20, and the suite passed 3
    of 3 runs capped at 20% of a CPU. Suspects, none confirmed: the memory-sync
    cases, which wait at most 2 s (10 × 0.2 s) for a backgrounded push, and "a
    hanging content probe is killed by the in-script bound", which allows 8 s
    around a `timeout 5`.
  - `tests/test-kimi-hooks.sh`, 2026-11-29: 1 FAILED / 159 passed / 160 total in
    the post-merge gate on main (all 10 jobs at once), then passed on the rerun,
    so the gate read FLAKY. It did not come back in 9 runs of the same tree (1
    alone, 8 at once) or in 2 runs capped at 20% of a CPU. Its one asynchronous
    step is memory-sync's background push, which two cases wait up to 5 s for;
    nothing shows that it was the one.
- [ ] 🔵 **`tests/test-ensure-dev-server.sh`'s no-setsid-no-perl cold start
  flaked twice on loaded gate hosts** (STATUS unreachable). #419 added
  diagnostics that print what the script said and the server log when it fails;
  the cause is unknown. Read the next failure's output before changing a wait.
- [ ] 🔵 **Quota-aware dispatch.** Runtimes are cooled down only after a
  rate-limit error. Reading each runtime's remaining quota (`codex-usage`,
  `kimi-usage`, the Claude Code statusline data) before a launch would move work
  earlier.
- [ ] 🔵 **Gates on another host, launchd on macOS, notifications.** A Mac runs
  the daemon as a detached process with no restart; gates run on the
  dispatcher's host only; nothing tells the owner when a task blocks except
  `status` and `blockers.md`.
- [ ] 🔵 **Claude's partial-message log size.** `--include-partial-messages`
  makes every token visible progress, so a long turn never reads as a stall,
  but a worker's log grows with every token. Measure it on a long task and cap
  or rotate if it matters.
- [ ] 🔵 **What scenario selection leaves of fast-run's mutation tests.** On
  2026-12-01 each fast-run mutation began running only the scenario that
  catches it (`ONLY` in `orchestrator/tests/can_fire/fast_run.py`). Measured on
  one 32-core host, fast-run's 132 tests in `test_self_tests_can_fire.py` went
  from 624 s to 376 s. Half of the rest comes from two costs that change left alone:
  - Three mutations fail only when `World.run`'s hang guard fires, after 45 s
    (up to three times that on a loaded host): 136 s. Every scenario that
    catches them waits for it. A scenario-level check that fails as soon as the
    property breaks would cut this; a shorter guard would not, since fixed
    limits of 15 s already failed correct runs.
  - `test_the_unmutated_self_test_passes` runs the same full suite once per
    fast-run module, eight times (53 s here, more on a 4-core hosted runner),
    because every module hands `--self-test` to `fast_run_selftest.main`. One
    run per distinct suite would do. A broken module entry point still fails
    that module's mutation tests, which run through it.

## 2026-12-13 harness-friction goal

The owner asked for one detailed goal for four measured frictions: compaction,
polling, Workflow tails and the session opening. It lives in
[docs/goals/2026-12-13-harness-friction.md](docs/goals/2026-12-13-harness-friction.md):
what is wrong, the fix, and the numbers that say it is fixed. The open items are
here; the goal file carries no checkboxes. Order: W0 first, then W1 and W2, W3,
and W4 last on the owner's yes. Nothing in it deletes a hook, skill or rule (#238).

W1.1 and W2.1 are in the [execution queue](#execution-queue). W0 shipped
with a [matched-window replay](docs/goals/2026-12-13-harness-friction.md#w0-replay).
The exact transcript cut was never saved. On a common UTC cutoff both
instruments matched the original scripts. All 479 frozen runs matched.

- [x] 🟠 **W0.1 `context-census.py` per session.** Compactions per main session
  (buckets 0/1/2/3–5/6–10/11+, interactive and headless apart), session span,
  first-reply context, `/handoff` and `/pickup` uses, tool-result text by tool
  and Bash output by size and command. Self-test plus a mutation per guard.
  Done when it reproduces the frozen 2026-12-13 figures (176 interactive
  sessions, 1,813 compactions, 37 with 11 or more; 85.0% Bash) on the same
  transcripts. Goal § [W0](docs/goals/2026-12-13-harness-friction.md#w0--measure-first).
- [x] 🟠 **W0.2 `workflow-scorecard.py --polls --summary` across sessions, with one shared
  matcher.** Polls by kind, repeats of one target within 15 minutes, and the
  poll turns' processed tokens and share. The matcher is one module that W2.1's
  hook imports. Done when it reproduces 21,159 polls of 145,753 Bash calls,
  5,701 repeats and the 13.3% token share on the same transcripts.
- [x] 🟡 **W0.3 Workflow script shape per run.** A `shape` field (pipeline only,
  `parallel()` only with one call or two or more, both, serial) read from the
  launching script, kept in the ledger, plus a weekly list of the 10 worst runs
  with the unit that ran alone. Done when the 479-run table in the goal
  reproduces. The ledger has had nothing appended since its seed (owner item
  "schedule the run ledger"), so the baseline row is written by hand.

- W1.2, the owner's own words in the compaction note: the existing item "Put
  what the user asked into the compaction note, mechanically" (§ 2026-10-26
  radar sweep follow-ups), with its provenance item "The compaction note's
  queued 'owner's last words' must keep role provenance" (§ 2026-10-05 radar
  sweep follow-ups). Tick them there.
- [ ] 🟡 **W1.3 Hand-off nudge.** `pre-compact.sh` counts compactions per
  session under the runtime directory. A PostToolUse hook adds one line when
  `land-pr.py` or `gh pr merge` succeeds after two or more compactions: run
  `/handoff`, then `/clear` or start a new session. The third compaction's
  restore carries it once. Never in a subagent or a worker. Target: at most 6%
  of interactive sessions compact 11 times or more (21%, 37 of 176, measured at
  `autoCompactWindow` 350000; re-base it if the #175 trial changes the window).
- [ ] 🟡 **W1.4 NOW.md in the five most-prompted repositories, on the owner's
  go.** They got 1,357 of the owner's 1,503 main-thread prompts in the window,
  and none has a NOW.md; this repository, sixth with 64, does. Each file comes
  from `configs/templates/NOW.md` through that repository's own PR, which also
  adopts the template's rule that each writer changes only their own line.
  Done when a fresh session there shows the "Current work" block.
- [ ] 🔵 **W1.5 Decide on a read nudge after W0.** Bash output is 85.0% of
  main-thread tool-result text (sed 24.0%, git 15.1%, cat 10.7%). Design a
  nudge toward `Explore` or `wf-reader` only if reading still dominates once
  W1.1–W1.3 are in.
- [ ] 🟡 **W2.2 Warn → deny, after 7 days.** Label 50 fires. If at least 90%
  were real polls, deny a repeat of one target within 5 minutes, naming the
  alternative. Otherwise fix the matcher and warn another week. Targets, 30
  days later: polls at most 5% of main-thread Bash calls (14.5% measured),
  repeats at most 1,000 (5,701), poll turns at most 5% of processed tokens
  (13.3%).
- [ ] 🟡 **W3.1 Preflight warning on multi-barrier `parallel()`-only scripts.**
  `workflow-preflight.sh` warns, never denies, on two or more `parallel()` calls
  and no `pipeline()`, unless a `// barrier: <reason>` comment says why. It
  would have fired on 27 of 479 recorded launches, whose outlived share was
  24.0%. Goal § [W3](docs/goals/2026-12-13-harness-friction.md#w3--workflow-runs-end-on-one-straggler).
- [ ] 🟡 **W3.2 The sizing rule rides on every fan-out warning:** more units
  than slots, largest first, split a unit expected past twice the median,
  detach long external jobs. Targets on at least 100 runs launched 7 days after
  W3.1 and W3.2: outlived at most 9% of makespan (12.6% measured), runs losing
  15% or more at most 25% (40%).
- W3.3, detaching long jobs so they outlive the agent: the guidance half of
  "Foreground waits longer than 5 minutes expire the subagent prompt cache"
  (§ 2026-10-22 Workflow efficiency audit). Tick it there.
- [ ] 🟡 **W4.0 Instruction arm for the replay harness, no spend.** The
  model-tier A/B harness (`docs/research/model-tier-ab/`) gains an arm. The arm
  runs its 8 known-answer fixes in headless sessions whose config directory
  holds the full global file, or the file minus one group. Same grader and
  leak check, covered by `test_model_tier_ab_harness.py`. Goal § [W4](docs/goals/2026-12-13-harness-friction.md#w4--every-session-opens-heavy-relocate-never-delete).
- [ ] 🟡 **Owner: W4 replay spend.** A 3-agent pilot (about $9–18 at list
  price), then about 40 agents for four groups at one repetition (about
  $115–235), from subscription quota. Or drop the relocations.
- [ ] 🔵 **W4.1–W4.4 Relocate one group per PR, each on the owner's yes.**
  Each PR moves its block verbatim, leaves a one-line pointer, tests that the
  new home arrives when needed, and replays the full file against the file
  minus the group (floor: two net solves).
  - [ ] README & Docs (2,059 chars) → a path-scoped rule in `configs/rules/`.
  - [ ] CI (7,341 chars) → `/green` and `docs/ci-gates.md`; about 5 lines stay.
  - [ ] Merge, then test (3,452 chars) → the merge skill and `land-pr.py`;
        3 lines stay.
  - [ ] Workflow scripts (2,947 chars), also tracked as "Move the
        Workflow-script rules behind progressive disclosure" (§ 2026-11-14
        harness-weight research): one rules file read before writing a
        script, plus the preflight warnings.
- W4.5, this repository's CLAUDE.md (54.8k chars): the existing item "CLAUDE.md
  mixes incident history into current instructions" (§ 2026-11-28 doc-structure
  review), one group per PR. Tick it there.
- [ ] 🔵 **W4.6 The private tail (outside this repository).** The machine map
  and the CI-hardware table (about 6.5k chars) move into private files that the
  skills needing them already read. The line that defines "artifact" stays.
  Done when the deployed global file is at most 30k chars (48.6k measured).
  With W4.1–W4.5, a fresh session here opens at no more than 70k tokens
  (81.4k measured).
- [ ] 🟢 **Measure every target and record the outcome at the top of the goal
  file.** Then it becomes history, and the `docs/README.md` row moves to History.
