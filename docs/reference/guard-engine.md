# Command guard candidate

This is a standalone comparison tool. Installation, hook registration and
the existing enforcement path are unchanged. The candidate has no recorder
and should stay out of live hook configurations.

## Try a synthetic event

Use Go 1.26 or later in this checkout. From the repository root run

```bash
(cd guard && go build -o build/clade .)
printf '%s\n' '{"tool_name":"Bash","tool_input":{"command":"echo hello"}}' |
  guard/build/clade hook guard --runtime claude --legacy-root "$PWD"
```

Success with empty stdout means the caller keeps its normal permission
checks. A denial includes a reason in `hookSpecificOutput`. Claude can
receive advice or updated input with the other fields preserved. Codex
requires an explicit allow for a replacement and receives only the changed
command. Kimi cannot apply a replacement, so the candidate refuses it and
shows the proposed change. Kimi receives no advisory messages.

Supply an absolute, trusted repository root for parse fallback. If the
parser cannot read a command or hits its bounds, the candidate hands the
original JSON to the corresponding existing hook on stdin. Kimi uses the
shell hook's answer with the same rewrite restriction. A known denial
takes priority. Missing fallback, an invalid reply or a failed helper
produces a denial. The root never comes from the event.

The compiled defaults come from [policy.json](../../guard/policy.json).
Use `--policy FILE` to load a complete JSON replacement. The lists cover
protected branches, system and home directories, shells, shell variables
and migration commands. The numeric limits bound parsing, operand proofs,
reason length and waits. Unknown keys, empty lists and invalid limits fail
closed. The existing development-mode exceptions and wait settings still
depend on the selected client.

## What gets inspected

The shell syntax tree separates executable statements and substitutions
from comments, quoted examples and file content. A heredoc written by
`cat` can contain a test fixture. Feeding it to a shell, or running the
written script later in the command, makes it code. The guard also follows
literal arguments to shell interpreters, SSH, eval, xargs and find, and
recognizes a few direct Python calls into a shell. Its in-memory file map
only contains writes seen in this event. It never sources the proposed
files. Known service and Compose output formats have a separate check for
temporary storage.

This is static analysis. Dynamically generated programs, remote state,
arbitrary Python expressions, aliases defined outside the event and
unknown pipeline producers cannot be resolved in general. Git observations
use local read-only commands. A process sharing a checkout can only be
detected where process information is available. These limits matter when
interpreting a comparison.

## Compare the existing tests

On Linux x64 use [the candidate build and test commands](../ci-gates.md)
in item 13f. The build produces four executables in `guard/build` and
`SHA256SUMS`. The workflow runs the Linux x64 executable and archives
the candidates. A checksum verifies the bytes. It cannot establish that
the other platforms run correctly.

To compare the original fixtures, install the repository test prerequisites
including Bash, jq, Git, Python and PyYAML. From the root run

```bash
python3 guard/compat.py guard/build/clade-linux-amd64
```

The harness runs the unedited command, gate-exit, shared-checkout and
temporary-path suites plus the Codex module contract and Kimi suite.
Temporary adapters preserve the shell wire encoder and the Kimi bridge.
A test that copies only shell sources and mutates a shell library still
exercises those sources. It does not demonstrate mutation coverage in Go.
The original Python helper and its source mutations remain in the regular
repository test suite.

Two original assertions need separate interpretation. The common suite
expects a rewrite inside a quoted display string. The parser keeps that
string intact. The scale test also measures the bytes passed to an external
`tr` process. Go reads the source directly. The harness reports failures
and exits nonzero even for these cases. Keep both visible when reviewing
compatibility.

## Replay offline

Use a trusted checkout and candidate on an isolated Linux test host with
`libseccomp.so.2`, Bash, awk, jq and Python 3. The input is a nonempty
JSON array of command strings in a regular file owned by the caller, mode
0600, with no other hard links. Keep it outside the checkout. Do not pipe a
raw hook response into a report. A refusal can quote the original text.

```bash
umask 077
python3 -I guard/replay.py guard/build/clade-linux-amd64 "$SAMPLES" --jobs 4 > "$REPORT"
```

The comparator blocks network syscalls before opening the sample, checks
known decisions, then sends each command as JSON data to fixed hook
executables. Each row gets an empty home, an empty directory and no Git
repository or live peer information. It never evaluates the proposed
command. The network filter must be available or the comparison stops.
Use a separate filesystem namespace as well for sensitive samples.

The report contains verdict counts, row numbers, fixed shape and warning
labels and whether the replacement text changed. It includes differences
between clients even if each candidate agrees with its own baseline.
Compare each client with its corresponding old hook first. Errors make
the run fail. An offline result cannot establish handling of a real
checkout, live peers or actual hook registration.
