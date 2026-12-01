"""The fast-run dispatcher's mutations, loaded into test_self_tests_can_fire.py's MUTATIONS.

fast-run.py and its six fast_run_*.py modules share one self-test
(configs/scripts/fast_run_selftest.py), and each of the seven runs it when given
the flag, so a mutation in any one of them is judged by the whole suite. The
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
"""

from __future__ import annotations

ENGINE = "configs/scripts/fast_run_engine.py"
PROCS = "configs/scripts/fast_run_procs.py"
AGENTS = "configs/scripts/fast_run_agents.py"
GIT = "configs/scripts/fast_run_git.py"
PLAN = "configs/scripts/fast_run_plan.py"
LEDGER = "configs/scripts/fast_run_ledger.py"
CLI = "configs/scripts/fast-run.py"

MUTATIONS: dict[str, list[tuple[str, str, str]]] = {
    ENGINE: [
        # What the feature is for.
        ("a task starts only once every dependency merged",
         'if t["phase"] == "waiting" and all(tasks[d]["phase"] == "merged" for d in self.spec(key).depends_on):',
         'if t["phase"] == "waiting":'),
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
         '        r["cooldown_until"] = now + min(base * 2 ** (r["strikes"] - 1), 3600.0)',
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
    ],
    PROCS: [
        ("a restarted dispatcher adopts a worker that is still running",
         '    elif read_status(job) is None and job.get("boot") == boot_id() and pid_alive(pid) and (',
         "    elif False and ("),
        ("a zombie is not a live job",
         '    if len(parts) != 2 or parts[0].startswith("Z"):',
         "    if len(parts) != 2:"),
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
    ],
    PLAN: [
        ("a task title must be a Conventional Commit",
         "    if not isinstance(title, str) or not CONVENTIONAL.match(title):",
         "    if not isinstance(title, str):"),
        ("implementation work keeps the runtime's default effort, never a lower one",
         '    "implement": None, "fix": None, "review": None, "docs": None,',
         '    "implement": "low", "fix": None, "review": None, "docs": None,'),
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
