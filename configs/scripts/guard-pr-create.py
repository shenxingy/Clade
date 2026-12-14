"""Read-only check for a direct gh pr create in a local Actions repository.

The guardian passes the hook cwd and the original command on stdin. Never
evaluate shell text, invoke gh, or load a helper from the target checkout.
"""
from __future__ import annotations

from pathlib import Path
import re
import shlex
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gate_record  # noqa: E402


def creation(command: str, cwd: Path) -> tuple[Path, str | None] | None:
    """Recognize a direct invocation, optionally after a literal cd."""
    if not re.match(r"\s*(?:cd\s|(?:[^\s]*/)?gh\s)", command):
        return None
    lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|")
    lexer.whitespace_split = True
    args = list(lexer)
    if args[:1] == ["cd"] and args[2:3] == ["&&"]:
        if any(c in args[1] for c in "$`*?"):
            return None
        cwd = cwd / Path(args[1]).expanduser()
        args = args[3:]
    if not args or Path(args[0]).name != "gh":
        return None
    if args[1:2] in (["-R"], ["--repo"]):
        args = args[2:]
    elif len(args) > 1 and args[1].startswith("--repo="):
        args = args[1:]
    if args[1:3] != ["pr", "create"]:
        return None
    branch = None
    words = iter(args[3:])
    for arg in words:
        if arg in {";", "&&", "||", "|", "&", "--"}:
            break
        if arg in {"--dry-run", "--help", "-h"}:
            return None
        if arg in {"-H", "--head"}:
            branch = next(words, "")
        elif arg.startswith("--head="):
            branch = arg.split("=", 1)[1]
        elif arg.startswith("-H"):
            branch = arg[2:]
        elif arg in {"-a", "--assignee", "-B", "--base", "-b", "--body", "-F", "--body-file",
                     "-l", "--label", "-m", "--milestone", "-p", "--project", "--recover",
                     "-R", "--repo", "-r", "--reviewer", "-T", "--template", "-t", "--title"}:
            next(words, None)
    return cwd, branch


def check(command: str, cwd: Path) -> str:
    request = creation(command, cwd)
    if request is None:
        return ""
    repo, branch = request
    if not gate_record.has_workflows(repo):
        return ""
    if branch is None:
        head = gate_record.head_of(repo)
    else:
        # Do not accept revision syntax or substitute HEAD for a missing ref.
        ref = "refs/heads/" + branch
        valid = subprocess.run(["git", "check-ref-format", ref], cwd=repo, timeout=2, capture_output=True)
        if valid.returncode:
            return "Use a literal local --head branch so Clade can check its commit."
        result = subprocess.run(["git", "show-ref", "--verify", "--hash", ref],
                                cwd=repo, text=True, capture_output=True, timeout=2)
        head = result.stdout.strip() if result.returncode == 0 else None
    if not head or not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", head):
        return "No local commit resolves the proposed head. Check out the branch and verify it first."
    ok, _ = gate_record.certify(repo, head)
    if ok:
        return ""
    return (f"No passing local gate for {head[:12]}. Run ci-local.py --json on that clean "
            "commit before opening the PR. Check the saved result with gate_record.py check.")


if __name__ == "__main__":
    try:
        reason = check(sys.stdin.read(), Path(sys.argv[1]))
    except (OSError, ValueError, subprocess.SubprocessError):
        reason = "Could not resolve the local gate. Run gh pr create as a separate command in the checkout."
    if reason:
        print(reason)
        sys.exit(1)
