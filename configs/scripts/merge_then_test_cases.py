#!/usr/bin/env python3
"""merge_then_test_cases.py — the cases land-pr.py and mainline-ci.py prove themselves on.

Imported by both scripts' self-tests and by orchestrator/tests/test_land_pr.py and
test_mainline_ci.py, so the suite and the mutation harness run one table. It holds
no guard: every guard stays in the two scripts, where test_self_tests_can_fire.py
(via can_fire/merge_then_test.py) removes it and the mutated script's own self-test
must go red.

Every case builds a throwaway world: a bare origin, clones of it, a fake `gh` on
PATH that answers from a JSON file and records what it was asked, and a gate
command that reads the checked-out tree. Each case runs the script under test as
a subprocess, through its own CLI, and asserts on its exit code and on what it
left behind (the merge call, the records).

Stdlib only.
"""

from __future__ import annotations

import datetime as dt
import fcntl
import json
import os
import shlex
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path
from typing import Any, Callable, Mapping

Case = Callable[[Path, Path], None]

FAKE_GH = r'''#!/usr/bin/env python3
import json, os, sys
from urllib.parse import parse_qs, urlsplit
path = os.environ["FAKE_GH_STATE"]
with open(path) as fh:
    st = json.load(fh)
args = sys.argv[1:]
st.setdefault("calls", []).append(args)
def save():
    with open(path, "w") as fh:
        json.dump(st, fh)
def fields():
    return args[args.index("--json") + 1].split(",") if "--json" in args else []
if args[:2] == ["pr", "view"]:
    if st.get("unknown_for") and "mergeStateStatus" in fields():
        st["unknown_for"] -= 1; save(); print(json.dumps({"mergeStateStatus": "UNKNOWN"})); sys.exit(0)
    save(); print(json.dumps({k: st["pr"].get(k) for k in fields()})); sys.exit(0)
if args[:2] == ["repo", "view"]:
    save(); print(json.dumps({k: st["repo"].get(k) for k in fields()})); sys.exit(0)
if args[:2] == ["pr", "merge"]:
    if st.get("merge_refused"):
        save(); print("base branch policy prohibits the merge", file=sys.stderr); sys.exit(1)
    if "--match-head-commit" in args and args[args.index("--match-head-commit") + 1] != st["pr"]["headRefOid"]:
        save(); print("head branch was modified", file=sys.stderr); sys.exit(1)
    st["merged_with"] = args
    if not st.get("merge_unconfirmed"):
        st["pr"]["state"] = "MERGED"; st["pr"]["mergedAt"] = "2026-01-01T00:00:00Z"
    save(); sys.exit(0)
asked = next((a for a in args if a.startswith("repos/")), "")
if args[:1] == ["api"] and "-f" not in args:
    if st.get("api_refused") and st["api_refused"][0] in asked:
        save(); print(st["api_refused"][1], file=sys.stderr); sys.exit(1)
    if "/rules/branches/" in asked:
        out = st.get("rules", [])
    elif "/branches/" in asked:
        out = {"protection": st.get("protection", {"enabled": False, "required_status_checks": {"contexts": [], "checks": []}})}
    elif "/check-runs?" in asked:
        name = parse_qs(urlsplit(asked).query)["check_name"][0]
        out = {"check_runs": [r for r in st.get("check_runs", []) if r["name"] == name and r["head"] in asked]}
    elif "/status" in asked:
        out = {"statuses": st.get("commit_statuses", [])}
    else:
        save(); print("fake gh: unsupported " + asked, file=sys.stderr); sys.exit(2)
    save(); print(json.dumps(out)); sys.exit(0)
if args[:1] == ["api"]:
    if st.get("status_refused"):
        save(); print("HTTP 403: Resource not accessible by integration", file=sys.stderr); sys.exit(1)
    fields = dict(args[i + 1].split("=", 1) for i, a in enumerate(args) if a == "-f")
    st.setdefault("statuses", []).append({"path": next(a for a in args if a.startswith("repos/")), **fields})
    save(); print("{}"); sys.exit(0)
save(); print("fake gh: unsupported " + " ".join(args), file=sys.stderr); sys.exit(2)
'''


def expect(cond: object, message: str) -> None:
    if not cond:
        raise AssertionError(message)


# ─── The world: a bare origin, clones, a fake gh ──────────────────────────────

class World:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.origin = root / "origin.git"
        self.work = root / "work"
        self.bin = root / "bin"
        self.gh_state = root / "gh.json"
        self.bin.mkdir(parents=True)
        (self.bin / "gh").write_text(FAKE_GH)
        (self.bin / "gh").chmod(0o755)
        self.env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
                    "PATH": f"{self.bin}{os.pathsep}{os.environ.get('PATH', '')}",
                    "FAKE_GH_STATE": str(self.gh_state)}
        self.git(root, "init", "-q", "--bare", "-b", "main", str(self.origin))
        self.git(root, "clone", "-q", str(self.origin), str(self.work))
        self.git(self.work, "symbolic-ref", "HEAD", "refs/heads/main")
        self.base = self.commit({"shared.txt": "line\n", "README": "base\n"}, "chore: base")
        self.git(self.work, "push", "-q", "origin", "main")

    def git(self, cwd: Path, *args: str) -> str:
        out = subprocess.run(["git", *args], cwd=str(cwd), env=self.env, capture_output=True, text=True, timeout=120)
        expect(out.returncode == 0, f"fixture git {' '.join(args)} failed: {out.stderr}")
        return out.stdout.strip()

    def commit(self, files: Mapping[str, str | None], message: str) -> str:
        for name, content in files.items():
            path = self.work / name
            if content is None:
                path.unlink()
            else:
                path.write_text(content)
        self.git(self.work, "add", "-A")
        self.git(self.work, "commit", "-q", "--allow-empty", "-m", message)
        return self.git(self.work, "rev-parse", "HEAD")

    def clone(self, name: str) -> Path:
        path = self.root / name
        self.git(self.root, "clone", "-q", str(self.origin), str(path))
        return path

    def merge_pr(self, number: int, files: Mapping[str, str | None]) -> str:
        """A topic branch with one commit, merged into main with --no-ff and pushed: one first-parent merge."""
        branch = f"topic-{number}"
        self.git(self.work, "checkout", "-q", "-b", branch, "main")
        self.commit(files, f"feat: change {number}")
        self.git(self.work, "checkout", "-q", "main")
        self.git(self.work, "merge", "-q", "--no-ff", "-m", f"Merge pull request #{number} from {branch}", branch)
        self.git(self.work, "push", "-q", "origin", "main")
        return self.git(self.work, "rev-parse", "HEAD")

    def run(self, script: Path, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, str(script), *args], env=self.env, capture_output=True,
                              text=True, timeout=300, stdin=subprocess.DEVNULL)

    def gh(self) -> dict[str, Any]:
        data: dict[str, Any] = json.loads(self.gh_state.read_text())
        return data


def run_all(cases: list[tuple[str, Case]], script: Path) -> int:
    failed = 0
    for name, case in cases:
        with tempfile.TemporaryDirectory(prefix="merge-then-test-") as tmp:
            try:
                case(Path(tmp), script)
                print(f"  PASS {name}")
            except Exception as exc:  # noqa: BLE001 - every failure is reported, then counted
                failed += 1
                print(f"  FAIL {name}: {exc}")
                if not isinstance(exc, AssertionError):
                    traceback.print_exc()
    print(f"{script.name} self-test: {len(cases) - failed}/{len(cases)} passed")
    return 1 if failed else 0


# ─── land-pr.py ──────────────────────────────────────────────────────────────

def _pr_world(tmp: Path, *, conflict: bool = False, pr: dict[str, Any] | None = None,
              repo: dict[str, Any] | None = None, check: str | None = None,
              **gh: Any) -> tuple[World, Path, str]:
    """A PR gated on its head, then main moves (a conflicting edit when asked) and the lander's clone is stale.

    `check` is a `.claude/merge-check.sh` committed on main before the PR branches, so both sides carry it."""
    w = World(tmp)
    if check is not None:
        (w.work / ".claude").mkdir()
        w.commit({".claude/merge-check.sh": check}, "chore: merge check")
        w.git(w.work, "push", "-q", "origin", "main")
    lander = w.clone("lander")
    w.git(w.work, "checkout", "-q", "-b", "feat")
    head = w.commit({"shared.txt" if conflict else "feature.txt": "feature\n"}, "feat: the PR")
    w.git(w.work, "push", "-q", "origin", "feat")
    w.git(w.work, "checkout", "-q", "main")
    w.commit({"shared.txt" if conflict else "other.txt": "main moved\n"}, "fix: main moved on")
    w.git(w.work, "push", "-q", "origin", "main")
    _pr_state(w, head, pr=pr, repo=repo, **gh)
    return w, lander, head


def _pr_state(w: World, head: str, *, pr: dict[str, Any] | None = None, repo: dict[str, Any] | None = None,
              **gh: Any) -> None:
    """What the fake gh answers: PR #7, open, into main, at `head`."""
    state = {"pr": {"number": 7, "state": "OPEN", "isDraft": False, "baseRefName": "main", "headRefName": "feat",
                    "headRefOid": head, "mergedAt": None, "url": "https://example.invalid/pull/7",
                    "mergeStateStatus": "CLEAN", **(pr or {})},
             "repo": {"defaultBranchRef": {"name": "main"}, "mergeCommitAllowed": True,
                      "squashMergeAllowed": True, "rebaseMergeAllowed": False, **(repo or {})}, **gh}
    w.gh_state.write_text(json.dumps(state))


def _land(w: World, script: Path, lander: Path, record: dict[str, Any], *extra: str) -> subprocess.CompletedProcess[str]:
    path = w.root / "gate.json"
    path.write_text(json.dumps(record))
    return w.run(script, "7", "--repo", str(lander), "--record", str(path), "--confirm-wait", "0", "--state-wait", "0", *extra)


def _green(head: str) -> dict[str, Any]:
    return {"head": head, "exit": 0, "summary": "all passed", "ended": "2026-01-01T00:00:00Z"}


def _refused(out: subprocess.CompletedProcess[str], code: int, w: World, what: str) -> None:
    expect(out.returncode == code, f"{what}: expected exit {code}, got {out.returncode}: {out.stderr.strip()[-300:]}")
    expect("merged_with" not in w.gh(), f"{what}: gh pr merge ran anyway")


def land_merges_after_main_moved(tmp: Path, script: Path) -> None:
    w, lander, head = _pr_world(tmp)
    out = _land(w, script, lander, _green(head))
    expect(out.returncode == 0, f"a green head that merges cleanly into a moved main must land: {out.stderr}")
    call = w.gh().get("merged_with") or []
    expect(call[:3] == ["pr", "merge", "7"] and "--merge" in call, f"merge commits are preferred: {call}")
    expect(call[-2:] == ["--match-head-commit", head], f"the merge is locked to the gated head: {call}")
    expect("merged (merge)" in out.stdout, f"the confirmation is reported: {out.stdout}")


def land_accepts_ci_local_json(tmp: Path, script: Path) -> None:
    w, lander, head = _pr_world(tmp)
    out = _land(w, script, lander, {"verdict": "pass", "head": head, "dirty": False, "exit": 0, "unproven": []})
    expect(out.returncode == 0, f"ci-local's own JSON is a record: {out.stderr}")


def land_partial_needs_the_flag(tmp: Path, script: Path) -> None:
    w, lander, head = _pr_world(tmp)
    rec = {"verdict": "partial", "head": head, "dirty": False, "exit": 2,  # ci-local exits 2 on PARTIAL
           "unproven": [{"job": "Lint", "step": "secret step"}]}
    _refused(_land(w, script, lander, rec), 16, w, "a PARTIAL verdict without --allow-partial")
    out = _land(w, script, lander, rec, "--allow-partial")
    expect(out.returncode == 0, f"--allow-partial accepts it: {out.stderr}")


def land_refuses_a_narrowed_record(tmp: Path, script: Path) -> None:
    w, lander, head = _pr_world(tmp)
    # What `ci-local.py --job Lint --json` writes: a pass, and the jobs it left out.
    rec = {"verdict": "pass", "head": head, "dirty": False, "exit": 0, "unproven": [],
           "left_out": ["Shell Tests", "Install Test"]}
    out = _land(w, script, lander, rec)
    _refused(out, 16, w, "a record whose --job run left jobs out")
    expect("left out 2" in out.stderr and "Shell Tests" in out.stderr, f"the refusal names them: {out.stderr}")
    _refused(_land(w, script, lander, {**rec, "left_out": "Shell Tests"}), 16, w, "a left_out that is not a list")
    out = _land(w, script, lander, rec, "--allow-narrowed")
    _refused(out, 16, w, "--allow-narrowed while main has no green record")
    expect("mainline-ci.py status" in out.stderr, f"the refusal names the backstop it read: {out.stderr}")
    tick = w.run(script.with_name("mainline-ci.py"), "tick", "--repo", str(lander), "--branch", "main",
                 "--gate", "echo all passed")
    expect(tick.returncode == 0, f"fixture: a green tick of main: {tick.stdout}{tick.stderr}")
    out = _land(w, script, lander, rec, "--allow-narrowed")
    expect(out.returncode == 0, f"--allow-narrowed lands while main is fresh green: {out.stderr}")
    expect("narrowed (2 job(s) left out" in out.stdout, f"the narrowing is reported: {out.stdout}")


def land_refuses_flaky_and_dirty(tmp: Path, script: Path) -> None:
    w, lander, head = _pr_world(tmp)
    _refused(_land(w, script, lander, {"verdict": "flaky", "head": head, "dirty": False, "exit": 2}), 16, w,
             "a FLAKY verdict")
    _refused(_land(w, script, lander, {**_green(head), "dirty": True}), 16, w, "a record from a dirty tree")
    # ci-local calls a run with an unproven lane PARTIAL even when a step also needed a second try, and
    # lists that step beside it. --allow-partial is about the lanes, never about the flake.
    flake = {"job": "Unit", "workflow": "ci.yml", "step": "test the bot", "first_exit": 1}
    rec = {"verdict": "partial", "head": head, "dirty": False, "exit": 2,
           "unproven": [{"job": "Lint", "step": "secret step"}], "flaky": [flake]}
    for what, record, args in (("PARTIAL", rec, ()), ("PARTIAL with --allow-partial", rec, ("--allow-partial",)),
                               ("FLAKY", {**rec, "verdict": "flaky", "unproven": []}, ("--allow-partial",)),
                               ("pass", {**rec, "verdict": "pass", "unproven": []}, ())):
        out = _land(w, script, lander, record, *args)
        _refused(out, 16, w, f"{what} with a flaky step")
        expect("Unit > test the bot (ci.yml)" in out.stderr, f"{what}: the refusal names the step: {out.stderr}")
    out = _land(w, script, lander, {**rec, "flaky": "test the bot"}, "--allow-partial")
    _refused(out, 16, w, "a flaky entry of another shape")
    expect("test the bot" in out.stderr, f"it is named as it stands: {out.stderr}")
    out = _land(w, script, lander, {**rec, "flaky": []}, "--allow-partial")
    expect(out.returncode == 0, f"unproven lanes alone still land with --allow-partial: {out.stderr}")


def land_refuses_red(tmp: Path, script: Path) -> None:
    w, lander, head = _pr_world(tmp)
    _refused(_land(w, script, lander, {**_green(head), "exit": 1, "summary": "2 failed"}), 14, w, "a red record")
    _refused(_land(w, script, lander, {"verdict": "fail", "head": head, "dirty": False}), 14, w, "a ci-local fail")


def land_refuses_another_head(tmp: Path, script: Path) -> None:
    w, lander, _head = _pr_world(tmp)
    _refused(_land(w, script, lander, _green(w.base)), 15, w, "a record for another head")


def land_refuses_a_conflict(tmp: Path, script: Path) -> None:
    w, lander, head = _pr_world(tmp, conflict=True)
    out = _land(w, script, lander, _green(head))
    _refused(out, 17, w, "a head that conflicts with the current main")
    expect("shared.txt" in out.stderr, f"the conflicting path is named: {out.stderr}")


def land_refuses_draft_and_closed(tmp: Path, script: Path) -> None:
    w, lander, head = _pr_world(tmp, pr={"isDraft": True})
    _refused(_land(w, script, lander, _green(head)), 11, w, "a draft PR")
    w2, lander2, head2 = _pr_world(tmp / "closed", pr={"state": "CLOSED"})
    _refused(_land(w2, script, lander2, _green(head2)), 10, w2, "a closed PR")


def land_refuses_wrong_base(tmp: Path, script: Path) -> None:
    w, lander, head = _pr_world(tmp, pr={"baseRefName": "release"})
    _refused(_land(w, script, lander, _green(head)), 12, w, "a PR into another branch")


def land_refuses_missing_record_and_method(tmp: Path, script: Path) -> None:
    w, lander, head = _pr_world(tmp)
    out = w.run(script, "7", "--repo", str(lander), "--confirm-wait", "0")
    _refused(out, 13, w, "no gate record at the default path")
    _refused(_land(w, script, lander, _green(head), "--method", "rebase"), 21, w, "a disabled merge method")


def land_needs_the_forge_to_confirm(tmp: Path, script: Path) -> None:
    w, lander, head = _pr_world(tmp, merge_unconfirmed=True)
    out = _land(w, script, lander, _green(head))
    expect(out.returncode == 19, f"a merge the forge never reports is not merged: {out.returncode} {out.stderr}")
    w2, lander2, head2 = _pr_world(tmp / "refused", merge_refused=True)
    out = _land(w2, script, lander2, _green(head2))
    expect(out.returncode == 18 and "up-to-date" in out.stderr, f"a forge refusal is exit 18: {out.stderr}")


def _rule(*checks: tuple[str, int | None]) -> dict[str, Any]:
    return {"type": "required_status_checks", "parameters": {"required_status_checks": [
        {"context": c, **({"integration_id": app} if app else {})} for c, app in checks]}}


def _ran(head: str, name: str, conclusion: str | None, *, run: int = 1, app: int = 15368) -> dict[str, Any]:
    return {"id": run, "name": name, "head": head, "app": {"id": app}, "conclusion": conclusion,
            "status": "completed" if conclusion else "in_progress"}


def land_needs_the_required_checks(tmp: Path, script: Path) -> None:
    """The forge lets an administrator past a required check without a word, so land-pr asks for it itself."""
    def world(name: str, runs: Callable[[str], list[dict[str, Any]]], **gh: Any) -> tuple[World, Path, str]:
        w, lander, head = _pr_world(tmp / name, **{"rules": [{"type": "deletion"}, _rule(("unit tests", 15368))], **gh})
        state = w.gh()
        state["check_runs"] = runs(head)
        w.gh_state.write_text(json.dumps(state))
        return w, lander, head

    red: dict[str, tuple[str, Callable[[str], list[dict[str, Any]]]]] = {
        "missing": ("no run", lambda h: []),
        "running": ("still running", lambda h: [_ran(h, "unit tests", None)]),
        "failed": ("failure", lambda h: [_ran(h, "unit tests", "failure")]),
        "cancelled": ("cancelled", lambda h: [_ran(h, "unit tests", "cancelled")]),
        "red-again": ("failure", lambda h: [_ran(h, "unit tests", "failure", run=9), _ran(h, "unit tests", "success", run=8)]),
        "other-app": ("no run", lambda h: [_ran(h, "unit tests", "success", app=1)]),
        "other-name": ("no run", lambda h: [_ran(h, "unit tests (slow)", "success")]),
        "other-head": ("no run", lambda h: [_ran("0" * 40, "unit tests", "success")]),
    }
    for name, (word, runs) in red.items():
        w, lander, head = world(name, runs)
        for extra in ((), ("--dry-run",)):
            out = _land(w, script, lander, _green(head), *extra)
            _refused(out, 18, w, f"a required check that is {name} {extra}")
            expect("unit tests" in out.stderr and word in out.stderr, f"the check and its state are named: {out.stderr}")
    green: dict[str, Callable[[str], list[dict[str, Any]]]] = {
        "passed": lambda h: [_ran(h, "unit tests", "success")],
        "skipped": lambda h: [_ran(h, "unit tests", "skipped")],
        "green-again": lambda h: [_ran(h, "unit tests", "success", run=9), _ran(h, "unit tests", "failure", run=8)],
    }
    for name, runs in green.items():
        w, lander, head = world(name, runs)
        out = _land(w, script, lander, _green(head))
        expect(out.returncode == 0 and "required checks passed (unit tests)" in out.stdout,
               f"a required check that {name} lands and is named: {out.stdout} {out.stderr}")
    w, lander, head = world("not-required", lambda h: [_ran(h, "unit tests", "success"), _ran(h, "lint", "failure")])
    out = _land(w, script, lander, _green(head))
    expect(out.returncode == 0, f"a red check nobody requires does not stop the landing: {out.stderr}")


def land_reads_every_place_a_check_is_required(tmp: Path, script: Path) -> None:
    """Classic branch protection and commit statuses, and a forge that does not answer."""
    classic = {"enabled": True, "required_status_checks": {"contexts": ["build"], "checks": [{"context": "build", "app_id": None}]}}
    w, lander, head = _pr_world(tmp / "classic", protection=classic)
    out = _land(w, script, lander, _green(head))
    _refused(out, 18, w, "a check required by classic branch protection")
    expect("build" in out.stderr, f"it is named: {out.stderr}")
    w, lander, head = _pr_world(tmp / "status", protection=classic, commit_statuses=[{"context": "build", "state": "pending"}])
    _refused(_land(w, script, lander, _green(head)), 18, w, "a pending commit status")
    w, lander, head = _pr_world(tmp / "status-ok", protection=classic, commit_statuses=[{"context": "build", "state": "success"}])
    out = _land(w, script, lander, _green(head))
    expect(out.returncode == 0, f"a commit status can be the required check: {out.stderr}")
    w, lander, head = _pr_world(tmp / "both", protection=classic, commit_statuses=[{"context": "build", "state": "failure"}])
    state = w.gh()
    state["check_runs"] = [_ran(head, "build", "success")]
    w.gh_state.write_text(json.dumps(state))
    _refused(_land(w, script, lander, _green(head)), 18, w, "a green run beside a red status of the same name")
    # Without a plan that has rules GitHub answers 403 for them: then there are none. Any other failure is not "none".
    w, lander, head = _pr_world(tmp / "no-plan", api_refused=["/rules/branches/", "gh: Upgrade to GitHub Pro or make this "
                                                              "repository public to enable this feature. (HTTP 403)"])
    out = _land(w, script, lander, _green(head))
    expect(out.returncode == 0 and "no required checks" in out.stdout, f"no plan for rules, no rules: {out.stdout} {out.stderr}")
    for part in ("/rules/branches/", "/branches/main"):
        w, lander, head = _pr_world(tmp / f"down{len(part)}", api_refused=[part, "gh: Bad gateway (HTTP 502)"])
        _refused(_land(w, script, lander, _green(head)), 20, w, f"a forge that does not answer {part}")


def land_waits_while_the_merge_state_is_unknown(tmp: Path, script: Path) -> None:
    """gh stops an administrator only when the state reads BLOCKED; at UNKNOWN it sends the merge."""
    w, lander, head = _pr_world(tmp / "never", pr={"mergeStateStatus": "UNKNOWN"})
    out = _land(w, script, lander, _green(head))
    _refused(out, 18, w, "a merge state that stays unknown")
    expect("UNKNOWN" in out.stderr, f"the state is named: {out.stderr}")
    w, lander, head = _pr_world(tmp / "later", unknown_for=2)
    out = _land(w, script, lander, _green(head), "--state-wait", "20")
    expect(out.returncode == 0, f"it asks again until the forge knows: {out.stderr}")
    for state in ("BLOCKED", "BEHIND", "A_NEW_WORD", None):
        w, lander, head = _pr_world(tmp / f"state-{state}", pr={"mergeStateStatus": state})
        _refused(_land(w, script, lander, _green(head)), 18, w, f"the merge state {state}")
    w, lander, head = _pr_world(tmp / "unstable", pr={"mergeStateStatus": "UNSTABLE"})
    out = _land(w, script, lander, _green(head))
    expect(out.returncode == 0, f"a red check nobody requires leaves the state UNSTABLE: {out.stderr}")


# The check sees the MERGE RESULT: the PR's feature.txt and main's other.txt both,
# which neither side has alone. It leaves a marker so a case can tell it ran.
_SEES_BOTH = ('test -f feature.txt && test -f other.txt || { echo "not the merge result"; exit 3; }\n'
              'echo ran > "$MARK"; test "$LAND_PR_HEAD" = "$(git rev-parse HEAD^2)" || exit 4\n')


def _worktrees(lander: Path, w: World) -> int:
    return len([ln for ln in w.git(lander, "worktree", "list", "--porcelain").splitlines() if ln.startswith("worktree ")])


def land_runs_the_merge_check_on_the_merge_result(tmp: Path, script: Path) -> None:
    w, lander, head = _pr_world(tmp, check=_SEES_BOTH)
    w.env["MARK"] = str(w.root / "mark")
    out = _land(w, script, lander, _green(head))
    expect(out.returncode == 0, f"a merge result that passes its check must land: {out.stderr}")
    expect((w.root / "mark").exists(), "the merge check never ran")
    expect("merge-check.sh passed on the merge result" in out.stdout, f"the check is reported: {out.stdout}")
    expect(_worktrees(lander, w) == 1, "the throwaway worktree of the merge result was left behind")
    plain_w, plain_lander, plain_head = _pr_world(tmp / "plain")
    out = _land(plain_w, script, plain_lander, _green(plain_head))
    expect(out.returncode == 0 and "no .claude/merge-check.sh" in out.stdout,
           f"a repository without a check lands and says so: {out.stdout} {out.stderr}")


def land_refuses_a_red_merge_result(tmp: Path, script: Path) -> None:
    # Each side alone passes; together they break a whole-tree property, as two
    # PRs that each stay under a line cap do once both have merged.
    together = 'if test -f feature.txt && test -f other.txt; then echo "over the cap together"; exit 1; fi\n'
    w, lander, head = _pr_world(tmp, check=together)
    out = _land(w, script, lander, _green(head))
    _refused(out, 22, w, "a merge result that fails its check")
    expect("over the cap together" in out.stderr, f"the check's own output is shown: {out.stderr}")
    expect(_worktrees(lander, w) == 1, "a failing check left its worktree behind")
    w2, lander2, head2 = _pr_world(tmp / "dry", check=together)
    _refused(_land(w2, script, lander2, _green(head2), "--dry-run"), 22, w2, "a dry run of a red merge result")
    w3, lander3, head3 = _pr_world(tmp / "slow", check="sleep 30\n")
    out = _land(w3, script, lander3, _green(head3), "--merge-check-timeout", "1")
    _refused(out, 22, w3, "a merge check that hangs")
    expect("timed out" in out.stderr, f"a hung check is named as one: {out.stderr}")


# A stacked parent landed by squash while the child still holds the parent's commits.
# The parent adds a paragraph under section A; by the time it is squash-merged, the
# paragraph sits under section B. The child carries the section-A version, so the
# merge keeps both copies: the docs/kimi.md paragraph #298 left twice (2026-11-26).
_PARA = "uninstall: remove the hooks first\n"


def _doc(under_a: str = "", under_b: str = "") -> str:
    return f"# A\na1\na2\na3\n{under_a}\n# B\nb1\nb2\nb3\n{under_b}"


def _stack_world(tmp: Path, *, rebased: bool) -> tuple[World, Path, str]:
    """`rebased`: the child is built on the parent's commit, which main squashes unchanged and later edits.
    Otherwise the child merges the parent, which changes again before its squash lands."""
    w = World(tmp)
    w.commit({"docs.md": _doc()}, "docs: base")
    w.git(w.work, "push", "-q", "origin", "main")
    lander = w.clone("lander")
    w.git(w.work, "checkout", "-q", "-b", "parent")
    w.commit({"docs.md": _doc(under_a=_PARA)}, "docs: the parent's paragraph")
    w.git(w.work, "checkout", "-q", "-b", "child", "parent" if rebased else "main")
    head = w.commit({"feature.txt": "feature\n"}, "feat: the child")
    if not rebased:
        w.git(w.work, "merge", "-q", "--no-ff", "-m", "Merge branch 'parent' into child", "parent")
        head = w.git(w.work, "rev-parse", "HEAD")
        w.git(w.work, "checkout", "-q", "parent")
        w.commit({"docs.md": _doc(under_b=_PARA)}, "docs: review moved the paragraph")
    w.git(w.work, "push", "-q", "origin", "parent", "child")
    w.git(w.work, "checkout", "-q", "main")
    w.git(w.work, "merge", "-q", "--squash", "parent")
    w.git(w.work, "commit", "-q", "-m", "docs: the parent (#6)")
    if rebased:
        w.commit({"docs.md": _doc(under_b=_PARA)}, "docs: main moved the paragraph")
    w.git(w.work, "push", "-q", "origin", "main")
    merged = w.git(w.work, "merge-tree", "--write-tree", "main", head).splitlines()[0]
    expect(w.git(w.work, "show", f"{merged}:docs.md").count(_PARA.strip()) == 2,
           "fixture: the merge result should hold the paragraph twice")
    _pr_state(w, head)
    return w, lander, head


def land_names_paths_no_own_commit_touches(tmp: Path, script: Path) -> None:
    for rebased in (False, True):
        shape = "rebased onto" if rebased else "merging"
        w, lander, head = _stack_world(tmp / ("rebased" if rebased else "merged"), rebased=rebased)
        out = _land(w, script, lander, _green(head))
        expect(out.returncode == 0 and "merged_with" in w.gh(),
               f"a child {shape} a squashed parent is warned about, not refused: {out.returncode} {out.stderr}")
        warned = [ln for ln in out.stderr.splitlines() if "warning:" in ln]
        expect(warned and "docs.md" in warned[0],
               f"a child {shape} a squashed parent names docs.md, which none of its own commits touch: {out.stderr}")
        expect("feature.txt" not in warned[0], f"the child's own feature.txt is not named: {warned[0]}")
        expect("see the warning above" in out.stdout, f"the result points at the warning: {out.stdout}")


def land_warns_nothing_for_a_normal_branch(tmp: Path, script: Path) -> None:
    w, lander, head = _pr_world(tmp)
    out = _land(w, script, lander, _green(head), "--dry-run")
    expect(out.returncode == 0 and "warning" not in out.stderr, f"a plain branch is not warned about: {out.stderr}")
    # A branch that merged main in after main moved: what the merge brought in is on main already.
    w2, lander2, _ = _pr_world(tmp / "updated")
    w2.git(w2.work, "checkout", "-q", "feat")
    w2.git(w2.work, "merge", "-q", "--no-ff", "-m", "Merge main into feat", "main")
    head2 = w2.commit({"feature.txt": "feature, again\n"}, "feat: after the update")
    w2.git(w2.work, "push", "-q", "origin", "feat")
    _pr_state(w2, head2)
    out = _land(w2, script, lander2, _green(head2), "--dry-run")
    expect(out.returncode == 0 and "warning" not in out.stderr,
           f"a branch that merged main in is not warned about: {out.stderr}")


LAND_CASES: list[tuple[str, Case]] = [
    ("merges after main moved, locked to the head", land_merges_after_main_moved),
    ("accepts ci-local --json as the record", land_accepts_ci_local_json),
    ("PARTIAL needs --allow-partial", land_partial_needs_the_flag),
    ("refuses FLAKY, also beside PARTIAL, and a dirty tree", land_refuses_flaky_and_dirty),
    ("refuses a --job record unless main is fresh green", land_refuses_a_narrowed_record),
    ("refuses a red record", land_refuses_red),
    ("refuses a record for another head", land_refuses_another_head),
    ("refuses a conflict with the current main", land_refuses_a_conflict),
    ("refuses a draft and a closed PR", land_refuses_draft_and_closed),
    ("refuses a PR into another base", land_refuses_wrong_base),
    ("refuses no record and a disabled method", land_refuses_missing_record_and_method),
    ("needs mergedAt; reports a forge refusal", land_needs_the_forge_to_confirm),
    ("needs every required check green on the head", land_needs_the_required_checks),
    ("reads rules, classic protection and statuses", land_reads_every_place_a_check_is_required),
    ("waits while the merge state is UNKNOWN", land_waits_while_the_merge_state_is_unknown),
    ("runs .claude/merge-check.sh on the merge result", land_runs_the_merge_check_on_the_merge_result),
    ("refuses a merge result its check fails", land_refuses_a_red_merge_result),
    ("warns of paths no commit of the branch's own touches", land_names_paths_no_own_commit_touches),
    ("warns of nothing on a normal branch", land_warns_nothing_for_a_normal_branch),
]


# ─── mainline-ci.py ──────────────────────────────────────────────────────────

def _gate(tmp: Path, flag: Path | None = None, down: Path | None = None) -> str:
    """Counts runs; fails on a BROKEN file in the tree, on a stray file a previous run left, or once on a flag.

    With `down`, also fails while the number in that file, outside the tree, is above 0, and counts it
    down: an outage that lasts that many runs, whatever commit they test.
    """
    count = shlex.quote(str(tmp / "runs"))
    once = f"if [ -f {shlex.quote(str(flag))} ]; then rm {shlex.quote(str(flag))}; echo once; exit 1; fi; " if flag else ""
    d = shlex.quote(str(down)) if down else ""
    outage = (f'if [ -s {d} ] && [ "$(cat {d})" -gt 0 ]; then echo $(( $(cat {d}) - 1 )) > {d}; '
              "echo 'setup failed: download'; exit 1; fi; ") if down else ""
    return (f"echo run >> {count}; test ! -e stray.txt || {{ echo stray; exit 1; }}; touch stray.txt; {once}{outage}"
            "if [ -f BROKEN ]; then echo '1 failed'; exit 1; fi; echo 'all passed'")


def _runs(tmp: Path) -> int:
    path = tmp / "runs"
    return len(path.read_text().splitlines()) if path.exists() else 0


def _tick(w: World, script: Path, runner: Path, gate: str, *extra: str) -> subprocess.CompletedProcess[str]:
    return w.run(script, "tick", "--repo", str(runner), "--branch", "main", "--state-dir", str(w.root / "state"),
                 "--gate", gate, *extra)


def _history(w: World) -> list[dict[str, Any]]:
    path = w.root / "state" / "history.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def _red(w: World, sha: str) -> dict[str, Any]:
    path = w.root / "state" / "red" / f"{sha[:8]}.json"
    expect(path.exists(), f"no red record at {path}")
    data: dict[str, Any] = json.loads(path.read_text())
    return data


def mainline_green_then_skip(tmp: Path, script: Path) -> None:
    w = World(tmp)
    runner = w.clone("runner")
    out = w.run(script, "tick", "--repo", str(runner), "--branch", "main", "--gate", _gate(tmp))
    expect(out.returncode == 0, f"a green main exits 0: {out.stdout}{out.stderr}")
    state = runner / ".git" / "clade-mainline"
    latest = json.loads((state / "latest.json").read_text())
    expect(latest.get("status") == "green" and latest.get("head") == w.base, f"latest.json is the green record: {latest}")
    expect(len((state / "history.jsonl").read_text().splitlines()) == 1, "one history line")
    w.commit({}, "chore: an empty commit, the same tree")
    w.git(w.work, "push", "-q", "origin", "main")
    out = w.run(script, "tick", "--repo", str(runner), "--branch", "main", "--gate", _gate(tmp))
    expect(out.returncode == 0 and "already tested" in out.stdout, f"the same tree is not run again: {out.stdout}")
    expect(_runs(tmp) == 1, f"the gate ran {_runs(tmp)} times for one tree")
    expect(len((state / "history.jsonl").read_text().splitlines()) == 1, "a skip writes no record")


def mainline_finds_the_culprit(tmp: Path, script: Path) -> None:
    w = World(tmp)
    runner = w.clone("runner")
    expect(_tick(w, script, runner, _gate(tmp)).returncode == 0, "the base is green")
    merges = [w.merge_pr(1, {"a.txt": "1\n"}), w.merge_pr(2, {"b.txt": "2\n"}),
              w.merge_pr(3, {"BROKEN": "x\n"}), w.merge_pr(4, {"c.txt": "4\n"})]
    blockers = w.root / "blockers.md"
    out = _tick(w, script, runner, _gate(tmp), "--blockers", str(blockers))
    expect(out.returncode == 1, f"a red main exits 1: {out.stdout}{out.stderr}")
    red = _red(w, merges[-1])
    culprit = (red.get("culprit") or {}).get("sha")
    expect(red.get("classification") == "culprit" and culprit == merges[2],
           f"the culprit is merge #3 {merges[2][:12]}, got {red.get('classification')} {culprit}")
    expect(len(red.get("probes") or []) == 2, f"4 merges take log2(4) = 2 probes, took {len(red.get('probes') or [])}")
    confirm = [(c.get("sha"), c.get("status")) for c in red.get("confirm") or []]
    expect(confirm == [(merges[1], "green"), (merges[2], "red")],
           f"the pair is gated again, the merge before the culprit first: {confirm}")
    expect(_runs(tmp) == 7, f"base + head + rerun + 2 probes + 2 to confirm = 7 gate runs, got {_runs(tmp)}")
    expect(_history(w)[-1].get("status") == "red", "the red record is in history")
    expect(blockers.exists() and merges[2][:12] in blockers.read_text(), "the blockers line names the culprit")


def _outage_tick(tmp: Path, script: Path, runs_down: int) -> tuple[World, list[str], dict[str, Any], Path]:
    """A green base, four harmless merges, then a tick during an outage outside the tree that lasts runs_down runs."""
    w = World(tmp)
    runner = w.clone("runner")
    down = tmp / "down"
    gate = _gate(tmp, down=down)
    expect(_tick(w, script, runner, gate).returncode == 0, "the base is green")
    merges = [w.merge_pr(n, {f"f{n}.txt": f"{n}\n"}) for n in range(1, 5)]
    down.write_text(f"{runs_down}\n")
    blockers = w.root / "blockers.md"
    out = _tick(w, script, runner, gate, "--blockers", str(blockers))
    expect(out.returncode == 1, f"red on the head and its rerun exits 1: {out.returncode} {out.stdout}{out.stderr}")
    red = _red(w, merges[-1])
    expect(red.get("classification") == "unbisected" and not red.get("culprit"),
           f"no merge is blamed for an outage: {red.get('classification')} {red.get('culprit')}")
    expect("did not reproduce" in str(red.get("reason")), f"the reason says why: {red.get('reason')}")
    text = blockers.read_text() if blockers.exists() else ""
    expect("; unbisected: the pair did not reproduce" in text and "; culprit " not in text,
           f"the blockers line names no culprit: {text or 'none'}")
    return w, merges, red, blockers


def mainline_a_lasting_outage_names_no_culprit(tmp: Path, script: Path) -> None:
    # Every run fails: the probes walk down to the first merge, which the old bisect
    # blamed. Its pair's green side, the last green commit, is red now as well.
    w, merges, red, _ = _outage_tick(tmp, script, 99)
    confirm = [(c.get("sha"), c.get("status")) for c in red.get("confirm") or []]
    expect(confirm == [(w.base, "red"), (merges[0], "red")], f"the last green is red now too: {confirm}")


def mainline_an_ended_outage_names_no_culprit(tmp: Path, script: Path) -> None:
    # Only the head's run and its rerun fail, so every probe is green and the bisect
    # ends on the head merge, whose red verdict is from before the outage ended.
    _, merges, red, _ = _outage_tick(tmp, script, 2)
    expect(all(p.get("status") == "green" for p in red.get("probes") or []) and red.get("probes"),
           f"the outage ended before the probes: {red.get('probes')}")
    confirm = [(c.get("sha"), c.get("status")) for c in red.get("confirm") or []]
    expect(confirm == [(merges[2], "green"), (merges[3], "green")], f"the head merge is green now: {confirm}")


def mainline_the_last_green_red_now_names_no_culprit(tmp: Path, script: Path) -> None:
    # main moved back to its last green commit after a red merge, then a tick during an
    # outage: nothing lies after the last green, which the old bisect reported as a
    # probe budget spent with 0 commits left.
    w = World(tmp)
    runner = w.clone("runner")
    down = tmp / "down"
    gate = _gate(tmp, down=down)
    expect(_tick(w, script, runner, gate).returncode == 0, "the base is green")
    w.merge_pr(1, {"BROKEN": "x\n"})
    expect(_tick(w, script, runner, gate).returncode == 1, "the broken merge is red")
    w.git(w.work, "push", "-q", "--force", "origin", f"{w.base}:refs/heads/main")
    down.write_text("99\n")
    out = _tick(w, script, runner, gate)
    expect(out.returncode == 1, f"red on the head and its rerun exits 1: {out.returncode} {out.stdout}{out.stderr}")
    red = _red(w, w.base)
    expect(red.get("classification") == "unbisected" and not red.get("culprit")
           and "is the last green commit itself" in str(red.get("reason")),
           f"the reason says the same tree passed before: {red.get('classification')} {red.get('reason')}")
    expect(not red.get("probes") and not red.get("confirm"), f"and nothing is gated to find it: {red}")


def mainline_bounds_the_probes(tmp: Path, script: Path) -> None:
    w = World(tmp)
    runner = w.clone("runner")
    expect(_tick(w, script, runner, _gate(tmp)).returncode == 0, "the base is green")
    for n, files in enumerate(({"a.txt": "1\n"}, {"b.txt": "2\n"}, {"BROKEN": "x\n"}, {"c.txt": "4\n"}), 1):
        head = w.merge_pr(n, files)
    out = _tick(w, script, runner, _gate(tmp), "--max-probes", "1")
    expect(out.returncode == 1, f"still red: {out.stdout}")
    red = _red(w, head)
    expect(red.get("classification") == "unbisected" and "budget" in str(red.get("reason")),
           f"a spent budget is unbisected, not a guess: {red.get('classification')} {red.get('reason')}")
    expect(len(red.get("probes") or []) == 1, f"--max-probes 1 ran {len(red.get('probes') or [])} probes")


def mainline_flaky_is_not_bisected(tmp: Path, script: Path) -> None:
    w = World(tmp)
    runner = w.clone("runner")
    flag = tmp / "fail-once"
    expect(_tick(w, script, runner, _gate(tmp, flag)).returncode == 0, "the base is green")
    head = w.merge_pr(1, {"a.txt": "1\n"})
    flag.write_text("x")
    out = _tick(w, script, runner, _gate(tmp, flag))
    expect(out.returncode == 3, f"red then green on the rerun exits 3: {out.returncode} {out.stdout}")
    expect(_history(w)[-1].get("status") == "flaky", f"recorded flaky: {_history(w)[-1]}")
    expect(not (w.root / "state" / "red" / f"{head[:8]}.json").exists(), "a flake is never bisected")


def mainline_nothing_ran_is_red(tmp: Path, script: Path) -> None:
    w = World(tmp)
    runner = w.clone("runner")
    out = _tick(w, script, runner, "echo '{\"verdict\": \"none\", \"passed\": []}'")
    expect(out.returncode == 1, f"a ci-local 'none' verdict with exit 0 is red: {out.returncode} {out.stdout}")
    red = _red(w, w.base)
    expect(red.get("classification") == "unbisected" and "no green" in str(red.get("reason")),
           f"no green record: {red.get('reason')}")


def mainline_ci_local_exit_2_follows_the_verdict(tmp: Path, script: Path) -> None:
    # ci-local exits 2, not 0, on partial and flaky since its default turned
    # strict. Read as red, a partial main was rerun and bisected on every tick.
    w = World(tmp)
    runner = w.clone("runner")
    out = _tick(w, script, runner, "echo '{\"verdict\": \"partial\", \"passed\": [\"Lint\"]}'; exit 2")
    expect(out.returncode == 0, f"a ci-local 'partial' verdict with exit 2 is green: {out.returncode} {out.stdout}")
    expect(_history(w)[-1].get("status") == "green" and "rerun" not in _history(w)[-1],
           f"recorded green, with no rerun: {_history(w)[-1]}")
    head = w.merge_pr(1, {"a.txt": "1\n"})
    out = _tick(w, script, runner, "echo '{\"verdict\": \"flaky\", \"passed\": [\"Lint\"]}'; exit 2")
    expect(out.returncode == 3, f"a ci-local 'flaky' verdict with exit 2 is flaky: {out.returncode} {out.stdout}")
    expect(_history(w)[-1].get("status") == "flaky", f"recorded flaky: {_history(w)[-1]}")
    expect(not (w.root / "state" / "red" / f"{head[:8]}.json").exists(), "a flake is never bisected")
    # Exit 2 is green only WITH a partial or flaky verdict: make, pytest and a
    # usage error exit 2 too, and print no ci-local JSON at all.
    w.merge_pr(2, {"b.txt": "2\n"})
    out = _tick(w, script, runner, "echo 'make: *** [test] Error 1'; exit 2")
    expect(out.returncode == 1, f"exit 2 with no ci-local verdict is red: {out.returncode} {out.stdout}")
    expect(_history(w)[-1].get("status") == "red", f"recorded red: {_history(w)[-1]}")


def _report(verdict: str, *flaky: str, failed: str | tuple[str, ...] = (), slow: tuple[str, ...] = ()) -> str:
    """A gate that prints ci-local's JSON: `flaky`, `failed` and `slow` name steps of the job Unit in ci.yml, or
    in the workflow before the colon ("b.yml:test"). A `slow` one was stopped by its time limit and showed no failure."""
    def steps(names: tuple[str, ...]) -> list[dict[str, Any]]:
        return [{"job": "Unit", "workflow": workflow or "ci.yml", "step": step, "first_exit": 1}
                for workflow, _, step in (n.rpartition(":") for n in names)]

    text = json.dumps({"verdict": verdict, "passed": ["Unit"], "flaky": steps(flaky),
                       "failed": [{**s, "exit_code": 1, "time_limit_only": False}
                                  for s in steps((failed,) if isinstance(failed, str) else failed)]
                       + [{**s, "exit_code": 124, "time_limit_only": True} for s in steps(slow)]})
    return f"echo {shlex.quote(text)}; exit {1 if verdict == 'fail' else 2}"


def mainline_a_second_try_is_named(tmp: Path, script: Path) -> None:
    # ci-local calls a run with an unproven lane AND a flaky step partial. Read by its
    # verdict alone such a main was green, and the step that failed first was named nowhere.
    w = World(tmp)
    _forge(w)
    runner = w.clone("runner")
    out = _tick(w, script, runner, _report("partial"), "--github-status", "mainline")
    expect(out.returncode == 0, f"partial with an empty flaky list is green: {out.returncode} {out.stdout}")
    expect("flaky" not in _history(w)[-1], f"and its record names no step: {_history(w)[-1]}")
    for n, verdict in enumerate(("partial", "flaky"), 1):
        head = w.merge_pr(n, {f"{n}.txt": "x\n"})
        out = _tick(w, script, runner, _report(verdict, "test the bot", "lint"), "--github-status", "mainline")
        expect(out.returncode == 3, f"{verdict} with a step that failed first exits 3: {out.returncode} {out.stdout}")
        row = _history(w)[-1]
        expect(row.get("status") == "flaky" and "rerun" not in row, f"{verdict}: recorded flaky, no rerun: {row}")
        expect(row.get("flaky") == ["Unit > test the bot (ci.yml)", "Unit > lint (ci.yml)"], f"{verdict}: the record names the steps: {row}")
        last = _statuses(w, head)[-1]
        expect(last.get("state") == "failure" and "Unit > test the bot" in last.get("description", "")
               and "2 steps" in last["description"], f"{verdict}: the posted status names them: {last}")
        expect("rerun" not in last["description"] + out.stdout, f"{verdict}: no whole rerun is claimed: {last} {out.stdout}")
        expect(not (w.root / "state" / "red" / f"{head[:8]}.json").exists(), f"{verdict}: never bisected")
    status = json.loads(w.run(script, "status", "--repo", str(runner), "--state-dir", str(w.root / "state"), "--json").stdout)
    expect(status["green"]["head"] == w.base and status["fell_back"], f"it is no fresh green for a narrowed gate: {status}")


def mainline_a_flaky_rerun_is_not_red(tmp: Path, script: Path) -> None:
    w = World(tmp)
    runner = w.clone("runner")
    expect(_tick(w, script, runner, "echo ok").returncode == 0, "the base is green")
    for n, second in enumerate((_report("partial", "lint"), _report("flaky", "lint")), 1):
        head = w.merge_pr(n, {f"{n}.txt": "x\n"})
        gate = f'if [ "$MAINLINE_CI_ROLE" = rerun ]; then {second}; fi; {_report("fail", "slow", failed="build")}'
        out = _tick(w, script, runner, gate)
        row = _history(w)[-1]
        expect(out.returncode == 3 and row.get("status") == "flaky", f"red, then nothing failed: {out.returncode} {row}")
        expect("Unit > build" in row["summary"] and row.get("flaky") == ["Unit > slow (ci.yml)"]
               and row["rerun"].get("flaky") == ["Unit > lint (ci.yml)"], f"each run keeps its own steps: {row}")
        expect(not (w.root / "state" / "red" / f"{head[:8]}.json").exists(), "a flake is never bisected")
        expect("red, then flaky on the rerun" in out.stdout, f"the rerun was not green, and is not called so: {out.stdout}")


def mainline_a_flaky_probe_is_not_the_break(tmp: Path, script: Path) -> None:
    # Four merges, the third breaks the step build. lint passes only on its second try in every run.
    # The flaky steps are compared with the ones red at the head: lint says nothing about build.
    w = World(tmp)
    runner = w.clone("runner")
    expect(_tick(w, script, runner, "echo ok").returncode == 0, "the base is green")
    merges = [w.merge_pr(n, f) for n, f in enumerate(({"a": "1"}, {"b": "2"}, {"BROKEN": "x"}, {"d": "4"}), 1)]
    gate = f'if [ -e BROKEN ]; then {_report("fail", "lint", failed="build")}; fi; {_report("partial", "lint")}'
    out = _tick(w, script, runner, gate)
    red = _red(w, merges[-1])
    expect(out.returncode == 1 and [p["status"] for p in red["probes"]] == ["flaky", "red"], f"the probes: {red}")
    expect((red.get("culprit") or {}).get("sha") == merges[2], f"the broken merge is named: {red}")
    expect([c["status"] for c in red["confirm"]] == ["flaky", "red"], f"and the pair is a real one: {red}")


def mainline_the_break_itself_flakes(tmp: Path, script: Path) -> None:
    # The second merge brings a step that fails now and then: flaky when probed, green when confirmed.
    # Read as passing there, the third merge was blamed for it.
    bot, named = _report("fail", failed="bot"), _report("partial", "bot")
    for case, probed, broken in (("the same step", named, bot), ("no step named", _report("flaky"), bot),
                                 ("the head names none", named, "echo gone; exit 1")):
        w = World(tmp / case.replace(" ", "-"))
        runner = w.clone("runner")
        expect(_tick(w, script, runner, "echo ok").returncode == 0, "the base is green")
        merges = [w.merge_pr(n, f) for n, f in enumerate(({"a": "1"}, {"BOT": "x"}, {"c": "3"}, {"d": "4"}), 1)]
        gate = (f'[ -e BOT ] || {{ echo ok; exit 0; }}; [ -e c ] && {{ {broken}; }}; '
                f'if [ "$MAINLINE_CI_ROLE" = probe ]; then {probed}; fi; {bot}')
        out = _tick(w, script, runner, gate)
        red = _red(w, merges[-1])
        expect(out.returncode == 1 and [p["status"] for p in red["probes"]] == ["flaky", "green"], f"{case}: {red}")
        expect((red.get("culprit") or {}).get("sha") == merges[1], f"{case}: the merge that brought it is named: {red}")


def mainline_the_pair_shows_the_heads_failure(tmp: Path, script: Path) -> None:
    # lint flakes at the first merge and fails alone at the second; the third breaks build. The
    # second merge is red after a passing one, but not with what is red at the head.
    w = World(tmp / "three")
    runner = w.clone("runner")
    expect(_tick(w, script, runner, "echo ok").returncode == 0, "the base is green")
    merges = [w.merge_pr(n, {f"{n}.txt": "x\n"}) for n in (1, 2, 3)]
    gate = (f'if [ -e 3.txt ]; then {_report("fail", failed="build")}; fi; '
            f'if [ -e 2.txt ]; then {_report("fail", failed="lint")}; fi; {_report("partial", "lint")}')
    out = _tick(w, script, runner, gate)
    red = _red(w, merges[-1])
    expect(out.returncode == 1 and red["culprit"] is None and red["classification"] == "unbisected", f"nobody is named: {red}")
    expect("Unit > lint" in red["reason"] and "Unit > build" in red["reason"], f"the reason names both failures: {red}")
    expect([p.get("failed") or p.get("flaky") for p in red["probes"]] == [["Unit > lint (ci.yml)"]] * 2, f"so do the probes: {red}")
    # Two workflows, each with a job Unit and a step test: the second merge breaks one, the third the other.
    w = World(tmp / "workflows")
    runner = w.clone("runner")
    expect(_tick(w, script, runner, "echo ok").returncode == 0, "the base is green")
    merges = [w.merge_pr(n, {f"{n}.txt": "x\n"}) for n in (1, 2, 3)]
    out = _tick(w, script, runner, f'if [ -e 3.txt ]; then {_report("fail", failed="b.yml:test")}; fi; '
                                   f'if [ -e 2.txt ]; then {_report("fail", failed="a.yml:test")}; fi; echo ok')
    red = _red(w, merges[-1])
    expect(out.returncode == 1 and red["culprit"] is None and red["classification"] == "unbisected", f"nobody is named: {red}")
    expect("Unit > test (a.yml)" in red["reason"] and "Unit > test (b.yml)" in red["reason"], f"the workflows tell the two apart: {red}")
    # One merge after the green base, so the pair is the base and the head, gated again.
    ok, gone, both = "echo ok; exit 0", "echo gone; exit 1", ("build", "lint")
    fail = lambda *steps: _report("fail", failed=steps)  # noqa: E731
    lint = _report("partial", "lint")
    table = (("the same failure after a green commit", fail("build"), ok, fail("build"), True),
             ("another failure after a green commit", fail("build"), ok, fail("lint"), False),
             ("another failure, where that step flaked before", fail("build"), lint, fail("lint"), False),
             ("the same failure beside another that flaked before", fail("build"), lint, fail(*both), True),
             ("one of the head's two, the other one flaked before", fail(*both), lint, fail("build"), True),
             ("one of the head's two, which flaked before", fail(*both), lint, fail("lint"), False),
             ("the same step of another workflow flaked before", fail("b.yml:test"), _report("partial", "a.yml:test"), fail("b.yml:test"), True),
             ("a failure that names no step", fail("build"), ok, gone, False),
             ("a head that names none, after a green commit", gone, ok, fail("build"), True),
             ("neither names a step, after a green commit", gone, ok, gone, True))
    for n, (case, head, before, after, named) in enumerate(table):
        w = World(tmp / str(n))
        runner = w.clone("runner")
        expect(_tick(w, script, runner, "echo ok").returncode == 0, "the base is green")
        sha = w.merge_pr(1, {"new": "x\n"})
        _tick(w, script, runner, f'if [ "$MAINLINE_CI_ROLE" != confirm ]; then {head}; fi; [ -e new ] || {{ {before}; }}; {after}')
        red = _red(w, sha)
        expect((red["culprit"] or {}).get("sha") == (sha if named else None), f"{case}: culprit {named}: {red}")


def mainline_a_time_limit_is_not_proven(tmp: Path, script: Path) -> None:
    # A suite that needs longer than its limit was stopped at every commit, and an innocent merge was named each time.
    slow = _report("fail", slow=("calls",))
    for case, gate, extra in (("a step's limit", slow, ()),
                              ("a step's limit beside a flaky step", _report("fail", "lint", slow=("calls",)), ()),
                              ("the gate's own limit", "echo '..... [ 60%]'; exec sleep 60", ("--timeout", "2"))):
        w = World(tmp / case.replace(" ", "-").replace("'", ""))
        _forge(w)
        runner = w.clone("runner")
        expect(_tick(w, script, runner, "echo ok").returncode == 0, "the base is green")
        merges = [w.merge_pr(n, {f"{n}.txt": "x\n"}) for n in (1, 2, 3)]
        blockers = w.root / "blockers.md"
        out = _tick(w, script, runner, f'echo run >> {shlex.quote(str(w.root / "runs"))}; {gate}',
                    "--github-status", "mainline", "--blockers", str(blockers), *extra)
        row = _history(w)[-1]
        expect(out.returncode == 5 and row["status"] == "unproven", f"{case}: its own exit and status: {out.returncode} {row}")
        expect(_runs(w.root) == 1 and "rerun" not in row, f"{case}: no second run, no search: {_runs(w.root)} {row}")
        expect(not (w.root / "state" / "red").exists() and not blockers.exists(), f"{case}: nobody is named, no blocker")
        expect("failed" not in row, f"{case}: nothing is recorded as failed: {row}")
        last = _statuses(w, merges[-1])[-1]
        expect(last.get("state") == "error" and "not proven" in last.get("description", ""), f"{case}: never green: {last}")
        expect("not proven" in out.stdout and " red" not in out.stdout, f"{case}: told as it is: {out.stdout}")
        if case != "the gate's own limit":
            expect(row.get("timed_out") == ["Unit > calls (ci.yml)"] and "Unit > calls" in last["description"], f"{case}: {row} {last}")
        status = json.loads(w.run(script, "status", "--repo", str(runner), "--state-dir", str(w.root / "state"), "--json").stdout)
        expect(status["green"]["head"] == w.base and status["fell_back"], f"{case}: it is no fresh green: {status}")
        again = _tick(w, script, runner, "echo ok")
        expect(again.returncode == 0 and "NO RESULT" in again.stdout, f"{case}: the next tick says so: {again.stdout}")


def mainline_a_failure_beside_a_time_limit_is_red(tmp: Path, script: Path) -> None:
    w = World(tmp / "step")
    runner = w.clone("runner")
    expect(_tick(w, script, runner, "echo ok").returncode == 0, "the base is green")
    merges = [w.merge_pr(n, f) for n, f in enumerate(({"a": "1"}, {"BROKEN": "x"}, {"c": "3"}), 1)]
    out = _tick(w, script, runner, f'if [ -e BROKEN ]; then {_report("fail", failed="build", slow=("calls",))}; fi; echo ok')
    row, red = _history(w)[-1], _red(w, merges[-1])
    expect(out.returncode == 1 and row["status"] == "red", f"the real failure keeps it red: {out.returncode} {row}")
    expect(row["failed"] == ["Unit > build (ci.yml)"] and row["timed_out"] == ["Unit > calls (ci.yml)"], f"each in its own list: {row}")
    expect((red["culprit"] or {}).get("sha") == merges[1], f"and it is traced: {red}")
    # The gate's own limit, with a failed test in what it had printed by then.
    w = World(tmp / "gate")
    runner = w.clone("runner")
    out = _tick(w, script, runner, "echo 'FAILED tests/test_a.py::test_b'; exec sleep 60", "--timeout", "2")
    expect(out.returncode == 1 and _history(w)[-1]["status"] == "red", f"a failed test is a failure: {out.returncode} {out.stdout}")


def mainline_a_time_limit_in_the_search_names_nobody(tmp: Path, script: Path) -> None:
    # Red at the head for a real reason; at another commit the run is stopped by a limit. That run says neither
    # that the commit is good nor that it is bad.
    build, slow = _report("fail", failed="build"), _report("fail", slow=("calls",))
    both = _report("fail", failed="build", slow=("calls",))
    for case, role, where, at_head in (("a probe", "probe", "true", build), ("the commit before", "confirm", "[ ! -e BROKEN ]", build),
                                       ("the merge itself", "confirm", "[ -e BROKEN ]", build),
                                       ("a probe stopped where the head was too", "probe", "true", both)):
        w = World(tmp / case.replace(" ", "-"))
        runner = w.clone("runner")
        expect(_tick(w, script, runner, "echo ok").returncode == 0, "the base is green")
        merges = [w.merge_pr(n, f) for n, f in enumerate(({"a": "1"}, {"BROKEN": "x"}, {"c": "3"}, {"d": "4"}), 1)]
        out = _tick(w, script, runner, f'if [ "$MAINLINE_CI_ROLE" = {role} ] && {where}; then {slow}; fi; '
                                       f'if [ -e BROKEN ]; then {at_head}; fi; echo ok')
        red = _red(w, merges[-1])
        expect(out.returncode == 1 and red["culprit"] is None and red["classification"] == "unbisected", f"{case}: nobody is named: {red}")
        expect("not proven" in red["reason"] and "Unit > calls" in red["reason"], f"{case}: the reason says why: {red['reason']}")


def mainline_a_rerun_out_of_time_takes_no_red_back(tmp: Path, script: Path) -> None:
    w = World(tmp)
    runner = w.clone("runner")
    expect(_tick(w, script, runner, "echo ok").returncode == 0, "the base is green")
    merges = [w.merge_pr(n, f) for n, f in enumerate(({"a": "1"}, {"BROKEN": "x"}, {"c": "3"}), 1)]
    out = _tick(w, script, runner, f'if [ "$MAINLINE_CI_ROLE" = rerun ]; then {_report("fail", slow=("calls",))}; fi; '
                                   f'if [ -e BROKEN ]; then {_report("fail", failed="build")}; fi; echo ok')
    row, red = _history(w)[-1], _red(w, merges[-1])
    expect(out.returncode == 1 and row["status"] == "red" and row["rerun"]["status"] == "unproven", f"{out.returncode} {row}")
    expect((red["culprit"] or {}).get("sha") == merges[1], f"the failure is traced: {red}")


def mainline_odd_flaky_lists_leave_a_record(tmp: Path, script: Path) -> None:
    # A gate of the repository's own may print other shapes. A tick that dies on one leaves
    # the status pending and no record, so every later tick runs the gate and dies again.
    w = World(tmp)
    _forge(w)
    runner = w.clone("runner")
    for n, (odd, status) in enumerate(((["bot"], "flaky"), ({"a": 1}, "flaky"), (2, "flaky"), ("bot", "flaky"),
                                       ([None], "flaky"), (None, "green"), ({}, "green"), (0, "green")), 1):
        head = w.merge_pr(n, {f"{n}.txt": "x\n"})
        gate = f"echo {shlex.quote(json.dumps({'verdict': 'pass', 'flaky': odd, 'failed': odd if n > 5 else []}))}"
        out = _tick(w, script, runner, gate, "--github-status", "mainline")
        row = _history(w)[-1]
        expect(row["head"] == head and row["status"] == status, f"{odd!r} leaves a {status} record: {row} {out.stderr}")
        expect(_statuses(w, head)[-1]["state"] != "pending", f"{odd!r}: the status is final")
    w.merge_pr(9, {"9.txt": "x\n"})
    out = _tick(w, script, runner, f"echo {shlex.quote(json.dumps({'verdict': 'fail', 'failed': 'bot'}))}; exit 1")
    expect(out.returncode == 1 and "bot" in _history(w)[-1]["summary"], f"and an odd failed list is red: {out.stderr}")


def mainline_rewritten_history_is_unbisected(tmp: Path, script: Path) -> None:
    w = World(tmp)
    runner = w.clone("runner")
    expect(_tick(w, script, runner, _gate(tmp)).returncode == 0, "the base is green")
    w.git(w.work, "checkout", "-q", "--orphan", "rewritten")
    w.commit({"d.txt": "new root\n"}, "chore: a new root")
    w.commit({"BROKEN": "x\n"}, "feat: broken")
    head = w.commit({"e.txt": "e\n"}, "feat: more")
    w.git(w.work, "push", "-q", "--force", "origin", "rewritten:main")
    out = _tick(w, script, runner, _gate(tmp))
    expect(out.returncode == 1, f"red: {out.stdout}{out.stderr}")
    red = _red(w, head)
    expect(red.get("classification") == "unbisected" and "not an ancestor" in str(red.get("reason")),
           f"a last green off the new history is no bisect base: {red.get('classification')} {red.get('reason')}")


def mainline_lock_held_exits_75(tmp: Path, script: Path) -> None:
    w = World(tmp)
    runner = w.clone("runner")
    state = w.root / "state"
    state.mkdir()
    with (state / "lock").open("a+") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        out = _tick(w, script, runner, _gate(tmp))
    expect(out.returncode == 75, f"a held lock exits 75: {out.returncode} {out.stdout}{out.stderr}")
    expect(_runs(tmp) == 0, "and runs nothing")


def _forge(w: World, **extra: Any) -> None:
    """The fake gh's state for the commit-status cases: a repository it names, and what it refuses."""
    w.gh_state.write_text(json.dumps({"repo": {"nameWithOwner": "acme/widget"}, **extra}))


def _statuses(w: World, sha: str | None = None) -> list[dict[str, Any]]:
    rows = list(w.gh().get("statuses") or [])
    return [s for s in rows if sha is None or s["path"] == f"repos/acme/widget/statuses/{sha}"]


def mainline_posts_github_statuses(tmp: Path, script: Path) -> None:
    w = World(tmp)
    _forge(w)
    runner = w.clone("runner")
    out = _tick(w, script, runner, _gate(tmp), "--github-status", "mainline")
    expect(out.returncode == 0, f"a green main exits 0: {out.stdout}{out.stderr}")
    base = [(s.get("state"), s.get("context")) for s in _statuses(w, w.base)]
    expect(base == [("pending", "mainline"), ("success", "mainline")],
           f"the tested head gets pending, then success, under the context: {base}")
    views = [c for c in w.gh().get("calls") or [] if c[:2] == ["repo", "view"]]
    expect(bool(views) and views[0][2:3] == [str(w.origin)],
           f"the repository is the one the fetched remote's URL names: {views}")
    merges = [w.merge_pr(1, {"a.txt": "1\n"}), w.merge_pr(2, {"BROKEN": "x\n"})]
    out = _tick(w, script, runner, _gate(tmp), "--github-status", "mainline")
    expect(out.returncode == 1, f"a red main exits 1: {out.stdout}{out.stderr}")
    head = _statuses(w, merges[-1])
    expect([s.get("state") for s in head] == ["pending", "failure", "failure"],
           f"the red head gets pending, failure, then failure once bisected: {head}")
    expect(merges[1][:12] in head[-1].get("description", ""), f"the last status names the culprit: {head[-1]}")
    expect(not _statuses(w, merges[0]), "a probe of an older merge posts nothing")
    w.commit({}, "chore: an empty commit, the same tree")
    w.git(w.work, "push", "-q", "origin", "main")
    before = len(_statuses(w))
    expect(_tick(w, script, runner, _gate(tmp), "--github-status", "mainline").returncode == 0, "a skip exits 0")
    expect(len(_statuses(w)) == before, "a head whose tree was already tested gets no status")


def mainline_posts_no_status_unless_asked(tmp: Path, script: Path) -> None:
    w = World(tmp)
    _forge(w)
    runner = w.clone("runner")
    expect(_tick(w, script, runner, _gate(tmp)).returncode == 0, "the base is green")
    expect(not w.gh().get("calls"), f"without --github-status gh is never called: {w.gh().get('calls')}")


def mainline_status_refused_keeps_the_exit(tmp: Path, script: Path) -> None:
    w = World(tmp)
    _forge(w, status_refused=True)
    runner = w.clone("runner")
    out = _tick(w, script, runner, _gate(tmp), "--github-status", "mainline")
    expect(out.returncode == 0, f"a refused post leaves a green tick green: {out.returncode} {out.stdout}{out.stderr}")
    expect(_history(w)[-1].get("status") == "green", f"and its record green: {_history(w)[-1]}")
    expect("nothing posted" in out.stderr, f"the refusal is printed: {out.stderr}")


def mainline_status_description_fits(tmp: Path, script: Path) -> None:
    w = World(tmp)
    _forge(w)
    runner = w.clone("runner")
    out = _tick(w, script, runner, "printf '%0300d\\n' 0", "--github-status", "mainline")
    expect(out.returncode == 0, f"green: {out.stdout}{out.stderr}")
    done = _statuses(w, w.base)[-1]
    text = done.get("description", "")
    expect(done.get("state") == "success" and len(text) == 140 and text.endswith("…"),
           f"a 300-character summary is cut to GitHub's 140, marked: {len(text)} {text[-5:]!r}")


def mainline_unbisected_red_status(tmp: Path, script: Path) -> None:
    w = World(tmp)
    _forge(w)
    runner = w.clone("runner")
    out = _tick(w, script, runner, 'echo "1 failed"; exit 1', "--github-status", "mainline")
    expect(out.returncode == 1, f"a red first tree exits 1: {out.stdout}{out.stderr}")
    head = _statuses(w, w.base)
    expect([s.get("state") for s in head] == ["pending", "failure", "failure"], f"pending, failure, failure: {head}")
    expect("unbisected (" in head[-1].get("description", ""),
           f"with no green record the last status says the tree was not bisected: {head[-1]}")


def mainline_git_failure_posts_error(tmp: Path, script: Path) -> None:
    # The head run deletes its worktree's .git, so the rerun cannot check out: git fails
    # between the pending post and the record, and the head must not stay pending.
    w = World(tmp)
    _forge(w)
    runner = w.clone("runner")
    gate = 'if [ "$MAINLINE_CI_ROLE" = head ]; then rm -f .git; echo "1 failed"; exit 1; fi; echo ok'
    out = _tick(w, script, runner, gate, "--github-status", "mainline")
    expect(out.returncode == 4, f"git failing mid-run exits 4: {out.returncode} {out.stdout}{out.stderr}")
    states = [s.get("state") for s in _statuses(w, w.base)]
    expect(states == ["pending", "error"], f"the pending head is closed with an error status: {states}")


def _stamp(hours_ago: float) -> str:
    when = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours_ago)
    return when.strftime("%Y-%m-%dT%H:%M:%SZ")


def mainline_status_falls_back(tmp: Path, script: Path) -> None:
    w = World(tmp)
    runner = w.clone("runner")
    state = w.root / "state"
    state.mkdir()
    rows = [{"head": "a" * 40, "tree": "1", "status": "green", "ended": _stamp(30)},
            {"head": "b" * 40, "tree": "2", "status": "green", "ended": _stamp(2)},
            {"head": "c" * 40, "tree": "3", "status": "red", "ended": _stamp(0.1)}]
    (state / "history.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    base = ("status", "--repo", str(runner), "--state-dir", str(state))
    out = w.run(script, *base, "--json")
    report = json.loads(out.stdout)
    expect(out.returncode == 0 and report["fresh"] and report["fell_back"],
           f"a red latest falls back to the green 2 h ago: {out.returncode} {report}")
    expect((report.get("green") or {}).get("head") == "b" * 40, f"the newest green, not the oldest: {report}")
    out = w.run(script, *base, "--fresh-hours", "1")
    expect(out.returncode == 1 and "STALE" in out.stdout, f"a green 2 h old is stale in a 1 h window: {out.stdout}")
    (state / "history.jsonl").write_text(json.dumps(rows[2]) + "\n")
    out = w.run(script, *base)
    expect(out.returncode == 1, f"no green record at all is stale: {out.stdout}")


MAINLINE_CASES: list[tuple[str, Case]] = [
    ("records green, then skips the same tree", mainline_green_then_skip),
    ("finds the culprit among 4 merges in 2 probes", mainline_finds_the_culprit),
    ("--max-probes bounds the bisect", mainline_bounds_the_probes),
    ("an outage the bisect outlasts names no culprit", mainline_a_lasting_outage_names_no_culprit),
    ("an outage that ends before the probes names no culprit", mainline_an_ended_outage_names_no_culprit),
    ("the last green commit, red now, names no culprit", mainline_the_last_green_red_now_names_no_culprit),
    ("a flaky red is not bisected", mainline_flaky_is_not_bisected),
    ("nothing ran is red", mainline_nothing_ran_is_red),
    ("ci-local's exit 2 is classed by its verdict", mainline_ci_local_exit_2_follows_the_verdict),
    ("a step that passed only on its second try is named, never green", mainline_a_second_try_is_named),
    ("red, then a flaky rerun, is not bisected", mainline_a_flaky_rerun_is_not_red),
    ("a flaky probe is not the break", mainline_a_flaky_probe_is_not_the_break),
    ("a break that flakes when probed is not passed over", mainline_the_break_itself_flakes),
    ("the pair shows the head's failure, not another", mainline_the_pair_shows_the_heads_failure),
    ("a run stopped only by a time limit is not proven", mainline_a_time_limit_is_not_proven),
    ("a failure beside a time limit is red", mainline_a_failure_beside_a_time_limit_is_red),
    ("a time limit in the search names nobody", mainline_a_time_limit_in_the_search_names_nobody),
    ("red, then a rerun out of time, stays red", mainline_a_rerun_out_of_time_takes_no_red_back),
    ("an odd flaky list leaves a record", mainline_odd_flaky_lists_leave_a_record),
    ("rewritten history is unbisected", mainline_rewritten_history_is_unbisected),
    ("a held lock exits 75", mainline_lock_held_exits_75),
    ("status falls back through history", mainline_status_falls_back),
    ("--github-status posts pending, the outcome and the culprit", mainline_posts_github_statuses),
    ("no --github-status, no gh call", mainline_posts_no_status_unless_asked),
    ("a refused status post keeps the tick's exit", mainline_status_refused_keeps_the_exit),
    ("a status description fits GitHub's 140 characters", mainline_status_description_fits),
    ("git failing mid-run turns the pending status into an error", mainline_git_failure_posts_error),
    ("a red tree with no green record posts unbisected", mainline_unbisected_red_status),
]
