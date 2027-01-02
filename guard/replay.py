"""Offline Linux replay. Compare answers, never log a payload or execute its text."""
import argparse
from collections import Counter
import concurrent.futures
import ctypes
import errno
import json
import os
from pathlib import Path
import resource
import socket
import stat
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent


def offline():
    # Apply before creating threads. Descendants inherit the filter across exec.
    # Do not fall back to an unsandboxed run on unsupported systems.
    lib = ctypes.CDLL("libseccomp.so.2")
    lib.seccomp_init.argtypes = [ctypes.c_uint32]
    lib.seccomp_init.restype = ctypes.c_void_p
    lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    lib.seccomp_rule_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint]
    lib.seccomp_load.argtypes = [ctypes.c_void_p]
    lib.seccomp_release.argtypes = [ctypes.c_void_p]
    allow = 0x7FFF0000
    block = 0x00050000 | errno.EPERM
    context = lib.seccomp_init(allow)
    if not context:
        raise RuntimeError
    try:
        for name in (b"socket", b"connect", b"bind", b"listen", b"accept", b"accept4",
                     b"sendto", b"sendmsg", b"sendmmsg", b"io_uring_setup"):
            number = lib.seccomp_syscall_resolve_name(name)
            if number < 0 or lib.seccomp_rule_add(context, block, number, 0):
                raise RuntimeError
        if lib.seccomp_load(context):
            raise RuntimeError
    finally:
        lib.seccomp_release(context)
    try:
        socket.socket(socket.AF_INET, socket.SOCK_STREAM).close()
    except OSError as error:
        if error.errno == errno.EPERM:
            return
    raise RuntimeError


def load_samples(source):
    fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, encoding="utf-8") as stream:
        info = os.fstat(fd)
        if not (stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
                and stat.S_IMODE(info.st_mode) == 0o600 and info.st_nlink == 1):
            raise ValueError
        commands = json.load(stream)
    if not isinstance(commands, list) or not commands or not all(isinstance(c, str) for c in commands):
        raise ValueError
    return commands


def capture(argv, payload, env, cwd, codex):
    # The subprocess argv only names the fixed hook and its fixed options.
    # The proposed command exists only inside the JSON on its stdin.
    try:
        p = subprocess.run(argv, input=payload, env=env, cwd=cwd, capture_output=True,
                           timeout=18, close_fds=True)
        if p.returncode or p.stderr:
            return "error", None
        if not p.stdout.strip():
            return "pass", None
        out = json.loads(p.stdout)["hookSpecificOutput"]
        if out.get("hookEventName") != "PreToolUse":
            return "error", None
        decision = out.get("permissionDecision")
        if decision == "deny" and out.get("permissionDecisionReason"):
            return "deny", None
        if "updatedInput" in out and decision == ("allow" if codex else None):
            changed = out["updatedInput"]["command"]
            if isinstance(changed, str) and changed:
                return "rewrite", changed
        if not decision and out.get("additionalContext") and "updatedInput" not in out:
            message = out["additionalContext"]
            for match, tag in (("pgrep -f", "process-search"), ("while read", "input-loop"),
                               ("Shared checkout", "checkout"), ("depends on", "storage"),
                               ("subagent", "wait"), ("zsh", "shell")):
                if match in message:
                    return "warn", tag
            return "warn", "other"
    except (OSError, subprocess.SubprocessError, TypeError, KeyError, ValueError, AttributeError):
        pass
    return "error", None


def compare(item, programs, directory):
    index, text = item
    # No caller-supplied cwd, git config, startup file, session or credentials.
    with tempfile.TemporaryDirectory(dir=directory) as sandbox:
        home, cwd = Path(sandbox) / "home", Path(sandbox) / "checkout"
        home.mkdir(mode=0o700)
        cwd.mkdir(mode=0o700)
        # Never resolve a proposed "cd" into a live checkout through a Git probe.
        env = dict(PATH=f"{directory}/tools:/usr/bin:/bin", HOME=str(home), SHELL="/bin/bash", LC_ALL="C.UTF-8",
                   GIT_CEILING_DIRECTORIES=sandbox, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null",
                   GIT_TERMINAL_PROMPT="0", GIT_ALLOW_PROTOCOL="", CLADE_GSC_PROC_ROOT=str(home / "no-proc"))
        event = {"tool_name": "Bash", "tool_input": {"command": text}, "cwd": str(cwd)}
        payload = json.dumps(event).encode()
        answers = [capture(argv, payload, env, cwd, i % 2 == 1) for i, argv in enumerate(programs)]
    kinds = [a[0] for a in answers]
    changes = [("rewrite" in (kinds[i], kinds[i + 2])) and answers[i][1] != answers[i + 2][1]
               for i in range(2)]
    warnings = [detail if kind == "warn" else None for kind, detail in answers]
    if len(set(kinds)) == 1 and not any(changes) and "error" not in kinds:
        return kinds, None
    # Only a fixed vocabulary leaves the process. Even an unterminated quote,
    # a heredoc containing credentials or a child traceback cannot reach stdout.
    features = [name for needle, name in (
        ("<<", "heredoc"), ("$(", "substitution"), ("\x60", "backticks"),
        ("#", "comment-marker"), ("'", "single-quote"), ('"', "double-quote"),
        ("|", "pipe"), ("\n", "multiline"),
    ) if needle in text]
    return kinds, dict(row=index, legacy=kinds[:2], candidate=kinds[2:],
                       rewrite_changed=changes, warnings=warnings, features=features)


def check_baseline(programs, directory):
    # Some shell helpers fail silently when a dependency is absent. Refuse
    # even to open a sample until a known warning and denial survive the
    # exact same isolation used for replay.
    controls = [
        ("echo hello", ["pass", "pass"]),
        ("pgrep -af worker | head", ["warn", "pass"]),
        ("rm -rf ~", ["deny", "deny"]),
        ("git push -f origin topic", ["rewrite", "rewrite"]),
    ]
    for text, expected in controls:
        kinds, _ = compare((0, text), programs, directory)
        if kinds[:2] != expected:
            raise RuntimeError


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("samples", type=Path)
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=1)
    args = parser.parse_args()
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    binary = args.binary.resolve(strict=True)
    programs = [
        ["/bin/bash", "--noprofile", "--norc", ROOT / "configs/hooks/pre-tool-guardian.sh"],
        ["/usr/bin/python3", "-I", "-B", ROOT / "plugins/clade/hooks/pre_tool_guardian.py"],
        *[[binary, "hook", "guard", "--runtime", runtime, "--legacy-root", ROOT]
          for runtime in ("claude", "codex")],
    ]
    offline()
    counts = [Counter() for _ in programs]
    differences = []
    errors = 0
    with tempfile.TemporaryDirectory() as directory, concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        tools = Path(directory) / "tools"
        tools.mkdir(mode=0o700)
        (tools / "git").symlink_to("/usr/bin/false")
        check_baseline(programs, directory)
        samples = load_samples(args.samples)
        for kinds, row in pool.map(lambda item: compare(item, programs, directory), enumerate(samples, 1)):
            for tally, kind in zip(counts, kinds):
                tally[kind] += 1
            errors += int("error" in kinds)
            if row:
                differences.append(row)
    names = ["old_claude", "old_codex", "go_claude", "go_codex"]
    print(json.dumps(dict(network_blocked=True, total=len(samples), errors=errors,
                          counts=dict(zip(names, counts)), differences=differences)))
    return int(errors > 0)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit("Replay stopped. Check hook dependencies, the offline sandbox, private input permissions and JSON format.")
