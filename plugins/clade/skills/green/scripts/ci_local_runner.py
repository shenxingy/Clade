"""
ci_local_runner.py — what a GitHub runner gives a job that the workflow text
does not spell out. Imported by ci-local.py, which sits near this repository's
1500-line cap; installed and bundled beside it.

Six things. The first three were found by running ci-local.py against real
repositories that moved their CI to owned hardware (scamai, 2026-11-21):

1. **Which machine a `runs-on:` can land on.** GitHub matches runner labels
   case-insensitively, and a self-hosted runner carries OS labels spelled
   `macOS`, `Linux`, `Windows` and architecture labels `X64`, `ARM`, `ARM64`.
   ci-local.py matched lower-case substrings of the raw value, so
   `[self-hosted, macOS, macserver-public]` named no platform at all: it RAN
   on Linux, and a witty macOS job's steps executed on a Linux host.
2. **Whether the head carries a tag.** A push trigger whose only filters are
   `tags:`/`tags-ignore:` fires for tags and never for a branch (which events
   start a workflow is read in ci_local_triggers.py). Run on a branch head,
   such a workflow's "tag matches version" check read `GITHUB_REF_NAME` as
   empty, so every non-tag gate of that repository read `fail`.
3. **The files and variables every step gets.** `$GITHUB_ENV`, `$GITHUB_PATH`,
   `$GITHUB_OUTPUT`, `$GITHUB_STEP_SUMMARY`, `$RUNNER_TEMP` and
   `$GITHUB_WORKSPACE` were unset, so `echo dir >> "$GITHUB_PATH"` failed
   with `bash: : No such file or directory`. Inside a hosted job (this
   repository's own CI runs ci-local's tests) a step inherited the OUTER
   job's files instead, and wrote into the outer job's environment.
4. **What a throwaway runner may do and this host may not.** A hosted runner
   is a VM deleted after the job, and workflows treat it so: a "Free up disk
   space" step runs `sudo rm -rf /usr/share/dotnet /opt/ghc` and
   `docker image prune -a -f`. On 2026-11-25 ci-local.py ran one on a
   persistent host with passwordless sudo, and the prune deleted 316 GB of
   that host's Docker images. Such a step is not run unless
   --allow-host-mutation says the machine is throwaway.
5. **A global prefix nobody else uses.** A runner is a fresh machine per job,
   so a step's `npm install -g` writes into a prefix of its own. Here it wrote
   into the developer's (2026-11-17, the first gate of #251): two gates at
   once raced there and one failed with npm `ENOTEMPTY`, and a gate replaced
   the user's own installed CLI. A step that uses nvm is the exception (5).
6. **The shell a step runs in.** In its working-directory (its own, else a
   `defaults: run:` one), `bash -eo pipefail -c`, with no stdin and a
   timeout whose default follows the host's load, all its output kept:
   the tail is what a report shows, and nvm's refusal of the prefix (5) can
   sit anywhere in it, which runs the step again without the prefix. Moved
   here from ci-local.py, at its line cap, on 2026-11-25 and 2026-11-26.
   The tail ends with the lines above it that look like a failure, because a
   suite's summary is at its end and the case that failed often is not.

Stdlib only, like ci-local.py.
"""

from __future__ import annotations

import math
import os
import platform
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

# ─── YAML fragments ──────────────────────────────────────────────────────────


def _uncomment(line: str) -> str:
    return re.sub(r"(^|\s)#.*$", "", line).rstrip()


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def flow_items(text: str) -> list[tuple[str, str]]:
    """Top-level `(name, value)` items of a flow value: `push`,
    `[push, pull_request]`, or `{push: {tags: [v*]}, workflow_dispatch: {}}`.
    A bare name has the value ""."""
    t = text.strip()
    if t[:1] in ("[", "{"):
        t = t[1:-1] if t[-1:] in ("]", "}") else t[1:]
    items, depth, cur = [], 0, ""
    for c in t:
        depth += (c in "[{") - (c in "]}")
        if c == "," and depth == 0:
            items.append(cur)
            cur = ""
        else:
            cur += c
    items.append(cur)
    out = []
    for it in items:
        if it.strip():
            name, _, value = it.partition(":")
            out.append((name.strip().strip("'\""), value.strip()))
    return out


def flow_names(text: str) -> list[str]:
    """Top-level names of a flow value (see flow_items)."""
    return [name for name, _ in flow_items(text)]


def block_text(lines: list[str], folded: bool = False) -> str:
    """The value of a `|` or `>` block scalar, from the raw lines under its key.

    Dedented, and for `>` folded as YAML folds it: the break between two lines
    that start without a space becomes one space, a break before blank lines is
    dropped and each blank line stays a newline, and a more-indented line keeps
    the breaks on both sides. ci-local.py ran a `run: >-` step as the bare
    redirect `>-`, which exits 0, so the step passed without running."""
    body = [ln for ln in lines if ln.strip()]
    if not body:
        return ""
    pad = min(_indent(ln) for ln in body)
    text = "\n".join(ln[pad:] if ln.strip() else "" for ln in lines).strip("\n")
    if not folded:
        return text
    out, gap, last = "", "", ""
    for line in text.split("\n"):
        if not line:
            gap += "\n"
            continue
        if out:
            plain = not last[:1].isspace() and not line[:1].isspace()
            out += (gap or " ") if plain else "\n" + gap
        out, gap, last = out + line, "", line
    return out


# `NAME: |` or `NAME: >-`: the value is the indented block below, which this
# parser does not fold. Read as the indicator itself it set OPTS='>-' and the
# run still reported pass, so such an env makes the job unproven instead.
_BLOCK_SCALAR = re.compile(r"[|>][1-9]?[+-]?|[|>][+-]?[1-9]?")


def scalar(value: str) -> str:
    """A one-line YAML scalar as the runner sees it: surrounding quotes removed,
    a trailing comment dropped. `CI: '1'` is the string 1, not '1' with quotes —
    which is what every env value here was until 2026-11."""
    v = value.strip()
    if v[:1] == "'":
        out, i = [], 1
        while i < len(v):
            if v[i] == "'":
                if v[i + 1:i + 2] == "'":       # '' is an escaped quote
                    out.append("'")
                    i += 2
                    continue
                return "".join(out)
            out.append(v[i])
            i += 1
        return v                                # unterminated: leave it alone
    if v[:1] == '"':
        out, i = [], 1
        while i < len(v):
            if v[i] == "\\" and i + 1 < len(v):
                out.append(v[i + 1])
                i += 2
                continue
            if v[i] == '"':
                return "".join(out)
            out.append(v[i])
            i += 1
        return v
    return re.sub(r"(^|\s)#.*$", "", v).strip()


def is_block_scalar(value: str) -> bool:
    return bool(_BLOCK_SCALAR.fullmatch(scalar(value)))


# An env this file half reads is worse than one it refuses. A step's
# `env: { GH_TOKEN: "${{ github.token }}" }` was dropped until 2026-12-23, so the
# step declared no secret and was planned to run on this machine's own login.
# So both readers below refuse whatever they do not fully understand, and
# ci-local.py reports the job unproven.
_ENV_NAME = r"[A-Za-z_][A-Za-z0-9_]*"
# In a flow mapping: a single-quoted value, a double-quoted one whose only
# escapes are \\, \" and \/, or plain words without YAML's own characters. An
# unquoted `${{ … }}` is not among them: its brace is YAML's, not the value's.
_FLOW_VALUE = (r"""'(?:[^']|'')*'|"(?:[^"\\]|\\["\\/])*\"""" r"|(?:[\w./+$]|-(?=\w))"
               r"(?:[\w./+$=~@%-]|:(?=[\w/])| +(?=[\w./+$=~@%-]))*")
_FLOW_ITEM = re.compile(rf"""\s*(?P<q>["']?)(?P<name>{_ENV_NAME})(?P=q)\s*:"""
                        rf"(?:\s+(?P<value>{_FLOW_VALUE}))?\s*(?:,|(?=\}}))")
_FLOW_END = re.compile(r"\s*\}\s*(?:(?<=\s)#.*)?")


def unanchored(value: str) -> str:
    """A key's one-line value without a comment or an anchor's name. Empty means
    that the value is on the lines below: `env:`, `env: # note`, `env: &shared`."""
    return re.sub(r"^&[\w-]+(?:\s+|$)", "", scalar(value))


def read_flow_env(value: str, env: dict[str, str]) -> bool:
    """Read `{ NAME: value, … }`, the one-line form of an env block, into `env`.
    False, with `env` untouched, when it is anything else: a mapping that goes
    on over the next lines, a nested one, an alias, an expression."""
    text = value.strip()
    if not text.startswith("{"):
        return False
    found: dict[str, str] = {}
    at = 1
    while not _FLOW_END.fullmatch(text, at):
        item = _FLOW_ITEM.match(text, at)
        if item is None or item["name"] in found:
            return False
        found[item["name"]] = scalar(item["value"] or "")
        at = item.end()
    env.update(found)
    return True


def read_env_line(line: str, column: int, env: dict[str, str]) -> str:
    """Read one `NAME: value` line of an env block whose names sit at `column`
    into `env`. Returns what this file does not read about it, or ""."""
    pair = re.fullmatch(rf"""(["']?)({_ENV_NAME})\1:\s*(.*)""", line[column:])
    if _indent(line) > column and is_block_scalar(next(reversed(env.values()), "")):
        return ""                           # its body: the `NAME: |` line was reported
    if _indent(line) != column or pair is None or pair.group(2) in env:
        return "env line it could not read"
    name, value = pair.group(2), pair.group(3).strip()
    env[name] = scalar(value)
    # An alias or a tag, or a quote that closes on a later line: scalar gives
    # such a value back as it is.
    if value[:1] in tuple("*&!{[") or value[:1] in ("'", '"') and scalar(value) == value:
        return "env line it could not read"
    return "env block scalar" if is_block_scalar(value) else ""


# What a `defaults: run:` block may set, at workflow or job level.
_RUN_DEFAULT_KEYS = frozenset({"shell", "working-directory"})


def run_defaults(lines: list[str]) -> dict[str, str] | None:
    """The settings a `defaults:` block gives every run step, or None when it
    says something this runner does not reproduce. `shell: bash` is what it
    already does (`bash -eo pipefail`, GitHub's own bash flags), and a
    `working-directory` ci-local.py applies per step (step_cwd). Anything else —
    another shell, another key, flow style, a block scalar — moves or
    reinterprets every step, and dropping it silently runs them in the wrong
    place or shell, so ci-local.py reports that job unproven.

    Until 2026-12 a working-directory default made its whole job unproven,
    and repositories were rewriting their workflows (`run: cd app && …`) so
    that a local run would execute them."""
    pairs = []
    for ln in lines:
        key, _, value = ln.strip().partition(":")
        pairs.append((len(ln) - len(ln.lstrip()), key.strip(), value))
    if len(pairs) < 2 or pairs[0][1] != "run" or scalar(pairs[0][2]):
        return None
    child = pairs[1][0]
    settings: dict[str, str] = {}
    for indent, key, value in pairs[1:]:
        if (indent != child or indent <= pairs[0][0] or key not in _RUN_DEFAULT_KEYS
                or key in settings or is_block_scalar(value) or not scalar(value)):
            return None
        settings[key] = scalar(value)
    if settings.get("shell", "bash") != "bash":
        return None
    return settings


# ─── 1. Runner labels ────────────────────────────────────────────────────────
# A label names an OS when it holds one of these words, whatever its case:
# the self-hosted OS labels (macOS, Linux, Windows), the hosted images
# (ubuntu-24.04, macos-15, windows-2022) and third-party runner profiles built
# on them (namespace-profile-ghostty-macos-tahoe). An architecture is named by
# a self-hosted label exactly, or by a hosted image's `-arm` suffix
# (ubuntu-24.04-arm, windows-11-arm). A label naming neither — `self-hosted`,
# `macserver-public`, a runner group — says nothing about the platform, and a
# job with no platform label at all runs here, as it always did.
_OS_WORDS = (("macos", "Darwin"), ("windows", "Windows"), ("ubuntu", "Linux"), ("linux", "Linux"))
_ARCH_LABELS = {"x64": "X64", "arm": "ARM", "arm64": "ARM64"}


def runs_on_labels(runs_on: str) -> list[str]:
    """The labels of a `runs-on:` value as ci-local.py collected it: one line
    (`ubuntu-latest`, `[self-hosted, macOS]`, `{group: g, labels: [a, b]}`) or
    the lines under a bare `runs-on:` (a `- label` list, or a mapping whose
    `labels:` holds them; a `group:` name is not a label)."""
    labels: list[str] = []
    for raw in runs_on.splitlines():
        line = _uncomment(raw).strip()
        if line.startswith("- "):
            line = line[2:].strip()
        if line.startswith("{"):
            labels += [lb for k, v in flow_items(line) if k == "labels" for lb in flow_names(v)]
            continue
        key, colon, rest = line.partition(":")
        if colon and key.strip() in ("labels", "group"):
            labels += flow_names(rest) if key.strip() == "labels" and rest.strip() else []
            continue
        labels += flow_names(line)
    return [lb for lb in labels if lb]


def machine_arch(machine: str) -> str:
    """platform.machine() in the runner's own spelling (X64, ARM64, ARM)."""
    m = machine.lower()
    if m in ("x86_64", "amd64", "x64"):
        return "X64"
    if m in ("aarch64", "arm64"):
        return "ARM64"
    return "ARM" if m.startswith("arm") else machine


def platform_need(runs_on: str, system: str, machine: str) -> str | None:
    """Why a job with this `runs-on:` cannot land on a host of this
    platform.system() and platform.machine(), or None when it can (or when its
    labels name no platform). Labels compare case-insensitively, as GitHub
    matches them."""
    labels = [lb.lower() for lb in runs_on_labels(runs_on)]
    systems = {s for lb in labels for word, s in _OS_WORDS if word in lb}
    if systems and system not in systems:
        return f"needs {'/'.join(sorted(systems))}; this machine is {system}"
    arches = {_ARCH_LABELS[lb] for lb in labels if lb in _ARCH_LABELS}
    arches |= {"ARM64" for lb in labels if lb.endswith("-arm") and any(w in lb for w, _ in _OS_WORDS)}
    here = machine_arch(machine)
    if arches and here not in arches:
        return f"needs {'/'.join(sorted(arches))}; this machine is {here}"
    return None


# ─── 2. Tags at the checkout's HEAD ──────────────────────────────────────────

def head_tags(repo: Path) -> list[str]:
    """The tags pointing at the checkout's HEAD; [] outside git."""
    try:
        proc = subprocess.run(["git", "-C", str(repo), "tag", "--points-at", "HEAD"],
                              capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return []
    return proc.stdout.split() if proc.returncode == 0 else []


# ─── 3. What every step gets ─────────────────────────────────────────────────


def parse_env_file(text: str) -> tuple[dict[str, str], str]:
    """$GITHUB_ENV as the runner reads it: `NAME=value` lines, and
    `NAME<<DELIMITER` … `DELIMITER` for a multi-line value. (pairs, error); a
    non-empty error is what makes the runner fail the step that wrote it."""
    out: dict[str, str] = {}
    lines = [ln.rstrip("\r") for ln in text.split("\n")]
    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        if not line:
            continue
        eq, here = line.find("="), line.find("<<")
        if eq > 0 and (here < 0 or eq < here):
            name, value = line.split("=", 1)
        elif here > 0:
            name, delimiter = line.split("<<", 1)
            if not delimiter:
                return out, f"invalid format {line[:60]!r}"
            body: list[str] = []
            while i < len(lines) and lines[i] != delimiter:
                body.append(lines[i])
                i += 1
            if i >= len(lines):
                return out, f"matching delimiter not found {delimiter[:40]!r}"
            i += 1
            value = "\n".join(body)
        else:
            return out, f"invalid format {line[:60]!r}"
        out[name] = value
    return out, ""


def _read(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""      # a step may delete its own command file


class JobFiles:
    """The per-job directory a runner gives a job: an empty RUNNER_TEMP, and a
    fresh set of command files for every step attempt. What a step writes to
    $GITHUB_ENV and $GITHUB_PATH reaches the later steps of the same job, and
    no other job. $GITHUB_OUTPUT and $GITHUB_STEP_SUMMARY are written and not
    read: ci-local.py evaluates no `${{ steps.<id>.outputs.* }}`, so a step
    reading one stays unproven, as before. $GITHUB_STATE likewise."""

    # $GITHUB_STATE too: only an action's post step reads it, but a run: step
    # inside a hosted job must not write the outer job's.
    _COMMANDS = {"GITHUB_ENV": "set_env", "GITHUB_PATH": "add_path", "GITHUB_OUTPUT": "set_output",
                 "GITHUB_STEP_SUMMARY": "step_summary", "GITHUB_STATE": "save_state"}

    def __init__(self, workspace: Path) -> None:
        # TemporaryDirectory removes itself when collected, so an interrupted
        # run leaves nothing behind either.
        self._dir = tempfile.TemporaryDirectory(prefix="ci-local-job-")
        root = Path(self._dir.name)
        self.workspace = workspace
        self.temp = root / "temp"
        self.temp.mkdir()
        self._commands = root / "commands"
        self._commands.mkdir()
        # npm's global prefix for this job's steps (isolate_npm_global).
        self.npm_prefix = root / "npm-prefix"
        self.npm_prefix.mkdir()
        # Written by earlier steps: env (NAME -> value) and PATH entries, the
        # newest first, as the runner prepends them.
        self.env: dict[str, str] = {}
        self.path: list[str] = []
        self._attempt = 0
        self._current: dict[str, str] = {}

    def begin_step(self) -> dict[str, str]:
        """Empty command files for one step attempt, and the variables that
        name them. A rerun gets new files: the failed attempt's writes are not
        applied."""
        self._attempt += 1
        self._current = {}
        for var, stem in self._COMMANDS.items():
            path = self._commands / f"{stem}_{self._attempt}"
            path.write_text("", encoding="utf-8")
            self._current[var] = str(path)
        return {**self._current, "RUNNER_TEMP": str(self.temp),
                "GITHUB_WORKSPACE": str(self.workspace)}

    def end_step(self) -> str:
        """Apply the passing attempt's $GITHUB_ENV and $GITHUB_PATH to the
        later steps. Returns why the runner would fail the step instead ("" when
        it would not)."""
        env, error = parse_env_file(_read(self._current.get("GITHUB_ENV", "")))
        if error:
            return f"$GITHUB_ENV: {error} (the runner fails the step that wrote it)"
        self.env.update(env)
        for line in _read(self._current.get("GITHUB_PATH", "")).split("\n"):
            entry = line.rstrip("\r")
            if entry:
                if entry in self.path:
                    self.path.remove(entry)
                self.path.insert(0, entry)
        return ""

    def close(self) -> None:
        self._dir.cleanup()


# ─── 4. Commands that change the host ────────────────────────────────────────
# A step holding any of these is written for a VM that is deleted after the
# job, and is not run here unless --allow-host-mutation says this machine is
# one:
#   - sudo, in any form;
#   - docker system/image/builder/buildx/volume/container/network prune, and a
#     docker rmi or image rm of every image (-a, names from $(docker images),
#     backticks or xargs, or no name at all); a named image is left alone;
#   - rm of a path outside the checkout and $RUNNER_TEMP: an absolute path
#     (/tmp included: other users' and sessions' files live there), ~ or $HOME.
#     A workflow cannot name this machine's checkout by an absolute path, so
#     it names it $GITHUB_WORKSPACE, $PWD or a relative path, none of which
#     is flagged;
#   - apt/apt-get/aptitude remove, purge, autoremove; dpkg --remove/--purge.
# A step is SETUP when every command in it is host setup or cleanup (package
# installs, removals, prunes) or only reports (echo, df, docker images): it
# tests nothing, so skipping it leaves no lane unproven — if a later gate
# needed what it installs, that gate fails here, visibly. Any other step with
# such a command is a gate this run did not execute: unproven.
#
# The scan is a rough shell lexer, not a parser: it splits on ; & | ( ) and
# newlines outside quotes, scans $( ) and backticks as scripts of their own,
# and looks inside `bash -c '…'` and eval. It guards against workflows written
# for hosted runners, not against a workflow hiding a command on purpose
# ($SUDO, a script file that runs sudo). A heredoc body is read as commands,
# which fails closed: a word there can skip a step, never run one.

_HOME_ROOTS = ("~", "$HOME", "${HOME}")
_PREFIX_WORDS = frozenset({"if", "then", "else", "elif", "do", "while", "until", "!", "{", "}",
                           "time", "nohup", "exec", "builtin"})
# The wrappers that run the command after them, and their flags that take the
# next word as a value.
_VALUE_FLAGS = {
    "sudo": frozenset({"-u", "-g", "-h", "-p", "-C", "-D", "-U", "-r", "-t", "-T",
                       "--user", "--group", "--host", "--prompt", "--chdir"}),
    "env": frozenset({"-u", "--unset", "-C", "--chdir", "-S", "--split-string"}),
    "xargs": frozenset({"-I", "-n", "-P", "-L", "-d", "-s", "-E", "-a", "--max-args",
                        "--max-procs", "--delimiter", "--arg-file"}),
}
_ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(\[[^]]*\])?\+?=.*", re.S)
_REDIRECT = re.compile(r"\d*(>>?|<<?<?|&>>?|>&|<&|>\|)")
_SHELLS = frozenset({"bash", "sh", "zsh", "dash"})
_APT = frozenset({"apt", "apt-get", "aptitude"})
_APT_REMOVE = frozenset({"remove", "purge", "autoremove", "autopurge"})
_APT_SETUP = _APT_REMOVE | {"install", "update", "upgrade", "dist-upgrade", "full-upgrade",
                            "clean", "autoclean"}
_DOCKER_PRUNE = frozenset({"system", "image", "builder", "buildx", "volume", "container",
                           "network"})
_DOCKER_REPORT = (("images",), ("ps",), ("info",), ("version",), ("system", "df"),
                  ("image", "ls"))
# Host setup and cleanup besides apt and docker.
_SETUP_TOOLS = frozenset({"add-apt-repository", "snap", "swapoff", "tee", "mkdir", "chmod",
                          "chown", "ln", "dpkg", "rm", "rmdir"})
# Commands that only report or steer the shell.
_REPORTS = frozenset({"echo", "printf", "df", "du", "free", "true", "false", ":", "ls", "set",
                      "sleep", "date", "cat", "sync", "uname", "whoami", "id", "nproc", "lsblk",
                      "findmnt", "[", "[[", "test", "for", "case", "esac", "fi", "done", "exit",
                      "return", "command", "type", "which", "hash", "export", "shopt", "cd",
                      "pushd", "popd"})


def _scan(text: str, i: int, closer: str, out: list[str]) -> int:
    """Append the simple commands of `text` from `i` to `out`, up to `closer`
    (")" or "`" for a substitution, "" for the whole script); return the index
    after it. A substitution is scanned on its own and stands in its command
    as `$(…)`."""
    cur: list[str] = []
    quote, depth = "", 0

    def cut() -> None:
        seg = "".join(cur).strip()
        if seg:
            out.append(seg)
        cur.clear()

    while i < len(text):
        c = text[i]
        if quote == "'":
            quote = "" if c == "'" else quote
            cur.append(c)
            i += 1
        elif c == "\\":
            cur.append(text[i:i + 2])
            i += 2
        elif text.startswith("$(", i) or (c == "`" and closer != "`"):
            i = _scan(text, i + (1 if c == "`" else 2), "`" if c == "`" else ")", out)
            cur.append("$(…)")
        elif c == closer and not quote and depth == 0:
            cut()
            return i + 1
        elif c == '"':
            quote = "" if quote else '"'
            cur.append(c)
            i += 1
        elif quote:
            cur.append(c)
            i += 1
        elif c == "'":
            quote = "'"
            cur.append(c)
            i += 1
        elif c == "#" and (not cur or cur[-1][-1:].isspace()):
            while i < len(text) and text[i] != "\n":
                i += 1
        elif text.startswith("${", i):
            end = text.find("}", i)
            end = len(text) if end < 0 else end + 1
            cur.append(text[i:end])
            i = end
        elif c == "&" and (text[i - 1:i] in (">", "<") or text[i + 1:i + 2] == ">"):
            cur.append(c)            # 2>&1, &>file: a redirection, not a separator
            i += 1
        elif c in ";&|\n()":
            depth += (c == "(") - (c == ")" and depth > 0)
            cut()
            i += 1
        else:
            cur.append(c)
            i += 1
    cut()
    return i


def _words(segment: str) -> list[str]:
    """A simple command's words, quotes removed, redirections dropped."""
    try:
        raw = shlex.split(segment)
    except ValueError:
        raw = segment.split()
    words: list[str] = []
    skip_next = False
    for w in raw:
        if skip_next:
            skip_next = False
            continue
        m = _REDIRECT.match(w)
        if m:
            skip_next = m.end() == len(w)      # `> file`: the target is the next word
            continue
        words.append(w)
    return words


def _drop_flags(words: list[str], tool: str) -> list[str]:
    while words and words[0].startswith("-"):
        if words[0] == "--":
            return words[1:]
        words = words[2:] if words[0] in _VALUE_FLAGS[tool] else words[1:]
    return words


def _commands(script: str, sudo: bool = False, depth: int = 0):
    """(words, run by sudo, fed by xargs) for each simple command, with the
    prefixes that only wrap a command (env, nohup, if, X=1 …) removed."""
    segments: list[str] = []
    _scan(script.replace("\\\n", " "), 0, "", segments)
    for seg in segments:
        words, by_sudo, by_xargs = _words(seg), sudo, False
        while words:
            w = words[0]
            tool = w.rsplit("/", 1)[-1]
            if w in _PREFIX_WORDS or _ASSIGNMENT.fullmatch(w):
                words = words[1:]
            elif w == "command" and len(words) > 1 and not words[1].startswith("-"):
                words = words[1:]
            elif tool in _VALUE_FLAGS:
                by_sudo |= tool == "sudo"
                by_xargs |= tool == "xargs"
                words = _drop_flags(words[1:], tool)
            else:
                break
        base = words[0].rsplit("/", 1)[-1] if words else ""
        inner = None
        if base in _SHELLS and "-c" in words[1:-1]:
            inner = words[words.index("-c", 1) + 1]
        elif base == "eval":
            inner = " ".join(words[1:])
        if inner is not None and depth < 5:
            yield from _commands(inner, by_sudo, depth + 1)
            continue
        yield words, by_sudo, by_xargs


def _outside_checkout(path: str) -> bool:
    """An rm operand as written: $RUNNER_TEMP/x, $GITHUB_WORKSPACE/x, $PWD/x and
    a relative path are inside; an absolute path, ~ and $HOME are not."""
    return path.startswith(_HOME_ROOTS) or path.startswith("/")


def _docker(args: list[str], by_xargs: bool) -> tuple[str, bool]:
    """(what it mutates or "", whether it is setup, cleanup or a report)."""
    words = [a for a in args if not a.startswith("-")]
    if len(words) >= 2 and words[0] in _DOCKER_PRUNE and words[1] == "prune":
        return "docker " + " ".join(args)[:60], True
    if words[:1] == ["rmi"] or words[:2] in (["image", "rm"], ["image", "remove"]):
        names = words[1:] if words[0] == "rmi" else words[2:]
        if by_xargs or not names or {"-a", "--all"} & set(args) or any("$(" in n for n in names):
            return "docker " + " ".join(args)[:60] + " (every image)", True
        return "", True
    return "", any(tuple(words[:len(r)]) == r for r in _DOCKER_REPORT)


def _classify(words: list[str], by_sudo: bool, by_xargs: bool) -> tuple[str, bool]:
    """(what this command mutates on the host or "", whether it is host setup,
    cleanup or a report — the commands a setup step is made of)."""
    if not words:
        return ("sudo" if by_sudo else ""), True
    base, args = words[0].rsplit("/", 1)[-1], words[1:]
    hit, setup = "", base in _REPORTS or base in _SETUP_TOOLS
    if base == "docker":
        hit, setup = _docker(args, by_xargs)
    elif base in ("rm", "rmdir"):
        operands = args[args.index("--") + 1:] if "--" in args else \
            [a for a in args if not a.startswith("-")]
        hit = next((f"{base} {a}" for a in operands if _outside_checkout(a)), "")
    elif base in _APT:
        sub = next((a for a in args if not a.startswith("-")), "")
        hit, setup = (f"{base} {sub}" if sub in _APT_REMOVE else ""), sub in _APT_SETUP
    elif base == "dpkg" and {"-r", "--remove", "-P", "--purge"} & set(args):
        hit = "dpkg " + " ".join(args)[:40]
    if by_sudo:
        hit = "sudo " + " ".join(words)[:60]
    return hit, setup


@dataclass(frozen=True)
class HostMutation:
    found: str          # the commands, as the report names them
    setup_only: bool    # every command is host setup, cleanup or a report

    @property
    def reason(self) -> str:
        kind = "host setup or cleanup" if self.setup_only else "a gate step that changes the host"
        return (f"skipped-unsafe: {kind} written for a throwaway runner ({self.found}); "
                "not run on this persistent host — --allow-host-mutation runs it on a VM")


def host_mutation(script: str) -> HostMutation | None:
    """What in this run: script would change the host beyond the checkout and
    $RUNNER_TEMP, or None when nothing does."""
    found: list[str] = []
    setup_only = True
    for words, by_sudo, by_xargs in _commands(script):
        hit, setup = _classify(words, by_sudo, by_xargs)
        if hit and hit not in found:
            found.append(hit)
        setup_only &= setup
    if not found:
        return None
    shown = "; ".join(found)
    return HostMutation(shown if len(shown) <= 160 else shown[:157] + "...", setup_only)


# ─── 5. npm's global prefix ──────────────────────────────────────────────────
# validate-plugin.yml installs Claude Code with `npm install -g`. On a runner
# that lands in a machine nobody else uses; here it landed in the developer's
# own node install (nvm, Homebrew, /usr/local): the gate replaced their `claude`,
# forcing the Linux jobs on a Mac put a second one under /opt/homebrew, and two
# gates at once on one host raced in that directory. So every step of a job
# gets the job's own empty prefix, removed with the job's directory, and its
# bins go first on PATH, so what one step installs is what a later step runs.
#
# npm's cache is NOT moved. cacache is content-addressed and written for
# concurrent writers, and a per-job cache would download the package again on
# every gate. Moving the prefix also moves the global npmrc npm reads
# (<prefix>/etc/npmrc, which a runner does not have either); ~/.npmrc is read
# as before, and its own `prefix=` is outranked by the environment.
#
# What still changes this host's npm state: a prefix the workflow names
# itself (as on a runner, it wins); `sudo npm install -g`, since sudo resets
# the environment (section 4 runs it only under --allow-host-mutation); `npm config set prefix`, which writes ~/.npmrc; and a step
# that uses nvm. nvm refuses NPM_CONFIG_PREFIX in any spelling outside
# $NVM_DIR (nvm_die_on_prefix) and deactivates itself: `nvm use` returns 11,
# so sourcing nvm.sh with a default alias fails a step under `bash -e`, and a
# script without -e goes on with another node and passes, where main and a
# runner use nvm's (both found in review, 2026-11-25). Such a step gets no
# prefix variable, and its output and the JSON say so. It is found two ways.
# First from its own text, comments dropped: `nvm.sh` by any path, or `nvm`
# where a command starts, so `$HOME/.nvm/bin`, `NVM_DIR` or a variable named
# nvm_x leave a step isolated; a false match costs that one step its
# isolation. Then from nvm's own refusal in its output, which names the job's
# prefix: nvm was loaded where the text does not show it (a script the step
# runs, an eval), so that attempt is discarded, failed or passed, and the step
# runs again without the variable, on fresh runner files: the discarded
# attempt's $GITHUB_ENV and $GITHUB_PATH writes are dropped. Look inside a
# directly invoked shell entrypoint first so a quiet nvm refusal cannot pass
# on the wrong Node, and a non-repeatable setup need not be replayed.
_SH_COMMENT = re.compile(r"(^|\s)#.*$", re.M)
_NVM_USE = re.compile(
    r"nvm\.sh|(?:^|[;&|(`{!]|\b(?:then|do|else|elif|if|while|until|time|command)\s)\s*nvm(?![\w./=-])",
    re.M)
NVM_NOTE = ("runs without the job's npm prefix: it uses nvm, which refuses NPM_CONFIG_PREFIX, "
            "so its global installs go wherever nvm puts them, on this host")
NVM_REFUSED = ("ran again without the job's npm prefix: nvm refused NPM_CONFIG_PREFIX in its "
               "output (exit {}), so its global installs go wherever nvm puts them, on this host")


def uses_nvm(script: str) -> bool:
    """Whether a step's run text sources nvm.sh or runs `nvm`, comments aside."""
    return bool(_NVM_USE.search(_SH_COMMENT.sub(r"\1", script)))


def entry_loads_nvm(script: str, cwd: Path, workspace: Path) -> bool:
    """Inspect one literal shell entrypoint in the checkout, never arbitrary shell text.

    An incorrect match removes npm isolation. Stop at the first unrecognised
    statement, including conditionals, pipelines, heredocs and multiline data.
    """
    match = re.fullmatch(r"(?:(?:bash|sh)[ \t]+|(?=\./))([\w./-]+\.(?:ba)?sh)", script.strip())
    if not match or match[1].startswith(("-", "/")):
        return False
    try:
        target = (cwd / match[1]).resolve(strict=True)
        if not target.is_relative_to(workspace.resolve()) or not target.is_file():
            return False
        with target.open("rb") as stream:
            data = stream.read(65537)
        if len(data) > 65536 or b"\0" in data:
            return False
        for line in data.decode("utf-8").split("\n"):
            if line.rstrip().endswith("\\") or "<<" in line:
                return False
            words = shlex.split(line, comments=True)
            if not words:
                continue
            if words[0] in (".", "source") and len(words) >= 2:
                return (words[1] == "nvm.sh" or words[1].endswith("/nvm.sh")) and all(
                    word in ("--no-use", "2>/dev/null", ">/dev/null") for word in words[2:])
            if words[0] not in ("set", "export", "mkdir") and not _ASSIGNMENT.fullmatch(words[0]):
                return False
            if any(c in line for c in ";&|`"):
                return False
    except (OSError, RuntimeError, ValueError):
        return False
    return False


def nvm_refused(output: str, prefix: Path) -> bool:
    """Whether a step's `output` holds nvm's refusal of the job's `prefix`.
    nvm_die_on_prefix names the variable it found and its value, and the
    job's is NPM_CONFIG_PREFIX, the one spelling isolate_npm_global leaves.
    Only the job's own value counts: a prefix the workflow names, or one the
    step's own script exports, is refused on a runner too."""
    said = ('nvm is not compatible with the "NPM_CONFIG_PREFIX" environment variable: '
            f'currently set to "{prefix}"')
    return said in output


def isolate_npm_global(env: dict[str, str], prefix: Path, workflow_keys: list[str],
                       script: str) -> str:
    """Point npm's global prefix in a step's `env` at `prefix`, and put its
    bins first on PATH. `env` already holds the workflow's env, and
    `workflow_keys` names what the workflow set there itself (its env: and
    $GITHUB_ENV, with a value): a prefix it names wins, as on a runner. Any
    other is replaced: the caller's, in any spelling, or a `${{ }}` one that
    only the hosted run can set (unset, npm would fall back to this host's).
    A step whose `script` uses nvm gets no prefix variable, only the PATH
    entries; the return value is then why (NVM_NOTE), and "" otherwise."""
    named = {k for k in workflow_keys if k.lower() == "npm_config_prefix"}
    # npm reads npm_config_* in any case, and the LAST in the environment
    # wins, so a caller's stray lower-case npm_config_prefix (nvm warns about
    # one) would decide by environment order. No other spelling survives.
    for key in [k for k in env if k.lower() == "npm_config_prefix" and k not in named]:
        del env[key]
    why = ""
    if not named:
        if uses_nvm(script):
            why = NVM_NOTE
        else:
            env["NPM_CONFIG_PREFIX"] = str(prefix)
    # npm links global bins into <prefix>/bin, except on Windows, where they
    # sit in the prefix itself. Both go first. With no PATH at all (`env -i`),
    # the rest is exec's default, os.defpath: the prefix alone has no bash.
    env["PATH"] = os.pathsep.join([str(prefix / "bin"), str(prefix), env.get("PATH") or os.defpath])
    return why


# ─── 6. The shell a step runs in ─────────────────────────────────────────────
# The one expression a working-directory commonly holds, and the one this
# runner can evaluate: the workspace is the checkout it runs in.
_WORKSPACE_EXPR = re.compile(r"\$\{\{\s*github\.workspace\s*\}\}")


def workdir_unknowable(working_directory: str) -> bool:
    """True when a working-directory names runner context other than the
    workspace (`${{ runner.temp }}`, `${{ matrix.dir }}`): a directory this
    runner cannot know. Joined to the checkout as text, it crashed the run."""
    return "${{" in _WORKSPACE_EXPR.sub("", working_directory)


def step_cwd(working_directory: str | None, repo: Path) -> Path:
    """Where a run step starts: its working-directory relative to the checkout
    (an absolute one stands alone, as on GitHub), or the checkout itself."""
    if not working_directory:
        return repo
    return repo / _WORKSPACE_EXPR.sub(lambda _: str(repo), working_directory)


def attempt(script: str, cwd: Path, env: dict[str, str],
            timeout: StepLimit) -> tuple[int, float, str, bool]:
    """Run one step once: (exit code, seconds, all its output, timed out). A
    timeout reports exit 124, like coreutils `timeout`; only the flag tells
    it apart from a step that exits 124 itself. A limit that follows the
    load is rechecked every STEP_LIMIT_RECHECK seconds while the step runs;
    a fixed one is a single wait, as in subprocess.run, whose handling of a
    timeout and an interrupt this keeps."""
    t0 = time.time()
    with subprocess.Popen(
        ["bash", "-eo", "pipefail", "-c", script],
        cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        # A hosted runner gives a step no interactive stdin. Inheriting
        # the terminal's instead means one `read` anywhere in a suite
        # hangs the whole run with no output and no clue why — measured
        # at 13 minutes and 9% CPU before this was added.
        stdin=subprocess.DEVNULL,
    ) as proc:
        try:
            while True:
                left = max(timeout.seconds - (time.time() - t0), 0.0)
                try:
                    out, err = proc.communicate(
                        timeout=min(left, STEP_LIMIT_RECHECK) if timeout.follows_load else left)
                    return proc.returncode, time.time() - t0, (out or "") + (err or ""), False
                except subprocess.TimeoutExpired as exc:
                    # communicate() keeps what it read: waiting again loses nothing.
                    timeout.recheck()
                    if time.time() - t0 < timeout.seconds:
                        continue
                    proc.kill()
                    if os.name == "nt":
                        partial: tuple[str | bytes | None, ...] = proc.communicate()
                    else:
                        # The exception carries the output so far. Reading the
                        # pipes to their end would wait on any child of the
                        # step that still holds them.
                        proc.wait()
                        partial = (exc.stdout, exc.stderr)
                    # text=True is not applied to the partial output a timeout carries.
                    parts = [p.decode("utf-8", "replace") if isinstance(p, bytes) else (p or "")
                             for p in partial]
                    return 124, time.time() - t0, "".join(parts), True
        except BaseException:  # an interrupt included: never leave the step running
            proc.kill()
            raise


# A failed step's record keeps its last lines. A suite prints its summary there,
# and often not the case that failed: a gate on 2026-11-29 recorded
# "1 FAILED / 176 passed" of tests/test-hooks.sh with the one ✗ line far above
# the 40 it kept, and fast-run hands a worker only that tail. So the tail ends
# with the lines above it that look like a failure, colour codes removed.
_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
# The mark a shell suite (✗), Jest (✕), node's test runner (✖), Vitest (×) or
# Playwright and Swift Testing (✘) puts before a failed case; FAIL or FAILED (pytest, unittest, go, a self-test); TAP's
# `not ok`; go's `--- FAIL`; and a Python assertion or traceback.
FAILURE_LINE = re.compile(r"^\s*(?:[✗✕✖]|[×✘]\s|FAIL(?:ED)?\b|not ok\b|--- FAIL\b)"
                          r"|AssertionError|Traceback \(most recent call last\)")
# A test that passed, whatever its name says: a suite about failures has names like
# `test_undone[AssertionError not a failure]`. The mark or word comes first (Jest,
# node, Vitest, Playwright; TAP; go; dotnet test), or the result last (pytest -v;
# unittest -v and cargo), and pytest-xdist puts it before the name. A line that
# begins with a failure's mark is never one: `✗ the installer prints ... ok`.
PASSED_TEST = re.compile(r"^(?!\s*(?:[✗✕✖×✘]|(?:--- )?FAIL|not ok\b))(?:"
                         r"\s*(?:[✓✔]\s|ok \d|--- PASS\b|Passed\b)"
                         r"|\S+::.*\s(?:PASSED|SKIPPED|XFAIL|XPASS)(?: \(.*\))?(?:\s+\[\s*\d+%\])?$"
                         r"|\[gw\d+\]\s+\[\s*\d+%\]\s+(?:PASSED|SKIPPED|XFAIL|XPASS)\b"
                         r"|.*\.\.\. ok$)")
# The detail line a shell suite prints under its ✗: `    → want='1' got='7'`.
FAILURE_DETAIL = re.compile(r"^\s+→")
FAILURE_LINES_SHOWN = 10
FAILURE_LINE_CHARS = 160


def failure_lines(lines: list[str]) -> list[str]:
    """The lines that look like a failure, each with the detail line under it."""
    found: list[str] = []
    after_failure = False
    for raw in lines:
        line = _ANSI.sub("", raw).rstrip()
        failed = FAILURE_LINE.search(line) and not PASSED_TEST.search(line)
        if failed or (after_failure and FAILURE_DETAIL.match(line)):
            found.append(line[:FAILURE_LINE_CHARS])
            after_failure = True
        else:
            after_failure = False
    return found


# A failed test as runners print it while the suite still runs. FAILURE_LINE knows
# the lines of a summary, and a suite its time limit stopped never got that far.
# pytest's and unittest's dots with an F or E among them; then one line per test
# with the result last (pytest -v, cargo, unittest -v), and pytest-xdist's; then
# Vitest's line of a file, dotnet test's `  Failed A.B [1 s]` and XCTest's.
_RUNNING_FAILURE = re.compile(
    r"^(?:\S+\.py )?[.sxX]*[FE][.sxXFE]*(?:\s+\[\s*\d+%\])?$"
    r"|(?<!\b0 )\b(?:FAIL(?:ED)?|ERROR)(?:\s+\[\s*\d+%\])?$"
    r"|^\[gw\d+\]\s+\[\s*\d+%\]\s+(?:FAILED|ERROR)\b"
    r"|^\s*❯ .*\|\s*[1-9]\d* failed\b"
    r"|^\s+Failed \S.*\[[^\]]*\bm?s\]$"
    r"|^Test Case '.*' failed \(")


def shows_failure(output: str) -> bool:
    """Whether a run that was stopped before its end had shown a failure by then."""
    lines = [_ANSI.sub("", raw).rstrip() for raw in output.splitlines()]
    return bool(failure_lines(lines)) or any(
        _RUNNING_FAILURE.search(line) and not PASSED_TEST.search(line) for line in lines)


def step_tail(note: str, output: str, lines: int) -> str:
    """A step's last `lines` lines of output, under its npm note if it has one,
    then the lines above them that look like a failure (at most
    FAILURE_LINES_SHOWN): a reader that keeps only the end still sees them."""
    every = output.splitlines()
    kept = every[-lines:]
    found = failure_lines(every[:len(every) - len(kept)])
    footer = []
    if found:
        footer.append(f"ci-local: {len(found)} line(s) above these last {len(kept)} look like a failure:")
        footer.extend(found[:FAILURE_LINES_SHOWN])
        if len(found) > FAILURE_LINES_SHOWN:
            footer.append(f"ci-local: and {len(found) - FAILURE_LINES_SHOWN} more above them")
    return "\n".join(filter(None, [note, "\n".join(kept), "\n".join(footer)]))


def attempt_in_prefix(script: str, cwd: Path, env: dict[str, str], files: JobFiles,
                      timeout: StepLimit, say=None) -> tuple[int, float, str, bool, str]:
    """Run one step on the job's runner files: (exit code, seconds, output,
    timed out, why), why being NVM_REFUSED's text when it ran again and ""
    otherwise. nvm, loaded where the step's text does not show it (a script,
    an eval), can refuse the job's prefix and deactivate itself: the attempt
    failed, or passed on another node. Its result is then discarded and the
    step runs once more without the prefix, on fresh runner files, so the
    discarded attempt's $GITHUB_ENV and $GITHUB_PATH writes are dropped;
    nothing else it did is undone. The prefix leaves `env` itself, so a flake
    rerun after it runs without it too. Not after a timeout, like the flake
    rerun, and not a rerun: --no-rerun leaves it alone. `say`, when given,
    is where the line saying it ran again goes."""
    if env.get("NPM_CONFIG_PREFIX") == str(files.npm_prefix) and entry_loads_nvm(script, cwd, files.workspace):
        env.pop("NPM_CONFIG_PREFIX")
        if say:
            say(f"{NVM_NOTE} … ", end="")
        return (*attempt(script, cwd, {**env, **files.begin_step()}, timeout), NVM_NOTE)
    rc, elapsed, out, timed_out = attempt(script, cwd, {**env, **files.begin_step()}, timeout)
    if timed_out or not nvm_refused(out, files.npm_prefix):
        return rc, elapsed, out, timed_out, ""
    env.pop("NPM_CONFIG_PREFIX", None)
    why = NVM_REFUSED.format(rc)
    if say:
        say(f"nvm refused the job's npm prefix (exit {rc}), running it again "
            "without it … ", end="")
    rc, redo, out, timed_out = attempt(script, cwd, {**env, **files.begin_step()}, timeout)
    return rc, elapsed + redo, out, timed_out, why


# A fixed per-step timeout reads a loaded host as a hang. On a 32-core box at
# load ~80, this repository's pytest step took 1,914 s against 528 s on a quiet
# one, so the 900 s that suits a quiet machine killed a step that was only
# waiting for CPU, and a timed-out step is never rerun. The default therefore
# scales with how oversubscribed the host is: 900 s at or below one runnable
# task per CPU, up to 4x (3,600 s) so a real hang still ends. It is read when
# the run starts and again every STEP_LIMIT_RECHECK seconds while a step runs,
# and it only rises. Jobs run at once load the host after that first reading,
# and so does another user's job that starts halfway through a step; a step
# that a passing spike slowed keeps the limit the spike called for.
# A workflow that writes timeout-minutes says how long its suite may need, so a
# step gets at least that: its own, else its job's (on GitHub a budget for all the
# job's steps, so for one of them it is an upper bound). Measured on one repository's
# after-merge runs up to 2026-12-30: a suite of about 23 minutes, allowed 60 by its
# workflow, was stopped at 900-1,278 s every time and read as a failure.
# --timeout sets it outright, and it never moves.
STEP_TIMEOUT_BASE = 900
STEP_TIMEOUT_MAX_FACTOR = 4.0
STEP_LIMIT_RECHECK = 30


def default_step_timeout(load1: float | None, cpus: int | None) -> tuple[int, str]:
    """(seconds, why) for the default step timeout, from the 1-minute load
    average and the CPU count. Either unknown (no os.getloadavg on Windows)
    falls back to the base."""
    if not load1 or not cpus or cpus < 1:
        return STEP_TIMEOUT_BASE, f"{STEP_TIMEOUT_BASE} s, load unknown"
    factor = min(max(load1 / cpus, 1.0), STEP_TIMEOUT_MAX_FACTOR)
    return (int(STEP_TIMEOUT_BASE * factor),
            f"{STEP_TIMEOUT_BASE} s x {factor:.1f}, load {load1:.0f} on {cpus} CPUs")


def workflow_limit(value: str) -> int:
    """A `timeout-minutes:` in seconds; 0 when it is no plain number above zero
    (a `${{ }}` one only the hosted run can evaluate), which reads as not written."""
    text = scalar(value)
    return math.ceil(float(text) * 60) if re.fullmatch(r"\d+(?:\.\d+)?", text) else 0


def host_load() -> tuple[float | None, int | None]:
    try:
        load1 = os.getloadavg()[0]
    except (AttributeError, OSError):
        load1 = None
    return load1, os.cpu_count()


class StepLimit:
    """One step's time limit, in seconds. --timeout's never moves. The
    default's starts at the workflow's own limit when that is longer, and
    follows the load: recheck() raises it to what the host's load now calls
    for, and never lowers it."""

    def __init__(self, seconds: int, follows_load: bool = False, workflow: int = 0) -> None:
        self.start = max(seconds, workflow) if follows_load else seconds
        self.from_workflow = self.start > seconds
        self.seconds = self.start
        self.follows_load = follows_load

    def recheck(self) -> None:
        if self.follows_load:
            self.seconds = max(self.seconds, default_step_timeout(*host_load())[0])

    def exceeded(self) -> str:
        """Why a step it stopped has no result."""
        return (f"exceeded the {self.seconds}s step timeout"
                + (", the workflow's timeout-minutes" if self.from_workflow and self.seconds == self.start else "")
                + (f", raised from {self.start}s with the host's load" if self.seconds > self.start else "")
                + " (--timeout N raises it)")


# ─── Actions that only prepare the runner ────────────────────────────────────
# Skipping one leaves nothing untested. Every other action — a lint action, a
# local composite (`./.github/actions/test`), a test-runner action — is a gate
# the hosted run executes and this runner does not. Known by its whole name: any
# path with `setup-` in it counted before, so `example/ci/setup-and-test` was
# left out of a pass without a word. One missing here makes a run PARTIAL and is
# named there. gradle/actions/setup-gradle is missing on purpose: up to v3 it
# also ran a build, `with: arguments: test`.
_SETUP_ACTIONS = frozenset("""
    actions/checkout actions/cache actions/cache/restore actions/cache/save
    actions/upload-artifact actions/download-artifact
    actions/setup-dotnet actions/setup-elixir actions/setup-go
    actions/setup-haskell actions/setup-java actions/setup-node
    actions/setup-python actions/setup-ruby
    android-actions/setup-android astral-sh/setup-uv aws-actions/setup-sam
    azure/setup-helm azure/setup-kubectl denoland/setup-deno
    docker/setup-buildx-action docker/setup-compose-action
    docker/setup-docker-action docker/setup-qemu-action erlef/setup-beam
    google-github-actions/setup-gcloud hashicorp/setup-terraform
    julia-actions/setup-julia maxim-lobanov/setup-xcode mlugg/setup-zig
    nttld/setup-ndk oven-sh/setup-bun pnpm/action-setup r-lib/actions/setup-pandoc
    r-lib/actions/setup-r replicate/setup-cog ruby/setup-ruby
    shivammathur/setup-php supabase/setup-cli swift-actions/setup-swift
""".split())


def is_setup_action(uses: str) -> bool:
    name, at, _ = uses.lower().partition("@")
    # No @: a ./local composite or a docker://image, which may be anything.
    return bool(at) and name in _SETUP_ACTIONS


def is_upload(uses: str | None) -> bool:
    """The one step whose continue-on-error changes nothing here: this runner never
    uploads, and no check can fail or pass by it. Any other step that may fail has a
    result the job goes on without, which this runner does not model."""
    name, _, _ = (uses or "").lower().partition("@")
    return name == "actions/upload-artifact"


# ─── Emulating actions/setup-python ──────────────────────────────────────────
# A hosted runner's `actions/setup-python` hands the job an ISOLATED Python, so
# `pip install` in a later step just works. A developer machine usually has a
# distribution-managed Python that refuses it outright (PEP 668,
# "externally-managed-environment"), which made two of this repository's five
# jobs fail locally for a reason that has nothing to do with the code.
#
# Reporting that as a build failure would be wrong, and skipping the job would
# hide real coverage. So provide what the action provides: a venv, created once
# per repository, reused across runs, kept OUT of the working tree so it can
# never be committed or confuse a `git status`. A job in a copy of the checkout
# (Workspaces, below) gets one of its own, beside the copy, removed with it:
# two jobs' `pip install` into one venv at once would race.

def venv_for(repo: Path) -> Path:
    import hashlib

    cache = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    digest = hashlib.sha256(str(repo).encode()).hexdigest()[:10]
    return cache / "clade" / "ci-local" / f"{repo.name}-{digest}" / "venv"


# The action installs the version its `python-version` names; a venv of this
# interpreter alone ran every job on it, so a package declaring
# requires-python <3.12 failed to install on a 3.12 host and read as a red gate.
# An exact minor version is looked up as pythonX.Y on PATH, and each gets a venv
# of its own beside the default one. One this host lacks: the job runs on this
# interpreter, and the record says so (other_python).

def python_for(version: str) -> tuple[str, str, str]:
    """(interpreter, venv suffix, note) for a setup-python `python-version`.
    "3.11", "3.11.9" and "3.11.x" name a minor version; anything else (none,
    "3.x", a range, pypy, an expression) is served by this interpreter."""
    m = re.fullmatch(r"\s*(\d+)\.(\d+)(?:\.[0-9x*]+)?\s*", version or "")
    if not m or (int(m.group(1)), int(m.group(2))) == sys.version_info[:2]:
        return sys.executable, "", ""
    name = f"python{m.group(1)}.{m.group(2)}"
    found = shutil.which(name)
    if found:
        return found, f"{m.group(1)}.{m.group(2)}", ""
    have = "%d.%d" % sys.version_info[:2]
    return sys.executable, "", f"setup-python asks for {version.strip()}; no {name} on PATH, so this job ran on {have}"


def setup_python_env(steps, venv: Path, say=None) -> tuple[Path | None, str]:
    """What a job's first actions/setup-python step gives its later steps:
    (the venv's bin dir, None without such a step or a venv; the note when this
    host lacks the Python it names, else ""). `steps` are ci-local.py's Steps."""
    action = next((s for s in steps if s.uses and "actions/setup-python" in s.uses), None)
    if action is None:
        return None, ""
    python, suffix, note = python_for(action.with_.get("python-version", ""))
    if note and say:
        say(f"    · {note}")
    if suffix:
        venv = venv.with_name(f"{venv.name}-{suffix}")
    return ensure_python_env(venv, say, python), note


def ensure_python_env(venv: Path, say=None, python: str = sys.executable) -> Path | None:
    """Create/reuse the venv that stands in for actions/setup-python, made by
    `python`; `say`, when given, is where its one line goes."""
    bindir = venv / ("Scripts" if platform.system() == "Windows" else "bin")
    if (bindir / "python").exists() or (bindir / "python.exe").exists():
        return bindir
    if say:
        say(f"    · creating the python env actions/setup-python would give ({venv})")
    venv.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [python, "-m", "venv", str(venv)],
        capture_output=True, text=True, stdin=subprocess.DEVNULL,
    )
    if proc.returncode != 0:
        if say:
            say(f"      could not create it: {proc.stderr.strip()[:120]}")
        return None
    return bindir


# ─── The tree a record judges ────────────────────────────────────────────────

def checkout_state(repo: Path) -> tuple[str | None, bool | None]:
    """(HEAD sha, whether the tree differs from it) at the start of a run; (None, None) outside git.

    A record that names a commit it did not test alone certifies nothing, so an
    uncommitted edit or an untracked file (ignored files excepted) marks it dirty.
    """
    try:
        head = subprocess.run(["git", "-C", str(repo), "rev-parse", "--verify", "HEAD"],
                              capture_output=True, text=True, timeout=30)
        if head.returncode != 0:
            return None, None
        status = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"],
                                capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None, None
    if status.returncode != 0:
        return head.stdout.strip(), None
    return head.stdout.strip(), bool(status.stdout.strip())


# ─── Jobs at once ────────────────────────────────────────────────────────────
# A hosted run starts every job at once, each on a machine of its own with a
# fresh checkout, so it takes as long as its longest job. ci-local.py ran its
# jobs one after another in the developer's checkout, so it took their SUM. To
# run them at once each job needs what a runner gives it, a checkout of its
# own: in a shared tree, a job that edits files in place (this repository's
# self-test mutations rewrite a script, run it and put it back) would show
# its edits to every job beside it.

def say_now(text: str = "", end: str = "\n") -> None:
    """A job's line, printed as it happens: the one-at-a-time `say`."""
    print(text, end=end, flush=True)


def positive_int(text: str) -> int:
    """argparse type for --jobs: a whole number of at least 1."""
    value = int(text)
    if value < 1:
        raise ValueError(text)
    return value


def default_jobs(runnable: int, cpus: int | None) -> int:
    """Jobs to run at once without --jobs: every runnable job, up to half the
    CPUs, at least one. Each job is a tree of subprocesses that want CPUs too."""
    return max(1, min(runnable, (cpus or 2) // 2))


def copy_blocker(repo: Path) -> str:
    """Why a per-job copy of `repo` would not hold what its jobs need ("" when it would)."""
    try:
        top = subprocess.run(["git", "-C", str(repo), "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return "git did not answer"
    if top.returncode != 0:
        return "not a git checkout"
    if Path(top.stdout.strip()).resolve() != repo.resolve():
        return "not the top level of its git checkout"
    if (repo / ".gitmodules").exists():
        return "it has submodules, which a copy would not carry"
    attrs = repo / ".gitattributes"
    if attrs.is_file() and "filter=lfs" in attrs.read_text(encoding="utf-8", errors="replace"):
        return "it uses Git LFS, which a copy would not carry"
    return ""


def _git(args: list[str], cwd: Path, data: bytes = b"") -> bytes:
    """git's stdout; RuntimeError naming the command and its stderr when it fails.
    git reads `data` on its stdin, and with none an empty one: never the terminal."""
    try:
        proc = subprocess.run(["git", *args], cwd=cwd, input=data, capture_output=True, timeout=600)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"git {args[0]} timed out") from exc
    if proc.returncode != 0:
        raise RuntimeError(f"git {args[0]}: {proc.stderr.decode('utf-8', 'replace').strip()[:200]}")
    return proc.stdout


def _git_out(args: list[str], cwd: Path) -> str:
    """git's stdout, stripped, or "" when it fails (an unset config key, a detached HEAD)."""
    proc = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, timeout=60)
    return proc.stdout.strip() if proc.returncode == 0 else ""


def snapshot_checkout(repo: Path, dest: Path) -> None:
    """Make `dest` a checkout of what `repo` holds now, the way a fresh checkout
    on a runner would see it: the same HEAD on the same branch name (with its
    upstream), the same remotes and remote-tracking refs, a partial clone's
    promisor settings, the tracked changes, staged or not, and the untracked
    files git does not ignore. Not the ignored files: a runner's checkout has
    no build output, venv or node_modules either. Objects are shared with
    `repo` (git clone --shared), so this costs a checkout, not a clone.
    RuntimeError or OSError when it cannot."""
    _git(["clone", "--quiet", "--shared", "--no-checkout", str(repo), str(dest)], repo)
    head = _git(["rev-parse", "HEAD"], repo).decode().strip()
    branch = _git_out(["symbolic-ref", "--quiet", "--short", "HEAD"], repo)
    # The clone calls repo's own branches origin/*: give it repo's remotes instead.
    for name in _git(["remote"], dest).decode().split():
        _git(["remote", "remove", name], dest)
    for name in _git(["remote"], repo).decode().split():
        _git(["remote", "add", name, _git(["remote", "get-url", name], repo).decode().strip()], dest)
    # A partial clone (`--filter=blob:none`) fetches an object it lacks from its
    # promisor remote when something reads it. The copy shares only the objects
    # repo holds, and without repo's promisor settings it calls the rest missing:
    # a test that read history failed in the copy and passed in the checkout.
    promisor = _git_out(["config", "--local", "--get-regexp",
                         r"^(extensions\.partialclone|remote\..*\.(promisor|partialclonefilter))$"], repo)
    for line in promisor.splitlines():
        key, _, value = line.partition(" ")
        _git(["config", key, value], dest)
    _git(["fetch", "--quiet", "--no-tags", str(repo), "+refs/remotes/*:refs/remotes/*"], dest)
    _git(["checkout", "--quiet", *(["-B", branch] if branch else ["--detach"]), head], dest)
    for other in _git(["for-each-ref", "--format=%(refname)", "refs/heads/"], dest).decode().split():
        if other != f"refs/heads/{branch}":
            _git(["update-ref", "-d", other], dest)
    for key in ("remote", "merge") if branch else ():
        value = _git_out(["config", f"branch.{branch}.{key}"], repo)
        if value:
            _git(["config", f"branch.{branch}.{key}", value], dest)
    diff = _git(["diff", "--binary", "HEAD"], repo)
    if diff:
        _git(["apply", "--binary", "--whitespace=nowarn"], dest, diff)
    for raw in _git(["ls-files", "-z", "--others", "--exclude-standard"], repo).split(b"\0"):
        if raw:
            rel = os.fsdecode(raw)
            src, dst = repo / rel, dest / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            if src.is_dir() and not src.is_symlink():
                shutil.copytree(src, dst, symlinks=True)
            else:
                shutil.copy2(src, dst, follow_symlinks=False)


def remove_tree(path: Path) -> None:
    """Remove `path`, including what a job left read-only (a test's chmod 0500 dir)."""
    def retry(func, target, _exc) -> None:
        try:
            os.chmod(os.path.dirname(target), 0o700)
            os.chmod(target, 0o700)
            func(target)
        except OSError:
            pass
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=retry)
    else:
        shutil.rmtree(path, onerror=retry)


class Workspaces:
    """Where each job of one run works, and with what.

    Several jobs at once: under one temporary root, job i gets job-i/<repo
    name> (a snapshot_checkout copy), job-i/venv and job-i/home, all removed by
    close(). One at a time, or when a copy cannot hold what a job needs (`why`
    says which): the checkout itself, the venv kept for it between runs, and
    one --clean-home HOME for every job, as before. `stop` is set when the run
    is interrupted."""

    def __init__(self, repo: Path, count: int, at_once: int) -> None:
        self.repo = repo
        self.root: Path | None = None
        self._home: Path | None = None
        self.stop = threading.Event()
        if count <= 1 or at_once <= 1:
            self.why = "one job to run" if count <= 1 else "one job at a time"
        else:
            self.why = copy_blocker(repo) or self._copy(count)
        self.kind = "in place" if self.why else "clone"
        self.at_once = 1 if self.why else min(at_once, count)

    def _copy(self, count: int) -> str:
        """Copy the checkout once per job: "" when done, else why it could not."""
        root = Path(tempfile.mkdtemp(prefix="ci-local-ws-"))
        try:
            first = root / "job-0" / self.repo.name
            first.parent.mkdir()
            snapshot_checkout(self.repo, first)
            for i in range(1, count):
                (root / f"job-{i}").mkdir()
                shutil.copytree(first, root / f"job-{i}" / self.repo.name, symlinks=True)
        except (RuntimeError, OSError) as exc:
            remove_tree(root)
            return f"the checkout could not be copied: {exc}"
        self.root = root
        return ""

    def checkout(self, i: int) -> Path:
        return self.root / f"job-{i}" / self.repo.name if self.root else self.repo

    def venv(self, i: int) -> Path:
        return self.root / f"job-{i}" / "venv" if self.root else venv_for(self.repo)

    def home(self, i: int) -> Path:
        """Job i's --clean-home HOME: its own when jobs run at once, else one for all."""
        if self.root:
            home = self.root / f"job-{i}" / "home"
        else:
            if self._home is None:
                self._home = Path(tempfile.mkdtemp(prefix="ci-local-home-"))
            home = self._home
        (home / ".claude").mkdir(parents=True, exist_ok=True)
        return home

    def home_note(self) -> str:
        return f"{self.root}/job-*/home, one per job" if self.root else str(self.home(0))

    def note(self) -> str:
        if self.root:
            return f"{self.at_once} at once, each in its own copy of the checkout under {self.root}"
        return f"one at a time, in the checkout itself ({self.why})"

    def close(self) -> None:
        if self.root:
            remove_tree(self.root)


def run_each(items: list, spaces: Workspaces, echo: bool, fn) -> list:
    """fn(i, item, say) for each item, spaces.at_once at a time, results in item
    order. One at a time, `say` prints as it goes. Several at once, an item's
    lines are held and printed together when it ends, so two jobs' steps never
    interleave, and Ctrl-C or SIGTERM sets spaces.stop: no step starts after it,
    and the run waits for the steps already running."""
    if spaces.at_once <= 1:
        return [fn(i, item, say_now) for i, item in enumerate(items)]
    lock = threading.Lock()

    def one(i: int, item):
        held: list[str] = []
        try:
            return fn(i, item, lambda text="", end="\n": held.append(text + end))
        finally:
            if echo and held:
                with lock:
                    print("".join(held), end="", flush=True)

    def interrupt(_signum, _frame):
        raise KeyboardInterrupt
    previous = signal.signal(signal.SIGTERM, interrupt)
    pool = ThreadPoolExecutor(max_workers=spaces.at_once)
    try:
        futures = [pool.submit(one, i, item) for i, item in enumerate(items)]
        return [f.result() for f in futures]
    except BaseException:
        spaces.stop.set()
        raise
    finally:
        pool.shutdown(wait=True)
        signal.signal(signal.SIGTERM, previous)
