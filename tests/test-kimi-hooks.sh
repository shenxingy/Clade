#!/usr/bin/env bash
# test-kimi-hooks.sh — Kimi 2.6.0 hook protocol and install.sh §11c.
# Every runtime case executes the exact command read from the installed
# config.toml. HOME, KIMI_CODE_HOME, project, runtime and sync state are
# temporary. No Kimi process, network, credential, or real user file is used.
#
# KIMI_SRC_ROOT may point at a git-show/archive copy of the old tree for the
# required RED control. KIMI_ADAPTER_OVERRIDE replaces only the installed
# adapter after installation for guard-ablation controls.
#
# uninstall.sh §9c, taking those entries out again, is tests/test-kimi-uninstall.sh:
# both together passed the 1500-line cap.

set -uo pipefail

SRC_ROOT="${KIMI_SRC_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
INSTALL_SH="${KIMI_INSTALL_SH:-$SRC_ROOT/install.sh}"
UNINSTALL_SH="${KIMI_UNINSTALL_SH:-$SRC_ROOT/uninstall.sh}"
TMP_ROOT=$(mktemp -d)
trap 'rm -rf "$TMP_ROOT"' EXIT

TESTS_RUN=0
TESTS_PASSED=0
TESTS_FAILED=0
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[0;33m'; NC='\033[0m'
section() { printf "\n${YELLOW}━━━ %s ━━━${NC}\n" "$1"; }
pass() { TESTS_RUN=$((TESTS_RUN + 1)); TESTS_PASSED=$((TESTS_PASSED + 1)); printf "  ${GREEN}✓${NC} %s\n" "$1"; }
fail() {
  TESTS_RUN=$((TESTS_RUN + 1)); TESTS_FAILED=$((TESTS_FAILED + 1))
  printf "  ${RED}✗${NC} %s\n" "$1"
  [[ -z "${2:-}" ]] || printf "    ${RED}→ %s${NC}\n" "$2"
  return 0
}
assert_eq() {
  if [[ "$1" == "$2" ]]; then pass "$3"; else fail "$3" "want='$2' got='$1'"; fi
}
assert_contains() {
  if grep -qF "$2" <<< "$1"; then pass "$3"; else fail "$3" "missing '$2' in: $1"; fi
}
assert_file() {
  if [[ -e "$1" ]]; then pass "$2"; else fail "$2" "missing $1"; fi
}
assert_no_file() {
  if [[ ! -e "$1" ]]; then pass "$2"; else fail "$2" "unexpected $1"; fi
}
assert_probe() {
  local errors rc
  errors=$($1 "$2" "$3" 2>&1)
  rc=$?
  assert_eq "$rc|$errors" "0|" "$4"
}

for required in jq git python3; do
  command -v "$required" >/dev/null 2>&1 || { echo "missing required test tool: $required"; exit 1; }
done

RUN_HOME="$TMP_ROOT/runtime-home"
RUNTIME="$TMP_ROOT/runtime"
SHADOW="$TMP_ROOT/shadows"
PROJ="$TMP_ROOT/project"
HISTORY="$RUN_HOME/.claude/corrections/history.jsonl"
FAKE_BIN="$TMP_ROOT/no-network-bin"
SYNC_MARKER="$TMP_ROOT/sync-marker"
mkdir -p "$RUN_HOME/.kimi-code" "$RUNTIME" "$SHADOW" "$PROJ/src" "$FAKE_BIN"
printf 'default_model = "kimi-code/k3"\n' > "$RUN_HOME/.kimi-code/config.toml"
for cmd in gh docker tailscale gcloud; do
  printf '#!/usr/bin/env bash\nexit 0\n' > "$FAKE_BIN/$cmd"
  chmod +x "$FAKE_BIN/$cmd"
done

install_home() {
  local home="$1" log="$2"
  HOME="$home" KIMI_CODE_HOME="$home/.kimi-code" \
    bash "$INSTALL_SH" </dev/null > "$log" 2>&1
}

section "install the runtime fixture"
if install_home "$RUN_HOME" "$TMP_ROOT/runtime-install.log"; then
  pass "install.sh succeeds against the temporary HOME"
else
  fail "install.sh succeeds against the temporary HOME" "see $TMP_ROOT/runtime-install.log"
  printf '\n%d passed, %d failed, %d total\n' "$TESTS_PASSED" "$TESTS_FAILED" "$TESTS_RUN"
  exit 1
fi
if [[ -n "${KIMI_ADAPTER_OVERRIDE:-}" ]]; then
  cp "$KIMI_ADAPTER_OVERRIDE" "$RUN_HOME/.kimi-code/hooks/decision-to-kimi.sh"
  chmod +x "$RUN_HOME/.kimi-code/hooks/decision-to-kimi.sh"
fi

section "print-mode subagent timeout installation"
TIMEOUT_HOME="$TMP_ROOT/subagent-timeout-home"
TIMEOUT_CONFIG="$TIMEOUT_HOME/.kimi-code/config.toml"
TIMEOUT_BASE="$TMP_ROOT/subagent-timeout-base.toml"
TIMEOUT_EXPECTED="$TMP_ROOT/subagent-timeout-expected.toml"
TIMEOUT_SKIP='subagent settings left unchanged'
mkdir -p "$TIMEOUT_HOME/.kimi-code"
python3 - "$RUN_HOME/.kimi-code/config.toml" "$TIMEOUT_CONFIG" "$RUN_HOME" "$TIMEOUT_HOME" <<'PY'
from pathlib import Path
import sys

source, target, source_home, target_home = sys.argv[1:]
text = Path(source).read_text(encoding="utf-8").replace(source_home, target_home)
lines = []
in_subagent = False
for line in text.splitlines(keepends=True):
    if line.strip() == "[subagent]":
        in_subagent = True
        continue
    if in_subagent and line.lstrip().startswith("["):
        in_subagent = False
    if not in_subagent:
        lines.append(line)
for index, line in enumerate(lines):
    if line.lstrip().startswith("["):
        lines.insert(index, 'fixture_root = "unchanged"\n')
        break
else:
    lines.append('fixture_root = "unchanged"\n')
text = "".join(lines) + '\n[fixture_table]\nvalue = "unchanged"\n'
Path(target).write_text(text, encoding="utf-8")
PY
cp "$TIMEOUT_CONFIG" "$TIMEOUT_BASE"

reset_timeout_config() {
  cp "$TIMEOUT_BASE" "$TIMEOUT_CONFIG"
}
timeout_root_form() {
  python3 - "$TIMEOUT_CONFIG" "$1" <<'PY'
from pathlib import Path
import sys

path = Path(sys.argv[1])
lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
for index, line in enumerate(lines):
    if line.lstrip().startswith("["):
        lines.insert(index, sys.argv[2] + "\n")
        break
else:
    lines.append(sys.argv[2] + "\n")
path.write_text("".join(lines), encoding="utf-8")
PY
}
TIMEOUT_BIN="$TMP_ROOT/timeout-no-python-bin"
mkdir -p "$TIMEOUT_BIN"
for cmd in python python3; do
  printf '#!/usr/bin/env bash\nexit 1\n' > "$TIMEOUT_BIN/$cmd"
  chmod +x "$TIMEOUT_BIN/$cmd"
done
install_timeout_home() {
  HOME="$TIMEOUT_HOME" KIMI_CODE_HOME="$TIMEOUT_HOME/.kimi-code" \
    PATH="$TIMEOUT_BIN:$PATH" bash "$INSTALL_SH" </dev/null > "$1" 2>&1
}
assert_timeout_toml() {
  if ! python3 -c 'import tomllib' >/dev/null 2>&1; then
    printf '  - %s (tomllib unavailable; not run)\n' "$3"
    return
  fi
  local errors
  errors=$(python3 - "$1" "$2" 2>&1 <<'PY'
from pathlib import Path
import sys
import tomllib

try:
    before = tomllib.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    after = tomllib.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
except Exception as exc:
    print(f"TOML parse failed: {exc}")
    raise SystemExit(0)

errors = []
extra_roots = set(after) - set(before) - {"subagent"}
missing_roots = set(before) - set(after)
if extra_roots:
    errors.append(f"unexpected root additions: {sorted(extra_roots)}")
if missing_roots:
    errors.append(f"root keys or tables removed: {sorted(missing_roots)}")
for key in set(before) & set(after) - {"subagent"}:
    if before[key] != after[key]:
        errors.append(f"root key or table changed: {key}")
subagent = after.get("subagent")
if not isinstance(subagent, dict) or subagent.get("timeout_ms") != 7200000:
    errors.append("subagent.timeout_ms != 7200000")
elif "subagent" in before:
    old_subagent = before["subagent"]
    extra = set(subagent) - set(old_subagent) - {"timeout_ms"}
    missing = set(old_subagent) - set(subagent)
    if extra:
        errors.append(f"unexpected subagent keys: {sorted(extra)}")
    if missing:
        errors.append(f"subagent keys removed: {sorted(missing)}")
    for key in set(old_subagent) & set(subagent):
        if old_subagent[key] != subagent[key]:
            errors.append(f"subagent key changed: {key}")
if errors:
    print("; ".join(errors))
PY
)
  assert_eq "$TIMEOUT_RC|$errors" "0|" "$3"
}
assert_timeout_skip() {
  cmp -s "$1" "$TIMEOUT_CONFIG"
  TIMEOUT_CMP=$?
  assert_eq "$TIMEOUT_RC|$TIMEOUT_CMP|$(grep -cF "$TIMEOUT_SKIP" "$2")" \
    "0|0|1" "$3"
}

reset_timeout_config
cp "$TIMEOUT_BASE" "$TIMEOUT_EXPECTED"
printf '\n[subagent]\ntimeout_ms = 7200000\n' >> "$TIMEOUT_EXPECTED"
install_timeout_home "$TMP_ROOT/timeout-absent-1.log"
TIMEOUT_RC=$?
cmp -s "$TIMEOUT_EXPECTED" "$TIMEOUT_CONFIG"
TIMEOUT_CMP=$?
assert_eq "$TIMEOUT_RC|$TIMEOUT_CMP" "0|0" \
  "absent subagent table is appended with the 7200000 ms default"
assert_timeout_toml "$TIMEOUT_BASE" "$TIMEOUT_CONFIG" \
  "absent table: TOML parses and every original root key and table is unchanged"
cp "$TIMEOUT_CONFIG" "$TIMEOUT_EXPECTED"
install_timeout_home "$TMP_ROOT/timeout-absent-2.log"
TIMEOUT_RC=$?
cmp -s "$TIMEOUT_EXPECTED" "$TIMEOUT_CONFIG"
TIMEOUT_CMP=$?
assert_eq "$TIMEOUT_RC|$TIMEOUT_CMP|$(grep -cF "$TIMEOUT_SKIP" "$TMP_ROOT/timeout-absent-2.log")" \
  "0|0|1" "second install is byte-identical and prints one preservation line"

reset_timeout_config
printf '\n[subagent] # existing table\nanswer = 42\n' >> "$TIMEOUT_CONFIG"
cp "$TIMEOUT_CONFIG" "$TMP_ROOT/timeout-table-before.toml"
cp "$TIMEOUT_CONFIG" "$TIMEOUT_EXPECTED"
python3 - "$TIMEOUT_EXPECTED" <<'PY'
from pathlib import Path
import sys

path = Path(sys.argv[1])
text = path.read_text(encoding="utf-8")
old = "[subagent] # existing table\n"
assert text.count(old) == 1
path.write_text(text.replace(old, old + "timeout_ms = 7200000\n"), encoding="utf-8")
PY
install_timeout_home "$TMP_ROOT/timeout-table.log"
TIMEOUT_RC=$?
cmp -s "$TIMEOUT_EXPECTED" "$TIMEOUT_CONFIG"
TIMEOUT_CMP=$?
assert_eq "$TIMEOUT_RC|$TIMEOUT_CMP" "0|0" \
  "existing table gains timeout_ms directly under its header only"
assert_timeout_toml "$TMP_ROOT/timeout-table-before.toml" "$TIMEOUT_CONFIG" \
  "existing table: its other keys and every original TOML value survive"

reset_timeout_config
printf '\n[subagent]\ntimeout_ms = 17\nanswer = 42\n' >> "$TIMEOUT_CONFIG"
cp "$TIMEOUT_CONFIG" "$TIMEOUT_EXPECTED"
install_timeout_home "$TMP_ROOT/timeout-user-table.log"
TIMEOUT_RC=$?
cmp -s "$TIMEOUT_EXPECTED" "$TIMEOUT_CONFIG"
TIMEOUT_CMP=$?
assert_eq "$TIMEOUT_RC|$TIMEOUT_CMP|$(grep -cF "$TIMEOUT_SKIP" "$TMP_ROOT/timeout-user-table.log")" \
  "0|0|1" "user table timeout is byte-identical with one preservation line"

reset_timeout_config
timeout_root_form 'subagent.timeout_ms = 23'
cp "$TIMEOUT_CONFIG" "$TIMEOUT_EXPECTED"
install_timeout_home "$TMP_ROOT/timeout-dotted.log"
TIMEOUT_RC=$?
cmp -s "$TIMEOUT_EXPECTED" "$TIMEOUT_CONFIG"
TIMEOUT_CMP=$?
assert_eq "$TIMEOUT_RC|$TIMEOUT_CMP|$(grep -cF "$TIMEOUT_SKIP" "$TMP_ROOT/timeout-dotted.log")" \
  "0|0|1" "dotted root timeout is byte-identical with one preservation line"

reset_timeout_config
timeout_root_form 'subagent = { timeout_ms = 29, answer = 42 }'
cp "$TIMEOUT_CONFIG" "$TIMEOUT_EXPECTED"
install_timeout_home "$TMP_ROOT/timeout-inline.log"
TIMEOUT_RC=$?
cmp -s "$TIMEOUT_EXPECTED" "$TIMEOUT_CONFIG"
TIMEOUT_CMP=$?
assert_eq "$TIMEOUT_RC|$TIMEOUT_CMP|$(grep -cF "$TIMEOUT_SKIP" "$TMP_ROOT/timeout-inline.log")" \
  "0|0|1" "inline subagent table is byte-identical with one preservation line"

reset_timeout_config
cat >> "$TIMEOUT_CONFIG" <<'EOF'
timeout_ms = 17
subagent.timeout_ms = 23

[unrelated_inline]
subagent = { timeout_ms = 29 }
EOF
cp "$TIMEOUT_CONFIG" "$TMP_ROOT/timeout-unrelated-before.toml"
cp "$TIMEOUT_CONFIG" "$TIMEOUT_EXPECTED"
printf '\n[subagent]\ntimeout_ms = 7200000\n' >> "$TIMEOUT_EXPECTED"
install_timeout_home "$TMP_ROOT/timeout-unrelated.log"
TIMEOUT_RC=$?
cmp -s "$TIMEOUT_EXPECTED" "$TIMEOUT_CONFIG"
TIMEOUT_CMP=$?
assert_eq "$TIMEOUT_RC|$TIMEOUT_CMP" "0|0" \
  "unrelated-table timeout forms do not suppress the root subagent default"
assert_timeout_toml "$TMP_ROOT/timeout-unrelated-before.toml" "$TIMEOUT_CONFIG" \
  "unrelated-table forms: appended TOML parses and all original values survive"

reset_timeout_config
python3 - "$TIMEOUT_CONFIG" <<'PY'
from pathlib import Path
import sys

path = Path(sys.argv[1])
data = path.read_bytes()
assert data.endswith(b"\n")
path.write_bytes(data[:-1])
PY
cp "$TIMEOUT_CONFIG" "$TMP_ROOT/timeout-no-newline-before.toml"
cp "$TIMEOUT_CONFIG" "$TIMEOUT_EXPECTED"
printf '\n\n[subagent]\ntimeout_ms = 7200000\n' >> "$TIMEOUT_EXPECTED"
install_timeout_home "$TMP_ROOT/timeout-no-newline.log"
TIMEOUT_RC=$?
cmp -s "$TIMEOUT_EXPECTED" "$TIMEOUT_CONFIG"
TIMEOUT_CMP=$?
assert_eq "$TIMEOUT_RC|$TIMEOUT_CMP" "0|0" \
  "missing trailing newline is terminated before the appended table"
assert_timeout_toml "$TMP_ROOT/timeout-no-newline-before.toml" "$TIMEOUT_CONFIG" \
  "missing trailing newline: TOML parses and original values survive"

section "TOML-safe subagent timeout forms"
reset_timeout_config
timeout_root_form 'subagent.max_concurrency = 3'
cp "$TIMEOUT_CONFIG" "$TIMEOUT_EXPECTED"
install_timeout_home "$TMP_ROOT/timeout-root-dotted-other.log"
TIMEOUT_RC=$?
assert_timeout_skip "$TIMEOUT_EXPECTED" "$TMP_ROOT/timeout-root-dotted-other.log" \
  "root dotted subagent key without timeout is byte-identical with one skip line"

reset_timeout_config
timeout_root_form '"subagent" . max_concurrency = 3'
cp "$TIMEOUT_CONFIG" "$TIMEOUT_EXPECTED"
install_timeout_home "$TMP_ROOT/timeout-root-dotted-double.log"
TIMEOUT_RC=$?
assert_timeout_skip "$TIMEOUT_EXPECTED" "$TMP_ROOT/timeout-root-dotted-double.log" \
  "double-quoted root dotted subagent key is byte-identical with one skip line"

reset_timeout_config
timeout_root_form "'subagent' . timeout_ms = 5"
cp "$TIMEOUT_CONFIG" "$TIMEOUT_EXPECTED"
install_timeout_home "$TMP_ROOT/timeout-root-dotted-single.log"
TIMEOUT_RC=$?
assert_timeout_skip "$TIMEOUT_EXPECTED" "$TMP_ROOT/timeout-root-dotted-single.log" \
  "single-quoted root dotted timeout with dot whitespace is byte-identical"

for form in '"subagent" = { foo = 1 }' "'subagent' = { foo = 1 }"; do
  reset_timeout_config
  timeout_root_form "$form"
  cp "$TIMEOUT_CONFIG" "$TIMEOUT_EXPECTED"
  install_timeout_home "$TMP_ROOT/timeout-quoted-inline-${form:0:1}.log"
  TIMEOUT_RC=$?
  assert_timeout_skip "$TIMEOUT_EXPECTED" "$TMP_ROOT/timeout-quoted-inline-${form:0:1}.log" \
    "quoted inline subagent form ${form:0:1} is byte-identical with one skip line"
done

reset_timeout_config
printf '\n["subagent"]\nfoo = 1\n' >> "$TIMEOUT_CONFIG"
cp "$TIMEOUT_CONFIG" "$TMP_ROOT/timeout-quoted-table-double-before.toml"
install_home "$TIMEOUT_HOME" "$TMP_ROOT/timeout-quoted-table-double.log"
TIMEOUT_RC=$?
assert_timeout_toml "$TMP_ROOT/timeout-quoted-table-double-before.toml" "$TIMEOUT_CONFIG" \
  "double-quoted subagent table gains a valid default through the tomllib guard"

reset_timeout_config
printf "\n['subagent']\nfoo = 1\n" >> "$TIMEOUT_CONFIG"
cp "$TIMEOUT_CONFIG" "$TMP_ROOT/timeout-quoted-table-single-before.toml"
install_timeout_home "$TMP_ROOT/timeout-quoted-table-single.log"
TIMEOUT_RC=$?
assert_timeout_toml "$TMP_ROOT/timeout-quoted-table-single-before.toml" "$TIMEOUT_CONFIG" \
  "single-quoted subagent table gains a valid default without Python"

reset_timeout_config
printf '\n[ "subagent" ]\nfoo = 1\n' >> "$TIMEOUT_CONFIG"
cp "$TIMEOUT_CONFIG" "$TMP_ROOT/timeout-quoted-table-spaced-before.toml"
install_timeout_home "$TMP_ROOT/timeout-quoted-table-spaced.log"
TIMEOUT_RC=$?
assert_timeout_toml "$TMP_ROOT/timeout-quoted-table-spaced-before.toml" "$TIMEOUT_CONFIG" \
  "whitespace inside quoted subagent table brackets is recognised"

reset_timeout_config
printf '\n[subagent]\n"timeout_ms" = 5\n' >> "$TIMEOUT_CONFIG"
cp "$TIMEOUT_CONFIG" "$TIMEOUT_EXPECTED"
install_timeout_home "$TMP_ROOT/timeout-quoted-key-double.log"
TIMEOUT_RC=$?
assert_timeout_skip "$TIMEOUT_EXPECTED" "$TMP_ROOT/timeout-quoted-key-double.log" \
  "double-quoted timeout_ms user value is byte-identical with one skip line"

reset_timeout_config
printf "\n[subagent]\n'timeout_ms' = 5\n" >> "$TIMEOUT_CONFIG"
cp "$TIMEOUT_CONFIG" "$TIMEOUT_EXPECTED"
install_timeout_home "$TMP_ROOT/timeout-quoted-key-single.log"
TIMEOUT_RC=$?
assert_timeout_skip "$TIMEOUT_EXPECTED" "$TMP_ROOT/timeout-quoted-key-single.log" \
  "single-quoted timeout_ms user value is byte-identical with one skip line"

reset_timeout_config
cat >> "$TIMEOUT_CONFIG" <<'EOF'
x = """
\"""
[subagent]
"""
EOF
cp "$TIMEOUT_CONFIG" "$TMP_ROOT/timeout-multiline-basic-before.toml"
install_timeout_home "$TMP_ROOT/timeout-multiline-basic.log"
TIMEOUT_RC=$?
assert_timeout_toml "$TMP_ROOT/timeout-multiline-basic-before.toml" "$TIMEOUT_CONFIG" \
  "multi-line basic strings, including escaped triple quotes, are not edited"

reset_timeout_config
cat >> "$TIMEOUT_CONFIG" <<'EOF'
x = '''
[subagent]
'''
EOF
cp "$TIMEOUT_CONFIG" "$TMP_ROOT/timeout-multiline-literal-before.toml"
install_timeout_home "$TMP_ROOT/timeout-multiline-literal.log"
TIMEOUT_RC=$?
assert_timeout_toml "$TMP_ROOT/timeout-multiline-literal-before.toml" "$TIMEOUT_CONFIG" \
  "multi-line literal string headers are ignored and the default is appended"

for kind in basic literal; do
  reset_timeout_config
  if [[ "$kind" == basic ]]; then
    printf 'x = """\n[subagent]\n' >> "$TIMEOUT_CONFIG"
  else
    printf "x = '''\n[subagent]\n" >> "$TIMEOUT_CONFIG"
  fi
  cp "$TIMEOUT_CONFIG" "$TIMEOUT_EXPECTED"
  install_timeout_home "$TMP_ROOT/timeout-unclosed-$kind.log"
  TIMEOUT_RC=$?
  assert_timeout_skip "$TIMEOUT_EXPECTED" "$TMP_ROOT/timeout-unclosed-$kind.log" \
    "unclosed $kind multi-line string is byte-identical with one skip line"
done

# A multi-line array's element lines can start with `[`; none of them is a
# table header, so the scanner tracks bracket depth outside strings.
reset_timeout_config
timeout_root_form 'matrix = [
  ["a"],
]
subagent.max_concurrency = 3'
cp "$TIMEOUT_CONFIG" "$TIMEOUT_EXPECTED"
install_timeout_home "$TMP_ROOT/timeout-array-then-dotted.log"
TIMEOUT_RC=$?
assert_timeout_skip "$TIMEOUT_EXPECTED" "$TMP_ROOT/timeout-array-then-dotted.log" \
  "root dotted subagent key after a multi-line array is still seen and skipped"

reset_timeout_config
timeout_root_form 'matrix = [
  ["subagent"]
]'
cp "$TIMEOUT_CONFIG" "$TMP_ROOT/timeout-array-element-before.toml"
install_timeout_home "$TMP_ROOT/timeout-array-element.log"
TIMEOUT_RC=$?
assert_timeout_toml "$TMP_ROOT/timeout-array-element-before.toml" "$TIMEOUT_CONFIG" \
  "an array element spelled like [\"subagent\"] is not a table header"

reset_timeout_config
printf '\nmatrix = [\n  1,\n' >> "$TIMEOUT_CONFIG"
cp "$TIMEOUT_CONFIG" "$TIMEOUT_EXPECTED"
install_timeout_home "$TMP_ROOT/timeout-unclosed-array.log"
TIMEOUT_RC=$?
assert_timeout_skip "$TIMEOUT_EXPECTED" "$TMP_ROOT/timeout-unclosed-array.log" \
  "unclosed array is byte-identical with one skip line"

reset_timeout_config
cat >> "$TIMEOUT_CONFIG" <<'EOF'
x = 1 # """
[ "subagent" ]
foo = 1
EOF
cp "$TIMEOUT_CONFIG" "$TMP_ROOT/timeout-comment-delimiter-before.toml"
install_timeout_home "$TMP_ROOT/timeout-comment-delimiter.log"
TIMEOUT_RC=$?
assert_timeout_toml "$TMP_ROOT/timeout-comment-delimiter-before.toml" "$TIMEOUT_CONFIG" \
  "triple quotes in comments do not hide a following quoted table"

reset_timeout_config
printf '\n[[ "subagent" ]]\nfoo = 1\n' >> "$TIMEOUT_CONFIG"
cp "$TIMEOUT_CONFIG" "$TIMEOUT_EXPECTED"
install_timeout_home "$TMP_ROOT/timeout-subagent-array.log"
TIMEOUT_RC=$?
assert_timeout_skip "$TIMEOUT_EXPECTED" "$TMP_ROOT/timeout-subagent-array.log" \
  "subagent array-of-tables is skipped rather than redefined"

reset_timeout_config
printf 'x = """\n""""""\n' >> "$TIMEOUT_CONFIG"
cp "$TIMEOUT_CONFIG" "$TIMEOUT_EXPECTED"
install_timeout_home "$TMP_ROOT/timeout-ambiguous-quotes.log"
TIMEOUT_RC=$?
assert_timeout_skip "$TIMEOUT_EXPECTED" "$TMP_ROOT/timeout-ambiguous-quotes.log" \
  "ambiguous six-quote run is byte-identical with one skip line"

reset_timeout_config
printf 'x = "unterminated\n[subagent]\n"\n' >> "$TIMEOUT_CONFIG"
cp "$TIMEOUT_CONFIG" "$TIMEOUT_EXPECTED"
install_timeout_home "$TMP_ROOT/timeout-unclosed-single.log"
TIMEOUT_RC=$?
assert_timeout_skip "$TIMEOUT_EXPECTED" "$TMP_ROOT/timeout-unclosed-single.log" \
  "unclosed single-line string is byte-identical with one skip line"

if python3 -c 'import tomllib' >/dev/null 2>&1; then
  reset_timeout_config
  printf 'not valid TOML here\n' >> "$TIMEOUT_CONFIG"
  cp "$TIMEOUT_CONFIG" "$TIMEOUT_EXPECTED"
  install_home "$TIMEOUT_HOME" "$TMP_ROOT/timeout-guard-original.log"
  TIMEOUT_RC=$?
  cmp -s "$TIMEOUT_EXPECTED" "$TIMEOUT_CONFIG"
  TIMEOUT_CMP=$?
  assert_eq "$TIMEOUT_RC|$TIMEOUT_CMP|$(grep -cF 'original config.toml does not parse' "$TMP_ROOT/timeout-guard-original.log")" \
    "0|0|1" "tomllib guard preserves an invalid original config"

  for mode in parse root subagent subagent-value timeout-value; do
    case "$mode" in
      parse) expected='candidate config.toml does not parse' ;;
      root) expected='candidate would change root key or table hooks' ;;
      subagent) expected='candidate would add a subagent key other than timeout_ms' ;;
      subagent-value) expected='candidate would change subagent key answer' ;;
      timeout-value) expected='candidate does not set subagent.timeout_ms to 7200000' ;;
    esac
    reset_timeout_config
    if [[ "$mode" == subagent-value ]]; then
      printf '\n[subagent]\nanswer = 42\n' >> "$TIMEOUT_CONFIG"
    fi
    cp "$TIMEOUT_CONFIG" "$TIMEOUT_EXPECTED"
    HOME="$TIMEOUT_HOME" KIMI_CODE_HOME="$TIMEOUT_HOME/.kimi-code" \
      CLADE_TEST_KIMI_SUBAGENT_TIMEOUT_BAD_CANDIDATE="$mode" \
      bash "$INSTALL_SH" </dev/null > "$TMP_ROOT/timeout-guard-$mode.log" 2>&1
    TIMEOUT_RC=$?
    cmp -s "$TIMEOUT_EXPECTED" "$TIMEOUT_CONFIG"
    TIMEOUT_CMP=$?
    assert_eq "$TIMEOUT_RC|$TIMEOUT_CMP|$(grep -cF "$expected" "$TMP_ROOT/timeout-guard-$mode.log")" \
      "0|0|1" "tomllib guard rejects forced $mode candidate corruption"
  done
else
  printf '  - tomllib candidate-guard controls (tomllib unavailable; not run)\n'
fi

git -C "$PROJ" init -q
git -C "$PROJ" config user.email kimi-hooks@example.invalid
git -C "$PROJ" config user.name kimi-hooks
printf '# fixture\n' > "$PROJ/CLAUDE.md"
printf 'one\n' > "$PROJ/src/app.py"
git -C "$PROJ" add -A
git -C "$PROJ" commit -qm 'fixture initial'

hook_command() {
  python3 - "$1/.kimi-code/config.toml" "$2" "$3" <<'PY'
import re, sys
path, event, hook = sys.argv[1:]
blocks, current = [], None
for line in open(path, encoding="utf-8"):
    if line.strip() == "[[hooks]]":
        if current is not None:
            blocks.append(current)
        current = [line]
    elif line.startswith("["):
        if current is not None:
            blocks.append(current)
        current = None
    elif current is not None:
        current.append(line)
if current is not None:
    blocks.append(current)
for block in blocks:
    text = "".join(block)
    def field(name):
        match = re.search(r"(?m)^" + re.escape(name) + r'\s*=\s*"((?:[^"\\]|\\.)*)"\s*$', text)
        return match.group(1) if match else None
    command = field("command") or ""
    if field("event") == event and ("/" + hook) in command:
        print(command)
        break
PY
}

RUN_OUT=""
RUN_RC=0
run_hook() {
  local event="$1" hook="$2" payload="$3" cmd
  cmd=$(hook_command "$RUN_HOME" "$event" "$hook")
  if [[ -z "$cmd" ]]; then
    RUN_OUT="MISSING COMMAND: $event/$hook"
    RUN_RC=97
    return
  fi
  RUN_OUT=$(printf '%s' "$payload" | HOME="$RUN_HOME" KIMI_CODE_HOME="$RUN_HOME/.kimi-code" \
    CLAUDE_PROJECT_DIR="$PROJ" CLADE_RUNTIME_DIR="$RUNTIME" CP_SHADOW_DIR="$SHADOW" \
    SYNC_MARKER="$SYNC_MARKER" PATH="$FAKE_BIN:$PATH" bash -c "$cmd" 2>"$TMP_ROOT/last-stderr")
  RUN_RC=$?
}

# Mirror internal/runHook.ts:resultFromExitCode and structuredOutput.
kimi_verdict() {
  if [[ "$RUN_RC" == 2 ]]; then printf 'BLOCK'; return; fi
  if [[ "$RUN_RC" != 0 ]]; then printf 'ALLOW'; return; fi
  if [[ -z "${RUN_OUT//[[:space:]]/}" ]]; then printf 'ALLOW'; return; fi
  if jq -e '(.hookSpecificOutput.permissionDecision? // "") == "deny"' <<< "$RUN_OUT" >/dev/null 2>&1; then
    printf 'BLOCK'
  elif jq -e '(.message? | type) == "string" or (.hookSpecificOutput.message? | type) == "string"' <<< "$RUN_OUT" >/dev/null 2>&1; then
    printf 'MESSAGE'
  else
    printf 'ALLOW'
  fi
}
assert_verdict() {
  local got
  got=$(kimi_verdict)
  assert_eq "$got" "$2" "$1 (rc=$RUN_RC, verdict=$got)"
}
run_payload() {
  run_hook "$1" "$2" "$3"
  assert_verdict "$4" "$5"
}

prompt_payload() {
  jq -nc --arg sid "$1" --arg prompt "$2" --arg cwd "$PROJ" \
    '{hook_event_name:"UserPromptSubmit",session_id:$sid,cwd:$cwd,
      prompt:[{type:"text",text:"first part"},{type:"image_url",imageUrl:{url:"fixture"}},{type:"text",text:$prompt}]}'
}
tool_payload() {
  jq -nc --arg event "$1" --arg sid "$2" --arg name "$3" --argjson input "$4" --arg cwd "$PROJ" \
    '{hook_event_name:$event,session_id:$sid,cwd:$cwd,tool_name:$name,tool_input:$input,tool_call_id:"call_fixture",tool_output:"fixture output"}'
}

section "PreToolUse guards through the installed commands"
run_payload PreToolUse pre-tool-guardian.sh \
  "$(tool_payload PreToolUse session_guard Bash '{"command":"git push --force origin main"}')" \
  "guardian denies a force push to main" BLOCK
assert_contains "$(jq -r '.hookSpecificOutput.permissionDecisionReason // empty' <<< "$RUN_OUT")" \
  "Force push to main/master blocked" "guardian preserves its own deny reason"
run_payload PreToolUse pre-tool-guardian.sh \
  "$(tool_payload PreToolUse session_guard Bash '{"command":"git status --short"}')" \
  "guardian allows a safe Bash call" ALLOW
run_payload PreToolUse pre-tool-guardian.sh \
  "$(tool_payload PreToolUse session_guard Bash '{"command":"rm -rf $BUILD_DIR/"}')" \
  "guardian rewrite becomes a deny, never an original-command allow" BLOCK
assert_contains "$(jq -r '.hookSpecificOutput.permissionDecisionReason // empty' <<< "$RUN_OUT")" \
  'BUILD_DIR:?' "rewrite denial names the safer command"
run_payload PreToolUse linter-config-guard.sh \
  "$(tool_payload PreToolUse session_lint Edit '{"path":"/tmp/.ruff.toml","old_string":"a","new_string":"b"}')" \
  "linter guard sees Kimi's Edit path and denies" BLOCK
assert_contains "$(jq -r '.hookSpecificOutput.permissionDecisionReason // empty' <<< "$RUN_OUT")" \
  "/tmp/.ruff.toml" "linter denial names the protected path"
run_payload PreToolUse linter-config-guard.sh \
  "$(tool_payload PreToolUse session_lint Write '{"path":"/tmp/app.py","content":"print(1)\n"}')" \
  "linter guard allows an ordinary Write" ALLOW

section "UserPromptSubmit prompt arrays, context and attribution"
SECRET='sk-'"test-1234567890abcdefghij"  # split so the staged-diff secret scan does not see a literal key
run_payload UserPromptSubmit secret-scanner.sh \
  "$(prompt_payload session_secret "credential is $SECRET")" \
  "secret scanner reads prompt parts and emits a Kimi message" MESSAGE
assert_contains "$(jq -r '.message // empty' <<< "$RUN_OUT")" \
  "Handle it as data" "secret note is the wrapped hook's own handling guidance"
run_payload UserPromptSubmit secret-scanner.sh \
  "$(prompt_payload session_secret "ordinary request with no credential")" \
  "secret scanner stays silent on a safe prompt" ALLOW

SID='session_c49ae4fd-1b85-4f0f-aaaa-bbbbbbbbbbbb'
run_payload UserPromptSubmit correction-detector.sh \
  "$(prompt_payload "$SID" "No, that is wrong. Use the safer approach instead.")" \
  "correction detector reads prompt parts and emits a Kimi message" MESSAGE
assert_contains "$(jq -r '.message // empty' <<< "$RUN_OUT")" \
  "possible correction" "correction context reaches Kimi's message field"
LAST=$(tail -n 1 "$HISTORY" 2>/dev/null)
assert_eq "$(jq -r '.session_id // empty' <<< "$LAST")" "$SID" \
  "correction history keeps Kimi's session_ id intact"
assert_eq "$(jq -r 'has("transcript_path") and (.transcript_path == null)' <<< "$LAST")" "true" \
  "missing Kimi transcript_path persists as null"
BEFORE=$(wc -l < "$HISTORY" | tr -d ' ')
run_payload UserPromptSubmit correction-detector.sh \
  "$(prompt_payload "$SID" "Please refactor the parser and add coverage.")" \
  "correction detector stays silent on a non-correction" ALLOW
assert_eq "$(wc -l < "$HISTORY" | tr -d ' ')" "$BEFORE" \
  "safe prompt writes no correction record"

# shellcheck source=lib/kimi-print.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib/kimi-print.sh"
section "data-only correction loop and cleanup"
run_payload PostToolUse edit-shadow-detector.sh \
  "$(tool_payload PostToolUse "$SID" Edit "{\"path\":\"$PROJ/src/app.py\",\"old_string\":\"one\",\"new_string\":\"two\"}")" \
  "edit shadow records through Kimi's path argument without output" ALLOW
SHADOW_FILE="$SHADOW/session-$SID.jsonl"
assert_file "$SHADOW_FILE" "edit shadow uses the intact Kimi session id"
assert_contains "$(cat "$SHADOW_FILE" 2>/dev/null)" "$PROJ/src/app.py" "edit shadow records the written file"
run_payload PostToolUse revert-detector.sh \
  "$(tool_payload PostToolUse "$SID" Bash '{"command":"git checkout -- src/app.py"}')" \
  "PostToolUse revert detector stays data-only" ALLOW
LAST=$(tail -n 1 "$HISTORY" 2>/dev/null)
assert_eq "$(jq -r '.type // empty' <<< "$LAST")" "implicit-revert" "revert is recorded after the Bash call"
assert_eq "$(jq -r '.session_id // empty' <<< "$LAST")" "$SID" "revert history keeps the session_ id"
assert_eq "$(jq -r '.transcript_path == null' <<< "$LAST")" "true" "revert transcript_path is null, not a crash"
assert_contains "$(jq -c '.reverted_files' <<< "$LAST")" "src/app.py" "revert pairs the file recorded by the shadow"
BEFORE=$(wc -l < "$HISTORY" | tr -d ' ')
run_payload PostToolUse revert-detector.sh \
  "$(tool_payload PostToolUse "$SID" Bash '{"command":"git status --short"}')" \
  "an ordinary Bash result writes no revert record" ALLOW
assert_eq "$(wc -l < "$HISTORY" | tr -d ' ')" "$BEFORE" "safe Bash leaves history unchanged"
run_payload SessionEnd session-end-cleanup.sh \
  "$(tool_payload SessionEnd "$SID" Bash '{"command":""}')" \
  "SessionEnd cleanup has no protocol output" ALLOW
assert_no_file "$SHADOW_FILE" "SessionEnd removes only the ending session's shadow"

section "session baseline and one-continuation Stop guard"
STOP_SID='session_stop_guard_01'
run_payload SessionStart session-baseline.sh \
  "$(tool_payload SessionStart "$STOP_SID" Bash '{"command":""}')" \
  "SessionStart baseline needs no model channel" ALLOW
BASELINE="$PROJ/.claude/sessions/$STOP_SID.baseline"
assert_file "$BASELINE" "SessionStart writes the stop-check baseline"
printf 'dirty\n' > "$PROJ/src/new-file.txt"
run_payload Stop stop-check.sh \
  "$(jq -nc --arg sid "$STOP_SID" --arg cwd "$PROJ" '{hook_event_name:"Stop",session_id:$sid,cwd:$cwd,stop_hook_active:false}')" \
  "stop-check exit-2 becomes a Kimi block" BLOCK
assert_contains "$(jq -r '.hookSpecificOutput.permissionDecisionReason // empty' <<< "$RUN_OUT")" \
  "uncommitted change" "Stop block carries the hook's stderr reason"
CLEAN_SID='session_stop_clean_01'
run_payload SessionStart session-baseline.sh \
  "$(tool_payload SessionStart "$CLEAN_SID" Bash '{"command":""}')" \
  "a second baseline runs for the clean-stop fixture" ALLOW
run_payload Stop stop-check.sh \
  "$(jq -nc --arg sid "$CLEAN_SID" --arg cwd "$PROJ" '{hook_event_name:"Stop",session_id:$sid,cwd:$cwd,stop_hook_active:false}')" \
  "stop-check allows a session with no new dirt" ALLOW

section "SessionStart context is delivered once on the first prompt"
CONTEXT_SID='session_context_once_01'
# init-profile is listed to the Kimi model (kimi-skill-compat.py: adapted)
# because the profile it writes arrives through this delivery.
mkdir -p "$PROJ/.claude"
printf 'prod = kimi-profile-fixture.invalid (remote)\n' > "$PROJ/.claude/PROJECT_PROFILE.md"
PAYLOAD=$(prompt_payload "$CONTEXT_SID" "Please continue the current task")
run_payload UserPromptSubmit session-context.sh "$PAYLOAD" \
  "session context reaches the first Kimi prompt" MESSAGE
assert_contains "$(jq -r '.message // empty' <<< "$RUN_OUT")" "Recent commits:" \
  "first-prompt message contains the wrapped SessionStart context"
assert_contains "$(jq -r '.message // empty' <<< "$RUN_OUT")" "kimi-profile-fixture.invalid" \
  "first-prompt message carries .claude/PROJECT_PROFILE.md, the file init-profile writes"
SENTINEL="$RUNTIME/kimi-session-context/$CONTEXT_SID.session-context.sh.once"
assert_file "$SENTINEL" "once-per-session sentinel lives under the private runtime dir"
run_payload UserPromptSubmit session-context.sh "$PAYLOAD" \
  "the same session gets no duplicate context" ALLOW
run_payload UserPromptSubmit session-context.sh \
  "$(prompt_payload session_context_once_02 "Please continue")" \
  "a different Kimi session gets its own context" MESSAGE

section "SessionEnd releases only the ending session's first-prompt sentinel"
ONCE_DIR="$RUNTIME/kimi-session-context"
OTHER_SENTINEL="$ONCE_DIR/session_context_once_02.session-context.sh.once"
PREFIX_SENTINEL="$ONCE_DIR/${CONTEXT_SID}x.session-context.sh.once"
mkdir -p "$PREFIX_SENTINEL"
assert_file "$OTHER_SENTINEL" "a parallel session holds its own sentinel"
# Each id below must release nothing: a dotted id the shadow sanitizer would
# fold onto session_context_once_02, a traversal that resolves to its sentinel,
# and two ids that begin with a valid id and only fail the regex at its $
# anchor, one running into the other session's sentinel name and one passing
# through the first session's sentinel and back out with "..". Both sentinels
# are put back after each id, so a release is reported by the id that caused
# it and does not cascade into the cases after it.
for HOSTILE in 'session.context_once_02' '../kimi-session-context/session_context_once_02' \
  'session_context_once_02.session-context' \
  "$CONTEXT_SID.session-context.sh.once/../session_context_once_02"; do
  run_payload SessionEnd session-end-cleanup.sh \
    "$(tool_payload SessionEnd "$HOSTILE" Bash '{"command":""}')" \
    "SessionEnd for id '$HOSTILE' has no protocol output" ALLOW
  assert_file "$OTHER_SENTINEL" "id '$HOSTILE' cannot release another session's sentinel"
  assert_file "$SENTINEL" "id '$HOSTILE' leaves the first session's sentinel"
  mkdir -p "$OTHER_SENTINEL" "$SENTINEL"
done
# Names the ending id's glob does match, but that are not an empty sentinel
# directory: a regular file, a directory with contents, and a symlink to an
# empty directory. The hook's rmdir must leave all three, and must not follow
# the link to the directory behind it.
PLANTED_FILE="$ONCE_DIR/${CONTEXT_SID}.planted.once"
PLANTED_FULL="$ONCE_DIR/${CONTEXT_SID}.full.once"
PLANTED_LINK="$ONCE_DIR/${CONTEXT_SID}.link.once"
LINK_TARGET="$TMP_ROOT/once-link-target"
mkdir -p "$PLANTED_FULL" "$LINK_TARGET"
: > "$PLANTED_FILE"
: > "$PLANTED_FULL/keep"
ln -s "$LINK_TARGET" "$PLANTED_LINK"
run_payload SessionEnd session-end-cleanup.sh \
  "$(tool_payload SessionEnd "$CONTEXT_SID" Bash '{"command":""}')" \
  "SessionEnd with a sentinel to release has no protocol output" ALLOW
assert_no_file "$SENTINEL" "SessionEnd releases the ending session's sentinel"
assert_file "$OTHER_SENTINEL" "a parallel session's sentinel survives that SessionEnd"
assert_file "$PREFIX_SENTINEL" "an id that only extends the ending id keeps its sentinel"
if [[ -f "$PLANTED_FILE" && ! -L "$PLANTED_FILE" ]]; then
  pass "a regular file under the ending id's sentinel name survives"
else
  fail "a regular file under the ending id's sentinel name survives" "missing $PLANTED_FILE"
fi
assert_file "$PLANTED_FULL/keep" "a sentinel-named directory with contents keeps them"
if [[ -L "$PLANTED_LINK" && -d "$LINK_TARGET" ]]; then
  pass "a sentinel-named symlink is neither removed nor followed"
else
  fail "a sentinel-named symlink is neither removed nor followed" "link or its target is gone"
fi
rm -rf "$PLANTED_FILE" "$PLANTED_FULL" "$PLANTED_LINK" "$LINK_TARGET"
run_payload UserPromptSubmit session-context.sh "$PAYLOAD" \
  "a resumed session (same id after SessionEnd) gets the context once more" MESSAGE
assert_file "$SENTINEL" "the resumed session claims a fresh sentinel"
ln -s "$RUNTIME" "$TMP_ROOT/runtime-link"
RUN_OUT=$(tool_payload SessionEnd session_context_once_02 Bash '{"command":""}' | \
  HOME="$RUN_HOME" CLADE_RUNTIME_DIR="$TMP_ROOT/runtime-link" CP_SHADOW_DIR="$SHADOW" \
  bash -c "$(hook_command "$RUN_HOME" SessionEnd session-end-cleanup.sh)")
RUN_RC=$?
assert_eq "$RUN_RC|$RUN_OUT" "0|" "a symlinked runtime root fails open with no output"
assert_file "$OTHER_SENTINEL" "a symlinked runtime root is never followed to a sentinel"
RUN_OUT=$(tool_payload SessionEnd session_context_once_02 Bash '{"command":""}' | \
  HOME="$RUN_HOME" CLADE_RUNTIME_DIR="$RUNTIME" CP_SHADOW_DIR="$TMP_ROOT/no-shadow-dir" \
  bash -c "$(hook_command "$RUN_HOME" SessionEnd session-end-cleanup.sh)")
RUN_RC=$?
assert_eq "$RUN_RC|$RUN_OUT" "0|" "SessionEnd with no shadow dir exits 0 silently"
assert_no_file "$OTHER_SENTINEL" "the sentinel is released even when the session left no shadow dir"
rmdir "$PREFIX_SENTINEL" 2>/dev/null

section "memory sync on both PostToolUse matchers"
: > "$RUN_HOME/.claude/.sync-config"
cat > "$RUN_HOME/.claude/scripts/sync-push.sh" <<'EOF'
#!/usr/bin/env bash
printf 'push\n' >> "$SYNC_MARKER"
EOF
chmod +x "$RUN_HOME/.claude/scripts/sync-push.sh"
run_payload PostToolUse memory-sync.sh \
  "$(tool_payload PostToolUse session_memory Edit "{\"path\":\"$RUN_HOME/.claude/hooks/learned.md\",\"old_string\":\"a\",\"new_string\":\"b\"}")" \
  "memory-sync Edit is fire-and-forget with no stdout" ALLOW
for _ in $(seq 1 50); do [[ -f "$SYNC_MARKER" ]] && break; sleep 0.1; done
assert_eq "$(grep -c '^push$' "$SYNC_MARKER" 2>/dev/null || true)" "1" \
  "Kimi Edit path triggers the real memory-sync entry point"
run_payload PostToolUse memory-sync.sh \
  "$(tool_payload PostToolUse session_memory Bash '{"command":"touch ~/.claude/hooks/another.md"}')" \
  "memory-sync Bash is also fire-and-forget" ALLOW
for _ in $(seq 1 50); do [[ "$(grep -c '^push$' "$SYNC_MARKER" 2>/dev/null || true)" == 2 ]] && break; sleep 0.1; done
assert_eq "$(grep -c '^push$' "$SYNC_MARKER" 2>/dev/null || true)" "2" \
  "the distinct Bash wiring invokes the same command again"
run_payload PostToolUse memory-sync.sh \
  "$(tool_payload PostToolUse session_memory Edit "{\"path\":\"$PROJ/src/app.py\",\"old_string\":\"one\",\"new_string\":\"two\"}")" \
  "an unsynced path is a safe no-op" ALLOW
assert_eq "$(grep -c '^push$' "$SYNC_MARKER" 2>/dev/null || true)" "2" \
  "unsynced Edit does not invoke sync-push"

section "remaining adapter protocol forms and fail-open"
ADAPTER="$RUN_HOME/.kimi-code/hooks/decision-to-kimi.sh"
LEGACY="$TMP_ROOT/legacy-block.sh"
cat > "$LEGACY" <<'EOF'
#!/usr/bin/env bash
cat >/dev/null
printf '%s' '{"decision":"block","reason":"legacy block reason"}'
EOF
chmod +x "$LEGACY"
RUN_OUT=$(prompt_payload session_legacy "block this" | HOME="$RUN_HOME" "$ADAPTER" "$LEGACY")
RUN_RC=$?
assert_verdict "legacy decision:block becomes a Kimi block" BLOCK
assert_contains "$(jq -r '.hookSpecificOutput.permissionDecisionReason // empty' <<< "$RUN_OUT")" \
  "legacy block reason" "legacy block reason survives"
LEGACY_REWRITE="$TMP_ROOT/legacy-rewrite.sh"
cat > "$LEGACY_REWRITE" <<'EOF'
#!/usr/bin/env bash
cat >/dev/null
printf '%s' '{"decision":"allow","updatedInput":{"command":"echo safer"}}'
EOF
chmod +x "$LEGACY_REWRITE"
RUN_OUT=$(prompt_payload session_legacy_rewrite "rewrite this" | HOME="$RUN_HOME" "$ADAPTER" "$LEGACY_REWRITE")
RUN_RC=$?
assert_verdict "legacy top-level updatedInput becomes a deny" BLOCK
assert_contains "$(jq -r '.hookSpecificOutput.permissionDecisionReason // empty' <<< "$RUN_OUT")" \
  "echo safer" "legacy rewrite denial names the safer command"
NONCOMMAND_REWRITE="$TMP_ROOT/noncommand-rewrite.sh"
cat > "$NONCOMMAND_REWRITE" <<'EOF'
#!/usr/bin/env bash
cat >/dev/null
printf '%s' '{"hookSpecificOutput":{"updatedInput":{"file_path":"/tmp/safer.txt"}}}'
EOF
chmod +x "$NONCOMMAND_REWRITE"
RUN_OUT=$(prompt_payload session_noncommand_rewrite "rewrite this" | HOME="$RUN_HOME" "$ADAPTER" "$NONCOMMAND_REWRITE")
RUN_RC=$?
assert_verdict "a non-command updatedInput is still refused, never dropped" BLOCK
assert_contains "$(jq -r '.hookSpecificOutput.permissionDecisionReason // empty' <<< "$RUN_OUT")" \
  "/tmp/safer.txt" "non-command rewrite denial describes the requested input"
EMPTY_BLOCK="$TMP_ROOT/empty-block.sh"
printf '#!/usr/bin/env bash\ncat >/dev/null\nexit 2\n' > "$EMPTY_BLOCK"
chmod +x "$EMPTY_BLOCK"
RUN_OUT=$(prompt_payload session_empty_block "stop" | HOME="$RUN_HOME" "$ADAPTER" "$EMPTY_BLOCK" 2>/dev/null)
RUN_RC=$?
assert_verdict "exit 2 with no stderr still blocks" BLOCK
assert_contains "$(jq -r '.hookSpecificOutput.permissionDecisionReason // empty' <<< "$RUN_OUT")" \
  "Blocked by UserPromptSubmit hook" "an empty block reason gets Kimi's default reason"
EMPTY_JSON="$TMP_ROOT/empty-json-block.sh"
printf '#!/usr/bin/env bash\ncat >/dev/null\nprintf "%%s" '\''{"decision":"block"}'\''\n' > "$EMPTY_JSON"
chmod +x "$EMPTY_JSON"
RUN_OUT=$(prompt_payload session_empty_json "stop" | HOME="$RUN_HOME" "$ADAPTER" "$EMPTY_JSON")
RUN_RC=$?
assert_contains "$(jq -r '.hookSpecificOutput.permissionDecisionReason // empty' <<< "$RUN_OUT")" \
  "Blocked by UserPromptSubmit hook" "an empty JSON block reason also gets the default"
MALFORMED="$TMP_ROOT/malformed-input.sh"
cat > "$MALFORMED" <<'EOF'
#!/usr/bin/env bash
input=$(cat)
if [[ "$input" == '{broken' ]]; then
  printf '%s' '{"decision":"block","reason":"raw input preserved"}'
else
  printf '%s' '{"decision":"block","reason":"raw input lost"}'
fi
EOF
chmod +x "$MALFORMED"
RUN_OUT=$(printf '{broken' | HOME="$RUN_HOME" "$ADAPTER" "$MALFORMED")
RUN_RC=$?
assert_contains "$(jq -r '.hookSpecificOutput.permissionDecisionReason // empty' <<< "$RUN_OUT")" \
  "raw input preserved" "malformed JSON reaches the wrapped hook unchanged under fail-open"
printf 'not a directory\n' > "$TMP_ROOT/runtime-blocker"
RUN_OUT=$(prompt_payload session_runtime_failure "continue" | HOME="$RUN_HOME" CLAUDE_PROJECT_DIR="$PROJ" \
  CLADE_RUNTIME_DIR="$TMP_ROOT/runtime-blocker" "$ADAPTER" --once-per-session \
  "$RUN_HOME/.claude/hooks/session-context.sh")
RUN_RC=$?
assert_eq "$RUN_RC|$RUN_OUT" "0|" "unavailable private runtime state fails open without context"
PLAIN="$TMP_ROOT/plain-context.sh"
cat > "$PLAIN" <<'EOF'
#!/usr/bin/env bash
cat >/dev/null
printf 'plain prompt context'
EOF
chmod +x "$PLAIN"
RUN_OUT=$(prompt_payload session_plain "continue" | HOME="$RUN_HOME" "$ADAPTER" "$PLAIN")
RUN_RC=$?
assert_eq "$RUN_OUT" "plain prompt context" "plain stdout uses Kimi's prompt-context channel unchanged"
# A payload larger than any pipe buffer blocks its writer until the reader takes
# it, so an adapter, or a wrapped hook, that leaves stdin unread hands its writer
# SIGPIPE on every run. A two-byte payload did so on about one run in 400, which
# is how this case failed a gate once and passed on its rerun.
BIG_PAYLOAD=$(printf '{"hook_event_name":"PreToolUse","session_id":"s","cwd":"%s","tool_name":"Write","tool_input":{"path":"%s/big.txt","content":"%s"}}' \
  "$PROJ" "$PROJ" "$(head -c 262144 /dev/zero | tr '\0' x)")
NO_JQ_BIN="$TMP_ROOT/no-jq-bin"
mkdir -p "$NO_JQ_BIN"
ln -sf "$(command -v bash)" "$NO_JQ_BIN/bash"
ln -sf "$(command -v cat)" "$NO_JQ_BIN/cat"
DENY_UNREAD="$TMP_ROOT/deny-unread.sh"
cat > "$DENY_UNREAD" <<'EOF'
#!/usr/bin/env bash
printf '%s' '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"denied unread"}}'
EOF
chmod +x "$DENY_UNREAD"
unread_cases() {  # ADAPTER — one line per case: "ok <case>" or "FAIL <case>: <why>"
  local adapter="$1" out rc
  out=$(printf '%s' "$BIG_PAYLOAD" | HOME="$RUN_HOME" "$adapter" "$TMP_ROOT/does-not-exist" 2>/dev/null)
  rc=$?
  if [[ "$rc|$out" == "0|" ]]; then echo "ok missing"; else echo "FAIL missing: rc=$rc"; fi
  out=$(printf '%s' "$BIG_PAYLOAD" | HOME="$RUN_HOME" PATH="$NO_JQ_BIN" "$adapter" "$PLAIN" 2>/dev/null)
  rc=$?
  if [[ "$rc|$out" == "0|" ]]; then echo "ok no-jq"; else echo "FAIL no-jq: rc=$rc"; fi
  out=$(printf '%s' "$BIG_PAYLOAD" | HOME="$RUN_HOME" "$adapter" "$DENY_UNREAD" 2>/dev/null)
  rc=$?
  if [[ "$rc" == 0 && "$(jq -r '.hookSpecificOutput.permissionDecision // empty' <<< "$out" 2>/dev/null)" == deny ]]; then
    echo "ok deny-unread"
  else
    echo "FAIL deny-unread: rc=$rc, the deny was dropped"
  fi
}
UNREAD_OUT=$(unread_cases "$ADAPTER")
assert_contains "$UNREAD_OUT" "ok missing" "missing wrapped hook fails open, reading the whole payload"
assert_contains "$UNREAD_OUT" "ok no-jq" "missing jq fails open, reading the whole payload"
assert_contains "$UNREAD_OUT" "ok deny-unread" "a deny from a hook that never reads its large payload still blocks"
# Each guard can go red: a copy of the installed adapter with one removed must
# fail a case above.
unread_mutation() {  # NAME OLD NEW — literal text, replaced exactly once
  local mutant="$TMP_ROOT/adapter-mutant-$1.sh" first
  if ! python3 - "$ADAPTER" "$mutant" "$2" "$3" <<'PY'
import sys
from pathlib import Path
source, dest, old, new = sys.argv[1:]
text = Path(source).read_text(encoding="utf-8")
if text.count(old) != 1:
    sys.exit(1)
Path(dest).write_text(text.replace(old, new), encoding="utf-8")
PY
  then
    fail "adapter mutation $1 goes red" "its text no longer matches the adapter exactly once"
    return 0
  fi
  chmod +x "$mutant"
  first=$(unread_cases "$mutant" | grep -m1 '^FAIL')
  if [[ -n "$first" ]]; then pass "adapter mutation $1 goes red: $first"
  else fail "adapter mutation $1 goes red" "every case stayed green"; fi
}
unread_mutation drain '  cat >/dev/null 2>&1' '  :'
unread_mutation missing-hook-drain 'if [[ -z "$WRAPPED" || ! -x "$WRAPPED" ]] || ! command' \
  '[[ -n "$WRAPPED" && -x "$WRAPPED" ]] || exit 0; if ! command'
unread_mutation no-jq-drain ']] || ! command -v jq >/dev/null 2>&1; then' \
  ']] || { command -v jq >/dev/null 2>&1 || exit 0; false; }; then'
unread_mutation wrapped-status '; exit "${PIPESTATUS[1]}")' ')'
NONZERO="$TMP_ROOT/nonzero-hook.sh"
cat > "$NONZERO" <<'EOF'
#!/usr/bin/env bash
cat >/dev/null
printf 'partial output that must not be injected'
exit 1
EOF
chmod +x "$NONZERO"
RUN_OUT=$(prompt_payload session_nonzero "continue" | HOME="$RUN_HOME" "$ADAPTER" "$NONZERO" 2>/dev/null)
RUN_RC=$?
assert_eq "$RUN_RC|$RUN_OUT" "0|" "a non-zero, non-block wrapped exit fails open without partial context"
WRONG_EVENT="$RUNTIME/kimi-session-context/session_wrong_event.session-context.sh.once"
RUN_OUT=$(tool_payload SessionStart session_wrong_event Bash '{"command":""}' | \
  HOME="$RUN_HOME" CLAUDE_PROJECT_DIR="$PROJ" CLADE_RUNTIME_DIR="$RUNTIME" \
  "$ADAPTER" --once-per-session "$RUN_HOME/.claude/hooks/session-context.sh")
RUN_RC=$?
assert_eq "$RUN_RC|$RUN_OUT" "0|" "once-only context does not run on SessionStart itself"
assert_no_file "$WRONG_EVENT" "wrong-event invocation writes no once sentinel"
BAD_ID='bad.id'
BAD_SENTINEL="$RUNTIME/kimi-session-context/$BAD_ID.session-context.sh.once"
RUN_OUT=$(prompt_payload "$BAD_ID" "continue" | HOME="$RUN_HOME" CLAUDE_PROJECT_DIR="$PROJ" \
  CLADE_RUNTIME_DIR="$RUNTIME" "$ADAPTER" --once-per-session "$RUN_HOME/.claude/hooks/session-context.sh")
RUN_RC=$?
assert_eq "$RUN_RC|$RUN_OUT" "0|" "a non-Kimi-shaped session id cannot arm first-prompt context"
assert_no_file "$BAD_SENTINEL" "invalid session id writes no sentinel"
NORMALISE="$TMP_ROOT/normalise-check.sh"
cat > "$NORMALISE" <<'EOF'
#!/usr/bin/env bash
input=$(cat)
jq -nr --argjson input "$input" '
  if ($input.hook_event_name == "UserPromptSubmit"
      and ($input.prompt | type) == "string"
      and ($input | has("transcript_path"))
      and $input.transcript_path == null)
  then "normalised" else "not normalised" end'
EOF
chmod +x "$NORMALISE"
RUN_OUT=$(prompt_payload session_normalise "one two" | HOME="$RUN_HOME" "$ADAPTER" "$NORMALISE")
RUN_RC=$?
assert_eq "$RUN_OUT" "normalised" "event name, prompt string and null transcript reach the wrapped hook"
EVENT_DEFAULT="$TMP_ROOT/event-default-check.sh"
cat > "$EVENT_DEFAULT" <<'EOF'
#!/usr/bin/env bash
input=$(cat)
jq -nr --argjson input "$input" '
  {hookSpecificOutput:{permissionDecision:"deny",permissionDecisionReason:(
    if ($input | has("hook_event_name")) then "event key present" else "event key missing" end)}}'
EOF
chmod +x "$EVENT_DEFAULT"
RUN_OUT=$(jq -nc '{session_id:"session_event_default",prompt:[{type:"text",text:"continue"}]}' | \
  HOME="$RUN_HOME" "$ADAPTER" "$EVENT_DEFAULT")
RUN_RC=$?
assert_contains "$(jq -r '.hookSpecificOutput.permissionDecisionReason // empty' <<< "$RUN_OUT")" \
  "event key present" "adapter supplies hook_event_name even for a hand-piped payload"

section "installer migration, idempotency and user entries"
# One parser and one spec list for every config.toml check below. Specs name
# the alternation the way install.sh's list does; written() is what lands in
# config.toml, anchored as ^(…)$ because Kimi applies a matcher unanchored.
KIMI_CFG_PY="$TMP_ROOT/kimi_cfg.py"
cat > "$KIMI_CFG_PY" <<'PY'
import re, sys
SPECS = [
    ("PreToolUse", "Bash", "pre-tool-guardian.sh", "5", ""),
    ("PreToolUse", "Edit|Write", "linter-config-guard.sh", "5", ""),
    ("UserPromptSubmit", "", "secret-scanner.sh", "5", ""),
    ("UserPromptSubmit", "", "correction-detector.sh", "5", ""),
    ("PostToolUse", "Edit|Write", "edit-shadow-detector.sh", "5", ""),
    ("PostToolUse", "Bash", "revert-detector.sh", "5", ""),
    ("SessionStart", "startup|clear", "session-baseline.sh", "5", ""),
    ("SessionEnd", "", "session-end-cleanup.sh", "5", ""),
    ("UserPromptSubmit", "", "session-context.sh", "10", "--once-per-session "),
    ("Stop", "", "stop-check.sh", "10", ""),
    ("PostToolUse", "Edit|Write", "memory-sync.sh", "10", ""),
    ("PostToolUse", "Bash", "memory-sync.sh", "10", ""),
]
def written(matcher):
    return f"^({matcher})$" if matcher else ""
def command(home, hook, mode):
    return f"{home}/.kimi-code/hooks/decision-to-kimi.sh {mode}{home}/.claude/hooks/{hook}"
def entries(path):
    text = open(path, encoding="utf-8").read()
    found = []
    for chunk in re.split(r"(?m)^\[\[hooks\]\]\s*$", text)[1:]:
        chunk = re.split(r"(?m)^\[(?!\[hooks\]\])", chunk, maxsplit=1)[0]
        def field(name):
            m = re.search(r"(?m)^" + name + r"\s*=\s*(.+?)\s*$", chunk)
            return m.group(1).strip() if m else None
        found.append({k: field(k) for k in ("event", "matcher", "command", "timeout")})
    return found
def check(home, expected_total, user_mode):
    found = entries(home + "/.kimi-code/config.toml")
    errors = []
    if len(found) != int(expected_total):
        errors.append(f"entry count {len(found)} != {expected_total}")
    for event, matcher, hook, timeout, mode in SPECS:
        want = {"event": f'"{event}"', "matcher": f'"{written(matcher)}"',
                "command": f'"{command(home, hook, mode)}"', "timeout": timeout}
        count = sum(e == want for e in found)
        if count != 1:
            errors.append(f"{event}/{written(matcher)}/{hook}: exact entry count {count}")
    if user_mode == "user" and sum(e["command"] == '"custom-user-hook"' for e in found) != 1:
        errors.append("user-written entry missing or duplicated")
    if errors:
        print("; ".join(errors))
        sys.exit(1)
def legacy(home):
    # The twelve tables exactly as install.sh wrote them before matchers were
    # anchored: same events, commands and timeouts, bare alternations.
    with open(home + "/.kimi-code/config.toml", "a", encoding="utf-8") as out:
        for event, matcher, hook, timeout, mode in SPECS:
            out.write(f'\n[[hooks]]\nevent = "{event}"\nmatcher = "{matcher}"\n'
                      f'command = "{command(home, hook, mode)}"\ntimeout = {timeout}\n')
def select(path, probes):
    # matchHooks.ts matches$1: an empty matcher matches every value, any other
    # is new RegExp(pattern).test(value), a search rather than a full match;
    # re.search is the same operation for these patterns.
    found = entries(path)
    for probe in probes:
        event, value = probe.split(" ", 1)
        hooks = sorted(e["command"].strip('"').rsplit("/", 1)[1] for e in found
                       if e["event"] == f'"{event}"'
                       and (e["matcher"] in (None, '""') or re.search(e["matcher"][1:-1], value)))
        print(f"{probe}: {' '.join(hooks) or '-'}")
action, args = sys.argv[1], sys.argv[2:]
if action == "check":
    check(*args)
elif action == "legacy":
    legacy(*args)
elif action == "select":
    select(args[0], args[1:])
elif action == "keys":  # the records install.sh keeps in .clade-hooks-state
    print("\n".join(f"{e}^{m}^{h}" for e, m, h, _, _ in SPECS))
else:
    sys.exit(f"unknown action {action}")
PY
check_config() { python3 "$KIMI_CFG_PY" check "$@"; }

# What Kimi would run for a tool or source with the installed config. The MCP
# names contain a matcher's word without being that tool; unanchored, each of
# them selected the hook wired for the real one.
SELECT_OUT=$(python3 "$KIMI_CFG_PY" select "$RUN_HOME/.kimi-code/config.toml" \
  "PreToolUse Bash" "PreToolUse mcp__shell__Bash" "PreToolUse Edit" "PreToolUse mcp__notes__Write" \
  "PostToolUse Write" "PostToolUse mcp__fs__EditFile" "PostToolUse Bash" "PostToolUse BashOutput" \
  "SessionStart startup" "SessionStart clear" "SessionStart resume" 2>&1)
assert_eq "$SELECT_OUT" "PreToolUse Bash: pre-tool-guardian.sh
PreToolUse mcp__shell__Bash: -
PreToolUse Edit: linter-config-guard.sh
PreToolUse mcp__notes__Write: -
PostToolUse Write: edit-shadow-detector.sh memory-sync.sh
PostToolUse mcp__fs__EditFile: -
PostToolUse Bash: memory-sync.sh revert-detector.sh
PostToolUse BashOutput: -
SessionStart startup: session-baseline.sh
SessionStart clear: session-baseline.sh
SessionStart resume: -" "installed matchers select only the named tools and sources, applied as Kimi applies them"

OLD_HOME="$TMP_ROOT/old-guardian-home"
mkdir -p "$OLD_HOME/.kimi-code"
cat > "$OLD_HOME/.kimi-code/config.toml" <<EOF
default_model = "kimi-code/k3"

[[hooks]]
event = "PreToolUse"
matcher = "Bash"
command = "$OLD_HOME/.kimi-code/hooks/decision-to-kimi.sh $OLD_HOME/.claude/hooks/pre-tool-guardian.sh"
timeout = 5
EOF
install_home "$OLD_HOME" "$TMP_ROOT/old-install-1.log"
OLD_RC=$?
assert_eq "$OLD_RC" "0" "legacy-only guardian home installs successfully"
OLD_CHECK=$(check_config "$OLD_HOME" 12 legacy 2>&1)
assert_eq "$OLD_CHECK" "" "legacy guardian migrates to exactly the 12-entry portable set"
install_home "$OLD_HOME" "$TMP_ROOT/old-install-2.log"
SECOND_CHECK=$(check_config "$OLD_HOME" 12 legacy 2>&1)
assert_eq "$SECOND_CHECK" "" "second install adds no duplicate entries"

USER_HOME="$TMP_ROOT/user-hook-home"
mkdir -p "$USER_HOME/.kimi-code"
cat > "$USER_HOME/.kimi-code/config.toml" <<'EOF'
default_model = "kimi-code/k3"

[[hooks]]
event = "SessionStart"
matcher = "custom-user-matcher"
command = "custom-user-hook"
timeout = 17
EOF
USER_BLOCK=$(sed -n '/^\[\[hooks\]\]$/,$p' "$USER_HOME/.kimi-code/config.toml")
install_home "$USER_HOME" "$TMP_ROOT/user-install-1.log"
USER_CHECK=$(check_config "$USER_HOME" 13 user 2>&1)
assert_eq "$USER_CHECK" "" "user-written hook survives beside the portable set"
install_home "$USER_HOME" "$TMP_ROOT/user-install-2.log"
USER_CHECK=$(check_config "$USER_HOME" 13 user 2>&1)
assert_eq "$USER_CHECK" "" "reinstall preserves the user entry exactly once"
assert_eq "$(sed -n '/^\[\[hooks\]\]$/,$p' "$USER_HOME/.kimi-code/config.toml" | head -5)" "$USER_BLOCK" \
  "the user-written TOML block is byte-for-byte untouched"

# A whole install from before the anchoring: every Clade table is anchored in
# place, nothing is appended, and a user's own unanchored entry is not touched.
# default_permission_mode is set so the root-key insert, which rewrites the
# file without keeping its mode, does not run; the mode case is about the
# anchoring rewrite alone.
UPGRADE_HOME="$TMP_ROOT/unanchored-upgrade-home"
UPGRADE_CFG="$UPGRADE_HOME/.kimi-code/config.toml"
mkdir -p "$UPGRADE_HOME/.kimi-code"
cat > "$UPGRADE_CFG" <<'EOF'
default_model = "kimi-code/k3"
default_permission_mode = "manual"

[[hooks]]
event = "PostToolUse"
matcher = "Edit|Write"
command = "custom-user-hook"
timeout = 17
EOF
python3 "$KIMI_CFG_PY" legacy "$UPGRADE_HOME"
chmod 600 "$UPGRADE_CFG"
first_hooks_block() { sed -n '/^\[\[hooks\]\]$/,/^timeout/p' "$1" | head -5; }
UPGRADE_USER_BLOCK=$(first_hooks_block "$UPGRADE_CFG")
install_home "$UPGRADE_HOME" "$TMP_ROOT/upgrade-install-1.log"
assert_eq "$(check_config "$UPGRADE_HOME" 13 user 2>&1)" "" \
  "an unanchored install is anchored in place: 12 Clade entries and the user's, none appended"
assert_eq "$(grep -c '^  Anchored: ' "$TMP_ROOT/upgrade-install-1.log")" "7" \
  "install names each of the seven entries it anchored"
assert_eq "$(first_hooks_block "$UPGRADE_CFG")" "$UPGRADE_USER_BLOCK" \
  "a user's own unanchored entry is left exactly as written"
assert_eq "$(stat -c %a "$UPGRADE_CFG" 2>/dev/null || stat -f %Lp "$UPGRADE_CFG")" "600" \
  "anchoring keeps config.toml's 0600 mode"
UPGRADE_SUM=$(cksum < "$UPGRADE_CFG")
install_home "$UPGRADE_HOME" "$TMP_ROOT/upgrade-install-2.log"
assert_eq "$(cksum < "$UPGRADE_CFG")" "$UPGRADE_SUM" "reinstall after the upgrade leaves config.toml byte-identical"

# Stale copies: an anchored entry beside its unanchored twin (an older
# install.sh run after a newer one), and the same unanchored entry twice. Each
# ends as one anchored entry; no unanchored copy is left firing. Clade's own
# guardian command wired by hand on ANOTHER event is not Clade's table, and is
# kept exactly as written.
PAIR_HOME="$TMP_ROOT/stale-copies-home"
mkdir -p "$PAIR_HOME/.kimi-code"
PAIR_GUARD="$PAIR_HOME/.kimi-code/hooks/decision-to-kimi.sh $PAIR_HOME/.claude/hooks/pre-tool-guardian.sh"
PAIR_REVERT="$PAIR_HOME/.kimi-code/hooks/decision-to-kimi.sh $PAIR_HOME/.claude/hooks/revert-detector.sh"
{
  printf 'default_model = "kimi-code/k3"\n'
  printf '\n[[hooks]]\nevent = "PreToolUse"\nmatcher = "^(Bash)$"\ncommand = "%s"\ntimeout = 5\n' "$PAIR_GUARD"
  printf '\n[[hooks]]\nevent = "PreToolUse"\nmatcher = "Bash"\ncommand = "%s"\ntimeout = 5\n' "$PAIR_GUARD"
  printf '\n[[hooks]]\nevent = "PostToolUse"\nmatcher = "Bash"\ncommand = "%s"\ntimeout = 5\n' "$PAIR_REVERT"
  printf '\n[[hooks]]\nevent = "PostToolUse"\nmatcher = "Bash"\ncommand = "%s"\ntimeout = 5\n' "$PAIR_REVERT"
  printf '\n[[hooks]]\nevent = "Stop"\nmatcher = "Bash"\ncommand = "%s"\ntimeout = 7\n' "$PAIR_GUARD"
} > "$PAIR_HOME/.kimi-code/config.toml"
install_home "$PAIR_HOME" "$TMP_ROOT/stale-copies-install.log"
assert_eq "$(check_config "$PAIR_HOME" 13 legacy 2>&1)" "" \
  "stale unanchored copies collapse to one anchored entry each"
assert_eq "$(grep -A2 '^event = "Stop"$' "$PAIR_HOME/.kimi-code/config.toml" | sed -n 2p)" 'matcher = "Bash"' \
  "the guardian command wired on another event keeps its own matcher"

# A dropped copy loses only the lines Clade writes for an entry: the header,
# its four keys and blank lines. A comment above the next table stays, and an
# indented table header ends the copy, so the keys under it stay too, even one
# named like a hook key. A copy holding any other line is refused whole. Each
# case also runs with no usable python, so with no tomllib check, as on a stock
# macOS python3: the line rewrite has to be safe on its own.
KIMI_ENTRY='\n[[hooks]]\nevent = "%s"\nmatcher = "%s"\ncommand = "%s"\ntimeout = 5\n'
kimi_cmd() { printf '%s' "$1/.kimi-code/hooks/decision-to-kimi.sh $1/.claude/hooks/$2"; }
stale_neighbours() {  # home before|after
  local guard revert
  guard=$(kimi_cmd "$1" pre-tool-guardian.sh)
  revert=$(kimi_cmd "$1" revert-detector.sh)
  printf 'default_model = "kimi-code/k3"\ndefault_permission_mode = "manual"\n'
  printf "$KIMI_ENTRY" PreToolUse '^(Bash)$' "$guard"
  [[ "$2" == after ]] || printf "$KIMI_ENTRY" PreToolUse Bash "$guard"
  printf '\n# my provider settings\n  [services.mine]\n  api_key = "keep-me"\ntimeout = 30\n'
  if [[ "$2" == after ]]; then
    printf "$KIMI_ENTRY" PostToolUse '^(Bash)$' "$revert"
  else
    printf "$KIMI_ENTRY" PostToolUse Bash "$revert"
    printf "$KIMI_ENTRY" PostToolUse Bash "$revert"
  fi
  printf '\n# Search service: keep the fetch key below in sync with the vault\n'
  printf '[services.moonshot_search]\nkey = "v"\n'
}
# The first lines of file $1, as many as text $2 has, without the root key the
# Kimi skill view inserts (python mode only; a separate writer).
head_like() {
  grep -v '^extra_skill_dirs = ' "$1" | head -n "$(( $(printf '%s\n' "$2" | wc -l) ))"
}
install_home_with() {  # home log python|no-python
  if [[ "$3" == no-python ]]; then
    HOME="$1" KIMI_CODE_HOME="$1/.kimi-code" PATH="$TIMEOUT_BIN:$PATH" \
      bash "$INSTALL_SH" </dev/null > "$2" 2>&1
  else
    install_home "$1" "$2"
  fi
}
for py_mode in python no-python; do
  NB_HOME="$TMP_ROOT/stale-neighbours-$py_mode-home"
  NB_CFG="$NB_HOME/.kimi-code/config.toml"
  mkdir -p "$NB_HOME/.kimi-code"
  stale_neighbours "$NB_HOME" before > "$NB_CFG"
  install_home_with "$NB_HOME" "$TMP_ROOT/stale-neighbours-$py_mode.log" "$py_mode"
  NB_WANT=$(stale_neighbours "$NB_HOME" after)
  assert_eq "$(head_like "$NB_CFG" "$NB_WANT")" "$NB_WANT" \
    "$py_mode: dropping a stale copy keeps the comment, the indented table and its keys after it"
  assert_eq "$(check_config "$NB_HOME" 12 legacy 2>&1)" "" \
    "$py_mode: beside other tables, stale copies still collapse to one anchored entry each"

  EXTRA_HOME="$TMP_ROOT/stale-extra-key-$py_mode-home"
  EXTRA_CFG="$EXTRA_HOME/.kimi-code/config.toml"
  EXTRA_GUARD=$(kimi_cmd "$EXTRA_HOME" pre-tool-guardian.sh)
  mkdir -p "$EXTRA_HOME/.kimi-code"
  {
    printf 'default_model = "kimi-code/k3"\ndefault_permission_mode = "manual"\n'
    printf "$KIMI_ENTRY" PreToolUse Bash "$EXTRA_GUARD"
    printf "$KIMI_ENTRY" PreToolUse Bash "$EXTRA_GUARD"
    printf 'note = "mine"\n'
  } > "$EXTRA_CFG"
  EXTRA_BEFORE=$(cat "$EXTRA_CFG")
  install_home_with "$EXTRA_HOME" "$TMP_ROOT/stale-extra-key-$py_mode.log" "$py_mode"
  assert_eq "$(head_like "$EXTRA_CFG" "$EXTRA_BEFORE")|$(grep -c "^command = \"$EXTRA_GUARD\"$" "$EXTRA_CFG")" "$EXTRA_BEFORE|2" \
    "$py_mode: a copy holding a key Clade never writes is refused: both copies left as written, none appended"
  assert_eq "$(grep -c '^  Skipped: anchoring PreToolUse/Bash (a copy to drop holds a line Clade never writes)' \
    "$TMP_ROOT/stale-extra-key-$py_mode.log")" "1" "$py_mode: install names the anchoring it refused"
done

# What only a TOML parser sees: an original Kimi cannot parse, and Clade's
# guardian text inside a multi-line string, which the line rewrite reads as a
# table. Either way nothing is rewritten and no anchored copy is appended.
if python3 -c 'import tomllib' >/dev/null 2>&1; then
  for parse_case in invalid string; do
    PARSE_HOME="$TMP_ROOT/anchor-parse-$parse_case-home"
    PARSE_CFG="$PARSE_HOME/.kimi-code/config.toml"
    PARSE_GUARD=$(kimi_cmd "$PARSE_HOME" pre-tool-guardian.sh)
    mkdir -p "$PARSE_HOME/.kimi-code"
    {
      printf 'default_model = "kimi-code/k3"\ndefault_permission_mode = "manual"\n'
      if [[ "$parse_case" == invalid ]]; then
        printf 'default_model = "twice"\n'
        printf "$KIMI_ENTRY" PreToolUse Bash "$PARSE_GUARD"
      else
        printf '\n[notes]\ntext = """'
        printf "$KIMI_ENTRY" PreToolUse Bash "$PARSE_GUARD"
        printf '"""\n'
      fi
    } > "$PARSE_CFG"
    PARSE_BEFORE=$(cat "$PARSE_CFG")
    install_home "$PARSE_HOME" "$TMP_ROOT/anchor-parse-$parse_case.log"
    case "$parse_case" in
      invalid) PARSE_WHY='original config.toml does not parse' ;;
      string) PARSE_WHY='candidate would change more than this entry and its copies' ;;
    esac
    assert_eq "$(head_like "$PARSE_CFG" "$PARSE_BEFORE")|$(grep -c "^command = \"$PARSE_GUARD\"$" "$PARSE_CFG")" \
      "$PARSE_BEFORE|1" "tomllib check ($parse_case): config.toml is not rewritten and no anchored guardian is appended"
    assert_eq "$(grep -c "^  Skipped: anchoring PreToolUse/Bash ($PARSE_WHY" "$TMP_ROOT/anchor-parse-$parse_case.log")" "1" \
      "tomllib check ($parse_case): install names why it refused"
  done
else
  printf '  - tomllib anchoring checks (tomllib unavailable; not run)\n'
fi

section "a Clade group the user deleted stays deleted"
# install.sh records each group it wired in ~/.kimi-code/.clade-hooks-state, by
# its line in the install list (event^matcher^hook). A recorded group missing
# from config.toml was deleted by the user and is not added back.
KEEP_HOME="$TMP_ROOT/kept-out-home"
KEEP_CFG="$KEEP_HOME/.kimi-code/config.toml"
KEEP_STATE="$KEEP_HOME/.kimi-code/.clade-hooks-state"
KEEP_SEED="$TMP_ROOT/kept-out-seed"
KEEP_GONE='Stop//stop-check.sh: exact entry count 0'
SPEC_KEYS=$(python3 "$KIMI_CFG_PY" keys)
recorded_keys() { grep -v '^#' "$1" 2>/dev/null; }
drop_stop() {  # config.toml — remove Clade's Stop table, as a user deleting it by hand
  python3 - "$1" <<'PY'
import re, sys
from pathlib import Path
path = Path(sys.argv[1])
text, n = re.subn(r'\n\[\[hooks\]\]\nevent = "Stop"\nmatcher = ""\ncommand = "[^"\n]*/stop-check\.sh"\ntimeout = 10\n', "", path.read_text(encoding="utf-8"))
assert n == 1, n
path.write_text(text, encoding="utf-8")
PY
}
mkdir -p "$KEEP_HOME/.kimi-code" "$KEEP_SEED"
printf 'default_model = "kimi-code/k3"\n' > "$KEEP_CFG"
install_home "$KEEP_HOME" "$TMP_ROOT/kept-out-1.log"
assert_eq "$?|$(check_config "$KEEP_HOME" 12 legacy 2>&1)" "0|" "fresh install: all twelve groups present"
assert_eq "$(recorded_keys "$KEEP_STATE")" "$SPEC_KEYS" "fresh install: each of the twelve is recorded beside config.toml"
drop_stop "$KEEP_CFG"
cp "$KEEP_CFG" "$KEEP_STATE" "$KEEP_SEED/"
# kimi_probe INSTALL_SH CASE — also the oracle for the mutants below.
#   fresh:    a first install records all twelve groups
#   kept-out: a reinstall over the user's deletion leaves Stop out and says so
kimi_probe() {
  local script="$1" d errors=""
  case "$2" in
    fresh)
      d=$(mktemp -d "$TMP_ROOT/kimi-probe.XXXXXX") || return 1
      mkdir -p "$d/.kimi-code"
      printf 'default_model = "kimi-code/k3"\n' > "$d/.kimi-code/config.toml"
      HOME="$d" KIMI_CODE_HOME="$d/.kimi-code" bash "$script" </dev/null > "$d.log" 2>&1
      [[ "$(recorded_keys "$d/.kimi-code/.clade-hooks-state")" == "$SPEC_KEYS" ]] || errors="the twelve groups were not recorded"
      rm -rf "$d" "$d.log"
      ;;
    kept-out)
      cp "$KEEP_SEED/config.toml" "$KEEP_SEED/.clade-hooks-state" "$KEEP_HOME/.kimi-code/"
      HOME="$KEEP_HOME" KIMI_CODE_HOME="$KEEP_HOME/.kimi-code" bash "$script" </dev/null > "$TMP_ROOT/kept-out-probe.log" 2>&1
      [[ "$(check_config "$KEEP_HOME" 11 legacy 2>&1)" == "$KEEP_GONE" ]] || errors="Stop came back: $(check_config "$KEEP_HOME" 11 legacy 2>&1)"
      grep -qF 'Left out, as you removed it: Stop/* -> stop-check.sh' "$TMP_ROOT/kept-out-probe.log" \
        || errors="$errors; the reinstall did not name the group it left out"
      ;;
    *) errors="unknown kimi probe $2" ;;
  esac
  printf '%s' "$errors"
  [[ -z "$errors" ]]
}
assert_probe kimi_probe "$INSTALL_SH" kept-out "install, delete one Clade group, reinstall: the deleted group stays absent"
# uninstall.sh forgets each group it removes, not the one the user deleted.
HOME="$KEEP_HOME" KIMI_CODE_HOME="$KEEP_HOME/.kimi-code" PATH="$FAKE_BIN:$PATH" \
  bash "$UNINSTALL_SH" </dev/null > "$TMP_ROOT/kept-out-uninstall.log" 2>&1
assert_eq "$?|$(grep -c 'decision-to-kimi.sh' "$KEEP_CFG")|$(recorded_keys "$KEEP_STATE")" "0|0|Stop^^stop-check.sh" \
  "uninstall forgets the eleven groups it removed and keeps the record of the one the user deleted"
install_home "$KEEP_HOME" "$TMP_ROOT/kept-out-3.log"
assert_eq "$?|$(check_config "$KEEP_HOME" 11 legacy 2>&1)" "0|$KEEP_GONE" \
  "install after uninstall: the eleven come back, the deleted Stop group stays out"

# An entry ends at any table header, indented or not, in the presence check as
# in the anchoring rewrite: keys under an indented [x] belong to [x], so neither
# table below is a Clade entry, nothing is "anchored", and real ones are added.
IND_HOME="$TMP_ROOT/indented-header-home"
IND_CFG="$IND_HOME/.kimi-code/config.toml"
mkdir -p "$IND_HOME/.kimi-code"
{
  printf 'default_model = "kimi-code/k3"\ndefault_permission_mode = "manual"\n'
  printf '\n[[hooks]]\nevent = "Stop"\nmatcher = ""\n  [x]\ncommand = "%s"\ntimeout = 10\n' "$(kimi_cmd "$IND_HOME" stop-check.sh)"
  printf '\n[[hooks]]\nevent = "PostToolUse"\nmatcher = "Edit|Write"\n  [y]\ncommand = "%s"\ntimeout = 5\n' "$(kimi_cmd "$IND_HOME" edit-shadow-detector.sh)"
} > "$IND_CFG"
install_home "$IND_HOME" "$TMP_ROOT/indented-header.log"
assert_eq "$?|$(grep -c '^  Anchored: ' "$TMP_ROOT/indented-header.log")" "0|0" \
  "indented [x] header: the presence check sees no entry to anchor, as the anchoring rewrite does"
if python3 -c 'import tomllib' >/dev/null 2>&1; then
  IND_OUT=$(python3 - "$IND_CFG" "$(kimi_cmd "$IND_HOME" stop-check.sh)" "$(kimi_cmd "$IND_HOME" edit-shadow-detector.sh)" <<'PY'
import sys, tomllib
data = tomllib.load(open(sys.argv[1], "rb"))
hooks = data.get("hooks", [])
stop = sum(h.get("event") == "Stop" and h.get("command") == sys.argv[2] for h in hooks)
edit = sum(h.get("event") == "PostToolUse" and h.get("matcher") == "^(Edit|Write)$" and h.get("command") == sys.argv[3] for h in hooks)
print(f"stop={stop} edit={edit} x={data['x'].get('command') == sys.argv[2]} y={data['y'].get('command') == sys.argv[3]}")
PY
)
  assert_eq "$IND_OUT" "stop=1 edit=1 x=True y=True" \
    "indented [x] header: Clade's Stop and Edit|Write entries are wired as real entries; [x] and [y] keep their keys"
else
  printf '  - indented-header TOML check (tomllib unavailable; not run)\n'
fi

# Mutants that lose the deletion record must turn these probes red, each from a
# tree whose install.sh is the mutant and whose other entries link to the real
# ones; the same tree around the real install.sh is the control.
kimi_tree() {  # DIR MUTANT_INSTALL_SH
  local item
  mkdir -p "$1"
  for item in "$SRC_ROOT"/* "$SRC_ROOT"/.[!.]*; do
    [[ -e "$item" && "$(basename "$item")" != install.sh ]] && ln -s "$item" "$1/"
  done
  cp "$2" "$1/install.sh"
}
kimi_tree "$TMP_ROOT/install-control" "$INSTALL_SH"
assert_probe kimi_probe "$TMP_ROOT/install-control/install.sh" fresh "no-op install tree control remains green"
KIMI_INSTALL_MUTATIONS=(
  $'deleted-kept-out\tif [[ -f "$_kimi_state" ]] && grep -qxF "$_event^$_matcher^$_hook" "$_kimi_state"; then\tif false; then\tkept-out'
  $'record-written\tprintf \'%s\\n\' "$_kimi_record" > "$_kimi_state"\ttrue\tfresh'
)
for mutation in "${KIMI_INSTALL_MUTATIONS[@]}"; do
  IFS=$'\t' read -r name old new probe <<< "$mutation"
  tree="$TMP_ROOT/install-mut-$name"
  mkdir -p "$tree"
  if ! python3 - "$INSTALL_SH" "$tree/install.mutant" "$old" "$new" <<'PY'
import sys
from pathlib import Path
source, dest, old, new = sys.argv[1:]
text = Path(source).read_text(encoding="utf-8")
assert text.count(old) == 1, text.count(old)
Path(dest).write_text(text.replace(old, new), encoding="utf-8")
PY
  then
    fail "install mutation $name removes its intended guard" "mutation text not found"
    continue
  fi
  kimi_tree "$tree/src" "$tree/install.mutant"
  if ! bash -n "$tree/src/install.sh" 2>/dev/null; then
    fail "install mutation $name still parses" "a mutant that cannot run goes red for the wrong reason"
  elif kimi_probe "$tree/src/install.sh" "$probe" >/dev/null 2>&1; then
    fail "install mutation $name goes red" "mutant survived $probe"
  else
    pass "install mutation $name goes red"
  fi
done

EMPTY_HOME="$TMP_ROOT/no-config-home"
mkdir -p "$EMPTY_HOME/.kimi-code"
install_home "$EMPTY_HOME" "$TMP_ROOT/no-config-install.log"
assert_no_file "$EMPTY_HOME/.kimi-code/config.toml" "installer never fabricates Kimi config.toml"

printf '\n━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n'
if [[ "$TESTS_FAILED" == 0 ]]; then
  printf "  ${GREEN}ALL PASSED${NC} (%d/%d)\n" "$TESTS_PASSED" "$TESTS_RUN"
else
  printf "  ${RED}%d FAILED${NC} / %d passed / %d total\n" "$TESTS_FAILED" "$TESTS_PASSED" "$TESTS_RUN"
fi
printf '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n'
exit "$TESTS_FAILED"
