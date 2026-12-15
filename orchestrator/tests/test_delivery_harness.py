"""Contract tests for the provider-neutral Git delivery controller."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = REPO_ROOT / "configs" / "skills" / "delivery" / "scripts"
DELIVERY = SCRIPTS / "delivery.py"


def _load_git_context():
    spec = importlib.util.spec_from_file_location(
        "clade_delivery_git_context", SCRIPTS / "git_context.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


git_context = _load_git_context()


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=repo,
        text=True,
        capture_output=True,
        check=True,
    )
    return result.stdout.strip()


@pytest.fixture
def git_repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "config", "user.name", "Clade Test")
    _git(tmp_path, "config", "user.email", "clade@example.test")
    (tmp_path / "README.md").write_text("fixture\n", encoding="utf-8")
    _git(tmp_path, "add", "README.md")
    _git(tmp_path, "commit", "-q", "-m", "initial")
    return tmp_path


def _delivery(
    repo: Path,
    *args: str,
    env: dict[str, str] | None = None,
    expected: int = 0,
) -> dict:
    result = subprocess.run(
        [sys.executable, str(DELIVERY), "--compact", *args, "--repo", str(repo)],
        cwd=repo,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == expected, result.stderr or result.stdout
    return json.loads(result.stdout)


def _start(
    repo: Path,
    *,
    delivery_id: str = "fixture",
    authorities: bool = True,
    attempt_id: str | None = None,
    project_id: str | None = None,
    task_id: str | None = None,
    session_id: str | None = None,
    issue: str | None = None,
    expected: int = 0,
) -> dict:
    _git(repo, "switch", "-q", "-c", "agent/fixture")
    args = [
        "start",
        "--id",
        delivery_id,
        "--owner",
        "test:session",
        "--runtime",
        "codex",
        "--branch",
        "agent/fixture",
        "--base",
        "main",
    ]
    if attempt_id:
        args.extend(["--attempt-id", attempt_id])
    if project_id:
        args.extend(["--project-id", project_id])
    if task_id:
        args.extend(["--task-id", task_id])
    if session_id:
        args.extend(["--session-id", session_id])
    if issue is not None:
        args.extend(["--issue", issue])
    if authorities:
        args.extend(
            [
                "--push-authority",
                "task-request",
                "--pr-authority",
                "task-request",
                "--merge-authority",
                "task-request",
                "--delete-authority",
                "task-request",
            ]
        )
    return _delivery(repo, *args, expected=expected)


def test_delivery_evidence_projection_links_attempt_and_omits_private_state(
    git_repo: Path,
) -> None:
    started = _start(git_repo, attempt_id="attempt-17")
    candidate = _delivery(
        git_repo,
        "candidate",
        "--id",
        "fixture",
        "--command",
        "pytest -q",
        "--result",
        "passed",
    )
    _delivery(
        git_repo,
        "publish",
        "--id",
        "fixture",
        "--pr",
        "17",
        "--url",
        "https://github.com/acme/repo/pull/17",
    )

    evidence = _delivery(git_repo, "evidence", "--id", "fixture")

    assert evidence == {
        "schema_version": "clade.delivery-evidence/v1",
        "attempt_id": "attempt-17",
        "task_ref": None,
        "issue": None,
        "delivery_id": "fixture",
        "state": "PUBLISHED",
        "base": {"ref": "main", "sha": started["base_sha"]},
        "head": {"branch": "agent/fixture", "sha": candidate["head_sha"]},
        "candidate": candidate["verification"]["candidate"],
        "pull_request": {
            "number": 17,
            "url": "https://github.com/acme/repo/pull/17",
            "base": "main",
            "head_sha": candidate["head_sha"],
            "draft": False,
        },
        "ready": None,
        "merge": None,
        "abandonment": None,
        "cleanup": None,
        "updated_at": evidence["updated_at"],
    }
    assert "repository_root" not in evidence
    assert "authorization" not in evidence


def test_context_probe_keeps_plain_git_and_unknown_ownership_explicit(
    git_repo: Path,
) -> None:
    profile = git_context.probe(
        git_repo,
        runtime="codex",
        surface="local-interactive",
        task_source="prompt",
    )

    assert profile["repository"]["forge"] == "none"
    assert profile["repository"]["default_branch"] == "main"
    assert profile["branch"]["owner"] == "unknown"
    assert profile["capabilities"]["open_pr"] is False
    assert profile["authorization"]["push"]["decision"] == "requires-authority"
    assert profile["authorization"]["open_pr"]["decision"] == "unsupported"


def test_context_probe_represents_detached_checkpoint_without_push(
    git_repo: Path,
) -> None:
    _git(git_repo, "switch", "-q", "--detach")

    profile = git_context.probe(
        git_repo,
        runtime="codex",
        surface="managed-worktree",
        task_source="prompt",
    )

    assert profile["repository"]["detached"] is True
    assert profile["authorization"]["commit"]["decision"] == "allowed"
    assert profile["authorization"]["push"]["decision"] == "blocked"


def test_start_is_idempotent_and_creates_branch_lease(git_repo: Path) -> None:
    first = _start(git_repo)
    second = _delivery(
        git_repo,
        "start",
        "--id",
        "fixture",
        "--owner",
        "test:session",
        "--runtime",
        "codex",
        "--branch",
        "agent/fixture",
        "--base",
        "main",
        "--push-authority",
        "task-request",
        "--pr-authority",
        "task-request",
        "--merge-authority",
        "task-request",
        "--delete-authority",
        "task-request",
    )
    profile = git_context.probe(
        git_repo,
        runtime="claude-code",
        surface="local-interactive",
        task_source="prompt",
    )

    assert first["delivery_id"] == second["delivery_id"]
    assert profile["branch"]["owner"] == "session"
    assert profile["branch"]["owner_id"] == "test:session"
    assert profile["authorization"]["commit"]["decision"] == "allowed"


def test_start_task_ref_roundtrips_to_evidence_and_allows_dotted_task_id(
    git_repo: Path,
) -> None:
    started = _start(
        git_repo,
        project_id="project-1",
        task_id="bd.123",
        session_id="session-1",
    )

    evidence = _delivery(git_repo, "evidence", "--id", "fixture")

    task_ref = {
        "project_id": "project-1",
        "task_id": "bd.123",
        "session_id": "session-1",
    }
    assert started["task_ref"] == task_ref
    assert evidence["task_ref"] == task_ref


def test_start_rejects_conflicting_task_ref_for_existing_delivery(
    git_repo: Path,
) -> None:
    _start(
        git_repo,
        project_id="project-1",
        task_id="task-1",
        session_id="session-1",
    )

    result = _delivery(
        git_repo,
        "start",
        "--id",
        "fixture",
        "--owner",
        "test:session",
        "--runtime",
        "codex",
        "--branch",
        "agent/fixture",
        "--base",
        "main",
        "--project-id",
        "project-1",
        "--task-id",
        "task-2",
        "--session-id",
        "session-1",
        expected=2,
    )

    assert "different facts" in result["error"]


@pytest.mark.parametrize(
    ("given", "recorded"),
    [("REA-12", "REA-12"), ("rea-12", "REA-12"), (" PROJ_2-7 ", "PROJ_2-7"), ("#45", "#45")],
)
def test_start_records_the_issue_key_in_state_and_evidence(
    git_repo: Path, given: str, recorded: str
) -> None:
    started = _start(git_repo, issue=given)

    shown = _delivery(git_repo, "show", "--id", "fixture")
    evidence = _delivery(git_repo, "evidence", "--id", "fixture")

    assert started["issue"] == shown["issue"] == evidence["issue"] == recorded


def test_start_without_an_issue_records_none(git_repo: Path) -> None:
    assert _start(git_repo)["issue"] is None


@pytest.mark.parametrize(
    "given",
    ["", "REA 12", "REA-0", "REA-12; rm -rf /", "12", "-12", "1REA-2", "ABCDEFGHIJK-1", "#", "#0"],
)
def test_start_rejects_a_malformed_issue_key(git_repo: Path, given: str) -> None:
    result = _start(git_repo, issue=given, expected=2)

    assert "--issue must be a tracker key" in result["error"]
    assert not (git_repo / ".git" / "clade" / "deliveries" / "fixture.json").exists()


def test_start_rejects_a_changed_issue_for_existing_delivery(git_repo: Path) -> None:
    _start(git_repo, issue="REA-1")

    result = _delivery(
        git_repo,
        "start",
        "--id",
        "fixture",
        "--owner",
        "test:session",
        "--runtime",
        "codex",
        "--branch",
        "agent/fixture",
        "--base",
        "main",
        "--issue",
        "REA-2",
        expected=2,
    )

    assert "different facts" in result["error"]


def test_start_rejects_partial_task_ref(git_repo: Path) -> None:
    result = _delivery(
        git_repo,
        "start",
        "--id",
        "fixture",
        "--owner",
        "test:session",
        "--runtime",
        "codex",
        "--branch",
        "main",
        "--base",
        "main",
        "--project-id",
        "project-1",
        expected=2,
    )

    assert "must be provided together" in result["error"]


def test_start_preserves_idempotence_for_legacy_record_without_task_ref(
    git_repo: Path,
) -> None:
    first = _start(git_repo)
    state_path = git_repo / ".git" / "clade" / "deliveries" / "fixture.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state.pop("task_ref")
    state_path.write_text(json.dumps(state), encoding="utf-8")

    repeated = _delivery(
        git_repo,
        "start",
        "--id",
        "fixture",
        "--owner",
        "test:session",
        "--runtime",
        "codex",
        "--branch",
        "agent/fixture",
        "--base",
        "main",
    )

    assert "task_ref" not in repeated
    assert repeated["delivery_id"] == first["delivery_id"]


def test_new_head_invalidates_candidate_evidence(git_repo: Path) -> None:
    _start(git_repo)
    (git_repo / "one.txt").write_text("one\n", encoding="utf-8")
    _git(git_repo, "add", "one.txt")
    _git(git_repo, "commit", "-q", "-m", "first checkpoint")
    _delivery(
        git_repo,
        "checkpoint",
        "--id",
        "fixture",
        "--command",
        "pytest one",
        "--result",
        "passed",
    )
    candidate = _delivery(
        git_repo,
        "candidate",
        "--id",
        "fixture",
        "--command",
        "pytest all",
        "--result",
        "passed",
    )
    assert candidate["verification"]["candidate"]["head_sha"] == _git(
        git_repo, "rev-parse", "HEAD"
    )

    (git_repo / "two.txt").write_text("two\n", encoding="utf-8")
    _git(git_repo, "add", "two.txt")
    _git(git_repo, "commit", "-q", "-m", "second checkpoint")
    updated = _delivery(
        git_repo,
        "checkpoint",
        "--id",
        "fixture",
        "--command",
        "pytest two",
        "--result",
        "passed",
    )

    assert updated["verification"]["candidate"] is None
    assert updated["state"] == "CHECKPOINT"


def test_publish_does_not_infer_pr_authority(git_repo: Path) -> None:
    _start(git_repo, authorities=False)

    result = _delivery(
        git_repo,
        "publish",
        "--id",
        "fixture",
        "--pr",
        "17",
        expected=2,
    )

    assert result["ok"] is False
    assert "not authorized" in result["error"]


def test_authorize_records_late_user_authority_and_enables_publish(
    git_repo: Path,
) -> None:
    _start(git_repo, authorities=False)

    updated = _delivery(
        git_repo,
        "authorize",
        "--id",
        "fixture",
        "--push",
        "task-request",
        "--open-pr",
        "task-request",
        "--merge",
        "task-request",
        "--delete-remote-branch",
        "task-request",
    )
    published = _delivery(
        git_repo,
        "publish",
        "--id",
        "fixture",
        "--pr",
        "17",
    )

    assert updated["authorization"] == {
        "push": "task-request",
        "open_pr": "task-request",
        "merge": "task-request",
        "delete_remote_branch": "task-request",
    }
    assert updated["authorization_history"][-1]["previous"]["open_pr"] == "pending"
    assert published["pull_request"]["number"] == 17


def test_authorize_rejects_silent_authority_replacement(git_repo: Path) -> None:
    _start(git_repo)

    result = _delivery(
        git_repo,
        "authorize",
        "--id",
        "fixture",
        "--merge",
        "repository-policy",
        expected=2,
    )

    assert "refusing to replace existing merge authority" in result["error"]


@pytest.mark.parametrize(
    "flag",
    ["--push-authority", "--pr-authority", "--merge-authority", "--delete-authority"],
)
def test_start_rejects_free_text_authority(git_repo: Path, flag: str) -> None:
    # `start` took any string for these four flags while publish, merge-plan
    # and authorize honour only AUTHORITY_VALUES. A free-text value ("user said
    # so") was recorded, publish then refused it, and authorize refused to
    # replace it, so the delivery was stuck until its state file was edited.
    _git(git_repo, "switch", "-q", "-c", "agent/fixture")
    result = subprocess.run(
        [
            sys.executable,
            str(DELIVERY),
            "--compact",
            "start",
            "--id",
            "fixture",
            "--owner",
            "test:session",
            "--runtime",
            "codex",
            "--branch",
            "agent/fixture",
            "--base",
            "main",
            flag,
            "user said so",
            "--repo",
            str(git_repo),
        ],
        cwd=git_repo,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode != 0, result.stdout
    assert "invalid choice: 'user said so'" in result.stderr
    state_dir = Path(_git(git_repo, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    assert not (state_dir / "clade" / "deliveries" / "fixture.json").exists()


def test_authorize_replaces_free_text_authority_recorded_before_validation(
    git_repo: Path,
) -> None:
    # A record written before start validated its authority flags carries a
    # free-text value. It authorizes nothing, so authorize may fill it like
    # "pending" instead of refusing to replace it.
    _start(git_repo, authorities=False)
    state_path = (
        Path(_git(git_repo, "rev-parse", "--path-format=absolute", "--git-common-dir"))
        / "clade"
        / "deliveries"
        / "fixture.json"
    )
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["authorization"]["open_pr"] = "user said so"
    state_path.write_text(json.dumps(state), encoding="utf-8")

    updated = _delivery(
        git_repo, "authorize", "--id", "fixture", "--open-pr", "task-request"
    )
    published = _delivery(git_repo, "publish", "--id", "fixture", "--pr", "17")

    assert updated["authorization"]["open_pr"] == "task-request"
    assert updated["authorization_history"][-1]["previous"]["open_pr"] == "user said so"
    assert published["pull_request"]["number"] == 17


def test_abandon_uses_exact_head_lease_is_idempotent_and_allows_cleanup(
    git_repo: Path,
) -> None:
    started = _start(git_repo)
    head = started["head_sha"]

    stale = _delivery(
        git_repo,
        "abandon",
        "--id",
        "fixture",
        "--head-sha",
        "not-the-recorded-head",
        "--reason",
        "superseded",
        expected=2,
    )
    assert "does not match recorded delivery head" in stale["error"]

    abandoned = _delivery(
        git_repo,
        "abandon",
        "--id",
        "fixture",
        "--head-sha",
        head,
        "--reason",
        "superseded by atomic deliveries",
    )
    repeated = _delivery(
        git_repo,
        "abandon",
        "--id",
        "fixture",
        "--head-sha",
        head,
        "--reason",
        "superseded by atomic deliveries",
    )
    active = _delivery(git_repo, "list")
    all_deliveries = _delivery(git_repo, "list", "--all")
    evidence = _delivery(git_repo, "evidence", "--id", "fixture")

    assert abandoned["state"] == "ABANDONED"
    assert abandoned["abandonment"]["head_sha"] == head
    assert repeated["abandonment"] == abandoned["abandonment"]
    assert active["deliveries"] == []
    assert [item["delivery_id"] for item in all_deliveries["deliveries"]] == [
        "fixture"
    ]
    assert evidence["abandonment"] == abandoned["abandonment"]

    changed_reason = _delivery(
        git_repo,
        "abandon",
        "--id",
        "fixture",
        "--head-sha",
        head,
        "--reason",
        "a different disposition",
        expected=2,
    )
    assert "already abandoned with different recorded facts" in changed_reason["error"]

    _git(git_repo, "switch", "-q", "main")
    _git(git_repo, "branch", "-D", "agent/fixture")
    cleaned = _delivery(git_repo, "verify-clean", "--id", "fixture")
    assert cleaned["state"] == "CLEAN"
    assert cleaned["cleanup"]["clean"] is True


def test_abandon_rejects_empty_reason_and_open_pr_then_accepts_closed_pr(
    git_repo: Path,
) -> None:
    _git(git_repo, "remote", "add", "origin", "https://github.com/acme/repo.git")
    started = _start(git_repo)
    head = started["head_sha"]

    empty = _delivery(
        git_repo,
        "abandon",
        "--id",
        "fixture",
        "--head-sha",
        head,
        "--reason",
        "",
        expected=2,
    )
    assert "reason must not be empty" in empty["error"]

    _delivery(
        git_repo,
        "publish",
        "--id",
        "fixture",
        "--pr",
        "17",
        "--url",
        "https://github.com/acme/repo/pull/17",
    )
    bin_dir = git_repo / "fake-bin"
    bin_dir.mkdir()
    _fake_gh(bin_dir, pr_state="OPEN")
    env = dict(os.environ)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env['PATH']}"

    open_pr = _delivery(
        git_repo,
        "abandon",
        "--id",
        "fixture",
        "--head-sha",
        head,
        "--reason",
        "superseded",
        env=env,
        expected=2,
    )
    assert "published delivery PR is not closed: OPEN" in open_pr["error"]

    _fake_gh(bin_dir, pr_state="CLOSED")
    abandoned = _delivery(
        git_repo,
        "abandon",
        "--id",
        "fixture",
        "--head-sha",
        head,
        "--reason",
        "superseded",
        env=env,
    )
    assert abandoned["state"] == "ABANDONED"
    assert abandoned["abandonment"]["closed_pull_request"]["state"] == "CLOSED"


def test_abandon_discovers_unrecorded_branch_prs(git_repo: Path) -> None:
    _git(git_repo, "remote", "add", "origin", "https://github.com/acme/repo.git")
    started = _start(git_repo)
    recorded_head = started["head_sha"]
    bin_dir = git_repo / "fake-bin"
    bin_dir.mkdir()
    env = dict(os.environ)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env['PATH']}"

    _fake_gh(bin_dir, listed_pr_state="OPEN")
    open_pr = _delivery(
        git_repo,
        "abandon",
        "--id",
        "fixture",
        "--head-sha",
        recorded_head,
        "--reason",
        "superseded",
        env=env,
        expected=2,
    )
    assert "unrecorded PR #17 is still open" in open_pr["error"]

    _fake_gh(bin_dir, listed_pr_state="MERGED")
    merged_same_head = _delivery(
        git_repo,
        "abandon",
        "--id",
        "fixture",
        "--head-sha",
        recorded_head,
        "--reason",
        "superseded",
        env=env,
        expected=2,
    )
    assert "reconcile it instead of abandoning" in merged_same_head["error"]

    (git_repo / "later.txt").write_text("later delivery\n", encoding="utf-8")
    _git(git_repo, "add", "later.txt")
    _git(git_repo, "commit", "-q", "-m", "later delivery")
    _fake_gh(bin_dir, listed_pr_state="MERGED")
    superseded = _delivery(
        git_repo,
        "abandon",
        "--id",
        "fixture",
        "--head-sha",
        recorded_head,
        "--reason",
        "superseded before later branch delivery",
        env=env,
    )

    assert superseded["state"] == "ABANDONED"
    assert superseded["abandonment"]["closed_pull_request"] is None
    assert superseded["abandonment"]["related_pull_requests"] == [
        {
            "number": 17,
            "url": "https://github.com/acme/repo/pull/17",
            "state": "MERGED",
            "head_sha": _git(git_repo, "rev-parse", "HEAD"),
        }
    ]


def test_restack_updates_ancestry_with_head_lease(git_repo: Path) -> None:
    _start(git_repo)
    (git_repo / "feature.txt").write_text("feature\n", encoding="utf-8")
    _git(git_repo, "add", "feature.txt")
    _git(git_repo, "commit", "-q", "-m", "feature")
    old_head = _git(git_repo, "rev-parse", "HEAD")
    _delivery(
        git_repo,
        "checkpoint",
        "--id",
        "fixture",
        "--command",
        "focused tests",
        "--result",
        "passed",
    )

    _git(git_repo, "switch", "-q", "main")
    _git(git_repo, "switch", "-q", "-c", "agent/parent")
    (git_repo / "parent.txt").write_text("parent\n", encoding="utf-8")
    _git(git_repo, "add", "parent.txt")
    _git(git_repo, "commit", "-q", "-m", "parent")
    _git(git_repo, "switch", "-q", "agent/fixture")
    _git(git_repo, "rebase", "agent/parent")

    restacked = _delivery(
        git_repo,
        "restack",
        "--id",
        "fixture",
        "--previous-head",
        old_head,
        "--base",
        "agent/parent",
        "--parent",
        "parent-delivery",
    )

    assert restacked["base_ref"] == "agent/parent"
    assert restacked["base_sha"] == _git(git_repo, "rev-parse", "agent/parent")
    assert restacked["head_sha"] == _git(git_repo, "rev-parse", "HEAD")
    assert restacked["parent"] == "parent-delivery"
    assert restacked["verification"]["candidate"] is None
    assert restacked["restacks"][-1]["previous_head_sha"] == old_head


def test_restack_rejects_stale_head_lease(git_repo: Path) -> None:
    _start(git_repo)

    result = _delivery(
        git_repo,
        "restack",
        "--id",
        "fixture",
        "--previous-head",
        "not-the-recorded-head",
        "--base",
        "main",
        expected=2,
    )

    assert "restack lease mismatch" in result["error"]


def test_export_patch_preserves_tracked_and_untracked_changes(
    git_repo: Path,
) -> None:
    _start(git_repo)
    (git_repo / "README.md").write_text("changed\n", encoding="utf-8")
    (git_repo / "new.txt").write_text("new\n", encoding="utf-8")
    patch = git_repo.parent / "recovery.patch"

    state = _delivery(
        git_repo,
        "export-patch",
        "--id",
        "fixture",
        "--output",
        str(patch),
    )

    content = patch.read_text(encoding="utf-8")
    assert "README.md" in content
    assert "new.txt" in content
    assert state["artifacts"][-1]["kind"] == "patch"


MERGE_SHA = "a" * 40
MOVED_HEAD = "f" * 40


def _fake_gh(
    bin_dir: Path,
    *,
    pending: bool = False,
    commit_count: int = 2,
    pr_state: str = "OPEN",
    listed_pr_state: str | None = None,
    merge_sha: str | None = None,
    merged_head: str | None = None,
    mergeable_sequence: list[str] | None = None,
    pr_overrides: dict[int, dict] | None = None,
) -> Path:
    """Write a `gh` stub answering `pr view`, `repo view`, and `pr list`.

    `pr_state`/`merge_sha`/`merged_head` shape the default PR; `pr_overrides`
    patches individual PR numbers so one stub can answer for several records;
    `mergeable_sequence` replays one `mergeable` value per `pr view` call
    (the last value repeats) to imitate GitHub's asynchronous recompute.
    """

    check = (
        '{"name":"Tests","status":"IN_PROGRESS","conclusion":""}'
        if pending
        else '{"name":"Tests","status":"COMPLETED","conclusion":"SUCCESS"}'
    )
    counter = bin_dir / "mergeable-calls"
    if counter.exists():
        counter.unlink()
    script = bin_dir / "gh"
    script.write_text(
        f"""#!/usr/bin/env python3
import json
import sys
from pathlib import Path
args = sys.argv[1:]
HEAD = {_git(bin_dir.parent, 'rev-parse', 'HEAD')!r}
OVERRIDES = { {str(k): v for k, v in (pr_overrides or {}).items()}!r}
SEQUENCE = {mergeable_sequence!r}
if args[:2] == ["pr", "view"]:
    number = int(args[2])
    merged = {pr_state!r} == "MERGED"
    fact = {{
        "number": number,
        "url": f"https://github.com/acme/repo/pull/{{number}}",
        "state": {pr_state!r},
        "isDraft": False,
        # Real gh reports UNKNOWN for both fields once a PR is merged.
        "mergeable": "UNKNOWN" if merged else "MERGEABLE",
        "mergeStateStatus": "UNKNOWN" if merged else "CLEAN",
        "headRefName": "agent/fixture",
        "headRefOid": {merged_head!r} or HEAD,
        "baseRefName": "main",
        "statusCheckRollup": [{check}],
        "commits": [{{"oid": str(index)}} for index in range({commit_count})],
        "mergeCommit": {{"oid": {merge_sha!r}}} if {merge_sha!r} else None,
        "mergedAt": "2026-09-12T03:00:29Z" if merged else None,
        "mergedBy": {{"login": "integrator"}} if merged else None,
    }}
    fact.update(OVERRIDES.get(str(number), {{}}))
    if SEQUENCE:
        counter = Path(__file__).with_name("mergeable-calls")
        calls = int(counter.read_text()) if counter.exists() else 0
        counter.write_text(str(calls + 1))
        fact["mergeable"] = SEQUENCE[min(calls, len(SEQUENCE) - 1)]
    print(json.dumps(fact))
elif args[:2] == ["repo", "view"]:
    print(json.dumps({{
        "mergeCommitAllowed": True,
        "rebaseMergeAllowed": True,
        "squashMergeAllowed": True,
    }}))
elif args[:2] == ["pr", "list"]:
    if "--head" in args and {listed_pr_state!r} is not None:
        print(json.dumps([{{
            "number": 17,
            "url": "https://github.com/acme/repo/pull/17",
            "state": {listed_pr_state!r},
            "headRefOid": HEAD,
        }}]))
    else:
        print("[]")
else:
    print("unsupported", file=sys.stderr)
    sys.exit(1)
""",
        encoding="utf-8",
    )
    script.chmod(0o755)
    return script


def _published_fixture(git_repo: Path, *, candidate: bool = True) -> None:
    _git(git_repo, "remote", "add", "origin", "https://github.com/acme/repo.git")
    _start(git_repo)
    if candidate:
        _delivery(
            git_repo,
            "candidate",
            "--id",
            "fixture",
            "--command",
            "full CI",
            "--result",
            "passed",
        )
    _delivery(
        git_repo,
        "publish",
        "--id",
        "fixture",
        "--pr",
        "17",
        "--url",
        "https://github.com/acme/repo/pull/17",
    )


def _fake_env(git_repo: Path, **gh: object) -> dict[str, str]:
    bin_dir = git_repo / "fake-bin"
    bin_dir.mkdir(exist_ok=True)
    _fake_gh(bin_dir, **gh)  # type: ignore[arg-type]
    env = dict(os.environ)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env['PATH']}"
    return env


def test_merge_plan_pending_checks_block_only_in_gate_mode(
    git_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The exact-head candidate is the gate; hosted checks are the receipt.

    Observed at the far side of the controller: the emitted merge command and
    the plan's own record of what was still running.
    """
    _published_fixture(git_repo)
    env = _fake_env(git_repo, pending=True)
    head = _git(git_repo, "rev-parse", "HEAD")

    blocked = _delivery(
        git_repo,
        "merge-plan",
        "--id",
        "fixture",
        "--pr",
        "17",
        "--strategy",
        "rebase",
        "--checks",
        "gate",
        env=env,
        expected=2,
    )
    assert "pending" in blocked["error"]

    plan = _delivery(
        git_repo,
        "merge-plan",
        "--id",
        "fixture",
        "--pr",
        "17",
        "--strategy",
        "rebase",
        env=env,
    )
    assert plan["checks_mode"] == "receipt"
    assert plan["pending_checks"] == ["Tests"]
    assert plan["auto_merge"] is False
    assert plan["command"] == [
        "gh", "pr", "merge", "17", "--rebase", "--match-head-commit", head,
    ]


def test_merge_plan_receipt_mode_still_requires_the_exact_head_candidate(
    git_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _published_fixture(git_repo, candidate=False)
    env = _fake_env(git_repo, pending=True)

    refused = _delivery(
        git_repo,
        "merge-plan",
        "--id",
        "fixture",
        "--pr",
        "17",
        "--strategy",
        "rebase",
        env=env,
        expected=2,
    )
    assert "no candidate verification" in refused["error"]


def test_merge_plan_refuses_a_failed_check_in_receipt_mode(
    git_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _published_fixture(git_repo)
    failed = [{"name": "Tests", "status": "COMPLETED", "conclusion": "FAILURE"}]
    env = _fake_env(git_repo, pr_overrides={17: {"statusCheckRollup": failed}})

    refused = _delivery(
        git_repo,
        "merge-plan",
        "--id",
        "fixture",
        "--pr",
        "17",
        "--strategy",
        "rebase",
        env=env,
        expected=2,
    )
    assert "checks failed: Tests" in refused["error"]


def test_merge_plan_queues_auto_merge_when_protection_blocks(
    git_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Branch protection is honoured, never bypassed: BLOCKED → auto-merge."""
    _published_fixture(git_repo)
    env = _fake_env(
        git_repo, pending=True, pr_overrides={17: {"mergeStateStatus": "BLOCKED"}}
    )
    head = _git(git_repo, "rev-parse", "HEAD")

    plan = _delivery(
        git_repo,
        "merge-plan",
        "--id",
        "fixture",
        "--pr",
        "17",
        "--strategy",
        "squash",
        env=env,
    )
    assert plan["auto_merge"] is True
    assert plan["command"] == [
        "gh", "pr", "merge", "17", "--squash", "--auto",
        "--match-head-commit", head,
    ]
    assert "--admin" not in plan["command"]


def test_merge_plan_locks_exact_head_and_refuses_ambiguous_auto(
    git_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _published_fixture(git_repo)
    env = _fake_env(git_repo, pending=False)

    ambiguous = _delivery(
        git_repo,
        "merge-plan",
        "--id",
        "fixture",
        "--pr",
        "17",
        env=env,
        expected=2,
    )
    assert "ambiguous for a multi-commit PR" in ambiguous["error"]

    plan = _delivery(
        git_repo,
        "merge-plan",
        "--id",
        "fixture",
        "--pr",
        "17",
        "--strategy",
        "rebase",
        env=env,
    )
    assert plan["strategy"] == "rebase"
    assert plan["pending_checks"] == []
    assert plan["head_sha"] == _git(git_repo, "rev-parse", "HEAD")
    assert plan["command"][-2:] == ["--match-head-commit", plan["head_sha"]]


def test_merge_plan_auto_prefers_rebase_for_one_verified_commit(
    git_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _git(git_repo, "remote", "add", "origin", "https://github.com/acme/repo.git")
    _start(git_repo)
    _delivery(
        git_repo,
        "candidate",
        "--id",
        "fixture",
        "--command",
        "full CI",
        "--result",
        "passed",
    )
    _delivery(
        git_repo,
        "publish",
        "--id",
        "fixture",
        "--pr",
        "17",
        "--url",
        "https://github.com/acme/repo/pull/17",
    )
    bin_dir = git_repo / "fake-bin"
    bin_dir.mkdir()
    _fake_gh(bin_dir, commit_count=1)
    env = dict(os.environ)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env['PATH']}"

    plan = _delivery(
        git_repo,
        "merge-plan",
        "--id",
        "fixture",
        "--pr",
        "17",
        env=env,
    )

    assert plan["strategy"] == "rebase"
    assert "single verified commit" in plan["reason"]
