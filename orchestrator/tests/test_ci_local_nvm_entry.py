"""Direct shell entrypoints must select their requested Node on the first attempt."""
import os
from pathlib import Path
import runpy

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "configs/scripts"
RUNNER = runpy.run_path(str(SCRIPTS / "ci_local_runner.py"))
LOAD = 'export NVM_DIR="$PWD/nvm-stub"\n. "$NVM_DIR/nvm.sh"\n'


@pytest.fixture
def job(tmp_path):
    workspace = tmp_path / "repo"
    workspace.mkdir()
    nvm = workspace / "nvm-stub"
    nvm.mkdir()
    (nvm / "nvm.sh").write_text("""
if test -n "${NPM_CONFIG_PREFIX:-}"; then
    echo 'nvm is not compatible with the "NPM_CONFIG_PREFIX" environment variable: currently set to "'"${NPM_CONFIG_PREFIX}"'"' >&2
    return 11
fi
NODE_CHOICE=requested
""")
    files = RUNNER["JobFiles"](workspace)

    def run(script, body, **overrides):
        entry = workspace / "build.sh"
        entry.write_text("#!/usr/bin/env bash\n" + body)
        entry.chmod(0o700)
        env = dict(HOME=str(tmp_path), PATH=os.environ["PATH"], **overrides)
        RUNNER["isolate_npm_global"](env, files.npm_prefix, list(overrides), script)
        rc, _, out, timed_out, why = RUNNER["attempt_in_prefix"](
            script, workspace, env, files, RUNNER["StepLimit"](10))
        assert rc == 0 and not timed_out, (rc, out)
        return out.strip(), why

    return run, files.npm_prefix


@pytest.mark.parametrize("command", ["bash build.sh", "./build.sh", "sh ./build.sh"])
def test_suppressed_refusal_uses_requested_node(job, command):
    run, prefix = job
    out, why = run(command, LOAD.rstrip() + ' 2>/dev/null\necho "${NODE_CHOICE:-host}"\n')
    assert out == "requested" and why == RUNNER["NVM_NOTE"]
    assert run("bash build.sh", 'echo "$NPM_CONFIG_PREFIX"\n') == (str(prefix), "")


def test_nonrepeatable_setup_runs_once(job):
    run, _ = job
    out, why = run("./build.sh", 'set -e\nmkdir out\n' + LOAD + 'echo "$NODE_CHOICE"\n')
    assert out == "requested" and why == RUNNER["NVM_NOTE"]


def test_named_prefix_still_wins(job):
    run, _ = job
    out, why = run("./build.sh", LOAD + 'echo "$NPM_CONFIG_PREFIX"\n', NPM_CONFIG_PREFIX="chosen")
    assert "chosen" in out.splitlines() and not why


@pytest.mark.parametrize("text", [
    '# . "$NVM_DIR/nvm.sh"\n', 'echo "nvm.sh" >/dev/null\n',
    'cat >/dev/null <<EOF\n. "$NVM_DIR/nvm.sh"\nEOF\n',
    'echo "documentation\n. foo/nvm.sh\n" >/dev/null\n',
])
def test_script_text_is_not_a_command(job, text):
    run, prefix = job
    assert run("bash build.sh", text + 'echo "$NPM_CONFIG_PREFIX"\n') == (str(prefix), "")


def test_scan_is_bounded_to_one_checkout_shell_entrypoint(tmp_path):
    workspace = tmp_path / "repo"
    workspace.mkdir()
    path = workspace / "build.sh"
    path.write_text(LOAD)
    detect = RUNNER["entry_loads_nvm"]
    assert detect("bash build.sh", workspace, workspace)
    for step in ["bash $FILE", "bash build.sh | tee out", "bash build.sh\nother", "echo ./build.sh"]:
        assert not detect(step, workspace, workspace)
    for data in [b"\xff\n", b"x" * 65537, b"\0", b"if false; then\n", b"bash nested.sh\n"]:
        path.write_bytes(data + LOAD.encode())
        assert not detect("bash build.sh", workspace, workspace)
    path.unlink()
    other = tmp_path / "outside.sh"
    other.write_text(LOAD)
    assert not detect("bash ../outside.sh", workspace, workspace)
    if os.name != "nt":
        path.symlink_to(other)
        assert not detect("bash build.sh", workspace, workspace)
