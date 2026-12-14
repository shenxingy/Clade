#!/usr/bin/env python3
"""fast_run_git.py — git, worktree and forge (gh) operations for the fast-run dispatcher.

Everything here is a short synchronous call the dispatcher makes between jobs:
creating a task's worktree, the checks after a worker exits (commits, clean tree,
scope), publishing a branch, opening or reusing its pull request. Long work (the
worker, verify, the gate, the merge) runs as a detached job instead.

The worktree environment follows run-tasks-parallel.sh: the project's
"- Env bootstrap: <command>" line in CLAUDE.md (falling back to AGENTS.md)
runs first, then the main
checkout's `.venv` and `node_modules` directories (at the root and one level down)
are symlinked into the worktree where it has none. Those links are listed in the
repository's info/exclude as exact anchored paths: a trailing-slash ignore rule
(`.venv/`) matches directories only, never a symlink, and an untracked link
would make every clean-tree check (this dispatcher's, /tasks submit's,
ci-local's `dirty`) fail.

Stdlib only.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

ENV_DIRS = (".venv", "node_modules")
EXCLUDE_HEADER = "# clade fast-run: environment links in task worktrees (safe to delete with the worktrees)"


class GitError(RuntimeError):
    pass


def run(argv: list[str], *, cwd: Path, timeout: float = 120, env: dict[str, str] | None = None,
        stdin: str | None = None) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(argv, cwd=str(cwd), capture_output=True, text=True, timeout=timeout,
                              env=env, input=stdin)
    except subprocess.TimeoutExpired as exc:
        raise GitError(f"{argv[0]} {argv[1] if len(argv) > 1 else ''} timed out after {timeout:g}s") from exc
    except OSError as exc:
        raise GitError(f"cannot run {argv[0]}: {exc}") from exc


def git(repo: Path, *args: str, timeout: float = 120, env: dict[str, str] | None = None,
        check: bool = True) -> str:
    out = run(["git", *args], cwd=repo, timeout=timeout, env=env)
    if check and out.returncode != 0:
        detail = (out.stderr or out.stdout).strip().splitlines()[-3:]
        raise GitError(f"git {' '.join(args[:2])} failed: {' / '.join(detail) or 'exit ' + str(out.returncode)}")
    return out.stdout.strip()


# ─── Repository facts ─────────────────────────────────────────────────

def toplevel(repo: Path) -> Path:
    return Path(git(repo, "rev-parse", "--show-toplevel"))


def common_dir(repo: Path) -> Path:
    return Path(git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir"))


def default_branch(repo: Path, remote: str, env: dict[str, str] | None = None) -> str:
    """The remote's default branch: its HEAD symref, else what the remote itself reports."""
    ref = git(repo, "symbolic-ref", "--quiet", f"refs/remotes/{remote}/HEAD", check=False)
    if ref.startswith(f"refs/remotes/{remote}/"):
        return ref[len(f"refs/remotes/{remote}/"):]
    out = run(["git", "ls-remote", "--symref", remote, "HEAD"], cwd=repo, timeout=60, env=env)
    match = re.search(r"^ref: refs/heads/(\S+)\s+HEAD", out.stdout, re.M)
    if match:
        return match.group(1)
    raise GitError(f"cannot tell the default branch of {remote}: set refs/remotes/{remote}/HEAD "
                   f"(git remote set-head {remote} --auto)")


def fetch_base(repo: Path, remote: str, base: str, env: dict[str, str] | None = None) -> str:
    """Fetch the base branch into its remote-tracking ref and return its commit."""
    git(repo, "fetch", "--quiet", "--no-tags", remote,
        f"+refs/heads/{base}:refs/remotes/{remote}/{base}", timeout=300, env=env)
    return git(repo, "rev-parse", f"refs/remotes/{remote}/{base}")


def head(repo: Path) -> str:
    return git(repo, "rev-parse", "HEAD")


def merge_base(repo: Path, a: str, b: str) -> str:
    return git(repo, "merge-base", a, b)


def commits_since(repo: Path, base: str) -> int:
    return int(git(repo, "rev-list", "--count", f"{base}..HEAD") or 0)


# `git status` refreshes the index and rewrites it when it can take index.lock. A probe that
# does that while an agent works in the tree makes the agent's own `git add` or `git commit`
# fail on "index.lock: File exists", so every status read here skips that optional lock.
STATUS = ("git", "--no-optional-locks", "status")


def dirty_paths(repo: Path) -> list[str]:
    """Modified, staged and untracked paths (each untracked file, not its directory)."""
    out = run([*STATUS, "--porcelain=v1", "-z", "--untracked-files=all"], cwd=repo, timeout=120)
    if out.returncode != 0:
        raise GitError(f"git status failed: {out.stderr.strip()}")
    paths, entries = [], out.stdout.split("\0")
    index = 0
    while index < len(entries):
        entry = entries[index]
        index += 1
        if len(entry) < 4:
            continue
        paths.append(entry[3:])
        if entry[0] in "RC":   # a rename's source follows as its own NUL-terminated field
            index += 1
    return paths


def changed_paths(repo: Path, base: str) -> list[str]:
    """Every path the branch changes since `base`; a rename counts as both of its names."""
    out = git(repo, "diff", "--name-only", "--no-renames", "-z", base, "HEAD")
    return [p for p in out.split("\0") if p]


def tree_fingerprint(repo: Path) -> str:
    """Changes whenever HEAD or the working tree's status changes: one liveness signal."""
    out = run([*STATUS, "--porcelain=v2", "--branch", "--untracked-files=all"], cwd=repo, timeout=60)
    return hashlib.sha256(out.stdout.encode()).hexdigest()[:16]


def log_since(repo: Path, base: str, limit: int = 20) -> str:
    return git(repo, "log", "--oneline", f"--max-count={limit}", f"{base}..HEAD", check=False)


def branch_exists(repo: Path, branch: str) -> bool:
    return run(["git", "show-ref", "--verify", "--quiet", f"refs/heads/{branch}"], cwd=repo).returncode == 0


def registered_worktrees(repo: Path) -> dict[str, str]:
    """{absolute worktree path: branch ref} for every worktree git knows."""
    out = git(repo, "worktree", "list", "--porcelain")
    found, current = {}, None
    for line in out.splitlines():
        if line.startswith("worktree "):
            current = line[len("worktree "):]
            found[current] = ""
        elif line.startswith("branch ") and current:
            found[current] = line[len("branch "):]
    return found


def registered_ref(repo: Path, path: Path) -> str | None:
    """The branch ref of the worktree git has at `path` ('' when detached), or None.

    Git records a worktree under its real path, and `path` may run through a symlink
    (macOS /tmp and /var, a symlinked home or worktree_root), so both sides are resolved.
    """
    wanted = os.path.realpath(path)
    for listed, ref in registered_worktrees(repo).items():
        if os.path.realpath(listed) == wanted:
            return ref
    return None


def add_worktree(repo: Path, path: Path, branch: str, start: str) -> None:
    """Create `path` on `branch` cut from `start`; reuse either when a crash left it behind."""
    ref = registered_ref(repo, path)
    if ref is not None:
        if ref == f"refs/heads/{branch}":
            return
        raise GitError(f"{path} is already a worktree for {ref or 'a detached HEAD'}")
    path.parent.mkdir(parents=True, exist_ok=True)
    if branch_exists(repo, branch):
        git(repo, "worktree", "add", str(path), branch, timeout=600)
    else:
        git(repo, "worktree", "add", "--no-track", "-b", branch, str(path), start, timeout=600)


def add_detached_worktree(repo: Path, path: Path, commit: str) -> None:
    """Check `commit` out at `path` with a detached HEAD (the base check's tree, no branch).

    A worktree a crash left there is reused only when it is detached at `commit` with nothing
    modified or untracked; anything else at `path` (another commit, a branch, a stray
    directory) is replaced, since a gate must run on exactly `commit`.
    """
    if registered_ref(repo, path) == "" and path.is_dir():
        try:
            if head(path) == commit and not dirty_paths(path):
                return
        except GitError:
            pass
    if registered_ref(repo, path) is not None:
        run(["git", "worktree", "remove", "--force", str(path)], cwd=repo, timeout=300)
    if path.exists():
        shutil.rmtree(path)
    git(repo, "worktree", "prune")
    path.parent.mkdir(parents=True, exist_ok=True)
    git(repo, "worktree", "add", "--detach", str(path), commit, timeout=600)


def is_ancestor(repo: Path, older: str, newer: str) -> bool:
    out = run(["git", "merge-base", "--is-ancestor", older, newer], cwd=repo)
    if out.returncode not in (0, 1):
        raise GitError(f"git merge-base --is-ancestor failed: {out.stderr.strip()[-200:]}")
    return out.returncode == 0


def remove_worktree(repo: Path, path: Path, branch: str | None, remote: str | None,
                    env: dict[str, str] | None = None) -> list[str]:
    """Remove a finished task's worktree, local branch and remote branch. Returns what failed."""
    problems = []
    if path.exists() or registered_ref(repo, path) is not None:
        out = run(["git", "worktree", "remove", "--force", str(path)], cwd=repo, timeout=300)
        if out.returncode != 0:
            problems.append(f"worktree remove: {out.stderr.strip()[-200:]}")
    if branch and branch_exists(repo, branch):
        out = run(["git", "branch", "-D", branch], cwd=repo)
        if out.returncode != 0:
            problems.append(f"branch -D: {out.stderr.strip()[-200:]}")
    if branch and remote:
        out = run(["git", "push", "--quiet", remote, "--delete", branch], cwd=repo, timeout=120, env=env)
        if out.returncode != 0 and "remote ref does not exist" not in out.stderr:
            problems.append(f"remote branch delete: {out.stderr.strip()[-200:]}")
    return problems


def push(repo: Path, remote: str, branch: str, head_sha: str,
         env: dict[str, str] | None = None) -> tuple[str, str]:
    """Push the gated commit to remote `branch`, never forced. ('ok'|'rejected'|'error', detail)."""
    out = run(["git", "push", "--porcelain", remote, f"{head_sha}:refs/heads/{branch}"], cwd=repo,
              timeout=300, env=env)
    text = (out.stdout + out.stderr).strip()
    if out.returncode == 0:
        return "ok", text[-300:]
    if re.search(r"\[rejected\]|non-fast-forward|fetch first|\(stale info\)", text):
        return "rejected", text[-600:]
    return "error", text[-600:]


# ─── Worktree environment ─────────────────────────────────────────────

def env_bootstrap_command(root: Path) -> str | None:
    """The project's '- Env bootstrap: <command>' line; placeholders ([...]) and N/A are absent."""
    # Stop at the first declaration, even for an explicit opt-out. Running a
    # second command from another file could undo the project’s choice.
    for filename in ("CLAUDE.md", "AGENTS.md"):
        try:
            text = (root / filename).read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            continue
        except OSError:
            return None
        for line in text.splitlines():
            match = re.match(r"^[-*\s]*Env bootstrap:\s*(.*)$", line)
            if match:
                command = match.group(1).strip()
                return None if command in ("", "N/A") or command.startswith("[") else command
    return None


def env_sources(root: Path) -> list[Path]:
    """The main checkout's env dirs at its root and one level down, as run-tasks-parallel finds them."""
    found = []
    for name in ENV_DIRS:
        if (root / name).is_dir():
            found.append(root / name)
    try:
        children = sorted(p for p in root.iterdir() if p.is_dir() and p.name != ".git")
    except OSError:
        children = []
    for child in children:
        if child.name in ENV_DIRS:
            continue
        for name in ENV_DIRS:
            if (child / name).is_dir():
                found.append(child / name)
    return found


def link_env(root: Path, worktree: Path) -> list[str]:
    """Symlink missing env dirs into the worktree; return the relative paths linked."""
    linked = []
    for source in env_sources(root):
        rel = source.relative_to(root).as_posix()
        target = worktree / rel
        if target.exists() or target.is_symlink():
            continue
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.symlink_to(source, target_is_directory=True)
            linked.append(rel)
        except OSError:
            continue
    return linked


def exclude_paths(common: Path, rels: list[str]) -> None:
    """List exact anchored paths in info/exclude, which every worktree of the repository reads."""
    if not rels:
        return
    path = common / "info" / "exclude"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        text = ""
    have = set(text.splitlines())
    wanted = [f"/{rel}" for rel in rels if f"/{rel}" not in have]
    if not wanted:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ([] if EXCLUDE_HEADER in have else [EXCLUDE_HEADER]) + wanted
    with open(path, "a", encoding="utf-8") as stream:
        if text and not text.endswith("\n"):
            stream.write("\n")
        stream.write("\n".join(lines) + "\n")


def unlink_env(worktree: Path, rels: list[str]) -> None:
    for rel in rels:
        target = worktree / rel
        if target.is_symlink():
            target.unlink()


# ─── Forge ────────────────────────────────────────────────────────────

def gh(argv0: list[str], args: list[str], cwd: Path, env: dict[str, str] | None = None,
       timeout: float = 120) -> str:
    out = run([*argv0, *args], cwd=cwd, timeout=timeout, env=env)
    if out.returncode != 0:
        raise GitError(f"gh {' '.join(args[:2])} failed: {(out.stderr or out.stdout).strip()[-400:]}")
    return out.stdout


def find_pr(argv0: list[str], cwd: Path, branch: str, env: dict[str, str] | None = None) -> dict[str, Any] | None:
    """The newest pull request whose head is `branch`, open or not."""
    text = gh(argv0, ["pr", "list", "--head", branch, "--state", "all", "--limit", "5",
                      "--json", "number,url,state,headRefOid,mergedAt"], cwd, env)
    rows = json.loads(text or "[]")
    rows = [r for r in rows if isinstance(r, dict) and isinstance(r.get("number"), int)]
    return max(rows, key=lambda r: r["number"]) if rows else None


def create_pr(argv0: list[str], cwd: Path, base: str, branch: str, title: str, body: Path,
              env: dict[str, str] | None = None) -> dict[str, Any]:
    gh(argv0, ["pr", "create", "--base", base, "--head", branch, "--title", title,
               "--body-file", str(body)], cwd, env)
    found = find_pr(argv0, cwd, branch, env)
    if not found:
        raise GitError(f"gh pr create reported success but no pull request has head {branch}")
    return found


def edit_pr_body(argv0: list[str], cwd: Path, number: int, body: Path, env: dict[str, str] | None = None) -> None:
    """Replace the body of pull request `number` with the text of `body`.

    Through the REST API, not `gh pr edit`: gh 2.45 (an Ubuntu package) asks GraphQL for the pull request's
    projectCards on every `pr edit`, GitHub refuses that field since it retired Projects (classic), and the edit
    fails, so an existing pull request's body could never change and its task waited on this step forever.
    `gh api` fills {owner}/{repo} from cwd's repository, as `gh pr edit` did, and `-F body=@file` sends the
    file's text unchanged."""
    gh(argv0, ["api", "--method", "PATCH", f"repos/{{owner}}/{{repo}}/pulls/{number}", "-F", f"body=@{body}",
               "--silent"], cwd, env)


def pr_state(argv0: list[str], cwd: Path, number: int, env: dict[str, str] | None = None) -> dict[str, Any]:
    return json.loads(gh(argv0, ["pr", "view", str(number), "--json",
                                 "number,url,state,mergedAt,headRefOid,isDraft"], cwd, env))


if __name__ == "__main__" and "--self-test" in sys.argv[1:]:
    import fast_run_selftest  # noqa: E402
    sys.exit(fast_run_selftest.main(sys.argv[1:]))
