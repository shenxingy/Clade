"""The fast-run dispatcher's mutations, loaded into test_self_tests_can_fire.py's MUTATIONS.

fast-run.py and its seven fast_run_*.py modules share one self-test
(configs/scripts/fast_run_selftest.py, which also runs the base check's scenarios
from fast_run_selftest_base.py), and each of the eight runs it when given the
flag, so a mutation in any one of them is judged by the whole suite. The
self-test runs a real dispatcher over scratch repositories with a bare remote,
with fast_run_fakes.py standing in for the agent CLIs, gh, land-pr.py and
ci-local.py; nothing touches the network, the owner's git config or systemd.

Each mutation removes one guard the dispatcher claims, and the self-test must
turn red. The first group is what the feature exists for: a task starts only
after what it depends on merged, the slots cap the width, an attempt is judged
by the dispatcher (scope, a clean tree, the task's own verify command, the
repository gate) rather than by the worker's word, a stalled or rate-limited
worker is moved on without a human, and a BLOCKED report stops for one.

Not mutated, and why: the systemd scope and MemoryMax fuse (the self-test runs
without systemd so it can run anywhere; job_lifecycle checks a scope only where
a user manager answers), the SIGKILL ten seconds after SIGTERM (timing; every
fake exits on TERM), the heartbeat cadence (five minutes, longer than any
scenario), the crash-loop breaker (five unclean starts in 30 minutes), and
`gh pr create` and land-pr.py themselves, which the fakes replace: the CLI
contract to land-pr.py is pinned by orchestrator/tests/test_fast_run.py.
Nor is the reset of the refusal clock when a new gate sends a task to landing:
seeing it needs a refusal, then a worker round, then a refusal again, and
whether the old clock has run out by then depends on how fast the host ran
that round, so a scenario for it would be a timing test.

Nor, in the base check (fast_run_base.py): a base gate that times out, or a
base env bootstrap past its 5 minutes, being "unknown" (one gate_timeout_minutes
covers both gates, so the base's would have to run out while the task's own,
on the same loaded host, never does: a timing test again); a git failure while
naming the base commit being "unknown" (the self-test would have to break its
own remote mid-run); a base FAIL that names no step being "unknown" (only a
dirty tree makes one, and the fake ci always names a step); the removal of each
base worktree once its verdict is in, which the end-of-run sweep would redo,
and that sweep itself, which matters only after a crash or a stop left a base
worktree behind (a check at the end cannot tell which of the two removed it);
and the failed_at a hold records, which matters only when a released task's
next worker commits nothing (an unblock clears it, and the release scenarios'
workers commit), where after_worker's own rule, pinned by
unchanged_head_is_not_tested_twice, takes over exactly as it does after retry.
"""

from __future__ import annotations

ENGINE = "configs/scripts/fast_run_engine.py"
PROCS = "configs/scripts/fast_run_procs.py"
AGENTS = "configs/scripts/fast_run_agents.py"
GIT = "configs/scripts/fast_run_git.py"
BASE = "configs/scripts/fast_run_base.py"
PLAN = "configs/scripts/fast_run_plan.py"
LEDGER = "configs/scripts/fast_run_ledger.py"
CLI = "configs/scripts/fast-run.py"

MUTATIONS: dict[str, list[tuple[str, str, str]]] = {
    ENGINE: [
        # What the feature is for.
        ("a task starts only once every dependency merged",
         'if t["phase"] == "waiting" and all(tasks[d]["phase"] == "merged" for d in self.spec(key).depends_on):',
         'if t["phase"] == "waiting":'),
        # 2026-12-01: a land refused after a 502 while the forge merged anyway; start_lands read
        # the merge after the tick's first release, and the run finished with a dependent waiting.
        ("a merge only start_lands sees still queues its dependents before the run can finish",
         "        self.release_ready()\n        self.write_status()",
         "        self.write_status()"),
        ("the slots cap how many workers run at once",
         "        open_ = [r for r in cool if free.get(r, 0) > 0]",
         "        open_ = list(cool)"),
        ("a change outside the task's own files goes back",
         "            outside = [p for p in gitops.changed_paths(wt, mb) if not plans.in_scope(p, spec.owns)]",
         "            outside = []"),
        ("a tree left dirty goes back",
         '            if dirty:\n                problems.append("the tree is not clean; modified or untracked: "',
         '            if False:\n                problems.append("the tree is not clean; modified or untracked: "'),
        ("the task's verify command must exit 0",
         '        if state != "exited" or rc != 0:\n            what = f"was stopped ({reason})" if reason',
         '        if False:\n            what = f"was stopped ({reason})" if reason'),
        ("a FAIL gate goes back",
         '        if verdict == "pass" or (verdict == "partial" and self.settings.get("allow_partial")):',
         '        if verdict in ("pass", "fail") or (verdict == "partial" and self.settings.get("allow_partial")):'),
        ("a FLAKY gate is not green",
         '        if verdict == "pass" or (verdict == "partial" and self.settings.get("allow_partial")):',
         '        if verdict in ("pass", "flaky") or (verdict == "partial" and self.settings.get("allow_partial")):'),
        ("a PARTIAL gate merges only with allow_partial",
         '(verdict == "partial" and self.settings.get("allow_partial"))',
         '(verdict == "partial")'),
        ("a stalled worker is stopped",
         '            if now - live["progress_at"] >= stall:',
         "            if False:"),
        ("a rate limit spends no attempt and moves the task on",
         '            if kind == "rate_limit":',
         "            if False:"),
        ("a rate-limited runtime is cooled down for rate_limit_cooldown_seconds",
         '        r["cooldown_until"] = now + backoff(base, r["strikes"], 3600.0)',
         '        r["cooldown_until"] = now + 1.0'),
        ("a BLOCKED report stops the task for a human",
         '        if report.startswith("BLOCKED:"):',
         "        if False:"),
        ("attempts are capped",
         '        if t["attempt"] >= limit or t["launches"] >= 3 * limit:',
         "        if False:"),
        # A commit is not tested twice: after a failed verify, gate or merge, an attempt that
        # commits nothing blocks (exit 0) or goes back (a crash), and only an unblock reruns it.
        ("an attempt that commits nothing after a failure is not tested again",
         '        if not problems and failed.get("head") == t["head"]:',
         "        if False:"),
        ("a failed verify is remembered at its head",
         'abnormal=False, now=now, failed="verify")',
         "abnormal=False, now=now)"),
        ("a failed gate is remembered at its head",
         'abnormal=False, now=now, failed="gate")',
         "abnormal=False, now=now)"),
        ("a failed merge is remembered at its head",
         'abnormal=False, now=now,\n                       failed="merge")',
         "abnormal=False, now=now)"),
        ("a crashed attempt that committed nothing goes back instead of blocking",
         '            if failed_exit:\n                record["outcome"] = "rejected"\n'
         '                self.retry(t, f"The previous attempt (on {runtime}) {how} and committed nothing',
         '            if False:\n                record["outcome"] = "rejected"\n'
         '                self.retry(t, f"The previous attempt (on {runtime}) {how} and committed nothing'),
        ("an unblock lets the same commit run again",
         '            t["failed_at"] = None   # the owner says something changed: the same commit may run again',
         "            pass"),
        # A merge the forge refuses (land-pr exit 18) is landed again with the same gate record,
        # waiting longer each time, and blocks with the forge's answer only after the window.
        ("a refused merge is retried, not blocked at once",
         '        if state == "exited" and rc == 18:',
         "        if False:"),
        ("the refusal window ends",
         '        retry = now + delay <= t["land_refused_since"] + window   # 0 minutes: no delay fits',
         "        retry = True"),
        ("a refused merge waits in landing, not in front of a new gate",
         '            t["not_before"] = now + delay\n',
         '            self.setphase(t, "gate_wait", not_before=now + delay)\n'),
        ("the refusal block quotes the forge's last answer",
         'f"answer: {said}", resume="landing")',
         'f"answer: (none)", resume="landing")'),
        ("an unblock resets the refusal clock",
         '            t["land_refused_since"], t["land_refusals"] = None, 0   # and a refused merge gets a full window',
         "            pass"),
        ("refused lands do not use up the git or gh retries",
         '        tries = t["land_tries"] - int(t.get("land_refused_tries") or 0)',
         '        tries = t["land_tries"]'),
        # A doubling wait stops at its cap: past a count of 1,024, 2 ** (n - 1) no longer converts to a
        # float. backoff() must stop the exponent, and each wait must go through it.
        ("a doubling wait stops growing at its cap",
         "    return min(base * 2 ** min(n - 1, 64), cap)",
         "    return min(base * 2 ** (n - 1), cap)"),
        ("the run's own wait goes through backoff()",
         '        return backoff(float(self.settings["backoff_seconds"]), n, float(self.settings["backoff_cap_seconds"]))',
         '        return min(float(self.settings["backoff_seconds"]) * 2 ** (n - 1), float(self.settings["backoff_cap_seconds"]))'),
        ("a refused merge's wait goes through backoff()",
         '        delay = self.backoff_after(refusals)',
         '        delay = min(float(self.settings["backoff_seconds"]) * 2 ** (refusals - 1),\n'
         '                    float(self.settings["backoff_cap_seconds"]))'),
        ("an abnormal exit's wait goes through backoff()",
         '            delay = self.backoff_after(t["abnormal_streak"])',
         '            delay = min(float(self.settings["backoff_seconds"]) * 2 ** (t["abnormal_streak"] - 1),\n'
         '                        float(self.settings["backoff_cap_seconds"]))'),
        ("a rate-limited runtime's rest goes through backoff()",
         '        r["cooldown_until"] = now + backoff(base, r["strikes"], 3600.0)',
         '        r["cooldown_until"] = now + min(base * 2 ** (r["strikes"] - 1), 3600.0)'),
        # The rest of the engine.
        ("the worker's environment goes through worker_env",
         "        env = agents.worker_env(self.child_env(t, drop=False),",
         "        env = (lambda base, **_: base)(self.child_env(t, drop=False),"),
        ("an admission reserves the memory it admitted for the rest of the tick",
         '        if avail is not None:\n            self.host["mem_available"] = avail - need',
         '        if False:\n            self.host["mem_available"] = avail - need'),
        # The load gate, and which jobs pass through it. Every dispatcher in the self-test
        # measures a fixed host at a load of 0.1 per CPU, so only
        # load_holds_verify_and_gate_never_workers (and the admission unit check, for the
        # first) can see these.
        ("a load above max_load_per_cpu holds a job",
         '        if load_matters and load is not None and load > float(self.settings["max_load_per_cpu"]):',
         "        if False:"),
        ("the load never holds a worker",
         '            refused = self.admit("prepare" if not t["prepared"] else "worker", load_matters=False)',
         '            refused = self.admit("prepare" if not t["prepared"] else "worker", load_matters=True)'),
        ("the load holds a verify job",
         '            refused = self.admit("verify", load_matters=True)',
         '            refused = self.admit("verify", load_matters=False)'),
        ("the load holds a gate",
         '            refused = self.admit("gate", load_matters=True)',
         '            refused = self.admit("gate", load_matters=False)'),
        ("shedding stops the youngest job",
         '        youngest = max(running, key=lambda t: t["job"]["started"])',
         '        youngest = min(running, key=lambda t: t["job"]["started"])'),
        ("a land job is never shed",
         '                   if t.get("job") and not t["job"].get("term_at") and t["job"]["kind"] != "land"]',
         '                   if t.get("job") and not t["job"].get("term_at")]'),
        ("every PR says what could not be verified",
         '                f"Could not verify: {unverified}"]',
         "                ]"),
        ("the captured environment is deleted when the run ends",
         "        if env_file.exists():\n            env_file.unlink()",
         "        if False:\n            env_file.unlink()"),
        # test_fast_run.py proves the real ci-local.py and land-pr.py parse what gate_command
        # and land_command build; these prove the dispatcher calls them with exactly that.
        ("the gate is called with the command line ci-local.py was checked against",
         "gate_command(self.ci_cmd), wt,",
         "[*self.ci_cmd], wt,"),
        ("an unblock never overwrites an earlier attempt's brief or log",
         '''        return directory / (f"a{t['seq']}.{suffix}" if launch else suffix)''',
         '''        return directory / (f"a{t['launches']}.{suffix}" if launch else suffix)'''),
        ("land-pr.py is called with the command line it was checked against",
         '            argv = land_command(self.land_cmd, t["pr"], t["gate"]["record"], wt, self.remote,\n'
         '                                allow_partial=t["gate"].get("verdict") == "partial")',
         '            argv = [*self.land_cmd, str(t["pr"]), "--record", str(t["gate"]["record"]), "--repo", str(wt),\n'
         '                    *(["--allow-partial"] if t["gate"].get("verdict") == "partial" else [])]'),
        # `unblock --own` (2026-12-01): a worker that needs a file outside its task can get it
        # from the owner, and the dispatcher still checks every changed path against one list.
        ("an unblock --own adds its paths to the task",
         '                t["owns_added"] = sorted({*(t.get("owns_added") or []), *own})',
         "                pass"),
        ("the scope check, the brief and the PR body read the paths an unblock added",
         '        added = [p for p in self.state["tasks"][key].get("owns_added") or [] if p not in spec.owns]',
         "        added: list[str] = []"),
        ("the PR body names the paths the owner added",
         "        if added:\n            owns += (",
         "        if False:\n            owns += ("),
        # The base check (fast_run_base.py), where the engine calls it.
        ("a red gate asks whether its base fails the same steps before a worker goes back",
         "            if verdict == \"fail\" and self.base_check(t, result, review, feedback, now):",
         "            if False:"),
        ("a base gate holds one of the gate_slots a task's gate waits for",
         "        slots = int(self.settings[\"gate_slots\"]) - self.gate_jobs()   # base gates hold slots too",
         "        slots = int(self.settings[\"gate_slots\"]) - sum(t[\"phase\"] == \"gating\" for t in self.state[\"tasks\"].values())"),
        ("a merge in the run re-checks the tasks held on a red base",
         "        self.base_moved(time.time())   # held tasks are checked against the new base",
         "        pass"),
        ("an unblock releases a held task from its base",
         "            t[\"held_on\"], t[\"base_check\"] = None, None   # a held task goes back, whatever the base says",
         "            pass"),
        ("a hold is reported once per red base, not once per held task",
         "        if report:\n            self.append_repo_blocker(t, reason)",
         "        if True:\n            self.append_repo_blocker(t, reason)"),
        ("a configured gate command names its failing step, so its base is checked too",
         '"failed": [] if ok else [basecheck.GATE_COMMAND]}',
         '"failed": []}'),
        ("no job passes on an inherited CLADE_FAST_RUN_BASE: only a base gate is the base",
         '        env.pop("CLADE_FAST_RUN_BASE", None)   # set only on a base gate: a dispatcher run inside one must not pass it on',
         "        pass"),
        ("an unblock reaches a held task that a merge moved to a re-check",
         '            if t["phase"] not in ("blocked", "failed") and not rechecking:',
         '            if t["phase"] not in ("blocked", "failed"):'),
        ("stop_jobs tells a job that ended on its own to start nothing after it",
         "        self.stopping_jobs = True\n",
         "        self.stopping_jobs = False\n"),
        ("blockers.md lists a held task under its red base, not on a line of its own",
         "            if t in held:\n                continue",
         "            if False:\n                continue"),
        ("an unblock hands on or stops the base gate its task carries",
         "                self.hand_on_base_job(t)   # to another task waiting on that base, or stopped",
         "                pass"),
        ("a consumed unblock clears its task's mark",
         '            t.pop("unblocking", None)   # consumed, applied or not: t may carry a base gate again',
         "            pass"),
        ("a due fetch of the base runs each tick",
         "        self.base_refetch_due(now)\n        self.start_base_gates(now)",
         "        self.start_base_gates(now)"),
        ("a run with a fetch of the base still to try does not end",
         '        return not (self.state.get("base_refetch")\n',
         "        return not (False\n"),
    ],
    BASE: [
        ("check_base false keeps a red gate's old path: no base gate",
         '        if not self.settings.get("check_base") or not failed:',
         "        if not failed:"),
        ("a head failing exactly what its base fails is held",
         "        if mine == theirs:\n            self.base_hold(t, now)",
         "        if False:\n            self.base_hold(t, now)"),
        ("a head whose failing steps differ from its base's goes back",
         "        if mine == theirs:\n            self.base_hold(t, now)",
         "        if mine & theirs:\n            self.base_hold(t, now)"),
        ("a base commit is gated once per run: a later failure on it uses the verdict",
         '        known = self.state["bases"].get(check["sha"])',
         "        known = None"),
        ("a red base is reported once, however many tasks it holds",
         '        if entry is None or entry.get("reported"):',
         "        if entry is None:"),
        ("a base gate that was shed or stopped keeps no verdict and runs again",
         '        if reason.startswith(UNCHARGED):\n            self.event(None, "base-gate-interrupted"',
         '        if False:\n            self.event(None, "base-gate-interrupted"'),
        ("a base whose env bootstrap failed is unknown, never gated as if prepared",
         "            if state == \"exited\" and rc == 0:\n                if not self.stopping_jobs:",
         "            if True:\n                if not self.stopping_jobs:"),
        ("the base gate runs as the base, not as the task carrying it",
         '        env.update({"CLADE_FAST_RUN_TASK": "", "CLADE_FAST_RUN_BASE": sha})',
         '        env.update({"CLADE_FAST_RUN_TASK": ""})'),
        ("a held task goes back only once the merged tip passes its steps",
         '        if base["verdict"] == "unknown" or still:\n            if self.base_newer_tip(t, now):',
         "        if False:\n            if self.base_newer_tip(t, now):"),
        ("a task held after a merge in the run is checked against the merged tip at once",
         "        if not self.base_newer_tip(t, now):\n            self.base_block(t)\n            self.report_red_base(",
         "        if True:\n            self.base_block(t)\n            self.report_red_base("),
        ("a re-check that stays red goes on to a newer tip another merge made meanwhile",
         "            if self.base_newer_tip(t, now):   # another merge landed while this tip was gated",
         "            if False:"),
        ("a merge that moves held tasks to a re-check rewrites blockers.md",
         "            self.write_blockers()   # they wait on the new tip now; held again, block() lists them again",
         "            pass"),
        ("a run that is stopping starts no base gate when the base's bootstrap ends",
         "                if not self.stopping_jobs:   # a run stopping now starts no gate: the next run prepares it again",
         "                if True:"),
        ("a base gate waits on the load, as a task's gate does",
         '                   else self.admit("gate", load_matters=True))',
         "                   else None)"),
        ("a base commit being gated is not gated again beside itself",
         "            if sha in running or carrier is None:",
         "            if carrier is None:"),
        ("a failing step is named down to the step, not only its job",
         '''    return f"{item.get('workflow')} › {item.get('job')} › {item.get('step')}"''',
         '''    return f"{item.get('workflow')} › {item.get('job')}"'''),
        # PR #342's review: a hold reports, a re-hold names the newest tip and shares its report,
        # a base gate killed from outside is unknown, a failed fetch after a merge is tried again
        # (boundedly), and an unblock never waits for the base gate its task carries.
        ("a hold reports its red base",
         '''            self.report_red_base(sha, check["failed"])''',
         "            pass"),
        ("a task held again is held on the newest tip it still fails on",
         '''                t["held_on"] = check["sha"]''',
         "                pass"),
        ("a tip held again after a reported base is not reported again",
         '''                    self.state["bases"][check["sha"]]["reported"] = True''',
         "                    pass"),
        ("a hold that went straight to a re-check is reported, on the tip",
         '''            self.report_red_base(t["held_on"], sorted(still) or check["failed"])''',
         "            pass"),
        ("a base gate killed by a signal is unknown, not red",
         '''        elif state != "exited" or (rc or 0) > 128:''',
         '''        elif state != "exited":'''),
        ("a base gate killed with its process group is unknown, not red",
         '''        elif state != "exited" or (rc or 0) > 128:''',
         "        elif (rc or 0) > 128:"),
        ("a failed fetch of the base after a merge is tried again",
         "            self.base_refetch_later(exc, now)\n            return",
         '''            self.event(None, "base-unknown", detail=str(exc))\n            return'''),
        ("a fetch of the base that keeps failing is given up",
         "        if not held or tries > BASE_REFETCH_TRIES:",
         "        if not held:"),
        ("a failed fetch with no held task is not tried again",
         "        if not held or tries > BASE_REFETCH_TRIES:",
         "        if tries > BASE_REFETCH_TRIES:"),
        ("a fetch of the base is tried again only once it is due",
         '''        if due and now >= due["at"]:''',
         "        if due:"),
        ("an unblock hands its base gate on to another task waiting on that tip",
         '''        if heir is not None:\n            heir["job"], t["job"] = job, None''',
         '''        if False:\n            heir["job"], t["job"] = job, None'''),
        ("with no task to take it, an unblock stops its base gate",
         '''        procs.request_stop(job, "stop: the task waiting on it was unblocked")''',
         "        pass"),
        ("a task whose unblock waits for a stop carries no new base gate",
         '''            carrier = next((t for t in group if not t.get("job") and not t.get("unblocking")), None)''',
         '''            carrier = next((t for t in group if not t.get("job")), None)'''),
    ],
    PROCS: [
        ("a restarted dispatcher adopts a worker that is still running",
         '    elif read_status(job) is None and job.get("boot") == boot_id() and pid_alive(pid) and (',
         "    elif False and ("),
        ("a zombie is not a live job",
         '    if len(parts) != 2 or parts[0].startswith("Z"):',
         "    if len(parts) != 2:"),
        # job_lifecycle checks it with a job record whose pid is the self-test's own, so it needs
        # /proc and cgroup v2, not a user manager: it fires in a .scope and in a .service alike.
        ("a scoped job is never measured by the dispatcher's own cgroup",
         "            if path and own and path != own:",
         "            if path and own:"),
    ],
    AGENTS: [
        ("a worker never inherits the parent session's CLAUDECODE",
         "    env = {k: v for k, v in base.items() if k not in DROP_ENV}",
         "    env = dict(base)"),
        ("codex has no max effort: max is sent as xhigh",
         '"max": "xhigh"}',
         '"max": "max"}'),
        ("only the end of a failed log can name a rate limit",
         "    lines = log_tail.strip().splitlines()[-30:]",
         "    lines = log_tail.strip().splitlines()"),
        ("a retry's brief says an unchanged commit is not tested again",
         '"attempt that commits nothing is not tested again on the same commit: the task waits for the owner.",',
         '"",'),
    ],
    GIT: [
        ("a rename counts as both of its paths",
         '    out = git(repo, "diff", "--name-only", "--no-renames", "-z", base, "HEAD")',
         '    out = git(repo, "diff", "--name-only", "-M", "-z", base, "HEAD")'),
        ("the status probe never takes index.lock in a worker's tree",
         'STATUS = ("git", "--no-optional-locks", "status")',
         'STATUS = ("git", "status")'),
        ("linked env directories are excluded from git",
         "    if not rels:\n        return\n    path = common / \"info\" / \"exclude\"",
         "    if True:\n        return\n    path = common / \"info\" / \"exclude\""),
        ("a worktree is found by its real path, however the caller spells it",
         "        if os.path.realpath(listed) == wanted:",
         "        if listed == str(path):"),
        ("a worktree a crash left behind is reused, not added again",
         "    ref = registered_ref(repo, path)\n    if ref is not None:",
         "    ref = registered_worktrees(repo).get(str(path))\n    if ref is not None:"),
        ("a worktree whose directory is gone is still removed",
         "    if path.exists() or registered_ref(repo, path) is not None:",
         "    if path.exists() or str(path) in registered_worktrees(repo):"),
        ("a pull request body is replaced through the REST API, since gh 2.45 fails every `gh pr edit`",
         '    gh(argv0, ["api", "--method", "PATCH", f"repos/{{owner}}/{{repo}}/pulls/{number}", "-F", f"body=@{body}",\n'
         '               "--silent"], cwd, env)',
         '    gh(argv0, ["pr", "edit", str(number), "--body-file", str(body)], cwd, env)'),
        ("a base worktree a crash left at another commit is replaced, not gated in its place",
         "            if head(path) == commit and not dirty_paths(path):",
         "            if True:"),
    ],
    PLAN: [
        ("a task title must be a Conventional Commit",
         "    if not isinstance(title, str) or not CONVENTIONAL.match(title):",
         "    if not isinstance(title, str):"),
        ("implementation work keeps the runtime's default effort, never a lower one",
         '    "implement": None, "fix": None, "review": None, "docs": None,',
         '    "implement": "low", "fix": None, "review": None, "docs": None,'),
        ("check_base must be true or false",
         '    if not isinstance(settings.get("check_base"), bool):',
         "    if False:"),
        ("an owns entry is a literal relative path, never one outside the repository",
         '_norm(path).is_absolute() or ".." in _norm(path).parts or any(',
         "False and any("),
    ],
    LEDGER: [
        ("a held or unready task cannot be claimed",
         '                if not self._ready(task, data["tasks"]):\n'
         '                    raise LedgerError("task is not ready or another session holds it; no claim granted")',
         '                if False:\n'
         '                    raise LedgerError("task is not ready or another session holds it; no claim granted")'),
        ("acceptance comes from a session other than the worker's",
         '            if actor == holder:\n'
         '                raise LedgerError("accept from a separate reviewing session or human session")',
         '            if False:\n'
         '                raise LedgerError("accept from a separate reviewing session or human session")'),
    ],
    CLI: [
        ("a run that shares a file with an unfinished run is refused",
         '    for manifest_file in sorted(runs_root(common).glob("*/manifest.json")):',
         "    for manifest_file in []:"),
        ("a run whose daemon has not written state yet holds its files",
         '        phase = t.get("phase", "waiting")',
         '        phase = t.get("phase", "merged")'),
        ("a path an unblock --own added is held until its task merges",
         '*(t.get("owns_added") or []),',
         ""),
        ("a queued unblock --own holds its paths at once",
         '            queued.setdefault(command.get("task"), []).extend(command.get("own") or [])',
         "            pass"),
        ("unblock --own refuses a path that a task able to run at the same time holds",
         "        if pairs:\n            clashes.append(",
         "        if False:\n            clashes.append("),
        ("unblock --own may add a path that a task waiting for this one owns",
         "        if other == key or other in plan.upstream(key) or key in plan.upstream(other):",
         "        if other == key:"),
        ("unblock --own refuses a path another run holds",
         '    clashes += other_runs_overlap(Path(manifest["common_dir"]), run_dir.name, {key: paths})',
         "    clashes += []"),
        ("the command line hands --own to the unblock",
         "clear_runtimes=args.clear_runtimes, own=args.own)",
         "clear_runtimes=args.clear_runtimes, own=[])"),
        ("one dispatcher per run",
         "        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)\n    except OSError:\n        lock.close()",
         "        pass\n    except OSError:\n        lock.close()"),
        # Without it the self-test's daemon waits on the host that runs it: a 4 GiB cgroup cap
        # held its verify for good (2026-11-30). The log line stays, so only the status shows it.
        ("the daemon measures the fixed host CLADE_FAST_RUN_FIXED_HOST names",
         "                                    probe=None if host is None else host.copy)",
         "                                    probe=None)"),
        ("unblock accepts a held task that a merge moved to a re-check",
         '''    if task["phase"] not in ("blocked", "failed") and not rechecking:''',
         '''    if task["phase"] not in ("blocked", "failed"):'''),
    ],
}

NO_OP_CONTROLS: dict[str, list[tuple[str, str, str]]] = {
    ENGINE: [
        ("a comment changes",
         "        # Reserve it: the next admission in this tick must not count the same free memory.",
         "        # Reserve the memory (a no-op control: only this comment changes)."),
    ],
    CLI: [
        ("an equivalent spelling of the slot sum",
         "    width = sum(slots.get(r, 0) for r in exes)",
         "    width = sum([slots.get(r, 0) for r in exes])"),
    ],
}
