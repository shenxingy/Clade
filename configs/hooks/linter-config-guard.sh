#!/usr/bin/env bash
# linter-config-guard.sh — PreToolUse hook (Edit|Write)
# exists-for: no incident recorded (added 2026-04-08 in 8df8f49, ECC Plankton pattern; inert until 2026-09-12, 5c1ed0c); need: stop an agent silencing a check by editing its linter config · retire-when: only after an ablation shows agents leave linter, formatter and type-checker configs alone without it; it blocks, so a quiet log is no evidence
# Blocks modifications to linter/formatter/type-checker config files.
# ECC Plankton pattern: protect code-quality tooling from being silenced by LLMs.
#
# Claude Code calls this with the tool input JSON on stdin.
# Exit 2 with a message to block the operation.

set -euo pipefail

INPUT=$(cat)
# Read the NESTED field. Claude Code sends {"tool_name":...,"tool_input":{...}},
# which is what every other Edit|Write hook here reads and what the test harness
# models. This read only looked at the TOP level, so FILE_PATH was always empty
# and the guard exited two lines later without matching anything — inert since
# it was written, while two docs advertised it as blocking edits to linter
# config. Third hook in this repository found documented-as-active and dead.
# The top-level form is kept as a fallback so a hand-piped payload still works.
FILE_PATH=$(echo "$INPUT" | python3 -c "import sys,json; d=json.load(sys.stdin); ti=d.get('tool_input') or {}; print(ti.get('file_path','') or d.get('file_path','') or d.get('path',''))" 2>/dev/null || true)

if [[ -z "$FILE_PATH" ]]; then
    exit 0
fi

BASENAME=$(basename "$FILE_PATH")

# Protected patterns (linter / formatter / type-checker configs)
PROTECTED_FILES=(
    ".ruff.toml"
    "ruff.toml"
    ".flake8"
    "mypy.ini"
    ".mypy.ini"
    "pyrightconfig.json"
    "biome.json"
    "biome.jsonc"
    ".eslintrc"
    ".eslintrc.js"
    ".eslintrc.cjs"
    ".eslintrc.json"
    ".eslintrc.yml"
    ".eslintrc.yaml"
    ".pylintrc"
    ".pre-commit-config.yaml"
    "stylua.toml"
    ".stylua.toml"
)

# lcg_deny <reason> — Claude Code's PreToolUse deny. The legacy top-level
# {"decision":"block"} is deprecated for PreToolUse, and the old heredoc spliced
# $FILE_PATH into a JSON string unescaped, so a path with a quote in it produced
# invalid JSON, a non-blocking error, and an unblocked write. jq escapes it.
lcg_deny() {
    jq -n --arg r "$1" \
        '{hookSpecificOutput:{hookEventName:"PreToolUse",permissionDecision:"deny",permissionDecisionReason:$r}}'
    exit 0
}

for protected in "${PROTECTED_FILES[@]}"; do
    if [[ "$BASENAME" == "$protected" ]]; then
        echo "linter-config-guard: blocked write to '$FILE_PATH'" >&2
        lcg_deny "Writing to linter/formatter config files is not allowed. Modifying '$FILE_PATH' could silence code-quality checks and introduce silent regressions. To fix lint errors, fix the code — not the linter config."
    fi
done

# pyproject.toml: block if it contains [tool.ruff], [tool.mypy], [tool.pylint], [tool.flake8]
if [[ "$BASENAME" == "pyproject.toml" ]]; then
    # Same nesting as file_path above — this read had the identical defect.
    NEW_CONTENT=$(echo "$INPUT" | python3 -c "import sys,json; d=json.load(sys.stdin); ti=d.get('tool_input') or {}; print(ti.get('new_string','') or ti.get('content','') or d.get('new_string','') or d.get('content',''))" 2>/dev/null || true)
    # A here-string: `echo "$NEW_CONTENT" | grep -q` under pipefail missed a
    # section near the top of a long file (grep -q exits at the match, echo's
    # next line takes SIGPIPE, the pipeline reads 141) and allowed the write.
    if grep -qE '^\[tool\.(ruff|mypy|pylint|flake8|pyright)\]' <<<"$NEW_CONTENT"; then
        echo "linter-config-guard: blocked linter section write to pyproject.toml" >&2
        lcg_deny "Modifying linter/type-checker sections in 'pyproject.toml' is not allowed. This could disable code-quality enforcement. Fix the underlying code issues instead."
    fi
fi

exit 0
