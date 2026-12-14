#!/usr/bin/env bash
# session-context.sh — Auto-load project context at session start
# exists-for: no incident recorded (added 2026-02-18 in 5e9103b); need: load the handoff, learned rules and project context at session start · retire-when: an ablation of each block it injects shows no effect, or every block has a native loader (CLAUDE.md, auto memory, path-scoped rules)
# Triggered by SessionStart

# Every git call goes through clade_git: never the repository's core.fsmonitor helper (lib/clade-git.sh).
# shellcheck source=SCRIPTDIR/lib/clade-git.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib/clade-git.sh" 2>/dev/null
declare -F clade_git >/dev/null || clade_git() { command git -c core.fsmonitor=false "$@"; }

cd "${CLAUDE_PROJECT_DIR:-$(pwd)}" 2>/dev/null || exit 0

# Cross-platform sha256 (Linux: sha256sum, macOS: shasum -a 256)
if command -v sha256sum &>/dev/null; then
  _SHA256=(sha256sum)
else
  _SHA256=(shasum -a 256)
fi

# Cross-platform timeout. macOS ships no coreutils `timeout` (gtimeout via brew).
# With NEITHER, SKIP the probe rather than run it unbounded: this is a sync
# SessionStart hook, and an unbounded `gh api` on a dead network would block the
# session start. A missing fingerprint field is the cheaper failure.
# (Commit 2a6b32e's message claimed a timeout fallback in this file; its diff
# only ever added the _SHA256 array above.)
_timeout() {
  if command -v timeout >/dev/null 2>&1; then timeout "$@"
  elif command -v gtimeout >/dev/null 2>&1; then gtimeout "$@"
  else return 0; fi
}

# ─── Context budget ──────────────────────────────────────────────────
# Measured 2026-09-02: a real SessionStart injection was 24,057 chars, 82.7% of
# it the correction-rules block — ~6k tokens before the first user message.
# The 20KB skill catalog deleted in 8406ed4 pushed total hook output past the
# harness inline limit (30.8KB observed) and the WHOLE additionalContext was
# silently persisted to a file instead of entering context. Nothing has measured
# this since, and rules.md grows on every /audit run.
# 3,400, down from 4,000 when the decisions-of-record block (below) took 600:
# the two learned-feedback blocks still share the 4,000 the rules had alone.
CTX_RULES_BUDGET="${CLADE_RULES_BUDGET_BYTES:-3400}"
CTX_DECISIONS_BUDGET="${CLADE_DECISIONS_BUDGET_BYTES:-600}"
CTX_FILE_BUDGET="${CLADE_CTX_FILE_BUDGET_BYTES:-3000}"
# docs/NOW.md is pointers only (one line per workstream), so it gets less room
# than a handoff; past this it is cut on the byte with a marker, like a handoff.
CTX_NOW_BUDGET="${CLADE_NOW_BUDGET_BYTES:-2000}"
# The ceiling sits under Claude Code's 10,000-character cap on a hook's
# additionalContext (past it Claude sees a 2,000-character preview; the cap is
# documented at rule-injector.sh CTX_BUDGET). It was 12,000, so a payload of
# 10,000–12,000 was cut with no warning at all. The largest real payload in
# local transcripts was 9,821 characters (2026-10-30, a compacted session).
CTX_TOTAL_CEILING="${CLADE_CTX_CEILING_BYTES:-9500}"

# _capped_read <file> <budget> — echo at most <budget> bytes of <file>, with an
# explicit marker when the file was longer. Every input this hook injects used
# to be an unbounded `cat`.
_capped_read() {
  local f="$1" budget="$2" size
  head -c "$budget" "$f" 2>/dev/null
  size=$(wc -c < "$f" 2>/dev/null | tr -d ' ')
  [[ "${size:-0}" -gt "$budget" ]] \
    && printf '\n… [truncated: %s of %s bytes shown]' "$budget" "$size"
}

# _rules_tail <file> <budget> — echo `__DROPPED__ <n>` followed by the newest
# WHOLE lines of <file> that fit in <budget> bytes. Whole lines, never a byte
# cut: one line is one self-contained rule, and a rule cut mid-sentence is
# worse than an absent one. Pure POSIX awk — no gawk 3-arg match(), no GNU-only
# flags.
#
# `n` counts dropped RULES, not dropped lines. A rules.md opens with a header
# block that says of itself "This header is not a rule and does not count
# toward the limit", and its rules are often blank-line separated; counting
# those inflated the notice (a 40-rule file reported 77 dropped) and made it
# fire at all on a file where only the header fell outside the budget. A rule
# line is `^- [`, the same definition `lib/rule-utils.sh:count_rules` uses.
#
# The count rides on stdout rather than a global because every caller reads this
# through `$(...)`, and a command substitution runs in a SUBSHELL — a global set
# inside it never reaches the caller. Use _rules_count/_rules_body to split.
_rules_tail() {
  local f="$1" budget="$2"
  [[ -f "$f" ]] || { printf '__DROPPED__ 0'; return 0; }
  awk -v b="$budget" '
    { n++; l[n] = $0; s[n] = length($0) + 1 }
    END {
      t = 0; start = n + 1
      for (i = n; i >= 1; i--) { if (t + s[i] > b) break; t += s[i]; start = i }
      d = 0
      for (i = 1; i < start; i++) if (l[i] ~ /^- \[/) d++
      print "__DROPPED__ " d
      for (i = start; i <= n; i++) print l[i]
    }' "$f" 2>/dev/null
}

# _rules_count <_rules_tail output> — echo the dropped-rule count (0 on garbage).
_rules_count() {
  local n
  n=$(printf '%s\n' "$1" | head -1 | awk '{print $2}')
  [[ "$n" =~ ^[0-9]+$ ]] || n=0
  printf '%s' "$n"
}

# _rules_body <_rules_tail output> — echo the kept rules, sentinel stripped.
_rules_body() { printf '%s' "$(printf '%s\n' "$1" | tail -n +2)"; }

# ─── Decisions of record ─────────────────────────────────────────────
# A question the owner has closed ("don't name vendor X", "never suggest key
# rotation", "that rollback was deliberate", "this project is paused") used to
# live in ONE repository's auto memory, so a session in another repository never
# saw it and asked again. Measured 2026-12-07 over the author's memory stores: 14
# such re-raises across 8 repositories, two of them after a prose rule saying
# "closed is closed" had been in the global CLAUDE.md for six weeks.
# The ledger is ~/.claude/decisions-of-record.md, private and outside every
# repository, one decision per line:
#   YYYY-MM-DD | scope | decision | never-mention terms
# scope is `global` or comma-separated path globs (a leading ~ is $HOME); a glob
# matches the session directory or any directory above it. Every other line (a
# header, a comment, a blank) is ignored. correction-detector.sh appends to it.
DECISIONS_FILE="${CLADE_DECISIONS_FILE:-$HOME/.claude/decisions-of-record.md}"

# _blen <text> — its length in BYTES (the budgets are bytes; ${#} counts
# characters in a UTF-8 locale, and a Chinese decision is three bytes a glyph).
_blen() { local LC_ALL=C; printf '%s' "${#1}"; }

# _decision_scope_matches <scope field> <path>... — 0 when the field is
# `global`, or one of its globs names one of the paths or a directory above it.
_decision_scope_matches() {
  local field="$1" g p
  shift
  local -a globs=()
  IFS=',' read -r -a globs <<< "$field"
  for g in ${globs[@]+"${globs[@]}"}; do
    g="${g#"${g%%[![:space:]]*}"}"; g="${g%"${g##*[![:space:]]}"}"
    [[ -n "$g" ]] || continue
    [[ "$g" == global ]] && return 0
    # A literal ~ in the ledger is the point: it stands for $HOME.
    # shellcheck disable=SC2088
    if [[ "$g" == "~" ]]; then g="$HOME"
    elif [[ "$g" == "~/"* ]]; then g="$HOME/${g#"~/"}"
    fi
    [[ "$g" == / ]] || g="${g%/}"
    for p in "$@"; do
      [[ -n "$p" ]] || continue
      # Unquoted on the right: the glob is the pattern.
      # shellcheck disable=SC2053
      [[ "$p" == $g || "$p" == $g/* ]] && return 0
    done
  done
  return 1
}

# _decisions_block <file> <budget> <path>... — the matching decisions as one
# block of at most <budget> bytes, header included. Room is claimed by the lines
# scoped to this directory first, then by the global ones, newest first within
# each: a project's own decision must not lose its place to newer global ones
# (with the four seeded lines, the one scoped decision was the line dropped).
# Whole lines only, and a line too long for what is left is skipped, not cut, so
# one long new entry cannot crowd out every older one. What did not fit is
# counted in a closing note, never dropped silently.
_decisions_block() {
  local f="$1" budget="$2" line d scope decision terms entry i used need total=0
  shift 2
  [[ -f "$f" && -r "$f" ]] || return 0
  local re='^[0-9]{4}-[0-9]{2}-[0-9]{2}[[:space:]]*[|]'
  local -a scoped=() globals=() order=()
  # The last 400 lines bound the work on a sync path; control characters
  # (a pasted escape sequence in an appended prompt) never reach the context.
  while IFS= read -r line || [[ -n "$line" ]]; do
    [[ "$line" =~ $re ]] || continue
    IFS='|' read -r d scope decision terms <<< "$line"
    d="${d//[[:space:]]/}"
    decision="${decision#"${decision%%[![:space:]]*}"}"; decision="${decision%"${decision##*[![:space:]]}"}"
    terms="${terms#"${terms%%[![:space:]]*}"}"; terms="${terms%"${terms##*[![:space:]]}"}"
    [[ -n "$decision" ]] || continue
    _decision_scope_matches "$scope" "$@" || continue
    entry="- ${d}: ${decision}"
    [[ -n "$terms" ]] && entry="${entry} (never mention: ${terms})"
    # No path: true only for a `global` scope.
    if _decision_scope_matches "$scope"; then globals+=("$entry"); else scoped+=("$entry"); fi
    total=$(( total + $(_blen "$entry") + 2 ))
  done < <(tail -n 400 "$f" 2>/dev/null | LC_ALL=C tr -d '\000-\011\013-\037\177')
  for (( i=${#scoped[@]}-1; i>=0; i-- )); do order+=("${scoped[$i]}"); done
  for (( i=${#globals[@]}-1; i>=0; i-- )); do order+=("${globals[$i]}"); done
  [[ ${#order[@]} -gt 0 ]] || return 0
  local header="## Decisions of record — owner-closed: act on them; never re-ask, re-raise or investigate\n"
  local note_room=0
  used=$(_blen "$header")
  # Room for the "N more" note only when not everything can fit.
  [[ $(( used + total )) -gt $budget ]] && note_room=60
  local out="" kept=0 dropped=0
  for entry in "${order[@]}"; do
    need=$(( $(_blen "$entry") + 2 ))
    if [[ $(( used + need + note_room )) -le $budget ]]; then
      out="${out}${entry}\n"
      used=$(( used + need ))
      kept=$(( kept + 1 ))
    else
      dropped=$(( dropped + 1 ))
    fi
  done
  [[ $kept -gt 0 || $dropped -gt 0 ]] || return 0
  printf '%s%s' "$header" "$out"
  [[ $dropped -gt 0 ]] && printf '(%d more not shown: read %s)\n' "$dropped" "${f##*/}"
  return 0
}

# Only run for git repos
if ! clade_git rev-parse --is-inside-work-tree &>/dev/null; then
  exit 0
fi

CONTEXT=""

# ─── Conversation-mode projects ──────────────────────────────────────
# A repository that is a conversation rather than a codebase (a personal
# assistant's persona, say) declares it with .claude/conversation-mode. Its
# sessions keep the git state, handoffs, its own lessons and the language rule,
# and skip the engineering scaffolding: host fingerprint, containers, other
# projects' correction rules, model/verify/skill-routing guidance, kit and
# revert warnings, and automatic promotion of its rules into CLAUDE.md.
# Measured on one such repository before this existed: 103 promoted rules,
# 90,172 characters, loaded into every chat, and its owner found the assistant
# "too rigid, dogmatic" — procedure where a conversation was wanted.
CONVERSATION_MODE=false
[[ -f "${CLAUDE_PROJECT_DIR:-.}/.claude/conversation-mode" ]] && CONVERSATION_MODE=true
# A conversation is private: register the project so sync-push.sh never pushes
# a line that names it. Both spellings of the path, because a log records
# whichever one the session was started with.
if $CONVERSATION_MODE; then
  _pp="${CLADE_PRIVATE_PROJECTS:-$HOME/.claude/private-projects}"
  for _p in "${CLAUDE_PROJECT_DIR:-$PWD}" "$(cd "${CLAUDE_PROJECT_DIR:-.}" 2>/dev/null && pwd -P)"; do
    [[ -n "$_p" ]] || continue
    grep -qxF "$_p" "$_pp" 2>/dev/null || printf '%s\n' "$_p" >> "$_pp" 2>/dev/null || true
  done
fi

# ─── Auto-pull from remote ────────────────────────────────────────────
# Only pull if: tracking branch exists, working tree is clean, and remote has new commits
# Throttle fetch to once per 5 minutes to avoid slow session startup
TRACKING=$(clade_git rev-parse --abbrev-ref --symbolic-full-name @{u} 2>/dev/null)
if [[ -n "$TRACKING" ]]; then
  _FETCH_TS_FILE=".git/.last-session-fetch"
  _NOW=$(date +%s)
  _LAST_FETCH=$(cat "$_FETCH_TS_FILE" 2>/dev/null || echo 0)
  if [[ $(( _NOW - _LAST_FETCH )) -gt 300 ]]; then
    clade_git fetch --quiet 2>/dev/null
    echo "$_NOW" > "$_FETCH_TS_FILE"
  fi
  BEHIND=$(clade_git rev-list HEAD..@{u} --count 2>/dev/null)
  DIRTY=$(clade_git status --short 2>/dev/null)

  if [[ "${BEHIND:-0}" -gt 0 ]]; then
    PULL_OUT=""
    if [[ -z "$DIRTY" ]] && PULL_OUT=$(clade_git pull --ff-only 2>&1); then
      CONTEXT="${CONTEXT}Auto-pulled ${BEHIND} new commit(s) from ${TRACKING}:\n${PULL_OUT}\n\n"
    else
      # Say what a skipped pull means for this session, not only that it was
      # skipped. Measured 2026-11-28 in another repository: a checkout 577
      # commits (four days) behind its upstream printed only "Remote has 577 new
      # commit(s) but working tree is dirty — skipped auto-pull", a chore rather
      # than a warning that every file read there was four days old. The two
      # dirty paths were this kit's own state files. A pull that fails (a
      # diverged branch) used to be announced as "Auto-pulled" too.
      if [[ -n "$DIRTY" ]]; then
        _PULL_WHY="local changes are present ($(printf '%s\n' "$DIRTY" | awk 'NR<=3{printf "%s%s", (NR>1?", ":""), substr($0,4)} END{if (NR>3) printf ", and %d more", NR-3}'))"
      else
        _PULL_WHY="the fast-forward failed ($(printf '%s\n' "$PULL_OUT" | tail -1))"
      fi
      CONTEXT="${CONTEXT}⚠ STALE CHECKOUT: HEAD ($(clade_git log -1 --format=%cs HEAD 2>/dev/null)) is ${BEHIND} commit(s) behind ${TRACKING}. CLAUDE.md, docs and code read here are that old. The auto-pull was skipped: ${_PULL_WHY}. Tell the user before relying on files here, then pull once the tree allows it (git pull --ff-only) or work in a fresh worktree of ${TRACKING}.\n\n"
    fi
  fi
fi

# Recent commits
# APPEND, never assign. This line read `CONTEXT="Recent commits:…"`, which threw
# away the auto-pull notice built just above in every repository with a commit:
# the hook pulled, and the session was never told its tree had moved. Measured
# 2026-11-02: 0 of 155 SessionStart payloads in local transcripts carried it.
GIT_LOG=$(clade_git log --oneline -5 2>/dev/null)
if [[ -n "$GIT_LOG" ]]; then
  CONTEXT="${CONTEXT}Recent commits:\n${GIT_LOG}\n\n"
fi

# ─── Current work (docs/NOW.md) ───────────────────────────────────────
# A repository says what is in flight in one short pointer file: docs/NOW.md,
# or NOW.md at its root (template: configs/templates/NOW.md). It is injected
# ahead of the backlog line so a session can tell current work from roadmap and
# history. Measured 2026-11-28 on two repositories: neither had one place that
# said what was in flight. In one, the compact snapshot handed a session the ten
# oldest open items of a 4,689-line TODO.md, four of them in a layer marked
# dormant; in the other, current state was split over about eight stores.
_REPO_ROOT=$(clade_git rev-parse --show-toplevel 2>/dev/null || pwd)
NOW_FILE=""
for _rel in docs/NOW.md NOW.md; do
  if [[ -f "$_REPO_ROOT/$_rel" ]]; then NOW_FILE="$_rel"; break; fi
done
if [[ -n "$NOW_FILE" ]]; then
  # Age from the last commit that touched it; an uncommitted file has none, so
  # its mtime stands in.
  _NOW_TS=$(clade_git -C "$_REPO_ROOT" log -1 --format=%ct -- "$NOW_FILE" 2>/dev/null)
  if [[ -n "$_NOW_TS" ]]; then
    _NOW_WHEN="last changed $(clade_git -C "$_REPO_ROOT" log -1 --format=%cs -- "$NOW_FILE" 2>/dev/null)"
  else
    _NOW_TS=$(stat -c %Y "$_REPO_ROOT/$NOW_FILE" 2>/dev/null || stat -f %m "$_REPO_ROOT/$NOW_FILE" 2>/dev/null || echo 0)
    _NOW_WHEN="not committed yet"
  fi
  _NOW_DAYS=$(( ($(date +%s) - ${_NOW_TS:-0}) / 86400 ))
  CONTEXT="${CONTEXT}## Current work — ${NOW_FILE} (${_NOW_WHEN})\nWhat is in flight now. Everything else this session reads is reference, roadmap or history. Update its line when a workstream starts, lands or stops.\n$(_capped_read "$_REPO_ROOT/$NOW_FILE" "$CTX_NOW_BUDGET")\n"
  if [[ $_NOW_DAYS -ge ${CLADE_NOW_STALE_DAYS:-14} ]]; then
    CONTEXT="${CONTEXT}(${NOW_FILE} has not changed for ${_NOW_DAYS} days: confirm it with the user before relying on it.)\n"
  fi
  CONTEXT="${CONTEXT}\n"
fi

# Decisions of record — right after current work, ahead of everything the
# 10,000-character preview could cut.
DECISIONS_BLOCK=$(_decisions_block "$DECISIONS_FILE" "$CTX_DECISIONS_BUDGET" "$PWD" "$(pwd -P)")
[[ -n "$DECISIONS_BLOCK" ]] && CONTEXT="${CONTEXT}${DECISIONS_BLOCK}\n"

# Loop state (if active)
# loop-runner.sh writes JSON to .claude/loop-state.json (STATE_FILE at :113).
# This read three KEY=VALUE keys out of an extensionless ".claude/loop-state"
# that no writer has ever produced, so the banner was silently empty on every
# session start. Filename, format and key names were all wrong, and `converged`
# did not exist at all until the writer started publishing it.
if [[ -f ".claude/loop-state.json" ]]; then
  LOOP_LINE=$(python3 - <<'PYEOF' 2>/dev/null
import json, os, sys
try:
    s = json.load(open(".claude/loop-state.json"))
except Exception:
    sys.exit(0)
goal = os.path.basename(s.get("goal_file") or "") or "goal"
it = s.get("iteration", "?")
if s.get("converged"):
    print(f"Loop: \u2713 converged ({goal}, iter {it})")
else:
    reason = s.get("exit_reason")
    if reason:
        print(f"Loop: \u25a0 stopped: {reason} ({goal}, iter {it})")
    else:
        print(f"Loop: \u27f3 running ({goal}, iter {it})")
PYEOF
)
  [[ -n "$LOOP_LINE" ]] && CONTEXT="${CONTEXT}${LOOP_LINE}\n"
fi

# Next TODO item: priority tiers first, then file order. Skipped: items under a
# ##/### heading that names the owner (until the next heading of that level or
# higher), and items whose text matches TODO_OWNER_PHRASES case-insensitively.
# An item is its top-level `- [ ]` line plus the indented and blank lines after
# it, up to where it ends (below), so a phrase wrapped onto line two counts,
# and so does one inside an inline code span: pairing backticks as CommonMark
# does takes more than a regex, and a wrong pair would print an owner item.
# Fenced blocks (``` or ~~~, closed by a run of the same character at least as
# long) are code: a `#` or `- [ ]` inside one is neither a heading nor an item.
# A list item starts at a marker (-, *, +, 1. or 1)) at column 0, or 1-3 columns
# in unless that is at or past the open item's content column, which nests it in
# that item. It ends at the next column-0 line, or at a fence line indented less
# than its content column (its indent, the marker and the whitespace after it, a
# tab reaching the next multiple of 4), as in CommonMark.
# A fence opened inside the item ends with it, so an unclosed sample in one item
# cannot hide the items after it, and that line is then read as usual: a fence
# run there opens a top-level fence. A top-level fence (in no list item) runs to
# its closer or EOF, and there a run indented four columns or more opens or
# closes nothing.
# Each list is written once; the tiers and the title trim both read the markers.
# Dormant layers are skipped too, when the repository declares them in
# docs/layers.json (schema clade.layers/v1; status "dormant" means built and
# tested but not run). A ##/### heading that says "dormant", or names a dormant
# layer or one of its paths, skips its section like an owner heading. An item is
# skipped when it names a dormant path, no path of another layer, and no other
# file in a code span: on this repository's TODO.md an item that cites
# `orchestrator/config.py` as prior art, or a live test kept under
# orchestrator/tests/, names other files too and stays eligible. A path counts
# only as a path: a one-segment one (orchestrator) needs its slash
# (orchestrator/ or orchestrator/x.py), a longer one (configs/hooks) may end
# there, and neither may sit inside a longer path (~/.claude/orchestrator/).
# Without the file, or with one jq cannot read, nothing is skipped. The pick
# could otherwise name unrun code as the next thing to work on (TODO.md,
# 2026-11-28 doc-structure review).
TODO_PRIORITY_MARKERS='🔴 🟠 🟡 🔵'   # highest first, space-separated
TODO_OWNER_PHRASES='needs the owner|owner decision|owner:'   # lowercase ERE
TODO_DORMANT_NAMES='' TODO_DORMANT_PATHS='' TODO_LIVE_PATHS=''
if [[ -f docs/layers.json ]]; then
  # One jq call, three lines: dormant names, dormant paths, every other path.
  # A name or path holding whitespace cannot ride a space-separated list; it is
  # dropped, which only skips less.
  _LAYERS=$(jq -r '
    def words: map(select(type == "string" and test("^[^[:space:]]+$"))) | join(" ");
    [.layers[]? | select(.status == "dormant")] as $d
    | [.layers[]? | select(.status != "dormant")] as $l
    | ([$d[].name] | words), ([$d[].paths[]?] | words), ([$l[].paths[]?] | words)
  ' docs/layers.json 2>/dev/null)
  { read -r TODO_DORMANT_NAMES; read -r TODO_DORMANT_PATHS; read -r TODO_LIVE_PATHS; } <<< "$_LAYERS"
fi
# One awk pass, no sed or xargs after it: it also moves a marked bold title past
# its "**" and trims, which is quote-safe (xargs errors on an unmatched quote).
NEXT_TODO=$(awk -v markers="$TODO_PRIORITY_MARKERS" -v owner_re="$TODO_OWNER_PHRASES" \
  -v dormant_names="$TODO_DORMANT_NAMES" -v dormant_paths="$TODO_DORMANT_PATHS" \
  -v live_paths="$TODO_LIVE_PATHS" '
  # names_path: s names path p as a path. Before it: the line start, a character
  # no path holds, or "./" after one. After it: a slash, or for a path with a
  # slash in it, anything a path segment cannot continue with.
  function names_path(s, p,   off, i, at, before, after) {
    off = 0
    while ((i = index(substr(s, off + 1), p)) > 0) {
      at = off + i
      before = (at > 1) ? substr(s, at - 1, 1) : ""
      if (before == "/" && at > 2 && substr(s, at - 2, 1) == ".") before = (at > 3) ? substr(s, at - 3, 1) : ""
      after = substr(s, at + length(p), 1)
      if (before !~ /[A-Za-z0-9_.\/~-]/ && (after == "/" || (index(p, "/") && after !~ /[A-Za-z0-9_-]/))) return 1
      off = at
    }
    return 0
  }
  function names_any(s, list, n,   k) {
    for (k = 1; k <= n; k++) if (names_path(s, list[k])) return 1
    return 0
  }
  # live_span: s has a code span that looks like a file or path (a slash, or a
  # .ext ending) and is not under a dormant path. Errs toward live: `World.run`
  # counts, and so does a bare test file name kept in a dormant directory.
  function live_span(s,   n, part, k, j, c, under) {
    n = split(s, part, "`")
    for (k = 2; k < n; k += 2) {   # even pieces sit between a pair of backticks
      c = part[k]
      if (c !~ /^[A-Za-z0-9_.~\/-]+$/ || (c !~ /\// && c !~ /\.[A-Za-z0-9]+$/)) continue
      sub(/^\.\//, "", c)
      under = 0
      for (j = 1; j <= ndp; j++) if (c == dpath[j] || index(c, dpath[j] "/") == 1) under = 1
      if (!under) return 1
    }
    return 0
  }
  function dormant_item(s) {
    return names_any(s, dpath, ndp) && !names_any(s, lpath, nlp) && !live_span(s)
  }
  # names_word: lowercase s holds w with no letter, digit, _ or - on either side.
  function names_word(s, w,   off, i, at) {
    off = 0
    while ((i = index(substr(s, off + 1), w)) > 0) {
      at = off + i
      if ((at == 1 || substr(s, at - 1, 1) !~ /[a-z0-9_-]/) && substr(s, at + length(w), 1) !~ /[a-z0-9_-]/) return 1
      off = at
    }
    return 0
  }
  function dormant_heading(h,   k, t) {
    if (!ndn && !ndp) return 0   # no dormant layer declared: the word alone skips nothing
    t = tolower(h)
    if (names_word(t, "dormant")) return 1
    for (k = 1; k <= ndn; k++) if (names_word(t, tolower(dname[k]))) return 1
    return names_any(h, dpath, ndp)
  }
  function flush(   text, t) {
    if (!pending) return
    pending = 0
    text = tolower(item)
    gsub(/[[:space:]]+/, " ", text)
    if (text ~ owner_re) return
    if (ndp && dormant_item(item)) return
    # An explicit queue is ordered by the maintainer. Never fill an empty
    # queue with an unrelated item, even one with a higher priority marker.
    if (in_queue && !queued) queued = first
    if (!fallback) fallback = first
    for (t = 1; t <= ntiers; t++) if (index(first, marker[t])) break
    if (t <= ntiers && !(t in selected)) selected[t] = first
  }
  function width(s,   i, n) {   # columns s spans from column 0; a tab moves to the next multiple of 4
    for (i = 1; i <= length(s); i++) n = (substr(s, i, 1) == "\t") ? n + 4 - n % 4 : n + 1
    return n + 0
  }
  BEGIN {
    ntiers = split(markers, marker, " ")
    ndn = split(dormant_names, dname, " ")
    ndp = split(dormant_paths, dpath, " ")
    nlp = split(live_paths, lpath, " ")
  }
  {
    run = rest = ""   # run: the fence run of a line that can open or close a fence; ind: its indent
    if ($0 ~ /^[[:space:]]*(```|~~~)/) {   # one test per line; the rest only on fence lines
      match($0, /^[[:space:]]*/)
      ind = width(substr($0, 1, RLENGTH))
      rest = substr($0, RLENGTH + 1)
      match(rest, /^(`+|~+)/)
      run = substr(rest, 1, RLENGTH)
      rest = substr(rest, RLENGTH + 1)
      # ```json``` at a line start is inline code: a backtick fence has none after its run.
      if (run ~ /^`/ && index(rest, "`")) run = ""
    }
    # The open list item ends here: a column-0 line, or a fence line left of its content.
    ends = ($0 ~ /^[^[:space:]]/) || (in_list && run != "" && ind < offset)
    if ((ends || !in_list) && ind >= 4) run = ""   # 4+ columns in no list item: indented code
    if (fence != "") {
      if (!(ends && in_list)) {
        if (substr(run, 1, 1) == substr(fence, 1, 1) && length(run) >= length(fence) &&
            rest !~ /[^[:space:]]/) fence = ""
        next
      }
      fence = ""   # this line ends the list item, so the fence inside it ends too
    }
    if (ends) {   # a list item starts on this line, or none is open
      in_list = match($0, /^([-*+]|[0-9]+[.)])[[:space:]]+/)
      if (in_list) offset = width(substr($0, 1, RLENGTH))   # the column its text starts at
    } else if (match($0, /^ ( |  )?([-*+]|[0-9]+[.)])[[:space:]]+/)) {   # a marker 1-3 columns in
      col = width(substr($0, 1, RLENGTH)); match($0, /[^ ]/)
      if (!in_list || RSTART - 1 < offset) { in_list = 1; offset = col }   # else nested in the open item
    }
    if (pending) {
      if (ends) flush()
      else { if (run != "") fence = run; else item = item " " $0; next }
    }
    if (run != "") { fence = run; next }
    if ($0 ~ /^#+[[:space:]]/) {
      heading = $0
      sub(/[[:space:]].*$/, "", heading)
      level = length(heading)
      if (level <= 2) in_queue = ($0 ~ /^## Execution queue[[:space:]]*$/)
      if (in_queue) has_queue = 1
      if (skip_level && level <= skip_level) skip_level = 0
      if ((level == 2 || level == 3) && (tolower($0) ~ /owner/ || dormant_heading($0))) skip_level = level
    }
    if ($0 ~ /^- \[ \]/ && !skip_level) { pending = 1; first = item = $0 }
  }
  END {
    flush()
    out = fallback
    for (t = 1; t <= ntiers; t++) if (t in selected) { out = selected[t]; break }
    if (has_queue) out = queued
    for (t = 1; t <= ntiers; t++) {
      head = "- [ ] " marker[t] " **"
      if (index(out, head) == 1) { out = marker[t] " " substr(out, length(head) + 1); break }
    }
    if ((p = index(out, "- [ ] **"))) out = substr(out, 1, p - 1) substr(out, p + 8)
    if ((p = index(out, "**"))) out = substr(out, 1, p - 1)
    sub(/^[[:space:]]+/, "", out)
    sub(/[[:space:]]+$/, "", out)
    if (out != "") print out
  }
' TODO.md 2>/dev/null)
# Labelled as backlog in the line itself: a bare "Next TODO:" read as the next
# thing to do, while the compact snapshot called the same items "backlog, not
# the current task". The two hooks now say the same thing.
if [[ -n "$NEXT_TODO" ]]; then
  CONTEXT="${CONTEXT}\nNext TODO (backlog, not the current task): ${NEXT_TODO}\n"
fi

# Uncommitted changes
GIT_STATUS=$(clade_git status --short 2>/dev/null | head -15)
if [[ -n "$GIT_STATUS" ]]; then
  CONTEXT="${CONTEXT}Uncommitted changes:\n${GIT_STATUS}\n\n"
fi

# Current branch
BRANCH=$(clade_git rev-parse --abbrev-ref HEAD 2>/dev/null)
if [[ -n "$BRANCH" ]]; then
  CONTEXT="${CONTEXT}Branch: ${BRANCH}\n"
fi

# Radar edits awaiting review. The weekly radar cron commits its code edits to
# a local radar/<date> branch of the kit repository instead of whatever
# checkout is open (radar-cron.sh), and never pushes them. Nothing else
# surfaces those branches, so list them when a session opens that repository
# or one of its worktrees. The optional upkeep TSV adds merge/rebase debt;
# without it the original branch-and-subject lines are unchanged.
_KIT_SRC=$(cat "$HOME/.claude/.kit-source-dir" 2>/dev/null || true)
if [[ -n "$_KIT_SRC" ]]; then
  _HERE_GIT=$(cd "$(clade_git rev-parse --git-common-dir 2>/dev/null || echo /nonexistent)" 2>/dev/null && pwd -P)
  _KIT_GIT=$(cd "$_KIT_SRC" 2>/dev/null && cd "$(clade_git rev-parse --git-common-dir 2>/dev/null || echo /nonexistent)" 2>/dev/null && pwd -P)
  if [[ -n "$_HERE_GIT" && "$_HERE_GIT" == "$_KIT_GIT" ]]; then
    _RADAR_STATE="${CLADE_RADAR_BRANCH_STATE:-$HOME/.claude/research/radar-branch-state.tsv}"
    _RADAR_DELETE_WEEKS="${CLADE_RADAR_DELETE_AFTER_WEEKS:-4}"
    case "$_RADAR_DELETE_WEEKS" in ''|*[!0-9]*) _RADAR_DELETE_WEEKS=4 ;; esac
    RADAR_BRANCHES=""
    while IFS=$'\t' read -r _RADAR_BRANCH _RADAR_SUBJECT; do
      [[ -n "$_RADAR_BRANCH" ]] || continue
      _RADAR_LINE="  $_RADAR_BRANCH — $_RADAR_SUBJECT"
      if [[ -f "$_RADAR_STATE" ]]; then
        _RADAR_ROW=$(awk -F '\t' -v b="$_RADAR_BRANCH" '$1 == b { print; exit }' "$_RADAR_STATE" 2>/dev/null)
        IFS=$'\t' read -r _RS_BRANCH _RS_STATUS _RS_DATE _RS_DETAILS _RS_CANDIDATE _RS_TIP _RS_SINCE <<< "$_RADAR_ROW"
        case "$_RS_STATUS" in
          conflict)
            _RADAR_LINE+=" — conflicts with main in $_RS_DETAILS since $_RS_DATE"
            [[ "$_RS_CANDIDATE" == 1 ]] && _RADAR_LINE+=" (deletion candidate: branch older than $_RADAR_DELETE_WEEKS weeks; review before manual deletion)"
            ;;
          rebased) _RADAR_LINE+=" — rebased onto main $_RS_DATE" ;;
          upstream) _RADAR_LINE+=" — has upstream $_RS_DETAILS; left untouched $_RS_DATE" ;;
          unknown) _RADAR_LINE+=" — radar merge/upkeep status unknown (checked $_RS_DATE)" ;;
        esac
      fi
      [[ -z "$RADAR_BRANCHES" ]] || RADAR_BRANCHES+=$'\n'
      RADAR_BRANCHES+="$_RADAR_LINE"
    done < <(clade_git for-each-ref --format='%(refname:short)%09%(subject)' 'refs/heads/radar/' 2>/dev/null | head -5)
    if [[ -n "$RADAR_BRANCHES" ]]; then
      CONTEXT="${CONTEXT}Radar edits awaiting review (unattended, never pushed; read with git log -p origin/main..<branch>, then land via PR or delete):\n${RADAR_BRANCHES}\n"
    fi
  fi
fi

# SSH server / host info
if [[ -n "$SSH_CONNECTION" ]]; then
  CLIENT_IP="${SSH_CONNECTION%% *}"
  if [[ -n "$CLIENT_IP" ]]; then
    CONTEXT="${CONTEXT}\nHost: ${HOSTNAME} (SSH from ${CLIENT_IP})\n"
  else
    CONTEXT="${CONTEXT}\nHost: ${HOSTNAME} (SSH)\n"
  fi
elif [[ -n "$HOSTNAME" ]]; then
  CONTEXT="${CONTEXT}\nHost: ${HOSTNAME} (local)\n"
fi

# ─── Environment Fingerprint ──────────────────────────────────────────
# Structured per-host facts that prevent wrong-context assumptions
# (e.g. "is Aries this machine?", "what's already running locally?").
# Cached for 1h since most checks are stable per session-day.
if ! $CONVERSATION_MODE; then
FP_CACHE_FILE="$HOME/.claude/.env-fingerprint"
FP_TTL=3600
_NOW=$(date +%s)
FP_MTIME=$(stat -c %Y "$FP_CACHE_FILE" 2>/dev/null || stat -f %m "$FP_CACHE_FILE" 2>/dev/null || echo 0)
if [[ $(( _NOW - FP_MTIME )) -gt $FP_TTL || ! -s "$FP_CACHE_FILE" ]]; then
  {
    # Tailscale IP (so the agent can match user-mentioned LAN IPs to this box)
    if command -v tailscale &>/dev/null; then
      TS_IP=$(_timeout 2 tailscale ip -4 2>/dev/null | head -1)
      [[ -n "$TS_IP" ]] && echo "Tailscale IP: $TS_IP"
    fi
    # Sibling projects on this host (so "the faker-100 brand" registers as local)
    if [[ -d "$HOME/projects" ]]; then
      SIBS=$(ls -d "$HOME/projects/"*/ 2>/dev/null | xargs -n1 basename 2>/dev/null | tr '\n' ' ' | sed 's/ $//')
      [[ -n "$SIBS" ]] && echo "Sibling projects on this host: $SIBS"
    fi
    # Listening dev ports (so "localhost:3000" claims can be verified)
    if command -v ss &>/dev/null; then
      LISTENING=$(ss -tln 2>/dev/null | awk 'NR>1 {print $4}' | grep -oE ':[0-9]+$' | tr -d ':' | sort -un | grep -E '^(3000|3001|4000|5000|5173|5432|6379|8000|8080|8888|9000)$' | tr '\n' ' ' | sed 's/ $//')
      [[ -n "$LISTENING" ]] && echo "Listening dev ports: $LISTENING"
    fi
    # Auth identities (so the agent doesn't guess which account is active)
    if command -v gh &>/dev/null; then
      GH_USER=$(_timeout 2 gh api user --jq .login 2>/dev/null)
      [[ -n "$GH_USER" ]] && echo "gh auth: $GH_USER"
    fi
    if command -v gcloud &>/dev/null; then
      GCLOUD_ACCT=$(_timeout 2 gcloud config get-value account 2>/dev/null | grep -v '^(unset)$')
      [[ -n "$GCLOUD_ACCT" ]] && echo "gcloud: $GCLOUD_ACCT"
    fi
  } > "$FP_CACHE_FILE" 2>/dev/null
fi
if [[ -s "$FP_CACHE_FILE" ]]; then
  FP_CONTENT=$(_capped_read "$FP_CACHE_FILE" 1500)
  CONTEXT="${CONTEXT}\n## Environment Fingerprint (this host)\n${FP_CONTENT}\nIf the user names a machine, cross-reference Host:/Tailscale IP/sibling projects above before assuming it's remote.\n"
fi
fi  # conversation mode skips the host fingerprint

# Project Profile (project-specific topology and verification commands)
PROJECT_PROFILE="${CLAUDE_PROJECT_DIR:-$(pwd)}/.claude/PROJECT_PROFILE.md"
if [[ -f "$PROJECT_PROFILE" ]]; then
  PROFILE_CONTENT=$(_capped_read "$PROJECT_PROFILE" "$CTX_FILE_BUDGET")
  CONTEXT="${CONTEXT}\n## Project Profile\n${PROFILE_CONTENT}\n"
fi

# Running docker containers — filtered to current project only
if command -v docker &>/dev/null && ! $CONVERSATION_MODE; then
  # Determine project slug: try docker compose name, fall back to dirname
  _PROJECT_SLUG=""
  if [[ -f "docker-compose.yml" || -f "docker-compose.yaml" || -f "compose.yml" || -f "compose.yaml" ]]; then
    _COMPOSE_NAME=$(docker compose config --format json 2>/dev/null | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('name',''))" 2>/dev/null)
    if [[ -n "$_COMPOSE_NAME" ]]; then
      _PROJECT_SLUG="$_COMPOSE_NAME"
    fi
  fi
  # Fall back to normalized dirname (underscores → hyphens, lowercase)
  if [[ -z "$_PROJECT_SLUG" ]]; then
    _PROJECT_SLUG=$(basename "$PWD" | tr '[:upper:]' '[:lower:]' | tr '_' '-')
  fi

  # Filter containers by project slug (name contains slug)
  DOCKER=$(docker ps --format '{{.Names}}: {{.Status}}' 2>/dev/null \
    | grep -i "$_PROJECT_SLUG" | head -8)
  if [[ -n "$DOCKER" ]]; then
    CONTEXT="${CONTEXT}\nRunning containers (${_PROJECT_SLUG}):\n${DOCKER}"
  fi
fi

# Auto-load latest handoff file (< 24h old)
HANDOFF_DIR="${CLAUDE_PROJECT_DIR:-$(pwd)}/.claude"
if [[ -d "$HANDOFF_DIR" ]]; then
  LATEST_HANDOFF=$(ls -t "$HANDOFF_DIR"/handoff-*.md 2>/dev/null | head -1)
  if [[ -n "$LATEST_HANDOFF" && -f "$LATEST_HANDOFF" ]]; then
    FILE_MTIME=$(stat -c %Y "$LATEST_HANDOFF" 2>/dev/null || stat -f %m "$LATEST_HANDOFF" 2>/dev/null || echo 0)
    NOW=$(date +%s)
    AGE_HOURS=$(( (NOW - FILE_MTIME) / 3600 ))
    if [[ $AGE_HOURS -lt 24 ]]; then
      HANDOFF_CONTENT=$(_capped_read "$LATEST_HANDOFF" "$CTX_FILE_BUDGET")
      # A handoff is one session's state when it stopped, not the current
      # state, and the request that opens this session may be about something
      # else. It used to end "IMPORTANT: Before doing anything else, run
      # /pickup ... Do NOT start new work until pickup completes". Measured
      # 2026-11-28: a session opened for an unrelated question was handed an
      # 11-hour-old handoff that called a PR open, written 97 minutes after that
      # PR had merged, and was told to resume that work first. So the header
      # says how much has landed since, and the closing line makes /pickup
      # conditional and asks for every PR and branch it names to be checked
      # before its "Now" is used.
      _HANDOFF_REF="${TRACKING:-HEAD}"
      _HANDOFF_SINCE=$(clade_git rev-list --count --since="@${FILE_MTIME}" "$_HANDOFF_REF" 2>/dev/null || echo "?")
      CONTEXT="${CONTEXT}\n## Handoff from a previous session (written ${AGE_HOURS}h ago; ${_HANDOFF_SINCE} commit(s) on ${_HANDOFF_REF} since) — a snapshot, not the current state\n${HANDOFF_CONTENT}\nIf the user's request continues this work, run \`/pickup\` first; if it does not, leave the handoff alone. Either way, check every PR and branch it names (\`gh pr view <n>\`) before acting on its \"Now\": they may have merged or moved since.\n"
    fi
  fi
fi

# Auto-load compact-state (saved before context compaction, < 2h old)
COMPACT_STATE="${HANDOFF_DIR}/compact-state.md"
if [[ -f "$COMPACT_STATE" ]]; then
  CS_MTIME=$(stat -c %Y "$COMPACT_STATE" 2>/dev/null || stat -f %m "$COMPACT_STATE" 2>/dev/null || echo 0)
  CS_AGE_HOURS=$(( ($(date +%s) - CS_MTIME) / 3600 ))
  if [[ $CS_AGE_HOURS -lt 2 ]]; then
    COMPACT_CONTENT=$(_capped_read "$COMPACT_STATE" "$CTX_FILE_BUDGET")
    # No recorded task → orientation, not "resume from here": a NEW session
    # within 2h of another session's compaction would otherwise be told to
    # resume a TODO backlog. Same test as post-compact-reinject.sh.
    if grep -qF -e '(none recorded' -e '(no current-task.md found)' <<< "$COMPACT_CONTENT"; then
      CONTEXT="${CONTEXT}\n## Compact snapshot (${CS_AGE_HOURS}h ago — repository orientation; it records no task, and its TODO items are backlog, not instructions)\n${COMPACT_CONTENT}\n"
    else
      CONTEXT="${CONTEXT}\n## Compact State (context was compacted ${CS_AGE_HOURS}h ago — resume from here)\n${COMPACT_CONTENT}\n"
    fi
  fi
fi

# ─── Self-Improvement Pipeline ────────────────────────────────────────

HOOKS_DIR="$(cd "$(dirname "$0")" && pwd)"

# Load correction rules (global + project-local)
GLOBAL_RULES="$HOME/.claude/corrections/rules.md"
PROJECT_RULES="${CLAUDE_PROJECT_DIR:-.}/.claude/corrections/rules.md"
# BYTE-BUDGETED, not `tail -25`. Project rules get first claim on half the
# budget (they are the most specific); global rules take what remains. The
# dropped-line notice is what makes the tax visible instead of silent, and it
# points at the tool that fixes the cause — /audit archives rules 60+ days old.
COMBINED_RULES=""
RULES_DROPPED_TOTAL=0
PERSONAL_RULES=""
if ! $CONVERSATION_MODE && source "$HOOKS_DIR/lib/private-rules.sh" 2>/dev/null; then
  PERSONAL_RULES=$(clade_project_rules "${CLAUDE_PROJECT_DIR:-.}" 2>/dev/null) || PERSONAL_RULES=""
fi
# Load old checkout rules read-only during the transition. Keep the original
# half-budget shared by both sources, preferring the personal store.
_PROJECT_BUDGET=$(( CTX_RULES_BUDGET / 2 ))
for _rf in "$PERSONAL_RULES" "$PROJECT_RULES"; do
  [[ -f "$_rf" && "$_rf" != "$GLOBAL_RULES" && "$_PROJECT_BUDGET" -gt 0 ]] || continue
  _RAW=$(_rules_tail "$_rf" "$_PROJECT_BUDGET")
  RULES_DROPPED_TOTAL=$(( RULES_DROPPED_TOTAL + $(_rules_count "$_RAW") ))
  _P=$(_rules_body "$_RAW")
  [[ -n "$_P" ]] && COMBINED_RULES="${COMBINED_RULES}${_P}\n"
  _PROJECT_BUDGET=$(( CTX_RULES_BUDGET / 2 - ${#COMBINED_RULES} ))
done
if [[ -f "$GLOBAL_RULES" ]] && ! $CONVERSATION_MODE; then
  _REMAIN=$(( CTX_RULES_BUDGET - ${#COMBINED_RULES} ))
  [[ $_REMAIN -lt 500 ]] && _REMAIN=500
  _RAW=$(_rules_tail "$GLOBAL_RULES" "$_REMAIN")
  RULES_DROPPED_TOTAL=$(( RULES_DROPPED_TOTAL + $(_rules_count "$_RAW") ))
  COMBINED_RULES="${COMBINED_RULES}$(_rules_body "$_RAW")"
fi
if [[ -n "$COMBINED_RULES" ]]; then
  CONTEXT="${CONTEXT}\nCorrection rules (learned from past feedback):\n${COMBINED_RULES}"
  if [[ $RULES_DROPPED_TOTAL -gt 0 ]]; then
    CONTEXT="${CONTEXT}\n(${RULES_DROPPED_TOTAL} older rules not shown — run /audit to promote or archive them.)"
  fi
  CONTEXT="${CONTEXT}\n"
fi

# Learning → Rule promotion (convert high-confidence learnings to rules)
if [[ -f "$HOOKS_DIR/learning-to-rule.sh" ]] && ! $CONVERSATION_MODE; then
  source "$HOOKS_DIR/learning-to-rule.sh" 2>/dev/null
  run_learning_promotion "${CLAUDE_PROJECT_DIR:-$(pwd)}" 2>/dev/null
  if [[ -n "${LEARNING_SUMMARY:-}" ]]; then
    CONTEXT="${CONTEXT}\n${LEARNING_SUMMARY}\n"
  fi
fi

# Auto-audit (promote mature rules, archive stale ones, cross-project aggregation)
# Global and project-local audits check their own .last-audit independently
if [[ -f "$HOOKS_DIR/auto-audit.sh" ]]; then
  source "$HOOKS_DIR/auto-audit.sh" 2>/dev/null

  # Global auto-audit (checks its own .last-audit internally)
  run_auto_audit "global" 2>/dev/null
  if [[ -n "${AUDIT_SUMMARY:-}" ]] && ! $CONVERSATION_MODE; then
    CONTEXT="${CONTEXT}\n${AUDIT_SUMMARY}\n"
  fi

  # Project-local auto-audit (independent timing from global)
  AUDIT_SUMMARY=""
  if [[ -f "$PERSONAL_RULES" ]] && ! $CONVERSATION_MODE; then
    run_auto_audit "${CLAUDE_PROJECT_DIR:-$(pwd)}" 2>/dev/null
    if [[ -n "${AUDIT_SUMMARY:-}" ]]; then
      CONTEXT="${CONTEXT}\n${AUDIT_SUMMARY}\n"
    fi
  fi
else
  # Fallback: show nudge if auto-audit.sh not available
  LAST_AUDIT_FILE="$HOME/.claude/corrections/.last-audit"
  if [[ -f "$LAST_AUDIT_FILE" ]]; then
    AUDIT_MTIME=$(stat -c %Y "$LAST_AUDIT_FILE" 2>/dev/null || stat -f %m "$LAST_AUDIT_FILE" 2>/dev/null || echo 0)
    AUDIT_AGE_DAYS=$(( ($(date +%s) - AUDIT_MTIME) / 86400 ))
  else
    AUDIT_AGE_DAYS=999
  fi
  if [[ $AUDIT_AGE_DAYS -ge 7 ]] && ! $CONVERSATION_MODE; then
    CONTEXT="${CONTEXT}\nAudit reminder: rules haven't been audited in ${AUDIT_AGE_DAYS}+ days. Run /audit.\n"
  fi
fi

# Contradiction detection
if [[ -f "$HOOKS_DIR/lib/contradiction-detect.sh" ]] && ! $CONVERSATION_MODE; then
  source "$HOOKS_DIR/lib/contradiction-detect.sh" 2>/dev/null
  for rf in "$GLOBAL_RULES" "$PROJECT_RULES"; do
    [[ -f "$rf" ]] || continue
    detect_contradictions "$rf" 2>/dev/null
    if [[ ${#CONTRADICTIONS[@]} -gt 0 ]]; then
      CONTEXT="${CONTEXT}\n⚠ Contradicting rules detected:"
      for c in "${CONTRADICTIONS[@]}"; do
        CONTEXT="${CONTEXT}\n  - ${c}"
      done
      CONTEXT="${CONTEXT}\nRun /audit to resolve.\n"
    fi
  done
fi

# Language constraint
CONTEXT="${CONTEXT}\nIMPORTANT: Always respond in the same language the user writes in. If the user writes Chinese, respond in Chinese. If English, respond in English. NEVER respond in Korean under any circumstances.\n"

# Model selection guidance
# Named generations, not benchmark scores: the previous text quoted SWE-bench
# figures for Sonnet 4.6 / Opus 4.6 and was still injected into every session
# after the aliases moved to Opus 5 / Sonnet 5. The cost ratio below IS
# checkable — $3/$15 vs $5/$25 per MTok, i.e. 60% — so it stays; the scores
# do not, because no verified figure for the current generation was to hand.
# Both guidance lines were shortened on 2026-12-08 (382 → 220 and 213 → 172
# characters): this repository's own payload measured 9,683 characters that day,
# over the ceiling before the decisions block was added. Same instructions.
$CONVERSATION_MODE || CONTEXT="${CONTEXT}\nModel guide: Sonnet is the default for coding and costs 60% of Opus per token. For 10+ file refactors, deep architecture or >64K-token outputs, suggest /model to switch to Opus; use Haiku for mechanical sub-agent checks.\n"

# Close the loop principle
$CONVERSATION_MODE || CONTEXT="${CONTEXT}\nClose the loop: before claiming success, run the relevant verify command (compile/test/lint) and show its output; when fixing X, check whether related code is affected too.\n"

# Stale kit detection
KIT_SOURCE_FILE="$HOME/.claude/.kit-source-dir"
KIT_CHECKSUM_FILE="$HOME/.claude/.kit-checksum"
if [[ -f "$KIT_SOURCE_FILE" && -f "$KIT_CHECKSUM_FILE" ]] && ! $CONVERSATION_MODE; then
  _KIT_DIR=$(cat "$KIT_SOURCE_FILE")
  if [[ -d "$_KIT_DIR/configs" ]]; then
    source "$HOOKS_DIR/lib/kit-checksum.sh" 2>/dev/null
    _CURRENT=$(kit_checksum "$_KIT_DIR/configs" 2>/dev/null)
    _INSTALLED=$(cat "$KIT_CHECKSUM_FILE")
    if [[ "$_CURRENT" != "$_INSTALLED" ]]; then
      CONTEXT="${CONTEXT}\n⚠ STALE KIT: configs/ changed since last install.sh — run: cd $_KIT_DIR && ./install.sh\n"
    fi
  fi
fi

# Revert rate check
REVERT_COUNT=$(clade_git log --oneline --since="7 days ago" --grep="^Revert" 2>/dev/null | wc -l | tr -d ' ')
TOTAL_COUNT=$(clade_git log --oneline --since="7 days ago" 2>/dev/null | wc -l | tr -d ' ')
if [[ "${TOTAL_COUNT:-0}" -gt 10 && "${REVERT_COUNT:-0}" -gt 0 ]] && ! $CONVERSATION_MODE; then
  REVERT_RATE=$(( REVERT_COUNT * 100 / TOTAL_COUNT ))
  if [[ "$REVERT_RATE" -gt 10 ]]; then
    CONTEXT="${CONTEXT}\n⚠ High revert rate this week: ${REVERT_COUNT}/${TOTAL_COUNT} commits (${REVERT_RATE}%)\n"
  fi
fi

# ─── Context-Aware Skill Routing ──────────────────────────────────────
# Detect project context and suggest the most relevant skills upfront
SKILL_ROUTE=""
if ! $CONVERSATION_MODE; then

# Blog/content project
if [[ -d "blog" || -d "posts" || -d "articles" ]]; then
  SKILL_ROUTE="${SKILL_ROUTE}Blog project: /blog-seo-check + /blog geo after writing, /review includes SEO+GEO audit\n"
fi

# Web project with publish URL (only if web framework detected)
if grep -qiE '## (Publish|Live|Site) URL' CLAUDE.md 2>/dev/null \
   && { [[ -f "package.json" ]] || [[ -f "vercel.json" ]] || [[ -f "netlify.toml" ]] || compgen -G "*.html" >/dev/null 2>&1; }; then
  SKILL_ROUTE="${SKILL_ROUTE}Published web site: /review includes full SEO + GEO audit\n"
fi

# Design system present (token sheet, skill-repo, or full spec)
if [[ -f ".design-system.md" || -f "design-system/SKILL.md" || -f "DESIGN.md" ]]; then
  SKILL_ROUTE="${SKILL_ROUTE}Design system detected: /frontend-design enforces its hard rules + review checklist for any UI work\n"
fi

# Auth/security code detected
if grep -rqlE '(jwt|oauth|bcrypt|argon2|@login_required|@requires_auth|passport\.)' . --include='*.py' --include='*.ts' --include='*.js' --include='*.go' --include='*.rs' --include='*.rb' 2>/dev/null | head -1 &>/dev/null; then
  SKILL_ROUTE="${SKILL_ROUTE}Auth code detected: /cso for security audit after auth changes\n"
fi

# Infrastructure / CI
if [[ -f "Dockerfile" || -f "docker-compose.yml" || -f "docker-compose.yaml" || -d ".github/workflows" || -f ".gitlab-ci.yml" ]]; then
  SKILL_ROUTE="${SKILL_ROUTE}CI/Docker: /verify after infra changes\n"
fi

# Mobile — iOS
if compgen -G "*.xcodeproj" >/dev/null 2>&1 || [[ -f "Podfile" ]]; then
  SKILL_ROUTE="${SKILL_ROUTE}Apple UI project: /frontend-design runs the platform-aware interface pipeline; run xcodebuild tests after Swift changes\n"
fi

# Mobile — Android
if [[ -f "build.gradle" || -f "build.gradle.kts" || -f "settings.gradle" || -f "settings.gradle.kts" ]]; then
  SKILL_ROUTE="${SKILL_ROUTE}Android UI project: /frontend-design runs the platform-aware interface pipeline; run ./gradlew test after Kotlin/Java changes\n"
fi

# Cross-platform and Windows desktop interface shells
if [[ -d "src-tauri" ]] || grep -qE '"(electron|@tauri-apps/api|react-native)"' package.json 2>/dev/null \
   || { [[ -f "pubspec.yaml" ]] && grep -qE '^[[:space:]]*flutter:' pubspec.yaml 2>/dev/null; }; then
  SKILL_ROUTE="${SKILL_ROUTE}Cross-platform UI project: /frontend-design selects the real target adapters and preview lane\n"
fi
if compgen -G "*.sln" >/dev/null 2>&1 || compgen -G "*.csproj" >/dev/null 2>&1 \
   || compgen -G "*.xaml" >/dev/null 2>&1; then
  SKILL_ROUTE="${SKILL_ROUTE}Windows UI project: /frontend-design runs the Fluent/native interface pipeline\n"
fi

# ML/AI
if grep -rqlE '(import torch|import tensorflow|from transformers|import sklearn|import jax)' . --include='*.py' 2>/dev/null | head -1 &>/dev/null; then
  SKILL_ROUTE="${SKILL_ROUTE}ML/AI project: /verify after model changes, check GPU with nvidia-smi\n"
fi

# LaTeX / academic
if compgen -G "*.tex" >/dev/null 2>&1; then
  SKILL_ROUTE="${SKILL_ROUTE}LaTeX project: latexmk to rebuild, chktex for lint\n"
fi

# Generic: any project with tests
if [[ -f "pyproject.toml" || -f "requirements.txt" || -f "package.json" || -f "Cargo.toml" || -f "go.mod" || -f "Gemfile" ]]; then
  SKILL_ROUTE="${SKILL_ROUTE}Use /verify after code changes, /review for comprehensive testing\n"
fi

fi  # conversation mode skips skill routing
if [[ -n "$SKILL_ROUTE" ]]; then
  CONTEXT="${CONTEXT}\nRecommended workflow:\n${SKILL_ROUTE}"
fi

# ─── Skills Directory ───────────────────────────────────────────
# (removed 2026-07-10) The <available_skills> XML injection duplicated Claude
# Code's native skill discovery, which already surfaces name + description +
# when_to_use for every ~/.claude/skills/*/SKILL.md in the system prompt.
# Worse, the ~20KB block pushed total hook output past the harness inline
# limit (30.8KB observed), so the whole additionalContext was persisted to a
# file instead of entering context — the injection was dead weight that also
# knocked out the useful sections above. Routing hints stay; catalog goes.

# Warn, never truncate: the guidance blocks are appended LAST, so cutting the
# assembled payload would silently drop exactly the sections this budget exists
# to protect. A visible line beats a silent overflow — and it goes FIRST, because
# past 10,000 characters Claude Code shows only a 2,000-character preview, and a
# notice at the end was the first thing that preview dropped.
if [[ ${#CONTEXT} -gt $CTX_TOTAL_CEILING ]]; then
  CONTEXT="(session-context: ${#CONTEXT} chars injected, over the ${CTX_TOTAL_CEILING} budget — a section has grown; past 10,000 Claude Code shows only a preview of this text; see CLAUDE.md.)\n${CONTEXT}"
fi

# Every section above is joined with "\n" inside double quotes, which bash keeps
# as the two characters backslash and n. `jq --arg` then delivered them as text:
# the model read "Recent commits:\nabc123 …\n\nBranch: main" on one line, and no
# "## " header started a line. Measured 2026-11-02 in local transcripts: 131 of
# 155 SessionStart payloads, 1,212 literal sequences in the last week alone.
# Converted here, once, rather than at 46 assignment sites. The cost: a literal
# backslash-n inside embedded content (a rule quoting printf) also becomes a
# line break. No rules.md, compact-state.md or fingerprint on the author's
# machine contained one when this was written.
if [[ -n "$CONTEXT" ]]; then
  jq -n --arg ctx "$CONTEXT" \
    '{"hookSpecificOutput":{"hookEventName":"SessionStart","additionalContext":($ctx | split("\\n") | join("\n"))}}'
fi

exit 0
