# TODO — Clade

[Review outcomes and duplicate entries](docs/archive/TODO-review-2026-12-14.md)

[Closed entries through 2026-12-14](docs/archive/TODO-2026-12-14.md)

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

Use `--lane all` to include nested work, even under checked parents.
`--lane queue` shows the current order. `--lane owner` lists items marked
**Owner** that require a decision, access or approval. `--lane evidence`
lists **Evidence** items waiting for a sample, host or trigger. All other
open work is in `--lane backlog`. Combine any filter with `--json` for the
full text and line numbers. A parent can have children in other lanes.

- [ ] 🟡 **Compare paired fixtures for the remaining guardian disagreements.**
  A past replay found 160 disagreements in 20,111 commands. Of those,
  48 involved a missing Codex self-termination check. eb019712 added
  that check. Of 73 differences in a new sample, 12 were one-sided
  rewrites of multiline inputs. Separate quoted data from commands that
  would actually run. Check the nine PR and gate refusals against the
  intended coverage of each runtime. Pin each defect with a synthetic
  pair before changing either hook.
  See the [original breakdown](#guardian-replay-baseline).
- [ ] 🟡 **Retain independent evidence receipts in the controller.**
  The offline verifier rejects a replacement history with a valid local
  chain when given the original digest. The remaining step is to retain
  each committed receipt outside worker write access. Verify retrieval
  after a restart and refusal of worker writes. Never bootstrap trust from
  an existing task database. See the [scope](#evidence-store-boundary).

## Needs the owner — reconciled 2026-11-06

> This dated index covers work that needed the owner at the last review.
> Run `python3 configs/scripts/todo.py --lane owner` for the current list.
> These items may require quota, a login, access to a machine, an external
> action or an explicit decision.
> Each line names the item that tracks it. **Tick the checkbox there, not here**,
> so this list stays an index and nothing is open in two places. Built
> 2026-11-06: all 86 open items and the 39 owner or decision mentions inside
> ticked items were classified, and a skeptic per chunk tried to refute each
> claim against the repository. 25 of 26 claims held (21 decisions once
> duplicates merged); the one refuted, a scrub of two transcripts that no longer
> exist, was closed. Recheck later additions before acting on them.

**Time-sensitive: data is being lost, or the trigger has already fired**

- After a Claude Code upgrade, compare the bundled skill budget with the
  live listing and rerun the selection cases. See
  [the listing checks](#2026-09-20-skill-listing-budget-follow-ups).
- The context-policy trial remains on one host. Its direct quality test
  (proxy 6) is 15–20 paired live known-answer runs; approve that quota:
  [§ 2026-11-05 context policy](#2026-11-05-context-policy-follow-ups), "Finish the trial before changing the default".

**Spend: approve or drop**

- The one-off instruction and model-tier pilots ran. Expanding either pilot
  requires a separate quota decision. See [W4](#2026-12-13-harness-friction-goal)
  and [the implementation replay](#2026-11-05-idea-essay-sweep-follow-ups).
- A paired known-answer A/B before a lean `wf-analyst` agent type is built:
  [§ 2026-11-05 context policy](#2026-11-05-context-policy-follow-ups), "PR 4 — a lean `wf-analyst` agent type".

**Decisions the text reserves for the owner**

- W4.1–W4.6 still require a decision on each relocation after the paired
  evidence is in. See [the harness goal](#2026-12-13-harness-friction-goal).
- Give invariants one declarative home, or keep them where they are:
  [§ Research follow-ups](#research-follow-ups--reconciled-2026-07-28),
  "Decide whether invariants deserve a declarative home".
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

- [ ] **Owner** Validate the browser project/task flow with representative users
  and a real provider on a disposable repository. Include a physical phone
  and a screen reader. The same 11 project and keyboard fixtures passed on
  Chromium, Firefox and WebKit. Chromium also passed the reduced motion
  and 200% zoom checks.
  Those checks do not measure model execution, delivery or adoption.
- [ ] **Owner** Evaluate GUI installation/distribution after that trial. Current startup
  remains `./orchestrator/start.sh`; a desktop package, hosted service and
  native-session observer are separate from the local GUI workflow. See
  [design decision](docs/design/gui-first-web.md).

## Codex plugin update compatibility

- [ ] **Evidence** Retire the retained-cache workaround only after an upstream Codex release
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

- [ ] **Evidence** **Conditional watch:** add Beads-style agent-filed note-to-self entries
  only when measured loop-runner cross-iteration context loss recurs.
  *Condition checked 2026-08-29: not triggered — no such loss has been measured
  since the watch was filed. Still waiting on evidence, not on work.*
- [ ] **Evidence** **Conditional watch:** after one stable release reports zero compatibility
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

- [ ] **Owner** **Decide whether invariants deserve a declarative home.** The article's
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

- [~] 🔵 Orphan agents — **WON'T FIX.** "Referenced by no skill" is the wrong liveness test: agents are invocable directly, `paper-reviewer` is documented in `docs/how-it-works.md`, and `second-opinion-gemini` has contract tests. The same criterion would condemn `code-reviewer` and `type-checker`.

**Opened by the same wave** — found while fixing the above, none of it in the original audit:

- [ ] **Owner** 🔵 **Decide whether a reaction should be able to stop a worker.**
      Keep alerts advisory pending an explicit cancellation policy. The
      `abort` action maps to CRITICAL and dispatches no kill path, which is
      honest but not the original intent. Wiring one needs a worker-side
      contract first: what the task's status becomes, whether it is retried,
      what the evidence bundle records, and whether a regex match on a poll
      string is enough evidence to end a run. Referenced from the comment at the
      top of `orchestrator/reactions.py`.

- [ ] **Owner** 🔵 **Kimi footer quota: upstream the payload, retire the spawn.** `/kimi-usage`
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

- [ ] 🟡 Anthropic's documented fix for the other half of the prompt-cache miss —
      stagger a fan-out so the first response primes the shared prefix before
      the rest are sent — is not implemented. Only the system-prompt half is.
      Claude Code already does this inside its own Workflow runtime.
- [ ] **Owner** 🟡 Adversarial verification with N skeptics is measurably overspent:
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

[Closed entries](docs/archive/TODO-2026-12-14.md)

## 2026-09-19 design-sense-as-rules follow-ups (PR feat/design-rules)

- [ ] **Owner** 🟡 `design-lint source` thresholds are the essay's numbers (4-px grid, ≤2 families, 4–6 sizes, 3–4 weights, ≤4 radii, ≤3 shadows, 400 ms, 16 px), not measured fire rates. Measured once on business/company-os (579 files): 643/1950 spacing off-grid (33%), 411 `transition-all` sites, 114/585 durations > 400 ms — a mixed tree, not a clean one. Run it on a tree the owner considers clean, record the WARN counts per check in the script docstring, and only then decide whether any WARN deserves a threshold rather than "each site needs a written reason".
## 2026-09-20 skill listing budget follow-ups

- [ ] **Evidence** Recheck the bundled skill reservation and selection after
  upgrades. A 2.1.347 Haiku 4.5 control with 200k context reported 163 skills,
  67,393 characters and an 8,000-character budget without overrides. The
  installed settings fit the local listing check. The control and the
  estimator count different sets of skills, so their difference does not
  establish a new reservation. Recover the original seven prompts for a
  comparable selection run before changing `RESERVED_CHARS`.

## 2026-09-20 pace-scale follow-ups

- [ ] **Evidence** 🔵 **`claude-usage-watch.py:_elapsed_pct` hard-codes a 7-day period.**
  Pointed at any longer window it clamps elapsed to 0, and `delta` silently
  collapses to raw usage% while `projected` reads 0 — an "ahead" badge painted
  the low-usage red. It cannot fire today because Claude Code's `seven_day`
  really is seven days, and `test_claude_usage_watch.py` pins the clamp so the
  trap is visible rather than latent. Take the period from the payload if a
  second window is ever surfaced there.
- [ ] **Evidence** 🔵 **The Kimi month window's START is inferred, not read.** Kimi's
  `/api/v1/oauth/usage` returns only `usedRatio` and `resetAt` (verified
  2026-09-20), so `_month_period` assumes the window opened exactly one
  calendar month before the reset. That is right for a subscription renewing
  on a fixed day and wrong for anything else, and nothing detects the
  difference. Revisit with the upstream payload work in the Kimi footer item
  above.

## 2026-09-21 radar sweep follow-ups

[Closed entries](docs/archive/TODO-2026-12-14.md)

## 2026-09-28 radar sweep follow-ups

Digest: `~/.claude/research/radar-2026-09-28.md`. This sweep could search the web
but could not execute `bash`, `python3` or `git`, so everything below that was
built is written and **unrun**.

- [ ] **Owner** 🟠 **Run `/doctor prompt-audit` (Claude Code ≥ 2.1.283, 2026-09-25)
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
- [ ] **Owner** 🟡 **`pre-tool-guardian.sh` does not block fetch-and-execute** (`curl …
  | sh`, `wget -O- … | bash`, `bash <(curl …)`), the execution step of the
  June 2026 agentjacking attack (a crafted Sentry event made Claude Code,
  Cursor and Codex run attacker code, 85% success across the agents tested). The
  guardian's only related rule is the `ssh`/`bash -c` check at line 320. Not
  built unattended: this is the always-on guard, legitimate installers use the
  same shape (`curl -fsSL https://claude.ai/install.sh | bash`), so it needs an
  allowlist decision and a calibration run — and the 2026-09-07 ledger already
  records this guard failing in both directions from textual matching.
- [ ] **Evidence** 🟡 **Label cross-call probes and bare restores.**
  The historical 51 cases included 22 split probes, 14 bare restores and
  five index-only operations. Unstaging is already excluded. #466 adds
  `turn_shadow_hits` to count distinct restored paths edited since the
  last prompt. A missing boundary yields null. Compare new records with
  human labels before changing which restores count as corrections. Even
  a same-turn edit can be a genuine rejection.
- [ ] **Evidence** 🟡 **No evidence gate before a correction becomes a promoted rule.** The
  unattended promoter is `configs/hooks/auto-audit.sh`: 14 days, the root-cause
  allowlist `rule_earns_promotion`, and 2+ projects on the cross-project path; no
  incident count or disprove pass. The claude.dev verification post (2026-11-16)
  asks that a rule recur in at least two PRs, be identifiable from a diff, and
  survive three agents trying to disprove it. Workable split: `auto-audit.sh`
  withholds a rule with fewer than two linked incidents, and `/audit` runs the
  disprove pass. c06ee64b checks a private map of exact rule and event
  IDs to distinct PRs. See [the procedure](docs/configuration.md#check-the-evidence-for-a-rule).
  No direct PR links were present in the legacy sample. Review two
  independent incidents and try to disprove the candidate before enabling
  a gate. Do not infer links from similar text or dates.
- [ ] **Evidence** 🟡 **Measure correction precision and recall on new labels.**
  In September 14 of 45 detector fires were hand-labelled rejections.
  A later replay of 364 messages included 37 rejections. The detector
  reached 66% precision and 51% recall after tuning on those messages.
  This is an in-sample result. Before changing the matcher, run
  `python3 tests/evals/correction_eval.py /private/holdout.jsonl` on
  independently labelled turns, including non-fires. Keep raw examples
  private. The tool in 7f0a3004 reports aggregate counts.
  **2026-11-07:** on the 20 latest correction-detector fires, 8 are corrections by
  hand label — Chinese task briefs and questions fire it — consistent with the
  measured 41–57%. The false fires are also written as `rule_text` into
  `cross-project-rules.jsonl` (862 lines), the raw-prompt field the Mac memory
  `rule-promoter-poisoned-claude-md` already names.

## 2026-10-05 radar sweep follow-ups

Digest: `~/.claude/research/radar-2026-10-05.md`. Same constraint as the last
three sweeps: `bash`, `git` and script execution were gated, so nothing below
that was built has been run.

- [ ] **Evidence** 🟡 **Check whether automating a repeated procedure saves work.**
  The owner asked twice in two days:
  - 10-31, docforensics: "做成这个小工具…而不是每次都靠Agent单独做" ("make this
    into a small tool… rather than relying on an agent each time").
  - 11-01, server-infra: Halo's workflow should become a tool, because
    "不应该用AI操控浏览器处理的…速度慢…稳定性没法保证" ("it shouldn't be handled
    by AI driving a browser… slow… stability can't be guaranteed").
  **2026-12-14** — 00d699fcc7 adds the read-only first slice. Run harness-usage.py --procedures=PROJECT_SLUG --since 30 for triples shared by three or more sessions. The installed tool found nine triples across seven eligible sessions in a 30-day Clade sample. No unreadable, truncated or malformed inputs were reported. A with/without comparison is still needed before proposing a script.

  What we have and lack:
  - `prompt-tracker` notices repeated briefs. `harness-usage.py` now
    reports repeated sequences of tool calls.
  - Field mechanism: SKILL-DISCO (arXiv:2606.26669) distills recurring trace
    subgraphs into "callable, executable, and verifiable procedural skills".
  - Its caution is arXiv:2610.34938 (`\retro`): "18 of 43 lint-related proposals
    recommended a practice regardless of what had happened". Of seven testable
    changes, "four showed no reduction".

  Compare the same task with and without the candidate script. Count
  successful results, elapsed time and manual corrections in both arms.

## 2026-09-23 artifact standard follow-ups (PR feat/artifact-skill)

Study: [docs/research/2026-09-23-artifact-standard.md](docs/research/2026-09-23-artifact-standard.md).
Shipped: `/artifact` skill + references, `configs/scripts/artifact-lint.py`
(24 checks, `--survey`, `--self-test` with 19 pinned mutations),
`configs/rules/artifact.md`, `/landscape` pointer, the internal exemplar page.

- [ ] **Evidence** Confirm the publisher fix is LIVE, not only merged: a smoke page
      submitted without a doctype was still served without one right after the
      merge, so the live checkout had not pulled. Re-run
      `artifact-lint.py --survey` once it has and confirm the failure share
      drops below 5%.

- [ ] **Owner** Work-log template: 93 of 106 hub work-logs lack the four-label header,
      now ordered Human TODO · Blockers · Now · Goal (it was Goal · Now · Human
      TODO · Blockers until 2026-11-22); ship the header in the protocol's page
      template.
      The template belongs to the Hub publisher. Identify its owning
      checkout and release path separately from Clade's preflight.
- [ ] **Evidence** Measure reading, not only structure: page-level reads from the hub's
      access logs, so "legible at a glance" becomes a behaviour, not a claim.

## 2026-10-03 plugin validator pin follow-up

- [ ] **Evidence** 🟡 **Resolve the plugin-root CLAUDE.md warning, then unpin the validator.**
      `.github/workflows/validate-plugin.yml` installs Claude Code CLI 2.1.287
      because 2.1.288+ warns "CLAUDE.md at the plugin root is not loaded as
      project context" and `--strict` fails on it. The marketplace entry's
      `source` is `./`, so the repository's own development CLAUDE.md sits at the
      plugin root. Options: move the development context to `.claude/CLAUDE.md`
      (every script and doc that names `CLAUDE.md` moves with it, including
      `check-ci-checklist.py`), or give the plugin its own source directory.
      Done when `claude plugin validate . --strict` exits 0 on the newest CLI and
      the pin is bumped.
      **Rechecked 2026-12-14.** Local 2.1.331 reproduced the single root
      warning. The component check now loads 150 skills and 40 agents.
      Keep the pin until strict validation and component counts both pass.

## 2026-10-03 local-gate findings (from the conversation-mode delivery)

[Closed entries](docs/archive/TODO-2026-12-14.md)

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

### Evidence store boundary

The shell loop writes ordinary logs. The orchestrator checks a digest
chain in its task database. The 50 passing evidence and sandbox tests
establish neither a separate anchor nor that a worker cannot replace it.
On 2026-12-14 a Linux child using the worker's Landlock plan could open a
synthetic loop log and the temporary task database for writing. The same
child could not open the disposable Git config for writing. No bytes
changed and the original evidence still verified. This checks permissions
on a local fixture only. The [queue](#execution-queue) tracks the remaining work on
independent receipt storage.

## 2026-10-12 radar sweep follow-ups

Digest: `~/.claude/research/radar-2026-10-12.md`. Weekly cron run; `bash`,
`git` and file writes outside `$HOME`/repo were gated, `python3 -c` and `jq`
ran. The 2026-10-05 🔴 ("radar's fixes never land") is CLOSED: the reflog shows
the backlog committed and rebased onto `origin/main` on 2026-10-10. Built this
run without being able to run it: the same-command-edit probe signal, verified
and landed 2026-10-16 in #124 (item under 2026-10-05 above). This run's
uncommitted edits sat in the checkout of an unrelated branch for four days. Queued here:

- [ ] **Owner** 🟡 **Promoted rules have no half-life.** 93 `[auto-promoted …]` lines in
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

### Guardian replay baseline

The October comparison counted 59 delete commands blocked only by the
mirror and 35 rewritten only there, plus smaller categories. Replay the
original 20,111 inputs before reporting a change from that baseline.
Commit 5f891330 gives the sampling recipe. If that private corpus is no
longer available, label a fresh sample as a new baseline. The paired tests in
`tests/test-pre-tool-guardian.sh` now cover self-terminating pkill commands.
On 2026-12-14 both hooks read 2,921 distinct main-thread Bash inputs
mentioning rm or pkill from the previous 30 days. No commands ran. The
hooks differed on 73 inputs.

- 43 were warnings from the shell hook only. Shell traps accounted for
  40, ephemeral paths for two and a shared checkout for one.
- Nine rewrites matched after normalizing the hook name in the diagnostic.
- The shell hook alone refused six PR checks and three gate checks.
- The shell hook alone rewrote seven inputs and the Python hook alone
  rewrote five. All 12 contained newlines, single quotes and `<<`.
  Those markers alone cannot identify executable shell syntax.

Paired synthetic tests uncovered a separate defect. An apostrophe on
a later line could suppress the check on a leading delete or cause a
literal example printed by `echo` to be rewritten. The focused correction
preserved all 2,921 recorded verdict pairs, including the 12 one-sided
rewrites. The sample includes mentions in plain text and uses a neutral
working directory. It cannot establish a change from October.
A separate static parse of that same sample found only quoted or embedded
mentions in ten of the twelve one-sided rewrites. Two did not parse cleanly.
Embedded text can itself be input to another interpreter. Neither finding
establishes whether a command would run. The remaining work is in the
[execution queue](#execution-queue).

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

### Speed and cost levers (guidance plus hooks)

### Silent failures (outcome)

- [ ] **Evidence** 🟡 **Usage-limit nulls hide inside "completed" runs.** 90 agents (32
  agent-h) died on usage limits (46 weekly, 44 five-hour). 64 of them were in 16
  runs reported `completed`, and at least one run (`wf_c0717cfa-12b`) shipped a
  judgement whose audit and critic the lead filled in alone.
  `resumeFromRunId` was used on 4 of 324 launches. Fix: guidance that a script
  counts nulls per stage and returns `{incomplete, failed:[labels], resume}`
  instead of feeding nulls downstream. Add a pre-launch quota gate: 7-day ≥ 90%,
  or 5-hour plus projected burn ≥ 100%, means defer or switch account. That gate
  would have deferred 77 of the 82 metered losses. Guidance half DONE
  2026-10-23 (`configs/CLAUDE.md` § Adaptive Delegation, "Workflow scripts").
  **2026-12-14** — 6573d74ead closes the dashboard gap. Projected per-run burn remains unavailable. The current gate warns on recent readings.
  Revisit projected burn once an estimate is available before dispatch.
  Keep the existing freshness checks and warnings until then.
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
  - [x] An account swap inside one profile (a re-login to another account) can
    still show the previous account's reading: up to 5 minutes from the fresh
    cache, up to 7 days from the stale fallback when the API is down. The cache
    records no account. Store an account hash with it and drop a mismatch.
    **2026-12-14** — #378 keys cached usage to account identity.
  - [x] Dormant layer, same blind spot: `orchestrator/server.py` reads
    `~/.claude/usage-watch-cache.json` (:1131), `stats-cache.json` (:1048) and
    `projects/` (:1077) from fixed paths, ignoring `CLAUDE_CONFIG_DIR`. The
    :1131 reader also expects keys this cache never holds (`usage_pct`,
    `elapsed_pct`, `remaining_days`), so its pace is always 0; a path fix alone
    would not make it correct.
    **2026-12-14** — 6573d74ead reads stats, transcripts and the real weekly window for the active profile. Profile and cache tests passed. The service remains dormant.
## 2026-10-23 committer push-target follow-ups

[Closed entries](docs/archive/TODO-2026-12-14.md)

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

- [ ] **Evidence** 🟡 **Finish the trial before changing the default.** The
  single-host opt-in stays in place. A main-thread sample confirmed the
  expected compaction range and the paired tool-error change was below the
  proposed rollback threshold. This leaves the direct quality comparison,
  manual labels and comparable usage baselines open. Baseline frozen and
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
- [ ] **Owner** 🟡 **PR 3 — flip `enabled_by_default` to true, only after the trial passes.**
  It then rolls out fleet-wide through `fleet-install.sh`. Update, in the same PR, the
  cases in `tests/test-context-policy-install.sh` that pin "a plain install writes
  nothing" against the shipped policy, and record the trial's numbers in the commit.
- [ ] **Owner** 🔵 **PR 4 — a lean `wf-analyst` agent type**, after a paired known-answer A/B
  the size of the 2026-10-23 effort A/B. Upper bound on the saving about 5.5B tokens
  (at most 6.7%), an overestimate.
- [ ] **Owner** 🔵 **PR 5 — an agentType preflight suggestion**, only at 80% precision or
  better on hand-labelled sites; a script-level rule would fire on 407 of 448 scripts.
- [ ] **Evidence** 🔵 **PR 6 — Kimi k3 per-model override**, insert-if-absent
  (`[models."kimi-code/k3".overrides] max_input_size = 350000`, compaction at
  297,500), when Kimi is used again and after a subagent simulation: the override
  also applies to k3 subagents.
- [ ] **Owner** 🟡 **Re-verify the server-side window tier on every Claude Code upgrade.** In the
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
- [ ] **Owner** 🔵 **Still unverified:** 2.1.318 was read from the binary, never run; whether a
  project-scope `.claude/settings.json` `autoCompactWindow` is honoured; compaction
  latency at 300–350K (the 97 s median was measured only near 967K).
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

- [ ] 🔵 **Deferred, M: `/iloop --reset-every N`.** Split out of the context-inertia item above,
  whose S fix shipped without it. A Stop hook cannot clear context, so this needs an external
  driver; the counter-evidence there (arXiv:2610.35971) argues for resetting on a fixed length,
  size or plateau, never on a predicted failure, and not at all for short tasks.
- [x] 🔵 **Unverified: these leads never got the skeptic pass (rank cap).** All three got a
  verify-first pass on 2026-11-06. The Jain pilot below leaves the full
  comparison open.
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
  - [ ] **Owner** Jain, *Are Harnesses Worth the Cost?* (martinfowler.com, 2026-10-13): a model-tier A/B for
    implement stages, extending the 10-23 effort A/B. Verify-first pass 2026-11-06: neither
    claim refuted. `bounded-implementer.md` said nothing about its verifier being read-only, and
    the ledger's 239,334 Workflow API calls were 98.2% Opus 5.5 with no implement stage ever
    measured at another tier.
    Only a larger comparison remains undecided.
    - [x] (a) DONE 2026-11-06 (docs/bounded-implementer-readonly, #187): `bounded-implementer` and its
      Codex twin `clade_cheap_worker` now treat the verifier, the tests it runs and their
      fixtures as read-only, add test cases without weakening existing ones, and report a wrong
      verifier instead of editing it; both descriptions tell the lead so.
      `test_native_delegation_agents.py` reads all three copies the runtimes load. It is an
      instruction, not a control: nothing blocks the write, and a path guard like wf-reader's
      would need the lead to hand the hook the verifier's paths.
    - [ ] **Owner** Decide whether to expand the implementation replay.
      One fixed `scanhealth` task ran in isolated headless clients. Both
      medium-effort patches passed the independent verifier. The xhigh
      attempt reached its budget cap and its partial patch failed.
      This is one task with bounded tool access. Keep model defaults unchanged.
      The larger Workflow protocol remains in
      [the replay plan](docs/research/2026-10-23-workflow-effort-and-reader-ab.md).
  - [x] LangChain, *Agents Are Going Async* (2026-11-05): `codex-orchestrate` has no recorded pgid
    for cancel and never uses `codex exec resume`. DONE 2026-11-06 (docs/codex-orchestrate-steer, #184):
    both claims survived the verify-first pass; the skill gained § Steer, cancel, follow up
    (dispatch records the wrapper's pid, cancel signals its whole session, resume takes `-C` and
    every flag again), pinned by `test_codex_orchestrate_recipes.py`. Still open: no check
    reached a model, because the checking Codex profile was logged out, so recall after resume
    is unobserved and the research row's "~4x tokens" stays unmeasured.
    - [ ] **Owner** Log the checking Codex profile back in. Until then no
      `codex-orchestrate` resume check reaches a model. Listed in § Needs the owner.
- [ ] **Owner** 🔵 **The two macOS hosts of the local fleet list are not on the 2026-11-06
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

- [ ] **Owner** 🟡 **82 memory files in 14 legacy store directories reach no session** —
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

- [ ] **Evidence** 🔵 **Codex is designing native memories** (openai/codex#12567, 2026-10-28 →
  11). Clade's Codex surface (`plugins/clade`, `~/.codex`) carries none today;
  when it ships, decide whether the synced project memory is exported to it or the
  two stay separate.

**Open — rules:**

- [ ] **Owner** 🟡 **The manual half of the rules loop is not running.** `/audit` was invoked 0
  times in 30 days (harness-usage) while every session start says "37 older rules
  not shown — run /audit"; only the hook-side auto-audit runs (last 2026-11-04, "no
  changes needed"). Decide: make the auto-audit run the promotion step, or schedule
  `/audit` from `radar-cron.sh`. The existing **Most "explicit corrections" are not
  corrections** item carries the 2026-11-07 false-correction measurement; the
  existing **`rule-effectiveness.sh` cannot fire** item carries the dead-instruments
  and scorecard cross-reference.

## 2026-12-15 sync-store wedge follow-ups

- [ ] **Host state** Remove `corrections/stats.json` and `memory/.sync-cooldown.json`
  from the sync store once every host in it runs the hooks that write them beside
  the store. Until then a deletion conflicts on a host that still writes them
  (docs/configuration.md, "The store that stopped syncing in silence").
- [ ] **Sync** A new file the privacy filter withholds blocks syncing when another host
  pushes a file of the same name: the rebase and the merge both refuse to overwrite
  an untracked file. It is recorded (`unresolved-conflict`) and nothing is lost, but
  it never clears by itself.
- [ ] **Sync** A store whose branch has no upstream never pushes, and `sync-push.sh`
  exits 128 with no message and no backoff record.
- [ ] **Tests** `tests/test-correction-pairing.sh` fails 6 of 318 on macOS, before and
  after this change: the hook records `/private/var/…` and the fixture expects
  `/var/…`. Resolve the fixture root with `pwd -P`.

## 2026-11-08 follow-ups from verifying the 2026-11-07 fleet

[Closed entries](docs/archive/TODO-2026-12-14.md)

## 2026-11-09 ScientistTwo review follow-ups (#220, #221, loop attempt ledger)

Read arXiv:2609.19644 (ScientistTwo) against `/loop` and `paper-reviewer`. Landed:
no-op tasks no longer check off goal items (#220), the loop's attempt ledger with
parking after 3 misses, and the `paper-reviewer` integrity audit (#221). Not done,
deliberately:

- [ ] **Evidence** 🟡 **Verify the loop suite on a native Mac after the portability fixes.**
  Six of ten original failures came from a parsing fixture that depended
  on GNU sed. The others involved state persistence, checkpoint recovery
  and the absence of setsid.
  **Rechecked 2026-12-14.** fa743afe90 covered parsing and missing setsid.
  A Linux simulation rejecting GNU in-place sed reproduced the three state
  failures. 86913465 uses the real JSON helpers and checkpoint recovery.
  All 281 Linux checks passed. Run the suite on a native Mac before closing.

- [ ] **Evidence** 🔵 **The Mac cannot run `ci-local.py`**: every job is `runs-on: ubuntu`, so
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

- [ ] **Evidence** 🔵 **Anti-hack sentence in the /loop Tier 2 worker rule** ("if the target
  looks infeasible or a test looks wrong, say so in `.claude/skipped.md`; do not
  hard-code or edit the check" — the wording that took Sonnet 4.5 from 53% to
  20% on impossible tasks, outside Claude Code). Not added: no Clade incident,
  and the exits already exist. **Reopen** on the first HOLDOUT CHANGED, HOLDOUT
  FAILED under a green verify, "verify_cmd changed mid-run", or test-integrity
  signal on a /loop worker diff (instruments from #189, never yet exposed to a
  run). Measure as an A/B on Clade's own runs judged by the holdout, never by
  self-report.
- [ ] **Evidence** 🔵 **/iloop `--verify-cmd`**: reopen at the first transcript showing
  `iloop: Completion promise matched` (0 across 41 project dirs on 2026-11-09).
  A verify command stored where the model can edit it is not an outside judge.
- [ ] **Evidence** 🔵 **Loop-outcome reader** (exit reasons, zero-item iterations and gaming
  signals across the fleet's `loop.log`s). Build after 10 or more real /loop
  runs post-#189; today it would report over a zero denominator.
- [ ] **Owner** 🔵 **Pilot the reframe procedure by hand before building a skill.** The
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

- [ ] **Evidence** 🔵 **Tripwire: native auto-dream turns on.** Any `.claude.json` whose
  `cachedGrowthBookFeatures.tengu_onyx_plover.enabled` is true (`jq
  '.cachedGrowthBookFeatures.tengu_onyx_plover' ~/.claude.json
  ~/.claude-profiles/*/.claude.json`; all 5 read false on 2026-11-09). Then decide: (a) `MEMORY.md`
  merges as `union` in the store, so a line one host's dream prunes comes back from
  another host's edit — shown on a scratch repo, not on the live store; (b) each
  profile dreams over its own transcripts only, so pick one owner or accept partial
  views; (c) a dream on one host deletes a topic file another host still links.
  The lock and session logs are already ignored (#227).
- [ ] **Evidence** 🔵 **Native age warning reads mtime, and the store resets it.** 2.1.283 adds
  "This memory is N days old … verify against current code" to a recalled topic
  file when its mtime is over a day old; index lines never get it. A pull or an
  adoption copy rewrites the file, so `orchestrator-gui-dormant.md` (`modified:`
  2026-09-02) carried its 2026-11-07 adoption mtime and read as two days old.
  Candidate: after a pull, `touch` each changed memory file to its `modified:`
  stamp (BSD and GNU both take `touch -t`). Not built: no outcome measured — a
  2-day warning still says "verify". Reopen if a session acts on a recalled note
  that the true age would have flagged.
- [ ] **Owner** 🔵 **832 of 1,122 index lines across 59 store indexes run past ~150
  characters**, the native prompt's own guide; none of the 59 is near either cap
  (largest 97 lines, 17,778 characters). Clade's was trimmed by hand; the rest is
  each project's own. Watched by `sync-health.sh` at 80% of the cap.
- [ ] **Evidence** 🔵 **Unverified, from the completeness critic:** 5 path-keyed store dirs (81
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

- [ ] **Evidence** 🔵 **`stop-check.sh` under headless `kimi -p` workers.** Kimi's single Stop
  continuation could nudge a dispatched worker to commit despite a "do not commit"
  brief. Not observed in the Kimi worker runs of 2026-11-12. Candidate: return early
  under `CLADE_WORKER_TASK_ID`, as `correction-detector.sh` already does.
- [ ] 🔵 **`rule-injector.sh` and `post-edit-check.sh` are not ported.** Kimi's
  PostToolUse is fire-and-forget, and only UserPromptSubmit injects context. Their
  output could be queued and delivered on the next prompt. Unbuilt. Its precondition
  is met: the path-scoped channel survived its re-measure (2026-11-16, and again on
  Claude Code 2.1.331 on 2026-11-26), so the port can be designed.
- [ ] **Evidence** 🔵 **Upstream: print-mode subagents time out at 0 ms. Fixed on kimi-code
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
- [ ] **Owner** 🔵 **Unverified live:** the single Stop continuation, interactive-TUI rendering of
  `<hook_result>`, a hand-typed `/skill:<name>` for a hidden skill in the TUI (print
  mode does not parse it), the skill view under Git Bash on Windows (symlinks), and a
  real Python 3.9 install (only simulated by hiding `tomllib`). `clade-explorer`'s
  allowlist was verified live on 2026-11-13 (`docs/kimi.md`).

## 2026-11-14 harness-weight research follow-ups

From `docs/research/2026-11-14-harness-weight.md`: what Anthropic, OpenAI and
Google say about a heavy harness, read against Clade. The owner asked for research
only and for nothing to be deleted; every item here proposes, none removes.

- [ ] **Owner** 🔵 **Sort the context-injecting hooks into rule vs preference, then measure
  them.** Anthropic's Claude Code docs: a rule that "can't have exceptions" belongs
  in a hook; "if you have hooks for things that are only preferences, delete them
  and let Claude decide." Over 30 days (main thread, 467 transcripts) the
  injectors fired: `post-tool-use-failure` 1,315, `rule-injector` 1,076,
  `post-compact-reinject` 355, `session-context` 176, `correction-detector` 108,
  `skill-suggest` 86, `workflow-preflight` 68, `prompt-tracker` 41; the Stop
  prompt hook judged 3,140 turn ends. A fire is not an effect. Label each one
  first, then put the preference ones into the half-life ablation as an arm.
  For the opt-in comparison, remove suggestion text first
  (`skill-suggest`, `prompt-tracker`, `post-tool-use-failure`). Keep state
  restoration and rule delivery intact. Separate advice from enforcement
  in mixed hooks before testing them. Use the same tasks and scoring as
  the promoted-rule ablation. This is a proposed experiment only.
- [ ] **Owner** 🔵 **State each instruction once.** The project CLAUDE.md says the general
  rules are "NOT repeated here", then repeats the 1500-line cap with the reason
  the global file retired ("Read tool default = 2000 lines"); the
  `pipeline()`-over-`parallel()` rule is in both files. Left for the owner's
  `/doctor prompt-audit` pass rather than edited here, because the owner asked for
  no deletions in this round.
- [ ] **Owner** 🔵 **Move the Workflow-script rules behind progressive disclosure.** 2,853
  chars of them sit in the always-loaded global file (`configs/CLAUDE.md`
  § Adaptive Delegation) and matter only while a Workflow script is written.
  Clade already has a narrower channel: `workflow-preflight.sh` runs on every
  Workflow call (68 context injections in 30 days). Candidate, not decided: the
  preflight fires after the script is written, not before, so rules that shape the
  script's design would arrive late; and the project CLAUDE.md "Code Rules" section
  points at the current location.
  **W4.4.** Keep a preflight warning and load the full rules before writing
  the script. Check delivery timing and replay against the two-net-solve floor
  before moving the always-loaded instructions.
- [ ] **Evidence** 🔵 **Re-run the harness-weight check at the next frontier model release.**
  Anthropic: "when a new model lands, it is generally good practice to
  re-examine a harness, stripping away pieces that are no longer load-bearing to
  performance and adding new pieces". Re-measure the always-loaded total
  (145,352 chars on 2026-11-14) and run the ablation above if it exists.

## 2026-11-14 Codex hook bridge follow-ups (#239)

`install.sh` wires ten Clade hooks into `~/.codex/hooks.json` through
`configs/codex-hooks/decision-to-codex.sh`. These are what #239 could not verify,
or chose not to build.

- [ ] **Owner** 🟡 **Trust the ten hooks with `/hooks`, then watch one live session.**
  `install.sh` writes no trust state, so Codex skips the hooks until they are
  reviewed (`codex-rs/hooks/src/engine/discovery.rs:915-926` at `rust-v0.169.0`).
  Since 2026-11-14 they are installed on aries, castor and lynx. Trust is kept
  per machine, in that machine's `~/.codex/config.toml`, so review them on each
  host where Codex is used.
  The live run in #239 passed them as session flags with
  `--dangerously-bypass-hook-trust`, so the installed wiring has not yet run under
  real trust. Acceptance: in a trusted session a `.ruff.toml` write is denied, and
  a turn that ends on an unclean tree gets one Stop continuation.
- [ ] **Owner** 🔵 **Four ported hooks are verified hermetically only:** `correction-detector`,
  `revert-detector`, `memory-sync` and `session-end-cleanup`. A live Codex run
  would write test records into the owner's correction history and sync store,
  and a scratch `HOME` loses the Codex login. Needs a way to point those writes at
  scratch paths for one live run.
- [ ] **Evidence** 🔵 **macOS untested.** `tests/test-codex-hooks.sh` has run only on Linux. The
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

- [ ] **Evidence** 🟡 **Corrections never become checks.** TRACE (arXiv:2606.13174, June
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
  Use reviewed incident links and the same replay as the half-life check.
  A reproduction without the rule is a prerequisite for a new check.
- [ ] **Evidence** 🔵 **`stop-completeness-check` judges with the agent's own claim in
  view.** "Self-report leakage" (arXiv:2610.29609, GUI agents): withholding
  the agent's success report from the judge raised dangerous-misreport recall
  by 43.4 and 13.3 points on two judge models. Our Stop prompt hook's evaluator
  is handed the transcript, final message included. Cheap test before any
  change: `tests/evals/stop_completeness_eval.py` with the final assistant
  message withheld vs shown. Withholding would need a command or agent hook
  that builds its own view.
  **2026-12-14.** #464 provides `--compare-final --dry-run` for all 33
  scenarios. With the defaults each arm schedules 99 judgements. The live
  comparison still requires quota. Compare false alarms as well as recall.
- [ ] **Evidence** 🔵 **`skill-suggest.sh` now delivers; measure its precision.** Since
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

- [ ] **Owner** 🟡 **The Bash tool runs zsh on aries, and agents write bash.** Main-thread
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
- [ ] **Evidence** 🔵 **Did the reworded rm refusal change what the next calls do?** It now names
  its target and what is not refused, and keeps its first sentence so
  `friction-rank.py` still groups it. Gorokh records a guard whose added guidance
  bought nothing; at the next radar, compare the refusal's next-3-calls before and
  after this change rather than assume it helped.
- [ ] **Evidence** 🔵 **macOS `$TMPDIR` is still refused.** `/var/folders/…/T/<x>` falls under
  `/var` in the depth rule. Not measured on the Mac; exempt it the way `/var/tmp` is
  if its transcripts show the refusal.

## 2026-11-16 radar sweep follow-ups

Digest: `~/.claude/research/radar-2026-11-16.md`. Weekly cron run on branch
`radar/2026-11-16`; nothing in it was executed by the agent. This section sits
above the newest section, not at the end of the file, because every earlier
radar branch conflicts with `main` in TODO.md (see the first item).

- [ ] **Evidence** 🟡 **Build a plateau sampler if the "no sawtooth" correction recurs.** Four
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

- [ ] 🔵 **Check dynamic nvm loads before replaying a CI step** (#278).
  a8310436 checks direct shell entrypoints for a literal nvm.sh setup.
  Those steps use the same exception as an inline load. Both a silent
  refusal and a single-use mkdir were reproduced and fixed for those
  entrypoints.
  Dynamic paths, nested scripts and pipelines can still hide a refusal or
  repeat side effects. Preserve npm isolation for ordinary steps and keep
  workflow-selected prefixes authoritative.
  Also unverified are the Windows prefix-root PATH entry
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
    `task_eta_fit.py`; `task-eta.py` is 1,104 lines on 2026-12-09. The notes
    below separate later fixes from unresolved work.
  - Standard profiles that share the home settings file now use a single
    model, lock and fit log. Each used to refit the same 450 transcripts
    in 6.3 seconds. Separate settings and custom roots keep local models.
    See [how the model is fitted](docs/how-it-works.md#task-time).
  - f8e839c5 uses Workflow history for Workflow estimates when at least
    20 matching jobs survived the elapsed checkpoint. On a chronological
    80/20 split of 6,884 jobs, 40 of 101 Workflows still running at 15
    minutes had estimates within a factor of two, up from 23 with pooling.
    Bash and Agent did not improve consistently. Keep those pooled unless
    new data support
    a split. Monitor still reports its declared bound.
  - A session killed mid-turn has no `turn_duration` record and reads as active
    (8 of about 170 finished interactive transcripts), so on resume it shows
    "beyond history" until the next prompt. Jobs killed at session exit (14 of
    about 3,500) stay in flight for up to 24 h.
  - 2bbf9831 covers a record larger than the tail cap, the next intact
    prompt, malformed UTF-8, the lower-bound suffix and two mutations
    that used to crash after an assertion failed. #465 synchronizes the
    five-reader lock check without a fixed fit delay.
  - The slt skill's `when_to_use` now says "eta" and "time left". Watch
    whether it attracts unrelated ETA questions.

## 2026-11-26 sweep follow-ups

From [docs/research/2026-11-26-sweep.md](docs/research/2026-11-26-sweep.md), the
[2.1.331 re-check note](docs/research/2026-11-26-claude-code-2.1.331-rechecks.md)
and the reviews of the units the sweep closed. Each item names its evidence.

**Skill selection and listing** (sweep note §1)

- [ ] **Evidence** 🟡 **Claude Code skips heavyweight process skills it lists.** On 16
  known-answer prompts in a throwaway 26-line repository (hooks off, one run each),
  Claude Code 2.1.331 loaded nothing for `investigate`, `green`, `cso` and the
  built-in `code-review`, and nothing again on a second run; where Codex 0.172.0
  loaded `clade:green`, Claude Code ran `ci-local.py` itself. One appended
  system-prompt sentence ("When a task matches a listed skill description, load
  that skill with the Skill tool before acting, even when the task looks small")
  flipped 3 of the 4, one run each, through `--append-system-prompt` only.

  **2026-12-14** — A bounded first-action check on 2.1.347 compared
  the extra instruction with the ordinary prompt. Both selected `green`
  and `investigate` on the two matching cases and neither selected a skill
  on two negatives. This small fixture measures selection only. Retain the
  broader probe before applying a global instruction.
- [ ] **Evidence** 🔵 **Commit the known-answer skill-selection probe as an opt-in live eval.**
  The 16 prompts (12 aimed at Clade skills, 4 at built-ins, none naming a skill)
  were run by hand on 2026-11-26, 40 headless calls in all. Committed, they would
  re-run per CLI upgrade and replace the one-off "Haiku re-run of the 7 selection
  prompts" in § 2026-09-20 skill listing budget. It spends quota, so opt-in.
  **2026-12-14** — The sweep documents the sample and results but gives only one example prompt. Recover the original fixtures before comparing upgrades. A live run needs a quota decision.
**Gemini** (sweep note §3)

- [ ] **Owner** 🔵 **`second-opinion-gemini` cannot produce an answer on any host.** There is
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
- [ ] **Owner** 🔵 **Reviewer recall is unmeasured.** `outcome-scorecard.py` over the 60 days
  to 2026-11-26: 167 of 167 merged PRs had no non-author review, so AI review is
  the only review. A `review-recall.py` would run three independent reviewers on
  the bug-introducing diff of each curated (bug PR, fix PR) pair and count it
  detected when two name the defect, with a planted-bug and a no-bug control. Seed
  the pairs by hand from known incidents or the 8 known-answer fixes
  (`docs/research/2026-10-23-workflow-effort-and-reader-ab.md`), not from
  fixed-forward rows: 45 of the 98 fixed-forward flags share only Markdown paths.
  arXiv:2611.33639: on 90 agent-written patches, 55 of them wrong, every reviewer
  effort setting accepted at least 45% of the wrong ones. Opt-in spend.
- [ ] **Evidence** 🔵 **Re-verify the Kimi Stop-hook port on 2.7.3 or later.** kimi-code 2.6.3
  (2026-11-17, pull 4995) fixed external Stop hooks not running after each reply.
  `docs/kimi.md` marks `stop-check.sh` "ported with adaptation" against 2.6.0, and
  the author's host runs 2.7.3, so the hook now really fires. In a scratch
  repository, check that it blocks once, the circuit breaker holds and nothing
  loops; then refresh the version in `docs/kimi.md`. Related: "`stop-check.sh`
  under headless `kimi -p` workers" (§ 2026-11-12 Kimi bridge).
- [ ] **Owner** 🔵 **The cheap Codex agents are pinned to `gpt-5.6-luna`.** In the model
  catalog Codex 0.172.0 fetched on 2026-11-26 it still has `multi_agent_version:
  v1` and no upgrade target; `gpt-6-luna` has v2. Compare cost and pass rate on a
  few bounded tasks before changing
  `configs/codex-agents/clade_cheap_{worker,explorer}.toml`.
- [ ] **Evidence** 🔵 **Watch: never name `PreSkillShellCommand` in `settings-hooks.json` until
  every machine runs Claude Code 2.1.332 or later.** The 2.1.332 changelog: on
  2.1.331 and older "a settings file naming it opens a dialog at start". No Clade
  skill uses an inline `!` shell command today (grep: 0).
- [ ] **Owner** 🔵 **`configs/context-policy.json` `verified_through_cc_version` is still
  2.1.283.** The host runs 2.1.331 since 2026-11-23, and the trigger formula and
  the window precedence were not re-read in the 2.1.331 binary. Run the
  re-verification in "`/model-research` re-verify step" and "Re-verify the
  server-side window tier" (§ 2026-11-05 context policy), then raise it. From the
  2.1.331 re-check note.

**Path-scoped rule channel** (sweep note §2)

- [ ] **Owner** 🔵 **Probe whether a Workflow agent with `isolation: "worktree"` gets
  user-level rules natively.** Changelog 2.1.161 fixed Workflow agents spawned that
  way. At a recount, 887 of 1,296 hook deliveries on 2.1.331 were in hand-made
  worktrees outside the session's primary directory, where the native loader does
  not fire. If isolation loads them natively, it is the one path by which the
  native loader could take over most of the hook's work. Untested; one probe in a
  git repository settles it.

**Guardian** (found in this batch's reviews, 2026-11-26)

- [ ] **Evidence** 🟡 **On macOS the guardian's force-push walk still outlasts the timeout.**
  Under BSD awk a large command takes over 15 s; 3 of the 22 scale cases were
  red on a macOS host during #421. The large-command cases now run under mawk on
  Linux only, so no gate measures the Mac path. Time the walk under BSD awk and
  make it linear there too, or pin the bound per awk.
**Merging** (found landing this batch, 2026-11-26)

**Tooling residue** (found in this batch's reviews and gates)

- [ ] **Evidence** 🔵 **`empty-task loop reports max iterations` failed once, then passed
  (FLAKY).** `tests/test-loop.sh:690`, on its first run at a load average of about
  58: `Max iterations` was missing from the output while
  `logs/loop-empty/last-progress` recorded `Exit: max_iterations`. Green on rerun;
  the first failure is unexplained. Seen gating #292.
- [ ] **Evidence** 🔵 **`parallel: the second task's merge conflicts and is re-run`
  failed once, then passed (FLAKY).** `tests/test-loop.sh`, 2026-12-24, gating #493
  with all jobs at once: neither `Re-running 1 conflicting tasks serially` nor a
  worker in the main checkout. It did not come back in 57 runs of the `parallel`
  group (12 at once, load 25) or in 1,603 runs of that one case (16 at once, 0.7 s
  each, so its 60 s limit is far). Unexplained. The check does not print what
  `run-tasks-parallel.sh` said, and the runner sends the errors of its own `git add`
  and `git commit` to `/dev/null`; print both on failure before changing anything else.

**Worktrees and branches** (left open by #306-#308, 2026-11-27)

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
## 2026-11-28 CI-speed follow-ups

Found while splitting `ci.yml`'s long jobs (#313) and running `ci-local.py`'s
jobs at once (#314), measured 2026-11-28.

- [ ] **Evidence** 🔵 **`tests/test-ask-while-live.sh`'s time budget fails on a Mac.**
  "a 107 MB transcript takes < 2 s" took 2.92 to 2.94 s on macOS 26 (arm64),
  bash 3.2.57, in two runs each of `main` (`baa9787`) and #316's branch. It
  passes on Linux. Found while checking #316 there. Decide whether the budget
  should depend on the platform, or whether the reader is slower there than it
  should be.
- [ ] **Evidence** 🔵 **On a Mac, `tests/test-context-policy-install.sh` does not check its
  concurrent-write guard.** Its "re-applying after a concurrent write"
  mutation stays green on macOS 26 (arm64), on `main` and on #316's branch, so
  that guard is claimed and not checked there. On Linux the mutation turns the
  suite red. Find why the race case does not need the guard on that host.
## 2026-11-28 fast-run (快跑) follow-ups

PR 1 (`feat/fast-run-dispatcher`) is the dispatcher and its three worker
adapters: `configs/scripts/fast-run.py`, [docs/reference/fast-run.md](docs/reference/fast-run.md),
research in [docs/research/2026-11-28-fast-run-dispatcher.md](docs/research/2026-11-28-fast-run-dispatcher.md).
Left out of it on purpose:

- [ ] **Evidence** 🔵 **Retire `codex-orchestrate` and `batch-tasks` once fast-run shows
  parity.** Both start workers from inside a chat. Retire them only after a
  real run (the end-to-end item below) has done what each one does, and move
  their routing phrases to fast-run in the same change.
  **2026-12-24, one operator's session files of about a month:** `batch-tasks` was
  not called once, `codex-orchestrate` a few times, `/fast-run` several times as
  often. That is one machine and says nothing about other users. Still to show:
  a run that starts from a TODO.md, and a place in fast-run for the one thing only
  `codex-orchestrate` has, telling a running Codex worker something new.
- [ ] **Owner** 🟡 **An end-to-end run on a real GitHub repository.** The 2026-11-28 run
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
- [ ] **Owner** 🟡 **A load hold has no time limit.** Verify and gate jobs wait while
  load1/cpus is above `max_load_per_cpu` (3.0), with the reason in `status`.
  On 2026-11-28 this 32-core host sat at 3.4 to 4.1 per CPU for hours. During
  that time a run would have started workers but verified nothing. Decide
  whether a hold that has lasted long enough admits one job at a time, moves the
  gate to another host, or only tells the owner.
- [ ] **Evidence** 🟡 **Two macOS self-test failures that did not come back.** On
  2026-11-28, on macOS 26.7.3 with Python 3.14.2, `red_and_flaky_gates_go_back`
  failed once, and `git_paths_and_env_links` failed in every run of one batch of
  10. Neither failed again in the six full runs after them, and neither cause
  was found. A failed run deletes its scratch directory, so if either comes back,
  rerun it with `--only <scenario> --keep` and read the run's state and logs
  before changing anything.
- [ ] **Evidence** 🟡 **Two shell suites failed once under load, and neither failed case is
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
- [ ] **Evidence** 🔵 **`tests/test-ensure-dev-server.sh`'s no-setsid-no-perl cold start
  flaked twice on loaded gate hosts** (STATUS unreachable). #419 added
  diagnostics that print what the script said and the server log when it fails;
  the cause is unknown. Read the next failure's output before changing a wait.
- [ ] 🔵 **Gates on another host, launchd on macOS, notifications.** A Mac runs
  the daemon as a detached process with no restart; gates run on the
  dispatcher's host only; nothing tells the owner when a task blocks except
  `status` and `blockers.md`.
- [ ] **Evidence** 🔵 **Claude's partial-message log size.** `--include-partial-messages`
  makes every token visible progress, so a long turn never reads as a stall,
  but a worker's log grows with every token. Measure it on a long task and cap
  or rotate if it matters.
## 2026-12-13 harness-friction goal

The owner asked for one detailed goal for four measured frictions: compaction,
polling, Workflow tails and the session opening. It lives in
[docs/goals/2026-12-13-harness-friction.md](docs/goals/2026-12-13-harness-friction.md):
what is wrong, the fix, and the numbers that say it is fixed. The open items are
here; the goal file carries no checkboxes. Order: W0 first, then W1 and W2, W3,
and W4 last on the owner's yes. Nothing in it deletes a hook, skill or rule (#238).

W1.1, W2.1, W3.1 and the W3.2 guidance shipped. Keep the live checks
below open until the sample requirements are met. W0 shipped
with a [matched-window replay](docs/goals/2026-12-13-harness-friction.md#w0-replay).
The exact transcript cut was never saved. On a common UTC cutoff both
instruments matched the original scripts. All 479 frozen runs matched.

- [ ] **Evidence** 🟠 **W1.1 Score the first 20 main-thread summaries after #429.**
  At 20:13 UTC on 2026-12-14, 11 post-install summaries were available. Count
  how many state both the goal and delivery state. At least 18 of 20
  must meet both criteria. See [W1](docs/goals/2026-12-13-harness-friction.md#w1--long-sessions-lose-state-at-compaction).
- W1.2 shipped in #480. The typed, redacted quotations live outside Git.
  See [how the reminder works](docs/how-it-works.md).
- [ ] **Evidence** 🟡 **W1.3 Hand-off nudge.** `pre-compact.sh` counts compactions per
  session under the runtime directory. A PostToolUse hook adds one line when
  `land-pr.py` or `gh pr merge` succeeds after two or more compactions: run
  `/handoff`, then `/clear` or start a new session. The third compaction's
  restore carries it once. Never in a subagent or a worker. Target: at most 6%
  of interactive sessions compact 11 times or more (21%, 37 of 176, measured at
  `autoCompactWindow` 350000; re-base it if the #175 trial changes the window).
  **2026-12-14** — eaf1faa89c added the nudge. Measure the long-session share after deployment.
- [ ] **Evidence** 🔵 **W1.5 Decide on a read nudge after W0.** Bash output is 85.0% of
  main-thread tool-result text (sed 24.0%, git 15.1%, cat 10.7%). Design a
  nudge toward `Explore` or `wf-reader` only if reading still dominates once
  W1.1–W1.3 are in.
- [ ] **Evidence** 🟡 **W2.2 Warn → deny, after 7 days.** Label 50 fires. If at least 90%
  were real polls, deny a repeat of one target within 5 minutes, naming the
  alternative. Otherwise fix the matcher and warn another week. Targets, 30
  days later: polls at most 5% of main-thread Bash calls (14.5% measured),
  repeats at most 1,000 (5,701), poll turns at most 5% of processed tokens
  (13.3%).
- [ ] **Evidence** 🟡 **W3.2 The sizing rule rides on every fan-out warning:** more units
  than slots, largest first, split a unit expected past twice the median,
  detach long external jobs. Targets on at least 100 runs launched 7 days after
  W3.1 and W3.2: outlived at most 9% of makespan (12.6% measured), runs losing
  15% or more at most 25% (40%).
  **2026-12-14** — #434 added sizing guidance. Measure at least 100 runs launched after the seven-day wait.
- W3.3, detaching long jobs so they outlive the agent: the guidance half of
  "Foreground waits longer than 5 minutes expire the subagent prompt cache"
  (§ 2026-10-22 Workflow efficiency audit). Tick it there.
- [ ] **Owner** Decide whether to expand the W4 instruction replay.
  The one-off pilot compared the full public rules with a short index
  pointing to detailed instructions. Both passed the same isolated shell
  repair. One pair cannot establish the two-net-solve threshold or prove
  that each rule loads when needed. Keep global instructions unchanged.
- [ ] **Owner** 🔵 **W4.1–W4.4 Relocate one group per PR, each on the owner's yes.**
  Each PR moves its block verbatim, leaves a one-line pointer, tests that the
  new home arrives when needed, and replays the full file against the file
  minus the group (floor: two net solves).
  - [ ] **Owner** README & Docs (2,059 chars) → a path-scoped rule in `configs/rules/`.
  - [ ] **Owner** CI (7,341 chars) → `/green` and `docs/ci-gates.md`; about 5 lines stay.
  - [ ] **Owner** Merge, then test (3,452 chars) → the merge skill and `land-pr.py`;
        3 lines stay.
  - Workflow scripts (2,947 chars) use the existing owner decision
    “Move the Workflow-script rules behind progressive disclosure”. Apply
    the same delivery and replay requirements there.
- W4.5, this repository's CLAUDE.md (54.8k chars): the existing item "CLAUDE.md
  mixes incident history into current instructions" (§ 2026-11-28 doc-structure
  review), one group per PR. Tick it there.
- [ ] **Owner** 🔵 **W4.6 The private tail (outside this repository).** The machine map
  and the CI-hardware table (about 6.5k chars) move into private files that the
  skills needing them already read. The line that defines "artifact" stays.
  Done when the deployed global file is at most 30k chars (48.6k measured).
  With W4.1–W4.5, a fresh session here opens at no more than 70k tokens
  (81.4k measured).
- [ ] **Evidence** 🟢 **Measure every target and record the outcome at the top of the goal
  file.** Then it becomes history, and the `docs/README.md` row moves to History.
