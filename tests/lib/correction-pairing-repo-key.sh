#!/usr/bin/env bash
# correction-pairing-repo-key.sh — §3l of tests/test-correction-pairing.sh: one
# repository is one key in history.jsonl and cross-project-rules.jsonl, however
# many checkouts (main, subdirectory, linked worktrees) it is reached from.
#
# Sourced by that suite at §3l, never run on its own: it uses the suite's
# helpers (pass, fail, assert_*, section, correct_in, mutant) and variables, and
# defines rk_scenario and the RK_* fixtures its §8 mutations reuse. It lives
# here only to keep the suite under the 1500-line cap.
# ─── 3l. one repository is one key, however many checkouts ───────────
# history.jsonl filed every record under the raw directory, so one repository
# was many projects (main checkout, a subdirectory, linked worktrees).
# `repeat` needed `project` equality, so the same file reverted in
# three worktrees read as three first offences. Records now carry `repo` (main
# worktree) and `worktree`; repeat compares repo-relative paths within a repo.
section "revert-detector — repo key across worktrees and subdirectories"
RK_MAIN="$TMP_ROOT/rk-main"; RK_WT="$TMP_ROOT/rk-wt"; RK_WT2="$TMP_ROOT/rk-wt2"
mkdir -p "$RK_MAIN/src"; printf 'a\n' > "$RK_MAIN/src/a.py"
git init -q "$RK_MAIN"; git -C "$RK_MAIN" add -A
git -C "$RK_MAIN" -c user.email=t@example.invalid -c user.name=t commit -qm init
git -C "$RK_MAIN" worktree add -q "$RK_WT" 2>/dev/null; git -C "$RK_MAIN" worktree add -q "$RK_WT2" 2>/dev/null
RK_REPO=$(cd "$RK_MAIN" && pwd -P)       # physical: macOS /tmp is /private/tmp
# One session per checkout, as in real use: rd_match_shadow also matches a
# shadow path by suffix, so one session holding both copies would pair them
# by absolute path and hide whether the repo-relative compare works.
RK_SM="33333333-4444-5555-6666-777777777777"; RK_SW="33333333-4444-5555-6666-888888888888"
for _f in "$RK_MAIN/src/a.py" "$RK_MAIN/src/c.py"; do shadow_in "$_f" "$RK_SM" | bash "$SHADOW_HOOK"; done
for _f in "$RK_WT/src/a.py" "$RK_WT/src/b.py"; do shadow_in "$_f" "$RK_SW" | bash "$SHADOW_HOOK"; done
rk_legacy() {   # a record written before `repo` existed: project only
  jq -nc --arg p "$1" --arg f "$1/src/c.py" '{timestamp:"2026-09-01T00:00:00Z", project:$p,
    type:"implicit-revert", reverted_files:[$f], revert_scope:"paths"}'; }
# rk_scenario <revert hook> <tag> → "label=repeat …", on a fresh history that
# starts with one legacy record from the second worktree.
rk_scenario() {
  local h="$TMP_ROOT/rk-home-$2" out="" step d c l sid
  mkdir -p "$h/.claude/corrections"; rk_legacy "$RK_WT2" > "$h/.claude/corrections/history.jsonl"
  for step in "$RK_MAIN|$RK_SM|git checkout -- src/a.py|a-main" "$RK_WT|$RK_SW|git checkout -- src/a.py|a-wt" \
              "$RK_WT|$RK_SW|git checkout -- src/b.py|b-wt" "$RK_WT|$RK_SW|cd $RK_WT/src && git checkout -- a.py|a-sub" \
              "$RK_MAIN|$RK_SM|git checkout -- src/c.py|c-legacy"; do
    IFS='|' read -r d sid c l <<< "$step"
    revert_in "$c" "$sid" | HOME="$h" CLAUDE_PROJECT_DIR="$d" bash "$1"
    out="$out $l=$(tail -n 1 "$h/.claude/corrections/history.jsonl" | jq -r '.repeat')"
  done
  printf '%s' "${out# }"
}
RK_WANT="a-main=false a-wt=true b-wt=false a-sub=true c-legacy=true"
# Read as: a first revert is not a repeat; the same file in another worktree,
# or from a subdirectory of one, is; a file never reverted is not, though other
# files were (the old compare called index() on $now with itself); a legacy
# record from another worktree is mapped to its repo when read.
assert_eq "$(rk_scenario "$REVERT_HOOK" real)" "$RK_WANT" "repeat is keyed on the repository and the repo-relative file"
RK_H="$TMP_ROOT/rk-home-real/.claude/corrections/history.jsonl"
assert_eq "$(head -n 1 "$RK_H")" "$(rk_legacy "$RK_WT2")" "the legacy record on disk is left byte-for-byte"
rk_field() { jq -r --arg l "$1" "select(.prompt | endswith(\$l)) | .$2" "$RK_H" | tail -n 1; }
assert_eq "$(rk_field 'cd '"$RK_WT"'/src && git checkout -- a.py' repo)" "$RK_REPO" "a linked worktree's record names the MAIN worktree as repo"
assert_eq "$(rk_field 'cd '"$RK_WT"'/src && git checkout -- a.py' worktree)" "$RK_WT" "and its checkout root as worktree"
assert_eq "$(rk_field 'cd '"$RK_WT"'/src && git checkout -- a.py' project)" "$RK_WT/src" "while project stays the directory (the fields are additive)"
LAST=$(revert_in "git checkout -- src/a.py" "$RK_SM" | CLAUDE_PROJECT_DIR="$TMP_ROOT/rk-other" bash "$REVERT_HOOK"; tail -n 1 "$HISTORY")
assert_eq "$(jq -r '.repo + "|" + .worktree' <<< "$LAST")" "$TMP_ROOT/rk-other|$TMP_ROOT/rk-other" "outside a repository, repo and worktree are the directory"

# correction-detector writes the same key into both of its logs.
RK_CROSS="$HOME/.claude/corrections/cross-project-rules.jsonl"
correct_in "no, that's wrong, use the RK value instead" "$RK_SW" \
  | CLAUDE_PROJECT_DIR="$RK_WT/src" bash "$CORRECTION_HOOK" >/dev/null
assert_eq "$(jq -r 'select(.type=="explicit") | .repo' "$HISTORY" | tail -n 1)" "$RK_REPO" \
  "an explicit correction from a worktree subdirectory is filed under the repo"
assert_eq "$(tail -n 1 "$RK_CROSS" | jq -r '.repo + "|" + .project')" "$RK_REPO|$RK_WT/src" \
  "and so is its cross-project marker, project unchanged"

