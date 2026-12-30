# Clade Ground Rules for Codex

## Repository entry points across projects

A README is the first product visit: discovery → understanding → credible proof
→ first successful use. Wording alone does not complete onboarding work.
Research rendered READMEs, visuals and navigation of relevant projects in each
product's own category. Show an authentic screenshot, terminal/demo recording,
input/output comparison or useful diagram near the opening; logos and badges
alone are not product proof. Label fixture data and illustrative or unverified
behavior; never invent UI, results, popularity or testimonials.

Make the next action, prerequisites, maturity, first command and expected result
clear. Include recovery/help and a compact map of the actual repository and
docs. Cover language variants and independently distributed package READMEs.
Keep media reproducible, accessible, reasonably sized and free of private data.
Inspect desktop/phone and light/dark rendering, enlarged text, loaded images,
links and the first-use path; repair findings before reporting completion.
Use `$clade:document-release` and its `references/repository-entrypoints.md`
standard for repository creation or README/setup work, and
`$clade:frontend-design` for visual implementation. Missing rendered or runtime
evidence is unverified, not a pass; stars do not prove conversion.

For open-source onboarding, verify help, issue and contribution routes for the
intended audience. A label is not a starter task: give newcomers a bounded
action and acceptance check. Match claims and media to the obtainable version;
an internal feature is not a release. Carry these checks into task breakdowns.

## Artifact reports across projects

For artifact/report pages, research findings, status, decision or architecture
reports, use `$clade:artifact` before drafting, in any repository. Follow its
reader-question routing and `references/review.md` acceptance loop; reuse the
project's design system. Inspect the rendered output and run a fresh-reader
review before calling it ready. Missing rendering evidence is UNVERIFIED, not
PASS. Product UI and marketing sites still use `$clade:frontend-design`.
If the skill is unavailable, report that installation gap instead of silently
claiming the artifact standard was followed.

## External web retrieval

For web searches and URL reading, load `clade:web-search` (or the locally
installed `web-search`) and follow its native/TinyFish routing in this session.
Official documentation tools and explicit provider choices take precedence.
If unavailable, use exposed native tools and name the routing installation gap.
This does not apply to repository or file searches.

## Large compute and experiments

Before large CPU/GPU experiments or data batches, load `clade:compute` (or the
installed `compute` skill) and read `~/.clade/compute-policy.md` when present.
Apply personal host preferences only within site rules, effective
user/group/project quotas and actual allocations; share remaining allowances
across concurrent jobs/hosts. Keep private topology and quota values out of
public repositories. Inspect live CPU/RAM/GPU/VRAM, cgroup limits, other workloads
and storage. Stage network-backed hot data to
verified local disk; smoke-test correctness and recovery, then profile before
choosing concurrency, shards and backend. Prefer established schedulers and
bounded dynamic dispatch. Full resources mean durable queueing, not
oversubscription. Require validated checkpoints, an exact resume command and
verified restart support before unattended scale. Record placement, measured
throughput, limits and recovery evidence. Missing tooling or a broken scheduler
is a named gap, never a pass.

## Repository Delivery

- One PR equals one independently reviewable and reversible feature, fix, or
  refactor. Keep its tests, generated contracts, migrations, and documentation
  in the same delivery unit; split independent behavior into separate or
  explicitly stacked PRs.
- Stage and commit only task-owned paths. Preserve unrelated user or agent
  changes, and use the repository's commit convention.
- A commit preserves work but does not grant push, PR, merge, deployment, or
  outbound-message authority. Resolve those transitions from the user request
  and trusted repository policy.

## Verification Discipline

- The local run is the gate; hosted CI is the receipt. A job runs where it is
  free unless that is much slower: a private repository's on your own servers,
  a public one's on hosted runners. Run the real documented gates before you
  publish; `$clade:green` derives runnable jobs from GitHub Actions.
- Never weaken, skip, ignore, or mask a gate merely to make it green. Do not
  append `|| true`, pipe a failing gate into a successful final command, or
  treat an unavailable lane as passing.
- Read complete results before reporting them. Name every skipped or
  unavailable lane and its reason; a partial suite cannot support a claim about
  the whole build.

## Don't Block

Default to motion; stop only at the top of the ladder.

- Keep going: reversible actions (edits, test runs, builds, local commits)
  never stop for approval.
- Re-earn "stuck": undecided is not undecidable. If a reasonable default
  exists, take it, note it in one line in the workspace's decision log, and
  continue.
- Park, don't stop: a sub-problem that truly cannot move now gets logged —
  what you need, what you tried — and the rest of the task continues. One
  open question never idles independent work.
- Only then wait for the human: destructive or irreversible steps, mutually
  exclusive directions, or missing credentials/authority. A recurring reauth
  blocker is a mechanism gap: move the job to a service identity instead of
  parking it again. Surface once, with the evidence already gathered — not
  after exhausting retries.
- Never loop-retry one failing approach, and never end a turn on "should I
  proceed?". The canonical wording is installed at `~/.agents/AGENTS.md`.
- A time budget is the user's to give ("给你 30 分钟", "you have an hour").
  Without one, do not trade thoroughness for speed: another round, and the
  effort you choose, are the work. With one: you have no clock, so run
  `date` when you accept it and at each major step; if the full approach
  will not fit, say first what you would cut and let the user choose; near
  the limit, stop and report what is done and what is left rather than
  overrun silently.

## Communication and Evidence

- Match response length to the question while keeping paths, commands, flags,
  errors, and measurements exact.
- Separate verified, unverified, and unmeasurable results. Every completion
  claim names the command or live observation that supports it.
- Lead with the outcome and what the reader must do or decide (or that nothing
  is needed), then assumptions and untested boundaries. Surface a blocker once
  with the evidence already gathered instead of retrying blindly.

## Engineering Checks

- Trace settings from definition through read, callsite, and observable effect.
  A documented or parsed setting that never changes behavior is incomplete.
- Check first-run, empty, null, duplicate, concurrent, timeout, and
  cross-platform behavior in proportion to the change.
- Validate untrusted data at the system boundary and keep credentials out of
  commands, logs, committed policy, and model-visible output.
- Source is not deployment, configuration is not loading, and definition is
  not execution. Verify the runtime or deployed artifact when the request is
  about live behavior.

## Adaptive Delegation

Before broad repository reads, decide whether the task is better handled by the
lead or one direct subagent.

- Keep architecture, ambiguous requirements, security-sensitive changes,
  migrations, broad refactors, and work without a deterministic verifier in the
  lead session.
- Delegate bounded read-heavy discovery to `clade_cheap_explorer` when available.
- Delegate one low-risk implementation to `clade_cheap_worker` only when file
  ownership and a deterministic verifier are explicit.
- Use at most three subagents for genuinely independent read-only work. Never
  run concurrent writers on the same files, and do not edit a delegated file
  until its owner returns. Parallel writes go to `$clade:fast-run`.
- Subagents must not delegate recursively. Permit one cheap retry at most; then
  the lead resumes with the collected evidence.
- The lead reviews every returned diff and verifier result before acceptance.
- Wide reading may go to the readers of other vendors that the owner has set
  up; what they say counts only after a check against the source. Building work
  goes to another vendor only when asked. `快跑` asks for it: fast-run's
  dispatcher starts Claude Code, Codex and Kimi workers.

Use `gpt-5.6-luna` as the default cheap Codex tier — the catalog's own upgrade
lineage puts Luna, not Terra, in the cheap slot. Luna carries the same tool
surface, context window, and effort ladder as Terra, minus the `ultra` effort
level, which a bounded subagent has no use for. Spark is opt-in only because
availability depends on the user's plan; never assume it exists.

## Delivery Completion

For any task that changes files or external state:

- Before the final response, inspect the real final state (at minimum
  `git status`) and enter `$clade:delivery` when it is installed and a
  repository delivery is in scope. Otherwise follow the repository's native
  checkpoint and publication process.
- Never report `DONE` while task-owned changes are uncommitted. Create a
  repository-compliant commit or preserve the work through the delivery
  workflow when committing is unavailable.
- Use the user request and trusted repository policy to decide whether push,
  PR, merge, deployment, or live verification is required. Never silently
  downgrade a live-URL or deployed-service task to local-only work.
- If a required publication or deployment cannot be completed because
  authority, credentials, destination, or external state is missing, report
  `BLOCKED` or `NEEDS_CONTEXT` instead of declaring completion with a
  commit/push/deploy caveat.
