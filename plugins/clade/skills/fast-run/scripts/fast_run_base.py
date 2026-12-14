#!/usr/bin/env python3
"""fast_run_base.py — the fast-run dispatcher's base check: is a red gate red on the base too?

A gate can fail on steps that the commit a task was built on already fails: the default
branch itself is red. A worker sent back for that can only rediscover it, spend an
attempt and report BLOCKED, and every task in flight does the same. With the
`check_base` setting on (the default), fast_run_engine.Engine mixes in BaseCheck:

  trigger  after_gate hands a FAIL that names its failing steps here. The task waits in
           `base_wait` on B, the merge-base of its head and <remote>/<base>.
  gate     B is gated once per run, in a detached worktree at
           <worktree_root>/<run_id>/.bases/<sha12>, prepared like a task's worktree and
           holding one of the gate_slots. Its job rides on one waiting task; the result
           is kept in state["bases"][B]. A shed, a stop or a restart keeps nothing (it
           runs again); a timeout, an unreadable record, a failed env bootstrap and a gate
           killed from outside (no exit status, or an exit above 128) are "unknown",
           never red.
  resolve  B unknown or green: back to a worker exactly as before (unknown says so).
           B fails every one of the head's failing steps, and maybe more: held
           (blocked) with a brief to merge the base, and the red base is reported once
           per run. A head that fails a step B passes goes back to a worker, told which
           of its failing steps fail on B too.
  release  a merge in this run gates the new base tip once; each held task none of
           whose steps fails there goes back to merge it, the others stay held on that
           tip with no new report. A task that would be held on a commit older than the
           newest merged tip (held after a merge, or re-checked on a tip another merge
           has since passed) is checked against that tip at once. A fetch of the tip that
           fails is tried again, backing off, BASE_REFETCH_TRIES times, and the run does
           not end meanwhile. An unblock releases one by hand, also while it waits on a
           re-check: a base gate it carries goes on for another task waiting on that tip,
           or is stopped.

Stdlib only.
"""

from __future__ import annotations

import json
import platform
import re
import shutil
import sys
from pathlib import Path
from typing import Any

import fast_run_git as gitops
import fast_run_procs as procs

UNCHARGED: tuple[str, ...] = ("shed", "stop", "restart")     # kill reasons that spend no attempt (the engine's too)
BASE_KINDS: tuple[str, ...] = ("base_prepare", "base_gate")  # the jobs that gate a base commit; each holds a gate slot
GATE_COMMAND = "the gate command"                            # the one failing step a configured gate command names
BASE_REFETCH_TRIES = 8   # a fetch that failed after a merge is tried again this often, backing off: ~20 min by default


def step_name(item: dict[str, Any]) -> str:
    """One failing ci-local step, as '<workflow> › <job> › <step>'."""
    return f"{item.get('workflow')} › {item.get('job')} › {item.get('step')}"


def mainline_result(repo: Path, branch: str, sha: str) -> dict[str, Any] | None:
    """Reuse only a complete ci-local result for this base tree. A miss runs the normal gate."""
    try:
        root = gitops.common_dir(repo) / "clade-mainline"
        latest = root / "latest.json"
        if not latest.is_file() or latest.stat().st_size > 65536:
            return None
        meta = json.loads(latest.read_bytes())
        if not isinstance(meta, dict) or meta.get("kind") != "mainline" or meta.get("branch") != branch:
            return None
        head = meta.get("head")
        if not isinstance(head, str) or not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", head):
            return None
        status = meta.get("status")
        if status not in ("red", "green"):
            return None
        tree = gitops.git(repo, "rev-parse", "--verify", f"{sha}^{{tree}}")
        if tree != meta.get("tree") or gitops.git(repo, "rev-parse", "--verify", f"{head}^{{tree}}") != tree:
            return None
        verdict, code = ("fail", 1) if status == "red" else ("pass", 0)
        results = [(meta, "head")]
        if "rerun" in meta:
            results.append((meta["rerun"], "rerun"))
        steps = None
        for record, role in results:
            log = root / "logs" / f"{head[:8]}-{role}.log"
            if (not isinstance(record, dict) or record.get("log") != str(log) or record.get("status") != status
                    or record.get("exit") != code or not log.is_file() or log.is_symlink()
                    or log.stat().st_size > 8 * 1024 * 1024):
                return None
            report = json.loads(log.read_bytes().split(b"\n--- stderr ---\n", 1)[0])
            if (not isinstance(report, dict) or report.get("verdict") != verdict or report.get("exit") != code
                    or report.get("head") != head or report.get("dirty") is not False
                    or report.get("platform") != platform.system() or report.get("flaky")
                    or report.get("partial") or report.get("unproven") or report.get("left_out")):
                return None
            failed = report.get("failed")
            if not isinstance(failed, list) or bool(failed) != (verdict == "fail"):
                return None
            if not failed and not (isinstance(report.get("passed"), list) and report["passed"]):
                return None
            if not all(isinstance(row, dict) and all(isinstance(row.get(k), str) and row[k].strip()
                       for k in ("workflow", "job", "step")) for row in failed):
                return None
            names = sorted({step_name(row) for row in failed})
            if steps is not None and steps != names:
                return None
            steps = names
        return {"verdict": verdict, "failed": steps, "record": str(latest),
                "summary": f"mainline-ci {verdict} at {head[:12]} (same tree)"}
    except (OSError, ValueError, RecursionError, gitops.GitError):
        return None


class BaseCheck:
    """Mixed into fast_run_engine.Engine: every `self` here is the engine."""

    def base_where(self: Any, sha: str | None) -> str:
        return f"{self.remote}/{self.base}" + (f" at {sha[:12]}" if sha else "")

    def base_tip(self: Any) -> str:
        """Fetch <remote>/<base>; its tip, or a GitError. One seam, so a test can fail one fetch."""
        return gitops.fetch_base(self.repo, self.remote, self.base, self.env)

    def gate_jobs(self: Any) -> int:
        """Gates holding a gate slot: tasks gating, and base gates with their env bootstrap."""
        return sum(1 for t in self.state["tasks"].values()
                   if t["phase"] == "gating" or (t.get("job") and t["job"]["kind"] in BASE_KINDS))

    # ─── Trigger ─────────────────────────────────────────────────────

    def base_check(self: Any, t: dict[str, Any], result: dict[str, Any], review: str, feedback: str,
                   now: float) -> bool:
        """Take a FAIL gate to the base check. False: not checked, and the caller sends it back."""
        failed = result.get("failed") or []
        if not self.settings.get("check_base") or not failed:
            return False
        check = {"sha": None, "head": t["head"], "failed": sorted(set(failed)), "review": review,
                 "feedback": feedback, "recheck": False}
        t["base_check"] = check
        try:
            tip = self.base_tip()
            check["sha"] = gitops.merge_base(self.repo, t["head"], tip)
        except gitops.GitError as exc:
            self.base_resolve(t, {"verdict": "unknown", "failed": [],
                                  "summary": f"git could not name the base commit: {exc}"}, now)
            return True
        self.base_wait(t, now)
        return True

    def base_wait(self: Any, t: dict[str, Any], now: float) -> None:
        """Resolve at once from a base already gated in this run; otherwise wait for its gate."""
        check = t["base_check"]
        known = self.state["bases"].get(check["sha"])
        if known:
            self.base_resolve(t, known, now)
            return
        self.setphase(t, "base_wait", reason=None, resume_phase=None)
        self.event(t["key"], "base-wait", detail=f"{'re-checking' if check['recheck'] else 'checking'} whether "
                                                 f"{'; '.join(check['failed'])} fail on {self.base_where(check['sha'])}")

    # ─── The base gate ───────────────────────────────────────────────

    def start_base_gates(self: Any, now: float) -> None:
        """Gate each base commit a task waits on, once: one job, carried by one waiting task."""
        tasks = list(self.state["tasks"].values())
        running = {t["job"].get("sha") for t in tasks if t.get("job") and t["job"]["kind"] in BASE_KINDS}
        waiting: dict[str, list[dict[str, Any]]] = {}
        for t in tasks:
            if t["phase"] == "base_wait" and t.get("base_check"):
                waiting.setdefault(t["base_check"]["sha"], []).append(t)
        for sha, group in waiting.items():
            # A task whose unblock waits for its base gate to stop carries no new one meanwhile.
            carrier = next((t for t in group if not t.get("job") and not t.get("unblocking")), None)
            if sha in running or carrier is None:
                continue
            if self.settings["gate"] == "ci-local":
                cached = mainline_result(self.repo, self.base, sha)
                if cached:
                    self.base_done(sha, cached, now)
                    continue
            why = ("a free gate slot" if self.gate_jobs() >= int(self.settings["gate_slots"])
                   else self.admit("gate", load_matters=True))
            if why:
                for t in group:
                    t["waiting_for"] = f"{why}, to gate {self.base_where(sha)}"
                continue
            self.launch_base(carrier, sha, now)

    def base_env(self: Any, carrier: dict[str, Any], sha: str) -> dict[str, str]:
        env = self.child_env(carrier)
        env.update({"CLADE_FAST_RUN_TASK": "", "CLADE_FAST_RUN_BASE": sha})
        return env

    def launch_base(self: Any, carrier: dict[str, Any], sha: str, now: float) -> None:
        path = Path(self.manifest["worktree_root"]) / self.run_id / ".bases" / sha[:12]
        self.event(None, "base-gate", detail=f"gating {self.base_where(sha)} in {path}", sha=sha)
        try:
            gitops.add_detached_worktree(self.repo, path, sha)
        except (gitops.GitError, OSError) as exc:
            self.base_done(sha, {"verdict": "unknown", "failed": [], "record": None,
                                 "summary": f"its worktree could not be created: {exc}"}, now)
            return
        command = self.manifest.get("env_bootstrap")
        if not command:
            self.launch_base_gate(carrier, sha, path)
            return
        log = self.run_dir / "gates" / f"base-{sha[:12]}.prepare.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        self.launch(carrier, "base_prepare", ["/bin/sh", "-c", command], path, log,
                    env=self.base_env(carrier, sha), fields={"sha": sha, "head": sha, "worktree": str(path)})

    def launch_base_gate(self: Any, carrier: dict[str, Any], sha: str, path: Path) -> None:
        links = gitops.link_env(self.repo, path)
        gitops.exclude_paths(self.common, links)
        record = self.run_dir / "gates" / f"base-{sha[:12]}.json"
        self.launch_gate(carrier, "base_gate", path, record, env=self.base_env(carrier, sha),
                         fields={"sha": sha, "head": sha, "worktree": str(path), "record": str(record),
                                 "links": links})

    def after_base_job(self: Any, t: dict[str, Any], job: dict[str, Any], state: str, rc: int | None,
                       now: float) -> None:
        sha, reason = job["sha"], job.get("kill_reason") or ""
        if reason.startswith(UNCHARGED):
            self.event(None, "base-gate-interrupted", detail=f"{self.base_where(sha)}: {reason}", sha=sha)
            return   # nothing is stored: start_base_gates runs it again
        result: dict[str, Any]
        if job["kind"] == "base_prepare":
            if state == "exited" and rc == 0:
                if not self.stopping_jobs:   # a run stopping now starts no gate: the next run prepares it again
                    self.launch_base_gate(t, sha, Path(job["worktree"]))
                return
            what = f"was stopped ({reason})" if reason else f"exited {rc}"
            result = {"verdict": "unknown", "failed": [], "summary": f"the env bootstrap {what} (log: {job['log']})"}
        elif reason.startswith("timeout"):
            result = {"verdict": "unknown", "failed": [],
                      "summary": f"the gate did not finish within {self.settings['gate_timeout_minutes']} "
                                 f"minutes (log: {job['log']})"}
        elif state != "exited" or (rc or 0) > 128:
            # Killed from outside the dispatcher (its own stops are above): the OOM killer, systemd-
            # oomd, a person. With no exit status, or the shell's 128 + signal, a configured gate
            # command would read as failing "the gate command" on the base, and hold every task.
            how = f"by signal {(rc or 0) - 128} (exit {rc})" if state == "exited" else "with no exit status"
            result = {"verdict": "unknown", "failed": [],
                      "summary": f"the gate was killed {how} before it finished (log: {job['log']})"}
        else:
            read = self.read_gate(job, state, rc)
            verdict, failed = read["verdict"], read.get("failed") or []
            if verdict not in ("pass", "fail", "partial", "flaky") or (verdict == "fail" and not failed):
                verdict = "unknown"   # unreadable, NOTHING RAN, or a FAIL that names no step (a dirty tree)
            result = {"verdict": verdict, "failed": failed, "summary": read["summary"]}
        result["record"] = job.get("record")
        self.base_done(sha, result, now, job)

    def base_done(self: Any, sha: str, result: dict[str, Any], now: float,
                  job: dict[str, Any] | None = None) -> None:
        """Keep the base's verdict for the rest of the run, remove its worktree, resolve its waiters."""
        self.state["bases"][sha] = result
        self.event(None, "base-gated", detail=f"{self.base_where(sha)}: {result['verdict']} ({result['summary']})",
                   sha=sha, verdict=result["verdict"], failed=result["failed"])
        if job and job.get("worktree"):
            path = Path(job["worktree"])
            gitops.unlink_env(path, job.get("links") or [])
            problems = gitops.remove_worktree(self.repo, path, None, None)
            if problems:
                self.event(None, "cleanup-warning", detail="; ".join(problems))
        for t in list(self.state["tasks"].values()):
            if t["phase"] == "base_wait" and (t.get("base_check") or {}).get("sha") == sha:
                self.base_resolve(t, result, now)

    def remove_base_worktrees(self: Any) -> None:
        """At the end of a run: remove any base worktree a crash or a stop left behind."""
        root = Path(self.manifest["worktree_root"]) / self.run_id / ".bases"
        if not root.is_dir():
            return
        for path in sorted(root.iterdir()):
            problems = gitops.remove_worktree(self.repo, path, None, None)
            if path.exists():
                shutil.rmtree(path, ignore_errors=True)
            if problems:
                self.event(None, "cleanup-warning", detail="; ".join(problems))
        gitops.git(self.repo, "worktree", "prune", check=False)
        try:
            root.rmdir()
        except OSError:
            pass

    # ─── Resolve ─────────────────────────────────────────────────────

    def base_resolve(self: Any, t: dict[str, Any], base: dict[str, Any], now: float) -> None:
        check = t["base_check"]
        if check["recheck"]:
            self.base_rechecked(t, base, now)
            return
        mine, theirs = set(check["failed"]), set(base.get("failed") or [])
        where = self.base_where(check["sha"])
        if base["verdict"] == "unknown" or not theirs:
            note = (f"\n\nWhether these fail on {where} too could not be checked: {base['summary']}."
                    if base["verdict"] == "unknown" else "")
            self.base_send_back(t, check["feedback"] + note, now)
            return
        # Held when every step the head fails fails on the base too, even if the base fails more
        # (the head may fix those). No worker could fix them; once a merge fixes the base, the
        # next gate shows any failure of the head's own.
        if mine <= theirs:
            self.base_hold(t, now)
            return
        lines = [check["feedback"], "", f"{where}, the commit your branch is built on, was gated too:"]
        lines += [f"- fails there too, so not caused by this change: {s}" for s in sorted(mine & theirs)]
        lines += [f"- passes there, so this change breaks it: {s}" for s in sorted(mine - theirs)]
        self.base_send_back(t, "\n".join(lines), now)

    def base_send_back(self: Any, t: dict[str, Any], feedback: str, now: float) -> None:
        review = t["base_check"]["review"]
        t["base_check"], t["held_on"] = None, None
        self.send_back(t, review, feedback, now)

    def base_hold(self: Any, t: dict[str, Any], now: float) -> None:
        """Every failing step fails on the base too: no attempt of this task can pass the gate."""
        check = t["base_check"]
        sha, r, b = check["sha"], self.remote, self.base
        self.request_changes(t, check["review"])
        t["failed_at"] = {"head": t["head"], "what": "gate", "feedback": check["feedback"]}
        t["held_on"] = sha
        t["feedback"] = (f"{check['feedback']}\n\nThese steps fail on {r}/{b} at {sha[:12]} too: "
                         f"{'; '.join(check['failed'])}. Merge {r}/{b} into your branch "
                         f"(git fetch {r} {b} && git merge {r}/{b}), commit the merge, and fix what is still "
                         f"yours. If {r}/{b} still fails them, commit nothing and report BLOCKED.")
        if not self.base_newer_tip(t, now):
            self.base_block(t)
            self.report_red_base(sha, check["failed"])

    def base_newer_tip(self: Any, t: dict[str, Any], now: float) -> bool:
        """A merge in this run moved the base past the commit t was checked on: check the tip."""
        check, tip = t["base_check"], self.state.get("base_tip")
        if not tip or tip == check["sha"] or not self.base_behind(check["sha"], tip):
            return False
        check.update(sha=tip, recheck=True)
        self.event(t["key"], "base-recheck", detail=f"a merge in this run moved {self.base_where(tip)}")
        self.base_wait(t, now)
        return True

    def base_behind(self: Any, sha: str, tip: str) -> bool:
        try:
            return gitops.is_ancestor(self.repo, sha, tip)
        except gitops.GitError:
            return False

    def base_block(self: Any, t: dict[str, Any], steps: list[str] | None = None) -> None:
        steps = steps or t["base_check"]["failed"]
        self.block(t, f"held: {'; '.join(steps)} fail on {self.base_where(t['held_on'])} too, so no attempt "
                      "of this task can pass the gate. A merge in this run that makes them pass there "
                      "releases it, or unblock it", resume="queued", report=False)

    def report_red_base(self: Any, sha: str, steps: list[str]) -> None:
        """Once per red base and run: one event and one entry in the repository's blockers.md.
        It names every step the base fails, not only the first held task's, which may be fewer."""
        entry = self.state["bases"].get(sha)
        if entry is None or entry.get("reported"):
            return
        entry["reported"] = True
        steps = entry.get("failed") or steps
        where = self.base_where(sha)
        self.event(None, "red-base", detail=f"{where} fails {'; '.join(steps)}", sha=sha, failed=steps)
        self.append_repo_note(f"fast-run {self.run_id}: red base. {where} fails {'; '.join(steps)}, so each "
                              "task whose gate fails only on those is held until a merge makes them pass "
                              f"there, or an unblock. Held tasks and their unblock commands: "
                              f"{self.run_dir}/blockers.md\n")

    # ─── Release ─────────────────────────────────────────────────────

    def base_moved(self: Any, now: float) -> None:
        """A task merged, so the base moved: re-check every held task on the new tip, gated once."""
        if not self.settings.get("check_base"):
            return
        try:
            tip = self.base_tip()
        except gitops.GitError as exc:
            self.base_refetch_later(exc, now)
            return
        self.state["base_refetch"] = None
        self.state["base_tip"] = tip
        moved = [t for t in self.state["tasks"].values()
                 if t["phase"] == "blocked" and t.get("held_on") and t.get("base_check")]
        for t in moved:
            t["base_check"].update(sha=tip, recheck=True)
            self.event(t["key"], "base-recheck", detail=f"a merge moved {self.base_where(tip)}")
            self.base_wait(t, now)
        if moved:
            self.write_blockers()   # they wait on the new tip now; held again, block() lists them again

    def base_refetch_later(self: Any, exc: Exception, now: float) -> None:
        """No held task can be released without the new tip: fetch it again, backing off, at most
        BASE_REFETCH_TRIES times. The run does not finish while a fetch is due (Engine.finished)."""
        tries = (self.state.get("base_refetch") or {}).get("tries", 0) + 1
        held = any(t["phase"] == "blocked" and t.get("held_on") for t in self.state["tasks"].values())
        what = f"cannot fetch {self.base_where(None)} after a merge: {exc}"
        if not held or tries > BASE_REFETCH_TRIES:
            self.state["base_refetch"] = None
            self.event(None, "base-unknown", detail=what + (f"; gave up after {BASE_REFETCH_TRIES} more tries, so "
                                                            "the held tasks wait for the next merge or an unblock"
                                                            if held else ""))
            return
        delay = self.backoff_after(tries)
        self.state["base_refetch"] = {"tries": tries, "at": now + delay}
        self.event(None, "base-unknown", detail=f"{what}; fetching again in {delay:g} s "
                                                f"({tries} of {BASE_REFETCH_TRIES})")

    def base_refetch_due(self: Any, now: float) -> None:
        """Each tick: fetch the base again once a failed fetch's wait is over."""
        due = self.state.get("base_refetch")
        if due and now >= due["at"]:
            self.base_moved(now)

    def hand_on_base_job(self: Any, t: dict[str, Any]) -> None:
        """An unblock releases t, held and re-checking, while it carries the gate of the base it
        waits on. Another task waiting on that base takes the job over; with none, the gate is
        stopped (nothing is kept, as after a shed) and the unblock waits only for the stop."""
        job = t["job"]
        t["unblocking"] = True   # start_base_gates gives t no new base gate before the unblock applies
        if job.get("term_at") is not None:
            return   # stopping already (a stop, a shed, a timeout): the unblock applies once it has
        heir = next((o for o in self.state["tasks"].values()
                     if o is not t and o["phase"] == "base_wait" and not o.get("job") and not o.get("unblocking")
                     and (o.get("base_check") or {}).get("sha") == job["sha"]), None)
        if heir is not None:
            heir["job"], t["job"] = job, None
            self.event(heir["key"], "base-gate-handed-on",
                       detail=f"{t['key']} was unblocked; the gate of {self.base_where(job['sha'])} goes on "
                              f"for {heir['key']}")
            return
        procs.request_stop(job, "stop: the task waiting on it was unblocked")

    def base_rechecked(self: Any, t: dict[str, Any], base: dict[str, Any], now: float) -> None:
        check = t["base_check"]
        still = set(check["failed"]) & set(base.get("failed") or [])
        if base["verdict"] == "unknown" or still:
            if self.base_newer_tip(t, now):   # another merge landed while this tip was gated
                return
            if still:
                # Held on the newest base it fails on, which the reason and blockers.md name. A base
                # whose predecessor was reported shares that report: one per red base, not one per
                # merge it outlives.
                if (self.state["bases"].get(t["held_on"]) or {}).get("reported"):
                    self.state["bases"][check["sha"]]["reported"] = True
                t["held_on"] = check["sha"]
            # A hold that went straight to a re-check has not been reported yet.
            self.report_red_base(t["held_on"], sorted(still) or check["failed"])
            self.base_block(t, sorted(still))
            return
        r, b = self.remote, self.base
        t["feedback"] = (f"{check['feedback']}\n\n{r}/{b} at {check['sha'][:12]} no longer fails "
                         f"{'; '.join(check['failed'])}, which failed there before: merge it into your branch "
                         f"(git fetch {r} {b} && git merge {r}/{b}), commit the merge, and fix what still fails.")
        t["held_on"], t["base_check"] = None, None
        self.setphase(t, "queued", not_before=0.0, reason=None, resume_phase=None)
        self.event(t["key"], "base-released", detail=f"{self.base_where(check['sha'])} no longer fails its steps")

    # ─── Reports ─────────────────────────────────────────────────────

    def held_lines(self: Any, held: list[dict[str, Any]]) -> list[str]:
        """blockers.md: one entry per red base, naming its failing steps and each task held on it."""
        lines: list[str] = []
        for sha in dict.fromkeys(t["held_on"] for t in held):
            group = [t for t in held if t["held_on"] == sha]
            steps = ((self.state["bases"].get(sha) or {}).get("failed")
                     or (group[0].get("base_check") or {}).get("failed") or [])
            lines.append(f"- Red base {self.base_where(sha)}: {'; '.join(steps)} fail there. Held until a merge in "
                         "this run makes them pass there; or fix the base, then unblock each task:")
            lines += [f"  - {t['key']}: `{self.unblock_command(t['key'])}`" for t in group]
        return lines


if __name__ == "__main__" and "--self-test" in sys.argv[1:]:
    import fast_run_selftest  # noqa: E402
    sys.exit(fast_run_selftest.main(sys.argv[1:]))
