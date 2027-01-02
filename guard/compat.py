"""Run unmodified hook suites with temporary adapters. Nothing is installed.

Claude's existing shell wire encoder (including its jq failure mode) runs
after Go. The suites also copy only shell source to test missing libraries
and mutate awk code. Those copies exercise the legacy fallback, not Go
mutations. The direct protocol tests in tests/ use no adapter.
"""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
SUITES = ("pre-tool-guardian", "guard-gate-exit", "guard-shared-checkout", "ephemeral-path",
          "codex-plugin", "kimi-hooks")
BRIDGE = r'''
_guard_dir=$(cd "$(dirname "$0")" && pwd)
if [[ -x "$_guard_dir/clade" ]]; then
  decision=$(printf '%s' "$INPUT" | "$_guard_dir/clade" hook guard --runtime claude --legacy-root "$CLADE_SOURCE") || exit 1
  [[ -n "$decision" ]] || exit 0
  decoded=$(printf '%s' "$decision" | python3 -I -c '
import json,sys
out=json.load(sys.stdin)["hookSpecificOutput"]
assert out["hookEventName"]=="PreToolUse"
if out.get("permissionDecision")=="deny":
    print("deny")
    print(out["permissionDecisionReason"],end="")
elif "updatedInput" in out:
    assert "permissionDecision" not in out
    print("rewrite")
    print(out["additionalContext"].replace("\n"," "))
    print(out["updatedInput"]["command"],end="")
else:
    assert "permissionDecision" not in out
    print("warn")
    print(out["additionalContext"],end="")
') || exit 1
  action=${decoded%%$'\n'*}
  data=${decoded#*$'\n'}
  case $action in
    deny) gd_deny "$data" ;;
    rewrite) GD_WAIT_WARN=""; gd_rewrite "${data#*$'\n'}" "${data%%$'\n'*}" ;;
    warn) gd_warn "$data" ;;
    *) exit 1 ;;
  esac
fi
'''
PYTHON = '''
import os, subprocess, json, sys
def invoke(payload):
    return subprocess.run([os.environ["CLADE_TEST_GUARD"], "hook", "guard", "--runtime",
                           "codex", "--legacy-root", os.environ["CLADE_SOURCE"]],
                          input=payload, stdout=subprocess.PIPE, check=True).stdout

def evaluate(command, branch=""):
    data = invoke(json.dumps({"tool_name":"Bash", "tool_input":{"command":command}}).encode())
    return json.loads(data) if data else None

if __name__ == "__main__":
    sys.stdout.buffer.write(invoke(sys.stdin.buffer.read()))
'''


KIMI_SOURCE = """#!/bin/bash
exec "$CLADE_TEST_GUARD" hook guard --runtime claude --legacy-root "$CLADE_SOURCE"
"""

CODEX = """
import importlib.util, os, sys
from pathlib import Path
source = Path(os.environ["CLADE_SOURCE"])
spec = importlib.util.spec_from_file_location("suite", source / "orchestrator/tests/test_codex_plugin.py")
suite = importlib.util.module_from_spec(spec)
spec.loader.exec_module(suite)
suite.PLUGIN_ROOT = Path(sys.argv[1])
suite._PLUGIN_PYCACHE = suite.PLUGIN_ROOT / "hooks/__pycache__"
suite.test_codex_guardian_denies_and_rewrites_supported_commands()
print("Codex guardian plugin contract passed")
"""


def adapters(folder: Path, binary: Path) -> dict:
    hook = ROOT / "configs/hooks/pre-tool-guardian.sh"
    shell = folder / hook.name
    source = hook.read_text()
    offset = source.index("\n# ─── Subagent waits")
    shell.write_text(source[:offset] + BRIDGE + source[offset:])
    shell.chmod(0o700)
    shutil.copytree(hook.parent / "lib", folder / "lib")
    (folder / "clade").symlink_to(binary)
    (folder / "hooks").mkdir()
    plugin = folder / "hooks/pre_tool_guardian.py"
    plugin.write_text(PYTHON)
    return dict(os.environ, CLADE_TEST_GUARD=str(binary), CLADE_SOURCE=str(ROOT),
                GUARDIAN_HOOK=str(shell), GUARDIAN_PY_HOOK=str(plugin),
                GATE_EXIT_HOOK=str(shell), GSC_TEST_HOOK=str(shell), EPH_GUARDIAN_HOOK=str(shell))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("suites", nargs="*")
    args = parser.parse_args()
    binary = args.binary.resolve(strict=True)
    with tempfile.TemporaryDirectory() as d:
        env = adapters(Path(d), binary)
        failed = []
        for suite in args.suites or SUITES:
            if suite not in SUITES:
                parser.error("unknown suite")
            if suite == "kimi-hooks":
                # Keep the real Kimi wire adapter, including its mutation tests.
                # The suite installs from this disposable tree into test homes.
                src = Path(d) / "kimi-source"
                shutil.copytree(ROOT, src, symlinks=True, ignore=shutil.ignore_patterns(
                    ".git", ".env", "build", "__pycache__", ".venv", "node_modules"
                ))
                hook = src / "configs/hooks/pre-tool-guardian.sh"
                hook.unlink()
                hook.write_text(KIMI_SOURCE)
                hook.chmod(0o700)
                env["KIMI_SRC_ROOT"] = str(src)
            argv = [sys.executable, "-I", "-c", CODEX, d] if suite == "codex-plugin" else [
                "bash", ROOT / "tests" / f"test-{suite}.sh"
            ]
            result = subprocess.run(argv, cwd=ROOT, env=env)
            if result.returncode:
                failed.append(suite)
        if failed:
            sys.exit("Failed: " + ", ".join(failed))


if __name__ == "__main__":
    main()
