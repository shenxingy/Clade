"""guard-pr-create.py on a command it cannot split into words.

shlex reads a here-document as shell words, so one apostrophe in a text makes the whole
command unreadable. Every such command used to be refused, a pull request in it or not.
Now it is refused only when `gh … pr create` stands in it. A row below is one command,
given to the real script the way pre-tool-guardian.sh gives it: on stdin, with the
checkout as its argument. The checkout has a workflow and no gate record, so a creation
that can be read is refused too, with other words. FAULTS then takes each guard out of a
copy of the script and requires the named rows to notice.
"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "configs" / "scripts"
GUARD = "guard-pr-create.py"
UNREADABLE = "Could not resolve the local gate. Run gh pr create as a separate command in the checkout."
NO_RECORD = "No passing local gate for "
ENV = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, "GIT_CONFIG_GLOBAL": os.devnull,
       "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@example.com",
       "GIT_COMMITTER_NAME": "T", "GIT_COMMITTER_EMAIL": "t@example.com"}


def note(text: str, before: str = "cd .", after: str = "") -> str:
    """A command that writes a text with an apostrophe to a file; shlex cannot split it."""
    return f"{before} && cat > note.md <<'EOF'\nIt's a note.\n{text}\nEOF\n{after}"


# What the command is, and the command. All of them are unreadable.
PASSES = {
    "a text with an apostrophe": note("Nothing else."),
    "the three words apart": note("Look at gh. The pr is open, please create a file."),
    "another gh command": note("x", after="gh pr view 42\n# create"),
    "a pr command with other words": note("gh pr comment 5 --body create"),
    "another program ends in gh": note("high pr create"),
    "another command between gh and pr": note("gh auth status; pr create"),
    "a word between that is no option": note("gh runs before pr create"),
    "the value of one option is one word": note("gh -R x/y repo pr create"),
    "a comment on an issue": "gh issue comment 5 --body \"$(cat <<'EOF'\nIt \"isn't\" done, pr 7 will create it.\nEOF\n)\"",
}
REFUSED = {
    "a creation after the text": note("x", after="gh pr create --fill"),
    "a creation before the text": note("x", before="cd . && gh pr create --fill"),
    "the words only in the text": note("Then run gh pr create"),
    "with a path": note("x", after="/usr/bin/gh pr create --fill"),
    "with -R": note("x", after="gh -R x/y pr create --fill"),
    "with --repo": note("x", after="gh --repo x/y pr create --fill"),
    "with --repo=": note("x", after="gh --repo=x/y pr create --fill"),
    "with a repository another command names": note("x", after='gh -R "$(git config my.repo)" pr create --fill'),
    "a repository named by a command in a command":
        note("x", after='gh -R "me/$(basename $(git rev-parse --show-toplevel))" pr create --fill'),
    "a repository read from <(...)": note("x", after="gh -R <(git config my.repo) pr create --fill"),
    "the same with backticks": note("x", after="gh -R `git config my.repo` pr create --fill"),
    "with an option after pr": note("x", after="gh pr -R x/y create --fill"),
    "over two lines": note("x", after="gh pr\ncreate"),
    "over three lines, each ended with a backslash": note("x", after="gh \\\n  pr \\\n  create --fill"),
    "a word broken at a line end": note("x", after="gh pr cre\\\nate --fill"),
    "a word broken at a Windows line end": note("x", after="gh pr cre\\\r\nate --fill"),
    "quoted words": note("x", after="\"gh\" 'pr' \"create\" --fill"),
    "a quote inside a word": note("x", after="gh pr cr\"eat\"e --fill"),
    "a backslash before a word": note("x", after="\\gh p\\r create --fill"),
    "in a subshell": note("x", after="url=$(gh pr create --fill)"),
    "a quote inside a word, in a subshell": note("x", after="url=$(gh pr cr\"eat\"e --fill)"),
    "in a variable": note("x", after='run="gh pr create --fill"; eval "$run"'),
    "right after another command": note("x", after="true;gh pr create;true"),
    "gh itself with an open quote": "gh pr create --title 'It's here' --body x",
}


@pytest.fixture(scope="module")
def checkout(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("checkout")
    flow = root / ".github" / "workflows" / "ci.yml"
    flow.parent.mkdir(parents=True)
    flow.write_text("name: CI\non: pull_request\njobs:\n  a:\n    runs-on: ubuntu-latest\n    steps:\n      - run: echo a\n")
    for args in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-qm", "c"]):
        subprocess.run(["git", "-C", str(root), *args], check=True, env=ENV, capture_output=True)
    return root


def verdict(command: str, checkout: Path, scripts: Path = SCRIPTS) -> str:
    """What the guard says about this command; nothing when it lets it pass."""
    out = subprocess.run([sys.executable, "-BIS", str(scripts / GUARD), str(checkout)], input=command + "\n",
                         capture_output=True, text=True, env=ENV, timeout=60)
    assert out.returncode == (1 if out.stdout else 0) and not out.stderr, (out.returncode, out.stdout, out.stderr)
    return out.stdout.strip()


@pytest.mark.parametrize("command", [*PASSES.values(), *REFUSED.values()], ids=[*PASSES, *REFUSED])
def test_every_row_is_a_command_shlex_cannot_split(command: str) -> None:
    lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|")
    lexer.whitespace_split = True
    with pytest.raises(ValueError):
        list(lexer)


@pytest.mark.parametrize("command", PASSES.values(), ids=PASSES)
def test_an_unreadable_command_without_a_creation_passes(command: str, checkout: Path) -> None:
    assert verdict(command, checkout) == ""


@pytest.mark.parametrize("command", REFUSED.values(), ids=REFUSED)
def test_an_unreadable_command_with_a_creation_is_refused(command: str, checkout: Path) -> None:
    assert verdict(command, checkout) == UNREADABLE


def test_a_command_that_can_be_read_is_judged_as_before(checkout: Path) -> None:
    for command in ("gh pr create --fill", "cd . && gh pr create --fill", "gh -R x/y pr create --fill",
                    "cd . && /usr/bin/gh pr create --title \"It's here\" --body x"):
        assert verdict(command, checkout).startswith(NO_RECORD), command
    for command in ("gh pr create --dry-run", "gh pr view 42", "cd . && echo 'gh pr create'", "echo 'gh pr create'",
                    "cd \"$X\" && gh pr create --fill"):
        assert verdict(command, checkout) == "", command


def copy_of(tmp_path: Path) -> Path:
    scripts = tmp_path / "scripts"
    shutil.copytree(SCRIPTS, scripts, ignore=lambda d, names: [n for n in names if not n.endswith(".py")])
    return scripts


@pytest.mark.parametrize("error", ["ValueError('x')", "OSError('x')", "subprocess.TimeoutExpired('git', 2)"])
def test_any_other_error_stays_a_refusal(error: str, checkout: Path, tmp_path: Path) -> None:
    """Only the splitting of the text opens the new way; what goes wrong with the record does not."""
    scripts = copy_of(tmp_path)
    with (scripts / "gate_record.py").open("a", encoding="utf-8") as f:
        f.write(f"\n\ndef certify(*a, **k):\n    import subprocess\n    raise {error}\n")
    assert verdict("gh pr create --fill", checkout, scripts) == UNREADABLE


# (what, text, replacement, the rows that must notice)
FAULTS = [
    ("an unreadable command may pass", "        if names_creation(command):\n            raise\n        return None", "        raise",
     [*PASSES]),
    ("a creation in it is refused", "if names_creation(command):", "if False:", [*REFUSED]),
    ("a word broken at a line end is whole", r're.sub(r"\\\r?\n", "", command)', "command",
     ["a word broken at a line end", "a word broken at a Windows line end"]),
    ("a Windows line end is one", r'r"\\\r?\n"', r'r"\\\n"', ["a word broken at a Windows line end"]),
    ("the text as the shell joins it", "(joined, one_word, ", "(", ["a quote inside a word", "a backslash before a word"]),
    ("a creation inside $(...) is seen", "(joined, one_word, ", "(one_word, ", ["a quote inside a word, in a subshell"]),
    ("the output of a command is one value", "(joined, one_word, ", "(joined, ",
     ["with a repository another command names", "the same with backticks"]),
    ("a command in a command is one value too", "in range(5):", "in range(1):",
     ["a repository named by a command in a command"]),
    ("brackets without a dollar sign are one value too", r'r"\$?\(', r'r"\$\(', ["a repository read from <(...)"]),
    ("the text with its quotes as spaces", ', re.sub(r"[\\"\'\\\\]", " ", command)):', ",):", ["in a variable"]),
    ("brackets end a word", r"[^\s;&|()<>`]+", r"[^\s;&|]+", ["in a subshell"]),
    ("signs between commands end a word", r"[^\s;&|()<>`]+|[;&|]", r"[^\s()<>`]+", ["right after another command"]),
    ("gh with its path", 'word.rsplit("/", 1)[-1] == "gh"', 'word == "gh"', ["with a path"]),
    ("gh is a whole word", 'word.rsplit("/", 1)[-1] == "gh"', 'word.endswith("gh")', ["another program ends in gh"]),
    ("options may stand between", 'elif word.startswith("-"):', "elif False:",
     ["with -R", "with --repo", "with --repo=", "with an option after pr"]),
    ("an option may have a value", 'elif value and word not in ";&|":', "elif False:",
     ["with -R", "with --repo", "with an option after pr"]),
    ("one value, not more", '                value = False\n            else:', "                pass\n            else:",
     ["the value of one option is one word"]),
    ("other words end it", "                want = 0\n    return False", "                pass\n    return False",
     ["another command between gh and pr", "a word between that is no option", "the value of one option is one word"]),
]


@pytest.mark.parametrize("what, text, instead, rows", FAULTS, ids=[f[0] for f in FAULTS])
def test_without_a_guard_its_rows_go_wrong(what: str, text: str, instead: str, rows: list[str], checkout: Path,
                                           tmp_path: Path) -> None:
    scripts = copy_of(tmp_path)
    source = (scripts / GUARD).read_text(encoding="utf-8")
    assert source.count(text) == 1, f"{what}: the guard holds its text {source.count(text)} times, not once"
    (scripts / GUARD).write_text(source.replace(text, instead), encoding="utf-8")
    assert rows, what
    for row in rows:
        command, wanted = (PASSES[row], "") if row in PASSES else (REFUSED[row], UNREADABLE)
        assert verdict(command, checkout, scripts) != wanted, f"{row!r} did not notice"


def test_a_very_long_text_is_read_in_a_moment(checkout: Path) -> None:
    """The guardian waits for this script; a search that grows with the square would hang it."""
    for part in ("gh -R x ", "gh pr -", "gh ", "\\\n", "' ", "$(", "`", "(", ")"):
        command = note(part * (600_000 // len(part)))
        out = subprocess.run([sys.executable, "-BIS", str(SCRIPTS / GUARD), str(checkout)], input=command,
                             capture_output=True, text=True, env=ENV, timeout=30)
        assert out.returncode in (0, 1) and not out.stderr, part
