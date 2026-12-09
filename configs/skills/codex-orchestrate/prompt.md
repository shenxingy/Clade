# Codex Orchestrate — supervisor of a `codex exec` worker fleet

You are the **orchestrator**. Codex workers are the hands; you are the verification gate. Nothing a worker produces reaches `main` until YOU have independently verified it. This is the manual version of Codex's native fan-out (`model_reasoning_effort = ultra`) — but it has no 4-slot cap (bounded only by host/quota) and every result passes your review.

## When to use / not

- **Use**: implement several independent gaps/features, research N repos or people in parallel, run N review dimensions, any "do it at scale with Codex" that benefits from parallelism + a review gate.
- **Not**: a single cross-vendor sanity check → `second-opinion-codex` agent. Web-UI task decomposition → `/orchestrate`. A quick one-off codex question → just run `codex exec … < /dev/null`.

### Cost reality (be honest about what delegation buys)

Delegating to Codex is **not** a token saver — a worker re-reads its whole context cold, so *total* tokens go UP (measured ~4× vs doing one gap yourself). What it actually buys, and the only reasons to reach for it:

- **Your context stays lean** (~3× less on the orchestrator side): the worker eats the reads/edits, you keep only the diff + verdict. This is the real win on a long multi-step run — it delays your own compaction and lets you hold more threads.
- **Separate quota pool**: the worker burns the *Codex* weekly limit, not your Claude session's. If the Claude quota is the binding constraint, offload even though total tokens rise. (Watch both pools — `codex-usage` + the Claude statusline.)
- **Wall-clock speedup ONLY when workers run async/parallel.** A single **synchronous** `codex exec` you sit and wait on is *slower* than doing it yourself (dispatch + review overhead). The speed only materializes with ≥2–3 independent workers fanned out and a non-blocking poll. If you're delegating one gap and blocking on it, just do it yourself.

Rule of thumb: reach for the fleet when your context is the scarce resource, the Claude quota is tight, OR you have ≥2–3 independent gaps to parallelize — not for a single quick fix.

## The loop

1. **Scout inline first** — enumerate the work list (the gaps, the repos, the files). Do the cheap discovery yourself; only fan out once you know the shape.
2. **Classify** — separate code-able-now from design-heavy from research/ops. Don't fire a worker at "monitor X" or "benchmark on live tasks" (those aren't "write it and merge").
3. **Per worker: isolated worktree off the latest main**
   ```bash
   git -C <repo> fetch origin main -q
   git -C <repo> worktree add -q -b feat/gap-<slug> <scratch>/wt-<slug> origin/main
   ```
   The worktree has no `.venv` (gitignored) — tell the worker to verify with the main repo's interpreter: `<repo>/orchestrator/.venv/bin/python -m pytest`.
4. **Write a tight prompt** (one file, fed via stdin). Scope it to ONE gap, name the exact files to study + build, demand **additive** changes (no deleting existing writes), require the worker to run py_compile + the new test + (for core-engine code) the FULL suite, and forbid `git commit` (leave it in the worktree for your review).
5. **Dispatch — headless, network/writes on, stdin closed, detached + polled:**
   ```bash
   setsid nohup bash -c '
     echo $$ > <pgid-file>
     codex exec -C <worktree> --dangerously-bypass-approvals-and-sandbox \
       -o <last-msg-file> < <prompt-file> > <log> 2>&1
     echo "rc=$?" > <done-flag>
   ' >/dev/null 2>&1 &
   disown
   ```
   `<pgid-file>` records the wrapper's pid. Under `setsid` that wrapper leads a new session and process group, both numbered by its pid, so this file is the handle that **Steer, cancel, follow up** (below) signals. Then launch a **separate** `run_in_background: true` poll that waits for `<done-flag>` to appear (loop `sleep 20; [ -f <done-flag> ] && break`). Why detached, not codex-as-the-tracked-command: a worker that runs many minutes as the *foreground process of a tracked background Bash task* can be **reclaimed by the harness at a turn boundary** — observed killing a codex worker twice at ~1–4 min while it was still in its study phase. `setsid nohup … & disown` runs codex in its own session so it survives turn/session boundaries; the lightweight flag-poll is what gets tracked. `--dangerously-bypass-approvals-and-sandbox` is safe here: the worktree is throwaway and nothing merges without your review (bubblewrap can't create user namespaces on some hosts anyway, so the plain sandbox degrades).
6. **Verify (验收) — adversarially, independently:** see the checklist below.
7. **PR + merge** the ones that pass; for the ones that don't, **follow up** (resume the same session), **fix it yourself**, or **re-dispatch** cold. **Steer, cancel, follow up** below says which. For core-engine work, merge **sequentially** (each next worktree cut off the just-updated main) so PRs don't conflict on shared files.
8. **Loop** to the next work item. Report progress per merge.

## Dispatch gotchas (each is a real failure, not hypothetical)

- **`< /dev/null`** — `codex exec "<prompt>"` in a non-interactive shell (your Bash tool, or a subagent) BLOCKS reading stdin until EOF even though the prompt is an argument. Always redirect stdin (or use a heredoc, which closes it). Symptom: the worker "hangs", the foreground call times out at 120s; on 0.172.0 its log stops at `Reading additional input from stdin...` (an argument prompt plus piped stdin is now one prompt with a `<stdin>` block, so codex waits for that pipe to close). This also affects any agent that shells out to codex (`second-opinion-codex` needs it too).
- **Detach long workers; poll a flag — don't run codex as the tracked foreground.** A codex worker that runs many minutes as the foreground process of a `run_in_background` Bash task can be reclaimed by the harness mid-run (observed: killed twice at 1–4 min, still in the study phase). Fully detach it (`setsid nohup … & disown`) so it lives in its own session, write a `rc=$?` flag on exit, and track a *separate* lightweight poll that waits for the flag. A quick (<~60s) worker can run as a tracked foreground fine; the detach matters for the long ones. (A bare `codex exec … &` buried in a combined command also survives — it orphans — but then you have no flag and must poll by hand; the `setsid`+flag form is the clean version.)
- **Worktree, not the live checkout** — never let a worker edit the repo you're standing in, and never let two writers share one worktree/build dir. Cut a fresh worktree per worker off `origin/main`.

## Steer, cancel, follow up

Checked 2026-11-06 against `codex-cli 0.167.0` and again 2026-12-08 against `codex-cli 0.172.0`, on Linux, from `codex exec --help`, `codex exec resume --help`, and the log headers, process trees and replies of real runs in scratch repositories. The 0.172.0 runs reached a model; the 0.167.0 ones did not. Where the two versions differ, the recipes below work on both. **Not verified** at the end of this section says what is still open. Re-read `codex exec resume --help` after a Codex upgrade.

`codex exec` has no channel into a running turn: no option or subcommand in `codex exec --help` delivers a message mid-run. That leaves three moves:

| You want to | Do |
| --- | --- |
| **Follow up** once it has finished | wait for `<done-flag>`, then **resume** the same session with the next instruction |
| **Steer** it mid-run | **cancel**, then **resume** with the correction |
| **Stop** it for good | **cancel**, then `git worktree remove --force <worktree>` |

### Cancel: signal every session the worker started

```bash
P=$(cat <pgid-file>)
if [ -f <done-flag> ]; then
  cat <done-flag>                                          # finished already: nothing to cancel
elif ps -ww -o args= -p "$P" | grep -qF -- '<worktree>'; then
  # Every session led by the wrapper or a process under it, as a comma list:
  # codex runs each shell-tool command in a session of its own. A session
  # whose leader is not in that tree is never named, so a reused $P can't
  # take your own session with it.
  SIDS=$(ps -e -o pid= -o ppid= -o sid= | awk -v root="$P" '
    { kids[$2] = kids[$2] " " $1; sid[$1] = $3 }
    END { q = root
          while (q != "") { n = split(q, a, " "); q = ""
            for (i = 1; i <= n; i++) { seen[a[i]] = 1; if (sid[a[i]] != "") s[sid[a[i]]] = 1; q = q kids[a[i]] } }
          for (x in s) if (x in seen) out = out (out == "" ? "" : ",") x
          print out }')
  [ -n "$SIDS" ] || SIDS=$P                               # the wrapper exited just now
  pkill -TERM -s "$SIDS"                                   # every process in those sessions
  for i in 1 2 3 4 5; do pgrep -s "$SIDS" >/dev/null || break; sleep 1; done
  pkill -KILL -s "$SIDS"                                   # whatever ignored TERM for 5 s
  [ -f <done-flag> ] || echo "rc=cancelled" > <done-flag>  # the killed wrapper writes none
  pgrep -l -s "$SIDS" || echo "cancelled: nothing left in sessions $SIDS"
else
  echo "pid $P is not this worker's wrapper; nothing killed"
fi
```

Run it as one block. Each Bash call starts a fresh shell, so a later `pkill -s "$P"` would see an empty `$P`.

- **Signal sessions, not the process group.** `kill -- -$P` reaches only the wrapper's process group, and codex moves some children out of it: on 0.167.0 and 0.172.0 MCP-server children ran in process groups of their own inside the wrapper's session. `pkill -s` reaches everything in a session.
- **Signal every session under the wrapper, not only its own.** On 0.172.0 codex ran the model's shell command (`zsh -lc '… && sleep 150 && …'`) in a session of its own, a child of codex but outside `$P`'s session. Signalling `$P`'s session alone stopped codex, and its shell died with it, but the `sleep` survived, reparented to init, and would have kept writing to the worktree had it been a build or a test run. It names only sessions whose leader is in that tree: `$P` passes the `ps … | grep` check whenever its command line names `<worktree>`, which a reused pid can (your own `cd <worktree> && …` shell), and the session around such a pid would be yours. The block reads the process tree **before** it signals anything: once codex dies, its children are reparented and no longer show which worker they belonged to. A command that starts yet another session after that snapshot is still missed.
- **The `ps … | grep` check** refuses to signal a pid that is no longer this worker's wrapper, such as a pid reused after the worker exited. The wrapper's command line contains `<worktree>`.
- **Write the flag yourself.** The wrapper is killed before its `echo "rc=$?"` runs, so without this line the tracked poll waits forever.
- **`$$`, not `$!`.** setsid(1) forks when its caller already leads a process group, which every background job does in a shell with job control. `$!` then names a setsid process that has already exited. The wrapper's own `$$` is right in both cases.

### Follow up or steer: resume the same session

The header of every `codex exec` log names the session. This prints the id that replaces `<session-id>` below:

```bash
grep -m1 '^session id:' <log> | awk '{print $3}'
```

Dispatch the next round detached, exactly like the first. Give each round its own log, last-message file and done-flag (suffix `.2`, `.3`, …): the poll waits for a flag to *appear*, and the earlier round's log is your only record of the id.

```bash
setsid nohup bash -c '
  echo $$ > <pgid-file>
  codex exec -C <worktree> resume <session-id> --dangerously-bypass-approvals-and-sandbox \
    -o <last-msg-file>.2 - < <followup-file> > <log>.2 2>&1
  echo "rc=$?" > <done-flag>.2
' >/dev/null 2>&1 &
disown
```

Poll `<done-flag>.2`. To cancel this round, run the cancel block with `<done-flag>.2`. What each line of the recipe is for:

- **`-C <worktree>` goes before `resume`.** On 0.167.0 `resume` worked in the directory you ran it from, not the session's: resumed from a different repository without `-C`, the header's `workdir:` line named that other repository, so a round run from your live checkout would edit the live checkout. 0.172.0 returns to the session's recorded `workdir:` instead (resumed from another repository without `-C`, the header and the worker's own `pwd` both named the original one), but an explicit `-C` still wins: `codex exec -C <dir> resume …` worked in `<dir>` on both versions. After `resume`, `-C` or `--cd` is rejected before anything runs (`error: unexpected argument '-C' found`, exit 2, on both), so that round writes `rc=2` and does no work.
- **`-c` overrides do not carry over; pass them again.** A session started with `-c model_reasoning_effort="low"` resumed at the config default on both versions. 0.172.0 restores the sandbox: a session started with `-s read-only` resumed read-only though the config default was `danger-full-access`, and a flag passed on the resume replaced it. 0.167.0 did not, so the recipe passes `--dangerously-bypass-approvals-and-sandbox` again. Whether `-m` carries over was not checked; pass it again too.
- **`-` reads the prompt from stdin.** The follow-up file is both the prompt and the stdin that reaches EOF, so the `< /dev/null` rule still holds.
- **After a steer, say so.** Open the follow-up prompt with "your last turn was cancelled; run `git status` before you continue". A cancelled turn can leave edits half-applied.

**Resume or re-dispatch cold?** Resume when the approach was right and the correction is bounded: a test it missed, a checklist finding, a file it should not have touched. The worker keeps what it already read. Re-dispatch cold, with a fresh worktree and a corrected prompt, when the approach itself was wrong, because a resumed worker carries its plan forward. A resume re-sends the conversation so far; whether it costs fewer tokens than a cold re-dispatch is not measured here.

**Observed on 0.172.0.** A resumed worker recalled a codeword from its first turn, also when resumed from another directory. After the cancel block stopped a turn mid-command, the resumed worker named the command it had started and said it had not seen it finish; the edit that command made before the cancel was still in the worktree. **Not verified:** whether a resume costs fewer tokens than a cold re-dispatch, whether `-m` carries over, and any of this on macOS.

## Verification checklist (do NOT skip — this is the whole point)

For each finished worker:
- [ ] **Scope**: `git -C <wt> status --short` — did it touch ONLY the files it was scoped to? (New files are untracked — `git diff --stat` alone misses them.)
- [ ] **Additive**: `git -C <wt> diff | grep '^-'` — did it DELETE or alter existing writes/behavior when it was told to be additive? A deletion in core code is a red flag; read it.
- [ ] **Independent test run — DON'T trust the summary.** Re-run yourself with the main venv against the worktree. A worker claimed "996 passed"; the truth was 995 passed + 1 real failure. For core-engine changes run the FULL suite; a passing new test proves nothing about regressions.
- [ ] **Can't build it locally? Then CI is the SOLE gate — "reviewed + worker says passed" is NOT verified.** When the worker's output is in a language/toolchain the orchestrator host can't build (e.g. a C#/.NET change on a Linux box with no SDK, an iOS target, a CUDA kernel with no GPU), you CANNOT run the step above — so logic-review alone can never catch a compile error. Push the branch, let the PR's build+test gate run, and **do not report the change done until that check is green.** A worker's `using`/import omission, a type mismatch, a signature drift compile clean in the worker's head and pass its self-review, then fail CI: e.g. codex added a reporting test that used `RosterStatus` without `using Halo.App.ViewModels;` — invisible to a Linux-side logic review, a hard `CS0246` in CI. Treat a red CI as an un-finished worker task (fix it yourself or re-dispatch), never as "done, minor CI flake."
- [ ] **Pre-existing vs introduced**: if a test fails, run it on clean `main` too — a failure present on both is pre-existing (e.g. an env-specific test), not your worker's regression. Note it, don't block on it.
- [ ] **Spec adherence**: read the actual diff against what you asked. Workers deviate — one made a "projection" silently drop fields when the spec said identity/superset. Fix it yourself (you're the gate) or re-dispatch.
- [ ] **Then** commit (in the worktree, on its branch), push, PR, let CI confirm, merge.

## Cleanup

After each merge: `git worktree remove <wt> --force`, `git branch -D feat/gap-<slug>`, `git checkout main && git pull --ff-only`. Then cut the next worker's worktree off the freshly-pulled main.
