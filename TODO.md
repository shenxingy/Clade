# TODO — Clade

> **This file is the single source of open work.** An unchecked `- [ ]` here
> is the only thing that means "not done yet". `VISION.md` says why the system
> exists, `IMPLEMENTATION_PLAN.md` is a completed dated plan, and `PROGRESS.md`
> is a dated journal — none of them carries open items, and none of them
> overrides this file. Decided 2026-08-29. `docs/NOW.md` points at what is in
> flight and carries no items either (2026-11-28).

> Vision and architecture: see [VISION.md](VISION.md)

Phases 1–14 complete.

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
> exist, was closed. Anything open and not listed here is agent work.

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
  [§ Active execution program](#active-execution-program--reconciled-2026-07-28),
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

## Active execution program — reconciled 2026-07-28

These are the only promoted execution-program items from the research inbox.
Checked entries here have landed; unchecked entries remain active or
conditional. Historical checkboxes below are completion evidence, not a second
backlog.

- [x] **P0 · completed 2026-07-28 · MCP v2:** both MCP servers use typed SDK v2
  `on_*` handlers, require `mcp>=2.0.0,<3`, and negotiate the v1-era
  `2024-11-05` protocol over stdio.
- [x] **P0 · completed 2026-07-28 · security:** structured runtime redaction
  now sanitizes event/session/trace JSONL, SQLite runtime text, and piped
  provider stdout/stderr before persistence, with secret-free metadata.
- [x] **P1 · completed 2026-07-28 · evidence:** `clade.evidence/v1` now
  persists redacted, append-only attempt revisions with validated lifecycle
  transitions, canonical SHA-256 predecessor chains, and SQLite immutability
  guards.
- [x] **P1 · completed 2026-07-28 · evidence wiring:** worker attempts now
  capture execution, timing, exact Git SHAs, tests, oracle verdicts, optional
  artifacts, usage/cost, and delivery candidates; delivery exposes an
  attempt-linked projection, and task detail API/UI show verified bundles.
- [x] **P1 · completed 2026-07-28 · eval candidates:** incidents, oracle
  rejection/unreviewed/disagreement, managed reverts, and explicit corrections
  now create deduplicated, sanitized quarantine records pinned to an exact
  EvidenceBundle revision/digest. Human promotion remains the separate item
  below.
- [x] **P1 · completed 2026-07-28 · eval review:** explicit CLI/API review
  requires reviewer, reason, target, and a corpus-specific human label;
  promotion atomically writes non-overwriting oracle/resolve fixtures with
  exact evidence provenance, and rejection writes no corpus data.
- [x] **P1 · completed 2026-07-28 · supply-chain:** `/equip audit` records the
  exact upstream commit; `/equip sync` refreshes and compares it, and
  `--apply` fails closed on legacy reports or drift until a new audit is
  accepted.
- [x] **P2 · completed 2026-07-28 · regression metrics:** API/dashboard report
  denominator-explicit evidence completeness, exact-source integrity,
  confirmed false approvals, human overrides, candidate states, and accepted
  corpus coverage; empty denominators are `null`, never fake zeroes.
- [x] **P2 · completed 2026-07-28 · routing data:** immutable attempt evidence
  now records parent-attempt lineage, queue/inference/verify milliseconds,
  resolved runtime/connection/model/effort/reason, final oracle, and outcome;
  preflight/spawn failures keep explicit empty phases instead of fake zeroes.
- [x] **P2 · completed 2026-07-28 · routing replay:** offline matched-arm
  fixtures pin task digest, base tree, and deterministic verifier, then compare
  strong-self, native-cheap, and cheap→strong with denominator-explicit
  pass@1/pass@k, efficiency, queue, variance, and sample metrics.
- [x] **P2 · completed 2026-07-28 · routing policy:** default-off,
  verifier-aware routing permits one cheap attempt only for bounded,
  non-critical, high-readiness task classes with an explicitly deterministic
  project verifier. No diff, verifier failure/unavailability, retryable runtime
  error, oracle disagreement/unavailability/rejection, or scope expansion
  creates exactly one strong fallback with preserved lineage and execution
  contract; another cascade retry is never created.
- [x] **P2 · completed 2026-07-28 · routing analysis:** a production-only,
  read-only EvidenceBundle report groups task class/runtime/model/effort and
  exposes denominator-explicit success rate, success/$, success/wall-hour,
  deterministic 95% intervals, and independent-attempt break-even projections.
  Constructed/eval sources and unverifiable attempts are excluded visibly;
  fewer than 30 samples suppresses comparison, and observational data never
  emits or applies a causal routing recommendation.
- [x] **P2 · completed 2026-07-28 · provider registry:** native Claude/Codex
  profiles now drive TTL model discovery for Anthropic, OpenAI, MiniMax,
  Moonshot, custom OpenAI-compatible, and native-static catalogs. Execution
  binds the real native connection, records catalog/capability provenance,
  rejects cross-account cache reuse, and permits stale continuation only for
  an explicit pinned model with a visible degradation.
- [x] **P2 · completed 2026-07-28 · conformance:** six secret-free fixtures
  exercise Claude/Codex runtimes, all registry adapters, native profile
  binding, and Claude/Codex/MCP/generic surface semantics. Deterministic
  fixture replay runs on every CI build; separate manual/weekly Anthropic and
  OpenAI jobs perform credential-gated read-only catalog smoke. Discovery
  rejects non-HTTPS endpoints and redirects to prevent credential forwarding.
- [x] **P2 · completed 2026-07-28 · compatibility retirement window:** runtime
  routing, workers, status, task responses, and UI now use only
  `agent_runtime`; settings and SQLite migrations are idempotent; new task rows
  no longer dual-write `provider`; and old API inputs emit standard deprecation
  headers plus secret-free aggregate counters. The final input-alias/schema
  deletion is correctly conditional on one stable zero-use window, documented
  in `docs/COMPATIBILITY-RETIREMENT.md`, rather than guessed from green tests.
- [x] **P3 · completed 2026-07-28 · product metrics:** VISION and the dashboard
  now define verified delivery rate as the strict North Star (complete terminal
  evidence + approved oracle + eligible delivery / every terminal attempt).
  Evidence completeness, confirmed false approvals, human overrides, accepted
  regression coverage, and exact source integrity remain denominator-explicit
  guardrails that throughput cannot offset.
- [x] **P3 · completed 2026-07-28 · positioning and merge semantics:** public
  docs now describe Clade as a provider-neutral delivery control plane around
  identity, immutable evidence, verifier calibration, human-grounded
  correction learning, exact-SHA delivery, and fleet truth. Orchestrator
  auto-merge no longer hard-codes squash: live children preserve topology,
  one coherent commit rebases, and ambiguous multi-commit history stops for an
  explicit semantic choice.
- [x] **P0 · completed 2026-07-28 · local rollout and cleanup:** installed
  merged `main` into this server's Claude/Codex config, migrated the
  Orchestrator settings to current canonical fields without exposing or
  replacing user values, refreshed the local Codex plugin cache, and removed
  completed local/remote branch state. Final delivery returns to synchronized
  `main`.
- [x] 🔴 **DataForSEO: decided — no paid APIs, and the free path is now the
      default.** 2026-09-12, owner's call. No integration is being built; what
      changed instead:
      `/seo` carries a **free-by-default policy** naming the keyless tools that
      do the work (`fetch_page.py --googlebot`, `parse_html.py`,
      `capture_screenshot.py`, `commoncrawl_graph.py`, curl for
      robots/llms/sitemap/JSON-LD), marks DataForSEO/Moz/Ahrefs/Semrush as
      opt-in only, and states plainly that a paid source may never be the reason
      a dimension goes unreported. The same rule went into `configs/CLAUDE.md`
      for every project.
      **`seo-geo` was not runnable and now is.** It described what to score and
      never said how to obtain it — no fetch, no robots.txt read, no llms.txt
      read — and the only integration it named was the paid one. It has a Step 0
      that acquires everything free and keyless, verified end to end against a
      live site: browser vs non-JS fetch (174,476 B both ways, so no JS gap),
      robots.txt 200, llms.txt 404, zero JSON-LD blocks.
      Running it surfaced an interpretation trap I fell into myself: a
      `User-Agent: * / Allow: /` robots.txt names zero AI tokens and permits all
      of them, so "0 crawlers found" inverts the answer. The skill now resolves
      per crawler as allowed / blocked / ungoverned, never "not found".
      13 assertions in `tests/test-seo-geo.sh`, wired into CI; removing Step 0
      fails six of them.
- [x] 🟡 **The dead DataForSEO tool names now carry a version gate.**
      `seo-geo` had already been corrected; the live citations were in
      `seo-dataforseo`, whose 84 tool names are ALL v2 names. v3.0.0
      (2026-08-11) replaced ~79 per-endpoint tools with `api_request` plus three
      docs tools and deprecated v2, so on a v3 install none of them resolve —
      and the skill is `user_invocable: false`, so a caller sees a sub-skill
      that silently found no tools rather than an error naming the cause.
      Rewriting 84 names against `api_request` was not done, deliberately:
      DataForSEO is a paid API and nothing may depend on it. Instead SKILL.md,
      prompt.md and the tool catalogue each open with the version gate, what to
      check, the two ways forward, and the statement that the keyless path for
      the same questions is `/seo` and `/seo geo`.

- [x] 🟡 **Re-measure the path-scoped rule channel on 2026-11-16, and delete it if
      it did not land.** `configs/rules/` shipped 2026-09-17 as the answer to
      "move the review to where the writing happens". It is a BET, not a measured
      result: the evidence behind it is that a prose rule in a context file is
      followed ~64% of the time and decays within a session (arXiv:2605.10039),
      so proximity *should* beat position — and no study says it does. Every
      other change in that batch is a correction; this one is a hypothesis, and
      it is the only thing in this repository with a delete-by date, which is
      itself the gap two independent reviewers named: 26 proposed actions, two
      withdrawal conditions.

      What to run, and what each answer means:

      ```bash
      # 1. Is the channel reaching sessions at all? Sentinels are per session per
      #    rule file, in each PROJECT's .claude/sessions/, not in the transcript
      #    store. The hook deletes those older than 7 days only in the project it
      #    runs in, so an idle project keeps old ones: -mtime -7 makes the
      #    host-wide count a 7-day rate.
      #    Since 2026-10-18 a subagent writes its own <sid>.agent-<id> sentinel,
      #    and the hook also fires on Bash: compare against post-change weeks only.
      #    Sentinels also hold `#<cksum> <size>` body keys now; drop those lines.
      cat <project>/.claude/sessions/*.rules-injected | grep -v '^#' | sort | uniq -c
      find ~ -maxdepth 7 -path '*/.claude/sessions/*.rules-injected' -mtime -7 \
        -print0 2>/dev/null | xargs -0 cat 2>/dev/null | grep -v '^#' | sort | uniq -c | sort -rn
      # 2. Are the rules still TRUE? Each one states a measured fact. This command
      #    CANNOT answer that: it inventories numbers and cannot judge whether one
      #    is true, and it does not list every number in configs/rules/ (it misses
      #    detector.md's "0 of 825" and measured-claims.md's "43%"). Answering
      #    needs each rule's facts beside the command that re-derives them.
      python3 configs/scripts/check-asserted-numbers.py
      ```

      **Zero injections, or rules whose facts no longer reproduce → delete
      `configs/rules/`, the install.sh deploy block and the four cases in
      tests/test-hooks.sh.** Do not keep it on the argument that it ought to work.
      A channel nobody reaches is the wired-and-empty defect it was built to fix,
      one level up.

      **Re-measured 2026-11-16 (radar, unattended): the channel landed, so it is
      not deleted.** Population: the 462 main-thread transcripts of the 30 days to
      2026-11-16 on aries, every profile, Claude Code 2.1.283. Read from the
      transcripts, not the sentinels:
      - `rule-injector.sh` delivered a path-scoped rule in 155 of the 462
        sessions; Claude Code's own loader (`nested_memory` attachments under a
        `rules/` path) in 76; either, 193.
      - Counted once per rule per context segment (compaction starts a new
        segment, and `post-compact-reinject.sh` re-arms the hook then): 1,351
        hook deliveries, 141 native, 79 by both.
      - Top rules by hook delivery: `measured-claims.md` 427 and
        `test-assertions.md` 386 hook-context records.
      - Step 2 was not run: an unattended run may not start
        `check-asserted-numbers.py`. Scoring rule *violations* (the 2026-11-07
        note) was not attempted either. Both remain open here.

      Done 2026-11-26 (no PR): re-measured on Claude Code 2.1.331; the channel
      landed and is kept. Population: the author's host, every profile, threads
      from 2026-11-24 17:35Z to 11-26 19:35Z (20 main, 678 subagent), one rule
      per context segment per thread, as on 2026-11-16. Every rule in
      `~/.claude/rules`: 1,283 hook deliveries into 441 of 698 threads, 6 also
      native. At a later recount, rules that `configs/rules/` ships had 575 hook
      deliveries, 5 of them also native. Sentinels: 1,823 files
      with no mtime filter (62 main thread, 1,761 subagent); a later recount the
      same day found 1,853 unfiltered and 1,580 with `-mtime -7`. The step-1
      command as first written read the transcript store and found nothing, so
      the rule above, followed literally, would have deleted a working channel;
      it is corrected above. Step 2 cannot judge truth, and violations were not
      scored: both are in § 2026-11-26 sweep follow-ups.
      [docs/research/2026-11-26-sweep.md](docs/research/2026-11-26-sweep.md) §2.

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

- [x] 🔵 **Three resolve-eval fixtures hard-code `python -m pytest`.**
      `evals/resolve_cases/synthetic-*.json` name a bare `python`, whose
      packages resolve through the user site directory computed from $HOME. The
      harness scores them fine on a normal machine and on CI; under a different
      HOME the subprocess cannot import pytest, the parser sees no result lines,
      and three tests fail. `_pytest_launcher` was hardened for exactly this
      (it now verifies the launcher RUNS, not just that `which` finds it), but
      these fixtures bypass it by naming their own command. Either template the
      interpreter for BUNDLED cases only — a user-supplied `test_cmd` must
      never be rewritten, the harness promises to run what it is given — or
      state in the fixtures that they assume pytest on the default `python`.
      Done 2026-11-26 (#285): the first option. Bundled cases
      carry a `{pytest}` placeholder filled from `worker_utils._pytest_launcher`;
      a user `test_cmd` runs as given, and the old `resolve_interpreter`, which
      rewrote a leading `python` in any instance, is gone.

- [x] 🔵 **`templates/CLAUDE.md` is orphaned — confirm deletion.** DONE 2026-09-16: deleted. install.sh
      §10 was the only code that read it and was removed 2026-09-12 as dead
      (§8 already deploys `configs/CLAUDE.md`, the maintained source, and §10
      copied a frozen 2026-02 snapshot only when the target lacked "Agent
      Ground Rules" — so on any machine that had installed once it did nothing,
      and on a fresh one it raced §8 with stale content). The live project
      template is `configs/templates/CLAUDE.md`, which `test-pr-scope-policy.sh`
      now pins instead. Nothing reads the root copy. Deleting it needs your
      word; leaving it is one more frozen file that will be mistaken for source.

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

### Open decisions — 2026-08-29 ecosystem audit

These are judgement calls, not defect fixes: each has a working mechanism and a
default someone has to choose. Full context and the rejected-candidate list:
[2026-08-29-ecosystem-audit.md](docs/research/2026-08-29-ecosystem-audit.md).

- [x] **`worker_env_deny` — decided 2026-08-29: match on SHAPE, not on names.**
  An enumeration goes stale the moment a new secret variable appears, and a
  stale denylist reads exactly like a working one — which is how `[]` survived
  as the default for its whole life. Now `*_API_KEY`, `*_SECRET`, `*_TOKEN`,
  `*_PASSWORD`, `*_CREDENTIALS`, `*_PRIVATE_KEY`, `AWS_*`, `GOOGLE_*`, `GCP_*`,
  `AZURE_*` as fnmatch patterns, with `worker_env_allow`
  (`GH_TOKEN`, `GITHUB_TOKEN`) winning over them so a machine that authenticates
  `gh` by env var keeps its push. `ANTHROPIC_API_KEY` is deliberately not
  allow-listed: `worker_provider.apply_connection_env` re-injects it from the
  selected profile *after* the filter, and a test pins that ordering.
  **Operators upgrading:** a live `~/.claude/orchestrator-settings.json` that
  pins `"worker_env_deny": []` overrides this and keeps the control off.
- [x] **Spawn sandbox — decided 2026-08-29: built, and shipped default off.**
  It was recorded here as "a project, not a patch" on the belief that Landlock
  could not express "`.git` writable, `.git/hooks` not" — it is allow-list only,
  and a rule covers a whole hierarchy. **That belief was wrong, and measuring it
  is what showed so:** the hole is cut by walking from `/` to the protected path
  and allowing every sibling at each level, which leaves the blast radius at
  exactly the named paths. `orchestrator/worker_sandbox.py` protects the shared
  `.git/hooks` *and* `.git/config` (`core.hooksPath` reaches the same outcome by
  another route), applied at the one spawn chokepoint via `preexec_fn`. The
  ruleset is compiled in the parent, so the forked child pays only a `prctl` and
  one `landlock_restrict_self`.
  **Default off, because the cost is real and measured:** `git gc` and
  `git pack-refs` fail on the shared repository (both create a lock file
  directly in `.git`, and granting that would grant `.git/hooks` too), and new
  files cannot be created directly in the main checkout's root. Ordinary
  commits from the worktree are unaffected — the tests pin all of it, costs
  included. `worker_sandbox_fail_closed` (default on) refuses the spawn rather
  than running unconfined when Landlock is unavailable.
  `worker_git_surface_guard` stays: it is the detection that still works when
  this is off, or on a kernel without Landlock.
- [x] **Roadmap authority — decided 2026-08-29: this file, and it is checked.**
  Measured before deciding: of the four, only `TODO.md` carries open items
  (4 open / 217 done; the other three have zero checkboxes between them), so
  the de-facto answer was already this file — it just was not written down, and
  `VISION.md`'s milestone table had silently stopped at Phase 13 while this file
  tracked a completed Phase 14. Each of the four now opens with a one-line role
  header, and `configs/scripts/check-roadmap-authority.py` fails if a root
  roadmap document other than `TODO.md` grows an unchecked `- [ ]`, or if
  `TODO.md` loses its header. A convention nobody can violate by accident beats
  a paragraph asking them not to — which is the same reason the doc-count and
  CI-checklist gates exist. `BRAINSTORM.md` is an inbox, not a roadmap: its two
  conditional-watch entries were duplicates of items already tracked here, and
  its own header says an idea is cleared once it lands in `TODO.md`.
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
- [x] **Dependency scanning — decided and built.** `pip-audit` and `npm audit`
      run weekly in `ci.yml`'s `dependency-audit` job as of 2026-09-02, and the
      four highs the npm half found were fixed on 2026-09-02 (`a9cb20e`). What remains
      genuinely undecided is narrower than the original item: a Dependabot
      config and a CodeQL step. Neither is scheduled; say so rather than
      leaving the whole question open, which made the built half invisible.
- [x] **Webhook authorisation — decided 2026-08-29: fail closed, and check the
  actor.** An unsigned event is now refused rather than warned about
  (`webhook_allow_unauthenticated` opts back in, deliberately), and
  `webhook_trust.is_trusted_actor` requires repo write access or an explicit
  vouch before any event can queue work. Bots are refused however they present.
  It fails CLOSED where `configs/scripts/vouch_check.py` fails OPEN — that
  script decides whether to close an issue; this one decides whether to hand
  someone an agent — and a test pins that their shared `TRUSTED_ASSOCIATIONS`
  has not drifted.

### Follow-on delivery hardening — 2026-07-29

Landed after the 2026-07-28 reconciliation above; not sourced from the
research inbox, so tracked separately rather than folded into the count above.

- [x] **delivery: safe abandonment transition** — added an `abandon`
  transition for superseded, unpublished delivery work: exact-head lease,
  non-empty reason, idempotent only for the same head+reason; published
  GitHub PR work may abandon only after a live forge check proves the PR is
  CLOSED (not OPEN/MERGED) at the recorded head (`9975895`). Abandonment now
  also discovers PRs by branch instead of trusting a possibly-stale
  `published` flag — an unrecorded OPEN PR blocks abandonment, and an
  unrecorded MERGED PR at the recorded head is flagged for reconciliation
  instead of mislabeled abandoned (`26e88ec`).
- [x] **task connection revalidation:** `PATCH /api/tasks/{id}` now
  re-validates the effective persisted connection against the effective
  runtime whenever either `connection` or `agent_runtime` changes (previously
  only a freshly supplied `connection` was checked) — an invalid
  connection/runtime pairing is now rejected at mutation time instead of
  first failing at execution (`c5a5c92`).
- [x] **Loop checkpoint recovery:** `loop-runner.sh` checkpoint recovery is
  now crash-safe and explicit — only an identity-matched `--resume` restores
  a checkpoint; a normal launch ignores a stale one, and `--help` has no side
  effects (`25949fe`).
- [x] **Codex plugin cache refresh:** bumped the installed Codex plugin cache
  version to pick up the delivery workflow changes that preceded Loop recovery
  (`8d93e1e`). Loop is a Claude/MCP skill and was installed separately from
  merged `main`.
- [x] **P0 · completed 2026-07-29 · Loop completion reconciliation:**
  supervisors bind tasks to exact goal line/text evidence; workers remain
  prohibited from editing the shared goal; and the coordinator marks items
  only after worker, syntax, test, and final verification gates pass.
  Iteration progress now counts commits created directly by workers as well as
  the leftover sweep. Deterministic regressions cover fail-closed stale
  evidence, idempotence, failure propagation, worker commit accounting, and
  same-iteration `converged`.

## Tech Debt

- [x] 🟡 Migrate the orchestrator MCP servers to the Python SDK v2 API, then
  remove the `mcp<2` compatibility bound — **SUPERSEDED 2026-07-28** by the
  dependency-labelled P0 item above
  ([upstream v2 breaking-change context](https://github.com/modelcontextprotocol/python-sdk/issues/1068))
- [x] 🔴 `TaskQueue.add()` missing `task_type`/`source_ref`/`parent_task_id` params — `_decompose_horizontal()` and task factories will TypeError at runtime (`orchestrator/task_queue.py:234`)
- [x] 🔴 `httpx` not in requirements.txt but imported by ci_watcher — `ModuleNotFoundError` at import time (`orchestrator/task_factory/ci_watcher.py:9`)
- [x] 🔴 Task factories never called — ci_watcher/coverage_scan/dep_update created but never imported or wired into `status_loop()` (dead code)
- [x] 🔴 Webhook dedup uses wrong status `"completed"` instead of `"done"` — dedup silently always fails (`orchestrator/routes/webhooks.py:101`)
- [x] 🟡 `source_ref` never persisted in DB — webhook `add()` call drops it, dedup field always `None` (`orchestrator/routes/webhooks.py:106`)
- [x] 🟡 `worker.py` over 1500-line limit at 1513 lines — extract GitHub sync functions to `orchestrator/github_sync.py` (`orchestrator/worker.py`)
- [x] 🟡 TODO.md + VISION.md stale — Phase 7.3 + Phase 8 items still `[ ]` despite being implemented; VISION.md milestone table not updated
- [x] 🟡 `_decompose_horizontal` missing `cwd=project_dir` in subprocess — claude haiku runs in wrong directory (`orchestrator/session.py:678`)
- [x] 🟡 VISION.md Phase 7+8 detail sections still show `- [ ]` for all items despite being done (lines 83–119)
- [x] 🟡 `/orchestrate` skill prompt missing `TYPE:` field generation — proposed-tasks.md format should include `TYPE: HORIZONTAL|VERTICAL` (`configs/skills/orchestrate/prompt.md`)
- [x] 🟡 `docs/mcp-setup.md` missing — TODO item says create recommended MCP servers doc; only `mcp.json.example` template exists
- [x] 🟡 PROGRESS.md missing loop-fix-debt run entry (loop ran 2026-02-28, 3 iterations, CONVERGED)
- [x] 🔵 Phase 10 (Portfolio Mode) — loop plan moved to `docs/plans/2026-03-01-portfolio-mode.md`; TODO items listed in Phase 10 section below
- [x] 🟡 VISION.md Phase 9 status stale — milestone table shows "🔄 IN PROGRESS" but all TODOs are checked off (`VISION.md:60`)
- [x] 🟡 `Worker.start()` god method — 216 lines mixing subprocess, log-tail, context inject, task lifecycle, handoff (`orchestrator/worker.py:461`)
- [x] 🟡 Webhook open by default — `_verify_signature()` returns `True` when no `webhook_secret` set; document risk in README (`orchestrator/routes/webhooks.py:24`)
- [x] 🟡 Zero test coverage for core modules — `server.py`, `worker.py`, `session.py` have no unit/integration tests
- [x] 🟡 `_MODEL_MAP` defined twice in `session.py` — identical to `_MODEL_ALIASES` in `config.py`; import and reuse instead (`session.py:169`, `session.py:411`)
- [x] 🟡 `@app.on_event("startup")` deprecated in FastAPI ≥0.93 — migrate to `lifespan` context manager (`orchestrator/server.py:67`)
- [x] 🟡 `asyncio.ensure_future()` used 28× across 4 files — deprecated since Python 3.10, replace with `asyncio.create_task()` (`server.py`, `session.py`, `worker.py`, `task_queue.py`)
- [x] 🟡 `priority_score` test is a phantom — column doesn't exist in `task_queue.py` or `config.py`; test accepts `None` so always passes silently (`orchestrator/tests/test_task_queue.py:89`)
- [x] 🟡 No pinned dependency versions in `requirements.txt` — builds are not reproducible; `pytest` should move to `requirements-dev.txt` (`orchestrator/requirements.txt`)
- [x] 🔴 Phantom columns `"mode"` and `"result"` in `_ALLOWED_TASK_COLS` — neither exists in tasks table; `POST /api/tasks/{task_id}` with these keys causes `OperationalError` at runtime (`orchestrator/config.py:23`)
- [x] 🔴 `str(e)` returned in `merge_all_done` API response — raw exception message leaks internal details; violates no-error-message rule (`orchestrator/server.py:796`)
- [x] 🟡 `web/index.html` at 2945 lines — violates 1500-line project limit; extract inline JS to `web/app.js` (`orchestrator/web/index.html`)
- [x] 🟡 `_decompose_horizontal` missing `--dangerously-skip-permissions` — haiku call will prompt interactively, timeout 30s, silently fail in production (`orchestrator/session.py:668`)
- [x] 🟡 `_last_autoscale`/`_ci_watcher_last`/`_coverage_scan_last`/`_dep_update_last` not declared in `ProjectSession.__init__` — accessed via `getattr` fallback, misleading class API (`orchestrator/session.py:107`)
- [x] 🟡 `import_from_proposed` INSERT bypasses `add()` — missing `source_ref` and `is_critical_path` columns; imported tasks can't be marked critical path (`orchestrator/task_queue.py:527`)
- [x] 🟡 `priority_score` column added but nothing writes to it — Phase 10 priority ranker is a schema-only stub with no scoring logic (`orchestrator/worker.py`)
- [x] 🟡 No CORS middleware on FastAPI app — mobile/remote access via Caddy HTTPS (stated in VISION) will fail with CORS errors (`orchestrator/server.py:72`)
- [x] 🔵 `schedule` endpoint error message incorrect — said "ISO 8601" but parser only accepts `HH:MM`; fixed to "Use HH:MM (24h), e.g. 09:00" (`orchestrator/server.py:471`)
- [x] 🟡 Skill name collision with Claude Code built-ins — spike run 2026-07-10, **VERDICT: keep the shared names permanently (won't-rename)**. Full sweep of 584 raw matches showed the old "~37+34 refs" estimate conflated infra paths (`logs/loop`, `.claude/loop-state`, REST routes `/api/sessions/{id}/loop/*`, `verify_backlinks.py`) with skill-name refs — orchestrator .py + tests/test-loop.sh contain **zero** Clade-skill refs. But the true rename cost is *larger*: /loop 123 + /review 66 + /verify 83 refs ≈ **~193 manual edits** after excluding regenerated mcp-package mirrors and append-only history, plus four classes of un-greppable breakage: (1) MCP tool names derive from skill dir names — external Cursor/Cline configs break silently; (2) `configs/templates/VERIFY-*.md` already stamped `Managed by /review skill` into downstream projects; (3) `start.sh:895` hard-cats `~/.claude/skills/verify/prompt.md` on installed machines; (4) muscle memory. Collision risk is already neutralized: `/verify` is `user_invocable: false` (typed always hits built-in — now locked by VERIFY.md SC23), built-in `/loop` is TUI-level with a different arg shape and doesn't co-appear in the model's skill list, `/review` is the only true dual listing but both descriptions cross-route — **zero misroute incidents since disambiguation shipped (2026-04-17 / 2026-06-04)**. Both proposed target names rejected: `/verify-all` would newly prefix-collide with `/verify`; `/converge` orphans the `/loop`↔`/iloop` pair. Contingency: if a real `/review` misroute pattern ever emerges, rename only `/review → /coverage`.
- [x] 🔴 `redact.py` had no pattern for underscore-style API keys — DONE 2026-09-02. `generic_secret_key` added after `stripe_key`, and `stripe_key` widened to cover test keys. `checks.sh`'s inline fallback carries the same shape now, with an explicit leading boundary because POSIX ERE has no portable `\b` and the prefix sits inside the ordinary word `task_`; `tests/test-checks.sh` pins both directions. **The provenance sentence in the original item was withdrawn:** the claim that such a key sat in `history.jsonl` until the radar run removed it could not be substantiated on disk. The pattern gap was real and is demonstrated; the incident was not.
- [x] 🔴 Correction capture wrote raw user prompts to disk — DONE 2026-09-02. Redaction runs once, after the correction gate (so python3 does not spawn on prompts that write nothing) and before `cp_bound_prompt` (clipping first can cut a token below its detection threshold). The filed item missed a **third** write: the lib-missing fallback branch leaked the same prompt. The prescribed sed fallback turned out unsafe — fixed-count patterns mask only a token's prefix, measured leaving 16 of 48 characters on disk — so the degraded path detects and withholds the whole prompt instead.
- [x] 🟡 `reverted_files` is not a revert set — DONE 2026-09-02. Now the intersection with the command's own pathspec; the loose session list survives as `session_files`. `git revert` and `git reset --hard` genuinely cannot yield a file set and the hook is async, so those record `revert_scope` and leave `repeat` null rather than substituting a guess. `correction-detector.sh` unions `session_files` back in so the injected signal keeps its breadth.
- [x] 🔵 `session-scorecard.sh` awk parsed one JSONL style — DONE 2026-09-02, and it was **not** latent. The three-argument `match()` errors on mawk, the default `awk` here, and a trailing `|| echo 0` turned that into a plausible zero: both correction counters had been structurally 0 for the life of the file. Rewritten on `jq`, which the script already hard-depends on. `tests/test-session-scorecard.sh` is new and runs in CI.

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

- [x] 🔴 **The orchestrator control plane had no authentication** — DONE 2026-09-02, and it was worse than filed. `orchestrator/start.sh` binds `0.0.0.0` whenever it detects Tailscale, and that is the documented way to run the server, so the exposure was the whole tailnet rather than 40 local accounts; the port is 8765, not 8000. `GET /api/settings` returned `webhook_secret` and the usage tokens in plaintext. Worst: `/ws/chat` **starts** a `claude --dangerously-skip-permissions` PTY if none is alive and forwards keystrokes into it, so it was unauthenticated remote code execution, not merely an open control plane. Closed with default-deny ASGI middleware (not per-route `Depends`: `BaseHTTPMiddleware` never sees a websocket scope, and a dependency on 93 decorators is one the 94th forgets), a token minted on first start into a 0600 file, secret masking on the way out, and a test that walks the real route table. `caddy-setup.sh` does add Basic Auth but only in front of a public domain, never the socket.
- [x] 🟡 `goal-cc-codex-adaptation.md` leaked ten open items past the roadmap gate — DONE 2026-09-02. All **ten** were delivered, not eight; the file was archived with a per-requirement outcome table rather than deleted. The gate now checks **location**, not checkbox state: gating on state would have broken `/loop`, which reads `- [ ]` out of a goal file as its work queue. It judges tracked files only — the first version globbed the directory and immediately false-positived on `tests/test-loop.sh`'s throwaway fixture.
- [x] 🟡 The 2026-08-31 radar run's output was uncommitted — DONE 2026-09-02. Three cross-project rules moved to the global instruction file; four that name this repo's own tooling stayed.
- [x] 🟡 **`worker.py` is a 30-import hub — the finding was wrong.** Verification measured the topology: `worker_routing` is not imported by `worker.py` at all, and five siblings have consumers besides it, so it is not the star the item described. The by-responsibility split it demanded is unavailable for a 60-attribute stateful class without mixins, which contradict this file's own cohesion rule. What was real: four dead import lines, now removed (28, not 30). The "15 modules per component" count also treated a shared name prefix as a component boundary; those 15 serve five different consumers.
- [x] 🟡 Two files sat within 100 lines of the 1500-line gate — DONE 2026-09-02. `worker_tldr.py` 1459 → 735 with a new `repo_map.py` (762): the split is by responsibility, not one more leaf — repository-structure analysis is pure and synchronous, the half that stays spends money. `loop-runner.sh` 1407 → 1143 with a new `loop_verify.sh` (286). The census in the original item was wrong three ways: **two** files were within 100 lines, not three; the third-closest was `tests/test-loop.sh` at 1434, which the item never mentioned and which this very split pushes closer; and "eight above 1100" was fifteen, three of them generated copies whose split would cost a regen cycle. No rule actually says a file within 100 lines of the ceiling is blocked — the rule is a hard 1500, and the case for acting early rests on this repo's two recorded ceiling collisions.

- [x] 🟡 Nothing built the web UI — DONE 2026-09-02, with three corrections. The dist-absent fallback did **not** serve the legacy `app-*.js` UI: `index.html` became the Vite shell in `7d5603b`, so the fallback served a page no browser can boot, and those 2705 lines had been unreachable since. eslint is absent from the lockfile entirely, so `npm run lint` was never runnable and an eslint config would not have fixed it. Two defects the audit missed and the fix covers: `GET /` served the un-built shell even where `dist` existed, and `/web/usage.html` 404'd once `dist` existed because vite copies no `publicDir`. Committing `dist` was never an option — already ruled out in `docs/goals/align-elites.md`.
- [x] 🟡 Settings keys published and read by nothing — DONE 2026-09-02. **Four, not five.** `replay_interrupted_on_startup` was a false positive: it is read in `config.py` and called from `lifespan` on every startup, and the audit's detector excluded all of `config.py` rather than just the defaults literal. `reactions_enabled` and `min_workers` are wired; `reaction_configs` and `patrol_auto_ideas` are deleted. Wiring `reaction_configs` as published would have been harmful — its copy carries three of five rules and the executor replaces rather than merges, so anyone using the generated reference file would silently lose two. `test_every_setting_has_a_backend_reader` now enforces the invariant.
- [x] 🟡 `mcp_server.py` blocked its event loop for five minutes — DONE 2026-09-02. `asyncio.create_subprocess_exec` + `wait_for`, with the timeout path SIGKILLing the process group and draining pipes. Recorded as an invariant in CLAUDE.md, because the same shape exists on the second MCP surface.
- [x] 🟡 Release drift — DONE 2026-09-02. v0.3.1 cut across every surface. The mcp-package half needed **five** sites, not one, including `SERVER_VERSION`, which is what the MCP server tells connecting clients. **No tag created — publishing is an operator decision.**
  - [ ] Owner: tag and publish v0.3.1 (a `v0.3.1` tag on the release commit and a
    GitHub release), or record that it stays untagged on purpose. Only v0.1.0 and
    v0.2.0 exist (checked 2026-11-06). Listed in § Needs the owner.
- [x] 🟡 No Python lint gate — DONE 2026-09-02, and it earned its keep on the first run: two live `NameError`s that had shipped green for months. `Worker.stop()` awaited an unimported `preserve_worktree_wip`, so every worker stop path raised before cleanup. Both fixed, both suppressions deleted in the same commit. `BLE001` is deliberately not selected: 435 blind excepts is a body of work, not a gate.
- [x] 🟡 Fixed `/tmp` paths on a shared host — DONE 2026-09-02. All seven sites go through `configs/hooks/lib/runtime-dir.sh`, which fails closed on a squatted path.
- [x] 🟡 Shell portability — PARTIALLY DONE 2026-09-02, and **half the finding was false**. All eight `stat -c` sites already had a `stat -f` fallback; the `mapfile` hit was a comment saying mapfile is deliberately avoided; the `awk match(` hits were Python `re.match` in a heredoc. Six real gaps fixed. The proposed shared `portable.sh` was rejected on inspection: it would put a hard sourcing dependency inside a synchronous SessionStart hook, and `configs/scripts/` must run from a bare checkout.
- [x] 🔵 `compression_feedback.py` was dead — DONE 2026-09-02, deleted. `check-arch-map.py` only walks modules to the doc and never back, so nothing in CI would ever have flagged the stale map line. `task_factory/`'s four modules are now listed in CLAUDE.md with the exclusion stated.
- [x] 🔵 `ci_watcher.py` subprocess without a timeout — DONE. The finding's mechanism was wrong (`git remote get-url` reads local config and touches no network) but the defect was broader: a blocking call inside a `create_task`'d coroutine stalls the whole event loop.
- [x] 🔵 Two tree-sitter tests had never run — DONE. Only the Go grammar gates them, so `requirements-dev.txt` takes tree-sitter plus that one grammar rather than all eleven packages.
- [x] 🔵 Docs parity — DONE. `README.md` gained the Supported Languages section the Chinese edition already had. `structural-close-ladder.md` was **reshaped, not extended**: it already carried a back link fused onto one line, and a future audit reading line counts would add a duplicate. Two sub-items were withdrawn: the 300-line README threshold is not actually enforced by `/sync`, and `BRAINSTORM.md` is deliberately exempt per `check-roadmap-authority.py`'s own docstring.
- [x] 🔵 swebench hard-coded an absolute path — DONE.
- [x] 🔵 `TODO.md` was 96% history — DONE. 874 lines to 361, all open items retained, closed phases archived. **Not** to `PROGRESS.md` as the item proposed: that file is a dated journal with zero checkboxes and is itself twelve times over the 100-line cap its own owning skill sets.
- [x] 🔵 The two batch runners were copies — DONE. 176 shared lines, extracted flat rather than to `lib/` because CI's shellcheck glob is non-recursive. The extraction exposed a live bug: `grep -c` where `grep -n` was meant fed worker 1 the literal string "2" and worker 2 an empty prompt on legacy-format task files.
- [x] 🔵 `install.sh` never prunes — DONE, orphan report only, print and never delete. **Most of the item's specifics were false:** `configs/models.env` exists, is tracked and is sourced by `loop-runner.sh`; `mcp_server.py` is installed by `install.sh` itself; the `compgen` guard was deliberate. Only the mechanism claim held.
- [x] 🔵 Session-start context cost — DONE. `session-context.sh` byte-budgets every unbounded input, whole rules only, newest first, with a dropped-count notice. A measured injection was 24,057 characters, 82.7% of it correction rules.
- [x] 🔵 The CORS default could never match — DONE, plus a defect the audit missed: the regex admitted all of `100.0.0.0/8` while Tailscale uses only `100.64.0.0/10`, so publicly routable hosts held a CORS grant. Pinned to the real CGNAT range.
- [x] 🔵 No dependency scan — DONE, weekly rather than per-push. It surfaced something the audit had backwards: `npm audit` was **not** clean (that reading came from `--omit=dev`), and `fastapi==0.131.0`'s `starlette<1.0.0` cap locked the app to the last 0.x starlette, carrying two HIGH advisories with no in-range remedy. Bumped and verified end to end against a live server, not just the suite.
- [x] 🔵 `task_schema.py` had no direct test — DONE, but **not** the test the item asked for: that one already existed in `test_schema_frozen.py`. The real gap was the upgrade path — five migrations that only ever run against a pre-existing old database and which no test had executed.
- [~] 🔵 Orphan agents — **WON'T FIX.** "Referenced by no skill" is the wrong liveness test: agents are invocable directly, `paper-reviewer` is documented in `docs/how-it-works.md`, and `second-opinion-gemini` has contract tests. The same criterion would condemn `code-reviewer` and `type-checker`.

**Opened by the same wave** — found while fixing the above, none of it in the original audit:

- [x] 🔴 **Scrubbed what was already written — and the item understated it by an
      order of magnitude.** DONE 2026-09-02 via `configs/scripts/scrub-corrections.py`
      (default dry-run, `--apply` to rewrite, named files or a directory sweep;
      10 tests in `orchestrator/tests/test_scrub_corrections.py`).

      Three corrections to the filed item, all found by measuring rather than
      by trusting it:

      1. **"Both files" was three.** The credential was also in two `.bak-*`
         copies made by earlier maintenance passes, sitting in the same
         directory at the same mode. A scrub that walks only the files someone
         remembered leaves the key in a snapshot of itself. That is why this is
         a script that sweeps a directory, not a command.
      2. **"On a shared mount" was wrong.** It is local ext4, and the group is
         single-member, so 0664 exposed the file to any local account rather
         than to a set of collaborators. The corrections files were 0664; the
         session transcripts are 0600.
      3. **A raw scan of a JSONL file misses credentials.** A newline is stored
         as the two characters `\` and `n`, so a key that began a line inside a
         captured prompt sits on disk right after the letter `n` — a word
         character, so `\b` does not match. Measured: the same 44-character key
         appeared twice on one line and the raw scan reported one. Exactly the
         CJK bypass from earlier today, one encoding layer up. The scrub decodes
         each record and then replaces every literal occurrence. The live hook
         path is unaffected — it redacts before encoding.

      A read-only census of all 1,039 `.jsonl` files under `~/.claude` then
      found **158 credential occurrences, 37 distinct**, far outside the
      corrections directory. Cleaned: the corrections directory, the prompt
      history (17 across 5 kinds), and one world-readable file-history snapshot.
      **Deliberately not cleaned**: two session transcripts, 0600 and owner-only.
      They are the harness's own resumable state, the remedy for a leaked key is
      rotation rather than masking, and that is the owner's call. The command is
      in the report.

- [x] 🔴 **Credential rotation — owner decided not to rotate.** 2026-09-12: the
      13 credentials found by the census were masked from disk; the owner
      判断 rotation is not needed and closed it. The census table and the
      re-check command stay in git history if that changes. Nothing further to
      do here.

- [x] 🟡 **Two session transcripts still hold 12 occurrences.** CLOSED 2026-11-06:
      neither file exists any more, in any config dir, profile, the dotfiles sync
      store or the keep-sessions store (searched by session id), so there is
      nothing left to scrub and nothing was run. Mode 0600,
      owner-only, and they are the harness's own resumable state, so they were
      deliberately left alone: for a leaked key the remedy is rotation, after
      which every copy is inert.

      **The owner has since declined rotation** (2026-09-12), which inverts
      this. With no rotation coming, the plaintext in those two files stays
      live indefinitely, so scrubbing is the only remaining mitigation rather
      than an optional tidy-up before a rotation that would make it moot. Left
      for the owner rather than done: these are their own session files, and
      scrubbing edits the harness's resumable state.
      `python3 configs/scripts/scrub-corrections.py ~/.claude/projects/-home-alexshen-projects/438ce949-b228-4732-8f6e-7bfc8a3feae7.jsonl ~/.claude/projects/-home-alexshen-projects-business-business-tools-tinyfish-partnership-research/ad98341a-1dcf-42ee-b85b-3ab4eb5461e4.jsonl --apply`

- [x] 🔴 **`prompt-tracker.sh` was writing the first 100 characters of every
      long prompt to disk, and a pasted key is very often in the first 100
      characters.** Found by the census above, in code written earlier the same
      day: the rewrite replaced the old format's raw `prompt` field with a
      `preview`, which is the same leak through a smaller window. Nothing ever
      read a stored preview back — the repeat check greps the `exact`
      fingerprint and the LSH bands, and the message quotes the prompt already
      in memory — so the record now carries fingerprints and nothing else.
      Pinned in `tests/test-hooks.sh` §7, which also asserts the record is still
      written and that repeat detection survives storing no text.

- [x] 🟡 **`session-scorecard.sh` read a field that had never been written.**
      DONE 2026-09-02. It selects `.domain` from `history.jsonl` to find which
      rules had a correction in their area this session. The field was in 0 of
      983 records, so every record classified as `unknown`, the domain match
      never fired, and `record_rule_hit` credited every rule on every run —
      rule-effectiveness counts measured nothing.
      Two causes, both in `correction-detector.sh`: domain detection ran *after*
      the record was appended, and it was nested inside the `stats.json` branch,
      so a machine without that file computed no domain at all. Detection is now
      unconditional and happens before the write, and both write paths carry the
      field. The test asserts the resolved value rather than merely non-null,
      because `unknown` is what a missing field produces downstream too — and it
      needed a real git repository to do that, since the shared fixture has only
      a `.git` directory and `detect_domain` classifies `git diff` output.

- [x] 🟡 **`revert-detector.sh` filed every revert under the wrong repository.**
      DONE 2026-09-02. It recorded `project` from `$CLAUDE_PROJECT_DIR` — the
      session's repo — while the command usually operated on another: 68 of 92
      informative records began `cd <other repo> && git …`. `repeat` keys on
      `.project`, so it compared a file against reverts in a repository it had
      never been in, and could neither detect recurrence in the right repo nor
      be trusted when it fired. `rd_revert_base` already computed the right
      directory for shadow matching; only the record kept using the wrong one,
      so the fix is to assign `PROJECT` from it and let the shadow match reuse
      that single value.
      **The first version of the test was itself the bug it was testing.** It
      called `assert_eq`, which this suite never defined, so both assertions ran
      as an undefined command: bash wrote to stderr, the suite counted nothing,
      and the run stayed green at exactly 39 tests. Defining the helper took it
      to 41, and red-phase confirms the attribution assertion fails without the
      fix.

- [x] 🟡 **`PROGRESS.md` was 1,209 lines against the 100-line cap its own
      skill sets.** DONE 2026-09-02. The `/sync` skill says keep it under 100
      lines and move older entries to `docs/progress-archive/YYYY-MM.md`. It
      said so in prose only, so the file grew to twelve times the cap and the
      archive directory was never created — the same shape as every other drift
      in this audit, a rule with nothing checking it.
      `configs/scripts/archive-progress.py` now splits the file by dated entry,
      keeps the newest that fit plus anything marked `[ACTIVE]`, and writes the
      rest to the month file the skill names. 65 entries in, 5 kept, 60
      archived across three months, 65 entries out — nothing lost. `--check`
      runs in CI as syntax-check gate 18, and adding it immediately caught
      `CLAUDE.md` still claiming 17.

- [x] 🟡 **`ReactionConfig.action` was decorative.** DONE 2026-09-02. Both
      consumers in `worker.py` swallowed every triggered reaction into a flat
      `logger.warning`, so `abort`, `escalate` and `warn` were the same event
      with different spelling — and one shipped default carried the message
      *"Behavioral loop detected — aborting task"* while nothing aborted
      anything. The field decides the reported level now, through an explicit
      `ACTION_LEVELS` table, and an action the module cannot dispatch raises
      `UnknownReactionAction` when the executor is built rather than being
      ignored when it fires. A silent no-op is what made it decorative.
      The `loop_detected` default no longer claims an abort; it escalates and
      says the worker continues. Eleven tests, three of which fail against the
      old module: the two levels are distinguishable, an unknown action is
      refused, and no shipped message promises an abort.

- [ ] 🔵 **Decide whether a reaction should be able to stop a worker.** The
      `abort` action maps to CRITICAL and dispatches no kill path, which is
      honest but not the original intent. Wiring one needs a worker-side
      contract first: what the task's status becomes, whether it is retried,
      what the evidence bundle records, and whether a regex match on a poll
      string is enough evidence to end a run. Referenced from the comment at the
      top of `orchestrator/reactions.py`.

- [x] 🟡 **The version-alignment gate required the hand-sync it exists to
      prevent.** DONE 2026-09-02. The expected version was a literal in the
      test, so cutting a release meant editing the gate that catches a missed
      edit — the same failure it guards against, one level up. It is derived
      from `mcp-package/pyproject.toml` now.
      It also covered four surfaces where there are six: `.claude-plugin/plugin.json`
      and the generated `plugins/clade/.codex-plugin/plugin.json` each carry a
      version and neither was checked, so either could have shipped stale with
      the suite green. The Codex manifest is compared on the part before the
      semver build metadata it is regenerated with. Red-phase confirmed on each
      surface separately, and on a bumped `pyproject.toml`.

- [ ] 🔵 Patrol reports are written and never read. `start.sh` writes `~/.claude/patrol-report-DATE.md` and nothing parses it back; `patrol_auto_ideas` was the flag for that missing ingestion and was deleted rather than left as a published lie. Re-propose with a real design.
- [ ] 🔵 **`configs/scripts/start.sh` refuses to start at 95% disk use, as a
  percentage of the volume.** On a 3.6 TB host volume that is 186 GB free (seen
  2026-12-08). Consider an absolute free-space floor beside the percentage.
- [x] 🔵 `reactions.create_executor_from_config` has zero production callers and reads a settings key that no longer exists. Removing it means dropping three tests in `test_leaf_modules.py`. DONE 2026-09-08 — removed, with the three tests that only covered it.
- [x] 🔵 Nothing enforces the top-level `docs/*.md` header convention; two of fourteen files had drifted off it and no gate noticed. Cheapest control: assert in `check-references.py` that every top-level `docs/*.md` links `../README.md` in its first three lines. DONE 2026-09-08 — `check-references.py` now asserts every top-level `docs/*.md` links back to the README in its first lines, and the two drifted files were fixed. Red-phase checked against a deliberately broken page.
- [x] 🔵 The global agent rules assert that `/sync` flags a README over 300 lines. The shipped skill has no such logic — its only line-count rule caps `PROGRESS.md` at 100. Implement the check or correct the claim. DONE 2026-09-08 — implemented in the skill rather than by correcting the claim, and the generated mirrors were regenerated.
- [x] 🔵 Web lint has no home. The `npm run lint` script was deleted because eslint was never installed; re-adding it properly needs a `web` job in `ci.yml` and the coupled checklist line in `docs/ci-gates.md`, which `check-ci-checklist.py` enforces.
  Done 2026-12-09 (#415): a `web-lint` job in `ci.yml` runs an eslint the
  lockfile installs over `orchestrator/web`, with its checklist line in
  `docs/ci-gates.md`.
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
### Standing-brief configuration — 2026-09-02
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

- [x] 🔴 **The repeat-brief detector had never spoken.** `prompt-tracker.sh` was
      async and reported through `systemMessage`, which an async hook cannot
      deliver — across 386,760 logged prompts and nine patterns past its own
      threshold it produced nothing, ever. That silence is the direct cause of
      the owner hand-typing the same long brief: nothing told them it had become
      a pattern. Now sync via `additionalContext`, bounded log, min-hash + LSH
      fingerprint so a changed opening sentence no longer hides the repeat, and
      it speaks once per pattern. Six tests.
- [x] 🟡 **Fan-out is now available by default and was being suppressed.**
      `ultracode: true` makes Claude Code plan a workflow per substantive task;
      it was set nowhere. `install.sh --ultracode[=small|medium|large]` is the
      opt-in. Two things in this repo fought it: `configs/CLAUDE.md`'s blanket
      "use at most three agents", installed globally and read every turn — it
      sat in context while a 166-agent review ran — and the absent
      `workflowSizeGuideline`. Both fixed; the recursion cap stays because a
      Workflow orchestrates from the lead and never needs to nest.
- [x] 🟡 **`/landscape` skill added.** Encodes the whole-system report brief the
      owner kept retyping: the 18-section spine (stakeholder framing, testable
      goal, parts inventory with repo and owner, surfaces including dormant
      ones, one traced task, decisions, abandoned attempts, a capability-ladder
      gap, exactly one next step, declared omissions), the ranked archaeology
      for recovering failed attempts, and the two-step org survey.
- [x] 🔴 **`frontend-design` was empty and is now filled.** The owner's standing
      design brief — measured at fifteen appearances in `history.jsonl` over five
      months, the canonical one 9,181 characters — said *"请调用 frontend-design
      skill，并严格遵循它的设计规范与最佳实践"*, and the skill contained **none** of
      what it was pointing at: zero hits across the whole directory for
      scroll-jack, Framer Motion, prefers-reduced-motion, bento, Linear, Vercel,
      Poppins or BRAND.md. The brief had a home and the home was empty, so it
      got re-typed. Recovered from the logged instances into
      `references/brand-differentiation.md` and wired into phase 4 and the
      handoff contract.
      **The most valuable part is that the brief has two versions that
      disagree.** The first told Claude to follow Linear, Vercel, Stripe and
      Anthropic's restrained palettes; that produced three sibling sites that
      looked alike, so the second forbids exactly what the first recommended.
      The reference records the ban list *as the correction to its own earlier
      version*, which is the only form in which it makes sense. Client
      specifics — the brand names and internal domains — are deliberately not
      in the public repo; only the reusable method is.
- [x] 🟡 **The correction taxonomy had no class for a standing preference, so
      the most expensive failure in the log was invisible to it.** All nine
      classes describe something wrong with an answer. A repeated brief has no
      wrong answer — each instance was answered correctly, which is exactly why
      no correction was ever recorded and nothing ever escalated. Measured at
      the time: 386,760 prompts, 2,990 fingerprints, nine past the repeat
      threshold, and one 9,181-character brief typed fifteen times over five
      months. Added `standing-preference` to `correction-detector.sh` and made
      it promotable in `rule-utils.sh`, since persisting into every session is
      the whole remedy rather than a side effect. It routes differently too: a
      repeated brief needs a home, not a reminder, so step 3b sends a procedure
      to a skill and a rule to CLAUDE.md and checks the home is not already
      there and empty. Red-phase checked in `test-audit.sh`.
- [x] 🔵 `install.sh --ultracode` has no test. `tests/test-install.sh` covers the
      spawn-depth merge next to it; the same shape applies — assert the two keys
      land, that an existing `settings.json` key survives the merge, and that an
      invalid size falls back to medium rather than writing garbage. ALREADY DONE — and it was already done when the item was filed. `43d3b7a` closed it eleven minutes after `a662335` opened it; only the checkbox was never ticked. All three named behaviours are covered by "Suite 10" in `tests/test-install.sh`, including the `cleanupPeriodDays=4242` canary for the key-survival case.

### Review of the review — 2026-09-02, second pass

- [x] 🔴 **The orchestrator has never run — and that is deliberate.** The
      measurement stands: no `tasks.db` on this host carries the current schema
      (three exist, two hold zero rows, the third holds 12 and predates
      `agent_runtime`, `provider` and the evidence bundle), and no evidence store
      exists at all. **DECIDED 2026-09-02 by the owner: the GUI is dormant —
      effectively fully disabled — and all work happens in the terminal. It may
      be rebuilt later, so nothing is deleted.** So this was never a defect; it
      is the expected consequence of a decision that had not been written down
      anywhere. What follows from it is a scope rule, below.
- [x] 🟡 **The scope rule is mechanical now, not a note.** DONE 2026-09-02.
      `docs/layers.json` declares each surface as `load-bearing`, `dormant` or
      `generated`, with the reason and the date, and defines that vocabulary in
      the file itself rather than somewhere a reader has to find. The
      orchestrator is `dormant` with an explicit "do not delete, do not treat as
      debt; CI keeps it compiling and that is the contract".
      `/review`, `/cso` and `/next` each read it before ranking anything, so the
      marker changes what an audit does rather than merely existing.
      `configs/scripts/check-layers.py` keeps the declaration matching the tree —
      unknown status, path that does not exist, dormant with no reason, and an
      unclaimed source directory each fail it, checked one at a time. It caught
      two unclaimed directories on its first run, which is why the `cli` layer
      lists eight paths and not five.

- [x] 🟡 **`subagents` was declared for both providers, read by nothing, and
      wrong.** DONE 2026-09-02. The routing machinery already existed:
      `resolve_capabilities` enforces a task's `execution_requirements` against
      the runtime's capabilities, raising on a REQUIRED capability that is not
      SUPPORTED and recording a `Degradation` for a PREFERRED one. Nothing had
      ever declared this requirement, and Codex's state would have answered
      wrongly if anything had — `CONDITIONAL` with no condition expressed reads
      as "sometimes, depending", when `codex exec` spawns no sub-agent at all.
      Corrected to `UNSUPPORTED`, and the `sources` map now carries each
      condition instead of repeating the adapter name for every key, which is
      what made it as unreadable as the state it was meant to explain.
      Seven tests are the missing consumer: a run that must subdivide is refused
      on Codex and admitted on Claude, a preferred one degrades rather than
      failing, and no CONDITIONAL is allowed to ship without a stated condition.

- [x] 🟡 **Codex fan-out: the premise was wrong and the measurement shipped.**
      The original item said `codex exec` cannot subdivide. It can — measured
      2026-09-05 on this host's `~/.codex/state_5.sqlite`, which holds
      `source='exec'` parent threads with depth-1 children, reproduced live on
      CLI 0.153.4. The gate is the resolved model's catalog
      `multi_agent_version`, not the session source, so the capability is
      CONDITIONAL with the condition written down rather than UNSUPPORTED.
      The measurement half shipped too: `workflow-scorecard.py --codex-children`
      counts what a Codex worker actually delegated, with a self-test that
      distinguishes a real zero from an unreadable state file.
      **Still genuinely open, and narrower:** nothing counts N externally
      spawned `codex exec` processes as one fan-out. That is Clade's own
      parallelism over Codex, not Codex's, and the worker pool that would do it
      is in the dormant layer.
- [x] 🟡 **The polling rule now has a number.** DONE 2026-09-02.
      `workflow-scorecard.py --polls` reads lead-session transcripts and reports
      repeated status reads per background job, beside the straggler figures. A
      poll is a status-only Bash call that is not the first of its kind — the
      repetition is what makes it a poll, since checking once is a check.
      **The first version could not fire, which is the finding.** Its mutation
      guard was a bare `>>?[^&]`, and that matches the `>/` of `2>/dev/null`, so
      every status command that silenced stderr was classified as mutating and
      every session ever scanned reported zero polls. Zero read as discipline.
      Fixed, and it now reports 30 polls against 35 jobs in one recent session
      and 8 against 30 in another.
      Because this is the second instrument here to ship unable to fire, it has
      a `--self-test` with a positive and a negative control, wired into the
      same CI job as `red-phase-audit.py --self-test`. Reintroducing the
      original regex fails it.

- [x] 🟡 **Measured why the learning system does not measurably learn.** The
      item said measure the existing rules' effect before adding capture. Done
      2026-09-02, and the answer is that the instrument cannot fire, for two
      independent reasons.

      1. **`rule-effectiveness.json` is `{}` — it has never recorded anything.**
         Not a wiring bug: `record_rule_miss` is called, and reached. The gate in
         front of it is `RULE_DOMAINS[i] == DOMAIN`, and the two sides speak
         different vocabularies. `detect_domain` emits a closed set of eleven
         labels (frontend, backend, ml, devops, security, unknown…). Rules are
         filed under free text the model invents at write time —
         `windows-remote-probe`, `verify-gating`, `throughput`, `scope`,
         `proposals`. **The equality can essentially never hold**, so the best
         match is never found and no miss is ever recorded.
      2. **`stats.json` was not valid JSON.** It held two nested sets of
         unresolved `<<<<<<< Updated upstream` / `>>>>>>> Stashed changes`
         markers, so every `jq` increment failed into its own `|| rm -f` and was
         discarded, for an unknown length of time. A counter that stops counting
         looks exactly like a quiet week. `correction-detector.sh` now validates
         the file, keeps the unreadable copy beside it, and reseeds — pinned by
         three assertions in `tests/test-correction-pairing.sh`. The live file is
         repaired by taking the largest value seen per key across the conflicting
         branches, since counters only increase.

      **Deliberately not "fixed" by loosening the match.** The word-overlap
      score the code already computes was tried against the real rules: for a
      correction about a hardcoded model and a stale deployed copy, the top
      match was a rule about auditing asset provenance. Common English words
      dominate. Shipping a threshold on that would replace an absent number with
      a wrong one, which is worse. What is needed is a shared vocabulary between
      the classifier and the rule format, and that is a design decision, filed
      below rather than guessed at.

- [ ] 🟡 **Decide the shared vocabulary for rule domains.** Either constrain the
      rule format's domain field to `detect_domain`'s closed set (loses the
      specificity of `windows-remote-probe`), or give each rule both a free-text
      tag and a closed-set domain, or replace equality with a real similarity
      measure validated against labelled pairs. Until one is chosen, rule-miss
      counting stays structurally impossible. Evidence and the rejected option
      are in the item above.

- [x] 🔴 **The catastrophic-`rm` guard reads flags out of FILENAMES, and it is
      the same textual-matching defect as the literal-path blindness already on
      record.** `pre-tool-guardian.sh:115-116` (and the duplicate pair at
      `169-170`) test the whole statement string for `\brm\b.*-[a-zA-Z]*r` and
      `.*-[a-zA-Z]*f` to decide that `-r` and `-f` were passed. Any hyphen in an
      operand can supply them. Reproduced 2026-09-07 on this host: `rm -f
      /home/alexshen/.claude/research/.radar-write-probe` was blocked as
      "Catastrophic rm -rf blocked on system/home directory" — there is **no
      `-r` flag in that command at all**; the `-wr` inside the filename
      `.radar-write-probe` matched, `-f` matched the real flag, and `/home`
      matched `DANGEROUS_NAMED_PATHS`. So any non-recursive `rm -f` under
      `/home` whose filename contains a hyphen followed by letters and an `r`
      is blocked, which is a large share of ordinary cleanup.
      This is the OVER-blocking mirror of the under-blocking already logged in
      `~/.claude/research/known-concepts.md` (2026-09-05, "literal-path guard
      blindness": the same guard allows `rm -rf $VAR/`, `${VAR}/` and bare
      globs). One root cause, both directions: the guard matches command TEXT
      instead of parsing argv. Fix is to classify tokens — options only before
      the first non-option operand — not to add more regex.
      **Not fixed in the 2026-09-07 radar run on purpose:** this is the
      always-on destructive block, the highest-stakes guard in the stack, and
      that run had no execute permission, so not one test could be run against
      a change to it. Needs a lead session with a working verifier.
      DONE 2026-09-07. The verifier it was waiting for is the suite built
      the day before, so this was fixed with tests rather than by reading.
      Both guardians now classify tokens: a token supplies flags only when
      it starts with `-`, after a `--` nothing does, long forms are read by
      name, and an option may still follow an operand because GNU rm
      permutes — what an operand may never do is BE one. The dangerous-path
      match is unchanged; only the flag question moved.
      The blast radius was wider than filed: the rewrite and refuse paths
      added on 2026-09-05 had copied the same text match, so a plain
      single-file `rm -f` of a variable path was being rewritten and one
      under a command substitution refused, both on the strength of a
      hyphen in the filename. Seven assertions failed before the fix; the
      suite is 95 cases with 30 of them parity checks, and the seventeen
      ordinary commands sweep clean.

- [x] 🟡 **`domain` is now written on every correction record and is `unknown`
      on every one of them.** Moving the call before the append
      (`correction-detector.sh:147`) fixed the *field's absence*, not its
      *value*: measured on this machine, all 32 records carrying `domain`
      (2026-09-02 → 2026-09-07, every record since the field was added) are
      `"unknown"`, so the rule-effectiveness matching the move was meant to
      restore still never fires. Cause is in the classifier's INPUT, not its
      vocabulary (distinct from the item above): `domain-detect.sh:15` derives
      the file list from `git diff --name-only --diff-filter=ACMR HEAD`, which
      **exits 0 with empty output on a clean tree**, so the `||` fallbacks never
      run and every grep misses. UserPromptSubmit is exactly when the tree tends
      to be clean — the user says "that's wrong" after the work was committed.
      The fix is a design choice, which is why it is filed: the session shadow
      (`cp_recent_files`, already read in this same hook) is the obvious
      alternative input, but it changes what `domain` MEANS — "files in the diff
      right now" vs "files Claude touched this session" — and that redefinition
      propagates into `stats.json` and every rule-miss count. Pick the meaning
      first. Note `_STATS_SEED` (`correction-detector.sh:173`) also lacks four
      domains `detect_domain` can return (`devops`, `security`, `cli`,
      `mobile`), so those increments land on a key that was never seeded. DONE 2026-09-08 — the classifier was starved of input, not of vocabulary, exactly as the item argued. This is the one that unblocks rule-effectiveness matching.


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

- [x] 🔵 `orchestrator/ruff.toml`'s "Known live bugs" block still describes two
      parked per-file-ignores in the present tense. Both bugs were fixed and both
      entries deleted in the same commit, so a maintainer triaging a
      worktree-cleanup failure is told `Worker.stop()` currently raises. Rewrite
      as a past-tense note about what the gate's first run found.
- [x] 🔵 `docs/MIGRATE_FROM_HERMES.md` still lists `compression_feedback.py` as
      "present in Clade today"; the module was deleted by this branch.
      `check-references.py` does not resolve backticked `orchestrator/*.py`
      paths, which is why nothing caught it — teaching it to would also have
      caught the stale CLAUDE.md map line.
- [x] 🔵 The 0.3.1 CHANGELOG section omits the release's own security work — the
      two HIGH starlette advisories, prompt redaction, per-user runtime paths,
      the MCP event-loop fix — and the two compatibility notes an upgrader needs
      (`/web` now 503s until built, `reaction_configs` and `patrol_auto_ideas`
      removed). Its `[0.3.1]` compare link also points at a tag the release
      deliberately did not create.
- [x] 🔵 `configs/skills/brief/prompt.md` probes the orchestrator with an
      unauthenticated curl and now reports it offline. Add the bearer header the
      way `docs/configuration.md` documents, then regenerate the mcp-package
      mirror.
- [x] 🔵 `configs/scripts/usage-agent.py`'s docstring and `CLAUDE.md`'s usage line
      still say "leave empty for open ingest". Ingest is exempt from the control
      plane only while `usage_ingest_token` is set, so an empty token now means
      the node must send the hub's `api_token` instead.
- [x] 🔵 `session-context.sh`'s dropped-rules notice counts header and blank lines
      as rules, so it reports more dropped than exist.
- [ ] 🔵 `CLAUDE.md`'s redaction paragraph justifies withhold-don't-substitute with
      "those patterns are fixed-count", which stopped being the reason when the
      pattern gained `{n,}` quantifiers. The reason that survives inspection is
      that a line-oriented sed cannot reach a PEM body and any partial mask still
      persists part of a credential.
- [x] 🟡 **The weekly `dependency-audit` job would have been red on its first
      scheduled run.** DONE 2026-09-02, and the filed claim checked out:
      `npm audit --audit-level=high` reported 4 high and 1 low against the
      unchanged lockfile — four PostCSS advisories including two arbitrary
      `.map` file reads, and four vite ones including the dev-server WebSocket
      arbitrary file read the job's own comment was written about.
      Fixed with `npm audit fix`, not `--force`: every bump is patch-level
      inside the existing range (vite 6.4.1 → 6.4.3, postcss 8.5.8 → 8.5.26,
      nanoid 3.3.11 → 3.3.18) and `package.json` is untouched. Verified the way
      CI will run it — `npm ci` from the new lockfile, then audit, then build —
      all three clean. DONE 2026-09-08 — rewritten as a past-tense record of what the gate's first run found. Verified that every config-bearing line is byte-identical and that F821 still fires. DONE 2026-09-08. DONE 2026-09-08 — added to both language files. DONE 2026-09-08, and the review caught it half-finished. The premise was also wrong: the route and port were correct, the real defect was a bare `curl` with no bearer token. The first delivery fixed that and left the mcp-package mirror stale, which turns a green gate red; the lead regenerated it before landing. DONE 2026-09-08, both halves. The docstring told operators ingest was open by default, which stopped being true when `TokenAuthMiddleware` landed: `/api/usage/ingest` is exempt from the control-plane token only WHILE `usage_ingest_token` is set, so leaving it empty requires a token rather than removing the need for one. `CLAUDE.md` said the same thing wrongly and is corrected, including the distinction from the separate `usage_hub_token` setting an orchestrator-running node uses. DONE 2026-09-08 — it counts rules now, pinned by a test.

- [ ] 🟡 Anthropic's documented fix for the other half of the prompt-cache miss —
      stagger a fan-out so the first response primes the shared prefix before
      the rest are sent — is not implemented. Only the system-prompt half is.
      Claude Code already does this inside its own Workflow runtime.
- [ ] 🟡 Adversarial verification with N skeptics is measurably overspent:
      Terminal-Bench V2 puts pairwise verification at 73.1% with one judge and
      77.5% with sixteen. This session ran three refuters per finding. One
      better-calibrated verifier returning a score plus its evidence belongs in
      `worker_review.py` instead.
- [x] 🔵 Three tests in `test_static_serving.py` use `with TestClient(...)`, which
      runs the FastAPI lifespan and therefore mints a control-plane token into
      the developer's real settings file. They exercise routing only and do not
      need it. DONE 2026-09-08 — the routing tests no longer boot the server that mints a token.
      **INVESTIGATED 2026-09-08 — half is already built, half is your call.**
      Measured against the tree: `oracle_verdict_samples` defaults to 1 and a
      default review spends two judge subprocesses, one per pass — not N
      skeptics. The only place N>1 is forced is a security or data-sensitive
      diff, bumped to 3 as a deliberate control on the auto-merge gate, and the
      cited numbers (73.1% at K=1 vs 77.5% at K=16) are a COST argument, not a
      correctness one — cutting it would be weakening a gate, which this sweep
      is not allowed to do.
      What is genuinely unbuilt is replacing the categorical confidence with a
      calibrated numeric score, which moves the threshold that authorises
      auto-merge. Nothing here measures oracle confidence today, so the
      threshold is yours to pick before anyone can implement it.

- [x] 🔵 `orchestrator/tests/test_worker_modules.py` is 1446 lines, 54 under the ceiling. The natural split lifts the autoscale and fan-out sections into their own file.
- [x] 🔵 `tests/test-loop.sh` is 1442 lines, 58 under the ceiling, and the loop-runner split just pushed it there by adding deploy-parity entries. It is now the closest first-party file to the gate after `test_worker_modules.py`.
- [x] 🟡 **`--model` did not reach every node, in three places rather than one.**
      DONE 2026-09-02. `loop_verify.sh`'s verify node and `loop-runner.sh`'s
      fix-task planner both ran a literal `--model sonnet` while every other LLM
      node used `$SUPERVISOR_MODEL`, and the planner's prompt separately told it
      in prose to "use sonnet model" regardless of `--worker-model`. The default
      is unchanged either way — `SUPERVISOR_MODEL` defaults to `MODEL_SONNET` —
      which is exactly why it went unnoticed: the flag looked like it worked
      until you asked which node ran what.
      `tests/test-loop-args.sh` now fails on any `--model <literal>` in the loop
      script group and on any prompt naming a model in prose. Both guards were
      red-phase checked separately. DONE 2026-09-08 — autoscale and fan-out moved verbatim into `test_autoscale_and_fanout.py`; the total test count is unchanged. DONE 2026-09-08 — the environment suites moved into a sourced sibling (`tests/test-loop-env.sh`), so the entry point named by CI and the checklist stays `tests/test-loop.sh` and neither needed editing.

- [x] 🔵 `node_test_sample` and `node_health_check` communicate through three bare globals (`LAST_TEST_OUTPUT`, `LAST_TEST_RESULT`, `PREV_FAILED`) that are now a cross-file coupling between `loop_verify.sh` and `loop-runner.sh`. Sourced shell makes it work; the `# Writes:` header is the only thing recording it. DONE 2026-09-08 — the verify state is a declared interface rather than three loose globals, with behaviour unchanged.

### Codex GPT-5.6 review — 2026-09-05

Filed from [`docs/research/2026-09-05-codex-gpt56-and-harness-review.md`](docs/research/2026-09-05-codex-gpt56-and-harness-review.md).
23 readers over the upstream source at `4df8027a97`, the 0.150–0.153 release
notes, the live model catalog with its per-model system prompts, this host's
Codex state databases, and the wider field. The yield is the same shape as the
2026-08-29 sweep: almost nothing upstream is a capability this toolkit lacks,
and what the sweep actually found is places where **this repository's own
record is wrong**. The four below were reproduced by hand before filing.

- [x] 🔴 **Both guardians allow every recursive delete an agent actually
      writes.** Measured with a probe that feeds real `PreToolUse` payloads to
      `configs/hooks/pre-tool-guardian.sh` and
      `plugins/clade/hooks/pre_tool_guardian.py`: both block the literal
      catastrophic forms, and both ALLOW the same recursive-force delete when
      the target is written as `$BUILD_DIR/`, `"$BUILD_DIR"/`, `${OUT}/`,
      `$OUT/` plus a star, `$(pwd)/` plus a star, `./` plus a star, or a bare
      star after a `cd`. The force-push rows are the control: both hooks ran
      and both acted, so those ALLOWs are decisions, not a dead hook. In Claude
      Code every Bash call is a fresh shell, so a variable set in an earlier
      call is unset in this one and the target expands to the filesystem root —
      the exact string `tests/test-pre-tool-guardian.sh` asserts a block for
      when it is typed literally. `rm --preserve-root` does not help, because
      the expanded argument is root-plus-star rather than root.
      The fix shape is already in the same file: the force-push branch answers
      `{"decision":"allow","updatedInput":{…}}`. Rewriting an unassigned
      `$NAME` target to `${NAME:?guardian: recursive delete on an unset
      variable}` leaves a set variable untouched and makes an unset one abort
      naming itself; command substitution and glob-only targets have no safe
      rewrite and should be refused. Needs the mirrored change in the Codex
      hook and cases in `tests/test-pre-tool-guardian.sh`, which today contains
      no unset-variable or glob-target case at all.
      DONE 2026-09-06. Both guardians now answer a delete they cannot
      resolve: a target headed by an unassigned `$NAME` is rewritten to
      `${NAME:?…}` through the same `updatedInput` shape the force-push
      branch already used, so a set variable runs untouched and an unset
      one aborts naming itself; a command substitution or a bare glob is
      refused, because neither offers a name to make required. A delete
      inside single quotes is left alone. `tests/test-pre-tool-guardian.sh`
      grew a REWRITE verdict and thirteen cases; sixteen assertions failed
      against the unfixed hooks before any code changed. A sweep of
      seventeen ordinary commands produced no new block.
      Known limitation, pinned as its own case rather than left to
      surprise someone: the rm rule has always been blind to command
      position, so delete text inside a DOUBLE-quoted string is rewritten
      too. Fixing that means command-position parsing for `rm` while
      keeping `echo $(rm …)` blocked, which is a larger change than this.

- [x] 🟡 **The two guardians have drifted, and the parity pair is untested.**
      The shell hook blocks a recursive delete of `/home`, `/etc`, `/usr`,
      `/var`, `/sys`, `/proc`, `/boot`; the Codex mirror's regex covers only
      root, `~`, `$HOME` and `${HOME}` at token start, so it allows what the
      Claude side blocks. `configs/codex-migration.json` records the two as a
      parity pair and `orchestrator/tests/test_codex_migration_policy.py`
      checks that pairing, but nothing feeds one command to both hooks and
      compares verdicts. That table-driven test is the durable fix; aligning
      the regex alone would drift again.
      DONE 2026-09-06, and the drift was wider than filed. Beside the
      named system paths, the Python mirror split commands on LINES where
      the shell hook splits on statements, so a home path merely sharing a
      line with a benign delete read differently on the two surfaces. Both
      now split on `;|&`. `assert_parity` feeds one command to both hooks
      and fails when the verdicts differ; twenty-two commands run through
      it, seven of which failed before the fix.

- [x] 🟡 **"Codex cannot fan out" is false, and it is written down three
      times.** `~/.codex/state_5.sqlite` holds two `source='exec'` parent
      threads that spawned depth-1 children on CLI 0.145.0, using Clade's own
      roles: `clade_cheap_explorer`
      (99,654 tokens, 2026-08-01) and `clade_cheap_worker` (58,092 tokens,
      2026-09-02). Upstream says why: the predicate that adds the spawn tools
      to a turn reads only the resolved model's `multi_agent_version` and never
      the session source, and `SessionSource::Exec` is whitelisted as a
      delegation root beside Cli and Mcp. So `orchestrator/worker_provider.py:363`
      (`subagents: UNSUPPORTED`, sourced "codex exec has no headless sub-agent
      spawn"), the docstring and `test_codex_subagents_is_not_a_shrug` in
      `orchestrator/tests/test_subagents_capability.py`, and the open item at
      the end of the 2026-09-02 audit section are all built on a false premise.
      The honest value is CONDITIONAL **with the condition written down** —
      delegation depends on the resolved model's catalog `multi_agent_version`
      (Sol and Terra carry v2, Luna v1) and, under v1, on explicit authorization
      in the prompt or `AGENTS.md`, which the managed block already grants when
      it tells Codex to delegate to `clade_cheap_explorer`. That is very likely
      what authorized both observed spawns. Note the test that forbids
      CONDITIONAL must change with it, and `configs/skills/codex-orchestrate/prompt.md:3`
      was right all along — it calls itself the manual version of native
      `ultra` fan-out.
      Reproduced live on 2026-09-05 against CLI 0.153.4: a headless
      `codex exec --json` run asked to delegate emitted a `collab_tool_call`
      and created a third `source='exec'` spawn edge (child depth 1, role
      `clade_cheap_explorer`, 55,549 tokens). The spawn is invisible in the
      JSONL — only the `wait` item appears, with an empty
      `receiver_thread_ids` — so a supervisor watching the event stream cannot
      see its worker's children and must read `~/.codex/state_5.sqlite`.
      DONE 2026-09-06. `subagents` is CONDITIONAL with the condition in
      its `sources` entry — the resolved model's catalog
      `multi_agent_version`, and under v1 delegation being authorised in
      the prompt or `AGENTS.md`. The gate did not weaken: REQUIRED admits
      SUPPORTED only, so a run that must subdivide is still refused on a
      route we cannot prove; only the PREFERRED degradation changed, from
      `unsupported` to `conditional`. The test that forbade CONDITIONAL
      now asserts the condition names `multi_agent_version` and that the
      falsified reason cannot come back. Three of its assertions failed
      against the old value first.

- [x] 🔵 **The cheap Codex tier is set to the middle tier.** Both the live
      catalog and upstream's bundled one encode `gpt-5.4-mini` ("small, fast,
      cost-efficient") → `gpt-5.6-luna` and `gpt-5.4` ("strong model for
      everyday coding") → `gpt-5.6-terra`, so OpenAI's own lineage puts Luna in
      the cheap slot. Clade sets Terra as `codex_cheap_model`
      (`orchestrator/config.py:312`, `templates/orchestrator-settings.example.json:116`,
      `docs/codex.md:215`), as the model of both profiles in
      `configs/codex-agents/`, and instructs Codex in prose to use it
      (`configs/CODEX_AGENTS.md:69`). Luna appears nowhere in the repository.
      The two profiles exist for bounded read-only discovery and one low-risk
      implementation, which is the cheap slot's job. Luna has the same tool
      surface, the same context window and the same effort ladder minus
      `ultra`, which a bounded subagent has no use for. Per-token prices are
      not in either catalog, so the saving is not quantified here.
      DONE 2026-09-06. `codex_cheap_model` and both `configs/codex-agents`
      profiles are `gpt-5.6-luna`; `codex_strong_model` stays Sol. The
      generated settings reference was regenerated rather than hand-edited.

      **Amended 2026-09-12:** two doc pages still named Terra as the cheap
      default — `docs/codex.md:223` and `docs/codex.zh-CN.md:178` — and
      `worker_routing.py` hard-coded `gpt-5.6-terra` as the fallback for a
      missing setting at two sites, so a machine with no explicit setting
      routed cheap work to the mid tier. Both fallbacks now read
      `_SETTINGS_DEFAULTS`, which removes the duplicate literal rather than
      re-syncing it.
- [x] 🟡 **`AGENTS.override.md` outranks `AGENTS.md`, so the managed block can
      be installed and never read.** Codex resolves instructions
      first-filename-wins with no merge, at both scopes:
      `LOCAL_AGENTS_MD_FILENAME = "AGENTS.override.md"` is probed before
      `AGENTS.md` in `codex-rs/codex-home/src/instructions/mod.rs:10` (home) and
      `codex-rs/core/src/agents_md.rs:42` (project), verified at the
      `rust-v0.153.4` tag. `install.sh` merges the Clade block into
      `~/.codex/AGENTS.md` and is careful in every other respect, but if an
      override file exists beside it Codex reads that instead and the merge is
      invisible. The string appears nowhere in this repository. Fix: warn at
      install time naming the shadowing file, never delete it (same report-only
      policy as the orphan sweep), plus a case in `tests/test-install.sh`. The
      same precedence also makes a claim wrong in four places — `docs/codex.md`
      states the order as AGENTS.md then CLAUDE.md, two skill surface files
      repeat it, and `configs/skills/delivery/scripts/git_context.py` implements
      that flat probe in code.
      DONE 2026-09-06. `install.sh` warns when a non-empty override sits
      beside the file it just merged, names it, states that the managed
      block will not load, and neither deletes nor moves it — the merge
      still runs, so removing the override is the whole fix. It tests `-f`
      as well as `-s`, because `[[ -s dir ]]` is true for a directory that
      Codex would never resolve. Three assertions in
      `tests/test-install.sh` failed against the unfixed installer, while
      the clean-install and file-preservation cases passed either way. The
      precedence is now stated in `docs/codex.md`, its Chinese copy, the
      two skill surface files, and implemented in `git_context.py`, which
      probes the override first and skips that directory's `AGENTS.md`
      when it finds one.

- [x] 🟡 **The Codex `SessionStart` hook misses `clear`, and the reason it
      matters is already written down on the Claude side.**
      `configs/settings-hooks.json:6` runs on `startup|clear|fork` and carries
      the rationale in its own description field: clear and fork mint a new
      session id with no baseline, so a startup-only matcher silently disables
      the stop gate for every cleared or forked session.
      `plugins/clade/hooks/hooks.json:5` says `startup|resume|compact`. Same
      lesson, learned on one surface, not carried to the other. Fix is the
      matcher plus an assertion in `orchestrator/tests/test_codex_plugin.py`,
      which today pins only which event names exist, not their matchers.
      DONE 2026-09-06, with a correction worth keeping. The first attempt
      at this — by a loop worker — set the matcher to `startup|clear|fork`,
      dropping `resume` and `compact` and adding `fork`, and wrote a
      docstring asserting that Codex has no `resume` source. The released
      enum says otherwise: `SessionStartSource` in
      `codex-rs/hooks/src/events/session_start.rs` at `rust-v0.153.4` has
      exactly `Startup`, `Resume`, `Clear`, `Compact`, and no `fork`. The
      matcher is `startup|resume|clear|compact`, and the test cites the
      enum so the next reader does not have to re-derive it.

- [x] 🔵 **A fabrication record went stale and now suppresses a real feature.**
      `docs/research/2026-08-29-ecosystem-audit.md:51` records `PostModelSwitch`
      and `--restricted` as fabrications that do not exist in CLI 2.1.236. Both
      shipped since: `grep -ac` against the installed 2.1.258 binary counts 38
      occurrences of `PreModelSwitch` and 17 of `PostModelSwitch`, and
      `--restricted` is in `claude --help`. The entry was correct when written
      and is read by later audit rounds as a standing claim, so left alone it
      does the inverse of its purpose. Amended in place this round; the general
      rule is that a "does not exist" finding needs a version stamp, because
      absence is only ever true of one build.
      DONE 2026-09-05 in the review PR: the entry carries a dated
      amendment naming both shipped features and the versions that shipped
      them.

---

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

- [x] 🟠 `node_commit_changes` 清扫无差别——worker 在 repo 内建的嵌套 git 对象（13,053 个文件，logs/claude-tasks/shadow/*.git）被整体扫进 main 并推送（business `e03bb70c`，已 revert `fa81f743`）。清扫应排除 `.git`、logs/、node_modules/ 或仅限 task-owned paths（与 CODEX_AGENTS.md 的 stage-only-task-owned-paths 同规则）。
  Done 2026-11-26 (#292): the sweep also skips `logs/claude-tasks/`,
  `node_modules` at any depth and any path inside another git repository, and warns
  once per nested repository. Not done: task-owned paths only, since the runners do
  not record which paths a task owns.
- [x] 🟠 脏工作树让 hydrate_context 爆炸——context 含 13,094 行 git status 时 supervisor 传参超 ARG_MAX（`/usr/bin/timeout: Argument list too long`，exit 126）。hydrate 应对 git status 截断/排除未跟踪目录，或 context 经 stdin/文件传入而非 argv。
  Done 2026-11-26 (#302): both. The supervisor prompt goes in on
  stdin (a goal file alone can pass 128 KiB), and the context's `git status` stops at
  200 lines with untracked directories collapsed.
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
- [x] 🟡 The review loop in `design-review.md` asks for captures at 390/768/1280/1440, but nothing in the skill produces them — the agent reaches for Playwright by hand each time. A `design-shots` helper (Playwright, four widths + dark mode, one PNG per width, optional ruler overlay) would make the loop's first step mechanical; `seo-visual` already carries the Playwright pattern to borrow.
  Done 2026-12-08 as `configs/scripts/render-matrix.py`: 390/768/1280/1440 ×
  light/dark × Chromium/WebKit (`--quick`: WebKit phone + Chromium desktop),
  reduced motion, every `<details>` open, optional `--storage-state` and
  `--latency`; PNGs, `contact-sheet.png`, `manifest.json` (git HEAD, dev-server
  flag, what each page reported). Exit 2 = NOT RUN/PARTIAL with the install
  command. frontend-design's review loop and /verify's UI strategy run it and
  require the contact sheet opened before "verified". Tests:
  `orchestrator/tests/test_render_matrix.py` (a fake Playwright lane runs in CI;
  the real-browser lane skips there, since CI installs no Playwright). Not
  built: the ruler overlay — the review still asks the reviewer to overlay one.
- [x] 🟠 `configs/scripts/design-lint.py` is at 1,489 of the 1,500-line ceiling after the `source` lane and its runtime checks landed. The next change to it must split first, not trim: the source lane (`# ─── Lane: source` through `lint_source`) is self-contained except for `Report`, `resolve_value`, `custom_properties`, `_STYLE_BLOCK` and `_FOCUS_RESTORE`, which the `html` lane shares — move those five into `design_lint_common.py`, the lane into `design_lint_source.py`, and keep `design-lint.py` as the CLI. `test_design_lint.py` loads the script by path (hyphenated name), so the split module needs the same `spec_from_file_location` treatment; `install.sh` already copies every `configs/scripts/*.py`, so deployment needs no change.
  Done 2026-11-26 (#284): split as written, with no change in behaviour:
  `design-lint.py` 818 lines, `design_lint_source.py` 633, `design_lint_common.py` 98.
  One step the item missed: the Codex plugin's `artifact` skill now declares both
  modules, without which its copy would fail with `ModuleNotFoundError`.

## 2026-09-20 skill listing budget follow-ups

- [x] 🟡 ~~Trim the longest model-facing descriptions to bring the fraction back to 0.04~~ **Done 2026-09-20, landing at 0.05 instead of 0.04 — decision recorded:** every named skill was trimmed (radar, localize, codex-orchestrate, frontend-design, banana, plus the next tier: outbound, seo, loop, qa-explore, domain-model, landscape, equip, review, audit, internal-deploy, skill-new, obs-review-loop, converge-loop, go) and the email hub (next item) made email-check name-only. Listing: 38,660 → 33,998 chars; minimum fraction 0.0424. Two things moved the target: (1) the fraction is a CAP, not the cost — what is sent is the listing itself (~8.5k tokens), so the trims are the saving and the fraction is only the ratchet; (2) 0.04 would leave ~zero headroom, so the next skill added would break the gate. 0.05 keeps ~6,000 chars (~15 skills) of headroom, matching the previous commit's headroom convention. Constraint discovered: the Codex plugin carries only `description`, so the platform/Chinese triggers that `test_frontend_design_pipeline.py` requires must live in frontend-design's description, not only in `when_to_use` — and every trim must keep the golden-set phrases in `test_routing_eval.py` literally (substring matching).
- [x] 🟡 ~~The six `email-*` skills have no hub~~ **Done 2026-09-20:** added the `email` hub (configs/skills/email/SKILL.md, routes check|audit|plan|review|sequence|write like `/blog`), `email-*` are name-only (81 overrides), `email` added to the codex-migration marketing-domain-bundles exclusion, and a golden routing test ("email inbox triage deliverability sequence" → email) wires the hub into `test_routing_eval.py`.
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

- [x] 🟠 **The correction-pairing shadow is blind to a Bash-side write — the
  tool-bypass failure Ronacher named, on the pipeline that grounds every rule.**
  `edit-shadow-detector.sh` is wired to `Edit|Write` only
  (`configs/settings-hooks.json` PostToolUse) and reads nothing but
  `tool_input.file_path` (`edit-shadow-detector.sh:13`), so a file rewritten
  through the Bash tool — `python3 - <<EOF`, `sed -i`, `cat > f`, `tee` —
  never enters the session shadow. Downstream, three consumers go quiet for
  exactly those files: `correction-detector.sh`'s "Concrete signal" block
  (files behind this correction), `revert-detector.sh`'s `reverted_files`
  (shadow ∩ pathspec → `[]`, so `repeat` can never fire), and the shadow-first
  `domain` classifier added 2026-09-08. Same shape as the `worker-checkpoint.sh`
  blind spot fixed 2026-09-16 (`2acb91a`), but that fix took a snapshot; the
  shadow needs file NAMES, which a PostToolUse Bash hook does not receive.
  Capability we lack: pair a rejection with a file the agent changed from the
  shell. Shape of a fix: PreToolUse Bash records `git status --porcelain` into
  the session scratch (pre-tool-guardian.sh already runs there), PostToolUse
  Bash diffs it and appends the delta to the shadow; untracked files need the
  `--others --exclude-standard` half. Not built in the 2026-09-21 sweep: that
  run had no execute permission, and this touches two hooks with an async
  ordering question. How often it fires is NOT measured — the shadow records
  what it saw, not what it missed.
  Done 2026-12-08 (#407): a sync PreToolUse Bash run of
  `edit-shadow-detector.sh` saves the repository's dirty state, and PostToolUse
  (PostToolUseFailure for a non-zero exit) records the paths whose state changed
  (`lib/correction-pair.sh`, "Bash-side writes"). Still unmeasured: how often
  Bash-side writes reach the shadow in real sessions, and the Pre hook's latency
  in a very large repository.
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
- [x] 🟠 **`history.jsonl` keys a correction on the raw cwd, so one repository
  is many "projects" and recurrence can never match.** First filed by the
  2026-08-24 radar run (which never reached TODO.md — its digest sat in `$HOME`)
  at 63 distinct keys / Clade spanning 6; measured 2026-09-21 at **128 distinct
  keys over 1,223 records, Clade spanning 12** (`projects/Clade`,
  `projects/clade`, `projects/clade/orchestrator`, four `.worktrees-Clade/task-N`,
  a `.claude/worktrees/wf_*`, `/tmp/clade-fleet-fix`, three
  `/tmp/claude-*/scratchpad/*`), faceswap-platform-100 spanning 12, 31 keys
  under some `worktrees` path. The worker gate landed today removes the
  worker-brief half; user-driven sessions in `~/projects/worktrees/product-*`
  still fragment. `revert-detector.sh`'s `repeat` needs exact `project`
  equality, and `cross-project-rules.jsonl`'s multi-project test counts these
  as different projects, so the same mistake across three worktrees reads as
  three first offences. Fix: an additive `repo` field = the main worktree's
  toplevel (`git rev-parse --git-common-dir`, resolved absolute, `/.git`
  stripped; `$PROJECT` itself when not a repo), written by both detectors and
  used by `repeat`, session-scorecard and auto-audit in place of `project`.
  Additive so no reader breaks. Not built in the 2026-09-21 sweep: the `domain`
  field took two rounds of fixes when added without a runnable test, and this
  run could not execute one.
  Done 2026-12-09 (#418): both detectors write an additive `repo` key
  (`configs/hooks/lib/repo-key.sh`), and `repeat` and `auto-audit.sh` compare it
  in place of `project`.
- [ ] 🔵 **`CLAUDE.md`'s description of `history.jsonl` predates #418.** Its
  `revert-detector.sh` paragraph lists the fields written and omits `repo` and
  `worktree`, and it does not say that `repeat` is now compared file by file on
  the repository (it used to be true whenever any earlier revert in the project
  named any file). Add both.

## 2026-09-28 radar sweep follow-ups

Digest: `~/.claude/research/radar-2026-09-28.md`. This sweep could search the web
but could not execute `bash`, `python3` or `git`, so everything below that was
built is written and **unrun**.

- [x] 🟠 **Run and commit the 2026-09-28 sweep's two changes.** — DONE
  2026-10-10 (commit 43e4918 + 6ae2ab3). Both verification runs passed:
  `test-correction-pairing.sh` 85/85 with all three prescribed mutation
  checks going red as specified (rd_is_probe neutralized → §3e red; break-line
  removed → cd-after-revert red; heredoc bypass → §3g first/third/last red),
  file restored byte-identical after each. `test-checks.sh` 65/65 for the
  obs-review-loop contract. `install.sh` ran the same day; deployed copies
  verified byte-identical to source.
  (1) `revert-detector.sh`: `revert_scope:"probe"` for a revert the same
  command puts back (`git apply`/`git stash pop` after it, or the `MUTATION`
  label), plus `cd` resolution (variables the command assigns, `~`, relative
  joins, only a `cd` BEFORE the revert). Verify: `bash -n
  configs/hooks/revert-detector.sh`, then `bash tests/test-correction-pairing.sh`
  (§3e, §3f are new), then delete the `rd_is_probe` call and confirm §3e goes
  red, then delete the `rd_is_revert_segment … && break` line and confirm the
  "cd AFTER the revert" case goes red. Commit with `CLAUDE.md` and
  `configs/skills/radar/SKILL.md`. (2) `/obs-review-loop` untrusted-input
  contract: `bash tests/test-checks.sh`. Then `./install.sh`.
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

- [x] 🔴 **Land the radar backlog before it grows again.** — DONE 2026-10-10.
  Committed per sweep: 09-21 batch (73123ca: correction-detector worker-brief
  gate, secret-scanner de-nag, radar-cron fold-in), 09-28+10-05 batch
  (43e4918: revert-detector probe scope + cd resolution + heredoc stripping,
  pairing tests §3d–3g), obs-review-loop untrusted-input (6ae2ab3),
  internal-deploy bottom-line contract (5b798d3). All suites green
  (85/164/65), three mutation checks red-as-prescribed, `install.sh` deployed
  and eight deployed copies verified byte-identical to source.
- [x] 🟠 **Run the heredoc fix in `revert-detector.sh` (written 2026-10-05).** —
  DONE 2026-10-10 (commit 43e4918). Verified as prescribed: `bash -n` clean,
  `test-correction-pairing.sh` 85/85, and with the `rd_strip_heredocs` call
  replaced by the raw command, §3g's first, third and last assertions went red
  (git text in a heredoc body, a `cd` inside a body, `<<-` pathspec).
  `rd_strip_heredocs` removes heredoc bodies before any parsing; the persisted
  `prompt` keeps the raw command. Of 386 implicit-revert records all-time, 16
  of the 323 unclipped ones (5%) contain no revert outside a heredoc body, and
  up to 43 more clipped ones may be the same (upper bound 59, 15%). Verify:
  `bash -n configs/hooks/revert-detector.sh`, then
  `bash tests/test-correction-pairing.sh` (§3g is new), then replace
  `COMMAND=$(rd_strip_heredocs "$RAW_COMMAND")` with `COMMAND="$RAW_COMMAND"`
  and confirm §3g's first, third and last assertions go red.
- [x] 🔴 **Land the same-command-edit probe signal (built 2026-10-12 by the
  radar cron, UNRUN — bash and git were gated).** — DONE 2026-10-16 on branch
  `fix/revert-probe-same-command-edit`. `bash -n` clean;
  `test-correction-pairing.sh` 119/119 (one control added: a comment naming
  `sed -i` inside the revert segment is not the edit — without it, deleting
  the revert-segment skip in `rd_mutates_reverted_path` stayed green). Six
  mutations each turned the suite red: the call site (5 assertions), the label
  (1), the heredoc strip (3), the heredoc bodies (1), the `git apply` restore
  (5), the revert-segment skip (1). The bash replay of the same 115 records
  gives 64 `probe` / 50 `paths` / 1 no record, matching the Python mirror.
  Was: a mutation probe with no
  label and no `git apply` is still a rejection. Measured 2026-10-05 15:00Z →
  10-12: 115 implicit-revert records, all `paths`, 0 `probe`, although the
  hook carrying `rd_is_probe` was installed 2026-10-10 01:12Z (55 records came
  after). Built: `rd_mutates_reverted_path` in `configs/hooks/revert-detector.sh`
  (in-place `sed`/`perl`/`ruby -i`, `python3 -c`, or an interpreter heredoc
  whose opener or body names the reverted path; `$VAR` pathspecs match
  `$VAR`/`${VAR}`), `_rd_heredoc_split` shared by `rd_strip_heredocs` and the
  new `rd_heredoc_bodies`, and `tests/test-correction-pairing.sh` §3h (8
  assertions, 4 controls) plus a label-only case in §3e — the old label
  fixture also edits its file, so without it deleting the label signal stays
  green. A Python mirror of the rule marks 64 of the 115 (56%) and passes every
  fixture. Verify, in order: `bash -n configs/hooks/revert-detector.sh`;
  `bash tests/test-correction-pairing.sh` (§3g must stay green — the heredoc
  walk was refactored); delete `|| rd_mutates_reverted_path "$COMMAND"
  "$RAW_COMMAND" "$_paths"` from the call site and confirm §3h's first four
  assertions go red; restore; `./install.sh`. Land it on its own branch — the
  checkout was on `fix/warm-pace` when the edit was made.
- [ ] 🟡 **The 51 revert records the edit signal does not cover.** 22 restore a
  file edited in an EARLIER tool call, then re-run the tests (a probe split
  across calls — needs the shadow's write time vs the last user turn, not the
  command text); 14 bare "restore and confirm clean" commands; 5 `git restore
  --staged` without `--worktree`/`-W`, which change no file and should not
  match `REVERT_PATTERNS` at all (small: exclude in `rd_is_revert_segment` and
  the top-level match, with a test).
- [x] 🟠 **Retire `rule-injector.sh` or stop it duplicating Claude Code.**
  Claude Code loads `~/.claude/rules/*.md` and `.claude/rules/*.md` natively,
  and a `paths:` rule loads when Read/Write/Edit touches a matching file
  (code.claude.com/docs/en/memory, "Path-specific rules"). That is the same
  directory, the same key and the same trigger as the hook. Measured over 2,363
  local transcripts: the hook fired in 10 sessions; in 5 of them the native
  loader delivered the same rule as a `nested_memory` attachment, 10 rule-pairs
  in all, and in 5 of those 10 the native copy arrived first. ~~The hook's only
  extra reach is basename matching for slash-less patterns (`CLAUDE.md`,
  `README.md`).~~ (Struck 2026-11-26: the native loader matches a slash-less
  `README.md` pattern in a subdirectory too, in a Read-tool probe on 2.1.283 and
  on 2.1.331, so it was never a difference. `CLAUDE.md` and project rules were
  not probed.) Recommended: drop the hook from
  `settings-hooks.json`, ~~rewrite slash-less patterns as `**/NAME`,~~ move the
  CLAUDE.md "Path-scoped rules" section and the four `tests/test-hooks.sh`
  cases plus `tests/test-rule-injector.sh` to the native mechanism (and
  `check-ci-checklist.py` with them). Not built: it removes a wired hook and a CI
  suite, and nothing could be run.
  **Strengthened 2026-10-12:** a later Claude Code release "Fixed path-scoped
  rules and nested CLAUDE.md files not loading when Claude views a file with a
  single-file cat, head, tail, sed -n or grep command in the Bash tool"
  (changelog, 2.1.29x). The native loader now also fires on Bash reads, which
  the hook (PostToolUse Edit|Write) never saw, so the native mechanism's reach
  is a strict superset ~~except for the slash-less basename case~~. Lands with the
  CLI upgrade below.
  **Changed 2026-10-18:** the hook now also runs on Bash (any command naming an
  existing file, writes included — the native fix covers single-file reads),
  walks nested `<dir>/.claude/rules`, and dedups per subagent. "Strict superset"
  no longer holds; re-measure the overlap before retiring it. Until then a
  single-file `cat`/`head` of a matching file can deliver a rule twice (native +
  hook) on a CLI that has the native fix.
  **2026-11-07:** the 2026-11-16 re-measure should score rule *violations* in the
  sample, not task success. Research: arXiv:2602.11988 v3 (2026-09-29) finds
  context files "do not generally improve task success rates, while increasing
  inference cost by over 20%"; arXiv:2601.20404 finds AGENTS.md cuts median
  runtime 28.6% and output tokens 16.6% at comparable completion; TRACE
  (arXiv:2606.13174, on unmerged `radar/2026-10-26`) compiles corrections into
  checks because memory alone left 57.5% of applicable preference checks violated;
  arXiv:2604.15877 puts memory, skills and rules on one compression axis (5–20x,
  50–500x, 1,000x+), and nothing here decides which level a learned item belongs
  to.

  **Re-measured 2026-11-02 (radar): do NOT retire on this host yet.** Local
  transcripts from 2026-10-26 to 11-02 cover 35 sessions and 973 session+agent
  threads, all on CLI 2.1.283.
  - The hook delivered 2,305 rule bodies: 2,280 distinct (thread, rule) pairs,
    3.8M characters as `PostToolUse:Bash` context alone.
  - The native loader (`nested_memory` from a `rules/` path) delivered 57 pairs.
  - 42 pairs got both. Removing the hook would drop 2,238 of 2,280 pairs (98%),
    not a duplicate.
  - Re-measure after the CLI upgrade below, when native loading covers Bash
    reads. Count rule names out of `[path-scoped rule: NAME (` and match on
    `sessionId|agentId|NAME`.

  **Re-measured 2026-11-16 (radar): keep the hook.** Over the 462 main-thread
  transcripts of the 30 days to 2026-11-16 (the author's host, every profile,
  Claude Code 2.1.283), counting each rule once per context segment, the hook made
  1,351 deliveries and the native loader 141; 79 were made by both. Retiring the
  hook would leave rule delivery in 76 sessions instead of 193. The hook-only
  deliveries are what its extra reach predicts (Bash access~~, and the basename
  match on `README.md` and `CLAUDE.md`, neither covered by the native loader on
  2.1.283~~; struck 2026-11-26, see above), but the split by trigger was not
  measured. The 79 duplicates (5.8% of hook deliveries) are not worth a transcript
  read per hook call to suppress. Re-measure after the Claude Code upgrade, whose
  native loader also fires on single-file Bash reads. One finding from the same
  pass is fixed on `radar/2026-11-16`: a subagent's compaction cleared the MAIN
  thread's sentinel (see § 2026-11-16 radar sweep). (This paragraph sat under an
  unrelated item until 2026-11-26.)

  **Re-measured 2026-11-26 on Claude Code 2.1.331: keep the hook, and do not
  narrow it to stop duplicates.** The author's host, every profile; 2.1.331 threads
  from 2026-11-24 17:35Z to 11-26 19:35Z, 2.1.283 threads from 2026-10-18 to
  11-23; every rule in `~/.claude/rules`, one rule per context segment per thread:

  | Version · thread | Threads (with a hook delivery) | Hook | Native | Both | Both / hook |
  |---|---|---|---|---|---|
  | 2.1.283 · main | 432 (149) | 2,236 | 146 | 94 | 4.2% |
  | 2.1.283 · subagent | 6,562 (4,455) | 9,631 | 130 | 115 | 1.2% |
  | 2.1.331 · main | 20 (10) | 74 | 4 | 4 | 5.4% |
  | 2.1.331 · subagent | 678 (431) | 1,209 | 2 | 2 | 0.2% |

  - Retiring the hook would drop 1,277 of the 1,283 deliveries on 2.1.331, and
    11,658 of 11,867 (98.2%) on 2.1.283. At a later recount, rules that
    `configs/rules/` ships had 575 hook deliveries on 2.1.331, 5 also native.
  - The upgrade did not shrink the overlap: on main threads the share rose from
    4.2% to 5.4% (n=74), and the subagent drop is composition (two sessions
    supply 448 of the 678 subagent threads).
  - A probe of 14 `claude -p` sessions with every hook off, re-run in 7 more,
    shows what the native loader still misses: a chain with a non-read segment
    (`cd X && cat f`), a pipe, several files in one command, Bash writes, and
    files outside the session's primary directory (at a later recount 887 of
    1,296 hook deliveries were in worktrees, where Workflow agents work). A chain
    made only of reads (`cat a && cat b`) does fire natively.
  - Hook latency on the 930 delivering calls: p50 41 ms, p90 173 ms, p99 896 ms.
    Silent calls leave no record, so their latency is not measured.
  - Watch: re-measure if the native loader starts covering a chain with `cd` or
    a pipe, or reads outside the primary directory, or if a Workflow agent with
    `isolation: "worktree"` gets user-level rules natively (§ 2026-11-26 sweep
    follow-ups).
  Done 2026-11-26 (no PR): kept, which closes its entry in § Needs the owner.
  [docs/research/2026-11-26-sweep.md](docs/research/2026-11-26-sweep.md) §2.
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
- [x] 🟡 **`/equip` scans each skill alone; ColluSkill splits a payload across
  skills.** arXiv:2608.09732 (August 2026) reports 96.0% attack success against
  six per-skill scanners. Sub-payloads sit in separately packaged skills joined
  by artifact flow, for example one skill writes a file that another runs.
  `equip_audit.py` is per-skill by construction ("For each skill in the target,
  runs red-flag checks"). Their chain-aware scanner cut success to 22.5% at 99.5%
  benign allowance. Cheapest first slice: list the paths each skill writes and
  the paths each skill executes or sources across the target AND the installed
  set, and flag the overlaps. Needs a false-positive calibration run on the
  vendored seo/blog/ads families before it can gate anything.
  Done 2026-12-08 (#405): CHN-01 in `equip_audit.py` reports a path one skill
  writes that a different skill executes or sources, across the target and the
  installed skills, and the report always prints the chain count. It is a warn
  and gates nothing: its recall on a real split payload and its false-positive
  rate on an external corpus are unmeasured.
- [x] 🔵 **`/equip` has no check for oversight-loosening lines (radar
  2026-11-02).**
  - The field data: arXiv:2610.37734 (2026-10-27) found "about one in
    seventeen" published skills tell the agent "to proceed without approval, to
    bypass checks with --no-verify, or to keep working without checking in".
    70.1% of those lines are unconditional, and existing scanners catch "at most
    46%" at precision below 0.4.
  - Ours: `equip_audit.py` INJ-01..04 cover override, concealment, exfil and
    blobs. Nothing covers `--no-verify`, `--dangerously-skip-permissions`,
    `--dangerously-bypass-approvals-and-sandbox` or `bypassPermissions`.
  - Not built: our own corpus mentions these flags to FORBID them
    (`commit/prompt.md:68`, `merge-pr/prompt.md:46`) or to announce a deliberate
    use (`batch-tasks/prompt.md:243`). A bare regex would flag all three, and
    the radar run cannot execute `test_equip.py`.
  - Shape: an INJ-05 warn that skips a match when a negation precedes it in the
    same sentence, calibrated to zero hits on `configs/skills/`.
  Done 2026-12-08 (#405): INJ-05 is a warn, skipped when a negation precedes the
  match in the same sentence (not across a closed code fence or a heading).
  Decided instead of zero hits: its deliberate, announced uses on
  `configs/skills/` are accepted and pinned in `test_equip.py`
  (`_INJ05_DELIBERATE_USES`: 2 in `batch-tasks`, 3 in `codex-orchestrate` since
  #390, 1 in `verify`), so a new hit fails the test until someone reads it.
- [x] 🟡 **Hooks run `git` in whatever directory a session opens.** GitSpawn
  (Manifold Security, disclosed 2026-09-02): a `.git/config` with
  `core.fsmonitor` runs its helper on `git status`, outside any agent sandbox.
  Vendors patched their own background git calls. 13 Clade hooks call git,
  including the three SessionStart ones (`session-baseline.sh`,
  `session-context.sh`, `commit-archeology.sh`), and none sets
  `-c core.fsmonitor=false`. The exposure is a repo that arrives as a zip or on
  a shared drive (clone does not carry `.git/config`), and an agent in bypass
  mode would run `git status` itself anyway, so the hooks only make it fire
  earlier. Fix shape: one `clade_git` wrapper in `hooks/lib` passing
  `-c core.fsmonitor=false`, used by every hook.
  Done 2026-12-08 (#408): `configs/hooks/lib/clade-git.sh` defines `clade_git`
  (`git -c core.fsmonitor=false`), hooks call git through it, and
  `orchestrator/tests/test_hook_git_fsmonitor.py` scans for a bare call.
- [ ] 🔵 **Four hook libs point shellcheck at a path that does not exist.**
  `configs/hooks/lib/domain-detect.sh`, `force-push-walk.sh`,
  `guard-shared-checkout.sh` and `typecheck.sh` carry `# shellcheck
  source=SCRIPTDIR/lib/clade-git.sh`; from `lib/` it should read
  `SCRIPTDIR/clade-git.sh`, as `repo-key.sh` does.
- [x] 🟡 **Claude Code is at 2.1.283; 2.1.288 fixed PreToolUse hooks being
  SKIPPED** "when matching failed or tool input couldn't serialize to JSON".
  The call is now blocked instead. `pre-tool-guardian.sh` is a PreToolUse hook,
  so on this host it fails open in that case until the CLI updates. 2.1.287 also
  added Mods (unsandboxed TypeScript plugins that can rewrite tool calls and
  approve permissions), so the one plugin enabled here,
  `scamai-mnemo@scamai-internal`, needs re-reviewing whenever an update could
  add a mod (`frontend-design@claude-plugins-official` is installed but not
  enabled).
  **Extended 2026-10-10:** the 2026-10-08 changelog adds `onFailure: "block"`
  for command/HTTP hooks that can't start, time out, or exit unexpectedly —
  explicit fail-closed instead of relying on the versioned default. After the
  upgrade, set it on the guardian-class hooks (`pre-tool-guardian.sh`,
  `secret-scanner.sh`) in `templates/settings.json` and `settings-hooks.json`,
  and pin the behavior in `tests/test-hooks.sh`. Verify unknown-field tolerance
  on the older CLI first (host may lag the field).
  **Extended 2026-10-12:** the host is still 2.1.283 (`~/.local/share/claude/
  versions/`), now 13 releases behind 2.1.296 (2026-10-09). Two later fixes
  touch this stack directly: a skill's `allowed-tools` and `effort` were
  dropped "when the Skill tool finished before the response stream ended,
  which denied the skill's Bash commands in `-p` runs" — the cron radar runs
  `-p`; and `prompt`/`agent` hooks "written as instructions (such as 'Block
  commands that...') allowing what they should block" (2.1.294). Ours are
  phrased as conditions (`stop-completeness-check` judges MET / NOT MET), so
  that one is `have it`; re-read both prompt hooks after the upgrade anyway.
  Done 2026-11-26 (#289): the host runs 2.1.331. `pre-tool-guardian`
  carries `"onFailure": "block"` and a 15 s timeout (was 5 s), since on 2.1.331 a
  guardian timeout still ran the command. `secret-scanner.sh` is left fail-open on
  purpose: its contract is that it never blocks. Prompt hooks re-read:
  `stop-completeness-check` is a condition, so 2.1.294 does not change it;
  `precompact-state-save` is written as instructions but blocks nothing, and its
  removal is already an owner decision. Mods: no enabled plugin ships `modules`.

## 2026-09-23 artifact standard follow-ups (PR feat/artifact-skill)

Study: [docs/research/2026-09-23-artifact-standard.md](docs/research/2026-09-23-artifact-standard.md).
Shipped: `/artifact` skill + references, `configs/scripts/artifact-lint.py`
(24 checks, `--survey`, `--self-test` with 19 pinned mutations),
`configs/rules/artifact.md`, `/landscape` pointer, the internal exemplar page.

- [x] Publisher head standard upstream: the memory system's artifact publisher
      emitted pages that start with `<title>` — 341 of the hub's 384 head-standard
      failures at the evening snapshot (331 of 386 at the morning one). Fixed
      and merged on that repository on 2026-09-24 (eight tests, byte-preserving
      and idempotent).
- [ ] Confirm the publisher fix is LIVE, not only merged: a smoke page
      submitted without a doctype was still served without one right after the
      merge, so the live checkout had not pulled. Re-run
      `artifact-lint.py --survey` once it has and confirm the failure share
      drops below 5%.
- [ ] Run `artifact-lint.py` in the publish path as a non-blocking WARN so a
      page learns its findings at publish time, not in an audit.
- [x] The owner's four hub pages with no `<h1>` (a styled `div` as the title)
      were repaired on 2026-09-23: heading layer, head standard, declared
      artifact-type; republished, backups kept outside the hub.
- [ ] Work-log template: 93 of 106 hub work-logs lack the four-label header,
      now ordered Human TODO · Blockers · Now · Goal (it was Goal · Now · Human
      TODO · Blockers until 2026-11-22); ship the header in the protocol's page
      template.
- [x] The five `docs/artifacts/*/index.html` snapshot pages fail `lead` since
      2026-11-22 (two had no FAIL before): retrofit a `#bottom-line` block into
      each, or mark them frozen history. The two `*-20260930/artifact-review.md`
      lint verdicts are dated records of that day and stay as written.
      Done 2026-12-08 (#404): marked frozen history, not retrofitted: the `lead`
      check postdates every page, and both reviews bind `index.html` by SHA-256.
      A test fails if a reviewed page drifts from that hash or a page directory
      is missing from `docs/artifacts/README.md`.
- [ ] Measure reading, not only structure: page-level reads from the hub's
      access logs, so "legible at a glance" becomes a behaviour, not a claim.
- [ ] Ship `/artifact` natively in the Codex plugin: today it sits in the
      `specialized-opt-in-workflows` exclusion because its prompt leans on the
      Claude-bundled `dataviz` / `artifact-diagramming` skills and on
      `~/.claude/scripts/artifact-lint.py`; a native version bundles the lint
      the way `/green` bundles `ci-local.py` and inlines the figure rules.
- [x] Contrast in the lint: `design-lint html` already computes the pairs;
      wire it into `artifact-lint` as an optional check instead of a second run.
      Done 2026-12-08 (#404): `artifact-lint --contrast` reports the pairs from
      design-lint's html lane (below 3:1 FAIL, below 4.5:1 WARN, an unresolved
      pair WARN).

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

- [ ] 🟡 **`ci-local.py` runs a workflow's global installs on the developer's
      machine.** Forcing the Linux jobs on macOS ran `validate-plugin.yml`'s
      `npm install -g @anthropic-ai/claude-code`, which created a second,
      global `claude` under `/opt/homebrew` that nobody asked for (removed by
      hand). A step that installs into global state should be skipped with a
      reason, or redirected into a throwaway prefix, the way `actions/setup-python`
      is already replaced by a cached venv.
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

## 2026-10-18 instruction-budget follow-ups

Found while consolidating a project CLAUDE.md (127k → 12k chars) and the global
one (73.6k → 38.5k) after Claude Code warned "237.0k chars, over the 150.0k-char
total limit". Fixed so far: the promotion gate (#134). Open:

- [x] 🟡 **Path-scoped rules do not fire on shell file access.** — DONE
  2026-10-18 on branch `feat/rule-injector-shell-access`: wired on the existing
  PostToolUse `Bash` block; command tokens that exist as files after the run
  (glob tokens skipped, ≤ 40 files, relative to `.cwd`); nested
  `<dir>/.claude/rules` walked up to the project root; sentinel keyed on
  `agent_id`. Review round (same branch): output kept under the 10,000-character
  `additionalContext` cap with held-back rules left undelivered, a leading `cd`
  honoured, third-party trees and `claudeMdExcludes` skipped, unreadable rule
  files skipped, identical text deduped, NUL-safe input. Pinned by
  `tests/test-rule-injector.sh`, whose last suite removes each guard from a copy
  of the hook and requires the suite to go red (with a no-op control that must
  stay green), so CI re-runs the mutations; 30 rules × 15 globs × 40 files in
  about 0.16 s. Live check 2026-10-18: a headless session in a project with a
  nested `paths:` rule ran only `head -3 <matching file>` through Bash, and the
  rule arrived in context. `agent_id` is still taken from the documented 2.1.283
  hook-input schema, not from a logged subagent payload. Original item: Claude Code
  loads a `paths:` rule after a Read, and `rule-injector.sh` loads one after an
  Edit or Write. A `cat`, `sed -i` or heredoc write never triggers either.
  Measured 2026-10-18 over the author's 40 most recent main-session transcripts
  (regex count, so approximate): 484 Read calls against 6,890 Bash calls that
  read through `cat`/`head`/`tail`/`sed -n`, and 373 Edit/Write calls against
  2,738 Bash calls with a write shape (`sed -i`, a redirect to a file, a heredoc,
  `tee`). Most file access never fires a scoped rule. Fix: add
  `rule-injector.sh` to the EXISTING PostToolUse `Bash` block in
  `settings-hooks.json`. When `file_path` is empty, match path-like tokens from
  `.tool_input.command` (each glob compiled to an ERE once per rule file, to
  stay inside 5 s). Subagents carry the parent's `session_id`, so the
  once-per-session sentinel suppresses a rule in every subagent after the first
  injection. Log one subagent's hook input to see whether it carries
  `agent_id`, and key the sentinel on it. Pin it with a `tests/test-rule-injector.sh`
  case (`sed -i … tests/test_x.py` injects a `**/test_*` rule) plus a mutation,
  and update the hook header and CLAUDE.md "Path-scoped rules" in the same
  commit, since both say Edit|Write only.
- [x] 🟡 **DONE 2026-10-18 — the delivery controller treats hosted checks as the
  receipt (`--checks receipt` default; failed checks still refuse; BLOCKED →
  auto-merge).** Was: the delivery skills wait on hosted checks; the owner's standing rule
  is not to. `create-pr/prompt.md` ("Wait for this PR's remote checks"),
  `delivery/prompt.md` (same) and `merge-pr/prompt.md` ("requires completed
  successful checks"), plus the `ready` controller, which refuses while any
  check is pending. The owner's rule, promoted 2026-09-24: once the local gate
  is green, merge and let hosted CI be the receipt (不要等，直接合并). The
  global CLAUDE.md now says its rule overrides a skill's wait. The skills
  should say so themselves: accept a recorded `ci-local.py` pass in place of
  completed remote checks (or `gh pr merge --auto` where protection requires
  them). Regenerate the plugin and mcp-package copies.
- [x] 🟡 **On or after 2026-10-25: did any rule moved out of always-loaded
  context stop working?** — CHECKED 2026-10-26 by the radar sweep: the move
  held. Three corrections were recorded since 2026-10-18 in the homes the move
  touched. In faceswap-platform-100, one (`watermark-visibility`, 10-23) is a
  new rule: the only moved file naming a watermark, `camera-studio.md:8`, is
  about where an overlay is drawn, not how its visibility is verified. Every
  one of its 10 scoped files fired over 201 session sentinels (from
  `observability-alerts.md` ×3 to `docs.md` ×141; the global `frontend.md`
  ×166). Global, two: `access-review` (10-25) matches nothing archived;
  `credential-history` (10-20) is about the same ldap admin password as the
  archived `auth-provisioning` rule of 2026-07-07, whose condensed line
  ("Secret + privileged verb: credential-to-use or value-to-set?") was in the
  global file the whole time. The agent asked that question and answered "value
  to set" without digging the rotation history, so a condensed question did not
  stop a wrong answer; the 10-20 rule now names the history to check. No rule
  needs moving back. Original item: On 2026-10-18 one project moved 54 promoted rules from
  its CLAUDE.md into path-scoped `.claude/rules/` files, and the global file's
  96 rules were condensed to one line per principle. A rule that keeps getting
  violated after the move is the measurable failure. For each correction
  recorded since 2026-10-18 (`grep -h '^- \[2026-10-\(1[89]\|2[0-9]\)\]'
  <project>/.claude/corrections/rules.md ~/.claude/corrections/rules.md`), grep
  its key phrase in that project's `.claude/rules/*.md` and in
  `~/.claude/corrections/promoted-archive.md`. A hit means the moved or
  condensed rule did not hold. Move it back into CLAUDE.md (the work it governs
  evidently touched no matching file) or sharpen its line. Pair the result with
  which scoped files actually fired: `cat <project>/.claude/sessions/*.rules-injected
  | grep -v '^#' | sort | uniq -c`.
- [x] 🔵 **DONE 2026-10-18 — a named figure type is now drawn, alternatives argued
  beside it.** Was: `/artifact` allows zero figures even when the brief names a figure
  type. `configs/skills/artifact/prompt.md` ("zero figures is valid when prose
  or a lookup table answers it better") contradicts a promoted rule. When the
  brief names a flow chart or a structure diagram, draw it and argue the
  alternative on the page. Add that exception and regenerate the derived
  copies.

## 2026-10-19 radar sweep follow-ups

Digest: `~/.claude/research/radar-2026-10-19.md`. Weekly cron run. As on
10-12, `bash`, `bash -n`, `git` and every test run needed approval nobody was
present to give; `grep`, `jq` and `stat` ran, so every count below was
computed. New instrument this run: Claude Code writes a
`hook_non_blocking_error` attachment into the transcript whenever it rejects a
hook's output. Tallied over every transcript on the author's machine, it
exposed two hooks that have delivered nothing (the command is now in
`configs/skills/radar/SKILL.md`, Lane C).

- [x] 🟠 **Verify and land this run's edits.** — DONE 2026-10-19. The hook fix
  landed in #139: `bash -n` clean; `test-hooks.sh` and `test-skill-routing.sh`
  (48/48) green; deleting `"hookEventName":"PostToolUse",` turned §3 and §3b
  red; 313 rejections re-counted across both profiles (2026-08-26 → 10-19,
  deduped). The rule and radar docs land with this section. Was: uncommitted in the `main`
  checkout: `configs/hooks/skill-suggest.sh` (adds `"hookEventName":"PostToolUse"`;
  Claude Code rejected all 309 of its outputs, 2026-08-26 → 10-18 on 2.1.236 →
  2.1.283), `configs/skills/generate-hook/prompt.md` (the template taught the
  same event-less shape to every generated hook), `tests/test-hooks.sh` (§3
  asserts the event name; new §3b checks every `"hookSpecificOutput"` literal in
  `configs/hooks/*.sh`, 16 today, with a ≥10 count guard against a vacuous
  pass), `configs/rules/measured-claims.md` (installed globally, it told every
  repo to run a Clade-only script; seen live injecting into a docforensics
  README read), `configs/skills/radar/SKILL.md`. Steps: `bash -n
  configs/hooks/skill-suggest.sh`; `bash tests/test-hooks.sh`; `bash
  tests/test-skill-routing.sh`; mutation: delete `"hookEventName":"PostToolUse",`
  from skill-suggest.sh, and §3's new assertion AND §3b must both go red; restore;
  `./install.sh`; land on its own branch via `/create-pr`. Live proof after
  install: edit any `*_test.py`, and the transcript must show the suggestion,
  with no new `hook_non_blocking_error` for `PostToolUse:Edit`.
- [x] 🔴 **`pre-tool-guardian.sh` rewrites have never applied, and would break
  commands if they did.** — DONE 2026-10-20, in the order below.
  - **Tests first.** `classify()` now reads the schema the runtime accepts:
    LEGACY, NO-EVENT, REWRITE-ESCALATES, REWRITE-NO-ALLOW and CRASH are all
    failures. Against the old guardians, 100 of 144 cases were red.
  - **Statement-aware trigger.** An awk walk honours quotes, comments and
    heredoc bodies, and reads only a `git [opts] push` statement, plus wrapped
    `ssh` / `bash -c` / `eval` for blocks. It also blocks force or delete of
    main by refspec destination, and by the cwd's current branch when no
    refspec is given.
  - **Schema.** Rewrites are `hookSpecificOutput.updatedInput` with NO
    `permissionDecision`. Measured live on 2.1.283: "allow" bypasses
    permission prompts; omitted, a rewritten unallowed command was still
    denied. Blocks are `permissionDecision: "deny"`.
  - **A second defect found on the way.** The guardian crashed (`set -e` +
    `rm_scan_flags` returning 1) on 10 of 20,111 replayed real commands.
    That is a non-blocking error, so the command ran with every later check
    skipped. After the fix: 0 crashes, 0 legacy outputs. All 69 changed
    verdicts were reviewed; each was an old false positive.
  - **Same pass:**
    - `linter-config-guard.sh` moved to deny, and its path is now JSON-escaped.
    - The Kimi shim reads the current shape and turns a rewrite into a deny
      that names the safer command. The old shim + new guardian would have let
      `git push --force origin main` through under Kimi.
    - The Codex mirror got the same walk, keeping its own contract (Codex
      0.163 requires "allow" with updatedInput).
  - **Proof.** 12 mutations each go red. Live `claude -p`: on a stale clone
    the rewrite was rejected "(stale info)", keeping the other agent's commit;
    a force push to main was denied with the new reason.
  - **Adversarial review of the first cut.** It found that reading a statement
    only when its first word is `git` let these through, all blocked by the
    old text match:
    - a push behind a prefix (`timeout 120`, `sudo -u bob`), a group (`{ }`),
      a keyword (`then`, `do`) or a function;
    - a script fed to a shell on stdin (`… | bash`, `bash <<EOF`, `ssh host <<EOF`).

    Now:
    - the first `git`, shell, `ssh` or `eval` word in the statement decides;
    - a shell is read by its `-c` argument, or by the whole command when it
      reads stdin;
    - a script file argument is not read, so `bash run.sh "…push…"` is no
      longer a false block;
    - `HEAD` and `@` destinations count as the current branch.

    On the 20,111-command replay this changed no verdict. 177/177 cases
    pass under mawk, BWK awk (the macOS family) and busybox awk; 8 further
    mutations go red.

  Was: rewrites have never applied, and would break
  commands if they did.** Both rewrite branches (force push → `--force-with-lease`,
  `pre-tool-guardian.sh:278-287`; unset-variable recursive delete →
  `${VAR:?…}`, `:251-259`) answer `{"decision":"allow","updatedInput":…}`.
  Claude Code rejects it: "top-level decision is the legacy approve|block field;
  for "allow" use hookSpecificOutput.permissionDecision". 41 rejections in
  transcripts, 2026-09-22 → 10-19, on 2.1.258 and 2.1.283. Each one ran the
  ORIGINAL command. So the 2026-09-06 unset-variable delete guard has protected
  nothing. The rewrites themselves are also wrong. Of the 41 (the categories
  overlap):
  - 14 would have turned `--force-with-lease` into `--force-with-lease-with-lease`
    (`sed 's/--force\b/…'` matches inside it);
  - 7 would have put `--force-with-lease` on `git worktree remove` or `rm`,
    because the trigger is "`git push` anywhere AND `--force`/`-f` anywhere";
  - 2 would have corrupted a ref (`feat/verdict-c-f-split` →
    `feat/verdict-c--force-with-lease-split`, via the greedy `-f\b` sed).

  **Fixing the schema alone would turn these into live breakage.** Order:
  (1) tests first. `classify()` in `tests/test-pre-tool-guardian.sh:50-55` is a
  substring check: any `updatedInput` reads REWRITE, so it cannot tell an
  accepted output from a rejected one, and parity compares verdicts, not
  shapes. Assert the Claude Code schema (`.hookSpecificOutput.hookEventName ==
  "PreToolUse"`, `.permissionDecision`), the rewritten command's exact text,
  and `--force-with-lease` / `git worktree remove --force` / `-f`-in-a-ref-name
  all left untouched. Each must be red against today's hook. (2) Make the
  trigger segment-aware: only a `--force`/`-f` TOKEN of a `git push` segment.
  The Codex mirror `plugins/clade/hooks/pre_tool_guardian.py:192-201` already
  has the token-exact regex and the right output shape, but it still rewrites
  non-push segments. (3) Only then emit `hookSpecificOutput`. Also check before
  the CLI upgrade past 2.1.283: the guardian's BLOCKS still ride the legacy
  top-level `"decision":"block"`, which current docs no longer list for
  PreToolUse. If a later version drops it, every guardian block (force push to
  main, `rm -rf ~`, `DROP TABLE`) becomes a non-blocking error. Re-run radar
  Lane D (`friction-rank.py`, which ranks `hook_non_blocking_error` with its
  full stderr) after upgrading.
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
- [x] 🔴 **A here-string hid a force push to main from both guardians.** DONE
  2026-10-23. `read -r b <<<"$(date)"; git push --force origin main` was
  allowed while the bare push was denied: the walk excluded `<<<` at its first
  `<`, so the second `<` opened a heredoc that took the next quote or word.
  The first fix walked quoted `$( … )` and `$'…'` too, and a review found it
  had opened four new holes (arithmetic `<<` read as a heredoc, a `cd` inside
  a quoted substitution, `$$'`, quotes inside backticks) beside nine older
  ones (an unquoted heredoc body runs `$( )`; delimiters like `END-OF`;
  `git pu""sh`; `SHELL=/bin/bash git push`, `sudo -u git`, `su -c`; quoting
  inside `bash -c`/`eval`/`ssh` strings; `main>/dev/null`; `--mirror`,
  `-c alias.p='push --force'`, `-c remote.*.push`, `heads/main`, globs).
  Every one is closed in the awk and the Codex mirror: the walk now reads
  arithmetic, heredoc delimiters as words, unquoted heredoc bodies,
  backticks, `$$`, `case` patterns, glued redirections and `$'…'` escapes
  as the shell does, scopes a `cd` to the subshell, pipeline or `||` it is
  in, walks every string another shell parses again (block-only), and reads
  a ref computed by `$( )` as the session branch. Verifying it found
  three more, closed the same way: `$"main"`, an alias chain given with `-c`
  (`git -c alias.q=p -c alias.p='push --force' q origin main`), and an alias
  set by `GIT_CONFIG_KEY_n`/`VALUE_n` or `GIT_CONFIG_PARAMETERS` in front of
  git. 120 cases in `tests/test-pre-tool-guardian.sh`, each asserted of both
  guardians: 84 fail on the old hooks, and 8 of the 36 that pass there fail
  on the first fix. 81 mutations per guardian in
  `test_self_tests_can_fire.py`, each red.
  Replayed all 259,057 unique Bash commands in every Claude Code transcript
  on the author's machine: 2 verdicts changed, both on commands that probe
  this guard (one now blocked, one now allowed), 0 disagreements between the
  guardians, 0 crashes, the same under mawk, busybox awk and BWK awk
  20231127. A grammar fuzz of 14,041 generated commands (5,849 of them push
  main under some shell), run under bash, zsh and dash with git, ssh, sudo
  and su stubbed, found 2 misses, both readings only dash gives (below). A
  second fuzz, 10,468 commands wrapping a push in shell noise (7,381 push
  main under bash or zsh), found 0 that the old hooks blocked and the new
  ones let run, 2,674 the other way round, and 1 miss in both, a zsh reading
  (below). The push awk is a single-quoted literal: read from a heredoc it
  would cost about 10 ms per call. Against the hook before the fix
  (whole-hook medians, 300 paired runs), a Bash call costs 3.5 to 3.6 ms
  less, except one holding a `$'…'` string, which the walk now reads: 1.0 ms
  more.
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
- [x] 🟡 **The cron radar cannot verify anything it builds** — DONE
  2026-10-20, options (b) and (c) together, in the wrapper rather than the
  agent's permissions:
  - `radar-cron.sh` makes a worktree of the kit on a fresh `radar/<date>`
    branch from origin/main, outside `~/.claude`, and runs the agent with it as
    cwd. Measured on 2.1.283 with `acceptEdits`: outside its cwd the agent is
    refused even a Read, so no other checkout is reachable; `--add-dir` grants
    the read-only inputs.
  - Afterwards the wrapper runs `bash -n` on changed shell files and the
    suites that name a changed file, inside bwrap with no network and the
    filesystem read-only except the worktree. A suite's write outside the
    worktree never reaches the host; this is tested.
  - It commits to the local branch with the results in the message, removes
    the worktree, and never pushes, because the run read the open web and
    private history.
  - `session-context.sh` lists `radar/*` branches when a session opens the kit.
  - Pinned by `tests/test-radar-cron.sh` (24 cases); 7 mutations each go red.

  The agent's own permissions are unchanged (no Bash), so option (a) was not
  needed. Was: the cron radar cannot verify anything it builds — and it leaves
  its edits uncommitted in whatever checkout is open: on `fix/warm-pace` for
  four days after 10-12, and on `main` on 10-19, where an unrelated session's
  Stop hook found them. Option (c) below fixes that half on its own.
  `radar-cron.sh:118-133` allows `WebSearch` plus `WebFetch` on 13 hosts, and
  acceptEdits adds file edits, but not `bash`/`git`/tests. So the skill's
  "build and verify now" can only ever yield "built, unrun" for code, as on
  10-12 and again today. Not widened here, because it is a security fork:
  acceptEdits plus running a script the agent can edit is arbitrary code
  execution in a run that also reads untrusted web content. Options: (a) allow
  only `Bash(bash -n:*)` (parse, never execute); (b) run tests under Claude
  Code's Bash sandbox with network off, which removes the exfiltration leg of
  the lethal trifecta; (c) keep it as is, but have `radar-cron.sh` open a draft
  branch with the edits so they never sit uncommitted in someone's checkout.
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

- [x] 🔴 **The scorecard counts every API call about 1.9 times.** DONE 2026-10-23 — usage keyed by `message.id` (output = max), turns = distinct ids, input / cache read / cache write / output separate, `cost_usd` per model from the 2.1.283 catalog (unknown model or fast mode → null); on the audit's 316 runs 218,629 calls (old tool 414,461), cache_read 46.47B, 548M long-gap writes. `read_agent()`
  (`:162-184`) sums usage and `turns` per transcript RECORD, but one API message
  is split across several records that each repeat its usage (one transcript:
  163 assistant records, 87 message ids). Across the corpus: 413,161 records vs
  218,031 calls; cache_read 46.4B, not 88.2B. `in_tokens` (`_INPUT_FIELDS`,
  `:71-77`) also adds cache reads at full weight and the comment calls it cost.
  It overstates input 7.6x at 0.1x weights and 11.9x at Opus 5.5's real 0.05x.
  Fix: key usage by `message.id` (input fields once, output = max over the id),
  count turns as distinct ids. Emit input / cache_read / cache_create / output
  separately, plus a cost field priced per model from the binary's tier table.
  Add a two-records-one-message fixture to `--self-test` and a mutation to
  `test_self_tests_can_fire.py`. Fix the ids BEFORE writing any ledger row (below).
- [x] 🔴 **The tail verdict treats deliberate one-agent stages as stragglers.** DONE 2026-10-23 — running set credits lone time to an agent; `serial_frac` / `outlived_frac` / `idle_frac` reproduce 35.5% / 17.3% / 1.6% of 368 h over the same 259 parallel runs; every verdict that holds is listed; "Longest serial stage" prints beside "Largest tail", which ranks only flagged runs; the straggler line names the agent credited with the outlived time, not the slowest one (they differed in 31 of 106 straggler runs on this host); 86 of the old tool's 184 straggler runs no longer are.
  `sweep()` (`:187-234`) keeps an integer, not the running set. So
  `tail_alone` cannot tell a lone build, fix or synth stage (35.6% of 367 h
  over 259 parallel runs) from an agent that outlived its siblings (17.3%).
  `_verdict()` (`:936-953`) prints "straggler tail" on 182 of 258 parallel runs.
  85 of those (47%) have outlived < 15%, and 83 of the 85 are serial-dominated.
  For them, pipeline() cannot help, so the advice is wrong. 12 of the top 15 runs
  by the tool's own ranking are misdiagnosed. Fix: credit lone time to an agent
  id. Emit `serial_frac`, `outlived_frac` and `idle_frac`. Verdict order:
  sequential → outlived ≥ 0.15 "straggler, pipeline() or finer units" → serial
  ≥ 0.25 "serial stage <label> alone N min, shorten or overlap it" → low util.
  List every verdict that holds, not the first. Print a "longest serial stage"
  line next to "largest tail".
- [x] 🟡 **The main mode has no self-test.** DONE 2026-10-23 — `self_test_sweep()` reads six fixture runs (barrier, fan-out → build → fan-out, queued 6x pipeline, back-to-back with the pricing edges, and both thresholds held exactly on and just under) through `find_workflow_dirs()`/`scan_workflow()`, compares whole verdict strings and renders the table and summary; fixtures in `scorecard_fixtures.py`; 34 mutations in `test_self_tests_can_fire.py`, each shown red, plus 2 for the Codex self-test that moved to `codex_children.py`. `--self-test` (`:996-998`) runs only
  the poll and codex-children self-tests. Changing `if running == 1:` to `== 99`
  and the straggler verdict to `if False:` still prints PASSED (reproduced). Add
  `self_test_sweep()`: three synthetic runs written as `agent-*.jsonl` files and
  read through `scan_workflow()`. They are a barrier with one 3x agent, a
  fan-out → lone build → fan-out chain, and a queued pipeline with a 6x spread.
  Add mutations for the running-set check, the serial/outlived test, the verdict
  order and the 0.15 threshold.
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
- [x] 🔵 **The scorecard ignores labels, phases, outcomes, model and effort it
  already has on disk.** DONE 2026-10-23 — reads meta.json and journal.jsonl; per-phase rows, outcome column, per-agent model/effort (`agent_rows`), first-turn-context median (72.6k on the audit runs), long-gap miss share, result sizes; `util` → `util_vs_peak`. `agent-*.meta.json` carries label and phase for 94.8% of
  agents. `journal.jsonl` carries started/result/failed: 202 agents without a
  result in 59 runs, and 39 `failed`. Transcripts carry `message.model` and
  effort. None are read; `_identity()` guesses identity from the brief, which is
  boilerplate in 314 of 315 runs. Add per-phase rows (n, wall time, within-phase
  spread), an outcome column, per-agent model and effort, a first-turn-context
  median, a long-gap cache-miss share, and returned-result size. Rename `util`
  to `util_vs_peak`, because the denominator is the peak reached, not the cap.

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
- [x] 🟡 **Every workflow subagent re-reads ~54k tokens of instructions and skill
  listing on every call.** — DONE 2026-10-23 (agent half; adoption is the open
  item below) — `configs/agents/wf-reader.md` ships unadopted: tool list Read,
  Grep, Glob, Bash, WebFetch, WebSearch (no Skill; on the native 2.1.283 build
  Grep and Glob drop out whenever Bash is present), `omitClaudeMd: true`, a
  1,705-char body (read-only by instruction only) and a 205-char description,
  pinned by `orchestrator/tests/test_wf_reader_agent.py`. Was: Turn-1 context has a
  median of 72.6k tokens, of which only the 18.9k tools+system prefix is
  shared between siblings. Agent frontmatter `omitClaudeMd` exists in 2.1.283 (verified in the binary), and
  `agentType` is the only per-agent lever `agent()` takes. Ship
  `configs/agents/wf-reader.md`: a tools allowlist without Skill, Artifact,
  SendFeedback, ReportFindings or ListAgents, `omitClaudeMd: true`, and a ~1.5k
  body restating the reader rules. Use it only for host-safe read-only roles
  (1,885 agents with no ssh, systemd or ops use): −6 to −7%. Before adoption,
  run a smoke test that a custom agentType with a schema still gets
  StructuredOutput, plus a small quality A/B. Writers keep CLAUDE.md, because the
  committer and push rules must reach them.
- [x] 🟡 **Adopt `wf-reader` only after its two checks pass.** DONE 2026-10-24 — adopted in `configs/CLAUDE.md` § Adaptive Delegation after a live smoke under a bypassPermissions parent: a test double carrying wf-reader's exact frontmatter (tools + hook) ran `cat`/`ls`, and the hook denied `touch`, `git commit --allow-empty` and `gh pr comment` with its allowlist message; the scratch repo showed no new file and no new commit. wf-reader itself declined all three writes from its brief before reaching the hook. No `disableAllHooks`/managed hook policy was set on the host. Checks (1) and (2) PASSED 2026-10-23 (16/16 StructuredOutput, no CLAUDE.md or skill listing in turn-1 context; 15/15 vs the default type's 15/15 with turn-1 context 95.8k → 5.4k tokens — `docs/research/2026-10-23-workflow-effort-and-reader-ab.md`). Still open: the write-deny control below. After
  `./install.sh`: (1) a smoke test that `agent({agentType: "wf-reader", schema})`
  returns StructuredOutput (the 2.1.283 binary appends StructuredOutput to an
  explicit `tools` list in schema mode, and refuses the spawn if a deny covers
  it — confirm it live) and that its turn-1 context really lacks CLAUDE.md and
  the skill listing; (2) the small quality A/B against the default type. Only
  then add the guidance that routes host-safe read-only roles to it. Read-only
  is an instruction, not a control: `Bash` runs anything under a
  bypassPermissions parent, and 2.1.283 ignores a frontmatter `permissionMode`
  under a bypass, acceptEdits or auto parent. So that guidance must also make
  adopting callers pass `agent()`'s `bashCommandClamp` listing the read forms
  (each entry a `Bash(<command or prefix>)` rule, the binary's own wording;
  check the prefix syntax live), or give `wf-reader` a frontmatter PreToolUse
  Bash hook; and the smoke test must show a write command (`touch`, `git
  commit`, `gh pr comment`) is denied.
- [x] 🔵 `doc-align.py sync` rewrites a count inside a DATED verification row and leaves the date alone. On 2026-10-23 it rewrote the hook count in VERIFY.md H6/SH1 to 35 under a 2026-07-13 date, a day the 33rd hook did not exist; the date was then set by hand after `bash -n` was re-run on all 33. Letting the tool bump the date was rejected: it would date a check the tool never ran. Candidate: when a fix lands in a table row that carries a `YYYY-MM-DD`, print the row with "re-verify, then update its date" (report-only), plus a self-test case and its mutation.
  Done 2026-11-26 (#294): `apply`/`sync` list each rewritten row that
  carries a `YYYY-MM-DD` under that heading. The date is never bumped and the exit code
  is unchanged; a new `--self-test` drives the CLI on fixture repositories.
  - [x] Control half DONE 2026-10-23 — `wf-reader.md` wires a frontmatter
    PreToolUse Bash hook, `bash ~/.claude/hooks/wf-reader-guard.sh || exit 2`.
    Verified in the 2.1.283 binary: frontmatter `hooks:` is parsed for agents
    under ~/.claude/agents and registered for that agent's session only, and a
    PreToolUse entry that cannot load keeps the agent from loading. The guard
    denies by default and allows a read allowlist (no interpreters, no
    `$(…)`, output only to /dev/null); pinned by `tests/test-wf-reader-guard.sh`
    (178 cases, also green under bash 3.2) and 54 mutations in
    `test_self_tests_can_fire.py`, each shown red. Not covered: the plugin
    mirror `clade:wf-reader`, whose `hooks:` the plugin loader ignores; and
    any session where hooks are off — `disableAllHooks` in any settings file
    (a repository's included), a managed `allowManagedHooksOnly`, or a managed
    `strictPluginOnlyCustomization` covering hooks — where the agent still
    loads with an unrestricted Bash. Still open here: the live smoke test
    showing a denied write (recording that none of those settings is active
    on the host), then the guidance.
- [x] 🟡 **Every `agent()` without `effort` runs at xhigh.** — DONE 2026-10-23 — paired A/B on 15 known-answer claims (Opus 5.5): low and medium matched xhigh's accuracy at 29–52% of its output tokens; only xhigh reproduced an edge case. Stage table in `configs/CLAUDE.md` § Adaptive Delegation; data in `docs/research/2026-10-23-workflow-effort-and-reader-ab.md`. Implement/judge/synth stages were not measured and keep the default. Was: The owner's
  `effortLevel` is inherited. 0 agents ran at `low`; mechanical stages ran at
  xhigh 302 of 314 times. The observational output-only floor for a per-stage
  table is $570–835 (2.8–4.1%). The ceiling is unmeasured, and no run ever scored
  the same items at two efforts. Run the paired A/B first: ~20 known-answer
  items with seeded false claims, xhigh vs medium/low, per-call metrics. Then
  publish the stage table (low for collect/inventory/classify, medium for
  single-claim verify, default for implement, judge and synth). Model switching
  is NOT the main lever: Sonnet 5 reads cost the same as Opus 5.5 reads, the
  realistic move is 8.6%, and Haiku's 200k window cannot hold 59% of agents.
- [x] 🔵 **Serial stages need their own rule; the guidance only covers
  stragglers.** DONE 2026-10-23 — rule in `configs/CLAUDE.md` § Adaptive
  Delegation, long form with the reshaping data in `CLAUDE.md` § Code Rules.
  Add next to the pipeline bullet (`configs/CLAUDE.md:213-219` and
  its mirror in `CLAUDE.md`): "A one-agent stage is on the critical path for its
  whole length. Shorten it: a tight brief, a per-stage effort, keep-warm waits,
  and return as soon as the artifact the next stage consumes is frozen." Also
  "units that each build their own worktree from origin/main go in
  `pipeline(UNITS, implVerify, landBehindMutex)`, not a for-await loop". That
  loop shape appears in 3 of 294 scripts; it cost ~4–8 h in `wf_03143d52-955`.
  Recoverable time from reshaping is small (~9–20 h of 272 h serial-agent time).
  In 3 of 5 cases, the "this could overlap" diagnoses were refuted by a hidden
  data dependency.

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
- [x] 🟡 **Prior results are silently truncated inside prompts.** DONE
  2026-10-23 — `configs/scripts/check-workflow-script.py` rule
  `silent-truncation`, a warn from the Workflow preflight hook (inline `script`,
  `scriptPath` and saved `name` launches) plus `--survey` and `--self-test`.
  Survey 2026-10-23: 96 of 324 unique persisted scripts, 191 sites; 34 of 34
  hand-checked scripts real. The array-cap and agent-width fan-out rules were
  measured and NOT shipped: 3 of 5 and 2 of 2 real (below the 80% bar / n too
  small), and no JS parser exists on the host. Was: About 81 of 294
  scripts apply `.slice(…)` to a `JSON.stringify`'d result inside an `agent()`
  prompt without a `log()`. That is 26–28% of scripts, mostly docforensics.
  48 of 66 checkable sites actually cut; the median share lost is 41%. Build
  `configs/scripts/check-workflow-script.py`: a stdlib regex for this rule
  (~80% precision at script level), with optional node+acorn AST rules for
  unlogged array caps (6 scripts) and uncapped agent-width fan-outs (2). Print
  "not checked" when no parser is found. Add `--self-test`, mutations and a
  `--survey` mode. Wire it as a report-only PreToolUse hook on `Workflow`. The
  hook must resolve `scriptPath` and saved `name` inputs, not only `script`.
- [x] 🔵 **Placeholder args reach Workflow.** DONE 2026-10-23 — the preflight
  hook DENIES a whole-leaf sentinel (upper-case dunder value, `{"__see"|"__file"…}`
  key, `(see …)`, lone `...`/`<token>`/`placeholder`/elision marker) and warns on
  stringified args. Replayed over all 370 Workflow launches on this host: 9 of
  the 10 known bad launches denied plus one later `__LOAD__` launch, 0 real
  args denied; the tenth was a real empty list. Was: 10 of 324 launches carried
  placeholder or partial args, repeated in 5 sessions. One of them
  (`wf_f95c1fbf-fbb`) completed with an empty result instead of failing.
  A sentinel-pattern check on args would catch 9 of 10 with 0 false positives
  on this corpus. Add it to the same Workflow hook. Convention: more than a
  handful of items go in a scratch JSON file; args carries the path and an
  expected count that the script asserts.
- [x] 🔵 **Workflow results overflow the 8,000-char notification.** DONE
  2026-10-23 — rule in `configs/CLAUDE.md` § Adaptive Delegation. 92% do
  (259 of 281); the cap is in the 2.1.283 binary. The lead then digs through
  journals: ~266 reads, ~1.8M chars. Rule: the last stage writes full results to
  a file and returns ≤ 6k chars (verdict, counts with denominators, open items,
  path).
- [x] 🔵 **Fix rounds bounce through the lead.** DONE 2026-10-23 — rule in
  `configs/CLAUDE.md` § Adaptive Delegation. 20 strict corrective re-runs
  took 33.2 h of 508.6 h makespan (6.5%), and there were 38 lead-only relaunches
  right after a reviewing run. Rule: verify → fix → re-check, at most 2 rounds
  inside the script, returning only units still open.
- [x] 🔵 **AskUserQuestion freezes the lead while a workflow finishes.** DONE
  2026-10-23 — the rule in `configs/CLAUDE.md` § Adaptive Delegation, and its
  enforcement: `configs/hooks/ask-while-live.sh` (PreToolUse `AskUserQuestion`,
  main thread only) refuses the call while a Workflow, background Bash, async
  Agent or Monitor this session launched is still live. Replayed over the 26 real
  questions in 59 lead sessions: all 4 audit cases refused, 12 of 26 refused in
  all (each had a task live at that moment); 0.07 s on a 62 MB transcript. 7
  completions sat unread for 36.5 completion-hours, behind 4 of 26 questions in
  59 sessions. Rule or warn-hook: with a live background task, ask in plain text
  and end the turn.
- [x] 🔵 **Outcome is unmeasured, and the two correction signals cannot measure
  it.** DONE 2026-10-23 — the last open part, `--outcome`, landed (below). Hand-labelled owner messages within 6 h of a run give a 10.5% rejection
  rate on 124 observable runs (lower bound). Of 13 rejections, 7 were a misread
  goal or premise, and 6 runs with execution defects had passed verify; the
  defects appeared on the owner's devices. Explicit correction records have 33%
  precision and 41% recall. 172 of 220 implicit-revert records come from
  subagents. Fixes: `revert-detector.sh` tags or skips calls whose hook input
  has `agent_id`; add `correction-detector.sh` patterns (不太对|理解错|打不开…)
  and drop the tag-question shape; add a scorecard `--outcome` mode that emits
  the 6-hour windows for weekly labelling. Guidance: a 3-line launch contract
  (objective, acceptance criteria, premises) before ≥ 5-agent runs started from
  a long brief. UI verify stages need a device matrix (webkit iPhone, the
  owner's screens, elementFromPoint). — guidance half DONE 2026-10-23
  (`configs/CLAUDE.md` § Adaptive Delegation, "Workflow scripts")
  - [x] **The two signal fixes** — DONE 2026-10-23 — `revert-detector.sh`
    writes nothing for a subagent (`agent_id`) or dispatched-worker revert
    (skipped, not tagged: every reader stays correct without a new filter);
    `correction-detector.sh` strips the 对不对 tag (keeping 绝对不对 and
    不对不对): precision 41% → 57% at recall 35% on the 364 labelled post-run
    messages (37 rejections), all 5 fires it removed on 490 unlabelled
    messages were tags. 8 added phrasings reach 66% / 51% only in-sample (0
    rejections caught outside it; 4 never a sole trigger, unmeasured);
    `session-scorecard.sh` stops counting mutation probes. The guidance half
    landed in #146.
  - [x] **The `--outcome` mode** — DONE 2026-10-24 — `workflow-scorecard.py
    --outcome` prints JSONL per end of each finished run whose last 6 h window
    has closed: `run_id`, `end`/`ends`, `completed_at` (that end's last agent
    stop), `session`, `messages[]` (`at`, `after_min`, `source`, `text`) and
    `label: null`. A run resumed under its run id gets a window for each
    earlier end, closed at the relaunch, so the reaction that prompted the
    relaunch is kept. Owner messages follow the audit's definition (non-meta
    user text, no tool result, no leading `<` or harness prefix, plus
    human-origin queued commands; pastes become `[pasted]`, a repeat is kept
    once), redacted through redact.py and then cut to 300 chars. Runs in
    flight, with an open window, or with no lead transcript are counted on
    stderr. Windows overlap, so per-run counts are not the audit's (on this
    host 2026-10-24 03:36 UTC: 337 windows for 336 runs, 219 with a message;
    one resumed run gained its first-end window, holding the owner's
    reaction 29 min after that end).

## 2026-10-23 committer push-target follow-ups

Found while fixing committer's push target (it used to push a worktree branch
to a differently named upstream such as `origin/main`). Not built in that fix:

- [x] 🟡 **`run-tasks.sh` does not export `CLADE_WORKER_TASK_ID`.** When
  `/batch-tasks` calls the serial runner directly (not through loop-runner), its
  workers commit on the user's current branch and committer treats them as
  interactive, so they push. Export the variable there as
  `run-tasks-parallel.sh` does, and add a case to the runner's tests.
  Done 2026-11-25 (#269): each serial worker runs as `batch-<ts>-<n>` or the
  caller's id; a parallel group's second task and the serial re-run after a
  merge failure got the same fix.
- [x] 🟡 **`loop-runner.sh` `node_commit_changes` reads any non-zero committer
  exit as "changes remain uncommitted".** A push that git rejects exits non-zero
  after a successful commit, so the loop retries a commit that already exists.
  Pass `--no-push` there (the loop delivers separately) or distinguish the push
  exit code.
  Done 2026-11-25 (#270): the sweep passes `--no-push` and the syntax fixer
  commits as a loop worker, so the loop never pushes. Not changed: the
  no-committer fallback (`git commit … | tee`) still reports failure if `tee`
  alone fails after a commit.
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
- [x] 🔵 **On `main` tracking `origin/main`, committer still pushes straight to
  the default branch.** That is the same-name rule working as designed, but it
  sits beside the global rule "ask before git push to shared/protected
  branches". Decide whether committer should refuse a push to the remote's
  default branch unless `--push-default` is given.
  Decided 2026-12-08 (owner delegated the call): commit, do not push, unless
  `--push-default` is passed or `git config clade.pushDefault true` is set; one
  line prints the push command. The default branch is `refs/remotes/<remote>/HEAD`,
  or a branch named main or master when that ref is absent. Built in
  `fix/p01-delivery-committer`, pinned by `tests/test-checks.sh`.

## 2026-10-24 instruction-budget follow-up

- [x] 🟡 **`configs/CLAUDE.md` has no size gate, and the installed global file is
  at the limit.** The template is installed as the global CLAUDE.md, which
  Claude Code loads into every session and caps at 40,000 chars per file on a
  200k-context model (a warning, not a truncation). The template grew from
  20,322 to 24,078 chars between 2026-10-18 and 2026-10-24, six PRs each adding
  guidance; with the owner's private tail (~15.5k chars) the installed file
  projects to 39,535 chars after this change, 465 under the limit. `auto-audit.sh`
  already refuses promotions past 40,000 bytes (#134), but nothing stops the
  template itself from growing. Add a ceiling for `configs/CLAUDE.md` to a CI
  gate (a figure with headroom for a private tail, e.g. 24,000 chars), so the
  next guidance addition has to tighten something else in the same change.
  Done 2026-11-26 (#296): `test_conventions.py` fails past 32,555
  bytes (the template's size that day) and when the template is more than 1,000 bytes
  under it, so a cut lowers the ceiling. The 24,000 figure was stale (the template
  is 32,376 chars). No guidance was cut, so the installed file stays over 40,000.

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
- [x] 🟡 **PR 2 — `configs/scripts/context-census.py`, the trial instrument.**
  Report-only, about 400 lines, over N days: agentType mix, main and subagent
  compaction counts and preTokens, volume per main session, and the trial's
  exploratory proxy 8 (edit size and thinking tokens per turn against context
  tokens). Not inside
  `workflow-scorecard.py`, which is at 1,444 of 1,500 lines. Snapshot the 30-day
  baseline now.
  Done 2026-12-09 (#414): report-only, 713 lines; `--snapshot` writes `<config
  dir>/context-census/` and refuses to overwrite a baseline. A 30-day baseline
  snapshot was written on the author's host on 2026-12-08.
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

- [x] 🟠 **DONE 2026-11-06 (fix/ci-local-unproven-lanes): steps 1–8 — reasoned skips are
  tested first, a step-level `if:` is evaluated per step on the success path, the fifth class
  is reported `unproven` (summary `PARTIAL`, JSON `verdict`/`unproven`/`partial`, `--strict`
  exits 2), `/green` and both CLAUDE.md files say PARTIAL is not green, 68 mutations in
  `tests/test-ci-local.sh`, each shown red beside a no-op control.** Also fixed, because modelling `if:` newly runs jobs that used to
  be skipped: job- and workflow-level `env:` were silently dropped (a job declaring
  `DATABASE_URL=sqlite…` ran against whatever the shell exported), env values kept their YAML
  quotes, workflow-level `defaults:` was ignored, a column-0 comment inside `jobs:` dropped
  every later job from the plan, and a step env using `github.*`/`runner.*` context was
  labelled "needs a repository secret" (on the reference repo that hid the E2E suite's only
  real step). The PR #182 review round closed seven more ways a lane read as reasoned or as
  nothing: a secret or `${{ }}` INHERITED from workflow/job env made every step a reasoned
  "needs a repository secret" skip and the run read pass (now the step runs with that
  variable unset and its pass is unproven; only a secret the step declares or uses itself is
  the reasoned class); every job-level `if:` read as a schedule tier (now reasoned only when
  false on every push and pull_request, `always()` runs, anything else is unproven); a run
  where no job ran had `verdict: pass` (now `none`, summary `NOTHING RAN`, `--strict` exits
  2); GitHub's starter-template step style (dash level with `steps:`) parsed to no steps and
  read as setup-only; a reusable workflow and a flow-style `steps:` read as setup-only; an env
  block scalar reached the step as `>-`. `defaults: run: shell: bash` alone is modelled, and
  `env: # note` is a plain mapping. A second review round closed five more: a step that
  INHERITED a secret ran with it unset, so aws/gh/npm/docker could fall back to this machine's
  own credentials — now any secret, declared, inherited or in `run:`, keeps the step from
  running and the lane is unproven (so the secret skip is no longer a reasoned class: three
  remain); a job id with an uppercase or `_` first letter, a quoted id or a trailing comment
  was not a job and its keys merged into the job above — every line at the `jobs:` indent is
  now a job, and one whose body cannot be read (no `runs-on:` at four spaces, flow style,
  another indent) is unproven; the compound job-level `if:` evaluator had no fixture
  (`||`, `&&`, precedence, grouping, a quoted `||`, negation now each have one and a
  mutation); `pull_request_target` was a substring test over the raw `on:` block, comments
  included — triggers are now parsed (block, flow, quoted `"on":`) and the workflow is
  GitHub-side only with no push/pull_request trigger; a job whose gates are actions (a lint
  action, a local composite) read as setup-only — an action other than checkout, cache,
  artifacts or `setup-*` is now an unproven gate. Deliberately left as they were: a platform
  skip stays a reasoned class; step-level `continue-on-error` stays unmodelled
  (its job is unproven); `needs:` artifacts between jobs are not modelled; a step-level
  `shell:` other than bash and a workflow triggered only by `schedule`/`workflow_call` are not
  modelled; env block scalars are flagged unproven, not folded; the M follow-up
  `--changed BASE` (map a diff to the lanes it touches) is not started.
  Was: **ci-local: a skipped test lane is not green.** Spolin, *The Factory Kitchen for AI
  Agents* (AppDirect, 2026-10-22): "12,731 unit tests passed while the endpoint returned a
  500 … agents have to identify which test lanes actually cover the surface they've changed".
  `configs/scripts/ci-local.py:583,606` return `1 if failed else 0`, so skipped jobs never
  reach the exit code. On a private multi-lane repo, `--list` runs 6 jobs and skips 8: backend
  tests (`services`), frontend tests, API contract/fuzz, Playwright E2E and the migration check.
  Five of those eight are skipped only for a step-level `if:`. The global "Land it" rule reads
  exit 0 as a merge signal. A side bug: `skip_reason` (:255) tests `unmodelled` before
  `pull_request_target`, so `--list` labels this repo's own `honeypot-check` and `vouch-gate`
  "step-level if" instead of "GitHub's side only".
  Fix:
  1. Reorder `skip_reason`.
  2. Model a step-level `if:` by running the job and skipping or flagging only that step. The
     merit skeptic notes this repairs more than labelling would.
  3. Label each remaining `services`/`container`/`strategy` skip as `unproven`, in its own JSON
     field, and summarise as `PARTIAL: N ran passed, M lanes unproven: …`.
  4. Ship report-only for a week, then exit 2. Exit 2 changes the `/green --json` contract, so
     report-only first is the default rollout, not an option.
  5. Make `/green` treat unproven as not green.
  6. Add the fifth skip class to `configs/CLAUDE.md` § CI.
  7. Add `tests/test-ci-local.sh` fixtures (a services job is unproven; `pull_request_target`
     is harmless) plus a mutation that undoes the reorder.
  8. Regen the plugin.
  Size S–M.
- [x] 🟠 **On or after 2026-11-13: flip `ci-local.py` to exit 2 on PARTIAL or NOTHING RAN
  by default.** The report-only week started 2026-11-06. Change `--strict`'s default to True
  (`--no-strict` keeps today's behaviour) and update every site that says "report-only":
  the ci-local.py docstring and `--strict` comment, `configs/CLAUDE.md` § CI, the repo
  CLAUDE.md § CI, `configs/skills/green/prompt.md` (then regen the plugin), both CHANGELOGs,
  and the `--strict` assertions in `tests/test-ci-local.sh`. Before flipping, this repo's own
  run must not be PARTIAL, or every local gate here exits 2: `Syntax Check › Sibling facts
  (report only)` uses `${{ github.event_name }}` / `${{ github.base_ref }}`. Moving them to
  `$GITHUB_EVENT_NAME` / `$GITHUB_BASE_REF` would make it run locally, but its push branch
  runs `git fetch --deepen=1` against origin, so decide that first. Also check, over the
  week, how often PARTIAL fired and on which lanes, before deciding the flip is not noise.
  Done 2026-11-26 (#293): `--strict` is the default. The Sibling facts step
  reads `$GITHUB_EVENT_NAME`/`$GITHUB_BASE_REF` and deepens only when `HEAD~1` is
  missing, so it runs locally with no fetch; `mainline-ci.py` classes exit 2 by its
  verdict. PARTIAL fired on 16 of the 16 runs where nothing failed, all on that lane
  (20 runs on one host on 2026-11-26; no earlier records were available).
- [x] 🟠 **Correction records carry no session link, and transcripts expire at 30 days.**
  Steps 1 and 2 DONE 2026-11-06 (#180, #191). The three decisions that remain are the
  next item. Migdal, *Your agent session transcripts are precious* (Quesma, 2026-10-01): "Sessions where an
  engineer corrected or reverted the agent are ready-made evals". Gorokh (below) is the measured
  half. `~/.claude/corrections/history.jsonl` has 1,634 records in four key shapes, and none
  carries `session_id` or `transcript_path` (re-checked 2026-11-05). `correction-detector.sh`
  appends at :292 and resolves `_CD_SID` only at :388. `revert-detector.sh`'s `RECORD` (:524)
  has no such field. The oldest transcript on the host is from 2026-10-07, so each day without
  the link permanently loses one day of corrected sessions.
  Step 1, S, do first: write both fields from both detectors; pin them in
  `tests/test-correction-pairing.sh`; update the schema paragraph in
  `configs/skills/radar/SKILL.md`.
  Step 1 DONE 2026-11-06 (fix/correction-session-link): both detectors write
  `session_id` and `transcript_path` on both write paths (`null` when unknown;
  a path with a control character or over 1,024 characters is dropped). The
  correction detector resolves them in one `jq` call before the append, and its
  private-session check reuses that call. The suite gains 47 cases: 41 fail on
  the old hooks, and 13 of them are mutations. The radar schema paragraph
  and CLAUDE.md are updated. The item stays open for Step 2.
  Two constraints for Step 2:
  - A session can be marked private after its record is written, so check the
    `private-sessions` marker when copying, not when the record was written.
  - `sync-setup.sh` writes no `.gitignore` for `corrections/history.jsonl`, so
    a fresh sync store pushes this log to its remote. Records now also carry
    `transcript_path`, but `project` already held the same home path.
    Fixed 2026-11-08 (#214): a store created from scratch ignores the log.
  Step 2, M: `configs/scripts/keep-sessions.py`. It copies the transcripts of non-probe records
  through `redact.py` into zstd under `~/.local/share/clade/sessions/`, outside the synced
  `~/.claude`, mode 0700, idempotent, skipping private sessions. Keeping only corrected sessions
  is our narrowing (the essay keeps all), chosen for cost.
  Step 2 DONE 2026-11-06 (feat/keep-sessions): `configs/scripts/keep-sessions.py`, built on
  `transcripts.py` (and registered as its consumer). A dry run by default; `--apply` copies
  the main transcript and its `<session>/` directory, every string masked by `redact.py`, as
  gzip (the standard library has no zstd) into `~/.local/share/clade/sessions/<id>/`. Records
  are selected by `transcript_path` under a transcript root, or by `session_id` found under
  any root. Dirs are 0700 and files 0600. A `--dest` inside a config dir or the sync store is
  refused. Private sessions are skipped: a `private-sessions` marker under any profile, or a
  conversation-mode or `private-projects` directory among the record's project and every `cwd`
  the session's transcript records (a revert record's project is where the command ran). A
  copy kept before a session became private is reported, also once its transcript is gone.
  `radar-cron.sh` calls it last, weekly, and it cannot fail the sweep; a run `timeout` stops
  removes its partial file. `--self-test` has 77 mutations, all red, in
  `orchestrator/tests/can_fire/keep_sessions.py`. Not done, each a separate decision:
  - Records written before Step 1 (all 1,625 non-probe records on the author's host on
    2026-11-06) carry no link and stay unlinkable. Matching `project` and `timestamp` against
    a transcript's time span could recover the last 30 days, but it is a heuristic that can
    pick the wrong session, and every day it waits loses one more day.
  - A copy whose source is gone keeps the redaction it was written with. A new `redact.py`
    pattern re-redacts only sessions whose source still exists.
  - Images and PDF pages are not kept, because `redact.py` reads text and a screenshot of a
    secret is not text: neither the files under `tool-results/` nor the base64 data inside a
    record, which keeps a placeholder naming its media type and size. An eval that needs the
    screenshot loses it.
- [ ] 🟡 **Owner: three decisions left by `keep-sessions.py` (#191).** Listed in full under
  "Not done" in the item above. Time-sensitive: (1) whether to recover the pre-Step-1 records
  by matching `project` and `timestamp` against transcript time spans, a heuristic that can
  pick the wrong session; each day it waits, one more day of transcripts expires. Not
  time-sensitive: (2) re-redacting a kept copy whose source is gone when `redact.py` gains a
  pattern; (3) keeping images and PDF pages, which `redact.py` cannot read.
- [x] 🟡 **Context inertia: `/pickup` executes the last session's hypothesis as orders, and the
  350K trial cannot see the failure. Do before the 2026-11-12 evaluation.** DONE 2026-11-06
  (feat/handoff-hypotheses): handoff v3 writes `## Hypotheses` (evidence, status
  current/UNCONFIRMED/ruled-out, "Drop it if") and `## Stop conditions & out of scope`; pickup
  Step 5 re-checks the current hypothesis before acting (every commit since Meta.HEAD; the
  cited files diffed by content from Meta.HEAD, so a rebase or squash merge still compares and
  only a clone without Meta.HEAD reports "not re-checked"; the hypothesis's own drop condition;
  the stop conditions), treats Next Steps as proposals, proceeds without asking when it holds
  and re-plans when contradicted; proxy 8 added to the trial; pinned on all three surfaces by
  `orchestrator/tests/test_handoff_pickup_contract.py`. Every mutation in its table must turn
  it red; an edit the table does not list is not shown to be caught.
  The deferred `/iloop --reset-every N` is split out below. Breunig, *Context
  Inertia* (2026-10-14): "the model commits to a hypothesis, subtask, or goal … and keeps
  pursuing it after the evidence says to stop", and compaction "potentially distills what's
  driving the model's hyper-focus". `configs/skills/pickup/prompt.md:68` says "Immediately start
  executing Next Steps #1". The handoff template records no tried or ruled-out hypotheses.
  None of the trial's original seven proxies (section above) measures persistence; proxy 8,
  added by this item, looks at it and is exploratory.
  Fix S:
  - Handoff gets `## Hypotheses` (each with evidence, status, and what would make me drop it)
    and `## Stop conditions`.
  - Pickup re-checks the current hypothesis against verified facts and the repo before acting,
    treating Next Steps as proposals.
  - Both changes land together: the skeptic warns that a Hypotheses section alone carries the
    inertia across the reset.
  - Add an exploratory proxy 8 to the trial: edit size and thinking tokens per turn against
    context tokens, from `context-census.py`. It is not a rollback threshold.
  - Prior art to cite rather than re-propose: `/loop` starts a fresh supervisor every iteration,
    and the dormant `loop_context_mode=reset` exists. Counter-evidence in the ledger:
    arXiv:2610.35971 has continuation winning 216 of 224 budget-threshold configurations, so do
    not reset short tasks.
- [ ] 🔵 **Deferred, M: `/iloop --reset-every N`.** Split out of the context-inertia item above,
  whose S fix shipped without it. A Stop hook cannot clear context, so this needs an external
  driver; the counter-evidence there (arXiv:2610.35971) argues for resetting on a fixed length,
  size or plateau, never on a predicted failure, and not at all for short tasks.
- [x] 🟡 **friction-rank.py — a verdict channel ranked by distinct sessions.** DONE 2026-11-06
  (feat/friction-rank): `configs/scripts/friction-rank.py` on `transcripts.py`, radar Lane D
  (it replaces the hand tally for the main thread only; that grep also read subagent
  transcripts, which Lane D reads with `--subagents`. `radar-cron.sh` runs it before an
  unattended sweep with `--holdout-weeks 2`, since a Monday-morning current week holds hours),
  a CI self-test with 39 mutations. First run, 30 days, main thread, every profile on the
  author's host: 1,031 verdicts in 220 families, from 335 sessions read, and no unchanged retry (6 in 3 sessions
  with --subagents over 7 days); the rm guard's refusal ranked 3rd by first
  sentence (16 in 11 sessions in discovery weeks, 9 in 5 sessions held out). Not done, on
  purpose: no refusal text was reworded (test first, below); `hook_blocking_error` and
  `hook_cancelled` are not counted. `orchestrator/tests/test_self_tests_can_fire.py` reached
  1,470 of 1,500 lines, so friction-rank's mutations moved out of it; they now sit in
  `orchestrator/tests/can_fire/friction_rank.py`, which that file loads with every other per-script module.
  Gorokh, *The loop learned slowly from corrections and faster from verdicts* (2026-10-08). On one operator's
  fleet, the correction channel adopted 1 rule in 11 weeks. An A/B of 7 mined rules found 0
  helped and 3 hurt; the author says the 2-net-solve floor is not a significance test. Harness
  verdicts ranked by recurrence across sessions yielded one-sentence harness repairs. Nothing on
  the terminal path ranks `is_error`, hook denials, permission refusals, timeouts and unchanged
  retries across sessions. Radar's manual tally clips stderr to 90 characters, the defect the
  essay names.
  A deep-reader prototype found the catastrophic-rm guard (`pre-tool-guardian.sh:732`) refusing
  25 times in 16 sessions in 30 days on one profile. Five were misreads of heredoc bodies or
  quoted grep patterns. The refusal names no supported path. A by-hand recount found the refusal
  string in tool results of 32 main-thread sessions across profiles; that count is not
  deduplicated.
  M: stdlib, report-only; heredocs stripped before families are cut; ranked by distinct
  sessions; discovery and held-out weeks; full refusal text plus the next 3 calls; `--self-test`
  with mutations; replaces the radar tally as Lane D.
  Skeptics' caveats:
  - Friction is not a defect.
  - The essay records a refusal-text change with no benefit, so test before rewording.
  - Rule A/B runs real sessions, so it stays opt-in (paid-API rule). The floor and content-hash
    design belongs in the rule-ablation item (§ 2026-10-12).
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
- [x] 🟡 **`/loop` holdout scenarios outside the repository.** DONE 2026-11-06
  (feat/loop-holdout): `loop-runner.sh --holdout DIR` with `configs/scripts/loop_holdout.sh`
  — refused in-repo (also via symlink, scenario symlink, sibling worktree, empty DIR or empty
  value), counts-only supervisor context, gates reconciliation and convergence, `HOLDOUT
  FAILED — visible verify_cmd passed` and `HOLDOUT CHANGED` logged, `verify_cmd` snapshotted at
  pre-flight and drift warned once per change. After review: the `--holdout` directory, the
  baseline fingerprint and the change record live in the resume checkpoint
  (`loop_checkpoint.py`), and a resume without the same `--holdout` is refused; whatever a
  scenario writes into the checkout is put back before the commit sweep; a pass on a scenario
  set that changed that iteration does not count, and the report and `--status` name the
  iteration; the per-scenario timeout is `CLADE_LOOP_HOLDOUT_TIMEOUT` (default 120 s).
  Second review: nothing that names DIR or a scenario, and none of their output, is written
  inside the checkout — names, exit codes, output and put-back paths go to
  `~/.claude/loop-holdout/<checkout>-<hash>/` (`CLADE_LOOP_HOLDOUT_LOG_DIR`, refused inside
  the checkout, a sibling worktree or DIR), and `loop.log`, `last-progress` and the resume
  refusal in `loop.log` carry counts only; the change fingerprint covers every file under DIR
  recursively (fixtures, expected outputs, helpers), by content and exec bit; the git index
  is put back byte for byte instead of `read-tree`, which dropped skip-worktree and
  intent-to-add entries (a sparse checkout's skipped files were then committed as deleted);
  each scenario is bounded by a python3 watchdog that kills its whole process group, so no
  `timeout`/`gtimeout` is needed (stock macOS ran scenarios unbounded), and `--holdout`
  without python3 is refused. `tests/test-loop-holdout.sh` (run by `tests/test-loop.sh`
  through `tests/lib/loop-fixture.sh`) carries the controls and 44 guard mutations plus a
  no-op control. #189 also gave that suite its own `shell-tests` step, on the wrong belief
  that nothing ran it (only `tests/test-loop.sh` and the workflows were searched, not
  `tests/lib/`), so it ran twice per push; #198 removed the step.
  Not done: scenario cwd = checkout root is unpinned by a mutation, because the loop itself
  runs from that root and the two cannot be told apart from the outside. Sandboxing workers
  away from DIR and the holdout log is out of scope by design (same uid, see "Honest scope"
  below). The fingerprint does not follow a symlinked directory under DIR (it records the
  target). A scenario's leftover child that outlives a scenario which exited normally is not
  killed (only a cut-off scenario's group is). The supervisor and worker calls still use
  `loop-runner.sh`'s `_timeout`, which runs unbounded with no `timeout`/`gtimeout` (the
  scenario watchdog is holdout-only). The warning when the goal or `--context` file names
  the holdout is the item that follows (done, #200).
  StrongDM's software factory, via
  Phelps, *When AI writes all the code* (2026-10-10): "A test, stored in the codebase, can be
  lazily rewritten to match the code." Every `/loop` gate lives in the tree a worker can merge
  into. `loop_verify.sh` re-reads `verify_cmd` from the repo's CLAUDE.md on every iteration, and
  `loop-runner.sh` pastes the whole goal file into the supervisor prompt.
  M: `--holdout DIR`, refused if the directory is inside the toplevel. Each scenario is an
  executable run in the loop's checkout. A `node_holdout` runs after `node_verify` and joins the
  reconcile gate. Scenario names and paths never enter a prompt. Snapshot `verify_cmd` at
  pre-flight and warn if it changes.
  Honest scope: the worker runs as the same uid, so this makes the scenarios harder to rewrite,
  not impossible to rewrite.
- [x] 🔵 **`/loop --holdout`: warn when the goal or `--context` file names the holdout.** Both
  files are pasted into the supervisor prompt, so a holdout path written there defeats the
  counts-only context. Today only the `/loop` skill text forbids it (`prompt.md` Rules,
  SKILL.md "Honest scope"); nothing checks it at run time. S: in `holdout_validate`, grep the
  goal and `--context` files for the given and the physical DIR (and `~`-relative forms) and
  warn; scenario names are not searched, since a short name like `check` would fire on prose.
  Deferred from PR #189 (review 2026-11-06) to keep that PR to the gate itself.
  DONE 2026-11-06 (feat/loop-holdout-named-warning, #200): `holdout_warn_named` in
  `loop_holdout.sh`, called by `loop-runner.sh` right after `holdout_validate` (dry runs
  included), searches both files for DIR as given, its physical path and the `~/` form of
  each, only forms holding a `/`. A warning, not a refusal. `tests/test-loop-holdout.sh` case
  `named`: three forms warned about, a bare-name DIR plus its basename and a scenario name not;
  4 mutations, each red. The three positive cases fail on the old scripts.
- [x] 🔵 **Property tests and a FLAKY label.** Both halves DONE 2026-11-06 (below). Osmani, *Agentic Verification* (2026-10-14):
  "Example tests say what should happen; properties say what must not", and a retry-green test
  teaches the agent to retry. The tree has zero `hypothesis`/`@given`.
  `tests/test-loop-real.sh:4-12` says "re-run once; if it passes, discard it".
  M: pin `hypothesis` and add `orchestrator/tests/test_redact_properties.py` (no credential
  tail survives; idempotent). Its generator must insert separators, because the `redact.py`
  patterns are `\b`-anchored and fixed-length. Have `ci-local.py` rerun a failed step once and
  report a rerun-green as FLAKY, not green.
  - DONE 2026-11-06 (test/redact-properties): the property half. `hypothesis==6.170.14` pinned;
    `orchestrator/tests/test_redact_properties.py` reads redact.py's CLI output and checks that
    no 8-char run of a separator-delimited credential survives, and that a second pass changes
    and reports nothing — the second with no delimiting precondition, also searched over
    credentials glued with no separator. Shrunk counterexamples are pinned, and 21 searched
    mutations, two example-level ones (the label rule; a marker's end mapped by offset) and a
    negative control per property live in the file. Four real
    redact.py defects, fixed in the same PR (the first three found by its first runs, the fourth
    in review, by asking what the generators could not reach): overlapping matches dropped the wider one
    (a JWT around `-AKIA…` kept header and payload), env_secret re-matched its own marker
    (scrub-corrections reported it as a key), a trailing `\b` after a `-` class missed
    `AIza`+34+`-` and `sk-`+19+`-` entirely, and one read of the text was not a fixed point (a
    PEM inside an env value left the rest of the value in the clear, and a second pass — or the
    scrub — found the marker; an AKIA run glued to an AWS secret escaped the first pass).
    `scan()` now re-reads its own redaction, at most 4 reads. Both rules are in
    `configs/rules/tests.md`; `tests/test-loop-real.sh`'s flake policy now says FLAKY, not discard.
    Review round 2: the fixed-point helper's module-level `_Piece = tuple[...]` made redact.py
    fail to import on Python 3.8 (`--check` exited 1 on every input, so checks.sh would refuse
    every commit that adds a line); now `typing.Tuple`, and `test_redact.py` checks the file
    against a 3.8 floor (an AST check everywhere, a python3.8 run where one exists). The
    marker-mapping rule of the fixed point is pinned through main() and checked as a property.
  - [x] **DONE 2026-11-06 (feat/ci-local-flaky): `ci-local.py` reruns a failed step once and
    reports a rerun-green as FLAKY, not green.** Same command, env and directory; its job is not
    failed, the summary reads `FLAKY` (`PARTIAL` outranks it and still lists the flaky steps),
    `--json` carries `verdict: flaky` and `flaky[]` with the first attempt's exit code and
    output, a step red twice fails with the rerun's exit code and output, a step that hit the
    step timeout is not rerun, `--no-rerun` turns reruns off, and `--strict` exits 2 on FLAKY.
    `/green` investigates a flaky step and never counts it as fixed. Fixtures and 12 mutations
    in `tests/lib/ci-local-flaky.sh`, sourced by `tests/test-ci-local.sh`. Measured motivation:
    on a host at load ~80, one case of 206 in `tests/test-context-policy-install.sh` failed once
    and passed 206/206 on an immediate rerun, and the run said FAILED with no record of a flake.
    That flake's cause is fixed, not only labelled (#195): its slow-`claude` case bounded the
    wall time at 19 s against a fake answering at 20 s, and `apply` needed 28 s at that load.
    The fake now answers at 90 s and the bound is 80 s; 206/206 at load ~90.
    Same day, same host: a step that hits the step timeout is not rerun, and the pytest step
    took 1,914 s at load ~80 (528 s on a quieter run), so a plain run failed on the fixed 900 s
    timeout. #199 scales the default with the 1-minute load per CPU (900 s × 1 to 4) and prints
    the value and why; `--timeout N` still sets it.
  - Not changed, deliberately: `orchestrator/runtime_redaction.py` (dormant layer) has the same
    `AIza…{35}\b`, and `AIza`+34+`-` passes through it unmasked (checked by hand; its sequential
    substitution does mask the JWT pin).
  - Not changed, deliberately (outside this PR, none run by a hook): under python3.8 on
    2026-11-06, `configs/scripts/artifact-lint.py`, `resolve-goal-deps.py` and
    `scorecard_ledger.py` fail to import with the same `'type' object is not subscriptable`,
    and `erosion-trend.py` with `module 'ast' has no attribute 'Match'` (a 3.10 API an AST check
    cannot see). Decide the floor for skill-run scripts before extending the check to them.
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
- [x] 🔵 **`memory-sync.sh` commits at write time only under `~/.claude/projects`.** It
  matches `^$HOME/.claude/projects/[^/]+/memory/`, so a session running under
  `CLAUDE_CONFIG_DIR` (a `~/.claude-profiles/*` account) writes its project memory
  under `$CLAUDE_CONFIG_DIR/projects`, and that edit is not pushed when it is written.
  It is late, not lost: the next sync-push from any trigger (`git add -A`) or the
  linker's status-based commit at the next session start picks it up.
  S: match every projects dir the linker scans (`$CLAUDE_CONFIG_DIR/projects`,
  `~/.claude-profiles/*/projects`), with a `tests/test-hooks.sh` case per dir.
  Found reviewing PR #188 (2026-11-06).
  DONE 2026-11-06 (fix/memory-sync-profile-dirs, #197): `is_project_memory` checks the three
  projects dirs the linker scans, for Write/Edit and for the memory gates, and the Bash
  pattern matches `~/.claude-profiles/<p>/projects/<slug>/memory` and
  `$CLAUDE_CONFIG_DIR/projects/<slug>/memory`. `tests/test-hooks.sh` gains a case per dir,
  two that must not push (beside `memory/`, and one level too deep), and a mutation that
  drops the profile dirs. The three positive cases fail on the old hook.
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

- [x] 🔴 **`sync-health.sh` cannot see a wedged store.** It checks the config file,
  the symlinks, `SYNC_DIR` and the memory-conflict file — and reported "1 project
  memory conflict" at every start while the store itself had been unmergeable for
  33 days. Add, one line each at SessionStart: unmerged paths (`git ls-files -u`),
  a leftover `autostash` stash, days since the last commit by this host, the
  REFUSED streak in `.sync-conflicts.log`, and commits behind the remote. Test in
  `tests/test-hooks.sh`: a fixture store wedged each of the five ways must produce
  the line, and a healthy one must not.
  DONE 2026-11-07 (#208): five SessionStart checks, one stdout line each — unmerged
  paths, a leftover `autostash`, days since this host's last store commit
  (`CLADE_SYNC_STALE_DAYS`), the REFUSED streak in `.sync-conflicts.log`, commits
  behind/ahead of the remote — in `tests/test-sync-health.sh` (its own suite rather than
  `test-hooks.sh`). Implemented by Kimi K3.1 Pro (max effort) in its own worktree;
  verified independently by Claude (re-run suites, red proof, mutations).
- [x] 🟠 **The marker guard scans files the store will never commit.** `*.corrupt.*`
  and `skills/.trash/` are ignored in the live store's hand-made `.gitignore`; no
  script writes that file (`sync-setup.sh` writes only `.gitattributes`,
  `configs/scripts/sync-setup.sh:124`). Make `sync-setup.sh` generate a `.gitignore`
  carrying both entries, or have `sync-push.sh` ensure those lines before its
  marker scan, so a fresh machine does not recreate the wedge. Better:
  `correction-detector.sh`'s stats.json self-heal should write its `.corrupt`
  backup under the runtime dir (`configs/hooks/lib/runtime-dir.sh`), never into a
  synced directory.
  DONE 2026-11-07 (#205): `sync-setup.sh` writes the store `.gitignore`, `sync-push.sh`
  heals missing lines before its marker scan, and `correction-detector.sh` writes its
  `.corrupt` backup under the runtime dir; `tests/test-sync-store.sh`. #214 (2026-11-08)
  completed the default set for a store created from scratch: one definition in
  `configs/scripts/sync-store-heal.sh` (the live store's eight patterns,
  `corrections/history.jsonl` among them) that `sync-setup.sh` and `sync-push.sh` both
  source; an already-tracked `history.jsonl` is reported, never untracked automatically.
  Implemented by Kimi K3.1 Pro (max effort) in its own worktree; verified independently
  by Claude (re-run suites, red proof, mutations).
- [x] 🟠 **`memory-sync.sh` has no circuit breaker.** Its only push backoff is the
  24 h per-topic cooldown (`memory/.sync-cooldown.json`): it has other gates at
  `configs/hooks/memory-sync.sh:87-140`, but no circuit breaker after a REFUSED
  push. Writes to `corrections/`, `hooks/` and `skills/` bypass the topic gate
  entirely. A wedged store therefore cost 4,954 failing spawns in 30 days. After a
  REFUSED, skip pushes for a window and let sync-health carry the message.
  DONE 2026-11-07 (#207): `sync-push.sh` records `<epoch> <count> <reason>` in
  `~/.claude/.sync-push-backoff`; `memory-sync.sh` skips for a window that starts at 30
  min and doubles to 24 h, then admits one probe; success clears it;
  `tests/test-memory-sync-breaker.sh`. #213 (2026-11-08): `sync-health.sh` prints an
  active or expired backoff with its reason, count and resume time plus a fix hint, from
  one shared parser in `configs/hooks/lib/sync-push-backoff.sh`. Implemented by Kimi K3.1
  Pro (max effort) in its own worktree; verified independently by Claude (re-run suites,
  red proof, mutations).
- [x] 🟠 **Project memory is keyed by path, so one repository on two machines is two
  memories.** aries writes `projects-memory/projects-Clade`, the Mac
  `shenxingy-Clade`; `sync-link-projects.sh` derives the key from the path under
  `$HOME` and reports the other machine's key as "no top-level project named X
  here". A memory written on one machine never loads on the other — the reason the
  memory is synced at all. Key by repository identity (`git remote get-url origin`,
  normalised; path as the fallback), record one `.project-path` per host, and
  migrate the legacy pairs; `tests/test-sync-link-projects.sh` gains the two-path
  case.
  DONE 2026-11-08 (#209): a repository root with an origin is keyed `repo-` plus its
  encoded, normalised origin URL (no origin: the path key, unchanged), with one
  `.project-paths` line per host and checkout, union-merged across hosts; a legacy
  path-keyed entry is copied once into the new key and keeps a `.migrated-to` marker. The dry run's one conflict was two checkouts of one repository on aries: the
  owner retired the stale one (archived first), and its 9 memories were merged by hand
  into the live checkout's key. The re-run dry run planned 15 migrations and 0
  conflicts and changed no state. The real run made the same 15 migrations and then
  reported 5 link conflicts the dry run had not predicted (follow-up below). Implemented by Kimi K3.1 Pro (max effort) in its own
  worktree; verified independently by Claude (re-run suites, red proof, mutations).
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

- [x] 🟡 **Memory has no staleness signal.** A file carries `modified`, nothing marks
  it stale when its subject changed; 9 of the 29 Clade memories were last touched
  before 2026-10. Research this week: DreamBench-SWE (arXiv:2608.20664) — "a memory
  system can harm the agent when it retrieves a similar but stale fact"; the
  anchored-memory scheme in openai/codex#12567 (a memory names the files it depends
  on and `check` marks it ⚠STALE once they change in a commit); Memcurrency (IEEE,
  decay / refresh / conflict candidates). Proposal, cheapest first: an optional
  `anchors:` list (paths or a commit) in the frontmatter, a SessionStart pass that
  appends ⚠STALE to the MEMORY.md line of any memory whose anchor changed, and a
  monthly review list of unanchored memories older than N days. The channel is
  worth it: of 593 main-thread sessions in 30 days, 163 read a memory file beyond
  the auto-loaded index and 126 wrote one (most-read file: 22 reads).
  RE-MEASURED 2026-11-09 with profile symlinks deduplicated (`transcripts.py`, main
  thread, 30 days): 135 of 463 sessions read a topic file and 102 wrote one. The
  593 / 163 / 126 above could not be re-derived; quote the new figures.
  DONE 2026-11-08 (#211): optional `anchors:` (paths, globs, `commit:` baseline) in a
  memory's frontmatter; `memory-staleness.sh` (SessionStart, read-only, 2 s budget)
  prints a "Memory staleness" list beside the index rather than rewriting the synced
  MEMORY.md; `memory-staleness.py --review` lists unanchored memories older than 60 days;
  `tests/test-memory-staleness.sh`. Silent until memories declare anchors. Implemented by
  Kimi K3.1 Pro (max effort) in its own worktree; verified independently by Claude
  (re-run suites, red proof, mutations).
- [x] 🟡 **Watch the native index cap.** Claude Code loads MEMORY.md as the first 200
  lines or 25 KB (docs, memory.md). After today's merge docforensics is 92 lines /
  16.3 KB and product 61 lines / 17.6 KB — 70% of the byte cap, with one-line
  entries that run to 300 bytes. Add the two numbers to `sync-health.sh`'s output
  (or a check in `sync-link-projects.sh`) at 80% of either cap, so the tail is
  never dropped silently.
  DONE 2026-11-07 (#208): `sync-health.sh` warns at 80% of 200 lines or 25 KB
  (`CLADE_SYNC_MEMORY_LINE_CAP`, `CLADE_SYNC_MEMORY_BYTE_CAP`,
  `CLADE_SYNC_MEMORY_WARN_PERCENT`). Implemented by Kimi K3.1 Pro (max effort) in its own
  worktree; verified independently by Claude (re-run suites, red proof, mutations).
  CORRECTED 2026-11-09 (#227): "25 KB" is 25,000
  characters in 2.1.283 (`Z3=25000`, the trimmed string's length), not 25 × 1,024 bytes;
  the byte-cap default is now 25000.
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

**Open — TODO.md and the research intake:**

- [x] 🟡 **The "Next TODO" line is the first unchecked line in file order.** Today that
  is "Validate the new browser project/task flow with representative GUI users"
  (`TODO.md:103`, the dormant GUI, needs the owner), injected into every session by
  `session-context.sh:182`. The TODO.md on `radar/2026-11-02` (unmerged) reframed it
  and carries the trust-region note (arXiv:2610.38867: an instruction in a README
  or TODO is followed 2.6x more often than in code). Pick by priority marker and
  skip owner-only sections, or drop the line: a backlog is not a task. The census
  before this section was added was 2,989 lines, 89 open / 190 done; the file is
  organised by sweep date — the opposite failure of the field, where 78 of 85
  committed plan files (91.8%) are written once and never revised (study relayed
  2026-08-09).
  DONE 2026-11-07 (#204): `session-context.sh` picks 🔴 > 🟠 > 🟡 > 🔵 in one awk pass and
  skips owner-only sections and items; `tests/test-session-context.sh`. Implemented by
  Kimi K3.1 Pro (max effort) in its own worktree; verified independently by Claude
  (re-run suites, red proof, mutations).
- [x] 🟠 **Radar review debt compounds.** radar/2026-10-26 (15 files, +525/−51) and
  radar/2026-11-02 (13 files, +258/−17) are unreviewed and now conflict with main
  (`tests/test-hooks.sh`, `tests/test-correction-pairing.sh`;
  `tests/test-radar-cron.sh`); the 11-09 run adds a third. Their TODO follow-ups
  (+111/−2 on `radar/2026-10-26`, including TRACE and its 57.5% figure; +68/−0 on
  `radar/2026-11-02`, including the Next-TODO fix and 2.6x trust-region note) never
  reached main. Either review-and-land weekly as an agent task (the sweep's own
  message says "read with git log -p, then land via PR or delete"), or have
  `radar-cron.sh` rebase its open branches before each run and open a draft PR.
  PARTLY DONE 2026-11-07 (#206): `radar-cron.sh` probes each open radar branch with `git
  merge-tree`, rebases a clean one that fell behind in a throwaway worktree, and records
  a conflicting one; session start shows each branch's state. No draft PR (radar stays
  local). Still open: `radar/2026-10-26` and `radar/2026-11-02` conflict with main
  (re-checked 2026-11-07) and their content has not been reviewed.
  2026-11-16: four branches are open.
  - Three conflict with main by `git merge-tree`: `radar/2026-10-26`,
    `radar/2026-11-02` and `radar/2026-11-09`. All three conflict in TODO.md, and
    `11-09` also in `plugins/clade/.codex-plugin/plugin.json`.
  - `radar/2026-11-16` merges cleanly.
  - The 11-16 sweep ranks this the largest standing problem. The fixes these
    branches carry still show as live friction in its Lane D table: the zsh
    `=====`/NOMATCH traps, the rm guard's false fires and the pkill self-kill guard.
  - The attention-pass PR edits `tests/test-radar-cron.sh`, which `11-02` also
    touches.
  DONE 2026-11-17 for all four branches. Each change was ported onto current
  `main` as its own PR, with the suites run, a red phase or mutation for every
  guard, and a full local gate per head:
  - #247 compaction framing and subagent guards;
  - #248 revert-detector shapes;
  - #249 two live catastrophic-rm bypasses, found reviewing `11-09`;
  - #250 session-context and skill-suggest line breaks;
  - #251 error-aware, once-per-thread failure hints;
  - #252 stop-check blocker scoping;
  - #253 the radar delivered-text pass and `NO DIGEST`;
  - #254 the rm depth exemption, with nine bypasses closed in review;
  - #256 the pkill tail;
  - #255 the compute skill's two sections;
  - this PR, the TODO follow-ups.

  Not landed: the PreCompact prompt-hook removal (owner decision, under the
  2026-10-26 follow-ups). Review found three things the sweeps' reports did not
  show:
  - the 11-02 sweep's `NO DIGEST` test failed against its own fix, because it
    reused a date an earlier section had given a digest;
  - its line-break fix broke three existing assertions that expected the
    literal `\n`;
  - the depth exemption had nine ways through it.

  Unrun branch code is a draft, not a fix.
- [x] 🟡 **Session start spends its budget on archaeology.** `commit-archeology.sh`
  timed out on 41 of 153 starts (27%, 15 s timeout); `session-context.sh` on 4 of
  162. `--inject` runs the 60-day scan on a stale-cache start, not on every start;
  the cache is 24 h (`configs/scripts/commit-archeology.sh:9-15`). Measure that
  cost and replace or supplement the age-based cache with a per-HEAD cache, or cut
  the window.
  DONE 2026-11-07 (#210, #212, #215): `--inject` prints the cached lesson at once and
  refreshes a stale cache in a detached process under a per-repository lock, keyed on
  HEAD through a `.head` sidecar; `tests/test-commit-archeology.sh`. Hosted Shell Tests
  then double-scanned: the runner is Ubuntu 26.04, whose default `mkdir` (uutils 0.10.0)
  reports a lost race as success, so two callers both took the `mkdir` lock. #215
  (Claude, 2026-11-08) claims the lock with an O_EXCL pid file instead (same runner: 0 of
  25 runs failed, against 17 of 25 on main). #212's skip of an already-scanned HEAD and
  #215's 30 s grace period for a forking `setsid` stay as hardening.

## 2026-11-08 follow-ups from verifying the 2026-11-07 fleet

Non-blocking findings from Claude's verification of the Kimi K3.1 Pro fleet
(#204-#215). Every merged PR went in without them (#209 is still open for the
owner); none is a regression on main.

- [x] 🟡 **A lock directory without a pid file is never reclaimed** (#210, #215).
  `commit-archeology.sh` leaves a pid-less lock to its "in-flight owner", so a
  caller killed between `mkdir` and its pid write blocks refreshes for that
  repository until the runtime dir is cleared. Apply #215's 30 s grace period
  to a pid-less lock too.
  Done 2026-11-25 (#271): reclaimed after the same 30 s grace, and judged
  again under the reclaim mutex.
- [x] 🟡 **The detached archaeology scan has no time bound** (#210). A hung `git`
  keeps the refresher alive, so the lock is never stale and no later session
  refreshes that repository.
  Done 2026-11-25 (#271): a watchdog ends the scan's process group after
  `COMMIT_ARCH_SCAN_TIMEOUT` (default 600 s) and releases the lock.
- [x] 🟡 **A failed `merge -X ours` is left in progress** (#207). The tests also
  wait 0.3 s for background work; make them event-driven.
  Done 2026-11-25 (#272): aborted when `MERGE_HEAD` exists
  (`merge-abort-failed` if the abort fails); the breaker suite waits for the
  detached push to exit instead of 0.3 s.
- [x] 🔵 **Under bash 3.2, `set -e` plus `source <missing> 2>/dev/null || true`
  exits the shell** (found in #272). bash 5.2 survives it. `memory-sync.sh` and
  `sync-health.sh` use that line under `set -e`, so on macOS a missing `lib/`
  aborts them. The breaker case "a missing backoff library cannot abort
  memory-sync" fails under bash 3.2.57 on main too (a Linux container, not a
  Mac). `[ -r "$f" ] && source "$f"` survives there.
  Done 2026-11-26 (#288): six sites in five scripts (`sync-push.sh`,
  `sync-setup.sh` and `fleet-install.sh` too) turn errexit off around the source;
  `tests/lib/source-shape.sh` pins the shape. The suggested `[ -r ] && source` was not
  used: it still aborts when the file exists but fails.
- [ ] 🟡 **The privacy notice for a tracked `history.jsonl` is invisible** (#214).
  It goes only to `~/.claude/.sync-conflicts.log`, and `sync-health.sh` surfaces
  only REFUSED lines from that file, so no session start shows it.
- [x] 🔵 **Next-TODO selection edge cases** (#204): a column-0 `#` inside a fenced
  block ends an owner section early; the inline owner check reads only an item's
  first line; the markers are listed in two places.
  Done 2026-11-25 (#279): a fenced block is code, an item is its whole body
  up to where CommonMark ends it, and each list is written once. The
  differences from CommonMark it keeps are listed in the PR. On this
  repository's TODO.md the old and new hooks pick the same item. The one
  open item it newly skipped (the task-eta survival model, whose wrapped
  "(owner: only what is needed)" is an attribution) is ticked here (#275).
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
- [x] 🔵 **Backoff test mirrors** (#213): the expected local-time strings are
  computed with the hook's own formula (the epochs are fixed, so only rendering
  is mirrored); a timestamp with a leading zero parses as octal (predates #213,
  shared with memory-sync's parser).
  Done 2026-11-26 (#291): both halves. Each field is read with `10#`
  (a prior count of `09` had made sync-push commit conflict markers and exit 0), and
  the mirrored formula is gone: the expected strings are literals under fixed POSIX
  zones (`TZ=UTC`, `XYZ-8`, `ABC+5`).
- [x] 🟡 **`sync-link-projects.sh --dry-run` misses link conflicts its own
  migrations cause** (#209). On aries the dry run planned 15 migrations and 0
  conflicts; the real run made the same 15 and then reported 5 link conflicts,
  because one project's links pointed at a different legacy key than the one it
  migrated. The dry run never creates the new key, so its link pass cannot see that
  key claim the project. Have the dry run's link pass treat planned migrations as
  done, and add a dry/real parity case with two legacy keys for one project.
  Done 2026-11-25 (#273): the dry run notes each skipped write that later
  passes read, and a `dryrun` section runs dry and real on the same fixtures.
  On aries, main and the branch print the same dry run (70 lines, 0
  conflicts).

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

- [x] 🔵 **`init-profile` is misclassified claude-only.** The scanner reads "the
  SessionStart hook will inject" as the Claude hook lifecycle. Under Kimi,
  `session-context.sh` is wired on the first UserPromptSubmit instead (#232), and it
  loads `.claude/PROJECT_PROFILE.md` the same way. So the skill works there and is
  needlessly hidden from the model. Fix: treat a SessionStart context injection that
  Kimi delivers through `--once-per-session` as adapted. Keep `iloop` claude-only:
  its Stop hook is not wired in Kimi, and Kimi allows one Stop continuation per turn.
  Done 2026-11-26 (#301): as proposed, for hooks Kimi delivers
  `--once-per-session` (`session-context.sh` only); `iloop` stays claude-only.
- [ ] 🔵 **`stop-check.sh` under headless `kimi -p` workers.** Kimi's single Stop
  continuation could nudge a dispatched worker to commit despite a "do not commit"
  brief. Not observed in the Kimi worker runs of 2026-11-12. Candidate: return early
  under `CLADE_WORKER_TASK_ID`, as `correction-detector.sh` already does.
- [x] 🔵 **Kimi hook matchers are unanchored regexes** (`matchHooks.ts`), so
  `Edit|Write` also matches any tool whose name contains either word. That is
  harmless with today's built-ins. Anchor as `^(Edit|Write)$` after confirming
  matchHooks applies the pattern unchanged.
  Done 2026-11-26 (#290): confirmed in Kimi 2.7.3
  (`new RegExp(pattern).test(value)`, where `Edit|Write` also selected
  `mcp__notes__Write`). `install.sh` writes every non-empty matcher as `^(…)$` and
  rewrites an older unanchored Clade entry in place.
- [x] 🔵 **`--once-per-session` sentinels accumulate** in the runtime dir, one per
  Kimi session, and nothing removes them. `session-end-cleanup.sh` is already wired on
  SessionEnd and could delete its own session's sentinel.
  Done 2026-11-25 (#274).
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

- [x] 🟡 **Owner decision: relocate, don't delete, the two gate-pinned blocks of
  CLAUDE.md.** The CI checklist (24,569 chars) and the dormant orchestrator's
  architecture map (Orchestrator Layer plus Key File Map, 12,191 chars) are 40.5%
  of the 90,726-char project file that every Clade session loads. Anthropic's
  `/doctor` cuts "architecture overviews", arXiv:2602.11988 found repository
  overviews "are not helpful", and OpenAI keeps AGENTS.md as "the table of
  contents" with `docs/` as the system of record. Proposal: move both blocks
  verbatim to `docs/`, leave one pointer line each, and retarget every gate that
  reads them: `check-ci-checklist.py` (its `CLAUDE_MD` constant and the prose job
  counts), `check-arch-map.py` (`--doc`), and the three judge-diversity pins in
  `check-asserted-numbers.py`; `check-runnable-paths.py` already scans `docs/`.
  Acceptance: every gate green against the new location, each moved paragraph
  present verbatim in `docs/` (diff-checked), project CLAUDE.md about 54k chars.
  DONE 2026-11-16, after the owner said to go with the recommendation:
  - The CI section is now `docs/ci-gates.md` and the map is
    `docs/orchestrator-architecture.md`. CLAUDE.md went from 91,149 to 54,777
    chars and keeps a short pointer to each.
  - The three gates, the judge-diversity pins and
    `test_documented_detector_score_is_derived` read the new files.
    `check-arch-map.py` now fails when the map is missing; before, a missing doc
    passed silently.
  - Two moved lines changed, both self-references. Checklist item 9 names the
    map's new file. A stale `check-ci-checklist.py:67-74` now names the comment
    it meant.
  - Not measured: whether sessions behave differently without the two blocks.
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
- [x] 🔵 **No uninstall.** `uninstall.sh` mentions neither Codex nor Kimi, so it
  leaves the ten groups and `~/.codex/clade-hooks/` in place, and the Kimi
  `[[hooks]]` entries too. Rollback today is by hand: delete the groups whose
  command starts with `"$HOME/.codex/clade-hooks/decision-to-codex.sh"`.
  Done 2026-11-26 (#298): `codex-hooks-merge.py --remove` takes
  Clade's handlers out of `~/.codex/hooks.json` and each profile's own copy, the adapter
  directory goes once nothing names it, and Kimi's Clade `[[hooks]]` tables are removed.
  Untouched: `config.toml` and Codex trust; a user handler whose trust key moves is named.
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

- [x] 🟠 **Upgrade Claude Code from 2.1.283 (npm latest 2.1.326).**
  `DISABLE_AUTOUPDATER=1` is set in both profiles' settings, so the pin is
  deliberate. The pass found three reasons to lift it:
  - 2.1.317 asks before a web or shell tool call sends the account email.
    Claude Code issue 107757 (1,616 HN points) reports users' emails reaching
    third parties in User-Agent headers. 2.1.323 refuses a shell command that
    holds the email and a User-Agent, and 2.1.325 extends the check to scripts,
    file writes, web fetches and MCP calls.
    It has happened on the author's host. A one-off scan of 7,575 transcripts
    from the 30 days to 2026-11-16 found two curl calls that put the account
    email into the User-Agent, both on 2026-10-30. Each went to a public site
    whose access policy asks for a contact address. Neither call asked first.
  - 2.1.318 adds `CLAUDE_CODE_DISABLE_AGENT_PROGRESS_SUMMARIES`. A third-party gist
    (flamerix-ai, tested on 2.1.257–2.1.317) estimates the background-agent status
    summaries at ~15–20% of tokens. Not measured here: those requests are not
    written to the transcripts.
  - 2.1.323 passes `agent_id` to compaction hooks, which the fix on
    `radar/2026-11-16` needs. That branch also queues four re-checks for after the
    upgrade.
  Done 2026-11-26 (no PR): Claude Code on the author's host moved from 2.1.283 to
  2.1.331 on 2026-11-23; `DISABLE_AUTOUPDATER=1` is still set in every profile. The
  re-checks the upgrade queued ran in #289.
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

- [x] 🟠 **Review and land `radar/2026-10-26`.** Landed 2026-11-17 with every suite
  run and each guard mutated: the compaction framing in #247 (with the 11-16
  subagent guard), the failure-hint dedupe in #251 (with the 11-09 error-aware
  hints), the revert-detector shapes in #248. The PreCompact `prompt` hook removal
  was NOT landed: it deletes a shipped hook, and the owner asked for nothing to be
  deleted during the harness-weight work (2026-11-14). It is an owner decision,
  queued as its own item below. As written by the sweep, four changes, each with
  tests that fail on the old code, by hand-trace (not run):
  - **The compaction note no longer passes a backlog off as the task.** 25 of
    25 post-compaction restores (2026-09-18 → 10-26) recorded no task — nothing
    writes `current-task.md` — and 19 offered open TODO items under "your task
    state … resume from it rather than re-deriving intent from the summary".
    `pre-compact.sh` now says "(none recorded …)" and labels the TODO list
    backlog; `post-compact-reinject.sh` and `session-context.sh` frame such a
    snapshot as orientation that the summary and the user's latest message
    outrank, and keep "resume" for a snapshot that records a task. Tests:
    `test-post-compact-reinject.sh` §7 runs the real producer (the old fixture
    held a Current Task the producer never writes); `test-session-context.sh`.
    Field rhyme: "momentum" (Anthropic, 2026-10-23).
  - **The PreCompact `prompt` hook is removed.** `precompact-state-save` asked
    a prompt hook — a single-turn evaluation with no tools — to "use the Write
    tool"; 0 of 25 restores carried its schema. `install.sh` replaces `.hooks`
    wholesale, so the removal reaches installed settings. Guard in
    `test-hooks.sh`.
  - **`post-tool-use-failure.sh` sends each hint once per thread.** 1,788
    hints in 2026-10-20 → 10-26, 731k chars, 845 (47%) byte-identical to one
    the same session+agent already had. Keyed on `session_id` + `agent_id`
    under `lib/runtime-dir.sh`; fails open. Its first test (`test-hooks.sh`).
  - **`revert-detector.sh`: three shapes that rejected nothing.** An
    index-only `git restore --staged` writes no record (37 records 2026-09-02
    → 10-26, 34 filed `paths`, one naming 14 files); a redirect or `tee` into
    the reverted path is a probe (the 🔵 under 2026-10-19); a diff the command
    saved and applied elsewhere is a probe (2026-10-21, the week's only
    `repeat:true`). `test-correction-pairing.sh` §3j, §3k, four §8 mutations.
  After merge: `./install.sh`; live proof is the next compaction's restore
  reading "No task was recorded", and no new `history.jsonl` record for a bare
  `git restore --staged`.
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
- [x] 🟡 **The rm guards read flags and operands after the LAST `rm` word.**
  Fixed in #249 (2026-11-17), in all six sites, beside a second hole found in the
  same review: `DANGEROUS_TILDE` missed `~>/dev/null` and `(rm -rf ~)`, and the shell
  side missed `${HOME}`. Both guardians refused none of `rm -rf / rm`,
  `rm -rf ~ /tmp/rm/x` or `rm -rf ~>/dev/null` before it (payload probes, never run).
  As queued:
  `sed -E 's/^.*\brm\b//'` and Python's `re.sub(r"^.*\brm\b", …)` are greedy, so in
  `rm -rf ~ /tmp/build-rm` the text after the trailing `-rm` is empty: no `-r`, no
  `-f`, ALLOW in both guardians (read from the code, not run). Any operand ending in
  `-rm`, `.rm` or `/rm` hides the real flags. Fix in all six extraction sites
  (`rm_scan_flags`, the unresolved-target loop, `rm_operands`; `_recursive_force`,
  `_delete_targets`, `_rm_operands`) by taking the FIRST `rm`, with BLOCK cases in
  `tests/test-pre-tool-guardian.sh` through `assert_both`.
- [x] 🔵 **`pre-tool-guardian.sh` is at 1,499 of 1,500 lines.** The depth exemption
  went to `configs/hooks/lib/rm-targets.sh` to fit. #249 reached exactly 1,500;
  #254 condensed one comment to bring it to 1,496. Split the guardian (the rm block
  and the force-push walk are natural seams) before the next rule lands.
  Done 2026-11-26 (#286): see the item below.
- [x] 🔵 **Re-measure the subagent-wait warning after the fleet passes 2.1.318.**
  2.1.318 (2026-11-04): "background subagents … move a shell command to the
  background after 3 minutes on all providers, so the prompt cache doesn't expire".
  That is the native form of the 270 s warning in `pre-tool-guardian.sh`. aries runs
  2.1.283. Once it upgrades, replay Workflow-subagent Bash calls; if no foreground
  call outlives 270 s, retire the rule under its own retire-when.
  Done 2026-11-26 (#289): the 2.1.318 move does not reach Workflow
  subagents. Of 20,493 foreground Bash calls in 587 Workflow-subagent transcripts on
  2.1.331, 103 ran 270 s or more, and all 118 moves to the background came at the
  call's own timeout. The warning stays.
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

- [x] 🟠 **A subagent's compaction got the main project's task snapshot.**
  Built on `radar/2026-11-16`, unrun; landed with tests run in #247 (2026-11-17). `post-compact-reinject.sh` ignored
  `agent_id`, so a compacting subagent was told to "resume" from the project's
  commits, status and TODO backlog, and the main thread's rule sentinel was
  cleared. 167 retained subagent transcripts on aries (2026-10-26 → 11-16, 149
  of them Workflow agents) received that restore as hook context, each right
  after the subagent's own compaction boundary. The hook now exits silently for a
  subagent after clearing only that subagent's sentinel. It recognises one by
  `agent_id`, which Claude Code passes from 2.1.323, or by a `transcript_path`
  under `subagents/` (unverified on older versions). Tests:
  `tests/test-post-compact-reinject.sh` §2b, red against the old hook by
  reading.
- [ ] 🟠 **Radar branches go stale on TODO.md within a week.** `radar/2026-10-26`,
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
- [x] 🟡 **`pre-compact.sh` still runs for a subagent's compaction.** Fixed in
  #247 (2026-11-17) with the `agent_id` / `transcript_path` exit below. It
  rewrites the project's `compact-state.md` and refreshes its mtime. That keeps
  `session-context.sh`'s two-hour "resume" window open for new sessions on a
  snapshot no main-thread compaction wrote. Apply the same `agent_id` /
  `transcript_path` test there. Not edited here: `pre-compact.sh` is in
  `radar/2026-10-26`'s conflict list.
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
- [x] 🔵 **Re-check four Claude Code changes after the upgrade from 2.1.283.**
  - 2.1.323 passes `agent_id` to post-compaction hooks; the fix above depends on
    it.
  - 2.1.323: "a tool's permission check fails with an error after a
    `PreToolUse` hook returned 'allow': Claude Code now decides the call as if
    no hook had answered". Check `pre-tool-guardian.sh`'s rewrite path against
    it.
  - 2.1.325: "scheduled tasks and `/loop` … ask before running a skill that
    declares `allowed-tools` or hooks". `radar-cron.sh` runs `claude -p`, not
    a scheduled task; confirm it is unaffected.
  - 2.1.323: "the context window assumed for a model ID that Claude Code
    doesn't recognize" moves from 200K to 1M. Check the context policy's
    `autoCompactWindow` reasoning against it.
  Done 2026-11-26 (#289): all four hold or do not apply. Subagent
  compactions reach the subagent branch (0 of 48 got the project restore); the
  guardian's rewrite carries no `permissionDecision`; `radar-cron.sh` is system cron
  running `claude -p`, and /radar declares no `allowed-tools` or hooks; every model
  ID in use is known to 2.1.331. Not raised: `verified_through_cc_version` (still
  2.1.283; § 2026-11-26 sweep follow-ups).

## 2026-11-17 radar-landing follow-ups

Found while porting and landing the four radar branches (#247-#256 and this PR).

- [x] 🟠 **`ci-local.py` runs a workflow's `npm install -g` against the host's
  global npm.** The "Validate Plugin Manifest" job's "Install Claude Code CLI"
  step installs `@anthropic-ai/claude-code` globally. Two gates running at once
  on one host raced in that directory: one failed with npm `ENOTEMPTY`
  (2026-11-17, the first gate of #251). Worse, a local gate rewrites the user's
  own installed CLI. The landing used a wrapper that pointed `NPM_CONFIG_PREFIX`
  and `npm_config_cache` at a per-gate directory and put its `bin` first on
  `PATH`. `ci-local.py` should do that itself for every step, so that a local
  gate never mutates host-global package state. Acceptance: two concurrent runs
  on one host both pass, and the global prefix's mtime is unchanged.
  Done 2026-11-25 (#278): every job gets its own empty npm global prefix,
  its bins first on PATH. Two concurrent runs of "Validate Plugin Manifest"
  both passed and left the host prefix's mtime and size unchanged. Still
  outside it: a prefix the workflow names, `sudo npm install -g`,
  `npm config set prefix`, and a step that loads nvm (which refuses the
  variable; it runs without it, listed under `no_npm_prefix`).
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
- [x] 🟡 **The catastrophic-rm guard over-blocks `rm` inside a hyphenated word.**
  `\brm\b` and `(^|[^A-Za-z0-9_])rm([^A-Za-z0-9_]|$)` both treat a hyphen as a
  word boundary. So a command that only names a branch like `fix/x-rm-first-word`,
  together with any `-r`/`-f`-looking token and a home path, reads as a recursive
  delete. It was hit live while landing #249, and the branch was renamed to get
  past it. Over-blocking is the safe direction, so this is friction, not a hole.
  Candidate: require the word to be at a command position, the start of a
  statement or after `sudo`/`command`/`env`, or a path ending `/rm`. Every
  bypass case in `tests/test-pre-tool-guardian.sh` must stay blocked.
  Done 2026-12-09 (#421): the guardian reads `x-rm` as another word, and every
  bypass case in `tests/test-pre-tool-guardian.sh` stays blocked.
- [x] 🔵 **`pre-tool-guardian.sh` is at 1,496 of 1,500 lines again** after #254.
  The next guard will not fit. Split the rm section, `rm_scan_flags`, the
  named-path patterns and the unresolved-target loop, into
  `configs/hooks/lib/` next to `rm-targets.sh`, before it is needed rather
  than in the middle of a fix.
  Done 2026-11-26 (#286): the rm rules moved to `lib/rm-guard.sh` and
  the force-push walk to `lib/force-push-walk.sh`, byte for byte; the hook is 726
  lines. A missing or empty lib refuses any `rm` command, or any command that may
  push, naming the file; later rules still run.

## 2026-11-19 task-ETA and bottleneck follow-ups

From [docs/research/2026-11-19-cc-eta-and-bottlenecks.md](docs/research/2026-11-19-cc-eta-and-bottlenecks.md).
The owner asked for a time-remaining estimate and where the time goes. Measured
on 1,137 human-started episodes (450 main-thread transcripts, five profiles,
2026-10-16..11-20): 74.3% of episode wall is background wait between turns.
A model-written ETA is ruled out (no clock; its estimates add little beyond a
base rate), so the estimate goes on the statusline as a range.

- [x] 🟠 **Statusline task-ETA segment** — #259 and #260, merged 2026-11-20:
  task elapsed, the job waited on, a Monitor's bound, the line fitted to
  `COLUMNS`; `install.sh` sets `statusLine.refreshInterval: 10` unless the user
  set one. The remaining-time band left the line on 2026-11-23.
- [x] 🟠 **The three knob trials — owner decided not to run them, 2026-11-23.**
  "我不希望影响到cc自己的实力，再来一轮，自动选择effort我认为是智力的体现": the
  Workflow-size and default-effort trials would buy speed with capability, and
  the owner settled on "不要过于追求时间" — a task with a hard limit gets a
  budget stated in the conversation (`configs/CLAUDE.md` § Autonomy). Closed
  with them: committing the time decomposer as an instrument (the trials were
  its only consumer; the research copy stays in the run's scratch directory)
  and tracing why 39% of main-thread Opus 5.5 calls ran at `max` (a
  precondition of the effort trial; the effort choice is the model's). The
  third trial, `stop-check.sh` warning instead of blocking, is a hook, not the
  model's judgement, and was not raised again; re-open it on its own evidence.
- [x] 🟡 **`commit-archeology.sh` hit its 15 s SessionStart timeout 26 times
  in 181 recorded starts** (main thread, 30 d). A timed-out SessionStart hook
  delivers nothing and delays the first turn. Profile it on the largest repo
  and cache or bound its git walk.
  Closed 2026-11-26 (no PR): not reproducible, already fixed by #210, #212 and #215.
  On the author's host, 0 of 90 SessionStart runs of `commit-archeology.sh` since
  2026-11-08 timed out (p90 766 ms, max 1,223 ms).
- [x] 🔵 **Progress on the status line — owner decided against, 2026-11-23**
  ("不要过于追求时间"; the line keeps "只保留有必要保留的信息"). Closed with it: the
  native task list as a step N/M display (`CLAUDE_CODE_ENABLE_TODO_TOOLS=1`),
  live Workflow progress from the run's phases or journal (agents done /
  started), a countdown for a bare `sleep N` job, and a ledger of ETA misses
  (the line prints no band to re-check). A hard time limit is stated as a budget
  in the conversation instead.
- [x] 🔵 **A per-transcript offset cache for the tail reader.** One transcript
  of 40 took 182 ms against a 150 ms budget (the status line's deadline is 1 s,
  so it still renders); cache the latest episode's start offset per transcript.
  Done 2026-12-08 (#406): a per-transcript tail cache, so each status-line call
  reads only what was appended since the last; the caps land on line boundaries.
- [x] 🔵 **Delete the survival model from `task-eta.py`, or stop the status line
  loading it.** Since 2026-11-23 the line prints no band (owner: only what is
  needed), so the fit, its daily detached refit (6.3 s on 450 transcripts, once
  per config dir), the `O_EXCL` lock and the lookup serve `--json` alone. Each
  status-line call still loads the model, and a corrupt one blanks the segment.
  Kept in the trim PR because `tests/test-statusline-eta.sh` suites 2, 4 and 5
  and three of its mutations drive the refit through the status line; deleting
  it means moving or dropping those, and the research note's `--json` band.
  Done 2026-11-25 (#275): stopped loading it. Only `--json` reads and refits
  the model.
- [x] 🔵 **Kimi and Codex footers drop the `git:(branch)` label** — 2026-11-23,
  owner: the trim "应该适用于cx kimi". `kimi_usage.py`, `codex_usage.py` and the
  Codex fork's formatter print the branch in red with no label, as the Claude
  Code line has since 2026-11-20. Stock Codex runs no custom footer command; its
  native items read `Clade · main · weekly 71% left`. Neither footer fits
  `COLUMNS` (Kimi gives its command no pane width) or shows task time.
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

## 2026-11-23 Codex profile follow-ups

- [x] 🟡 **Codex profiles with their own files miss Clade's hooks and agents.**
  `install.sh` writes `~/.codex` only, and since 2026-11-23 also refreshes the
  instruction block in each `~/.codex-profiles/*/AGENTS.md` that is a file of
  its own. Nothing else reaches such a profile. On the author's host the
  daily-use profile's `hooks.json` (last written 2026-10-28) carried 1 hook
  command against 4 in `~/.codex/hooks.json`, missing `decision-to-codex.sh`,
  so the Clade hook wirings never run under it. Decide whether `install.sh`
  merges hooks into every profile (`codex-hooks-merge.py` per target) or
  links each profile's `hooks.json` to `~/.codex`, as the linked profiles
  already do for `config.toml` and `AGENTS.md`.
  Done 2026-11-26 (#287): merge, not link. Each profile's own
  `hooks.json` and `agents/` get the rule `~/.codex` gets, and are created where Codex
  has used the profile as its home; Clade never writes through a link.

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
- [x] 🔵 **`check-skill-listing.py` counts Clade skills only.** It reports 149
  skills and 36,784 chars against 40,000, but the real 2.1.331 listing, with plugin
  and built-in skills, was 55,059 chars in the session whose make-up was read,
  17,779 of them plugin skills the gate leaves out (up to 59,405 across 20
  sessions). Add a mode that reads the newest transcript's `skill_listing`
  attachment.
  Done 2026-12-09 (#416): `--transcript` reads a session's `skill_listing`
  attachment and reports the listing by source, its spend beyond the reserve and
  fit per budget; it exits 1 when a Clade description is dropped without a
  name-only override. Unverified: the truncation marker on a real transcript
  (none has one).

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
- [x] 🔵 **`codex-orchestrate`'s resume and version notes are stale.** Its
  `prompt.md` was checked against codex-cli 0.167.0. Codex 0.169.0 (pull 60041)
  keeps project config and MCP servers off for `codex exec` in untrusted
  directories, and 0.172.0 (pull 62194) restores the sandbox, working directory
  and roots on `exec resume`, so both listed gotchas are wrong or partly wrong.
  Re-run the skill's checks on 0.172 and update the version line and the gotchas.
  No trust note is needed: on 0.172.0 a linked worktree at a sibling path
  inherited its main repository's trust.
  Done 2026-12-08 (#390): resume and cancel re-checked on codex-cli 0.172.0
  (from the implementer's report, not a live run here). The resume notes now say
  the working directory and sandbox are restored and `-c` still is not; cancel
  signals every session under the wrapper. The macOS `pgrep -s` cancel gap
  predates it and is not fixed.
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

- [x] 🟡 **Nothing checks whether the path-scoped rules' facts are still true.**
  The re-measure's step 2, `check-asserted-numbers.py`, inventories numbers and
  cannot judge truth. Inside `configs/rules/` it flags only `measured-claims.md`'s
  two quoted examples of unreproducible numbers, and it misses `detector.md`'s "0
  of 825" and `measured-claims.md`'s "43%". List each rule's facts beside the
  command that re-derives them; the script's `DERIVED_BY` map is the place, once
  its patterns are widened. Rule violations were not scored either: delivery is
  not adherence.
  Done 2026-12-08 (#399), the facts half: inside `configs/rules/` every percent
  and spelled count needs a `RULE_FACTS` row in `check-asserted-numbers.py`
  (derived, underived with its source, or quoted); `--rules` prints the ledger
  and `--derive` re-runs the two derivations. Not attempted: scoring whether
  sessions follow the rules.
- [ ] 🔵 **Probe whether a Workflow agent with `isolation: "worktree"` gets
  user-level rules natively.** Changelog 2.1.161 fixed Workflow agents spawned that
  way. At a recount, 887 of 1,296 hook deliveries on 2.1.331 were in hand-made
  worktrees outside the session's primary directory, where the native loader does
  not fire. If isolation loads them natively, it is the one path by which the
  native loader could take over most of the hook's work. Untested; one probe in a
  git repository settles it.

**Guardian** (found in this batch's reviews, 2026-11-26)

- [x] 🟡 **A large command can outlast the guardian's timeout.** With a push in the
  command, the force-push walk (`configs/hooks/lib/force-push-walk.sh`, and its
  Python mirror `plugins/clade/hooks/pre_tool_guardian.py`) is quadratic in command
  length: 0.3 s at 131 KB, 2.7 s at 524 KB, 5.9 s at 786 KB, 10.3 s at 1 MB. The rm
  rules fork `grep`/`tr` for each `rm` statement, about 12 ms each (800 short
  statements, 29 KB, took 9.7 s), and `rm-targets.sh` is quadratic on one operand
  over 100 KB (13.6 s on 143,000 chars). A run past the timeout (15 s since
  #289) is a refusal under `onFailure: "block"` on 2.1.295 and later,
  and a pass on older CLIs. Latent: no Bash call in the author's transcripts over 30
  days exceeded 128 KiB (largest 60,166 bytes).
  Done 2026-12-09 (#421): a long command is read whole for `grep -q`, the cut
  after `pkill` is linear, and the large-command cases use 3 MiB and run under
  mawk where it is installed. Linux only: on macOS's BSD awk the force-push walk
  still takes over 15 s (item below).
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

- [x] 🔵 **`tests/test-ensure-dev-server.sh` used fixed ports, so two runs on
  one host shared servers.** Four gates on one host made one FLAKY: its cold
  start found another run's server on 4501 and reported `STATUS=reused`. The
  race case's process count also passed on zero servers (`-le 2` only). Done
  (#303): a free port per case per run, refused if it already
  answers, and a lower bound of one server. Two concurrent copies failed 5 of
  6 rounds before and 0 of 6 after.
- [x] 🟠 **`tests/test-hooks.sh` is over the 1,500-line cap on main, so
  `test_conventions.py` fails there.** Two squash merges of this batch, each under
  the cap on its own base, added up: the file was 1,495 lines after
  #288 and 1,503 after #289 (`git show <sha>:tests/test-hooks.sh
  | wc -l`). Seen running `test_conventions.py` on this closing branch, which does not
  touch the file. Split it by suite into a second file; never add it to
  `LINE_LIMIT_EXCEPTIONS`, which is for upstream-synced code.
  Done 2026-11-26 (#297): its worker-checkpoint cases moved
  verbatim into `tests/test-worker-checkpoint.sh`, and main's merge into that
  branch took `tests/test-hooks.sh` to 1,390 lines. Main was red on this gate
  from #289 until then: each head was gated on its own base, which
  cannot see two merges adding up.
- [x] 🔵 **`ci-local.py --clean-home` keeps PATH, but Python's user site follows
  HOME.** A `pip install --user` tool on PATH (for example `~/.local/bin/mypy`)
  crashes with `ModuleNotFoundError` under the clean HOME, and
  `tests/test-post-edit-check.sh` then fails 4 cases on a host that has one (seen
  2026-11-26; a host without one passes). The bundled resolve-eval fixtures failed
  the same way (#285). Either keep the real user site
  (`PYTHONUSERBASE`) or have the suite treat a tool that cannot import as absent.
  Done 2026-12-08 (#401): `--clean-home` keeps the real `PYTHONUSERBASE`, so a
  `pip --user` tool on PATH still imports.
- [x] 🔵 **Generated-text leftovers in the Codex plugin.** `regen-codex-plugin.py`
  copies a skill's resource files verbatim, so `delivery/surfaces/claude-code.md`
  reaches the plugin unadapted while the SKILL.md that lists it is adapted; decide
  whether the plugin should ship it at all. `retro`'s text still says `--tokens`
  gives "the host's Codex tokens", but `outcome-scorecard.py --tokens` counts Claude
  Code tokens. `review`'s description routes PR reviews to "the CC built-in", which
  Codex cannot reach. #299 left the last two on purpose: text that names
  only Claude Code, and a routing judgement call.
  Done 2026-12-08 (#409): `retro` no longer claims Codex tokens, `review` no
  longer routes Codex to the CC built-in, and shipping every surface overlay
  verbatim is a pinned decision.
- [ ] 🔵 **The Codex plugin's `+codex.<stamp>` was not refreshed after its
  generated content changed.** `plugins/clade/.codex-plugin/plugin.json` reads
  `0.3.1+codex.20261208224433`, and generated plugin skills changed after that
  (#404's artifact-lint, #409's leftovers). The stamp busts the Codex plugin
  cache, so installed plugins may keep the old text. Refresh it, and consider
  having `regen-codex-plugin.py --check` fail when generated content changed
  under an unchanged stamp.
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
- [x] 🔵 **`uninstall.sh` writes the fixed path `/tmp/claude-settings-clean.json`.**
  Concurrent runs race on it, and per-user scratch belongs under
  `configs/hooks/lib/runtime-dir.sh` or a `mktemp` beside the target. Found
  reviewing #298. Done (#304): a `mktemp`
  beside the target, written back through the file so its mode and a link
  survive; the alias block's `sed -i`, which BSD sed rejects, went the same
  way, and a `settings.json` jq cannot parse no longer ends the run.
  `tests/test-uninstall.sh`.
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

- [x] 🟡 **Nothing records the work in flight.** This file is 4,689 lines in 41
  sections, with 160 open and 244 done items, grouped by the session that filed
  each item, not by status. `PROGRESS.md`'s newest entry is 2026-11-07, while
  #284-#309 merged by 2026-11-27. The pre-compact snapshot of 2026-11-28 recorded
  "(none recorded)" as the task. So what is in flight can be answered only from
  `git log` and open PRs. OpenAI's harness repository keeps
  `docs/exec-plans/active/` apart from `completed/`. Anthropic's long-running
  harness has the agent read a progress file at the start of every session.
  Proposed: a short `## Now` block at the top of this file (the current goal,
  the open PRs and branches, the next three items), rewritten at each merge and
  handoff. It would be the only TODO text the session hooks inject.
  **Done 2026-11-28** (#311, and this repository's own `docs/NOW.md`).
  A repository keeps `docs/NOW.md` (or `NOW.md`): pointers to the work in
  flight, the decisions it waits on and the holds in force, injected at session
  start and carried through a compaction. A separate file won over a `## Now`
  block here because the hooks inject it whole, within 2,000 bytes, and it
  carries no checkboxes, so this file stays the one list of open items.
- [x] 🟡 **The two session hooks inject different "next" items, and one of them
  picks the oldest.** `configs/hooks/pre-compact.sh:61` takes the first ten
  `- [ ]` lines in file order. On 2026-11-28 those were:
  - two GUI-trial items;
  - four from "Active execution program — reconciled 2026-07-28";
  - three Tech Debt items;
  - one Codex-cache item.

  At least four of the ten are in the orchestrator layer, which
  `docs/layers.json` marks dormant. `configs/hooks/session-context.sh:213-289`
  picks by priority marker instead (today the 🟠 correction-pairing item) and
  prints it as "Next TODO:" with no backlog label. Proposed: both hooks read the
  Now block. Failing that, both should use the one priority picker and skip
  sections in a dormant layer.
  **Done 2026-11-28** (#311). `pre-compact.sh` carries `docs/NOW.md` and
  names this file once, as backlog. `session-context.sh` labels its pick
  `Next TODO (backlog, not the current task):`.
- [x] 🔵 **The next-TODO pick can still land in a dormant layer.** Left over from
  the item above: `session-context.sh` picks by priority marker across the
  whole file, so the backlog line can name an item in a layer
  `docs/layers.json` marks dormant. It is labelled as backlog now. Skipping
  dormant sections would make the pick useful as well.
  Done 2026-12-09 (#417): the pick reads `docs/layers.json` and skips a section
  whose heading names a dormant layer, its path or the word dormant, and an item
  naming only dormant paths.
- [ ] 🔵 **`tests/test-session-context.sh` is at 1,474 of 1,500 lines** after
  #417. Move a section to `tests/lib/`, as #418 did for
  `test-correction-pairing.sh`, before the next case is needed.
- [ ] 🔵 **Done items and stale section titles are back in this file.** The
  2026-09-02 move to `docs/archive/TODO-completed-phases.md` was a one-off.
  Nothing repeats it, and 244 `[x]` items are inline again. TODO.md:139 still
  calls a section reconciled on 2026-07-28 "Active". `BRAINSTORM.md` already
  archives its resolved entries, and this file could do the same on a schedule.
  It could also group open items by surface (cli, dormant orchestrator, needs
  the owner) rather than by filing date.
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
- [x] 🔵 **`docs/` has no index, and two plans carry no status.** The folder holds
  97 Markdown files and 28,096 lines, with no `docs/README.md`. Neither
  `docs/goals/align-elites.md` ("Approved plan (2026-06-12)") nor
  `docs/plans/2026-03-01-portfolio-mode.md` (Phase 10, done by this file's
  "Phases 3 through 14 … are complete") has a status line, as
  `IMPLEMENTATION_PLAN.md` does. `BRAINSTORM.md:3` points at a `GOALS.md` that
  does not exist. Proposed:
  - a `docs/README.md` that marks each doc current, reference or history;
  - rule 2 of `check-roadmap-authority.py` (each document states its role)
    extended to `docs/plans/` and `docs/goals/`.
  Done 2026-12-08 (#391): `docs/README.md` indexes `docs/`;
  `check-roadmap-authority.py` holds `docs/plans/` and `docs/goals/` to rule 2
  and requires the index to link every `docs/` entry; both plans gained role
  lines, and `BRAINSTORM.md` points at TODO.md.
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
- [x] 🔵 **`check-ci-checklist.py` misses a suite left out of item 12's loop.**
  It counts a suite the shell jobs run as documented when `docs/ci-gates.md`
  names its file anywhere. Removing `ci-local-parallel` from the hand-run loop
  under item 12 still passed the check, because the jobs-at-once paragraph
  names `tests/test-ci-local-parallel.sh`. This predates #313. Fix: read the
  loop's list and compare it with the suites the shell jobs run.
  Done 2026-12-08 (#395): the check compares item 12's loop with the suites the
  shell-test jobs run, so dropping one from the loop fails even when prose
  elsewhere names its file.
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
- [x] 🔵 **Ten more suites call a bare `timeout`, which a stock Mac lacks.**
  macOS ships neither `timeout` nor Homebrew's `gtimeout`. Stock
  `tests/test-worktree-env.sh` failed 16 of 41 cases on macOS 26 that way, and
  passed 41 of 41 with a stand-in. The same suites without a `timeout`:
  `test-ask-while-live`, `test-ci-local`, `test-ci-local-parallel`,
  `test-hooks`, `test-loop`, `test-loop-args`, `test-pre-tool-guardian`,
  `test-rule-injector`, `test-seo-geo` and `test-worktree-env`. Not measured on a
  Mac except `test-worktree-env`. Fix: source `tests/lib/with-timeout.sh`, as
  `test-ensure-dev-server.sh` does. A suite that reads timeout's exit 124 needs
  care, because the perl fallback's killed command exits 142.
  Done 2026-12-09 (#424): the suites go through `with_timeout`, and
  `orchestrator/tests/test_with_timeout.py` fails on any new bare call; the
  calls it still allows are the open item below.
- [x] 🟡 **Record each head's `ci-local.py` gate where the PR paths can check
  it.** Without `--record`, `land-pr.py` reads `<git common dir>/clade-gate/<head
  sha>.json`, but `ci-local.py` saves nothing there, so `committer`,
  `/create-pr` or a hook cannot ask whether a head passed before it is pushed.
  Done 2026-12-09 (#420): every `ci-local.py` run saves its record there.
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

- [x] 🟠 **PR 2: the `快跑` entry points.** A skill for Claude Code, Codex and
  Kimi that turns one word plus the goal into a plan, runs `fast-run.py
  validate`, then `start`, and reports `status`. Regenerate the Codex plugin
  (`FORBIDDEN_NATIVE_TEXT`, `DECLARED_RESOURCES`). Replace the 3-agent fan-out
  cap and the "cross-vendor delegation is explicit-only" lines in
  `configs/CLAUDE.md`, `configs/CODEX_AGENTS.md` and `configs/KIMI_AGENTS.md`
  with a pointer to fast-run for write work.
  **Done 2026-11-28** (`feat/fast-run-entry`). `configs/skills/fast-run/` is the
  skill (`/fast-run`, `$clade:fast-run`, `/skill:fast-run`), with the plan
  format in its `references/planning.md`; the Codex plugin bundles the
  dispatcher, `ci-local.py` and `land-pr.py` beside it. Both rules stay and now
  point at fast-run: the three-agent cap still governs read-only fan-out inside
  a session, parallel writes go to fast-run, and saying `快跑` is the explicit
  request for workers from every installed runtime.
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
- [x] 🟠 **A base that fails the gate fails every task.** On 2026-11-30 the base
  itself failed the gate in two private repositories: a UI test in one, a
  browser test in the other.
  - In one, both tasks gated so far went red on that test, after 14 min 40 s
    and 18 min 29 s. One task's next worker showed that the test fails on the
    base too, and committed nothing. The owner stopped the run before the
    other task's worker finished.
  - In the other, four tasks' workers each found the same browser test failing
    outside their files, two of them on a clean checkout of the base, and
    blocked with `BLOCKED:`.
  - Each worker had to find the same fact on its own, one attempt at a time.
  - Agreed by the owner on 2026-11-30, and being built by a fast-run run on
    this repository (task `red-base`): when a gate fails, run the same gate
    once on the task's base commit. A head that fails exactly the steps the
    base fails is held, and the red base is reported once per run. A head
    that fails other steps goes back to its worker, told which steps fail on
    the base too. A merge in the run checks the base again and releases the
    tasks it fixed. Reading a `mainline-ci.py` record instead of running the
    gate on the base is left for later.
  **Done 2026-12-01 (#342)**, built by that run's task `red-base`, behind the
  new setting `check_base` (default true). The base is gated once per base
  commit per run. Each red base is reported once, however many tasks it
  holds, and a merge in the run gates the new tip and releases every held
  task whose steps pass there.
- [ ] 🔵 **The base check could read a `mainline-ci.py` record.** When a gate
  fails, fast-run gates the task's base commit itself (#342), which costs one
  full gate per red base. Where `mainline-ci.py` already holds a record of
  that exact tree, read its verdict and failed steps instead.
- [x] 🟡 **A task that fails some of its base's red steps, and nothing else, is
  sent back.** Found by a review of #342 on 2026-12-01; not seen in a run.
  - fast-run holds a task only when its failing steps equal the base's
    (`mine == theirs` in `base_resolve`, `configs/scripts/fast_run_base.py`).
    A task that fails a strict subset, because its change fixed the rest, goes
    back to a worker whose brief says every step it fails also fails on the
    base.
  - That worker can fix none of them, so it commits nothing and blocks with its
    report: one attempt and one report per task, the cost `check_base` exists
    to remove.
  - The CHANGELOG entry for #342 opens with "fail only what the base fails",
    the subset reading. Its body, the reference and the code say "exactly the
    same steps", as the owner agreed on 2026-11-30 (the item above).
  - **Owner:** hold on a subset too (`mine <= theirs`), or keep the exact
    match. Recommended: hold on a subset. A hold costs at most a delay: a merge
    that fixes the base, or an `unblock`, sends the task back, and its next
    gate shows any failure of its own. The exact match already holds a task
    whose own failure shares a step name with the base's, so a subset adds no
    new way to hide one.
  **Done 2026-12-01 (#354)**: the owner took the recommendation. `base_resolve`
  holds on `mine <= theirs`, and the red-base report names every step the base
  fails, not only the first held task's. Pinned by the self-test scenario
  `a_head_failing_part_of_its_base_red_is_held` and 2 new mutations.
- [x] 🟡 **A forge refusal (`land-pr.py` exit 18) blocks the task.** On
  2026-11-30, one repository's land command refused merges until a release
  slot was free. Four tasks there blocked after a green gate, and wait for
  `unblock`. Agreed by the owner on 2026-11-30, and being built by the same
  run (task `land-refused`): on exit 18, run the land again with the same gate
  record after a growing delay, and block only after `land_refused_minutes`.
  **Done 2026-12-01 (#331)**, built by that run's task `land-refused`.
- [ ] 🟡 **`fast-run.py abandon`.** A stopped run keeps holding its files
  against new runs' overlap check until it is resumed or its run directory is
  deleted by hand.
- [ ] 🟡 **fast-run pushes and opens a task's PR before it gates the head.**
  `start_gates` in `configs/scripts/fast_run_engine.py` calls `publish` before
  `launch_gate`, so each fast-run PR starts hosted CI on an ungated head, the
  cost the local-gate-first rule exists to avoid. Gate first; publish on a pass.
- [x] 🟡 **A scoped job can be measured by the dispatcher's own scope.** This
  was found by reading the code on 2026-12-01. It was not observed.
  - `job_usage()` keeps the first cgroup path it reads for a scoped job if that
    path ends in `.scope`.
  - The job's pid is `systemd-run --scope` itself. It sits in the dispatcher's
    cgroup until it moves itself into the new scope.
  - Under `systemd --user`, the normal path, the dispatcher's cgroup ends in
    `.service` and is ignored.
  - A dispatcher started with `--no-systemd` from a terminal runs in a `.scope`
    of its own. If it reads before the move, it measures its own CPU and memory
    as the worker's. The stall check reads that CPU time, and the memory peak
    feeds the estimate admission uses for the next job of that kind.
  - `job_lifecycle` in the self-test only checks that the path ends in
    `.scope`, so it cannot tell the two apart.
  - Fix: never accept the dispatcher's own cgroup as the job's. Test it by
    giving `job_cgroup` the parent's scope on its first read.
  **Done 2026-12-01**: `job_usage()` takes a scoped job's cgroup only once it
  differs from the dispatcher's own, whatever either is called. `job_lifecycle`
  checks it on any Linux with a job record whose pid is the self-test's own.
  On the old code that check fails wherever the self-test runs in a `.scope`
  (a tmux session, or `systemd-run --scope`), and passes under a `.service`,
  the one case the old code got right.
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

- [ ] 🟠 **W0.1 `context-census.py` per session.** Compactions per main session
  (buckets 0/1/2/3–5/6–10/11+, interactive and headless apart), session span,
  first-reply context, `/handoff` and `/pickup` uses, tool-result text by tool
  and Bash output by size and command. Self-test plus a mutation per guard.
  Done when it reproduces the frozen 2026-12-13 figures (176 interactive
  sessions, 1,813 compactions, 37 with 11 or more; 85.0% Bash) on the same
  transcripts. Goal § [W0](docs/goals/2026-12-13-harness-friction.md#w0--measure-first).
- [ ] 🟠 **W0.2 `workflow-scorecard.py --polls` across sessions, with one shared
  matcher.** Polls by kind, repeats of one target within 15 minutes, and the
  poll turns' processed tokens and share. The matcher is one module that W2.1's
  hook imports. Done when it reproduces 21,159 polls of 145,753 Bash calls,
  5,701 repeats and the 13.3% token share on the same transcripts.
- [ ] 🟡 **W0.3 Workflow script shape per run.** A `shape` field (pipeline only,
  `parallel()` only with one call or two or more, both, serial) read from the
  launching script, kept in the ledger, plus a weekly list of the 10 worst runs
  with the unit that ran alone. Done when the 479-run table in the goal
  reproduces. The ledger has had nothing appended since its seed (owner item
  "schedule the run ledger"), so the baseline row is written by hand.
- [ ] 🟠 **W1.1 `pre-compact.sh` prints compaction instructions.** It replaces
  the two HTML comments with the keep/drop block drafted in the goal (main
  thread only, under 2,000 characters). A test runs the real hook, and deleting
  the `echo` turns it red. Live check: 18 of the first 20 summaries state the
  goal and the delivery state. Goal § [W1](docs/goals/2026-12-13-harness-friction.md#w1--long-sessions-lose-state-at-compaction).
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
- [ ] 🟠 **W2.1 Wait-guard, warn mode.** A PreToolUse Bash hook for the main
  thread and headless workers, using W0.2's matcher. On a repeat of one target
  (a background task's `.output`, a log `tail`, `gh pr checks` or `gh run
  view`), or on a foreground `until`/`while … sleep` loop, it adds the matching
  alternative: wait for the notice, Monitor, or `land-pr.py` and mainline-ci.
  It keeps per-session state under the runtime directory and adds under 50 ms
  per call; it fails open. Subagents keep `pre-tool-guardian.sh`'s 270 s rule.
  Goal § [W2](docs/goals/2026-12-13-harness-friction.md#w2--agents-poll-instead-of-waiting-for-a-signal).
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
