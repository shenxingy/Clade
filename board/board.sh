#!/usr/bin/env bash
# `board` for one person on their own machine: the first call makes a Python environment of its own, every call
# runs the board of this checkout. Link it into a folder of your PATH, or call it where it lies.
# It needs Python 3.11 or newer and works with bash 3.2, which macOS brings.
set -euo pipefail

me="$0"
while [ -L "$me" ]; do  # readlink -f is not on every macOS
  to="$(readlink "$me")"
  case "$to" in /*) me="$to" ;; *) me="$(dirname "$me")/$to" ;; esac
done
here="$(cd "$(dirname "$me")" && pwd -P)"

# One environment for each list of packages, so an update of the board gets a new one and never changes one in use.
cache="${XDG_CACHE_HOME:-$HOME/.cache}/clade-board"
venv="$cache/venv-$(cksum < "$here/requirements.txt" | cut -d ' ' -f 1)"

if ! "$venv/bin/python" -c 'import fastapi, uvicorn' 2>/dev/null; then
  python=""
  for name in ${BOARD_PYTHON:-python3.14 python3.13 python3.12 python3.11 python3}; do
    if "$name" -c 'import sys, venv, ensurepip; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then python="$name"; break; fi
  done
  if [ -z "$python" ]; then
    echo "board: needs Python 3.11 or newer with its venv module (on Debian and Ubuntu: python3-venv). BOARD_PYTHON names another one." >&2
    exit 1
  fi
  echo "board: the first start makes a Python environment in $venv" >&2
  mkdir -p "$cache"
  new="$(mktemp -d "$cache/new.XXXXXX")"
  trap 'rm -rf "$new"' EXIT
  "$python" -m venv "$new"
  "$new/bin/python" -m pip install --quiet --disable-pip-version-check --no-deps -r "$here/requirements.txt" >&2
  # Whole or not at all: of two first starts at once the second finds the first one's and uses that.
  "$python" - "$new" "$venv" <<'PY'
import os, shutil, subprocess, sys
new, venv = sys.argv[1:]
def works():
    try:
        return subprocess.run([f"{venv}/bin/python", "-c", "import fastapi, uvicorn"], capture_output=True).returncode == 0
    except OSError:
        return False
try:
    os.rename(new, venv)
except OSError:
    if not works():  # its Python is gone, for example after an update of the system
        shutil.rmtree(venv)
        os.rename(new, venv)
PY
  trap - EXIT
  rm -rf "$new"
fi

# -P: never a folder `board` of the place it is called from.
export PYTHONPATH="${here%/*}" PYTHONDONTWRITEBYTECODE=1
exec "$venv/bin/python" -P -m board "$@"
