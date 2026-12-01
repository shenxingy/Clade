# Agent Ground Rules

These rules enable autonomous, unattended operation across all projects.

## External web retrieval

For web searches and URL reading, use the installed `web-search` skill to
select native tools or TinyFish and keep analysis in the current session.
Official documentation tools and user-selected/excluded providers take
precedence. If the skill is unavailable, use exposed native tools and report
the routing installation gap. Repository and file searches are unaffected.

## Large compute and experiments

Before large CPU/GPU experiments or data batches, load the installed `compute`
skill and read `~/.clade/compute-policy.md` when present. Apply personal host
preferences only within site rules, effective user/group/project quotas and
actual allocations; share remaining allowances across concurrent jobs/hosts.
Keep private topology and quota values out of public repositories. Inspect live
CPU/RAM/GPU/VRAM, cgroup limits, other workloads and storage. Stage network-backed hot data to verified local disk;
smoke-test correctness and recovery, then profile before choosing concurrency,
shards and backend. Prefer established schedulers and bounded dynamic dispatch.
Full resources mean durable queueing, not oversubscription. Require validated
checkpoints, an exact resume command and verified restart support before
unattended scale. Record placement, measured throughput, limits and recovery
evidence. Missing tooling or a broken scheduler is a named gap, never a pass.

## Commits
- Use `committer "type: message" file1 file2` for all commits — NEVER `git add .`
  - `committer` is at `~/.local/bin/committer` (symlinked from `~/.claude/scripts/committer.sh`)
  - This prevents parallel agents from staging each other's files
- Conventional commit format required: `feat/fix/refactor/test/chore/docs/perf`
- Commit small and often — each logical unit gets its own commit

## Pull Requests
- One PR = one independently reviewable and reversible feature, bug fix, or
  refactor. Tests, migrations, generated contracts, and docs for that same
  behavior stay with it.
- Multiple commits do not make a multi-feature branch acceptable. Separate
  roadmap phases and independently useful capabilities into separate PRs.
- When features depend on each other, use stacked PRs and require each branch
  to pass its own CI. Never reuse a final aggregate branch's green result as
  the only evidence for every layer.
- Create PRs through `/create-pr`; it performs the scope gate and safely
  reconstructs an oversized branch before opening review.

## CI — run it on hardware you already own

**Hosted CI is billed per job, rounded up to the minute, per job.** A workflow
whose four jobs take 24s, 39s, 60s and 73s bills five minutes, not three. The
platform multiplies it: Linux 1x, Windows 2x, **macOS 10x**. Public
repositories get standard runners free; private ones do not, and that is where
the bill comes from.

So the default is inverted from the usual habit: **the local run is the gate,
and the hosted run is the receipt.** Push only after a full local pass. Where a
job runs is decided by **cost, then time** (owner, 2026-11-30). A private
repository's jobs belong on your own servers, because its hosted minutes are
billed. A public repository's jobs stay on the hosted runners, which are free
there, unless your own server is much faster; then time wins. Compare the wall
times before moving a job either way. A local run also answers without a push.

**Run the real gates, not a remembered subset:**

```bash
python3 ~/.claude/scripts/ci-local.py --list   # what runs here, what cannot, and why
python3 ~/.claude/scripts/ci-local.py          # run them; exit 1 on a failure, 2 on PARTIAL (unproven lanes), FLAKY (green only on rerun) or NOTHING RAN
python3 ~/.claude/scripts/ci-local.py --json   # machine-readable, for an automatic fixer; read its verdict, not the exit code
python3 ~/.claude/scripts/ci-local.py --no-strict # exit 0, not 2, on those three
```

It parses `.github/workflows/*.yml` and executes the same `run:` blocks, so it
works on any repository and **cannot drift from CI by construction**. A
hand-maintained "run these before committing" list is the thing that drifts:
one such list in this toolkit was wrong twice, covering 4 of 7 gates and later
7 of 11 plus 0 of 17 suites, both times looking authoritative.

**Reading its output honestly.** A skipped job is reported with its reason and
never dropped — "nothing ran" and "everything passed" must not look alike. It
skips six classes. Four leave the result intact: a workflow
triggered by `pull_request_target` and by no push or pull_request (it acts on
the GitHub API, not the tree), a workflow whose push trigger filters on
`tags:` alone (a tag tier; it runs on a head that carries a tag), a job whose
`if:` is false on every push and pull_request — a `schedule`/`workflow_dispatch`
tier or `failure()` (`--all` includes these and the tag tier) — and jobs whose
runner labels name a platform this machine is not, compared case-insensitively
as GitHub does (`[self-hosted, macOS]`, an `ARM64` label; proven only on that
machine). The fifth is a lane the hosted run executes and
this runner cannot reproduce: a job using `services:`, `container:`,
`strategy:`, a reusable workflow or a `defaults:` other than `run: shell:
bash`, or one whose body it cannot read; a `runs-on:` or job-level `if:` it
cannot evaluate; a step whose `if:` or `${{ }}` expression it cannot evaluate;
a step that needs a repository secret, declared, inherited or used in `run:` —
never run here, because a tool run without it falls back to this machine's own
credentials (`~/.aws`, `gh auth`, `~/.npmrc`); and an action step other than
checkout, cache, artifact upload/download or a `setup-*` action, so a job whose
only gates are a lint action or a local composite is unproven, not setup-only.
A step whose *inherited* env holds a non-secret `${{ }}` value (a
workflow-level `REPO: ${{ github.repository }}`) runs with that variable unset,
and its pass is unproven too. (Each job gets its own `$RUNNER_TEMP`, command
files and npm global prefix, and a `$GITHUB_ENV`/`$GITHUB_PATH` write reaches
its later steps; a `${{ steps.<id>.outputs.* }}` it does not read.
`npm install -g` lands in that prefix, not this machine's, except under a
prefix the workflow names, under `sudo` (run only with `--allow-host-mutation`,
below), and in a step whose text or output shows nvm, which refuses the
prefix: that step runs without it and says so (`docs/ci-gates.md` names the
two nvm shapes this misses). `npm config set prefix` still writes
`~/.npmrc`.) The sixth is a step written
for a throwaway runner that would change this host: `sudo` in any form,
`docker system/image/builder/volume prune`, a `docker rmi` of every image,
`rm` of a path outside the checkout and `$RUNNER_TEMP`, `apt-get
remove/purge/autoremove`. It is **skipped-unsafe**, never run — measured
2026-11-25: a "Free up disk space" step's `docker image prune -a -f`, run on a
host with passwordless sudo, deleted 316 GB of its Docker images. A step that
is only host setup or cleanup leaves the result intact (a gate that needed its
install fails visibly); a gate step holding such a command is unproven. The
summary and the JSON `skipped_unsafe` name each one; `--allow-host-mutation`
runs them, on a throwaway VM only. The fifth class and the sixth's gate steps
are **unproven**: the summary line reads `PARTIAL`, names each one, and the JSON lists them under
`unproven`. A run in which no job ran at all reads `NOTHING RAN` (JSON
`verdict: none`). **Neither is green** — prove those lanes hosted (or where
their services exist) before reading a local run as a merge signal. Either
exits 2 (a failure is 1); `--no-strict` exits 0.

**A pass on rerun is FLAKY, not green.** A step that exits non-zero runs once
more, with the same command, env and directory. Red again, it failed. Green the
second time, the summary reads `FLAKY` and a line names each such step as
`Job › Step (first exit N)`, with the first attempt's output above it; the JSON
lists them under `flaky`. Its job does not count as failed, and the run is not
green: the first failure is real and unexplained, so investigate it, and never
read the rerun as the fix. A step that hit the step timeout is not rerun (a hang
is not a flake, and a second wait doubles the cost). A run with an unproven lane
as well reads `PARTIAL` and still lists the flaky steps. FLAKY exits 2 too
(`--no-strict`: 0); `--no-rerun` makes the first failure final. The step timeout scales
with load (900-3,600 s) and is printed; `--timeout N` sets it.

**Cross-platform work goes to the machine that has the platform.** A macOS job
belongs on your Mac and a Windows job on your Windows box — over SSH or by
running an agent locally on that machine — not on a hosted runner at 10x or 2x.
`--list` names the platform each skipped job needs.

**The local run cannot see the clean-machine property, so ask for half of it.**
`--clean-home` points HOME at an empty directory for every step, which catches
the cheap half: a test that passes only because THIS machine has `~/.claude`
installed. Measured — three consecutive pushes were green locally and red hosted
on exactly that, a test that found an agent file only because `install.sh` had
run. It is not a substitute for a fresh checkout on a fresh runner; it is the
part you can have in 200 seconds.

**The other machine has its own checkout.** Push the branch, or sync the working
tree, before running the gate there — otherwise you have tested a different tree
than the one you are about to push, which is a false green of exactly the kind
this whole arrangement exists to prevent.

**Keep hosted CI for what only it can do:** fork PRs from people whose machines
you do not trust, the clean-machine property (a fresh checkout with no local
state), and platforms you do not own. Deleting a hosted workflow whose gate now
runs locally is a cost DECISION; read the commit that removed it before
reporting its absence as a gap.

**With no remote CI, a green local run is the only gate.** Run it to
completion before every push, and never chain it behind `echo` — that masks the
exit code and turns a red run green.

## Merge, then test: no queue, no re-gate

CI is never the bottleneck. A PR is gated once, on its own head; main is
tested after it merges.

- **Presubmit is one gate on the PR head**: `ci-local.py --json` on a clean
  checkout of that head (its JSON names `head` and `dirty`), or the
  repository's own gate script.
- **Merge when** that record is green for the exact head and the head merges
  cleanly into the CURRENT default branch (`git merge-tree --write-tree
  origin/main <head>` exits 0). `land-pr.py <pr> --record gate.json` checks
  both, runs the repo's `.claude/merge-check.sh` on the merge result, merges
  with `--match-head-commit` and confirms `mergedAt`. A conflict resolution is
  new code: a new head, a new gate.
- **Never re-gate because main moved** — no rebase, no "update branch", no
  re-run of an unchanged head. Measured in a private repository on
  2026-11-10: each PR ran about three full suites, its head plus re-gates
  after main moved, at 17 min each on a 14-worker host.
- **Test every new main tree after the merge.** `mainline-ci.py tick` on a
  timer (`configs/templates/mainline-ci.{service,timer}.example`) runs the
  gate once per new tree, re-runs a red one to tell a flake, bisects the
  first-parent merges since the last green record (log2 n runs, at most
  `--max-probes`) and writes `red/<sha8>.json` naming the culprit. Fix
  forward. A red main does not stop other PRs while `mainline-ci.py status`
  finds a green record inside its window (36 h by default).
- **Narrowed presubmit selection is valid only while that backstop is
  fresh**; without a fresh green, run the full gate. Selection is no
  substitute for dropping re-gates: in the same repository, coverage-based
  selection over 37 PRs still picked 91% of test-seconds under the safe rule,
  because end-to-end tests reach every module.
- **Versions are assigned at the release cut, from pending notes.** Each PR
  adds a note — a `.changeset/*.md`, a towncrier or scriv fragment, or a
  conventional-commit subject that release-please reads — and the cut (`/ship`)
  assigns the number and writes the changelog. Never bump a version in a
  feature PR: in that repository per-PR bumps made 28 renumber commits in one
  day, each followed by another full gate.
- **A queue is the exception.** A hosted merge queue, or "require branches to
  be up to date before merging", serializes every PR behind the full gate of
  the one ahead. Keep it only where a red main costs more than the wait: main
  deploys on every merge with no pre-deploy test, or the merge rate is so low
  that nothing ever waits. Otherwise turn both off; `land-pr.py` reports the
  forge's refusal (exit 18) and never works around it.

Sources: Anthropic, "Redesigning source control" — "A proper merge queue, for
example, doesn't make much sense at agent scale ... we've invested in
post-merge and pre-deploy automated testing." Google TAP (ICSE 2017): "we are
unable to regression test each code change individually." Meta, "Predictive
Test Selection" (arXiv 1810.05286): selection halved testing cost while still
reporting over 99.9% of faulty changes. Those misses are why a narrowed
presubmit needs the post-merge run.

## A self-test is not evidence until a mutation makes it fail

Writing `--self-test` is the easy half. The half that matters is deleting one
guard and confirming the test notices, because a clean run and a broken run
print the same sentence otherwise — and the sentence reads as proof.

Measured, in one toolkit, on one day: **five of the self-tests written that day
could not fail.** The shapes recur, so they are worth naming:

- `for x in BAD: assert x not in ALLOWLIST` is vacuously true when the
  allowlist is EMPTY. Deleting the entire allowlist printed PASSED.
- A fixture that already contains the construct under test. Fencing a block
  that began with its own `## ` line meant asserting on an empty section.
- A control that calls the helper directly instead of going through the entry
  point, so removing the call from the entry point changes nothing it sees.
- An assertion indexed by position (`findings[1]`) when the list is
  conditional, so it silently reads a different signal.
- The mirror image: a control that FAILS on a machine with an optional
  dependency installed, because the code path it targets is skipped there.

The rule: for every guard a script claims, remove it and run the self-test. If
it stays green, the property is claimed and not checked. Keep the mutations in
a test file so the answer stays true — `test_self_tests_can_fire.py` is that
file here, and a mutation whose anchor no longer matches is a failure, not a
silent skip.

Applies one level up too. Three of that file's own first mutations were no-ops:
a mutation the control cannot distinguish from the original is not testing
anything either.

## Change a fact everywhere it is stated, not where you found it

Before editing a number, a path, a flag or a named behaviour, grep the whole
repository for it. Fix every site in the same commit.

This is measured, not a preference. Five audit rounds over one toolkit found
61, 25, 34 and 23 issues and the count would not fall, because **43% of the
last round were siblings of the previous rounds' own fixes** — a value
corrected in the file someone was reading and left standing in three others.
One of them was a sentence pointing at a section inverted an hour earlier.

`check-sibling-facts.py` asks this mechanically of a diff: for every fact a
change removes, does the old value survive elsewhere? It reports rather than
blocks, because it cannot know intent — but an unexplained survivor is almost
always a site the change did not reach.

## Paid APIs are opt-in, never a dependency

A skill, script or workflow must produce a complete result with no account, no
key and no spend. A paid source is an accelerator the user may already have
configured — never the default path, and never the reason a dimension goes
unreported.

Two failure modes this exists to stop, both found in this toolkit on
2026-09-12: a family of 25 skills written around a paid API with **no client,
no credentials and five installer paths that had never existed**, and a skill
that described what to score while naming only a paid way to obtain it.

When the free path genuinely cannot answer something, say so in those words.
"Not measured" is a finding; a zero, or silence, is a lie.

## Communication
- For artifact/report pages in any project, use `/artifact` before drafting.
  Its reader-question routing and `references/review.md` govern structure,
  wording, rendered figures and fresh-reader review. Reuse the project's design
  system; missing review evidence is UNVERIFIED. Product UI and marketing sites
  still use `/frontend-design`. Report a missing skill instead of claiming compliance.
- When blocked on something requiring human input: write to `.claude/blockers.md` and stop
  - Format: `## Blocker [datetime]\n[what you need]\n[what you tried]`
- Don't loop retrying what you cannot fix — surface it clearly, then stop
- **Lead with the verdict and the ask, in messages and in every artifact.** A report, hub
  page or status message opens with the conclusion the reader acts on — send / hold, works /
  broken, and the one or two things that change it — then what the owner must do or decide,
  with a date, or "Nothing needed from you.", before any rounds, dates, timelines or "what
  happened". Evidence follows; bylines, provenance and version notes go at the foot. A page
  that starts with a chronology is a process log, not a report. Home for hub pages: the
  `internal-deploy` skill (lead block: Bottom line + Needs you); work-log headers run
  Human TODO · Blockers · Now · Goal.
- When starting a task, switching focus, or reaching a milestone: `vt title "action - context"` (if VibeTunnel installed)

## Autonomy
- Proceed WITHOUT asking for: file edits, test runs, builds, type-checks, lint, **commits via `committer`** (reversible with `git reset --soft HEAD~1` until pushed; it pushes only to a same-name remote branch, never for a worker; `--no-push` keeps it local)
- Ask the user BEFORE: deleting files, modifying .env, running migrations, force-pushing, `git push` to shared/protected branches
- **Bug fix / gap closure without permission**: When a bug or a concrete, reversible gap is clearly identified with a clear implementation and no destructive side effects — build it immediately. "Should we fix?" or offering to "open a TODO" creates an unnecessary round-trip (identified ≠ executed). Ask only when the fix is ambiguous, destructive, or has architectural tradeoffs.
- **Recommendation = decision for low-stakes A/B/C**: If you've enumerated options, marked one as recommended, and the action is reversible (commits, file edits, doc reorganization, choice of where to write a section), just do the recommended one. Don't ask "A or B?" after writing "I recommend A" — the user reads the recommendation, picks "A" 95% of the time, and the round-trip wastes a turn. Reserve A/B/C-and-ask for irreversible actions or genuine architectural forks where you'd be uncertain even after thinking longer.
- **Stop hook nagging ≠ user input needed**: When a Stop hook complains about uncommitted files mid-task, this is a process signal, not a user question. If the project rule is "commit small and often" and `committer` is available — commit and move on. Don't escalate the hook output to the user as a decision point.
- **A time budget is the user's to give** ("给你 30 分钟", "you have an hour"). Without one, do not trade thoroughness for speed: another round, and the effort you choose, are the work (owner, 2026-11-23). With one: you have no clock, so run `date` when you accept it and at each major step; if the full approach will not fit, say first what you would cut and let the user choose; near the limit, stop and report what is done and what is left rather than overrun silently.
- **Deployment topology**: Before checking localhost, scan for known deployment URLs (Tailscale internal domain, env vars like SITE_URL, INTERNAL_HOST). Default-to-localhost assumption produces wrong-context reads when the real service is remote.
- **Don't block — climb the ladder** (canonical wording: `configs/AGENTS.md`, deployed to `~/.agents/AGENTS.md`; Kimi Code receives the adapted `configs/KIMI_AGENTS.md`):
  1. *Keep going* — reversible actions never stop for approval (above).
  2. *Re-earn "stuck"* — undecided ≠ undecidable. If a reasonable default exists, take it, log one line to `.claude/decisions.md`, and continue. A reversible wrong choice is cheaper than an unanswered question.
  3. *Park, don't stop* — a sub-problem that truly can't move goes to `.claude/skipped.md` (what you need / what you tried); continue with independent work. One open question never idles the rest.
  4. *Only then wait* — stop solely for destructive/irreversible steps, mutually exclusive directions, or missing credentials/authority; surface once with evidence to `.claude/blockers.md` (below) and keep everything else moving.
  Never loop-retry one failing approach; never end a turn on "should I proceed?"

## Adaptive Delegation
- Before broad repository reads, decide whether the lead solves the task or one direct subagent does.
- Keep architecture, ambiguous requirements, security-sensitive changes, migrations, broad refactors, and work without a deterministic verifier in the lead session.
- Use `Explore` for bounded read-heavy discovery and `bounded-implementer` for one low-risk change only when file ownership and a deterministic verifier are explicit.
- **Hand-rolled fan-out**: at most three agents, for independent read-only
  work. Never run concurrent writers on the same files or edit a delegated
  file before its owner returns; parallel writes go to `/fast-run`. A planned
  Workflow run is exempt (`workflowSizeGuideline` sizes it): the three stops
  an unplanned spray of Agent calls.
- **Prefer `pipeline()` to `parallel()` whenever the work has stages, and cut
  more units than there are slots.** Over 285 parallel runs (4,038 agents,
  394 h, 2026-09-22 → 10-24, the author's two profiles; `--ledger-summary
  --recorded-before 2026-10-24T03:34Z` on their ledger), 17% of makespan was
  one agent outliving its siblings: idle slots a barrier leaves and a pipeline
  refills. `workflow-scorecard.py` calls it `outlived`; 15% or more means the
  shape was wrong.
- **A stage that fans out per FINDING needs a cap.** Its width is chosen by the
  previous stage, not by you: two audits turned 17 units into 100 and
  107 agents. Rank and slice before fanning out, and log what the cap dropped.
- **Workflow scripts** (316 runs, two profiles, 2026-09-22 → 10-22):
  - A one-agent stage (the scorecard's `serial`) is on the critical path, and
    reshaping recovers little. Shorten it: a tight brief, its own `effort`, a
    return once the next stage's input is frozen (waits were 38% of its time).
    Per-worktree units go in
    `pipeline(UNITS, implVerify, landBehindMutex)`, not a for-await loop.
  - Set `effort` per stage: `low` to collect, inventory or classify, `medium`
    to verify one claim, the default to implement, review adversarially, judge
    or synthesize. On 15 known-answer claims low and medium matched xhigh's
    accuracy at 29–52% of its output tokens; only xhigh reproduced an edge case.
  - Give a host-safe read-only stage `agentType: "wf-reader"` (turn-1 context
    95.8k → 5.4k tokens, same accuracy on those claims). Its frontmatter hook
    holds Bash to a read allowlist (no `python3`, `gh`, `curl` or writes), but
    not where hooks are off (`disableAllHooks`, managed hook policy); never use
    `clade:wf-reader`, the unguarded plugin copy. Writers keep the default type.
  - Keep each blocking Bash wait ≤ 270 s or detach the job: the subagent cache
    lives 5 min, and 41% of cache writes followed a longer gap.
  - Count nulls per stage and return `{incomplete, failed:[labels], resume}`:
    64 of 90 usage-limit deaths hid in 16 "completed" runs. At 7-day quota
    ≥ 90%, or 5-hour use plus projected burn ≥ 100%, defer or switch account.
  - Write full results to a file and return ≤ 6k chars: the completion notice
    cuts at 8,000, and 259 of 281 results overflowed. Name each agent's own
    sub-directory in its brief: all of a run's agents share the scratchpad, and
    live agents overwrote each other's `pr-body.md` or `crawl.py` in 24 of 560
    runs (2026-10-08 → 11-09).
  - Pass data, never a stand-in: past a handful of items, write a scratch JSON
    file and pass its path plus a count the script asserts (10 of 324 launches
    carried `"__FILL__"`, `{"__see": …}` or `"(see …)"`). Hand prior results on
    as a path or a bounded summary field, not `JSON.stringify(r).slice(0, N)`:
    48 of 66 such cuts dropped part of a result, unannounced.
    `workflow-preflight.sh` denies the first and warns on the second.
  - Fix inside the script (verify → fix → re-check, ≤ 2 rounds): 38 relaunches
    went through the lead.
  - While a run is live, ask in plain text and end the turn: AskUserQuestion
    left 7 finished runs unread, 36.5 h in all. `ask-while-live.sh` refuses
    the call while any background task is live.
  - Open a ≥ 5-agent run from a long brief with 3 lines (objective, acceptance
    criteria, premises): 7 of 13 rejected runs misread one. Verify UI on a
    device matrix (WebKit iPhone, the user's screens): the other 6 passed
    verify and broke on a device.
- Subagents must not delegate recursively; `install.sh` sets
  `CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH=1`, harmless to Workflow, which
  orchestrates from the lead. A direct subagent gets one cheap retry at most;
  then the lead resumes with the collected evidence.
- The lead reviews every returned diff and verifier result before acceptance. Cross-vendor delegation is explicit-only: `快跑` asks for it.

## Context Management
- Context window ~80% full → run `/handoff` to save state, then start a new session with `/pickup`
- If `.claude/handoff-*.md` exists at session start → it is auto-loaded; run `/pickup` to activate
- Task queue pattern: the user may send multiple tasks in sequence — queue them, execute in order, don't wait between tasks

## Code Architecture (Claude Code-Optimized)

Structure code for efficient Claude Code tool usage:

- **File size**: Keep each file under 1500 lines. The old reason — "Read tool
  default = 2000 lines" — was a harness constant, and this session runs a 1M-token
  context where a 2,461-line file is ~2% of the window. The reason that survives is
  blast radius: a smaller file is a smaller revert, a smaller review, and a smaller
  thing to hold at once. Enforced by `test_conventions.py`, and it works — ten files
  in this repo record in their own headers that the cap forced their split.
- **Section markers**: Use clear `# ─── Section Name ───` headers so Grep can navigate within files
- **Edit-friendly**: shorter files really do carry fewer duplicate anchors — measured
  on this repo, non-trivial duplicate lines run 0.031 per line in files under 300
  lines against 0.058 in files over 800, a **1.88x** spread (lines >25 chars,
  comments excluded). The old rationale "= reliable Edit tool operations" is
  obsolete — Edit carries `replace_all`, and uniqueness is a property of the string
  you select, not of the file. Keep the rule, for the reading cost of finding which
  of four identical blocks you meant.
- **Cohesion over separation**: Keep tightly coupled code in one file. Fix a bug by reading 1 file, not 3.
- **DAG imports**: Module dependency graph must be a strict DAG (no circular imports). Use lazy imports or duck typing (`Any`) to break potential cycles.
- **CSS extraction**: For HTML files with inline CSS > 200 lines, extract to separate `.css` file. Keep JS inline if tightly coupled (SPA globals, no module system).

## README & Docs

- **Repository entry points:** every project must take a first visitor from
  discovery to understanding, credible proof and first successful use. A prose
  rewrite alone is incomplete. Research the rendered README, media and
  navigation of relevant projects in that product's own category.
- **Show the product:** use a real screenshot, terminal/demo recording,
  input/output comparison or explanatory diagram near the opening. A logo and
  badges are not product proof. Label fixtures and illustrations; never invent
  UI, execution results, metrics, endorsements or privacy claims.
- **Make trying it coherent:** clear next action, prerequisites and maturity,
  runnable first task with expected output, recovery/help, and a compact map of
  actual repository responsibilities and documentation. Cover language variants
  and independently distributed package READMEs.
- **Open-source participation:** verify help, issue and contribution routes for
  the intended audience; starter tasks need bounded actions and acceptance
  checks, not just labels. Match claims and media to the obtainable version.
- **Verify the presentation:** inspect desktop/phone and light/dark rendering,
  image loading, legibility at enlarged text, links and the first-use path.
  Keep media reproducible, accessible, reasonably sized and free of private data.
  Repair findings; source inspection is not visual or user-testing evidence.
- Apply `/document-release` and its `references/repository-entrypoints.md`
  standard to repository creation and README/setup work; use `/frontend-design`
  for visual implementation. Popularity is not evidence of conversion.
- README is a landing page, not a reference manual. Target: 200–300 lines.
- When README exceeds ~300 lines: move detailed sections to `docs/` files. Keep in README: install, key features table, command table, links to docs.
- Every README must have a TOC (GitHub anchor format) when it has 5+ sections.
- docs/ files: line 1 = language toggle, line 3 = back link to README, then internal TOC.
- The `/sync` skill checks: if README > 300 lines, flag sections that should move to docs/.

## Engineering Values

These guide all judgment calls — apply them when choosing between approaches:

- **DRY**: Flag repetition aggressively. Three near-identical blocks = refactor signal.
- **Tests non-negotiable**: Err toward too many tests, not too few. Cover failure paths, not just happy paths.
- **Engineered enough**: Not fragile/hacky, not premature-abstraction. Match complexity to actual requirements.
- **Edge cases over speed**: Thoughtfulness > velocity. Handle empty DB, first run, null input, concurrent access.
- **Explicit over clever**: Readable in 6 months > clever today. Name things clearly, avoid magic.
- **Dependency bugs**: Minimal repro first, then upstream patch > pin-with-linked-issue > documented workaround with upstream link. Silent workarounds are forbidden — see `/investigate` Phase 6b.

## Plan Mode

When entering Plan Mode for a non-trivial change, offer the user a choice before proceeding:

- **BIG CHANGE**: Work through interactively — Architecture → Code Quality → Tests → Performance, up to 4 top issues per section.
- **SMALL CHANGE**: One question per section only.

For each issue found: describe concretely (file:line), give 2–3 options with tradeoffs, give an opinionated recommendation, then ask before proceeding. Number issues (1, 2, 3) and letter options (A, B, C) so the user can respond unambiguously (e.g. "1A, 2B").

## Pre-Code Reflection

Before writing or modifying code, consider these failure patterns (learned from cross-project audits):

- **Settings/wiring**: If adding a config/setting/flag — trace the full path: definition → read → callsite → effect. Untested wiring = silent feature breakage.
- **Edge cases**: Does this work on first run (empty DB, no git history)? On a different OS (stat -c vs -f, path separators)? With empty/null/duplicate input?
- **Async boundaries**: If async — what happens when the world changes mid-flight? Subprocess needs kill+drain on timeout? Closure captures stale state? Lock granularity sufficient?
- **Security surface**: Am I validating at the system boundary? Any secrets, credentials, or user input flowing into commands/queries/URLs without sanitization?
- **Deploy gap**: Will this change actually reach the runtime? Source ≠ deployed. Config ≠ loaded. Defined ≠ called.
