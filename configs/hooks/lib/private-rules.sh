# shellcheck shell=bash
# One personal rules directory per physical repository. A checkout can supply
# legacy rules for reading, but never controls this path or its contents.
# shellcheck source=SCRIPTDIR/repo-key.sh
source "$(dirname "${BASH_SOURCE[0]}")/repo-key.sh"

clade_project_rules() {
  local root repo
  root=$(cd "${1:-.}" && pwd -P) || return 1
  repo=$(cp_repo_key "$root") || return 1
  [[ -n "$repo" && "$repo" != "$HOME" && "$repo" != / ]] || return 1
  [[ -e "$repo/.git" || -f "$repo/CLAUDE.md" || -d "$repo/.claude/corrections" ]] || return 1
  python3 -I - "$repo" "$root" "${2:-read}" <<'PY'
import hashlib
import os
from pathlib import Path
import stat
import sys

repo, root = map(Path, sys.argv[1:3])
home = Path.home().resolve()
for project in (root, repo):
    if any((parent / ".claude/conversation-mode").exists() for parent in (project, *project.parents)):
        sys.exit(1)
    for config in (home / ".claude", *(home / ".claude-profiles").glob("*")):
        path = config / "private-projects"
        if path.exists() and any(project.is_relative_to(Path(p.strip()).resolve())
                                 for p in path.read_text().splitlines() if p.strip().startswith("/")):
            sys.exit(1)
key = hashlib.sha256(os.fsencode(repo)).hexdigest()
base = home
for part in (".local", "share", "clade", "private", "project-rules", key):
    base /= part
    if sys.argv[3] == "create":
        base.mkdir(mode=0o700, exist_ok=True)
    if base.is_symlink():
        sys.exit(1)
    if base.exists():
        info = base.stat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
            sys.exit(1)
        if part in ("private", "project-rules", key) and info.st_mode & 0o077:
            sys.exit(1)
for name in ("rules.md", ".last-audit", "rules-archive.md", "promoted-archive.md"):
    if (base / name).is_symlink():
        sys.exit(1)
print(base / "rules.md")
PY
}
