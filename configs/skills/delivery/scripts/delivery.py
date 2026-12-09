#!/usr/bin/env python3
"""Resumable Clade Git delivery controller.

The controller persists delivery facts under Git's common directory so state
survives worktree, process, and agent-runtime changes without modifying the
target repository. External publication and integration remain explicit
actions; this tool records and validates them instead of inventing authority.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

import git_context
from delivery_forge import (
    DeliveryError,
    check_rollup,
    gh_children,
    gh_methods,
    gh_pr,
    gh_prs_by_head,
    merge_record_from_pr,
    pr_abandonment_fact,
    run_command,
    settle_mergeability,
    utc_now as _now,
)

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows fallback
    fcntl = None  # type: ignore[assignment]


SCHEMA_VERSION = "clade.delivery/v1"
STATES = (
    "START",
    "BUILD",
    "CHECKPOINT",
    "PUBLISHED",
    "READY",
    "MERGED",
    "CLEAN",
    "BLOCKED",
    "ABANDONED",
)
TERMINAL_STATES = {"CLEAN", "ABANDONED"}
# States from which a forge-confirmed merge may still be recorded. MERGED is
# excluded (idempotent re-record is handled separately) and so are the
# terminal states; BLOCKED is included because a block is a pause, not a
# disposition.
MERGE_RECORDABLE_STATES = {"BUILD", "CHECKPOINT", "PUBLISHED", "READY", "BLOCKED"}
# GitHub computes `mergeable` asynchronously and reports UNKNOWN until it has;
# `ready` re-queries with backoff for this many seconds before failing.
DEFAULT_MERGEABLE_TIMEOUT = 45.0
SAFE_ID = re.compile(r"[^A-Za-z0-9._-]+")
# A tracker issue the delivery works on: a team or project key and a number
# (Linear and Jira, ABC-123) or a GitHub issue (#123). /create-pr writes it
# after the tracker's own magic word, so the forge links and closes it.
ISSUE_KEY = re.compile(r"(?:[A-Z][A-Z0-9_]{0,9}-|#)[1-9][0-9]{0,8}")
AUTHORITY_VALUES = {"pending", "task-request", "repository-policy"}


def _git(root: Path, *args: str, check: bool = False) -> subprocess.CompletedProcess[str]:
    return run_command(["git", *args], cwd=root, check=check)


def _root(repo: Path) -> Path:
    result = _git(repo, "rev-parse", "--show-toplevel")
    if result.returncode != 0:
        raise DeliveryError(f"not a Git repository: {repo}")
    return Path(result.stdout.strip()).resolve()


def _common_dir(root: Path) -> Path:
    result = _git(
        root,
        "rev-parse",
        "--path-format=absolute",
        "--git-common-dir",
        check=True,
    )
    return Path(result.stdout.strip())


def _state_dir(root: Path) -> Path:
    return _common_dir(root) / "clade" / "deliveries"


def _issue_key(value: str | None) -> str | None:
    if value is None:
        return None
    key = value.strip().upper()
    if not ISSUE_KEY.fullmatch(key):
        raise DeliveryError(
            f"--issue must be a tracker key like ABC-123 or #123, not {value!r}"
        )
    return key


def _safe_id(value: str) -> str:
    candidate = SAFE_ID.sub("-", value.strip()).strip("-")
    if not candidate or candidate in {".", ".."}:
        raise DeliveryError("delivery id must contain a letter or number")
    return candidate[:120]


def _state_path(root: Path, delivery_id: str) -> Path:
    return _state_dir(root) / f"{_safe_id(delivery_id)}.json"


@contextmanager
def _locked_state_dir(root: Path) -> Iterator[Path]:
    directory = _state_dir(root)
    directory.mkdir(parents=True, exist_ok=True)
    lock_path = directory / ".lock"
    with lock_path.open("a+", encoding="utf-8") as lock:
        if fcntl is not None:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        try:
            yield directory
        finally:
            if fcntl is not None:
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def _read_state(root: Path, delivery_id: str) -> dict[str, Any]:
    path = _state_path(root, delivery_id)
    if not path.is_file():
        raise DeliveryError(f"delivery does not exist: {delivery_id}")
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise DeliveryError(f"delivery state is unreadable: {path}: {exc}") from exc
    if state.get("schema_version") != SCHEMA_VERSION:
        raise DeliveryError(
            f"unsupported delivery schema: {state.get('schema_version')!r}"
        )
    return state


def _write_state(root: Path, state: dict[str, Any]) -> None:
    path = _state_path(root, state["delivery_id"])
    state["updated_at"] = _now()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        dir=path.parent,
        text=True,
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as tmp:
            json.dump(state, tmp, ensure_ascii=False, indent=2, sort_keys=True)
            tmp.write("\n")
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp_name, path)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)


def _head(root: Path) -> str:
    return _git(root, "rev-parse", "HEAD", check=True).stdout.strip()


def _branch(root: Path) -> str | None:
    result = _git(root, "symbolic-ref", "--quiet", "--short", "HEAD")
    return result.stdout.strip() if result.returncode == 0 else None


def _verify_delivery_checkout(root: Path, state: dict[str, Any]) -> str:
    current = _branch(root)
    expected = state.get("branch")
    if expected and current != expected:
        raise DeliveryError(
            f"delivery {state['delivery_id']} owns {expected!r}, "
            f"but current branch is {current!r}"
        )
    return _head(root)


def _active_branch_lease(
    root: Path,
    branch: str,
    *,
    excluding: str | None = None,
) -> dict[str, Any] | None:
    directory = _state_dir(root)
    if not directory.is_dir():
        return None
    for path in directory.glob("*.json"):
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if (
            state.get("delivery_id") != excluding
            and state.get("branch") == branch
            and state.get("state") not in TERMINAL_STATES
        ):
            return state
    return None


def _evidence(command: str, result: str, sha: str) -> dict[str, str]:
    return {
        "command": command,
        "result": result,
        "head_sha": sha,
        "recorded_at": _now(),
    }


def _delivery_evidence_projection(state: dict[str, Any]) -> dict[str, Any]:
    """Return stable, secret-free delivery fields for an EvidenceBundle."""

    return {
        "schema_version": "clade.delivery-evidence/v1",
        "attempt_id": state.get("attempt_id"),
        "task_ref": state.get("task_ref"),
        "issue": state.get("issue"),
        "delivery_id": state["delivery_id"],
        "state": state["state"],
        "base": {"ref": state.get("base_ref"), "sha": state.get("base_sha")},
        "head": {"branch": state.get("branch"), "sha": state.get("head_sha")},
        "candidate": state.get("verification", {}).get("candidate"),
        "pull_request": state.get("pull_request"),
        "ready": state.get("ready"),
        "merge": state.get("merge"),
        "abandonment": state.get("abandonment"),
        "cleanup": state.get("cleanup"),
        "updated_at": state.get("updated_at"),
    }


def _invalidate_candidate(state: dict[str, Any], head_sha: str) -> None:
    candidate = state.get("verification", {}).get("candidate")
    if candidate and candidate.get("head_sha") != head_sha:
        state["verification"]["candidate"] = None
        state["ready"] = None
        if state["state"] == "READY":
            state["state"] = "BUILD"


def cmd_context(args: argparse.Namespace) -> dict[str, Any]:
    profile = git_context.probe(
        args.repo.resolve(),
        runtime=args.runtime,
        surface=args.surface,
        task_source=args.task_source,
    )
    if not profile.get("repository", {}).get("present"):
        raise DeliveryError("not a Git repository")
    return profile


def cmd_start(args: argparse.Namespace) -> dict[str, Any]:
    root = _root(args.repo.resolve())
    profile = git_context.probe(
        root,
        runtime=args.runtime,
        surface=args.surface,
        task_source=args.task_source,
    )
    repository = profile["repository"]
    if repository["dirty"] and not args.allow_dirty:
        raise DeliveryError(
            "refusing to start delivery with unrelated dirty files; "
            "preserve or disposition them first"
        )

    task_ref_values = (args.project_id, args.task_id, args.session_id)
    if any(value is not None for value in task_ref_values) and not all(
        value is not None for value in task_ref_values
    ):
        raise DeliveryError(
            "--project-id, --task-id, and --session-id must be provided together"
        )
    task_ref = (
        {
            "project_id": _safe_id(args.project_id),
            "task_id": _safe_id(args.task_id),
            "session_id": _safe_id(args.session_id),
        }
        if all(value is not None for value in task_ref_values)
        else None
    )
    issue = _issue_key(args.issue)
    delivery_id = _safe_id(args.id or f"delivery-{uuid.uuid4().hex[:12]}")
    path = _state_path(root, delivery_id)
    requested_branch = args.branch or repository["current_branch"]
    current = repository["current_branch"]
    default_branch = repository["default_branch"]
    base_ref = args.base or (
        f"{repository['remote']}/{default_branch}"
        if repository["remote"] and default_branch
        else default_branch
    )
    if args.create_branch:
        if not requested_branch:
            raise DeliveryError("--create-branch requires --branch")
        if current and default_branch and current != default_branch and not args.parent:
            raise DeliveryError(
                f"current branch {current!r} is not default {default_branch!r}; "
                "record --parent for a stack instead of creating accidental ancestry"
            )
        if not base_ref:
            raise DeliveryError("cannot resolve a base; pass --base explicitly")
        if _git(
            root,
            "show-ref",
            "--verify",
            "--quiet",
            f"refs/heads/{requested_branch}",
        ).returncode == 0:
            raise DeliveryError(f"branch already exists: {requested_branch}")
        _git(root, "switch", "-c", requested_branch, base_ref, check=True)
        current = requested_branch
    elif requested_branch and requested_branch != current:
        raise DeliveryError(
            f"requested branch {requested_branch!r} is not checked out; "
            "use --create-branch or switch explicitly"
        )

    if requested_branch:
        lease = _active_branch_lease(root, requested_branch, excluding=delivery_id)
        if lease:
            raise DeliveryError(
                f"branch {requested_branch!r} is owned by active delivery "
                f"{lease.get('delivery_id')!r}"
            )
    if not base_ref:
        base_ref = "HEAD"
    base_sha = _git(root, "rev-parse", base_ref, check=True).stdout.strip()
    now = _now()
    state = {
        "schema_version": SCHEMA_VERSION,
        "delivery_id": delivery_id,
        "attempt_id": _safe_id(args.attempt_id) if args.attempt_id else None,
        "task_ref": task_ref,
        "issue": issue,
        "task_source": args.task_source,
        "owner": args.owner,
        "runtime": args.runtime,
        "surface": args.surface,
        "repository_root": str(root),
        "forge": repository["forge"],
        "remote": repository["remote"],
        "default_branch": default_branch,
        "base_ref": base_ref,
        "base_sha": base_sha,
        "parent": args.parent,
        "branch": current,
        "detached_ref": None,
        "head_sha": _head(root),
        "state": "BUILD",
        "published": False,
        "pull_request": None,
        "verification": {"checkpoints": [], "candidate": None},
        "restacks": [],
        "authorization": {
            "push": args.push_authority,
            "open_pr": args.pr_authority,
            "merge": args.merge_authority,
            "delete_remote_branch": args.delete_authority,
        },
        "ready": None,
        "merge": None,
        "abandonment": None,
        "cleanup": None,
        "artifacts": [],
        "created_at": now,
        "updated_at": now,
    }
    with _locked_state_dir(root):
        if path.exists():
            existing = _read_state(root, delivery_id)
            immutable = (
                "branch", "base_sha", "owner", "repository_root", "attempt_id",
                "task_ref", "issue",
            )
            if all(existing.get(key) == state.get(key) for key in immutable):
                return existing
            raise DeliveryError(f"delivery id already exists with different facts: {delivery_id}")
        _write_state(root, state)
    return state


def cmd_show(args: argparse.Namespace) -> dict[str, Any]:
    root = _root(args.repo.resolve())
    return _read_state(root, args.id)


def cmd_evidence(args: argparse.Namespace) -> dict[str, Any]:
    root = _root(args.repo.resolve())
    return _delivery_evidence_projection(_read_state(root, args.id))


def cmd_authorize(args: argparse.Namespace) -> dict[str, Any]:
    """Record authority granted after a delivery was started."""
    root = _root(args.repo.resolve())
    requested = {
        "push": args.push,
        "open_pr": args.open_pr,
        "merge": args.merge,
        "delete_remote_branch": args.delete_remote_branch,
    }
    changes = {key: value for key, value in requested.items() if value is not None}
    if not changes:
        raise DeliveryError("authorize requires at least one authority update")

    with _locked_state_dir(root):
        state = _read_state(root, args.id)
        if state.get("state") in TERMINAL_STATES:
            raise DeliveryError(
                f"cannot update authority for terminal delivery state {state['state']}"
            )
        previous = dict(state["authorization"])
        for action, authority in changes.items():
            current = previous.get(action, "pending")
            # A value outside AUTHORITY_VALUES was recorded before start
            # validated its flags. It authorizes nothing, so it fills like pending.
            if current in AUTHORITY_VALUES - {"pending"} and current != authority:
                raise DeliveryError(
                    f"refusing to replace existing {action} authority "
                    f"{current!r} with {authority!r}"
                )
            state["authorization"][action] = authority
        state.setdefault("authorization_history", []).append(
            {
                "previous": previous,
                "updated": changes,
                "recorded_at": _now(),
            }
        )
        _write_state(root, state)
    return state


def cmd_list(args: argparse.Namespace) -> dict[str, Any]:
    root = _root(args.repo.resolve())
    directory = _state_dir(root)
    deliveries: list[dict[str, Any]] = []
    if directory.is_dir():
        for path in sorted(directory.glob("*.json")):
            try:
                state = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if args.all or state.get("state") not in TERMINAL_STATES:
                deliveries.append(state)
    return {"schema_version": SCHEMA_VERSION, "deliveries": deliveries}


def cmd_checkpoint(args: argparse.Namespace) -> dict[str, Any]:
    root = _root(args.repo.resolve())
    with _locked_state_dir(root):
        state = _read_state(root, args.id)
        sha = _verify_delivery_checkout(root, state)
        record = _evidence(args.command, args.result, sha)
        checkpoints = state["verification"]["checkpoints"]
        if not any(
            item["head_sha"] == sha
            and item["command"] == args.command
            and item["result"] == args.result
            for item in checkpoints
        ):
            checkpoints.append(record)
        state["head_sha"] = sha
        state["state"] = "CHECKPOINT"
        _invalidate_candidate(state, sha)
        _write_state(root, state)
    return state


def cmd_candidate(args: argparse.Namespace) -> dict[str, Any]:
    root = _root(args.repo.resolve())
    with _locked_state_dir(root):
        state = _read_state(root, args.id)
        sha = _verify_delivery_checkout(root, state)
        if args.head_sha and args.head_sha != sha:
            raise DeliveryError(
                f"candidate SHA mismatch: expected {args.head_sha}, checkout is {sha}"
            )
        base_sha = _git(root, "rev-parse", state["base_ref"], check=True).stdout.strip()
        candidate = {
            **_evidence(args.command, args.result, sha),
            "base_ref": state["base_ref"],
            "base_sha": base_sha,
        }
        state["head_sha"] = sha
        state["base_sha"] = base_sha
        state["verification"]["candidate"] = candidate
        # A published delivery stays PUBLISHED: new evidence for a re-verified
        # head does not un-publish the PR. `restack` already keeps the same
        # invariant; dropping to BUILD here left merged deliveries stranded
        # (see cmd_merged). `pull_request.head_sha` still names the head at
        # the last `publish`, so a stale PR record remains visible.
        state["state"] = "PUBLISHED" if state.get("published") else "BUILD"
        _write_state(root, state)
    return state


def cmd_restack(args: argparse.Namespace) -> dict[str, Any]:
    """Record verified new ancestry after an owned rebase/restack."""

    root = _root(args.repo.resolve())
    if _git(root, "status", "--porcelain=v1").stdout.strip():
        raise DeliveryError("refusing to record restack with a dirty working tree")
    with _locked_state_dir(root):
        state = _read_state(root, args.id)
        sha = _verify_delivery_checkout(root, state)
        previous = state.get("head_sha")
        if args.previous_head != previous:
            raise DeliveryError(
                f"restack lease mismatch: expected recorded head {previous}, "
                f"received {args.previous_head}"
            )
        base_sha = _git(root, "rev-parse", args.base, check=True).stdout.strip()
        if _git(
            root,
            "merge-base",
            "--is-ancestor",
            base_sha,
            sha,
        ).returncode != 0:
            raise DeliveryError(
                f"new base {args.base!r} ({base_sha}) is not an ancestor of HEAD {sha}"
            )
        if state.get("published") and not args.pr_base_updated:
            raise DeliveryError(
                "published delivery requires --pr-base-updated after retargeting "
                "the pull request"
            )
        restacks = state.setdefault("restacks", [])
        restacks.append(
            {
                "previous_head_sha": previous,
                "head_sha": sha,
                "previous_base_ref": state.get("base_ref"),
                "previous_base_sha": state.get("base_sha"),
                "base_ref": args.base,
                "base_sha": base_sha,
                "parent": args.parent,
                "recorded_at": _now(),
            }
        )
        state["head_sha"] = sha
        state["base_ref"] = args.base
        state["base_sha"] = base_sha
        state["parent"] = args.parent
        state["verification"]["candidate"] = None
        if state.get("pull_request") and args.pr_base_updated:
            state["pull_request"]["base"] = args.pr_base or args.base
            state["pull_request"]["head_sha"] = sha
        state["state"] = "PUBLISHED" if state.get("published") else "BUILD"
        _write_state(root, state)
    return state


def cmd_publish(args: argparse.Namespace) -> dict[str, Any]:
    root = _root(args.repo.resolve())
    with _locked_state_dir(root):
        state = _read_state(root, args.id)
        sha = _verify_delivery_checkout(root, state)
        authority = state["authorization"].get("open_pr")
        if args.pr and authority not in {"task-request", "repository-policy"}:
            raise DeliveryError(
                "PR publication is not authorized in delivery state; "
                "record task-request or repository-policy at START"
            )
        if args.head_sha and args.head_sha != sha:
            raise DeliveryError(
                f"published SHA mismatch: expected {args.head_sha}, checkout is {sha}"
            )
        _invalidate_candidate(state, sha)
        state["head_sha"] = sha
        state["published"] = True
        state["pull_request"] = {
            "number": args.pr,
            "url": args.url,
            "head_sha": sha,
            "base": args.base or state["default_branch"],
            "draft": args.draft,
        }
        state["state"] = "PUBLISHED"
        _write_state(root, state)
    return state


def cmd_merge_plan(args: argparse.Namespace) -> dict[str, Any]:
    root = _root(args.repo.resolve())
    state = _read_state(root, args.id)
    if state["authorization"].get("merge") not in {
        "task-request",
        "repository-policy",
    }:
        raise DeliveryError("merge is not authorized in delivery state")
    if state.get("forge") != "github":
        raise DeliveryError("GitHub merge adapter is unavailable for this delivery")
    pr_number = str(args.pr or (state.get("pull_request") or {}).get("number") or "")
    if not pr_number:
        raise DeliveryError("delivery has no PR; pass --pr")

    pr = gh_pr(root, pr_number)
    if str(pr.get("state")).upper() != "OPEN":
        raise DeliveryError(f"PR is not open: {pr.get('state')}")
    timeout = getattr(args, "mergeable_timeout", DEFAULT_MERGEABLE_TIMEOUT)
    pr, mergeability_queries = settle_mergeability(
        root, pr_number, pr, timeout=timeout
    )
    # The re-query may have observed a state change (merged or closed while
    # waiting), so the open check runs again on the settled snapshot.
    if str(pr.get("state")).upper() != "OPEN":
        raise DeliveryError(f"PR is not open: {pr.get('state')}")
    if pr.get("isDraft"):
        raise DeliveryError("PR is still draft")
    mergeable = str(pr.get("mergeable") or "").upper()
    if mergeable == "UNKNOWN":
        raise DeliveryError(
            "PR mergeability is still UNKNOWN after "
            f"{mergeability_queries} queries over {timeout:g}s; GitHub computes "
            "it asynchronously — retry ready shortly or raise --mergeable-timeout"
        )
    if mergeable != "MERGEABLE":
        raise DeliveryError(f"PR is not mergeable: {pr.get('mergeable')}")
    pending, failing = check_rollup(pr.get("statusCheckRollup") or [])
    if failing:
        raise DeliveryError(f"checks failed: {', '.join(failing)}")
    candidate = state.get("verification", {}).get("candidate")
    if not candidate:
        raise DeliveryError("no candidate verification is recorded")
    if candidate.get("head_sha") != pr.get("headRefOid"):
        raise DeliveryError(
            "candidate evidence is stale: "
            f"{candidate.get('head_sha')} != PR head {pr.get('headRefOid')}"
        )
    # The exact-head candidate IS the gate: Clade's stated policy is that the
    # full local run gates and hosted CI is the receipt (configs/CLAUDE.md, "CI
    # — run it on hardware you already own"). Waiting on every hosted check
    # contradicted that and the owner's standing "不要等，直接合并". A FAILED
    # check still refuses — a red receipt on this head is a defect to fix, not
    # a formality. Branch protection is never bypassed: a BLOCKED PR (required
    # checks or reviews outstanding) gets GitHub auto-merge, which lands only
    # once protection is satisfied. `--checks gate` restores waiting.
    checks_mode = getattr(args, "checks", "receipt")
    if pending and checks_mode == "gate":
        raise DeliveryError(f"checks are pending: {', '.join(pending)}")
    auto_merge = str(pr.get("mergeStateStatus") or "").upper() == "BLOCKED"

    methods = gh_methods(root)
    children = gh_children(root, pr["headRefName"])
    requested = args.strategy
    if children:
        if requested in {"squash", "rebase"}:
            raise DeliveryError(
                f"live child PRs depend on {pr['headRefName']!r}; "
                f"{requested} would rewrite their parent ancestry"
            )
        if "merge" not in methods:
            raise DeliveryError(
                "live child PRs depend on this head and merge commits are disabled; "
                "restack every child before rewriting parent ancestry"
            )
        strategy = "merge"
        reason = "preserve ancestry for live child PRs"
    elif requested != "auto":
        if requested not in methods:
            raise DeliveryError(
                f"requested merge strategy {requested!r} is disabled; "
                f"allowed: {', '.join(methods) or 'none'}"
            )
        strategy = requested
        reason = "explicit strategy allowed by repository policy"
    elif len(pr.get("commits") or []) == 1 and methods:
        for method in ("rebase", "squash", "merge"):
            if method in methods:
                strategy = method
                break
        reason = (
            "single verified commit; preserve it linearly when repository policy permits"
        )
    elif len(methods) == 1:
        strategy = methods[0]
        reason = "repository policy exposes only one merge method"
    elif methods:
        raise DeliveryError(
            "auto strategy is ambiguous for a multi-commit PR: inspect whether "
            "the commits are curated mainline units, disposable checkpoints, or "
            "topology that must remain visible, then pass --strategy explicitly"
        )
    else:
        raise DeliveryError("repository exposes no supported merge strategy")

    return {
        "schema_version": SCHEMA_VERSION,
        "delivery_id": state["delivery_id"],
        "pr": pr["number"],
        "url": pr["url"],
        "base": pr["baseRefName"],
        "head": pr["headRefName"],
        "head_sha": pr["headRefOid"],
        "strategy": strategy,
        "reason": reason,
        "children": children,
        "mergeability_queries": mergeability_queries,
        "checks_mode": checks_mode,
        "pending_checks": pending,
        "auto_merge": auto_merge,
        "command": [
            "gh",
            "pr",
            "merge",
            str(pr["number"]),
            f"--{strategy}",
            *(["--auto"] if auto_merge else []),
            "--match-head-commit",
            pr["headRefOid"],
        ],
    }


def cmd_ready(args: argparse.Namespace) -> dict[str, Any]:
    root = _root(args.repo.resolve())
    current = _read_state(root, args.id).get("state")
    if current == "MERGED" or current in TERMINAL_STATES:
        raise DeliveryError(f"cannot lock READY from delivery state {current}")
    plan = cmd_merge_plan(args)
    with _locked_state_dir(root):
        state = _read_state(root, args.id)
        # The plan may have waited on mergeability; re-check under the lock
        # so a merge or abandonment recorded meanwhile is not overwritten.
        if state["state"] == "MERGED" or state["state"] in TERMINAL_STATES:
            raise DeliveryError(
                f"delivery moved to {state['state']} during merge planning"
            )
        state["state"] = "READY"
        state["ready"] = {**plan, "recorded_at": _now()}
        _write_state(root, state)
    return state


# ─── Forge-confirmed merge recording ─────────────────────────────────────────
#
# `ready` is the pre-merge gate and stays strict: open PR, MERGEABLE, green
# checks, candidate evidence for the exact head. But a merge can land without
# that lock — an out-of-band `gh pr merge`, a crash between the merge and
# `merged`, a lock taken at an older head — and the forge's verdict is exactly
# the kind of external fact this controller exists to record. The helpers
# below accept a merge only when the forge confirms it and record what the
# evidence did NOT cover (`ready_skipped`, `candidate_stale`) instead of
# refusing forever or silently equating heads.


def _pr_number(state: dict[str, Any], override: Any = None) -> str | None:
    number = override or (state.get("pull_request") or {}).get("number")
    return str(number) if number else None


def _existing_merge(state: dict[str, Any], merge_sha: str | None) -> bool:
    """True when the same merge is already recorded; raise on a conflict."""

    current = state.get("state")
    if current in TERMINAL_STATES:
        raise DeliveryError(
            f"cannot record a merge for terminal delivery state {current}"
        )
    if current != "MERGED":
        return False
    recorded = (state.get("merge") or {}).get("merge_sha")
    if merge_sha is None or recorded == merge_sha:
        return True
    raise DeliveryError(
        f"delivery is already merged with a different merge SHA: {recorded}"
    )


def _record_merge(
    root: Path,
    initial: dict[str, Any],
    merge: dict[str, Any],
) -> dict[str, Any]:
    """Write MERGED under the lock unless the record moved during forge I/O."""

    with _locked_state_dir(root):
        state = _read_state(root, initial["delivery_id"])
        if state.get("updated_at") != initial.get("updated_at"):
            raise DeliveryError(
                "delivery changed during forge verification; retry merged"
            )
        state["state"] = "MERGED"
        state["merge"] = merge
        _write_state(root, state)
    return state


def cmd_merged(args: argparse.Namespace) -> dict[str, Any]:
    root = _root(args.repo.resolve())
    initial = _read_state(root, args.id)
    if _existing_merge(initial, args.merge_sha):
        return initial

    ready = initial.get("ready")
    if ready and args.head_sha in (None, ready.get("head_sha")):
        # Locked path: READY named this head and the integrator reports the
        # landed SHA. Unchanged from before the forge-backed path existed.
        merge = {
            "strategy": args.strategy or ready["strategy"],
            "head_sha": ready["head_sha"],
            "merge_sha": args.merge_sha,
            "merged_at": _now(),
        }
        return _record_merge(root, initial, merge)

    # No usable lock: only the forge can confirm this merge.
    if initial.get("state") not in MERGE_RECORDABLE_STATES:
        raise DeliveryError(
            f"cannot record a merge from delivery state {initial.get('state')!r}"
        )
    if initial.get("forge") != "github":
        raise DeliveryError(
            "delivery was not READY and no supported forge can confirm the merge"
        )
    pr_number = _pr_number(initial, args.pr)
    if not pr_number:
        raise DeliveryError(
            "delivery was not READY and has no PR to confirm the merge; pass --pr"
        )
    pr = gh_pr(root, pr_number)
    merge = merge_record_from_pr(
        root,
        initial,
        pr,
        merge_sha=args.merge_sha,
        head_sha=args.head_sha,
        strategy=args.strategy,
    )
    return _record_merge(root, initial, merge)


def _reconcile_plan(
    root: Path,
    state: dict[str, Any],
    *,
    pr_override: Any = None,
    strategy: str | None = None,
    discover: bool = True,
) -> dict[str, Any]:
    """Decide what a forge-backed reconcile would do to one record.

    Returns ``{"action": "merge" | "skip" | "error", "reason": ..., "merge":
    record-or-None}``. Open PRs are always a skip; closed-unmerged PRs are a
    skip that names `abandon`, because dispositioning work is an explicit,
    reasoned transition and not something a sweep should invent. With
    ``discover`` false a record without a PR number is skipped instead of
    searched for by branch (the `--all` sweep, which must stay cheap).
    """

    item: dict[str, Any] = {
        "delivery_id": state.get("delivery_id"),
        "state": state.get("state"),
        "pr": _pr_number(state, pr_override),
        "action": "skip",
        "reason": None,
        "merge": None,
    }
    current = state.get("state")
    if current in TERMINAL_STATES:
        item["reason"] = f"terminal state {current}"
        return item
    if current == "MERGED":
        item["reason"] = "already merged"
        return item
    if current not in MERGE_RECORDABLE_STATES:
        item["reason"] = f"state {current!r} cannot record a merge"
        return item
    if state.get("forge") != "github":
        item["reason"] = "no supported forge adapter"
        return item

    try:
        pr_number = item["pr"]
        if not pr_number and not discover:
            item["reason"] = "no recorded PR (reconcile --id discovers one by branch)"
            return item
        if not pr_number:
            # No recorded PR: adopt only a merged PR at the exact recorded head,
            # the same lease `abandon` honours. A merged PR at a later head is
            # reported, not adopted — name it with `merged --pr` to be explicit.
            branch = state.get("branch")
            recorded_head = state.get("head_sha")
            if not branch:
                item["reason"] = "no recorded PR and no branch to discover one"
                return item
            later: list[Any] = []
            for found in gh_prs_by_head(root, branch):
                if str(found.get("state") or "").upper() != "MERGED":
                    continue
                if found.get("headRefOid") == recorded_head:
                    pr_number = str(found.get("number"))
                    break
                later.append(found.get("number"))
            if not pr_number:
                item["reason"] = (
                    "no recorded PR and no merged PR at the recorded head"
                    + (
                        f"; merged PRs at other heads: {', '.join(f'#{n}' for n in later)}"
                        if later
                        else ""
                    )
                )
                return item
            item["pr"] = pr_number
        pr = gh_pr(root, pr_number)
        live_state = str(pr.get("state") or "").upper()
        if live_state == "OPEN":
            item["reason"] = "PR is open"
            return item
        if live_state == "CLOSED":
            item["reason"] = "PR closed without merge; disposition it with abandon"
            return item
        item["merge"] = merge_record_from_pr(root, state, pr, strategy=strategy)
        item["action"] = "merge"
        item["reason"] = (
            "forge confirms merge"
            + ("; candidate evidence is stale" if item["merge"]["candidate_stale"] else "")
        )
    except DeliveryError as exc:
        item["action"] = "error"
        item["reason"] = str(exc)
    return item


def cmd_reconcile(args: argparse.Namespace) -> dict[str, Any]:
    """Sweep PR-bearing non-terminal records and record forge-confirmed merges.

    Dry-run unless ``--apply``. Never touches a record whose PR is open, and
    never abandons anything.
    """

    root = _root(args.repo.resolve())
    if args.all and (args.pr or args.strategy):
        # A sweep must not assert per-record facts the operator did not check
        # per record: one PR number or one merge method cannot be true of all.
        raise DeliveryError("--pr and --strategy apply to reconcile --id only")
    if args.all:
        listing = cmd_list(argparse.Namespace(repo=args.repo, all=False))
        records = [
            state
            for state in listing["deliveries"]
            if state.get("state") in MERGE_RECORDABLE_STATES
        ]
    else:
        records = [_read_state(root, args.id)]

    results = [
        _reconcile_plan(
            root,
            state,
            pr_override=None if args.all else args.pr,
            strategy=args.strategy,
            discover=not args.all,
        )
        for state in records
    ]

    if args.apply:
        for state, item in zip(records, results):
            if item["action"] != "merge":
                continue
            try:
                _record_merge(root, state, item["merge"])
                item["state_after"] = "MERGED"
            except DeliveryError as exc:
                item["action"] = "error"
                item["reason"] = str(exc)
                item["merge"] = None
        only = results[0] if not args.all else None
        # `--id --apply` is the remedy `abandon` prescribes; repeating it on a
        # record that already reached MERGED must succeed like `merged` does.
        if only and only["action"] != "merge" and only["reason"] != "already merged":
            raise DeliveryError(
                f"reconcile did not record a merge: {only['reason']}"
            )

    summary: dict[str, int] = {"merge": 0, "skip": 0, "error": 0}
    for item in results:
        summary[item["action"]] += 1
    return {
        "schema_version": SCHEMA_VERSION,
        "mode": "apply" if args.apply else "dry-run",
        "results": results,
        "summary": summary,
    }


def cmd_abandon(args: argparse.Namespace) -> dict[str, Any]:
    """Terminalize superseded delivery work under exact head and forge leases."""

    root = _root(args.repo.resolve())
    reason = args.reason.strip()
    if not reason:
        raise DeliveryError("abandonment reason must not be empty")

    initial = _read_state(root, args.id)
    recorded_head = initial.get("head_sha")
    if args.head_sha != recorded_head:
        raise DeliveryError("abandonment head SHA does not match recorded delivery head")

    if initial.get("state") == "ABANDONED":
        abandonment = initial.get("abandonment") or {}
        if (
            abandonment.get("head_sha") == args.head_sha
            and abandonment.get("reason") == reason
        ):
            return initial
        raise DeliveryError("delivery is already abandoned with different recorded facts")

    allowed_states = {"BUILD", "CHECKPOINT", "PUBLISHED", "READY", "BLOCKED"}
    if initial.get("state") not in allowed_states:
        raise DeliveryError(f"cannot abandon delivery in state {initial.get('state')!r}")

    pull_request = initial.get("pull_request") or {}
    pr_number = pull_request.get("number")
    closed_pr = None
    related_prs: list[dict[str, Any]] = []
    if pr_number:
        if initial.get("forge") != "github":
            raise DeliveryError(
                "published PR abandonment requires a supported forge closure check"
            )
        live_pr = gh_pr(root, str(pr_number))
        live_state = str(live_pr.get("state") or "").upper()
        if live_state == "MERGED":
            raise DeliveryError(
                f"published delivery PR #{pr_number} is merged; reconcile it "
                f"instead of abandoning (reconcile --id {initial['delivery_id']} --apply)"
            )
        if live_state != "CLOSED":
            raise DeliveryError(
                f"published delivery PR is not closed: {live_state or 'UNKNOWN'}"
            )
        if live_pr.get("headRefOid") != recorded_head:
            raise DeliveryError("closed PR head SHA does not match recorded delivery head")
        closed_pr = pr_abandonment_fact(live_pr)
    elif initial.get("ready"):
        raise DeliveryError("READY delivery has no pull request to verify closed")
    elif initial.get("forge") == "github" and initial.get("branch"):
        discovered = gh_prs_by_head(root, initial["branch"])
        for live_pr in discovered:
            live_state = str(live_pr.get("state") or "").upper()
            fact = pr_abandonment_fact(live_pr)
            if live_state == "OPEN":
                raise DeliveryError(
                    f"unrecorded PR #{fact['number']} is still open for delivery branch"
                )
            if live_state not in {"CLOSED", "MERGED"}:
                raise DeliveryError(
                    f"unrecorded PR #{fact['number']} has unknown state "
                    f"{live_state or 'UNKNOWN'}"
                )
            if fact["head_sha"] == recorded_head:
                if live_state == "MERGED":
                    raise DeliveryError(
                        f"recorded delivery head is already merged in PR "
                        f"#{fact['number']}; reconcile it instead of abandoning "
                        f"(reconcile --id {initial['delivery_id']} --apply)"
                    )
                closed_pr = fact
            else:
                related_prs.append(fact)

    with _locked_state_dir(root):
        state = _read_state(root, args.id)
        if state.get("updated_at") != initial.get("updated_at"):
            raise DeliveryError(
                "delivery changed during forge verification; retry abandonment"
            )
        state["state"] = "ABANDONED"
        state["abandonment"] = {
            "head_sha": recorded_head,
            "reason": reason,
            "closed_pull_request": closed_pr,
            "related_pull_requests": related_prs,
            "abandoned_at": _now(),
        }
        _write_state(root, state)
    return state


def cmd_preserve_ref(args: argparse.Namespace) -> dict[str, Any]:
    root = _root(args.repo.resolve())
    with _locked_state_dir(root):
        state = _read_state(root, args.id)
        sha = _verify_delivery_checkout(root, state)
        ref = f"refs/clade/deliveries/{_safe_id(args.id)}"
        _git(root, "update-ref", ref, sha, check=True)
        state["detached_ref"] = ref
        state["head_sha"] = sha
        artifact = {"kind": "git-ref", "path": ref, "head_sha": sha, "created_at": _now()}
        if artifact not in state["artifacts"]:
            state["artifacts"].append(artifact)
        _write_state(root, state)
    return state


def cmd_export_patch(args: argparse.Namespace) -> dict[str, Any]:
    root = _root(args.repo.resolve())
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    tracked = _git(root, "diff", "--binary", "HEAD")
    if tracked.returncode != 0:
        raise DeliveryError(tracked.stderr.strip() or "unable to export tracked diff")
    pieces = [tracked.stdout]
    untracked_result = _git(
        root, "ls-files", "--others", "--exclude-standard", "-z"
    )
    for relative in filter(None, untracked_result.stdout.split("\0")):
        patch = run_command(
            ["git", "diff", "--binary", "--no-index", "--", "/dev/null", relative],
            cwd=root,
        )
        if patch.returncode not in {0, 1}:
            raise DeliveryError(patch.stderr.strip() or f"unable to export {relative}")
        pieces.append(patch.stdout)
    content = "".join(pieces)
    if not content:
        raise DeliveryError("working tree has no changes to export")
    output.write_text(content, encoding="utf-8")
    with _locked_state_dir(root):
        state = _read_state(root, args.id)
        artifact = {
            "kind": "patch",
            "path": str(output),
            "head_sha": _head(root),
            "created_at": _now(),
        }
        state["artifacts"].append(artifact)
        _write_state(root, state)
    return state


def cmd_verify_clean(args: argparse.Namespace) -> dict[str, Any]:
    root = _root(args.repo.resolve())
    state = _read_state(root, args.id)
    default_branch = state.get("default_branch")
    remote = state.get("remote")
    branch = state.get("branch")
    failures: list[str] = []
    dirty = bool(_git(root, "status", "--porcelain=v1").stdout.strip())
    if dirty:
        failures.append("working-tree-dirty")
    current = _branch(root)
    if default_branch and current != default_branch:
        failures.append(f"not-on-default-branch:{current}")
    ahead_behind = None
    if remote and default_branch:
        comparison = _git(
            root,
            "rev-list",
            "--left-right",
            "--count",
            f"{default_branch}...{remote}/{default_branch}",
        )
        if comparison.returncode != 0:
            failures.append("default-branch-remote-comparison-unavailable")
        else:
            ahead_behind = comparison.stdout.strip()
            if ahead_behind != "0\t0":
                failures.append(f"default-branch-diverged:{ahead_behind}")
    local_exists = bool(
        branch
        and _git(
            root,
            "show-ref",
            "--verify",
            "--quiet",
            f"refs/heads/{branch}",
        ).returncode
        == 0
    )
    if local_exists:
        failures.append("local-topic-branch-present")
    remote_exists: bool | str = "unknown"
    if remote and branch:
        lookup = _git(root, "ls-remote", "--exit-code", "--heads", remote, branch)
        if lookup.returncode == 0:
            remote_exists = True
            failures.append("remote-topic-branch-present")
        elif lookup.returncode == 2:
            remote_exists = False
        else:
            failures.append("remote-topic-branch-check-failed")
    result = {
        "clean": not failures,
        "failures": failures,
        "current_branch": current,
        "default_branch": default_branch,
        "ahead_behind": ahead_behind,
        "topic_branch": branch,
        "local_topic_present": local_exists,
        "remote_topic_present": remote_exists,
    }
    if failures:
        raise DeliveryError("cleanup verification failed: " + ", ".join(failures))
    with _locked_state_dir(root):
        state = _read_state(root, args.id)
        state["state"] = "CLEAN"
        state["cleanup"] = {**result, "verified_at": _now()}
        _write_state(root, state)
    return state


def _common_repo(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--repo", type=Path, default=Path.cwd())


def _finite_seconds(value: str) -> float:
    """argparse type: a finite, non-negative number of seconds.

    `inf` and `nan` parse as floats and would turn the bounded mergeability
    wait into an unbounded one.
    """

    try:
        seconds = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"not a number: {value!r}") from exc
    if seconds != seconds or seconds in (float("inf"), float("-inf")) or seconds < 0:
        raise argparse.ArgumentTypeError(f"must be a finite, non-negative number of seconds: {value!r}")
    return seconds


def _add_runtime(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--runtime",
        default=os.environ.get("CLADE_AGENT_RUNTIME", "unknown"),
    )
    parser.add_argument(
        "--surface",
        default=os.environ.get("CLADE_SURFACE", "local-interactive"),
        choices=("local-interactive", "managed-worktree", "cloud-vm", "ci-action"),
    )
    parser.add_argument(
        "--task-source",
        default=os.environ.get("CLADE_TASK_SOURCE", "prompt"),
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compact", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)

    context = sub.add_parser("context")
    _common_repo(context)
    _add_runtime(context)
    context.set_defaults(handler=cmd_context)

    start = sub.add_parser("start")
    _common_repo(start)
    _add_runtime(start)
    start.add_argument("--id")
    start.add_argument("--owner", required=True)
    start.add_argument("--branch")
    start.add_argument("--base")
    start.add_argument("--parent")
    start.add_argument("--attempt-id")
    start.add_argument("--project-id")
    start.add_argument("--task-id")
    start.add_argument("--session-id")
    start.add_argument(
        "--issue",
        help="tracker issue this delivery works on: ABC-123 (Linear, Jira) or #123 (GitHub)",
    )
    start.add_argument("--create-branch", action="store_true")
    start.add_argument("--allow-dirty", action="store_true")
    # The same enum authorize takes: publish and merge-plan honour only these
    # values, and a free-text one recorded here could not be replaced later.
    for flag in (
        "--push-authority",
        "--pr-authority",
        "--merge-authority",
        "--delete-authority",
    ):
        start.add_argument(flag, default="pending", choices=sorted(AUTHORITY_VALUES))
    start.set_defaults(handler=cmd_start)

    show = sub.add_parser("show")
    _common_repo(show)
    show.add_argument("--id", required=True)
    show.set_defaults(handler=cmd_show)

    evidence = sub.add_parser("evidence")
    _common_repo(evidence)
    evidence.add_argument("--id", required=True)
    evidence.set_defaults(handler=cmd_evidence)

    authorize = sub.add_parser("authorize")
    _common_repo(authorize)
    authorize.add_argument("--id", required=True)
    authorize.add_argument("--push", choices=sorted(AUTHORITY_VALUES))
    authorize.add_argument("--open-pr", choices=sorted(AUTHORITY_VALUES))
    authorize.add_argument("--merge", choices=sorted(AUTHORITY_VALUES))
    authorize.add_argument(
        "--delete-remote-branch",
        choices=sorted(AUTHORITY_VALUES),
    )
    authorize.set_defaults(handler=cmd_authorize)

    listing = sub.add_parser("list")
    _common_repo(listing)
    listing.add_argument("--all", action="store_true")
    listing.set_defaults(handler=cmd_list)

    for name, handler in (("checkpoint", cmd_checkpoint), ("candidate", cmd_candidate)):
        command = sub.add_parser(name)
        _common_repo(command)
        command.add_argument("--id", required=True)
        command.add_argument("--command", required=True)
        command.add_argument("--result", required=True)
        command.add_argument("--head-sha")
        command.set_defaults(handler=handler)

    restack = sub.add_parser("restack")
    _common_repo(restack)
    restack.add_argument("--id", required=True)
    restack.add_argument("--previous-head", required=True)
    restack.add_argument("--base", required=True)
    restack.add_argument("--parent")
    restack.add_argument("--pr-base-updated", action="store_true")
    restack.add_argument("--pr-base")
    restack.set_defaults(handler=cmd_restack)

    publish = sub.add_parser("publish")
    _common_repo(publish)
    publish.add_argument("--id", required=True)
    publish.add_argument("--pr", type=int)
    publish.add_argument("--url")
    publish.add_argument("--base")
    publish.add_argument("--head-sha")
    publish.add_argument("--draft", action="store_true")
    publish.set_defaults(handler=cmd_publish)

    for name, handler in (("merge-plan", cmd_merge_plan), ("ready", cmd_ready)):
        command = sub.add_parser(name)
        _common_repo(command)
        command.add_argument("--id", required=True)
        command.add_argument("--pr")
        command.add_argument(
            "--strategy",
            choices=("auto", "squash", "rebase", "merge"),
            default="auto",
        )
        command.add_argument(
            "--checks",
            choices=("receipt", "gate"),
            default="receipt",
            help=(
                "receipt (default): the exact-head candidate gates and pending "
                "hosted checks do not block; gate: wait for every check"
            ),
        )
        command.add_argument(
            "--mergeable-timeout",
            type=_finite_seconds,
            default=DEFAULT_MERGEABLE_TIMEOUT,
            help=(
                "seconds to keep re-querying while GitHub still reports "
                "mergeable=UNKNOWN (default %(default)s)"
            ),
        )
        command.set_defaults(handler=handler)

    merged = sub.add_parser("merged")
    _common_repo(merged)
    merged.add_argument("--id", required=True)
    merged.add_argument("--pr", help="PR to confirm against when no READY lock covers the merge")
    merged.add_argument("--head-sha")
    merged.add_argument("--merge-sha", required=True)
    merged.add_argument("--strategy", choices=("squash", "rebase", "merge"))
    merged.set_defaults(handler=cmd_merged)

    reconcile = sub.add_parser(
        "reconcile",
        help="record forge-confirmed merges for stuck records (dry-run unless --apply)",
    )
    _common_repo(reconcile)
    target = reconcile.add_mutually_exclusive_group(required=True)
    target.add_argument("--id")
    target.add_argument("--all", action="store_true")
    reconcile.add_argument("--pr", help="PR to confirm against (with --id only)")
    reconcile.add_argument(
        "--strategy",
        choices=("squash", "rebase", "merge"),
        help="merge method actually used (with --id only)",
    )
    reconcile.add_argument("--apply", action="store_true")
    reconcile.set_defaults(handler=cmd_reconcile)

    abandon = sub.add_parser("abandon")
    _common_repo(abandon)
    abandon.add_argument("--id", required=True)
    abandon.add_argument("--head-sha", required=True)
    abandon.add_argument("--reason", required=True)
    abandon.set_defaults(handler=cmd_abandon)

    preserve = sub.add_parser("preserve-ref")
    _common_repo(preserve)
    preserve.add_argument("--id", required=True)
    preserve.set_defaults(handler=cmd_preserve_ref)

    export = sub.add_parser("export-patch")
    _common_repo(export)
    export.add_argument("--id", required=True)
    export.add_argument("--output", type=Path, required=True)
    export.set_defaults(handler=cmd_export_patch)

    clean = sub.add_parser("verify-clean")
    _common_repo(clean)
    clean.add_argument("--id", required=True)
    clean.set_defaults(handler=cmd_verify_clean)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        result = args.handler(args)
    except DeliveryError as exc:
        print(
            json.dumps(
                {
                    "schema_version": SCHEMA_VERSION,
                    "ok": False,
                    "error": str(exc),
                },
                ensure_ascii=False,
            )
        )
        return 2
    print(
        json.dumps(
            result,
            ensure_ascii=False,
            indent=None if args.compact else 2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
