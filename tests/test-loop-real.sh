#!/usr/bin/env bash
# test-loop-real.sh — key-gated REAL-API tier for the loop harness
#
# ─── FLAKE-VERDICT POLICY ────────────────────────────────────────────────────
# One SUCCESS   = image good; the scenario ran correctly — stop here.
# Three identical failures = content must change; the model consistently
#   rejects the current prompt/task shape — update the test scenario, not
#   the retry count.
# Never chase a single flake, and never hide one either: re-run once; if it
#   passes, report the pair as FLAKY (both outcomes, never a plain pass —
#   configs/rules/tests.md); if it fails identically, apply the three-failure
#   rule above. Under ci-local.py (--all) that one re-run is ci-local's own,
#   and ci-local itself reports a pass on it as FLAKY, not green.
# ─────────────────────────────────────────────────────────────────────────────
#
# Two-tier pattern: tests/test-loop.sh runs the full mock suites for free on
# every push; this tier runs EXACTLY ONE cheap live scenario against the real
# claude CLI (trivial goal, haiku supervisor, max-iter 1, ~$0.05) to catch
# mock-vs-real drift: CLI flag changes, `claude -p` output framing, supervisor
# JSON extraction — the failure class previously only detectable mid-paid-
# overnight-run.
#
# Usage:
#   bash tests/test-loop.sh --real        # delegates here
#   bash tests/test-loop-real.sh [-v]
#
# Gating (relic two-tier semantics, exit 0 on skip so keyless CI stays green):
#   - no real `claude` on PATH                          → SKIP, exit 0
#   - no ANTHROPIC_API_KEY and no .credentials.json in the config dir
#     ${CLAUDE_CONFIG_DIR:-~/.claude} → SKIP, exit 0. That is where the claude
#     CLI looks when the variable is unset or a non-empty path; an EMPTY value,
#     which the CLI reads as its working directory, is treated as unset here.
#
# INTERFERENCE — FIXED (was: KNOWN): on machines with Clade hooks deployed, a
# Stop hook of type "prompt" made nested `claude -p` print the hook's own
# evaluation (e.g. {"ok":true}) as the final message instead of the model
# reply, so the supervisor task array never reached loop-runner and this tier
# false-failed locally. Since the pure-judge containment fix, loop-runner's
# supervisor/verify/fix-task calls pass `--setting-sources ""` (see
# PURE_JUDGE_FLAGS in loop-runner.sh) and are immune to user-level hooks.
# Worker legs still load user settings deliberately (commit-discipline hooks)
# — harmless here because worker stdout is never parsed. If the supervisor
# leg fails on a hook-deployed machine now, treat it as REAL CLI/output drift.

set -uo pipefail

VERBOSE="${1:-}"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
NC='\033[0m'

TESTS_RUN=0
TESTS_PASSED=0
TESTS_FAILED=0

pass() { TESTS_PASSED=$((TESTS_PASSED + 1)); echo -e "  ${GREEN}✓${NC} $1"; }
fail() {
  TESTS_FAILED=$((TESTS_FAILED + 1))
  echo -e "  ${RED}✗${NC} $1"
  [[ -n "${2:-}" ]] && echo -e "    ${RED}→ $2${NC}"
}

assert_contains() {
  TESTS_RUN=$((TESTS_RUN + 1))
  if grep -qF "$2" <<<"$1"; then pass "$3"; else fail "$3" "output does not contain '$2'"; fi
}

assert_file_exists() {
  TESTS_RUN=$((TESTS_RUN + 1))
  if [[ -f "$1" ]]; then pass "$2"; else fail "$2" "file not found: $1"; fi
}

assert_file_contains() {
  TESTS_RUN=$((TESTS_RUN + 1))
  if [[ -f "$1" ]] && grep -qF "$2" "$1"; then pass "$3"; else fail "$3" "file '$1' missing or doesn't contain '$2'"; fi
}

echo ""
echo -e "${YELLOW}━━━ REAL-API tier — live claude CLI loop smoke ━━━${NC}"

# ─── Gates ───────────────────────────────────────────────────────────
if ! command -v claude >/dev/null 2>&1; then
  echo "SKIP: claude CLI not on PATH — real-API tier requires Claude Code installed"
  exit 0
fi
_creds_file="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/.credentials.json"
if [[ -z "${ANTHROPIC_API_KEY:-}" && ! -f "$_creds_file" ]]; then
  echo "SKIP: no credentials (ANTHROPIC_API_KEY unset and $_creds_file missing)"
  exit 0
fi

# ─── Setup: throwaway repo + mock committer (claude stays REAL) ──────
SCRIPTS_DIR="$(cd "$(dirname "$0")/../configs/scripts" && pwd)"
# macOS ships no timeout(1); with_timeout falls back to perl there.
# shellcheck source=lib/with-timeout.sh
. "$(dirname "$0")/lib/with-timeout.sh"
TEST_DIR=$(mktemp -d /tmp/test-loop-real-XXXXXX)
ORIG_DIR=$(pwd)
MOCK_BIN="$TEST_DIR/mock-bin"
mkdir -p "$MOCK_BIN"

# The committer is harness plumbing, not the surface under test — mock it so
# the live worker can commit without the deployed ~/.local/bin/committer.
cat > "$MOCK_BIN/committer" <<'MOCKEOF'
#!/usr/bin/env bash
msg="${1:-batch commit}"
shift
# Like the real committer: --no-push may sit anywhere after the message.
args=(); for a in "$@"; do [[ "$a" == "--no-push" ]] || args+=("$a"); done; set -- "${args[@]}"
git restore --staged :/ 2>/dev/null || true
git add "$@" 2>/dev/null
git commit -m "$msg" --allow-empty --no-verify 2>/dev/null
MOCKEOF
chmod +x "$MOCK_BIN/committer"
export PATH="$MOCK_BIN:$PATH"

# shellcheck disable=SC2329  # invoked via trap
cleanup() { cd "$ORIG_DIR" || return; rm -rf "$TEST_DIR"; }
trap cleanup EXIT

REPO_DIR="$TEST_DIR/repo"
mkdir -p "$REPO_DIR"
cd "$REPO_DIR" || exit 1
git init -q
git config user.email "test@example.com"
git config user.name "Test"
echo "init" > README.md
git add README.md
git commit -q -m "init"
export CLADE_GIT_IDENTITY_FILE="$TEST_DIR/git-identity.json"
python3 "$SCRIPTS_DIR/git_identity.py" pin --name Test --email test@example.com >/dev/null
mkdir -p .claude logs/loop

cat > goal.md <<'EOF'
# Goal: hello file

- [ ] Create hello.txt in the repo root containing exactly the line: hello
EOF

# ─── One cheap live scenario ─────────────────────────────────────────
echo "  (live run: supervisor=haiku, max-iter=1, max-workers=1, ~\$0.05)"
output=$(
  with_timeout --kill-after=10s 600s bash "$SCRIPTS_DIR/loop-runner.sh" goal.md \
    --model haiku --max-iter 1 --max-workers 1 \
    --state .claude/loop-state-real --log-dir logs/loop 2>&1
) || true
[[ "$VERBOSE" == "-v" ]] && echo "$output"

# Harness ran end-to-end against the live CLI
assert_contains "$output" "Blueprint Loop" "live run shows Blueprint banner"

# Supervisor round-trip: live `claude -p` text parsed into a JSON task array
# and serialized to ===TASK=== format — the exact surface that drifts when
# CLI flags or output framing change underneath the mocks
assert_file_exists "logs/loop/iter-1-tasks.txt" "supervisor output parsed from live CLI → task file written"
assert_file_contains "logs/loop/iter-1-tasks.txt" "===TASK===" "task file round-trips ===TASK=== format"
assert_file_contains "logs/loop/iter-1-tasks.txt" "model:" "task file carries a model header"

# Loop status parsing: a recognized exit reason was recorded
assert_file_exists "logs/loop/last-progress" "loop wrote last-progress status"
exit_line=$(grep -E '^Exit: ' logs/loop/last-progress 2>/dev/null || true)
TESTS_RUN=$((TESTS_RUN + 1))
if echo "$exit_line" | grep -qE '^Exit: (converged|max_iterations)$'; then
  pass "exit reason recognized ($exit_line)"
else
  fail "exit reason unrecognized" "last-progress says: '${exit_line:-<missing>}'"
fi

# Diagnostic hint (header note): Stop-prompt-hook poisoning of the supervisor
# leg is fixed — loop-runner passes --setting-sources "" on parsed-output calls.
if grep -q "Supervisor returned no tasks" <<<"$output"; then
  echo "  (hint) supervisor replied but no task array was extracted. The old cause"
  echo "         (deployed Stop prompt-hook printing {\"ok\":true} as the -p reply) is"
  echo "         fixed via --setting-sources \"\" on supervisor calls — so this is now"
  echo "         likely REAL CLI/output-framing drift, or the model ignored the JSON"
  echo "         task-array protocol. Inspect logs/loop/loop.log."
fi

# Informational only (LLM-dependent — never fails the tier): worker efficacy
if [[ -f hello.txt ]]; then
  echo "  (info) worker created hello.txt — goal achieved end-to-end"
else
  echo "  (info) hello.txt not created — worker leg incomplete (not asserted)"
fi
# Surface cost if stream-json worker logs captured it
real_cost=$(grep -rhoE '"total_cost_usd":[0-9.]+' logs .claude 2>/dev/null \
  | grep -oE '[0-9.]+' | paste -sd+ - | bc 2>/dev/null || true)
[[ -n "$real_cost" ]] && echo "  (info) reported worker cost: \$${real_cost}"

# ─── Summary ─────────────────────────────────────────────────────────
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
if [[ $TESTS_FAILED -eq 0 ]]; then
  echo -e "  ${GREEN}REAL-API TIER: ALL $TESTS_RUN TESTS PASSED${NC}"
else
  echo -e "  ${RED}REAL-API TIER: $TESTS_FAILED FAILED${NC} / $TESTS_PASSED passed / $TESTS_RUN total"
fi
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
exit $TESTS_FAILED
