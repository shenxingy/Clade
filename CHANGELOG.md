# Changelog

All notable Clade releases are documented here. The project follows semantic
versioning for the `clade-mcp` Python package and tagged public releases.

[中文](CHANGELOG.zh-CN.md)

## Unreleased

### Changed

- `.claude/pre-commit.sh`, which `committer` runs, checks a sixth generated surface: `mcp-package/skills/`, the copy of the skills `mcp-package/skills.list` names. It regenerates the copy into a scratch directory and compares, as the `Syntax Check` job's drift gate does. That takes a few seconds, so a commit runs it only when it stages `configs/skills/`, the list or the copy; with nothing staged, as in `merge-check.sh` or a run by hand, it always runs. A stale copy failed 1 of the 100 failed hosted runs from 2026-08-15 to 2026-11-28, and on 2026-11-28 a local gate, 8 minutes in.
- The NOW template says how concurrent sessions share the file: each changes only its own workstream's line, in its own branch, and a merge conflict there means two branches changed neighbouring lines, so both are kept. `docs/how-it-works.md` gives the measured merge behaviour.
- `check-roadmap-authority.py` holds `docs/NOW.md` to the rules of the other state documents: it states its role and carries no unchecked `- [ ]`, so it cannot become a second list of open work. The NOW template gains a "Needs a decision" table, and this repository keeps its own `docs/NOW.md`.
- Session start now separates current work from stale state.
  - **Current work.** A repository can keep a pointer file of what is in flight, `docs/NOW.md` (or `NOW.md` at its root; template `configs/templates/NOW.md`). `session-context.sh` injects it ahead of the backlog line, dated by its last commit; past 14 days unchanged, a note asks the session to confirm it. `pre-compact.sh` carries it in the compact snapshot in place of the first ten open TODO items. In a long TODO.md those were the ten oldest, and under `pipefail` the list often ended with a false "(none found)" (3 of 5 runs on this repository's TODO.md).
  - **Backlog label.** The backlog line now reads `Next TODO (backlog, not the current task):`.
  - **Stale checkout.** When the hook cannot pull a checkout up to its upstream, it prints `⚠ STALE CHECKOUT` with HEAD's date, the commit count and the first local changes, and asks the session to tell the user. A failed fast-forward is no longer announced as "Auto-pulled".
  - **Handoff.** A handoff is framed as a snapshot. Its header counts the commits landed since it was written. `/pickup` runs only when the request continues that work, and every PR and branch the handoff names is checked first; `/pickup` now checks them too. It used to say "Do NOT start new work until pickup completes". `/handoff` updates the NOW file's line when the repository keeps one.
  - **Codex.** The plugin's session hook injects the same file and a behind-upstream line, as of the last fetch (it never fetches).
  - **Why.** Measured 2026-11-28 in another repository. A session opened on a checkout 577 commits (four days) behind its upstream, and the only notice was "skipped auto-pull". It was also told to resume an 11-hour-old handoff first; the handoff called a PR open that had merged 97 minutes before the handoff was written.
- `land-pr.py` runs the repository's `.claude/merge-check.sh` on the merge result before it merges, and refuses with exit 22 when it fails. The check runs in a throwaway worktree of the tree `git merge-tree` wrote, with both parents, so it sees what neither side has alone; a repository without the script lands as before and the line says so. It is for whole-tree properties that two PRs, each green on its own head, break together: on 2026-11-26 three such pairs (`tests/test-hooks.sh` at 1,503 lines, `tests/test-kimi-hooks.sh` at 1,577, `configs/CLAUDE.md` 80 bytes over its ceiling) kept Clade's main red for 2 h 44 min, eleven pushes in a row. Clade's own script runs the five drift gates, `test_conventions.py` and `test_codex_plugin.py`, about 3 s; replayed on those three merges it refuses each, and it passes on today's main. A hung check is killed with its whole process group after `--merge-check-timeout` (600 s).
- `design-lint.py` is split at the 1,500-line cap, with no change in behaviour (#284). It was 1,489 lines, which left 11 for the next change. The source lane moves to `design_lint_source.py` (633 lines) and the five pieces both static lanes share to `design_lint_common.py` (98); `design-lint.py` keeps the CLI and the deck, render and html lanes (818). The CLI imports both modules from its own directory, and the Codex plugin's `artifact` skill now carries both, without which its copy would fail with `ModuleNotFoundError`.
- `pre-tool-guardian.sh` is split at the 1,500-line cap, and each part it loads fails closed (#286). The hook was 1,496 lines, so the next guard would not fit. The rm rules move to `hooks/lib/rm-guard.sh` and the force-push walk to `hooks/lib/force-push-walk.sh`, byte for byte, and the hook is now 726 lines. If a library is missing or defines nothing, a command with an `rm` word, or one that may push, is refused and the missing file is named; every later rule still runs. A command that cannot push no longer loads the force-push walk.
- `ci-local.py` runs a workflow's jobs at once, each in its own copy of the checkout, as a hosted run starts each job on a machine of its own: with a slot for every job, a gate takes about as long as its longest job instead of the sum of all of them. A shared tree would not do, because this repository's self-test mutations rewrite a script in place, run it and put it back. The copy is a `git clone --shared` of the checkout on the same branch name, with its upstream, the checkout's remotes and their tracking refs, its tracked changes, staged or not, and its untracked files that git does not ignore. Each copied job gets its own python env and, under `--clean-home`, its own HOME. All of them are removed when the run ends or is stopped, and a job's lines print together when it ends. `--jobs N` caps how many run at once (default: every job, up to half the CPUs). `--jobs 1`, a run with one job, and a checkout a copy cannot hold (not git, a subdirectory of one, submodules, Git LFS) run one job at a time in the checkout itself, as before. The record's `seconds` is now the run's wall clock, and `job_seconds`, `jobs_at_once`, `workspace` and `workspace_why` are new. `tests/test-ci-local-parallel.sh` pins it, and removing any of its 23 guards turns it red.
- `ci-local.py`'s default step timeout now follows the host's load while a step runs, not only at the start. It is rechecked every 30 s and only rises, so the load that jobs run at once add after the start, or another user's job starting halfway through a step, raises it instead of reading as a hang. A step that a passing spike slowed keeps the limit the spike called for. `--timeout N` still fixes the limit. A failure past a limit the load raised names both (`exceeded the …s step timeout, raised from …s with the host's load`). Three cases through `main()` in `tests/lib/ci-local-flaky.sh` pin it, and removing any of its six guards turns them red.
- The eight test suites that rerun themselves once per mutant share one dispatcher, `tests/lib/mutant-dispatch.sh`, which starts the next mutant as soon as any running one ends. Each suite carried its own copy of a loop that waited for the oldest running mutant, because bash 3.2 (the macOS bash) has no `wait -n`, so one slow mutant left the other slots idle. On a 32-core Linux host (2026-11-28) the eight took 818 s in all, against 947 s before: `tests/test-ci-local.sh`, the longest CI job's only suite, 417 s against 466 s, and `tests/test-sync-link-projects-remote.sh` 70 s against 97 s, with the same assertions passing. The dispatcher sees a mutant end through `kill -0`, because bash reaps a finished background job by itself and keeps its status for `wait`; that was measured on bash 3.2.57 and 5.2.21, for an exit code and a SIGKILL. `tests/test-mutant-dispatch.sh` pins it, and passes on both shells, its five mutations and no-op control included.
- `ci-local.py` exits 2 on PARTIAL, FLAKY or NOTHING RAN by default (#293). The report-only week (2026-11-06 to 11-13) is over, and `--no-strict` keeps the old exit 0. This repository's own local run could not take the flip: it was PARTIAL on 16 of the 16 runs where nothing failed (one host, 2026-11-26), always on the Sibling facts step, whose `${{ }}` expressions ci-local cannot evaluate. That step now reads `$GITHUB_EVENT_NAME` and `$GITHUB_BASE_REF`, and deepens the clone only when `HEAD~1` is missing, so it runs locally with no fetch. `mainline-ci.py` classes an exit 2 by its verdict (partial is green, flaky is flaky), so a partial main is not bisected as red.
- The status line no longer reads `task-eta.py`'s survival model (#275). Since the line stopped printing a band on 2026-11-23, `--json` was the model's only user. Each status-line call still opened the model file, and when the model was missing or a day old it started the detached refit (6.3 s on 450 transcripts). A corrupt model blanked the segment. Now only `--json` reads and refits the model, so the line prints the same whether the model is present, missing or corrupt.
- The Claude Code status line now fits its pane and carries only what a glance needs. Claude Code sets `COLUMNS` to the pane's width, and on a 29-column tmux split the old line showed `faceswap-platform-100 gi…` and never the task. The line now drops the least useful piece first (drop-in segments, the quota's reset time, a shortened branch, the job the task waits on, a shortened directory, the branch, the quota) and never the task's time. The `git:(…)` label is gone, and the task segment reads `25m` while busy, `20m workflow` while it waits on a Workflow, `12m monitor ≤8m left` under a Monitor's declared timeout, and nothing when idle: no `run`/`wait`/`idle` word, no job age and no remaining-time band. On a held-out week (2026-11-12..20, 221 tasks) that band was 8-28x wide, too wide to say whether to wait; `task-eta.py --json` still carries it.
- `/artifact` pages now lead with what their owner needs, and `artifact-lint.py` checks it. The first block under the headline is the lead (`id="bottom-line"`): the bottom line, then what the owner must do or decide, or "Nothing needed from you."; bylines, provenance and version notes move to the foot. Work-log headers are ordered Human TODO · Blockers · Now · Goal (was Goal · Now · Human TODO · Blockers). The lint gains `lead` (FAIL) when no lead sits within 100 units of the headline (about 100 English words or 200 Chinese characters; text in navigation, contents bars and other hidden elements does not count, and a headline that itself carries the ask is the lead), or when a work-log puts Goal or Now before Human TODO; and `lead-ask` (WARN) when the lead says nothing the owner must do or decide. Both apply to every page except a declared `reference` or `landing`: argued pages, work-logs, undeclared pages, and pages that declare a type the lint does not know. The `deck` WARN now looks for the abstract under the lead: the lead's own paragraphs, inside the lead block or opening with `Bottom line:` / `Needs you:`, are not the deck and no longer use up the places it is looked for in; a `tldr` section or a `TL;DR` heading is the lead, so it no longer stands in for the deck either. A FAIL sets the exit code, so a page that passed before can now fail: all five of this repository's own `docs/artifacts/` pages fail `lead`, and two of them had no FAIL before. Measured before the change on 54 recent pages of one internal artifact hub, judged by two independent reviewers from phone and desktop screenshots: both passed 1 of 54. The `/artifact` first-screen review now returns NEEDS_REVISION when the phone's first screen alone does not say what the owner must do or decide.
- `/radar` now also ranks what practitioners upvoted, not only what its queries can phrase. Its sweep step gains an attention pass. Eight Hacker News queries through `hn.algolia.com`'s `search_by_date` return the newest stories above 150 points. The pass keeps those about coding agents, their tools and security, and model releases, diffs each against the ledger, and reports how many the ledger already held. On 2026-11-16 the ledger held 8 of 40 such stories from the preceding 30 days, and that morning's sweep had missed three Claude Code security reports at 1,616, 1,014 and 627 points; `docs/research/2026-11-16-attention-pass.md` lists the 40. `tests/test-radar-cron.sh` now fails when the skill names a host that the unattended run's WebFetch allowlist does not grant.
- The Kimi Code footer and `/codex-usage` print the branch in red with no `git:(…)` label, as the Claude Code status line has since #260; `/codex-usage`'s compact view also gains the missing space before the pace (`xingyushen main -9% (6d)`, was `xingyushen git:(main)-9% (6d)`). `codex-usage setup` and `kimi-usage setup` now write through a symlinked `config.toml` / `tui.toml` instead of replacing the link with a detached copy, which had cut a Codex profile off from its shared config.
- Kimi Code now gets Clade's engineering rules and two native role agents. Until now `install.sh` merged only the vendor-neutral `configs/AGENTS.md` into `~/.kimi-code/AGENTS.md`, so Kimi alone of the three runtimes was never told how to verify, deliver, commit with `committer`, run `ci-local.py` or delegate. It now merges `configs/KIMI_AGENTS.md`, adapted the way `configs/CODEX_AGENTS.md` is for Codex: the same sections, Kimi's own tool names and permission modes, and nothing that needs Claude-only machinery (Workflow, ScheduleWakeup, Monitor, Artifact). `~/.agents/AGENTS.md` keeps the canonical text. `configs/kimi-agents/` gains `clade-explorer` (read-only discovery; Kimi enforces its tools allowlist, so it cannot call Edit, Write or Bash) and `clade-implementer` (the bounded-implementer contract, verifier read-only). Both declare an empty `subagents` list, which Kimi 2.6.0 enforces as no recursive delegation, and neither names a model, so Kimi's own subagent binding applies. `test_native_delegation_agents.py` holds the Kimi implementer to the same contract sentences as the Claude and Codex ones and checks the instructions file against Codex's section list. Implemented by Kimi K3.1 Pro (max effort); verified by Claude (suites re-run, six guard mutations each red).
- Kimi Code now runs twelve Clade hook wirings instead of one. `configs/kimi-hooks/decision-to-kimi.sh` runs each Claude-style hook unmodified and translates both directions of a protocol that matches Claude Code's in event names only (read in the Kimi 2.6.0 bundle): Kimi sends `prompt` as an array of content parts, names the Edit/Write path argument `path`, and ignores `additionalContext`, `updatedInput` and `systemMessage`; it injects context only from UserPromptSubmit, discards SessionStart results, and runs PostToolUse fire-and-forget. Ported: the dangerous-command guardian, linter-config guard, secret note, correction detector, edit-shadow and revert detectors (the revert detector moves to PostToolUse, so it adds no latency to every Bash call), session baseline/cleanup, stop-check, memory-sync, and session context, delivered once per Kimi session on the first prompt because Kimi drops SessionStart output. `install.sh` wires them from one declarative list, keyed on event, matcher and command, so a machine holding the old guardian line ends with the twelve and no duplicate. The other 27 wirings are not ported, each for a reason recorded with its Kimi source location in the new `docs/kimi.md` matrix (no Workflow tool, one Stop continuation per turn, fire-and-forget PostToolUse context, no prompt-type hooks, no Notification producer). `correction-detector.sh` and `revert-detector.sh` keep the underscore of Kimi's `session_<uuid>` ids. `tests/test-kimi-hooks.sh` (74 cases, 41 red against the old tree) feeds Kimi-shaped input through the exact command `install.sh` writes. Implemented by Kimi K3.1 Pro (max effort); verified by Claude (suites re-run, six adapter mutations each red).
- Codex CLI now gets ten Clade hook wirings beside the plugin's two. Until now only the plugin's session context and destructive-command guard ran under Codex; the correction pipeline, secret note, linter-config guard, stop-check and memory-sync ran under Claude Code and Kimi but never under Codex. `configs/codex-hooks/decision-to-codex.sh` runs each Claude-style hook unmodified and translates what Codex 0.169.0 does differently (read in its `rust-v0.169.0` source). Codex edits files through one `apply_patch` call that carries the raw patch, so the adapter runs the hook once per file as an Edit or Write call with an absolute path. A delete becomes an Edit with empty strings, a move puts both paths in front of the hook, and any deny wins. A PreToolUse deny needs a non-empty reason and Codex has no `ask`, so the adapter supplies a reason and turns `ask` into a deny. Ported: linter-config guard, secret note, correction detector, edit-shadow and revert detectors, session baseline and cleanup, stop-check (Codex's Stop input carries `stop_hook_active`) and memory-sync. The guardian and session context stay with the plugin's Python ports, so neither runs twice. `install.sh` appends the wirings to `~/.codex/hooks.json` after the user's own groups, so the indices behind existing trust keys do not move. A re-install that adds nothing leaves the file byte-identical. Invalid JSON, a wrong-typed `hooks` or no Python leaves it untouched and prints one warning. It never writes trust state: the new hooks stay inactive until the owner reviews them in the Codex TUI with `/hooks`. The other 27 wirings are not ported; the new `docs/codex.md` matrix records each one's reason and Codex source location. `tests/test-codex-hooks.sh` (90 cases, 84 red against the old tree) feeds Codex-shaped input through the exact command `install.sh` writes. It also removes 18 adapter guards and 9 merger guards one at a time and requires each removal to turn it red. Implemented by Kimi K3.1 Pro (max effort); verified by Claude (Codex claims checked against source). Two adapter mutations survived the first suite, because its adapter override was overwritten by its own reinstall. The review fixed the override and added 15 cases.
- `configs/scripts/kimi-skill-compat.py` reports which Clade skills need adapting, or cannot run, under Kimi Code. It is a static scan of each skill's `SKILL.md`, `prompt.md`, `references/` and `scripts/`, and every rule names the Kimi 2.6.0 source fact it rests on. A skill is **native** (no Claude-specific primitive), **adapted** (only primitives with a Kimi equivalent, e.g. `TodoWrite` → `TodoList`, `WebFetch` → `FetchURL`, `Task` → `Agent`), **degraded** (a primitive with no Kimi equivalent, used only behind an "if available", optional or fallback guard) or **claude-only** (such a primitive used without a guard, for example Workflow or `claude -p`). Mentions in front matter, comments or prose comparing the runtimes are not uses. On this tree: 114 native, 13 adapted, 6 degraded and 15 claude-only of 148. Report-only and stdlib-only, with `--json`, `--skill NAME` and `--self-test`; its 53 mutations live in `orchestrator/tests/can_fire/kimi_skill_compat.py`. Implemented by Kimi K3.1 Pro (max effort); verified by Claude (the Kimi source facts re-read in the 2.6.0 bundle; every mutation turns the self-test red in the can-fire suite).
- Kimi no longer offers its model the skills that need Claude-only machinery. Until now `install.sh` pointed Kimi's `extra_skill_dirs` straight at `~/.claude/skills`, so Kimi listed all 148 skills, including the 15 built on Workflow, `claude -p`, Claude hooks or `context: fork`, which cannot work there. `install.sh` now takes the claude-only list from `kimi-skill-compat.py --json` (the entry above). Kimi skill discovery now uses `~/.kimi-code/clade-skills`, a Clade-owned view that leaves Claude's synced skill store byte-identical. Ordinary and unknown user skills are linked; claude-only skills get flagged copies with supporting files linked and existing disable settings preserved. `extra_skill_dirs` is inserted or migrated only for the canonical one-line Clade value, while quoted, multi-line, nested, custom, or ambiguous root values stay byte-identical; Python 3.11+ validates the original and updated TOML plus every unrelated key/table before writing. Missing or unclosed front matter omits only the affected claude-only skill without a traceback or stale view entry, matching Kimi's requirement for `name` and `description` in `catalog/parser.ts::parseSkillText`. Implemented by Kimi K3.1 Pro (max effort); verified by Claude (two reproduced defects fixed, a multi-line `extra_skill_dirs` that became a duplicate key and broke config.toml, and a missing front matter that left a claude-only skill visible; the `parseSkillText` reading confirmed in the 2.6.0 bundle; reviewer mutations red, including a native→claude-only transition that otherwise wrote through the view's symlink into the source skill).
- Kimi's standing instructions now map the Claude Code names a Clade skill uses to Kimi's own tools (`TodoWrite` → `TodoList`, `WebFetch` → `FetchURL`, `Task` → `Agent`, `${CLAUDE_SKILL_DIR}` → `${KIMI_SKILL_DIR}`, and seven more), in a short subsection of `configs/KIMI_AGENTS.md`. A test holds that list equal to the mapped rules of `kimi-skill-compat.py`, so the two cannot drift. The install summary now counts the Clade hooks wired in `~/.kimi-code/config.toml` (12) instead of the adapter files in `~/.kimi-code/hooks/` (2). `docs/kimi.md` documents the agents and records the live post-install run. In that run, the first prompt carried session context, the guardian and linter-config denies fired, and an ordinary write went through. Every subagent call under `kimi -p` timed out at once, a Kimi print-mode defect. The remaining follow-ups are in `TODO.md`.
- Subagents work under `kimi -p` again. Kimi 2.6.0's print mode fills an unset `subagent.timeoutMs` with 0, and its Agent tool arms `setTimeout` with that 0, so every Agent call failed at once with "Agent timed out after 0 hours". `install.sh` now writes Kimi's own default, `[subagent] timeout_ms = 7200000`, which interactive Kimi already uses and print mode no longer overrides. Under `kimi -p` this caps a subagent at two hours, where print mode intended no limit; a larger `timeout_ms` raises it. Swarm is left alone because its runner treats 0 as no timer. A value the user already set is never touched, in any TOML spelling (quoted or dotted keys, inline tables). A config the line scan cannot read safely is skipped with one message: an unclosed string or array, a root dotted `subagent` key, or a file that does not parse. With Python 3.11+ the original and the new file are both parsed, and every other value must be unchanged before it is written. `tests/test-kimi-hooks.sh` grows from 74 to 113 cases. Implemented by Kimi K3.1 Pro (max effort) over two rounds; verified by Claude. Claude reproduced the four round-1 shapes that left `config.toml` unparseable or silently changed a string, and confirmed the swarm reading in the 2.6.0 bundle. Claude also added the bracket-depth guard, so an array element such as `["a"]` is not read as a table header, and its three mutations each turn the suite red.

- The global template's Workflow rules now tell the lead to name each agent's own sub-directory in its brief. Every agent of a Workflow run shares one session scratchpad, and agents pick conventional names themselves: over 560 multi-agent runs on the author's host (2026-10-08 → 11-09), 24 had agents alive at the same time writing one path, 10 lanes of one run wrote `crawl.py` within 30 seconds, and two PR-opening agents read another PR's body back from a shared `pr-body.md`. No wrong PR was confirmed; the agents caught both near-misses themselves. This is the one-writer-per-page finding of Anthropic's "The components of agent memory" (2026-11-06), where agents overwriting one shared table kept 41 of 57 graded facts and one writer per page kept 57 of 57.

- `paper-reviewer` adds a seventh dimension, an integrity audit, modelled on the CoE Integrity Audit that ScientistTwo (arXiv:2609.19644, §4.2) runs on its own papers. It traces every headline number to the file that produced it and reads that file's guard fields (`RUN_STOPPED`, `DO_NOT_INFER`, `control_passed`, smoke or partial markers) before calling the number measured. It checks the evaluation against the stated split and protocol, and checks that each `.bib` entry exists through free arXiv, doi.org and Crossref endpoints with no key. It maps the method section to the code in both directions, and asks whether an ablation isolates each component the paper credits with the gain. The review file gains an Integrity Audit table with a PASS / FAIL / INCOMPLETE verdict, where a check that did not run makes it INCOMPLETE, never PASS. It also gains a Rebuttal Plan that turns each weakness into a supplementary experiment with a command and its status. When memory shows the agent reviewed earlier drafts, it says its score is in-distribution and recommends a held-out final reader. `docs/how-it-works.md` listed the agent as Sonnet; its frontmatter has said `model: opus`, and the row now says so.

- `ci-local.py` reruns a failed step once, with the same command, env and directory, and reports a pass on that rerun as **FLAKY**, never as green. Its job does not count as failed; the summary reads `FLAKY` (an unproven lane outranks it, so such a run reads `PARTIAL` and still lists the flaky steps), a line names each one as `Job › Step (first exit N)` with the first attempt's output, and `--json` gains `verdict: flaky` and `flaky: [{job, workflow, step, first_exit, first_output_tail}]`. A step red on both attempts fails as before, reported with the rerun's exit code and output, and `failed[].first_exit` carries the first attempt's. A step that hit the step timeout is not rerun. `--no-rerun` turns reruns off. `--strict` exits 2 on FLAKY as on PARTIAL; the default exit code stays 0 during the report-only rollout. `/green` treats a flaky step as a failure to investigate, never as fixed. Measured motivation: on a host at load ~80, one case of 206 in `tests/test-context-policy-install.sh` failed once in a full run and passed 206 of 206 on an immediate rerun; the run said FAILED and nothing recorded that it was a flake.
- `bounded-implementer` and its Codex twin `clade_cheap_worker` now treat the verifier, the tests it runs and their fixtures as read-only. A delegated implementer may add test cases but never weaken, skip, delete or re-baseline an existing assertion or fixture, and it reports a verifier that looks wrong instead of editing it. This is an instruction, not a control. A model-tier A/B for implement stages (Opus 5.5 xhigh, Sonnet 5 medium and Opus 5.5 medium on 8 replayed fixes with known answers) is written up with its harness and queued, not run, pending a quota decision: `docs/research/2026-10-23-workflow-effort-and-reader-ab.md`.
- `ci-local.py` no longer reports a run green when a lane it could not reproduce was skipped. A job using `services:`, `container:`, `strategy:`, a reusable workflow or a `defaults:` other than `run: shell: bash`, a `runs-on:` or job-level `if:` it cannot evaluate, or a step whose `if:` or `${{ }}` expression it cannot evaluate, is now **unproven**: the summary reads `PARTIAL` and names it, and `--json` gains `verdict`, `unproven` and `partial`. A run in which no job ran reads `NOTHING RAN` (`verdict: none`), not pass. A step-level `if:` no longer skips its whole job — `always()`, `success()` and `!cancelled()` run and `failure()` is skipped on the success path — and job- and workflow-level `env:` now reach the steps; a non-secret `${{ }}` value a step only inherits is unset when it runs, and its pass is unproven. A step that needs a repository secret, declared, inherited from job or workflow env, or used in `run:`, never runs locally (run without it, a tool falls back to the machine's own `~/.aws`, `gh auth` or `~/.npmrc`) and is unproven. An action step other than checkout, cache, artifact upload/download or a `setup-*` action is an unproven gate, so a job gated only by a lint action or a local composite action is no longer a setup-only skip. A job-level `if:` is a reasoned skip only when it is false on every push and pull_request (a schedule/dispatch tier, `failure()`). Steps written with the dash level with `steps:`, as GitHub's starter templates do, now parse. Job ids starting with an uppercase letter or `_`, quoted ids and ids followed by a comment are discovered instead of merging into the job above; a job body the parser cannot read is unproven. `pull_request_target` is GitHub-side only when the workflow has no push or pull_request trigger, read with comments ignored, including a quoted `"on":`. `--strict` exits 2 on PARTIAL or NOTHING RAN; the default exit code stays 0 for a one-week report-only rollout. `/green` treats both as not green.
- Add product-specific workflow diagrams, first-use checks, repository maps, and clear native/MCP/optional-adapter entry points to the English and Chinese READMEs.
- Repository onboarding guidance now checks usable community routes, concrete starter tasks and agreement with the version readers can obtain. `document-release` also handles README and open-source onboarding requests before a release, and `orchestrate` carries the relevant checks into task acceptance criteria.

- Workflow guidance now routes host-safe read-only stages to `agentType: "wf-reader"`. On the 15 known-answer claims of the 2026-10-23 A/B it matched the default agent's accuracy with turn-1 context cut from 95.8k to 5.4k tokens, and since #160 its Bash is held to a read allowlist by a frontmatter hook rather than by instruction. A live smoke under a bypassPermissions parent showed the hook denying `touch`, `git commit` and `gh pr comment` while reads ran, with nothing written. Limits are stated beside the rule: the hook does not run where hooks are off, and the plugin copy `clade:wf-reader` is unguarded. Writers keep the default type. TODO.md gains a size gate for `configs/CLAUDE.md`: it grew from 20.3k to 24.1k chars in six days and the installed global file now projects to 39.5k of Claude Code's 40k per-file limit.

- `workflow-scorecard.py --ledger [PATH]` now keeps the figures that transcripts lose, and `--ledger-summary` reads them back. Claude Code deletes transcripts after 30 days, and by 2026-10-22 nothing on disk could reproduce the guidance's headline numbers. The ledger appends one row per end of a finished run to `$CLAUDE_CONFIG_DIR/workflow-scorecard/runs.jsonl` (`~/.claude/…` when unset or empty), counted per API call and without per-agent detail. The scan now also reads that config dir's own `projects/`. The ledger is append-only under a lock and never writes a run still in flight: a run ends on its last launch's terminal task-notification, or after 24 h with no change. A run resumed under its run id that ends again gets a new row (5 of 358 run ids on the author's host were launched twice), and a reader takes the last row per run id. `--ledger-summary [PATH] --recorded-before WHEN` prints the quoted figures from those rows, so a figure stated from the ledger can still be re-derived after later rows are added. `--outcome` prints, as JSONL with `label: null` for weekly hand labelling, what the owner typed in the lead session after each end of a finished run whose 6-hour window has closed. A resumed run's earlier end gets its own window, closed at the relaunch. Owner messages use the 2026-10-22 audit's definition and are redacted through redact.py, then cut to 300 chars; runs it cannot report are counted on stderr. The guidance figures are restated at every site from `--ledger-summary --recorded-before 2026-10-24T03:34Z`: over 285 parallel runs started 2026-09-22 → 10-24 UTC (4,038 agents, 394 h, the author's two profiles), one agent ran alone for 52.4% of makespan. That splits into 35.5% one-agent stages and 16.9% stragglers, and 108 of the 285 runs lost 15% or more to stragglers. The 2026-09-02 figures stay only in the research record, marked historical. 54 new mutations each turn a self-test red, and the new checks fail on the previous scorecard.
- `wf-reader`'s Bash is now read-only by control, not just by instruction, wherever hooks run. A PreToolUse hook in the agent's frontmatter, `configs/hooks/wf-reader-guard.sh`, denies every call not on a read allowlist. Allowed: `cat`, `head`, `tail`, `grep`, `ls`, `wc`, `cut`, `tr`, `stat`, `jq`, `diff`, `echo`, `pwd` and `cd`; `sed -n` with line-range print scripts only; `rg`, `find`, `sort`, `uniq` and `file` without their write or exec options; and read-only `git` (`log`, `show`, `diff`, `status`, `rev-parse`, `ls-files`, `grep`, `blame`, `cat-file`, `branch --list`, `tag --list`, `remote -v`). Commands may be joined by `|`, `&&`, `||` and `;`, and output may go only to `/dev/null`. Command substitution, `$` expansion, interpreters, subshells, here-documents and `VAR=` prefixes are denied, and the reason points the agent at the Read tool. In the Claude Code 2.1.283 binary, frontmatter hooks are registered only for that agent's session, and a PreToolUse entry that cannot load stops the agent from loading. The hook runs as `bash … || exit 2`, so a missing script blocks the call instead of letting it run. Three of the write paths it closes were measured on the author's machine: `sed -n -- 'w out'` writes a file with GNU sed, `sort --ou=` is accepted as `--output`, and `git grep --open=cat` runs the program. `tests/test-wf-reader-guard.sh` (178 cases, also passing under bash 3.2) checks both directions and the wiring, and each of 54 mutations in `test_self_tests_can_fire.py` turns it red. Not enforced: the plugin copy `clade:wf-reader`, because the plugin loader ignores a plugin agent's `hooks:`, and any session where hooks are off (`disableAllHooks` in any settings file, or a managed `allowManagedHooksOnly` or `strictPluginOnlyCustomization`). The agent still loads in both cases. It stays unadopted until a live smoke test shows a write denied. doc-align now also tracks the hook count in the README lines ending "N hooks ship" and "（共 N 个）", one of which it had missed.

- `pre-tool-guardian.sh` and its Codex mirror no longer let a here-string hide a force push to main. `read -r b <<<"$(date)"; git push --force origin main` was allowed while the bare push was denied, because the force-push walk skipped `<<<` at its first `<` and the second `<` then opened a heredoc that swallowed the next quote or every later line. A review of the first fix found four regressions it introduced and nine older ways to hide a push. All are closed in both guardians, along with three more found while verifying. The walk now reads arithmetic (`$((1 << 20))` is a shift, not a heredoc), heredoc delimiters as whole words, unquoted heredoc bodies as text that expands, command substitutions whether quoted or not (a backtick ends at the next backtick), `$$`, `$'…'`, `$"…"`, `case` patterns and redirections glued to a ref (`main>/dev/null`). A `cd` counts only outside the substitution, subshell, pipeline or `||` it sits in, so `ROOT="$(cd … && pwd)"; git push --force` on main is denied again. The walk also reads assignments (`SHELL=/bin/bash`), `sudo -u git`, `su -c`, quoting inside `bash -c`/`eval`/`ssh` strings, `git pu""sh`, `--mirror`, `heads/main`, globs that cover main, a ref computed by `$( )`, and config set on git's command line: `-c alias…` (even through a chain of aliases), `-c remote.*.push`, and `GIT_CONFIG_KEY_n`/`GIT_CONFIG_PARAMETERS`. `tests/test-pre-tool-guardian.sh` gains 120 cases, each asserted of both guardians, 84 of which fail on the old hooks. `test_hook_guards_can_fire.py` gains 81 mutations per guardian, each shown red. Replaying all 259,057 unique Bash commands from the author's transcripts changed 2 verdicts, both on probes of this guard, with no crash and no disagreement between the guardians under mawk, busybox awk and BWK awk 20231127. Two fuzzers ran 24,509 commands under real shells and found no regression; their only misses are already filed. The push awk is a single-quoted literal, so a Bash call is 3.5 ms faster than before (1.0 ms slower for a command holding a `$'…'` string). The Codex plugin's cache stamp is refreshed so installs pick up the fixed mirror.
- Make repository entry points a cross-project standard: relevant visual research,
  credible product media, a verified first-use path and clear repository/docs
  navigation, applied through global rules, templates and documentation skills.

- Reorganize the English and Chinese README around client selection and a first
  workflow; add setup verification, installer side effects, troubleshooting and
  clearer contribution entry points.

- `rule-injector.sh` no longer injects a package's own rules through a symlink. Its third-party skip (`node_modules`, `vendor`, `third_party`, `site-packages`, `.git`) tested only the path as written, so `repo/linked -> node_modules/pkg` passed and the nested walk injected `node_modules/pkg/.claude/rules` (found 2026-10-23 by an effort A/B agent). Each nested dir that holds `.claude/rules` is now judged a second time on its physical path (`cd DIR && pwd -P`), measured below the project root's own physical path. A dir whose physical path lies outside the project is not scanned, and that includes a sibling whose name starts with the project's (`app` vs `app-shared`). Both checks measure below the root, so a project whose root itself sits inside `node_modules` keeps its own nested rules. A project opened through a symlinked root (or macOS `/tmp`) still gets them. Either check failing skips the dir, so a workspace link back into the project through `node_modules` is skipped by name. Cost: only dirs that hold `.claude/rules` are resolved, each once per call. The suite's 30-rule × 40-file timing case has none and creates the same 21 processes per call as before. Forty distinct nested rules dirs add 41 subshells, about 25 ms. `tests/test-rule-injector.sh` gains six cases; the two for the defect fail on the old hook. Six new mutation entries each turn the suite red, including one for the path separator in the outside-the-project check. The mutation helper now takes several anchor pairs, because "never above the project root" is now held by two guards together.

- `committer` now pushes only to the remote branch with the same name as the local branch, through an explicit `<remote> HEAD:refs/heads/<branch>` refspec. The old bare `git push` sent the commit wherever the branch tracked. A branch started with `git worktree add -b X <path> origin/main` tracks origin/main, so under `push.default=upstream` the feature commit landed directly on main. Under git's default (`simple`) the push was refused and committer exited non-zero after a successful commit. Under `push.default=matching` the bare push also pushed a local main that was ahead of origin. Now committer commits and does not push in these cases, exiting 0 with a message saying why: a branch tracking a different name or a local branch (it also prints the explicit push command), a detached HEAD, a HEAD outside `refs/heads/`, and a repository with no remote. An autonomous worker (`CLADE_WORKER_TASK_ID` set) never pushes, because its runner merges or pushes. The branch name comes from the full ref, so a tag with the branch's name can no longer redirect the push to `refs/heads/heads/<name>`. A branch with no upstream is pushed with `-u` to the remote `git push` itself would choose (pushRemote, then pushDefault, then the branch's remote, then origin). A push that git rejects exits 3 and is never forced; pre-commit refusals still exit 1. `--no-push` is unchanged. `tests/test-checks.sh` pins each case against throwaway bare remotes in 49 assertions; 24 of them fail on the old script, and each of 19 guard mutations turns the suite red.

- Workflow guidance now sets `effort` per stage: `low` to collect, inventory or classify, `medium` to verify one claim, and the default to implement, review adversarially, judge or synthesize. The 2026-10-22 audit found every `agent()` inheriting xhigh but had no same-item comparison. A paired A/B on 16 claims about a pinned snapshot of this repository (8 seeded false; one dropped as ambiguous) gave 15/15 at xhigh, medium and low, at 29% (low) and 52% (medium) of xhigh's output tokens; only xhigh reproduced an edge case, so adversarial review keeps the default. The same A/B ran the new `wf-reader` agent type at medium on Opus 5.5: also 15/15, with turn-1 context down from 95.8k to 5.4k tokens and cache reads down 92%. It is still not adopted, because read-only is only an instruction until a write-deny guard is shown live. Data and method: `docs/research/2026-10-23-workflow-effort-and-reader-ab.md`.

- `workflow-scorecard.py` no longer counts every API call about 1.9 times, and no longer calls a lone build stage a straggler. Claude Code writes one API response as several transcript records, and each one repeats the response's usage. Usage is now keyed by `message.id`: input is counted once, output is the max, and turns are distinct ids. Input, cache read, cache write and output are reported separately. A `cost_usd` is priced per model from the Claude Code 2.1.283 catalog; an unknown model or fast mode gives null, never a guess. On the 316 runs of the 2026-10-22 audit it now reports 218,629 API calls where it used to report 414,461, and cache reads of 46.5B. The single-agent tail is split into `serial` (a one-agent stage, which pipeline() cannot shorten), `outlived` (a true straggler) and `idle`: 35.5% / 17.3% / 1.6% of 368 h over those 259 parallel runs. Every verdict that holds is printed, and 86 of the 184 runs the old verdict called stragglers no longer are. The straggler line and "Largest tail" now name the agent the outlived time was credited to, not the slowest agent; on the author's host they differed in 31 of 106 straggler runs. "Largest tail" ranks only flagged runs; an unflagged run with more lone minutes used to suppress it. A \"Longest serial stage\" line sits beside it. The scorecard also reads each agent's label, phase, outcome, model and effort, and adds per-phase rows, the first-turn-context median, the long-gap cache-miss share and result sizes. `util` is now `util_vs_peak`. The main mode had no self-test. `self_test_sweep()` now reads six fixture runs (in `scorecard_fixtures.py`) through `scan_workflow()`. It holds both thresholds exactly on and just under, compares whole verdict strings and renders the table. `test_self_tests_can_fire.py` gains 34 mutations for it. The Codex-children reader moved to `codex_children.py` with its self-test, which gains its first 2 mutations."
- `pre-tool-guardian.sh` now warns a subagent, and never blocks it, when a foreground wait can outlive its prompt cache (5 minutes unless the environment sets the subagent TTL to 1 hour). In the 2026-10-22 audit of 316 Workflow runs on the author's machine, 1,459 cache misses followed a gap over 300 s and carried 41% of all cache-write tokens, and 82.5% of that cost followed a Bash sleep, poll or wait. The rule reads a call only when all of these hold: the hook input carries `agent_id` (Claude Code sets it only inside a subagent); `CLAUDE_CODE_SUBAGENT_PROMPT_CACHE_TTL` and `ENABLE_PROMPT_CACHING_1H` (or its Bedrock form) do not give subagents the 1-hour cache, read in Claude Code 2.1.283's order with `FORCE_PROMPT_CACHING_5M` first; the call is not `run_in_background`; and its effective timeout (`min(timeout ‖ default, ceiling)`, honouring `BASH_DEFAULT_TIMEOUT_MS` and `BASH_MAX_TIMEOUT_MS`) is over 270 s. An awk pass then reads the command as shell, including heredocs, here-strings, background jobs and nested `bash -c` / `ssh` / `eval` scripts. It sums `sleep` with GNU suffixes, treats an until/while loop around sleep as unbounded, counts a for loop as count × sleep, and recognizes `tail -f`, `watch`, `pidwait`, `inotifywait`, `docker wait`, `kubectl wait`, `gh run watch`, `gh pr checks --watch`, `python3 -c … time.sleep`, and a `wait` on a backgrounded wait. A `timeout N` prefix bounds what it wraps. The warning arrives as `additionalContext` with no permission decision; a deny still wins and a rewrite carries it. It recommends two portable slices that it does not itself warn on: a bounded `for i in $(seq 1 26)` loop, or a Bash timeout of 270000 or less. For a job that must outlast the agent it recommends `nohup … &`, because 2.1.283 terminates a synchronous subagent's `run_in_background` jobs at its final response. Replayed through the old and the new hook: 16,043 of the 224,870 Workflow-subagent Bash calls on the author's machine (2026-09-22 → 10-23; every one with an effective timeout over 270 s, plus 2,000 sampled from the rest). It warned before 1,313 of the 1,655 foreground calls that ran past 270 s, and 1,313 of its 2,142 warnings preceded such a call (731 of the other 829 were polls that finished early). There were 0 crashes and 0 changed deny/rewrite verdicts. It adds +1.1 ms median to a main-thread call and +8.5 to +9.8 ms to the 3.9% of those subagent calls that reach the awk (paired runs at host load 13–21). Each of the 87 guards listed in `orchestrator/tests/test_self_tests_can_fire.py` (new `HOOK_SUITES` table, every anchor required to be unique) turns the suite red when removed. The Codex mirror does not carry the rule.
- A lean agent type for workflow readers, `wf-reader` (`configs/agents/wf-reader.md`), ships but is not adopted. In the 2026-10-22 audit (316 Workflow runs, 3,646 agents), turn-1 context had a median of 72.6k tokens, about 54k of it CLAUDE.md and the skill listing re-read on every call; this agent drops both. Its tool list has no `Skill`, and Claude Code 2.1.283 sends the skill listing only to an agent that has `Skill`. It sets `omitClaudeMd: true`, which in 2.1.283 removes user, project and local CLAUDE.md from the subagent and keeps managed policy. The list is Read, Grep, Glob, Bash, WebFetch and WebSearch; on the native 2.1.283 build Grep and Glob drop out whenever Bash is present. A 1,705-character body restates the reader rules CLAUDE.md used to carry: read only, with no ssh, systemctl or other ops commands and no network writes (gh, non-GET curl, messages); cite evidence, and name the search behind any none/never/all claim; write \"not verified\" instead of guessing; return the caller's shape; give absolute paths, redacting only text meant to be committed or published. Read-only is by instruction only: Bash is unrestricted, so no workflow routes to the agent until a StructuredOutput smoke test, a `bashCommandClamp` (or Bash hook) check and a quality A/B pass (see TODO.md). `orchestrator/tests/test_wf_reader_agent.py` pins each omitted piece and each rule. The agent count is now 40, and two count sites that had drifted to 37 (`mcp-package/README.md`, `docs/reference/hooks.md`) are now tracked by doc-align.
- The two correction signals now measure the owner, not the agents. `revert-detector.sh` writes nothing when a revert runs inside a subagent (`agent_id` in the hook input) or a dispatched worker (`CLADE_WORKER_TASK_ID`). Of the 220 implicit-revert records on the author's machine for 2026-09-22 → 10-22, 172 were issued by Workflow subagents inside their own runs, and every reader (`session-scorecard.sh`, the concrete-signal block of `correction-detector.sh`, `repeat`, radar Lane C) counted them as rejections; skipping them rather than tagging keeps every reader correct without a new filter. `correction-detector.sh` stops firing on the 对不对 tag question ("…, right?"). A real 不对 beside another 对 (绝对不对, 不对不对, a tag running into 不对) is split off first, so it still fires. On 364 hand-labelled owner messages typed after Workflow runs (37 rejections), precision rises from 41% to 57% at unchanged recall (35%), and on 490 other, unlabelled messages from the same machine all 5 fires the strip removed were tag questions. Eight missed rejection phrasings are added (不太对, 理解错, 没懂, 不满意, 打不开, 做多了, 四不像, 说的/得太多). They lift the labelled set to 66% precision and 51% recall only in-sample: they were read off its misses, caught no rejection among the 490, and four of them are never a message's only trigger. `session-scorecard.sh` no longer charges a `revert_scope:"probe"` mutation test as an implicit correction (11 of those 220 records).
- The Workflow guidance in `configs/CLAUDE.md` (installed as the global CLAUDE.md) now covers what the 2026-10-22 audit of 316 Workflow runs on the author's account found beyond stragglers. A one-agent stage is on the critical path, and reshaping recovers little of it even though the scorecard counts it as tail, so the stage itself is shortened: a tight brief, its own `effort`, an early return. Units that each build a worktree go in `pipeline()`, not a for-await loop. Blocking Bash waits stay at or under 270 s or the job is detached, because a subagent's prompt cache lives 5 minutes and 41% of cache writes followed a longer gap. A script counts nulls per stage and returns `{incomplete, failed:[labels], resume}`, because 64 of 90 usage-limit deaths hid inside runs reported `completed`. A launch is deferred, or switched to another account, at 7-day quota ≥ 90% or when 5-hour use plus projected burn reaches 100%. Full results go to a file and at most 6k characters come back, because the completion notice cuts at 8,000 characters and 259 of 281 results overflowed it. Fix rounds run inside the script (at most 2), while a directly delegated subagent keeps its one cheap retry. While a run is live, the lead asks in plain text instead of using AskUserQuestion. A run of 5 or more agents started from a long brief opens with a 3-line launch contract (objective, acceptance criteria, premises), and UI verify runs on a device matrix. To fit, the section's existing bullets were merged and tightened, holding net growth to 1,077 characters in a file every session loads. The repository CLAUDE.md adds the long form of the serial-stage rule, with the reshaping data and a caveat that until the scorecard separates serial from outlived time a tail over 15% on a serial-dominated run is not by itself a shape error, and points to the template for the rest instead of copying it.
- The quota pace (`slt`) now reads the account of the profile it runs under. `claude-usage-watch.py` took its OAuth token and its cache from fixed `~/.claude` paths. So under `CLAUDE_CONFIG_DIR` (a profile such as `~/.claude-profiles/<name>`) the status line showed the primary account's quota, fetched with the primary account's token and overwrote the primary account's cache. On the author's host the profile's own cache had not been written since 2026-08-28. The token file, the macOS Keychain item and the cache now follow Claude Code 2.1.283's resolution: `CLAUDE_CONFIG_DIR`, or `~/.claude` when it is unset. Under a profile the Keychain item is suffixed with `-` plus the first 8 hex digits of `sha256(NFC(CLAUDE_CONFIG_DIR))`, hashed over the raw string, trailing slash included. Two deliberate departures keep a status line from reading a `.credentials.json` out of a project's working directory. An empty value means `~/.claude` here, while Claude Code reads it as its working directory. A leading `~` is expanded here, while Claude Code does not expand it. Each config dir keeps its own cache. The cache still holds the whole API response, `five_hour` included. A profile with no reading of its own now shows nothing rather than another account's. The cache is written only when the script calls the API, so under Claude Code's native `rate_limits` it can be arbitrarily old, and a reader must check its `_at`. Ten new test cases load the script under a temporary `HOME`, `CLAUDE_CONFIG_DIR` and working directory, with the endpoint and the Keychain stubbed; seven of them fail on the old script. `tests/test-loop-real.sh` now looks for credentials in the same dir. Not covered: an account swap inside one profile (the cache records no account), and Claude Code's undocumented `CLAUDE_SECURESTORAGE_CONFIG_DIR`.

- Path-scoped rules now fire on shell file access. `rule-injector.sh` was wired
  to Edit|Write only, and agents touch files through Bash: in the author's 40
  latest main-session transcripts (approximate regex counts), 6,890 Bash reads
  (`cat`/`head`/`tail`/`sed -n`) against 484 Read calls, and 2,738 Bash writes
  against 373 Edit/Write. The hook is now also on the PostToolUse `Bash` matcher
  and takes the command's path-like tokens that exist as regular files after it
  ran — `cat f`, `sed -i … f`, a heredoc write — resolving relative ones against
  the hook's `cwd`. Tokens are never expanded: one carrying a glob metacharacter
  is skipped, and at most 40 files are matched per command. Two more gaps closed
  in the same hook: it walks nested `<dir>/.claude/rules` up to the project root
  (globs relative to `<dir>`, as Claude Code itself treats them), so a session
  started at a monorepo root gets an app's rules; and its once-per-session
  sentinel includes `agent_id`, because subagents share the parent's
  `session_id` and no subagent could receive a rule the main thread had already
  been given. Each rule file's globs compile to two EREs in one awk pass per
  call: 30 rule files × 15 globs × 40 files runs in 0.16 s on bash 5.2 (0.53 s
  on bash 3.2.57 with a busybox userland, in a container), inside the 5 s hook
  timeout. Because one command can now match many rules, the hook keeps its
  output under Claude Code's 10,000-character `additionalContext` cap (past it
  Claude sees only a 2,000-character preview): rules that do not fit are named,
  not marked delivered, and inject on the next matching access. A relative token
  after a leading `cd DIR` resolves against DIR; nested rules inside
  `node_modules`, `vendor`, `third_party`, `site-packages` or `.git` are never
  read, and `claudeMdExcludes` is honoured; one unreadable rule file no longer
  silences the rest; identical rule text from two copies is injected once; and a
  NUL in the command can no longer shift the session id into the sentinel path.
  Overlap: current Claude Code also loads a path-scoped rule natively on a
  single-file `cat` or `head`, so on those commands a rule can arrive twice
  until the "Retire `rule-injector.sh`" re-measure in TODO.md settles it. The
  suite's last section removes each guard from a copy of the hook and requires
  itself to go red, so CI re-checks the mutations.
- `/artifact` no longer lets a page drop a figure the brief asked for by name.
  Its figure step said "zero figures is valid when prose or a lookup table
  answers it better" with no exception, which is how a brief asking for a use
  case flow chart shipped as a page with a table and no figure. When the brief
  names a figure type, the page draws it and argues any better form beside it.
- The delivery controller no longer waits on hosted checks. Clade's stated
  policy is that the full local run gates and hosted CI is the receipt, and the
  owner's standing rule says the same (merge once the local gate is green), but
  `ready`/`merge-plan` refused while ANY check was still running, so every
  merge sat polling. Now the exact-head candidate is the gate: pending checks are
  listed in the plan (`pending_checks`) and do not block; a FAILED check still
  refuses; a PR GitHub reports `BLOCKED` (required checks or reviews) gets
  `gh pr merge --auto`, so branch protection decides and is never bypassed.
  `--checks gate` restores waiting. The create-pr, delivery, merge-pr and commit
  skills now say the same; pinned by four controller tests, each shown to go red
  when its guard is removed.

- `auto-audit.sh` no longer grows a CLAUDE.md without limit. Claude Code loads
  every instruction file whole, into every session and every subagent, and only
  warns past max(40,000, window × 0.05 × chars/token) per file — 40,000 chars on
  a 200k-context model. Nothing checked it: promotion grew one project's
  CLAUDE.md to 127,095 chars and the global one to 73,577, and a session there
  loaded 237k chars against a 150k limit. A promotion that would push its target
  past `CLADE_CLAUDE_MD_BUDGET` (default 40,000 bytes) is now withheld and named,
  and stays in `rules.md` until `/audit` consolidates — the skill gained a
  budget step (archive verbatim, path-scope file-bound rules, one line per
  principle). Promoted rules are inserted at the end of their own section instead
  of at end of file, which had put 27 global rules inside the section that
  happened to come last; and a project without a CLAUDE.md keeps its rule instead
  of losing it — the old branch wrote nowhere and still removed the line.

- The quota pace scale is two-sided. `delta = used% − elapsed% × 0.95` is the
  same number at every point in the window, but what a `+5` implies about the
  overshoot is not: `95 + 500/elapsed%` projected, so 145% a tenth of the way
  in and 101% at nine tenths. The top badge and the >100% green were therefore
  shown for a burn that empties the window early — measured on the Kimi footer,
  which has no `limit7d` and so paces against the 30-day month: `◉ +11% (27d)`
  in the brightest green for 20.25% used at 9.9% elapsed, 204% projected, quota
  gone on 2 October with 15 days left. Past 125% projected (the quota runs out
  with a fifth of the window to go) the symbol drops to level 0 and the figure
  turns red, on all three surfaces — `claude-usage-watch.py` (`slt`),
  `kimi_usage.py` and `codex_usage.py`. Full weekly use is untouched: 100% used
  at 93.8% elapsed is 107% projected and keeps its top badge.

- The model-facing skill listing is trimmed from 38,660 to 33,998 characters
  and the budget fraction lowered from 0.06 to 0.05 (a 200k-window cap of
  40,000 chars; what is actually sent is the listing itself, ~8.5k tokens).
  The longest descriptions — frontend-design, the two design-system canons,
  localize, radar, codex-orchestrate, outbound, banana and ten more — keep
  every golden-set trigger (gated by `test_routing_eval.py`) but drop the
  redundant prose; the email family gained an `email` hub so the six
  `email-*` sub-skills are name-only like the blog/seo/ads families (81
  name-only overrides). Minimum viable fraction is now 0.0425; 0.05 leaves
  ~6,000 chars of headroom, roughly 15 more skills. Note: the Codex plugin
  carries only `description`, so platform and Chinese triggers that the
  `test_frontend_design_pipeline.py` contract requires must stay in
  frontend-design's description, not just its `when_to_use`.

- `ci.yml`'s Tests and Shell Tests jobs are split into seven parallel jobs (`pytest`, `pytest-hook-guards`, `pytest-self-tests`, `shell-tests`, `shell-tests-ci-local`, `shell-tests-compat`, `shell-tests-sync`), dropping no gate and duplicating none. The hosted critical path was 38.9 min on run 46194147859 (2026-11-28), set by Shell Tests; by that run's step times the longest job after the split, `shell-tests-ci-local`, takes about 12 min. That is an estimate until a hosted run of the split measures it. `check-ci-checklist.py`'s suite count now sums every job whose id starts with `shell-tests`, and reads the split's new wording: the rewording had moved both suite counts out of the patterns the script reads, and it skipped a count it could not find, so it passed on any number. Its success line now says how many counts it checked, and `test_doc_pinned_gates.py` pins three on the live tree.

### Fixed

- fast-run's `--self-test` no longer times the host it runs on, so a correct dispatcher no longer fails the gate on a busy machine. On 2026-12-01 the gate of a fast-run task went red in `test_self_tests_can_fire.py` on two checks that timed the host rather than the dispatcher, and both failed on the unchanged base too. The stall scenario had to finish within 8 s of wall clock, both attempts, verify, gate and land included, and took 14.3 s. The restart scenario's 1.5 s worker had ended before the restarted dispatcher came up, so nothing was left to adopt. Under more load, checks of the same kind failed in five more scenarios: 15 s run limits in three, a scoped `sleep 1` that could end before its cgroup was read, and a rate-limit cooldown counted from the end of the scenario. At 5 per CPU even the 45 s limit every other run had failed correct runs. Now the stall scenario relies on the kill reason, which would name the timeout had that come first. The restart scenario's worker holds (a new `hold:N` fake) until the restarted dispatcher has ticked once. The scoped job runs until its cgroup has been read, and the cooldown is counted from when the dispatcher saw the limit. Every run's limit now only catches a hang: 45 s, stretched up to three times above a load of 2 per CPU (`hang_guard`), and still inside the 180 s the mutation suite gives a self-test. With eight self-tests at once on a 32-core host at 5.3 to 5.7 per CPU, the base failed 8 of 8 and this change 0 of 8. `orchestrator/tests/can_fire/fast_run.py` gains 1 mutation, a 1 s cooldown, which turns the new cooldown check red.
- `install.sh` no longer exits 2 at its closing summary when `~/.kimi-code` has no `config.toml`. The summary counts the Clade hooks wired in that file with `grep -c`, which exits 2 when the file is missing, and under `set -e` that ended the installer on the summary line, after everything had been installed: the install was complete and reported failure. Found on a host whose `~/.kimi-code` held no `config.toml`. The count now reads 0 there. `tests/test-install.sh` installs into a `HOME` with an empty `~/.kimi-code` and checks the exit status and the summary line. Its Kimi cases moved to `tests/lib/install-kimi.sh`, which it sources, because the suite had reached its 1500-line cap.
- The Kimi and Codex hook adapters no longer let a closed pipe decide a hook's result. Both ran the wrapped hook as `printf … | hook` under `set -o pipefail`, so a hook that answered without reading its stdin left `printf` writing into a closed pipe, and with a payload larger than the pipe buffer (a 256 KiB Write, for instance) `printf` took SIGPIPE every time: the adapter read that 141 as a failed hook, failed open, and dropped the deny the hook had printed. Both now take the wrapped hook's own exit status. On the adapter's own way out, failing open on a missing wrapped hook or a missing `jq` exited with the payload unread, so its writer could take SIGPIPE too: a case in `tests/test-kimi-hooks.sh` saw 141 instead of 0 on one gate run and passed on the rerun, and a two-byte payload did that on 1 of 400 runs on a loaded host. Both adapters now read the whole payload before they exit. Each suite feeds a payload larger than any pipe buffer, so the old code fails every time rather than now and then, and four mutations per adapter go red.
- `ci-local.py` gives a job's copy of a partial clone the clone's promisor settings. With several jobs at once, each runs in a `git clone --shared` copy of the checkout, which shares only the objects the checkout holds. A blobless clone (`--filter=blob:none`) holds the blobs of the commit it checked out and fetches any other from its promisor remote when something reads it; the copy carried none of those settings and called such an object missing, so a job that read history failed in a copy and passed in the checkout. Found on 2026-11-30 while gating a private repository from a blobless clone. `snapshot_checkout` now copies `remote.<name>.promisor`, `remote.<name>.partialclonefilter` and the older `extensions.partialclone` into the copy, which fetches what a job reads into its own store and leaves the checkout as it was. `tests/test-ci-local-parallel.sh` runs a blobless clone of a local remote in both forms, with three mutations.
- `ci-local.py` runs a `run: >` block as YAML folds it. The parser collected only `|` blocks, so it read `run: >-` as the plain value `>-`. To bash that is a redirect into a file named `-`, which exits 0: every folded step passed in a moment without running, and the guards that keep a secret or `sudo` from running here never saw the block's text. On 2026-11-30 a private repository's Android gate, red on every hosted run since 2026-09-16, read green in 1.3 s; run by hand, the same step took five minutes and failed lint. `ci_local_runner.block_text()` now dedents both kinds and folds `>` as the YAML spec does: a break between two lines becomes a space, a blank line stays a newline, and a more-indented line keeps its breaks. `tests/lib/ci-local-folded.sh` runs a failing, a secret-holding and a multi-line folded step through a workflow, with four mutations; `orchestrator/tests/test_ci_local_block_properties.py` checks the text against PyYAML over generated blocks, with eight mutations.
- `ci-local.py` gives a job the Python its `actions/setup-python` step names. It stood in for the action with a venv of the interpreter running it, whatever `python-version` said, so every such job ran on one Python. On 2026-11-30 a 3.12 host gated a private repository whose two jobs ask for 3.11: one package declares `requires-python <3.12`, so its install failed and the gate read red for the host, not the code. A minor version (`3.11`, `3.11.9`, `3.11.x`) is now looked up as `python3.11` on `PATH`, and that Python makes a venv of its own beside the default one. Anything else (`3.x`, a range, an expression) still gets the running interpreter. When the host has no such Python, the job runs on the running one as before, and the JSON names it under `other_python` with the version it asked for. The verdict does not change.
- `committer` keeps the index while a merge, cherry-pick, revert, rebase or `git am` is stopped. It reset the index before it staged the named files, so a merge concluded through it committed the named files alone, and git still made a merge commit with both parents: everything the other side brought in was dropped, silently, and both `git merge-tree` and a green gate read the result as clean. On 2026-11-30 a merge of `main` into a feature branch, committed this way, kept the branch's side of every file, and the branch would have reverted the pull request it merged in. While `MERGE_HEAD`, `CHERRY_PICK_HEAD`, `REVERT_HEAD` or `REBASE_HEAD` is set, or `git am` is stopped (it sets none of them), committer now adds the named files to the index the operation staged and says so, git refuses the commit while a path is unmerged, and a failed pre-commit gate leaves that index as it was. `tests/test-checks.sh` stops each of the five operations on a conflict: seven cases, all seven failing on the old committer, and seven mutations beside a control.
- fast-run no longer tests the same commit twice. After a failed verify, gate or merge, a worker that committed nothing left the head the failure was found on, and the dispatcher verified, gated and tried to land that head again, up to `max_attempts` times. On 2026-11-30, in a private repository, a gate went red on a UI test that also failed on the base; the worker rightly changed nothing, and the dispatcher ran the task's verify on the same head again and would next have re-run the gate, which had taken 15 and 18 minutes for the two tasks that run had gated. Now a worker that exits 0 with no new commit blocks the task with its report as the reason, one that crashed or was stopped goes back with the same failure and no verify or gate, and `unblock` lets the same commit run once more. A failure that does not repeat no longer passes on a second run of the same commit either: that is a flaky pass, and fast-run already sends a FLAKY gate back. A retry's brief says so, and asks the worker to report `BLOCKED:` with its evidence when the failure is not its change's. `--self-test` gains a scenario, and `orchestrator/tests/can_fire/fast_run.py` 7 mutations that must each turn it red.
- `fast-run.py --self-test` no longer fails on a host short of memory. In one scenario `unblock` starts a real daemon, and that daemon measured the host it ran on, while every other dispatcher in the self-test measures a fixed one. A verify job is estimated at 4 GiB and a gate at 8 GiB, so under a 4 GiB cgroup cap (`systemd-run -p MemoryMax=4G`) the scenario's verify never started, and the self-test passed 23 of 24 on three Linux hosts on 2026-11-30; a host with less than 8 GiB available would hold its gate the same way. The daemon now reads a fixed host from `CLADE_FAST_RUN_FIXED_HOST`, a JSON object its log names when set; the self-test sets it, and the scenario checks that the daemon's status shows that host. The self-test's plans no longer raise `max_load_per_cpu` to 1000, which was there for the same daemon. A 44th mutation in `orchestrator/tests/can_fire/fast_run.py` makes the daemon ignore the fixed host and must turn the self-test red.
- A failed step's record from `ci-local.py` now ends with the lines above its 40-line tail that look like a failure, so a suite's failed case survives when it sits far above the suite's summary. A gate on 2026-11-29 recorded `1 FAILED / 176 passed` of `tests/test-hooks.sh` with the one ✗ line outside the 40 kept, and fast-run hands a worker only the end of that tail, so neither a reader nor a worker could tell which case had failed. A line counts when it begins with the mark a shell suite (✗), Jest (✕) or node's test runner (✖) puts before a failed case, with FAIL or FAILED, `not ok` or `--- FAIL`, or when it holds `AssertionError` or a traceback; the `→` detail line under a ✗ comes with it. Colour codes are removed, each line is cut to 160 characters, and at most 10 are shown, the rest counted, so they fit in the 30 lines and 2,500 characters fast-run quotes. The new cases, in `tests/lib/ci-local-failure-lines.sh`, fail against the old code, and each of their 13 mutations, one per guard and one per pattern, turns `tests/test-ci-local.sh` red. A Hypothesis property in `orchestrator/tests/test_ci_local_tail_properties.py` checks generated outputs, labelled line by line, for what must not happen: the kept lines never change, and the block lists only the failure lines above them. It finds a counterexample in the old code and none in the new, and each of its 15 kept mutations makes it find one.

- `fast-run.py --self-test` no longer fails a correct dispatcher in `slots_cap_the_width` when the host is busy. The scenario runs four tasks in two slots, and each fake worker waits up to 10 s for a second one to be alive. It required all four to find one. But a later worker finds a peer only if another is still running when it starts, and that depends on when the others end, not on the dispatcher. In a local gate at a load of 91 on a 32-core host, the first two workers ended in different ticks and the last one started alone, so the self-test failed once, passed on its rerun, and the gate read FLAKY. It now requires that two workers met. To show the old check was wrong rather than strict, copies of both versions ran a plan whose last task depends on the one before, so it must run alone: the old check failed a correct dispatcher 3 of 3 times, and the new one passed 3 of 3. The cap is still checked twice, unchanged: at most 2 workers in the dispatcher's own count, and at most 2 fake workers alive at once.

- `tests/test-tmux-dispatch.sh` no longer passes by chance when the old mkdir lock is put back. A worker holds the lock only while it reads and rewrites the task counter, a few milliseconds. So when the racing mkdir let two workers in, a task ran twice only if both read inside that window: at a load of about 100 on a 32-core host, the mutation left the suite green in 1 of 30 runs, and a local gate read FLAKY. In the case without `flock`, a read of the counter now takes half a second, longer than the 0.2 s window in which the racing mkdir lets a second worker in, and the case runs 8 tasks instead of 24. At loads of 97 to 132 the mutation turned the suite red in 50 of 50 runs, and the real lock passed 20 of 20. The suite takes about 20 s longer. The case also requires every claim to read the counter through the slow read, and a new mutation that reads the counter with the `read` builtin turns that check red.

- `tests/test-tmux-dispatch.sh` no longer leaves processes running after it ends. A worker claims a task in a subshell, a process of its own, and when a worker was still running at the cap, the suite killed the worker alone. Its subshell was reparented and spun on the lock for good, since a lock in the deleted sandbox can never be taken. The mutant that never releases the lock reaches that cap on every run, so each run of the suite left 3 or 4 such processes: on 2026-11-28 one host held 67, the oldest five hours old, each using 5 to 9% of a CPU. The suite now kills every process whose command line names the worker's script, matched from the sandbox's own name so that TMPDIR never reaches the pattern. A new case starts four workers that never end and requires that nothing is left, and a mutation that removes the cleanup from a copy of the suite turns that case red, beside a no-op control on the copy. Measured on 2026-11-28: after a run, 0 processes left on Linux and on macOS (bash 3.2), against 4 and 3 before. The suite takes about 24 s longer.

- `test_fast_run_dispatcher_runs_from_the_plugin_without_a_clade_install` passes on a runner with no agent CLI. It runs the Codex plugin's bundled `fast-run.py validate`, which refuses a plan that no installed runtime can run, and it handed validate the PATH it ran under. On a host with `claude`, `codex` or `kimi` installed, that PATH found one, so every local gate passed. The hosted runner has none of them, and its `Tests` job failed on every push from #323's head on. Validate now gets a PATH of its own, holding `git` and a stand-in `claude` and nothing else, and the test requires it to find that stand-in and no other runtime. Measured on 2026-11-29, on Linux: under a PATH with every agent CLI removed, the old test fails with the runner's message (exit 2, "no worker runtime is installed with a slot") and the new one passes; the new one passes under the host's own PATH too. Two mutants of the new test fail on a host that has all three CLIs: one without the stand-in, and one that adds the host's PATH back, because validate then also finds the host's codex and kimi.

- `land-pr.py` no longer merges on a record from `ci-local.py --job`. Such a run executes only the jobs it names, and its record did not say which it left out: a run of 1 of this repository's 10 jobs (7.7 s) read as a green gate for its head, and `land-pr.py` accepted it. The record now carries `left_out`, each job a plain run would run or report unproven that `--job` dropped; a job a plain run skips and still reads green, such as another platform's, is not listed. The text summary names them too. `land-pr.py` refuses a record that left a job out with exit 16, unless `--allow-narrowed` is passed and `mainline-ci.py status` finds main green within its window, the one condition under which the merge-then-test rule allows a narrowed presubmit. The Codex plugin's merge-pr skill now bundles `mainline-ci.py` beside `land-pr.py` for that check. Against the old scripts the new land-pr case fails, because the narrowed record lands, and so do the new `test-ci-local.sh` cases, which live in `tests/lib/ci-local-record.sh` with the record's other fields. Mutations that drop the refusal, the freshness check, the field, its unproven jobs, the summary line or the fail-closed reading of a malformed field each turn a suite red.

- `ensure-dev-server.sh` can start a dev server on a Mac. It started the server through `setsid`, which ships with util-linux, and macOS has none. So since the script was added (2026-07-06), no server started on a Mac: every cold start read `STATUS=unreachable` after 30 s. Without `setsid`, the script now makes the same setsid(2) call through perl, which macOS ships. With neither, it starts the server in the caller's session. `tests/test-ensure-dev-server.sh` hides `setsid`, and then `perl` as well, and requires a started server both times. Against the old script all five of its new cases fail, and without the perl fallback the one that checks that the server leads its own process group fails. The suite runs on a Mac too. Its cases run under `with_timeout` from the new `tests/lib/with-timeout.sh`, because macOS has no `timeout(1)` either. Its hand-started server no longer goes through `setsid`. And its cleanup now ends the toy servers by port, which the cleanup added for that in #317 never did: `toy_project` recorded each port inside `$(...)`, a subshell, so the list cleanup read stayed empty. A server started without `setsid` leads no process group, so the group kill misses its children. The suite's no-`setsid` case left 2 processes running before this fix, and none after it.
- The per-run lock `run-tasks-parallel.sh` takes around each `git worktree add` (#308) is now a file created O_EXCL (bash noclobber), not a `mkdir`. Before uutils 0.11.0, a `mkdir` that loses a race to create a directory still exits 0 (uutils #13970), and 0.10.0 is the default `mkdir` on Ubuntu 26.04, the hosted runner's image. So two tasks could both take the lock and add at once. `tests/test-worktree-env.sh` failed that way on the hosted runs of #315's and #316's heads, while GNU and BSD `mkdir` never lose a race like that. The three fallback locks for a host without `flock` were `mkdir`s too, and now take the same lock: `run-tasks-parallel.sh`'s progress file, the task counter of `tmux-dispatch.sh`'s workers, and `ensure-dev-server.sh`. `tests/lib/lock-fixtures.sh` gives the suites a `mkdir` that loses races that way, and a PATH without one command:
  - `tests/test-worktree-env.sh`'s check that no two adds overlap now fails against the old lock on any host. In 3 of 3 runs all three tasks held it at once. It passes with the new lock in 3 of 3.
  - `tests/test-ensure-dev-server.sh` runs its four-caller race again with `flock` hidden. The old fallback let all four callers start a server; the new one lets one. Its cleanup now ends every toy server by its port, because a broken lock started servers the state file did not name.
  - `tests/test-tmux-dispatch.sh` is new. It runs four of `tmux-dispatch.sh`'s workers at once, from the template in the script, with and without `flock`, and requires every task to run exactly once. The old fallback ran tasks twice in 6 of 6 runs. In a copy of the script, putting the old lock back or removing the lock's release turns the suite red, and a no-op control stays green.
- `run-tasks-parallel.sh` no longer loses a task to its own siblings. Tasks set up their worktrees at the same time, and git has two races there. A `git worktree add` reads every other worktree's entry, and it fails on an entry a sibling's add is still writing (`fatal: failed to read .git/worktrees/task-2/commondir: Success`). A `git worktree prune`, which each task ran on its way in, deletes an entry an add has made but not locked yet. The lost task failed as "Could not create worktree" and used up one of the three attempts its goal item gets before it is parked. Measured on 2026-11-27, with 8 to 16 copies of `tests/test-loop-goal.sh` pinned to one or two cores:
  - 3 of 56 runs failed before the fix;
  - 10 of 288 failed with the prune moved alone, so moving it did not fix the test. The one git message caught from a failing run was the add-vs-add race. Hosted CI had failed the same way once: "its landing sibling keeps running every iteration (got 3)".
  - Two prunes raced against an add on one core failed 3 of 200 adds.

  Worktree setup now takes a per-run lock, and the runner prunes once, before any task starts. A failed add prints git's own message, which used to go to /dev/null. `tests/test-worktree-env.sh` checks through a git shim that no two adds overlap, that a run makes one prune and makes it before the first add, and that the failure line carries git's message. Four of its new checks fail against the old runner.
- `uninstall.sh` rewrites `~/.claude/settings.json` and the shell rc files in place, keeping each file's mode and a link (#304). It wrote `settings.json` through the fixed path `/tmp/claude-settings-clean.json` and `mv`, so a 0600 file came back 0644 and a linked one became a plain file, and a `settings.json` jq could not parse ended the run before the Codex, Kimi and alias steps. The alias block went through `sed -i`, which BSD sed rejects, ending the run on macOS. Each edit now writes a `mktemp` beside the target and copies it back through the file; a file it cannot rewrite is named and the run goes on. `tests/test-uninstall.sh` runs the real script against a temporary HOME.
- `ci-local.py` no longer runs a step written for a throwaway runner that would change the machine it runs on. On 2026-11-25, `ci-local.py --json --job test` in a repository whose test job opens with a "Free up disk space" step ran its `sudo rm -rf /usr/share/dotnet /opt/ghc …` as root and its `docker image prune -a -f`, on a host with passwordless sudo: the prune deleted 316 GB of that host's Docker images. A step holding `sudo` in any form, `docker system/image/builder/buildx/volume/container/network prune`, a `docker rmi` or `image rm` of every image (`-a`, names from `$(docker images)` or xargs), `rm` of an absolute, `~` or `$HOME` path (outside the checkout and `$RUNNER_TEMP`), or `apt-get remove/purge/autoremove` or `dpkg --purge` is now **skipped-unsafe**. A step that is only host setup or cleanup leaves the result intact; a gate step holding one is an unproven lane (summary `PARTIAL`, JSON `unproven`). The summary names each skip, the JSON lists them under `skipped_unsafe`, and `--allow-host-mutation` runs them on a throwaway VM. The scan is a quote-aware shell lexer in `ci_local_runner.py` that reads inside `$( )`, backticks, `bash -c` and `eval`. This repository's own shellcheck install is now its own step, and the gate after it fails, not skips, where shellcheck is missing. `tests/lib/ci-local-host-mutation.sh` runs the incident's workflow behind recording `sudo`/`docker`/`apt-get` shims, classifies 22 scripts, and adds 18 mutations, each red with its guard removed.
- `/batch-tasks` workers no longer push (#269). `run-tasks.sh`, the serial runner `/batch-tasks` uses in the user's own checkout, exported no `CLADE_WORKER_TASK_ID`. `committer` therefore treated every worker commit as interactive and pushed it to the branch's same-name upstream. The correction and revert detectors also recorded the worker's brief as if the owner had typed it. Each serial worker now runs as `batch-<ts>-<n>`, or under the caller's own id (`loop-runner.sh` passes `loop-iter<N>`), and its commits stay local for the caller to push. `run-tasks-parallel.sh` has two related fixes. The second task of a group no longer inherits the first task's id. The serial re-run after a merge failure now also runs as a worker.
- `/loop` never pushes (#270). The leftover sweep (`node_commit_changes`) commits with `committer --no-push`, and the syntax fixer commits as a loop worker (`loop-iter<N>-fix`). Before, the sweep ran outside any worker, so committer pushed it and every worker commit of the run with it. A push that git rejected exits 3 after the commit; the loop then ended the run as `commit_failed` and logged the changes as uncommitted. When committer exits non-zero, the warning now says whether HEAD moved.
- The commit-archaeology refresh lock always recovers (#271). A lock with no usable PID (a caller killed between `mkdir` and its PID write, or during it) was never reclaimed, so that repository's lessons stopped refreshing. It is now reclaimed after the same 30 s grace as a lock whose PID is dead. The detached refresh scan is now bounded: after `COMMIT_ARCH_SCAN_TIMEOUT` seconds (default 600; the slowest full scan measured took 109 s), a watchdog kills its process group and releases the lock, and the next session retries. `COMMIT_ARCH_LOCK_GRACE` sets the grace. Both settings accept 1 to 999999999 and otherwise keep their default.
- `sync-push.sh` aborts a `merge -X ours` it cannot finish (#272). A modify/delete conflict stopped the merge with `MERGE_HEAD` set and a conflicted index. Every later run then refused on unmerged paths until someone ran `git merge --abort` in the store by hand. If the abort itself fails, the run is recorded as `merge-abort-failed`. `memory-sync.sh` no longer exits 1 when the push it detaches finishes before `disown` runs (9 of 400 runs with an instant stub). The breaker suite now waits for the detached push to exit instead of sleeping a fixed 0.3 s.
- `sync-link-projects.sh --dry-run` now plans the link conflicts that its own migrations and adoptions cause (#273). On aries, the dry run for #209 planned 15 migrations and 0 conflicts. The real run then reported 5 link conflicts, because a dry run creates nothing and its later passes read only the disk. The dry run now notes each skipped write that a later pass reads. The link and prune passes therefore see a planned entry, with its origin, path and checkouts, and see a link that would be made or pruned, including through a profile link that chains to another link. `--help` and `docs/configuration.md` name what it still does not model. A `dryrun` section in `tests/test-sync-link-projects-remote.sh` runs the dry and real passes on the same fixture and requires the same plan from both. On aries today, main and the branch print the same 70-line dry run with 0 conflicts.
- Under Kimi, `session-end-cleanup.sh` releases the ending session's `--once-per-session` sentinels (#274). These are `<runtime>/kimi-session-context/<session_id>.<hook>.once`, and nothing removed them before: 12 had built up on the author's host since its last boot. The cleanup matches only the raw session id and removes only empty directories. A session resumed under the same id now gets its context once more.
- `check-ci-checklist.py` now fails when a script, suite or eval named by CI or by the `docs/ci-gates.md` checklist is not in the tree (#276). It used to compare only which artefacts each side named, so with a suite missing it stayed green while CI's own step for that suite would fail.
- `ci-local.py` gives every job its own empty npm global prefix (#278). A workflow's `npm install -g` used to land in the developer's own global packages: the plugin-manifest job's CLI install rewrote the installed `claude`, and two gates at once raced in that directory (npm `ENOTEMPTY`, 2026-11-17). Now `NPM_CONFIG_PREFIX` points at the job's prefix and its bins come first on `PATH`; npm's cache stays shared. A prefix the workflow names itself, `sudo npm install -g` and `npm config set prefix` still reach the host. nvm refuses the variable, so a step that loads nvm runs without it, from the start when its text shows nvm and once more when its output shows the refusal; its output says so and the JSON lists it under `no_npm_prefix`. `docs/ci-gates.md` names two nvm shapes this still gets wrong.
- The session-start "Next TODO" line reads TODO.md the way it renders (#279). A `#` inside a fenced block no longer ends an owner section, and a `- [ ]` inside one is not an item. An owner phrase wrapped onto an item's later lines now skips the item, where only the first line was read. The priority markers and owner phrases are each written once. List items and fences follow CommonMark's column rules; the differences that remain are listed in the PR. On this repository's TODO.md the pick is unchanged.
- `ci-local.py --clean-home --json` prints only the record on stdout (#280). The `clean HOME: …` banner went to stdout ahead of the JSON, so every reader of a clean-home record (`land-pr.py --record`, `/green`) failed to parse it. The banner now goes to stderr; the text summary still ends with `[clean HOME]`.
- The bundled resolve-eval cases take their pytest from the worker's launcher (#285). The three `synthetic-*` fixtures ran `python -m pytest`, whose pytest came from the user site under `$HOME`. With `HOME` pointed elsewhere, 3 of the 15 tests in `test_resolve_eval.py` failed and the dry run reported `UNMEASURED: 3/3`. The fixtures now carry a `{pytest}` placeholder, which only bundled cases expand, through `worker_utils._pytest_launcher`. A user-supplied `test_cmd` runs as given: the old `resolve_interpreter`, which rewrote a leading `python` in any instance's command, is removed.
- Every Codex profile gets Clade's hooks and agents (#287). A profile (`CODEX_HOME=~/.codex-profiles/<name>`) reads its own `hooks.json` and `agents/`, but `install.sh` wrote only `~/.codex`, so a profile with files of its own ran none of the ten Clade hook wirings (the author's daily-use profile held 0 of 10). `install.sh` now merges the hooks into each profile's own `hooks.json` and installs the agents into its own `agents/`, by the rule it uses for `~/.codex`: an entry the profile owns, or one missing from a directory Codex has used as its home, which is then created. It never writes through a link, and reports each file on its own line.
- An optional library that fails to source no longer aborts the `set -e` sync scripts under bash 3.2 (#288). Under `set -e`, bash 3.2.57 exits when `source` fails, even inside `||` or an `if` test; bash 5 does not. Six sites in five scripts (`memory-sync.sh`, `sync-health.sh`, `sync-push.sh` twice, `sync-setup.sh`, and the remote step of `fleet-install.sh --apply`) relied on bash 5, so on macOS a missing library stopped a push or every later health check. Each now turns errexit off around the source. The remote step checks the file first instead, because a POSIX `sh` exits on a failed `.` with or without `set -e`. `tests/lib/source-shape.sh` pins the shape, since CI's bash 5 cannot see a regression.
- The sync backoff file's numbers are read as decimal (#291). A leading zero went into bash arithmetic as octal. With a prior count of `09`, a conflict-marker run of `sync-push.sh` lost its `exit 1` to the arithmetic error, committed the markers into the store, deleted the backoff file and exited 0; `memory-sync.sh` opened the window early on `07000` and skipped the breaker on `08000`. Both fields are now read with `10#` after their digit check. The health test no longer computes its expected times with the hook's own formula: it expects literal strings under fixed POSIX zones.
- `/loop`'s leftover sweep no longer commits worker logs, `node_modules` or nested git repositories (#292). It committed every path `git status` listed except the loop's own bookkeeping, which once swept the 13,053 files of a run's shadow checkpoint repositories into one repository's main branch and pushed them. It now also skips `logs/claude-tasks/`, `node_modules` at any depth, and any path inside another git repository (a `.git` entry or a bare git dir), and warns once for each nested repository, with a count of the paths it skipped.
- The `/loop` supervisor reads its prompt on stdin, and the loop context bounds `git status` (#302). The prompt, which holds the whole goal file and `.claude/loop-context.md`, was a single argv element, and Linux refuses one over 128 KiB: a dirty tree (13,094 status lines in one run) failed with `Argument list too long`, exit 126, before claude started. The prompt now goes in on a here-string, and the context's `git status -sb --untracked-files=normal` stops at 200 lines and counts the rest.
- `pre-tool-guardian` fails closed: it is wired with `"onFailure": "block"` and a 15 s timeout, up from 5 s (#289). On Claude Code 2.1.331 a guardian timeout still ran the command unchecked: on 2026-11-26 that was 7 of the 283 Bash calls of one Workflow run whose own builds starved its cgroup scope. A CLI older than 2.1.295 ignores the key. `secret-scanner` stays fail-open, because its contract is that it never blocks. The other checks queued for the 2.1.331 upgrade changed nothing; `docs/research/2026-11-26-claude-code-2.1.331-rechecks.md` gives each verdict.
- Every hook matcher Clade writes for Kimi Code is anchored (#290). Kimi applies a matcher as an unanchored JavaScript RegExp (read in 2.7.3's `matchHooks.ts`), so `Edit|Write` also selected MCP tools such as `mcp__notes__Write`, and `Bash` selected `mcp__shell__Bash`. `install.sh` now writes every non-empty matcher as `^(…)$`, and rewrites an older unanchored Clade entry in place instead of adding a second one. An empty matcher still means all.
- `init-profile` is visible to the model under Kimi Code (#301). The skill scanner read its "the SessionStart hook will inject" lines as the Claude hook lifecycle, so the Kimi skill view hid the skill. Kimi delivers `session-context.sh` on the first prompt through `--once-per-session`, though, so the skill works there. A SessionStart context injection now counts as adapted when every hook it names is delivered that way. `iloop` stays Claude-only.
- Codex plugin skill descriptions no longer read "Codex, Codex" or carry literal backslashes (#299). `regen-codex-plugin.py` replaced "Claude Code" with "Codex" even in text that already named Codex, and did not decode the YAML escapes in a quoted description, so `next` reached the model as `\"What should I work on next?\"`. Quoted scalars are now decoded as a YAML loader does, and the runtime-name rewrites skip a paragraph, list or table that already names Codex. Five generated skills change: `next`, `tasks`, `linear`, `web-search` and `verify`.
- `pre-tool-guardian.sh` refuses or rewrites a Bash command over 128 KiB like any other, instead of letting it run unchecked (#295). Every deny reason put the whole command into one `jq --arg`, and Linux refuses a single argument over 131,072 bytes, so jq never started and the hook exited 0 with no decision, which `onFailure: "block"` does not catch. Values now reach jq on stdin, reasons quote the first 2,000 characters with a clip marker, a failed deny prints a fixed deny, and a failed rewrite refuses the call. The pkill rule no longer takes quadratic time on a long command (40 s on 286 KB). No Bash call in the author's transcripts over 30 days exceeded the limit (0 of about 432,000), so this was latent.
- A worker checkpoint holds exactly what `git add -A` in the worker's worktree would stage (#297). The shadow repository is new, so its own `info/exclude` was empty, and files that only the worktree's `.git/info/exclude` ignored went into the snapshot; in practice those are Claude Code's runtime files. The hook now copies the worktree's `info/exclude` (from the common git dir for a linked worktree), passes its `core.excludesFile`, drops from the shadow's index any untracked path a rule now matches, and records a tracked file that a rule matches. It stays fail-open and runs under bash 3.2.
- `ci-local.py` now runs what a GitHub runner would on three shapes it got wrong when two repositories moved their CI to owned hardware on 2026-11-21. (1) Runner labels are compared case-insensitively, as GitHub does, so `runs-on: [self-hosted, macOS, macserver-public]` is a platform skip on Linux instead of a job whose macOS steps ran there; an `X64`/`ARM64`/`ARM` label or a hosted `-arm` image is an architecture skip, and the labels under a bare `runs-on:` (a `- label` list, a `group:`/`labels:` mapping) are read, a comment is not. (2) A workflow whose push trigger filters on `tags:` alone, with no other trigger that a branch push or pull request fires, is a tag tier: skipped with its reason on a head that carries no tag, as a schedule tier is, and run on a tagged head, with `--all` (which names it) or by `--job`. A `release.yml` whose tag-equals-version check failed on every branch head no longer turns the run red. (3) Each job gets an empty `$RUNNER_TEMP`, `$GITHUB_WORKSPACE`, and fresh `$GITHUB_ENV`, `$GITHUB_PATH`, `$GITHUB_OUTPUT`, `$GITHUB_STEP_SUMMARY` and `$GITHUB_STATE` files per step. A `$GITHUB_ENV` write reaches the later steps of that job above the job's `env:` and below the step's own, a `$GITHUB_PATH` entry goes first on their `PATH`, and a file the runner could not read fails the step that wrote it. Before, `echo dir >> "$GITHUB_PATH"` failed, and inside a hosted job a step wrote into the outer job's files. Outputs are written but not read: `${{ steps.<id>.outputs.* }}` stays unproven, and an expression `runs-on:` stays unproven too. The new code is `configs/scripts/ci_local_runner.py`, imported by `ci-local.py`, which sits at the 1,500-line cap; `install.sh` copies it beside the script and the Codex `green` skill bundles it. `tests/lib/ci-local-runner.sh` adds the cases and 22 mutations, each red with its fix removed.
- The weekly Dependency Audit job is green again. `npm audit --audit-level=high` in `orchestrator/web` reported two high advisories against the lockfile: vite 6.4.3 (`GHSA-9jrq-w75r-8gcw`, `GHSA-rq7h-c2jc-7f22`, and the `launch-editor` it bundles, `GHSA-698v-4r3x-3vcv`, `GHSA-r825-w8mm-5pxw`, `GHSA-587h-7wmj-h5pm`) and source-map-js 1.2.1 (`GHSA-68fv-2mgg-jv7q`). The scheduled CI run failed on that step in all six runs from 2026-10-12 to 2026-11-16. `npm audit fix`, not `--force`, moves vite to 6.4.6 and source-map-js to 1.2.4, both patch-level inside the existing ranges; `package.json`, `--audit-level` and the job are unchanged. Verified as CI runs it: `npm ci`, the audit (0 vulnerabilities), the build, and the 11 Playwright tests against the vite dev server.

- `kimi-usage` no longer leaves a `kimi web` running when the server fails to answer within its 30 s boot window. `SpawnedServer.__enter__` raised from the boot loop, and a raise from `__enter__` skips `__exit__`, so the spawned server stayed up on the user's Kimi login, refreshing its tokens after the caller had given up. It now stops the server before re-raising. `test_a_server_that_never_boots_is_stopped` boots a `kimi` that never serves and fails on the old code.

- The dotfiles sync store now keeps Claude Code's auto-dream lock (`.consolidate-lock`) and session logs (`projects-memory/*/logs/`) out of git, and `sync-health.sh` warns at 80% of the native MEMORY.md cap of 25,000 characters instead of 25,600 bytes. Claude Code 2.1.283 ships a background memory consolidation (auto-dream) that is switched off server-side on the author's account; it has never fired on the author's host (no `.consolidate-lock` under any Claude config dir or the store, and none in the store's history). If the flag opened, `sync-push.sh` would commit the lock — a per-host PID whose mtime is the dream clock, so a pull on another machine would reset that machine's clock — and push raw session logs to GitHub. The cap was read from the binary (`Z3=25000`, compared with the trimmed index's string length); counting bytes keeps the warning early, never late, on non-ASCII indexes. Existing stores gain the two patterns on their next push.

- `/loop`'s two documented goal formats can now converge. The goal example in the loop skill was plain bullets, which the runner counts as `Goal: 0 open / 0 total`, so convergence was unmeasurable; `configs/templates/loop-goal.md` carried 18 checkboxes, 15 of them Verification Checklist lines no task can tick (9 Auto-Verifiable, 6 Human-Verifiable), so a goal written from it could never converge. The example's requirements are now `- [ ]` items and its success criteria are labelled as enforced by the verify command or `--holdout`; the template's checklist lines are plain bullets the supervisor reads and the loop never counts, and it no longer claims workers tick them or that `.claude/blockers.md` gates merge. `tests/test-loop.sh` feeds both formats to the real runner (red on the old files, green now). Found while reading Rieseberg's ambition post against Clade ([note](docs/research/2026-11-09-rieseberg-ambition.md)), but a defect of its own.

- `/loop` no longer checks off a goal item whose worker changed nothing. A worker that gives up the Tier-2 way ("skip, log, continue", in every task brief) exits 0 having changed nothing; both worker runners counted that as a success, `node_verify` passes an iteration with no changed files, and the coordinator marked the item done, so a run could report `CONVERGED` with no work done. Reproduced under both runners (`--max-workers 1` → `run-tasks.sh`, `2` → `run-tasks-parallel.sh`). The runners now record a per-task outcome (`changed` / `unchanged` / `failed`) to `CLADE_TASK_OUTCOMES`, using a working-tree content hash taken through a copy of the index, or for a merged worktree branch its diff from the merge base. `loop_goal.py` takes the file through a required `--outcomes` flag, checks only items whose task is `changed`, logs the rest as withheld, and refuses without the file. `tests/test-loop-goal.sh` gains 13 checks; 7 of its 8 end-to-end checks fail on the previous code, and three mutations (classifier always `changed`, merge result defaulting to `changed`, parallel merge loop not recording) each turn the suite red.

- Project auto-memory now reaches the dotfiles sync store, so it has git history. `sync-link-projects.sh` (run by `sync-pull.sh` at session start) had four defects. It matched projects by basename with `find -maxdepth 3 -name`, case-sensitive and first hit wins, so `projects-memory/clade` resolved to a repository's `.git/clade` and never to `~/projects/Clade`. Its encoder dropped the leading `-`, so every link it made sat in a directory Claude Code never reads. `((linked++))` under `set -e` killed it after its first entry. And nothing ever moved a local memory directory into the store. On the author's main host that left 24 non-empty memory directories (29 in all) in no repository, including the one this repository's sessions load. The linker now scans `~/.claude/projects`, `$CLAUDE_CONFIG_DIR/projects` and every `~/.claude-profiles/*/projects`, and runs three passes. *Adopt* copies a real memory directory into `projects-memory/<key>/` with a `.project-path` (its path under `$HOME`) in one tar pipe, checks every file by cksum, replaces it with a symlink and keeps the original as `memory.pre-sync-<stamp>`. *Prune* removes only links that are provably wrong: into an entry whose `.project-path` names another project, or at a slug no memory root on the machine produces. *Link* creates a missing link at the slug Claude Code reads (non-alphanumerics to `-`, read from the 2.1.283 binary, which keys memory by the canonical git root) and never replaces one. A private project (`private-projects` or `conversation-mode`) is skipped by all three, and a link it already has into the store is replaced by a verified local copy. The commit is decided by the store's own `git status`, so an adoption whose commit was lost to a killed run or a held lock is committed by the next run. A store copy holding a different version of a file, or a store name owned by another project, is a conflict: nothing moves, and it is written to `~/.claude/.sync-memory-conflicts`, which `sync-health.sh` prints at every session start until it is resolved, and once a day to `~/.claude/.sync-conflicts.log`. The hook times out at 30 s, so adoption starts no directory after `CLADE_SYNC_LINK_BUDGET` seconds (default 10) and the next session resumes. On a copy of that host's layout, at load 73-83 on 32 cores, the first run took 15.0 s with nothing deferred and later runs about 4 s; with a 2 s budget the same backlog finished over four sessions. `--dry-run` prints what would change. `tests/test-sync-link-projects.sh` (114 cases) reads the memory through the link, the store's git log and what `sync-health.sh` prints. 64 of the cases fail on the old linker and 29 on this change's first version, and each of 39 guard mutations turns the suite red. Not done: memory directories whose project is gone from the machine stay local (6 on that host; the slug is lossy and no transcript survives), the 15 legacy basename entries are neither merged nor renamed, and `memory-sync.sh` still commits at write time only under `~/.claude/projects`, so an edit made in a profile reaches git at the next session start.

- The correction detector no longer reads a hedge, a question or a paste as
  the user correcting Claude. On one machine, bare "应该" — in spoken Chinese
  usually "probably" — was the only trigger for 80 of 230 recorded
  corrections; "要不要" ("whether") fired because it contains 不要; and pages
  pasted into a prompt brought their own "Go back" and "actually". Each false
  fire told the model a correction was detected and to write a rule, which is
  how a project collected rules about remarks that corrected nothing. Matching
  now skips `<pasted_content>` blocks and 要不要, keeps 你应该 and 不应该, and the
  notice names the keyword and asks the model to decide whether the user is
  rejecting anything before it writes a rule. Replaying all 230 recorded
  triggers: 215 fired before, 134 now, none newly.

- The stop-completeness check no longer sends the assistant back while it is
  waiting on the user. Claude Code hands a Stop prompt hook to its evaluator as
  a condition to judge — ok:true when the condition is met — and the prompt
  opened with "all user tasks are complete", so a turn that ended on a question
  to the user, whose larger goal was not done yet, judged not met. The
  assistant was then sent back to say it was waiting, to print a bare
  `{"ok":true}` into the conversation, or to answer for the user: all 15 field
  blocks sampled on one machine were stops of that kind, and three of them had
  it pick a phone colour, a watch material and a band on the user's behalf.
  The prompt is now the condition "the assistant may stop now", with waiting
  on the user, on background work (`background_tasks`) or on a second pass
  (`stop_hook_active`) all counting as met; the old prompt carried no
  `$ARGUMENTS`, so the evaluator never saw those two fields. Measured on Haiku
  4.5, the default evaluator: on those 15 field stops the deployed prompt sent
  back 7 of 45 judgements, main's 3 of 45, this one 0 of 90; on the synthetic
  set main's prompt blocked a second pass 3 of 3 times and let 2 of 18 undone
  stops through as "background work", this one 0 and 0.
  `tests/evals/stop_completeness_eval.py` reruns the synthetic set; it calls a
  real model, so it is opt-in and not in CI.

- Skills nobody had used yet could not be auto-selected. Claude Code lists
  skills to the model inside a character budget (context window × bytes per
  token × `skillListingBudgetFraction`, default 1% — 8,000 characters on a
  200k model) and, over budget, keeps descriptions in order of a per-skill
  usage score and lists the rest by name only; a never-used skill scores 0.
  Measured on 2026-09-20 with Claude Code 2.1.258: the listing was 66,408
  characters over 166 skills, 103 of Clade's 144 skills had never been used,
  and stock settings dropped all 142 Clade descriptions on a 200k model and
  95 on a 1M model. `configs/settings-skill-overrides.json` (generated by
  `regen-skill-overrides.py`, drift-gated) now lists every blog/seo/ads
  sub-skill as `name-only` — still routed by its hub through the Skill tool —
  and sets the fraction to 0.06; `install.sh` merges it into
  `~/.claude/settings.json` with the user's own entries winning.
  `check-skill-listing.py` reimplements the budget arithmetic, gates that the
  model-facing listing fits a fresh 200k install, and shows what this machine's
  history keeps (`--usage ~/.claude.json`) or the stock situation
  (`--no-overrides`). After the change a 200k Haiku session picked the intended
  skill for all seven prompts aimed at the newest skills.
- fast-run changes an open pull request's body through the REST API (`gh api --method PATCH repos/{owner}/{repo}/pulls/N -F body=@file`) instead of `gh pr edit`. gh 2.45, the version an Ubuntu package still ships, asks GraphQL for the pull request's `projectCards` on every `pr edit`; GitHub refuses that field since it retired Projects (classic), so the edit always failed. The dispatcher retries the pull request step every 30 seconds and never blocks it, so a task whose body had to change after its pull request opened (the gate's result, a new attempt) waited forever with nothing to say so. On 2026-12-01, in a private repository, one such task waited 12 minutes on this step, from its push (03:17:38Z) to a daemon restart with a REST wrapper as its gh (03:29:28Z), and would have waited on. The self-test's fake gh now answers `pr edit` with gh 2.45's error, so a return to `gh pr edit` turns `attempts_run_out` red; that mutation is in `orchestrator/tests/can_fire/fast_run.py`. A run already started keeps the code it loaded: give it `settings.commands.gh` pointing at a wrapper, or restart its daemon after reinstalling.

### Added

- `mainline-ci.py tick --github-status CONTEXT` posts each tested main commit's result as a GitHub commit status under that context, so a red main shows on the forge beside the commit, not only in the runner's own records. A tick posts `pending` when the gate starts, `success` for green, and `failure` for red or flaky. Once the bisect ends it posts a second `failure` that names the culprit merge, or says the tree was not bisected and why. If git fails mid-run, the `pending` becomes `error`. A head whose tree was already tested gets nothing: the status sits on the commit that tree was tested at. The post goes through `gh api` to the repository that the fetched remote's URL names, not the one `gh` would pick (it tries an `upstream` remote first), and a post that fails is printed and never changes the tick's exit code. Without the option, `gh` is never called. Until now a red main was written to `red/<sha8>.json` and, with `--blockers`, to one line of a file on the runner's host, where nobody merging a pull request looks.
- `configs/scripts/fast-run.py` (快跑) runs a task graph to merged pull requests with no one watching. The plan is a `/tasks` plan whose tasks also name a `verify` command; `start` imports it and returns, and a daemon under `systemd --user` does the rest. Each ready task gets its own worktree and a headless `claude -p`, `codex exec` or `kimi -p` worker. Once the worker exits, the dispatcher itself checks that it committed, left a clean tree and touched only the files the task owns, then runs `verify`, the repository gate once per head (`ci-local.py --json`), and `land-pr.py`; any failure becomes the next attempt's brief. Width is the ready tasks, capped by per-runtime slots and memory admission; effort comes from a table by task kind and is never lowered to go faster. A stalled worker is stopped, a rate-limited runtime is cooled down without spending an attempt, a `BLOCKED:` report stops only that task and its dependents, and a restarted daemon adopts the workers still running. `--self-test` runs 33 scenarios and 6 unit groups offline, and 87 mutations in `orchestrator/tests/can_fire/fast_run.py` must each turn it red; it passes on macOS too, where the daemon runs as a detached process. A run on 2026-11-28 merged one task per runtime through the real claude, codex and kimi CLIs and the real `ci-local.py`, with gh and land-pr faked. Reference: `docs/reference/fast-run.md`; research: `docs/research/2026-11-28-fast-run-dispatcher.md`.
- fast-run lands a merge the forge refused again, instead of blocking at once. When `land-pr.py` exits 18 (the forge refused the merge: a required check still running, a review not yet given, a branch rule that admits merges only at certain times), the task stays in `landing` and is landed again with the same gate record, after `backoff_seconds` doubling up to `backoff_cap_seconds`; no worker, verify or gate runs again. It blocks only once the forge has kept refusing for `land_refused_minutes` (new setting, default 60; 0 blocks on the first refusal, as before), and the reason says how many times and for how long, and quotes the forge's last answer. Each refusal is a `land-refused` event carrying the numbers that decided it (elapsed, delay, window, retry). An `unblock` restarts that clock, and refused lands no longer use up the three tries a git or gh failure gets. On 2026-11-30 four tasks of one run blocked on exit 18 while they waited for a release slot. Two self-test scenarios and six mutations pin it.
- fast-run checks the base when a gate fails, and holds the tasks that fail only what the base fails. In the owner's runs on 2026-11-30, a UI test that already failed on the base failed two tasks' gates (after 14 min 40 s and 18 min 29 s), and in another repository four workers each spent an attempt finding the same red base and reported it separately: a worker that commits nothing after a red gate blocks with its report, but each task still spent one attempt, and the owner got one report per task. Now, under the new setting `check_base` (default true), a gate that fails on named steps (`<workflow> › <job> › <step>`, or "the gate command" for a configured one) makes the dispatcher gate the commit the branch was built on, `merge-base(head, <remote>/<base>)`, with the same gate: once per base commit per run, in a detached worktree, holding a gate slot, its record in `gates/base-<sha12>.json`, while the task waits in the new phase `base_wait`. Red there on exactly the same steps, the task is held: blocked rather than sent back, with a next brief that says to merge the base. Each red base is reported once, however many tasks it holds: one `red-base` event, one entry in the repository's `.claude/blockers.md`, and one group in the run's `blockers.md` listing the tasks it holds with their `unblock` commands. A base that passes, or that could not be gated (a timeout, a failed env bootstrap, an unreadable record), sends the task back as before, saying why; a base that fails other steps sends it back naming which of its steps fail there too. A merge in the run gates the new tip once and releases every held task whose steps pass there; a task whose verdict comes from a tip that another merge has since passed is checked again on the newest tip. `unblock` releases one at once, also while it waits on that re-check, and `check_base: false` keeps the old behaviour. Twelve self-test scenarios, in the new `fast_run_selftest_base.py`, and 28 mutations pin it.
- `/fast-run` (快跑) starts the dispatcher from a chat: say 快跑 once the goal is in the conversation, or `/fast-run <goal>` (`$clade:fast-run` in Codex, `/skill:fast-run` in Kimi Code). The session checks that `fast-run.py`, `gh` and an `origin` remote are there, reads the repository's gate (`ci-local.py --list`) and its `Env bootstrap:` line, and cuts the goal into tasks that each own their files and name a `verify` command (`references/planning.md`: one task is one pull request, width comes from independent file sets, and shared files land in one last task). It validates the plan, starts it, and clears the blockers it can while the chat lasts. It never launches another agent CLI itself; the dispatcher starts every worker. The Codex plugin bundles the dispatcher, its modules, `ci-local.py` and `land-pr.py` beside the skill, and a test runs the bundled `validate` on the skill's example plan with an empty HOME. The delegation rules in `configs/CLAUDE.md`, `CODEX_AGENTS.md` and `KIMI_AGENTS.md` now send parallel writes to fast-run and name 快跑 as an explicit request for workers from every installed runtime.
- `branch-sweep.py` reports every remote branch of a repository by class and, with `--apply`, deletes only those whose tip is the head of a PR merged over a day ago. Those lose nothing: the PR keeps the commits and its page restores the branch. Open PRs, the bases of open PRs, protected branches, `archive/` and `backup/` branches, branches whose tip moved after their PR merged, closed and PR-less branches are kept, and the last two are listed for a person to decide. A PR merged within `--min-age-hours` (24) waits, because the session that merged it may still be on the branch. `--apply` writes a log with each branch, sha, PR and a restore command first, refuses from a checkout of another repository, and deletes under a lease on the sha it read, so a branch pushed to in between is refused (exit 3), not lost. `--enable-auto-delete` sets `delete_branch_on_merge`; `--apply` never changes that setting. On 2026-11-27 this repository held 19 branches, every one the exact head of a merged PR; they are deleted and its `delete_branch_on_merge` is on. `/merge-pr` points at the sweep for branches an earlier session left behind.
- `doc-align.py apply` and `sync` name each rewritten row that carries a date (#294). A sync could rewrite a count inside a dated verification row and say nothing about the date: on 2026-10-23 it set a hook count to 35 under a 2026-07-13 date, a day the 33rd hook did not exist. After writing its fixes it now lists each such row, as it reads after the fix, under "re-verify, then update its date". It only reports: the fix stands, the date is never bumped, and the exit code is unchanged. A new `--self-test` drives the CLI on fixture repositories.
- `configs/CLAUDE.md` has a shrink-only size ceiling (#296). `install.sh` installs the template as the global CLAUDE.md, which Claude Code loads into every session and warns about past 40,000 characters. No gate measured it, and it grew from 20,322 characters (2026-10-17) to 32,376 (2026-11-26). `test_conventions.py` now fails when the template is over 32,555 bytes, its size on 2026-11-26, and when it is more than 1,000 bytes under that ceiling, so a cut lowers the ceiling in the same diff. No guidance was cut.
- `uninstall.sh` takes Clade's Codex and Kimi hook wiring out again, and only that (#298). After `install.sh` then `uninstall.sh`, `~/.codex/hooks.json` still held all 10 Clade handlers and `~/.kimi-code/config.toml` all 12 Clade `[[hooks]]` entries, each wrapping a hook the uninstall had just deleted. `codex-hooks-merge.py --remove` takes out every handler whose command starts with Clade's adapter, in `~/.codex/hooks.json` and in each profile's own copy, and any group it leaves empty. A user's handlers stay, and one whose positional trust key moves is named, so it can be reviewed again in `/hooks`. The adapter directory goes once no `hooks.json` names it. Clade's Kimi `[[hooks]]` tables are removed, and where `tomllib` exists the result must parse to the original minus exactly those entries. `config.toml` and Codex trust state are never touched.
- `/linear ABC-123` works one Linear issue as one delivery, in Claude Code, Codex and Kimi Code. It reads the issue through Linear's MCP server (`https://mcp.linear.app/mcp`; the skill gives each runtime's one-line setup), stops if the issue is closed, someone else's, or already has an open PR, and otherwise starts a delivery with `--issue` on an `abc-123-<slug>` branch, gates it locally and opens a PR that begins `Fixes ABC-123`, so Linear's GitHub integration moves the issue. It drafts a verdict-first comment for the issue and posts it only after the owner says yes; it changes nothing in Linear on its own. The research behind it is `docs/research/2026-11-26-linear-integration.md`.
- A delivery can name the tracker issue it works on. `delivery start --issue ABC-123` (a Linear or Jira key, or a GitHub `#123`) stores the key upper-case, keeps it across resumes like the branch, and shows it in `show` and `evidence`; a malformed key is refused before any state is written. `/create-pr` then opens the PR body with `Fixes ABC-123`, or `Part of ABC-123` for one of several PRs, which are the words Linear and GitHub link and close an issue by.
- **Merge, then test: no queue, no re-gate** — a new global rule in `configs/CLAUDE.md`, with two scripts behind it. A PR is gated once, on its own head, and merges when that record is green for the exact head and the head merges cleanly into the current default branch; main moving afterwards is never a reason to gate it again. `land-pr.py <pr> --record gate.json` checks the PR is open, not a draft and based on the default branch, that the record names its head and is green (the tiny `{head, exit, summary, ended}` format, or `ci-local.py --json` output, which now carries `head`, `dirty`, `exit` and `ended`), and that `git merge-tree --write-tree` against the freshly fetched default branch is clean; it then runs `gh pr merge --match-head-commit <head>` and waits for `mergedAt`, with exit codes 10-21 naming each refusal. `mainline-ci.py tick` is one tick of a post-merge runner: under a lock (exit 75 when held) it tests each new default-branch tree once in a dedicated worktree, re-runs a red one to classify it flaky, and bisects the first-parent merges since the last green record within `--max-probes`, writing `history.jsonl`, an atomic `latest.json` and `red/<sha8>.json` naming the culprit or saying why it is unbisected; `mainline-ci.py status` exits 0 while a green record is younger than `--fresh-hours` (36), falling back past a red latest. Systemd examples: `configs/templates/mainline-ci.{service,timer}.example`. Versions come from pending notes at the release cut (`/ship` now prefers changesets, towncrier, scriv or release-please). `/merge-pr`, `/create-pr`, `delivery` and the new-project template state the merge condition; `delivery` no longer tells an agent to sync when the base moved. Evidence, from a private repository on 2026-11-10: each PR ran about three 17-minute full suites (its head plus re-gates after main moved), per-PR version bumps made 28 renumber commits in one day, and coverage-based selection over 37 PRs still picked 91% of test-seconds. 19 shared cases (`merge_then_test_cases.py`) run as both scripts' `--self-test` and as `test_land_pr.py`/`test_mainline_ci.py`; 29 mutations in `can_fire/merge_then_test.py` each turn a self-test red. The Codex plugin's merge-pr skill bundles `land-pr.py`, and its cache stamp is refreshed.
- `/loop` remembers failed attempts. The supervisor used to see only commit counts per iteration, so a task that failed or changed nothing left no trace it could read, and the next iteration planned it again the same way. A goal item that could never land was attempted every iteration until `--max-iter` (4 times in 4 iterations, measured on the previous code). Now `loop_attempts.py` records every task after the gates in `<state>-attempts.jsonl`: whether it landed and, if not, why, including the worker's own final message from its stream-json log. The next supervisor prompt gets a "Prior attempts that did not land" section for every still-open item. After 3 misses (one attempt plus two refinements, the engineering budget ScientistTwo gives an idea before pruning it, arXiv:2609.19644 appendix A.2), the item is parked in `.claude/skipped.md` and tasks bound to it are dropped, with each drop logged. A fresh run starts an empty ledger; `--resume` keeps it. Worker outcome lines gain an optional third column, the worker's log path. `tests/test-loop-goal.sh` gains 22 checks under both runners. 18 fail on the previous scripts, and 7 mutations each turn the suite red: no fresh-start truncation, filter bypassed, context not hydrated, worker message unread, a park entry written per miss, open-item scoping removed, and the serial log path dropped.

- A privacy guard at the sync store's exit. `sync-push.sh` refuses to push
  anything that names a private project (`~/.claude/private-projects`) or a
  private keyword (`~/.claude/private-keywords`): matching lines are removed from
  append-only logs, any other matching file is withheld and logged. Session start
  registers conversation-mode projects there automatically, and a session marked
  in `~/.claude/private-sessions/` gets the conversation-mode correction notice
  wherever it started. Written after one machine's store had pushed 87 previews
  of a personal conversation to GitHub.

- Conversation-mode projects. A repository that is a conversation rather than a
  codebase — a persona, a journal — can declare it with
  `.claude/conversation-mode`. There the correction notice asks for a one-line
  fix instead of a rule and points at the project's own lesson file; session
  start keeps git state, handoffs, the project's rules and the language rule,
  and drops the host fingerprint, other projects' rules, model and verify
  guidance and skill routing; and project rules are no longer auto-promoted into
  CLAUDE.md. Conversation text also stays out of `cross-project-rules.jsonl`,
  which syncs to the dotfiles store's remote: one machine's copy already held 87
  prompt previews from such a repository. Written for a persona repository that
  had promoted 103 rules, 90,172 characters, into every chat. See
  docs/configuration.md.

- `/reverse-engineer-anything`, absorbed from [morluto/rea](https://github.com/morluto/rea)
  (MIT, commit `d28b41e`) via `/equip` — the project's first Layout-F
  (`.agents/skills/`) upstream. The skill carries REA's investigation workflow
  (target routing, evidence paging, staged investigations) plus six per-target
  references, byte-identical to upstream so future `/equip sync rea` runs stay
  clean 3-way merges; the REA engine itself remains an external `rea-agents`
  npm package the user installs separately (`npx rea-agents setup`, DEP-01 in
  the audit). Two maintainer-internal upstream skills were screened and
  skipped. To make the layout auditable at all, `equip_common.py`'s
  `detect_upstream_skills_dir()` now also probes `.agents/skills/` — the
  AGENTS.md open-standard path — documented as Layout F in
  `configs/skills/equip/references/project-layouts.md` and covered by
  `test_equip.py`. Codex disposition: `specialized-opt-in-workflows`.

- `/frontend-design` now carries "design sense" as checkable rules instead of
  adjectives. `references/design-rules.md` states the 4-px spacing grid, the
  type-scale caps (at most 2 families, 4–6 sizes, 3–4 weights), the motion
  duration table, the state list, the four review widths and the marketing
  copy ban, each phrased so a lint, a screenshot or a grep can check it;
  `references/design-review.md` is the screenshot loop with a P0–P3 severity
  ladder, twenty review questions and a per-page Definition of Done. The
  pipeline gains a Style DNA step, three materially different directions for
  greenfield work, a component lab before business pages and one
  representative page before the rest. `design-lint source <dir>` is the
  static half of those rules — spacing grid, type and geometry scales, motion
  table, token discipline, copy — on CSS/SCSS, HTML, JSX/TSX, Vue, Svelte and
  Astro trees, FAIL only on the two accessibility floors and WARN with the
  measured sites elsewhere; the fix it found on the way is that a `:focus`
  rule that removes the outline no longer counts as restoring it, in the
  `html` lane too. `configs/rules/frontend.md` injects the short form at the
  moment a UI file is edited. `references/signature-motion.md` covers the one
  place allowed past the motion table — hero intros and scroll-driven product
  stories: the vocabulary (scrub, pin, scrollytelling, choreography), the two
  archetypes with their budgets (intro 1.8–2.6 s in four beats, idle at most
  one micro-motion per 8–12 s, pointer 4–12 px / 2–5°, a pinned 100vh scene
  over 400–500vh), the four implementation routes and when each fits (frame
  sequence + canvas + ScrollTrigger by default, real-time 3D only when the
  user controls the product), the semantic-motion rule with a worked example
  for a detection product, and the storyboard table that precedes any code.
  `design-lint source` reads `.js`/`.ts` for three runtime checks only:
  scroll-jacking (`wheel`/`touchmove` + `preventDefault`, page-snapping
  libraries), an uncapped `devicePixelRatio`, and a render loop with no
  visibility gate.
- `/kimi-usage`: Kimi Code plan-quota usage (5-hour, weekly where the plan has
  one, monthly with its kimi/code split) against Clade's 95% target pace, plus
  `setup` / `style` / `theme` for the Kimi footer. `install.sh` now wires
  `[status_line]` in `~/.kimi-code/tui.toml` to Clade's indicator when Kimi
  Code is present and no user-authored status line command exists —
  `Clade git:(main)  ● +3% (29d) · 5h 0% (5h)` (Kimi's own `[status_line]
  items` list adds the mode badge or model back)
  — the Kimi counterpart of the Claude Code status line and `codex-usage
  setup`. The data path is Kimi's documented local server API (`kimi web`,
  `GET /api/v1/oauth/usage`, loopback token), reusing a running instance or
  starting one for the call; the OAuth credential file is never read.

## [0.3.1] — 2026-09-02

### Security

- The orchestrator control plane required no authentication. Every route and
  both WebSockets answered anyone who could open the socket, and `start.sh`
  binds `0.0.0.0` whenever it detects Tailscale — the documented way to run
  the server — so "it is only on loopback" was never true. Any mutating route
  can open a session whose workers run with permissions bypassed as the
  account that started the server, and `GET /api/settings` returned
  `webhook_secret` and the usage-hub tokens verbatim. A bearer token is now
  required by ASGI middleware, which — unlike `BaseHTTPMiddleware` — also sees
  WebSocket scopes. Default-closed on the same terms already set for
  `webhook_secret`: no token configured means reject, unless
  `api_allow_unauthenticated` says otherwise. The token is minted on first
  start into the settings file the saver already chmods 0600. Three exemptions
  are argued in `orchestrator/api_auth.py`: the SPA shell and the version
  probe, the signed GitHub webhook, and usage ingest — but only while
  `usage_ingest_token` is set, which closes that endpoint's old
  empty-means-open default rather than inheriting it
- Settings secrets are masked by key-name suffix on the way out, and a save
  that echoes a mask back leaves the stored value alone. The settings panel
  round-trips the whole object, so without that the first save would have
  overwritten every secret with its own mask
- CORS admitted every origin. `allow_origins` is an exact-match list, so the
  `http://localhost:*` default matched nothing while the regex beside it
  granted the request on its own. The regex now covers `https` (a TLS front
  end is no longer silently blocked) and is pinned to Tailscale's actual CGNAT
  range `100.64.0.0/10` — it had held a CORS grant over all of `100.0.0.0/8`,
  most of which is publicly routable. Configured origins are whitespace-stripped
  before the exact-match compare, so ` http://b` from a space-separated value
  no longer silently matches nothing
- A worktree bounds the working tree, not `.git`. From inside a worker's
  worktree, `git rev-parse --git-common-dir` resolves to the parent repository,
  so an agent could write `<main>/.git/hooks/pre-commit` and have it execute on
  the operator's next commit. Workers now snapshot the parent repo's hooks and
  config before spawning and refuse to verify or commit if either moved
  (`worker_git_surface_guard`, default on)
- That escape is now prevented as well as detected: an optional Landlock
  ruleset makes the shared `.git/hooks` and `.git/config` unwritable to the
  worker process itself (`worker_sandbox`, default off)
- `install.sh` upgrades never received the deny rules. `templates/settings.json`
  ships `Read(~/.ssh/**)`, `Read(~/.aws/**)` and `Read(~/**/.env)`, but the
  merge path wrote only `.hooks` and `.statusLine`, so every machine installed
  before the deny list existed kept `permissions: null` — while spawning
  workers with permissions bypassed, where deny rules are the last remaining
  bind. The union is deny-only; a user's own `allow` list is never widened
- Git worktree isolation failed open. Every failure path discarded git's stderr
  and left the worker on the shared checkout; it now raises rather than run an
  unsandboxed agent in the operator's own tree (`worker_require_worktree`)
- The worker secret denylist shipped empty, so it never once applied and
  nothing was ever redacted out of persisted worker output
- A webhook signature proves an event came from GitHub, not that its author may
  direct a permission-bypassed worker. Webhook-triggered work is now gated on a
  fail-closed actor check computed from the payload itself
  (`orchestrator/webhook_trust.py`) — there is no API call in the path that
  could fail open
- The two workflows that run on fork pull requests were the two that skipped
  SHA pinning, and they are the ones that run with write scopes. Every `uses:`
  is a commit SHA now, enforced by `configs/scripts/check-action-pinning.py`
- The destructive-command guardian matched substrings rather than command
  positions, and never actually blocked `rm -rf ~`. It now also blocks the
  `pkill -f` pattern that kills its own launcher
- The FastAPI pin locked the orchestrator to starlette's last vulnerable
  release. `fastapi==0.131.0` required `starlette<1.0.0`, and 0.52.1 is the
  last 0.x starlette ever published, so this was a security floor rather than
  version lag — no release inside the pin carried a remedy. Two HIGH
  advisories were live on it: `GHSA-wqp7-x3pw-xc5r`, SSRF and NTLM credential
  theft through UNC paths in `StaticFiles`, which `server.py` mounts at `/web`,
  and `GHSA-82w8-qh3p-5jfq`, `request.form()` size and count limits silently
  ignored for `application/x-www-form-urlencoded`; two MODERATE ones went with
  them. `fastapi` moves to 0.141.1, which asks only for `starlette>=0.46.0`,
  and starlette is pinned directly at 1.6.0 in `orchestrator/requirements.txt`
  with each advisory named beside the pin, so the floor is visible in this
  repository instead of hidden in another package's metadata
- The correction pipeline wrote the user's prompt to disk verbatim, in three
  places: `history.jsonl`, a lib-missing fallback nobody had noticed, and the
  cross-project-rules preview. `redact.py` had existed the whole time and was
  never called there. It is now, once — after the correction gate, so `python3`
  does not spawn on prompts that write nothing, and before the prompt is
  clipped, since clipping first can cut a token below its detection threshold
  and leave a partial credential on disk. Where `python3` is unavailable the
  hook detects with a fallback pattern and withholds the whole prompt rather
  than substituting: the prescribed `sed` fallback was measured leaving 16 of a
  48-character key behind. `redact.py` also gained the underscore key shape no
  existing pattern could reach, and `checks.sh`'s inline fallback carries it too
- Structured events, SQLite runtime text, traces, sessions and provider streams
  are redacted before persistence (`orchestrator/runtime_redaction.py`), and
  worker stdout and stderr go through a streaming redactor, so a raw credential
  never reaches a log file or a database row
- Seven hook and script call sites wrote to fixed, predictable `/tmp` paths —
  the edit shadows, the skill-suggest throttle, the radar and sync-push locks,
  the watchdog pid and log. On a shared host the first account to create
  `/tmp/claude-edit-shadows` owns it and every other account's hook fails open,
  which had silently disabled correction pairing for all but one of 40 accounts
  with nothing saying so. All seven now derive from
  `configs/hooks/lib/runtime-dir.sh`, which fails closed on a squatted path:
  not a symlink, owned by our euid, mode 0700. Old paths are abandoned rather
  than migrated, and the sweep only ever touches our own stale files
- The prompt secret-scanner never once warned. Its only output is
  `hookSpecificOutput.additionalContext` and it was configured `async: true`,
  which has no channel back into the turn, so every credential warning was
  discarded. It runs sync now, like `correction-detector.sh` beside it
- One MCP skill invocation froze every concurrent request behind it.
  `mcp_server.py` called `subprocess.run` with a 300-second timeout inside an
  `async def`, so a single run blocked the event loop for its whole duration —
  and `task_factory/ci_watcher.py` called `check_output` with no timeout at all
  inside a coroutine the status loop schedules. Both use
  `asyncio.create_subprocess_exec` with `wait_for` now; the timeout and
  cancellation paths SIGKILL the whole process group and drain the pipes, so an
  agent run that spawned its own tools leaves nothing behind

### Added

- Workers report their own spend: spawns carry `--output-format stream-json`
  and `orchestrator/agent_output.py` reads `total_cost_usd`, per-model
  `modelUsage`, and real token counts back, projecting the event stream to
  prose so every existing log consumer is unaffected
- Per-model pricing (`config.py:_MODEL_RATES`) replaces a flat Sonnet rate that
  understated Opus 1.67x and overstated Haiku 3x on the figure the token budget
  and the routing break-even analysis both depend on
- A `quota_exhausted` error class. A spent balance and a spent usage window
  both returned 429 and were retried on a 30s backoff until the run's budget
  ran out; both now abort
- Stopping a worker preserves its work as a `wip:` commit on its own branch
  before the worktree is force-removed — including on the automatic loop-detection
  and stuck-timeout paths, where nobody is watching
- A worker had no record between its single verification commit and the forced
  removal of its worktree, so "correct at call 14, wrong at 15" was not
  observable. `worker-checkpoint.sh` now commits the whole worktree into a
  shadow repository outside it, once per agent write, under a separate
  `--git-dir` so checkpoints cannot contend with the worker's own index. The
  final SHA and count land in the evidence bundle before cleanup deletes the
  repo (`worker_checkpoint_shadow`)
- Attempt evidence is now an immutable, versioned `clade.evidence/v1` record
  with a digest chain, written incrementally. Verification used to land in one
  terminal write, so a crash lost the record of where it went wrong
- `configs/scripts/red-phase-audit.py` runs the tests a commit *adds* against
  its parent: one that already passes needed nothing from the change. It is a
  diagnostic, not a gate. Its fire rate is a function of the sample size you
  pass it (19-33% measured), not a fixed property, so none is quoted.
  `--self-test` asks the instrument whether it can still go red — a harness
  that cannot fire reports a clean 0% exactly like a clean codebase, which this
  repo has shipped before — and CI runs that control pair on every push
- The reward-hacking gap is measured rather than asserted: the test-integrity
  detector is scored against a labelled adversarial corpus (`evals/hack_cases/`,
  60% to 100% recall and 27% to 7% false alarms), its per-signal counts are fed
  to the oracle instead of auto-failing, and the resolve eval re-runs held-out
  tests so a patch that games the visible suite reports GAMED, not RESOLVED
- Output styles (`configs/output-styles/`) — the one primitive that edits the
  *system* prompt rather than appending a user message, so it reaches turns
  `CLAUDE.md` cannot. All ship `keep-coding-instructions: true`, and
  `install.sh` activates none of them; selection stays the user's
- `/radar` — three-lane discovery of unknown-unknowns (the field, practitioners,
  your own usage) — plus `radar-cron.sh` for a durable unattended weekly sweep
- `/outbound` — verify artifacts before they leave the building
- `/loop` runs are bounded by wall clock (`--max-runtime`, default 8h) and by
  spend (`--max-cost`), both checked between iterations, plus crash-safe phase
  recovery with explicit, identity-matched `--resume`: normal launches ignore
  stale checkpoints and `--help` has no side effects
- Müller-Brockmann grid and Vignelli canon design skills, absorbed under MIT,
  and `design-lint` — a rendered-output validator that resolves CSS custom
  properties before contrast checks and catches inherited-colour contrast
  across inversion bands
- `frontend-design` became a platform-aware interface pipeline covering web,
  Apple, Android, Windows, cross-platform and presentation surfaces
- Gates that run the real thing rather than assert its spelling:
  `check-cc-plugin-components.sh` loads the plugin and compares the resolved
  inventory to the tree, `check-ci-checklist.py` compares the documented
  pre-commit list against the gates CI invokes and rejects a documented command
  that cannot execute, `regen-settings-example.py` generates the settings
  reference from `_SETTINGS_DEFAULTS`, `check-references.py` resolves every
  markdown link, anchor and path, `check-arch-map.py` fails on an orchestrator
  module missing from the architecture map, and `doc-align.py verify` gates the
  counts the docs derive from the tree
- The correction-pairing pipeline gained the collaboration root causes measured
  by arXiv:2605.29442 — inaccurate self-reporting and constraint violation are
  now promotable — and promotion into the global `CLAUDE.md` is gated on
  root-cause severity rather than on how long a rule survived
- Fresh Windows Git Bash installs wrap every hook and status-line command
  through `bash.exe`, matching the existing-settings migration path
- `delivery abandon` transition for superseded, unpublished work — requires an
  exact HEAD lease and non-empty reason; published GitHub PR work can only
  abandon after a live check proves the PR is closed at that exact head
- Native `$codex-usage` workflow with Clade's 95%-target pace view,
  credential-safe rate-limit reads through the authenticated Codex app-server,
  idempotent setup for Codex's native five-hour and weekly status-line fields,
  and minimal, optional-icon and detailed styles across ten themes plus JSON
  output

### Changed

- `opus` and `sonnet` aliases resolve to Opus 5 and Sonnet 5; superseded ids
  stay accepted so existing task rows and evidence bundles keep resolving.
  `configs/models.env` is now sourced by `loop-runner.sh` instead of being
  shadowed by a hardcoded `claude-sonnet-4-6`
- Orchestrator worktrees moved out of `.claude/worktrees/`, which Claude Code
  claims as its own managed pool and deletes along with a session
- `task_queue.py` and `worker.py` both sat on the 1500-line ceiling. The DDL
  moved to `task_schema.py` and worker scheduling to `worker_pool.py`, which
  `worker.py` subclasses to bind its own `Worker`. No behaviour change
- Automated commits carry the operator's own identity, and Claude co-author
  attribution is off
- The README moved its reference material into `docs/` and now stays inside its
  own 300-line rule
- Generated MCP skill catalogs match the manifest, and the Codex plugin cache
  version refreshes whenever generated plugin content changes
- One version now spans every surface. The Codex plugin manifest is canonical,
  `.claude-plugin/plugin.json` is generated from it, and `clade-mcp` reports
  0.3.1 from `pyproject.toml`, `server.json` and `__version__` alike — the
  package had been pinned at 0.2.0 for 241 commits while both plugin manifests
  advertised 0.3.1

### Fixed

- The Claude Code plugin advertised 37 agents and 14 hooks and loaded none of
  them: `agents` as an array of file paths is schema-valid and resolves
  nothing, and `plugin validate --strict` exits 0 on it
- The memory watchdog matched none of the commands the orchestrator builds —
  its pattern required a token between `claude` and `-p` — so it freed nothing
  under memory pressure. It also signalled the `sh -c` wrapper rather than the
  agent, and ordered by pid rather than age
- The worker activity heuristic read a transcript path Claude Code has never
  written, and its test built that same wrong layout, so it stayed green while
  always returning "unknown"
- A GitHub issue-create timeout forked one task into a growing pair of
  duplicates; `task_id` was stamped into every issue body and never read back
- `/brief` probed `localhost:4000`; the orchestrator binds 8765
- Two consumers parsed `.claude/loop-state` as KEY=VALUE while `loop-runner.sh`
  writes JSON to `.claude/loop-state.json`, so the session-start loop banner
  was silently empty. `converged` is now persisted rather than left a shell local
- Every session start injected model guidance naming a superseded generation
- Reinstalling now mirrors each repo-managed skill subtree exactly, removing
  stale or accidentally nested content while preserving unrelated user-owned
  skill directories
- Loop completion is now coordinator-owned and fail-closed: exact task-to-goal
  evidence is reconciled only after worker, syntax, test, and final verification
  gates pass; worker-created commits count even when the leftover sweep is empty,
  and serial/parallel worker failures propagate as non-zero exits
- Loop supervisor CLI failures now preserve the raw provider response and stop
  once with a distinct resumable `supervisor_failed` outcome instead of being
  retried as empty plans and mislabeled `max_iterations`; the runner exits
  non-zero for this and other terminal execution failures
- Loop planning now keeps raw supervisor output, extracts nested JSON safely,
  bounds planner tools, initializes custom log directories before checkpoint
  work, verifies only current-iteration changes, shares one task JSON parser,
  and dispatches recovery tasks in the worker format
- A `/loop` run that gave up reported success. Convergence is checked before the
  ceilings now, and the runner exits 2 when goal items remain
- Routing settings reject `NaN` and infinite thresholds instead of persisting
  values that cannot round-trip through JSON
- `delivery abandon` now discovers PRs by branch instead of trusting a
  possibly stale `published` flag — an unrecorded open PR blocks abandonment,
  and a merged PR at the recorded head is reconciled rather than mislabeled
  abandoned
- Task updates revalidate the effective persisted connection against the
  effective runtime before mutation, instead of only failing at execution time
- The correction-history append was not atomic: concurrent writers spliced
  records into each other and truncated every reader
- The PreCompact prompt hook dumped its entire prompt into the UI for want of a
  `statusMessage`, and auto-audit promoted raw prompt excerpts into the global
  `CLAUDE.md`
- Three verification paths silently measured nothing off Linux, and the
  PID-reuse safety net never existed on macOS at all
- pytest output is read through one colour-proof contract
  (`orchestrator/pytest_report.py`); the resolve eval and the regression
  detector had both been structurally blind to coloured output
- The settings reference promised every supported key and shipped 33 of 75, one
  of which was no longer a setting
- The CI checklist gate passed a documented command that exits 126, and a
  syntax-check gate imported `aiosqlite` in a job that installs no dependencies
- 135 dead cross-references left by the flow-skill absorption, 18 links to
  upstream files the sync never fetched, and skill descriptions truncated at
  the 1024-character limit on absorption
- The oracle was handed a review rule that could not apply to 86% of test
  traffic
- Users were instructed to run a flow-skill sync script that never existed

### Compatibility

- The control plane is default-closed from this release. A deployment that
  relied on an unauthenticated socket must either send the bearer token minted
  into `~/.claude/orchestrator-settings.json` on first start, or set
  `api_allow_unauthenticated` deliberately
- `usage_ingest_token` no longer means "open" when empty. A node posting usage
  to a hub needs the token configured on both ends
- Superseded model ids are still accepted, so existing task rows and evidence
  bundles keep resolving
- `worker_sandbox` (Landlock) ships default off; `worker_checkpoint_shadow` ships ON;
  `worker_git_surface_guard` and `worker_require_worktree` are on
- `/web` answers 503 until the UI is built. `web/dist` is the only servable
  root and is gitignored, so a fresh checkout has no UI: `orchestrator/start.sh`
  builds it on first run, or build it by hand with `cd orchestrator/web && npm
  ci && npm run build`. The previous fallback mounted the Vite *source* tree,
  whose `index.html` loads `/src/main.tsx` — a page no browser can execute
- The `reaction_configs` and `patrol_auto_ideas` settings are removed. Both were
  published in the settings reference and read by nothing; wiring
  `reaction_configs` as published would have been worse than deleting it, since
  `config.py`'s copy carried three of the five rules in
  `reactions.DEFAULT_CONFIGS` and `ReactionExecutor` replaces rather than
  merges, so copying the generated reference file would silently drop two
  reaction rules. `reactions_enabled` and `min_workers` are now real instead
- The FastAPI multi-worker orchestrator remains Claude-specific

### Upgrade

```bash
pip install --upgrade clade-mcp
./install.sh          # refreshes skills, hooks, scripts — and the deny rules
```

For native Codex use:

```bash
codex plugin marketplace add shenxingy/Clade
codex plugin add clade@clade
```

## [0.2.0] — 2026-07-13

### Added

- Native Codex plugin with 20 generated core workflows
- Codex `SessionStart` context hook and destructive-command `PreToolUse` guard
- Provider-neutral MCP runtime adapter selected with
  `CLADE_RUNTIME=claude|codex|auto`
- Configurable Codex sandbox and an explicit permission-bypass escape hatch
- Deterministic Codex skill generator plus CI drift protection
- English and Chinese documentation for Codex and `clade-mcp` 0.2.0

### Changed

- `clade-mcp` now bundles 32 workflows, up from 29 in 0.1.0
- MCP server and package metadata now report version 0.2.0 consistently
- `clade_list_skills` reports the selected execution runtime
- Root documentation presents Claude Code, Codex plugin, and MCP as separate
  product surfaces

### Compatibility

- Existing MCP installations remain on the Claude runtime by default
- Native Codex users should install the plugin instead of mounting `clade-mcp`
  inside Codex
- The FastAPI multi-worker orchestrator remains Claude-specific in this release

### Upgrade

```bash
pip install --upgrade clade-mcp
```

For native Codex use:

```bash
codex plugin marketplace add shenxingy/Clade
codex plugin add clade@clade
```

## [0.1.0] — 2026-04-02

### Added

- First public Clade release
- Initial `clade-mcp` package with 29 coding workflows and Claude execution
- Claude Code skills, hooks, agents, scripts, and the FastAPI orchestrator

<!-- 0.3.1 shipped untagged: the release commit says tagging and publishing
     stay an operator decision, so this compare link names that commit
     rather than a v0.3.1 tag that does not exist. -->
[0.3.1]: https://github.com/shenxingy/Clade/compare/v0.2.0...32961e4
[0.2.0]: https://github.com/shenxingy/Clade/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/shenxingy/Clade/releases/tag/v0.1.0
