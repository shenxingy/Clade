# Command guard candidate

The existing hooks still decide every call. Run the candidate directly
for a synthetic example or enable a private comparison on Linux. Hook
registration stays unchanged. Never register the observer as a guard.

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

## Known false refusals

Keep the original implementation and its revision with each finding.
These examples use the rule identifiers in the command guard inventory.

- **R1 and R5.** The Codex hook at `cf17c3ad69` could treat the options
  in `go build -trimpath -buildvcs=false -o demo .` as recursive and force
  flags. It read the package argument as a delete target and reported a
  bare glob even though there was no delete command. The separate word
  check in `9e0c752c7b` fixed this case. The
  [observer test](../../guard/tests/test_shadow.py) checks both the
  disagreement with an older plugin and a real delete as a control.
- **H1, M2 and F9.** An older guard can mistake a quoted heredoc fixture,
  a search for a migration name or a printed JSON array for an invocation.
  The [candidate tests](../../guard/tests/test_guard.py) pair examples
  with operations that would actually run.

## Record comparisons on Linux

Recording is off by default. Use the hook scripts from this revision,
Python with Unix socket pairs and `posix_spawn`, and GNU `timeout` in
`/usr/bin`. In a trusted checkout, build for the current host as above.
Use a local home directory. These commands stop if the directory already
exists and enable the observer only after the private key is in place.

```bash
(
  set -e
  umask 077
  dir="$HOME/.clade-guard-shadow"
  mkdir -m 700 "$dir"
  head -c 32 /dev/urandom > "$dir/key"
  install -m 700 guard/build/clade "$dir/clade"
)
```

The hooks send a copy of the event through an anonymous pipe or socket.
For a rewrite they also supply the replacement to compare in memory.
The child has no connection to the reply stream and the hook never waits
for its answer. A missing, slow or broken observer can lose observations.
The child has a three-second deadline. Oversize input (over 2 MiB or
beyond the Codex socket buffer) can be dropped. A parse fallback records
`fallback` without starting another hook. Git and peer checks run after
the original check, so state can change between observations.

Each client has its own mode 0600 file in the directory, `claude.jsonl`,
`codex.jsonl` or `kimi.jsonl`. Each line has only `old`, `new` and `hash`.
The verdicts are `pass`, `warn`, `deny` or `rewrite`. The candidate can also
report `fallback` or `rewrite-different` when both rewrote the command but
chose different text. Kimi counts a rewrite as a refusal and a warning as
a pass. The hash is HMAC-SHA-256 of the decoded command with the local
key. It reveals repetitions within that installation. Keep the key and
logs private. No command, reason, prompt, path or timestamp is logged.

Count pairs locally, without displaying hashes, after a client has run.

```bash
jq -r '[.old,.new] | @tsv' "$HOME/.clade-guard-shadow/claude.jsonl" | sort | uniq -c
```

Set `CLADE_GUARD_NO_SHADOW=1` in the hook environment to opt out for a
process. To stop new recordings for the account, remove execute permission
with `chmod 600 "$HOME/.clade-guard-shadow/clade"`. The records remain
private and the existing guard keeps deciding. Restore mode 700 to resume.
Counts alone cannot establish why a decision differed or prove that the
candidate is ready to enforce rules.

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
