#!/usr/bin/env bash
# revert-detector.sh — Detect git revert/reset commands as implicit corrections
# exists-for: no incident recorded (added 2026-02-25 in 2e9b184); need: record git revert, reset and restore as implicit corrections in corrections/history.jsonl · retire-when: session-scorecard.sh, correction-detector.sh and radar no longer read its records, or the correction channel is retired
# Triggered by PreToolUse on Bash
#
# When a user (or Claude) runs git revert, git reset --hard, git checkout -- <file>,
# or git restore <file>, log it as an implicit correction signal. Only on the main
# thread: a subagent's or a dispatched worker's revert writes nothing (see below).
#
# Fail-open: errors are silently ignored. Does NOT block the command.

INPUT=$(cat)
TOOL_NAME=$(echo "$INPUT" | jq -r '.tool_name // ""' 2>/dev/null || echo "")

if [[ "$TOOL_NAME" != "Bash" ]]; then
  exit 0
fi

# ─── Only the main thread's reverts are the owner's signal ───────────
# A subagent's revert is the agent's own work — a mutation probe, a worktree
# reset, cleanup before a branch switch — not the owner rejecting a change. Measured on the author's machine: of 220 implicit-revert records
# written 2026-09-22 → 10-22, 172 (78%) were issued by Workflow subagents inside
# their own runs (157 with a worktree or /tmp cwd), 23 by lead sessions, and 25
# could not be located in either.
#
# SKIPPED, not tagged — decided from what reads these records:
# - session-scorecard.sh counts EVERY implicit record in its window, with no
#   project filter, as a −0.05 penalty on the session score;
# - correction-detector.sh surfaces the reverted_files/session_files of
#   same-project records in the last 200 history lines as "files behind this
#   correction". A subagent carries its parent's session_id, so its
#   session_files are the whole parent session's shadow, and at 78% of the
#   records it also crowds the 200-line window;
# - `repeat` below compares against past records of the same project;
# - the radar skill (Lane C) clusters this file by hand.
# A tag would need a new filter in every one of them, including copies installed
# on other machines that share history.jsonl through the sync store; a skip is
# correct for all of them as they stand. And unlike rd_is_probe, which keeps its
# record because a heuristic can misclassify a real revert, there is nothing to
# misclassify here: Claude Code sets `agent_id` exactly when the call runs inside
# a subagent and never on the main thread (2.1.283 hook-input schema: "Use this
# field (not agent_type) to distinguish subagent calls"). What is given up: a
# revert the owner asked for and the lead delegated. The owner's request is
# then the explicit record, which correction-detector.sh writes itself.
#
# A dispatched worker (`claude -p` under run-tasks.sh / run-tasks-parallel.sh /
# loop-runner.sh, CLADE_WORKER_TASK_ID set) is the same case with no agent_id:
# there is no human in it, which is why correction-detector.sh already goes
# silent on that marker.
if [[ -n "${CLADE_WORKER_TASK_ID:-}" ]]; then
  exit 0
fi
AGENT_ID=$(echo "$INPUT" | jq -r '.agent_id // empty' 2>/dev/null || echo "")
if [[ -n "$AGENT_ID" ]]; then
  exit 0
fi

RAW_COMMAND=$(echo "$INPUT" | jq -r '.tool_input.command // ""' 2>/dev/null || echo "")

if [[ -z "$RAW_COMMAND" ]]; then
  exit 0
fi

# ─── Heredoc bodies are data, not commands ───────────────────────────
# rd_strip_heredocs <command> — the command with every heredoc BODY removed; the
# line that opens the heredoc is kept, so commands after `<<'EOF' &&` still count.
#
# Agents write files through `python3 - <<'EOF'` and `cat > f <<EOF`, and the body
# is often prose ABOUT git. Measured 2026-09-28 21:48Z: a python heredoc rewriting
# a README whose text documented `git checkout -- site/static/palette.json` and
# `cd ~/code/product/app-lego-mosaic && git pull` was logged as an implicit-revert
# correction filed under the project `~/code/product/app-lego-mosaic` — a path on
# another user's machine. Nothing was reverted. The 2026-09-28 `cd` resolution
# alone does not fix it: it would expand the README's `~` and file the record
# under `$HOME/code/product/app-lego-mosaic` instead.
#
# Recognises `<<WORD`, `<<'WORD'`, `<<"WORD"` and `<<-WORD` (leading tabs stripped
# from the terminator), and never a here-string `<<<`. Known limits, both failing
# toward silence: only the first heredoc on a line is tracked, and a `<<word`
# inside a quoted string swallows the rest of the command.
#
# _rd_heredoc_split <command> <commands|bodies> — one walk, two views: the
# command with every body removed, or ONLY the bodies (terminators excluded).
# rd_mutates_reverted_path reads the second: a probe's edit often lives there.
_rd_heredoc_split() {
  local line delim="" strip_tabs=false t tab=$'\t' q="[\"']?" want="$2"
  local re_heredoc="(^|[^<])<<(-?)[[:space:]]*${q}([A-Za-z_][A-Za-z0-9_]*)${q}"
  while IFS= read -r line || [[ -n "$line" ]]; do
    if [[ -n "$delim" ]]; then
      t="$line"
      if $strip_tabs; then
        while [[ "$t" == "$tab"* ]]; do t="${t#"$tab"}"; done
      fi
      if [[ "$t" == "$delim" ]]; then delim=""; continue; fi
      [[ "$want" == "bodies" ]] && printf '%s\n' "$line"
      continue
    fi
    [[ "$want" == "commands" ]] && printf '%s\n' "$line"
    if [[ "$line" =~ $re_heredoc ]]; then
      delim="${BASH_REMATCH[3]}"
      strip_tabs=false
      [[ -n "${BASH_REMATCH[2]}" ]] && strip_tabs=true
    fi
  done <<< "$1"
}
rd_strip_heredocs() { _rd_heredoc_split "$1" commands; }
rd_heredoc_bodies() { _rd_heredoc_split "$1" bodies; }

# Everything below reads COMMAND; only the persisted `prompt` keeps the raw text.
COMMAND=$(rd_strip_heredocs "$RAW_COMMAND")

# ─── Detect revert patterns ──────────────────────────────────────────
REVERT_PATTERNS=(
  'git[[:space:]]+revert'
  'git[[:space:]]+reset[[:space:]]+--hard'
  'git[[:space:]]+checkout[[:space:]]+--[[:space:]]'
  'git[[:space:]]+restore[[:space:]]'
)

MATCHED=false
for pattern in "${REVERT_PATTERNS[@]}"; do
  if echo "$COMMAND" | grep -qE "$pattern" 2>/dev/null; then
    MATCHED=true
    break
  fi
done

if ! $MATCHED; then
  exit 0
fi

# ─── Log as implicit correction, paired with the rejected files ───────
LIBDIR="$(cd "$(dirname "$0")" && pwd)/lib"
source "$LIBDIR/correction-pair.sh" 2>/dev/null || true
source "$LIBDIR/repo-key.sh" 2>/dev/null || true

CORRECTIONS_DIR="$HOME/.claude/corrections"
mkdir -p "$CORRECTIONS_DIR" 2>/dev/null
HISTORY_FILE="$CORRECTIONS_DIR/history.jsonl"
TIMESTAMP=$(date -u +%Y-%m-%dT%H:%M:%SZ)
# PROJECT is assigned after rd_revert_base is defined — see below. It is not
# $CLAUDE_PROJECT_DIR, which names the session's repository rather than the one
# the git command touched.
PROJECT=""

# ─── Parse the revert command's own pathspec ──────────────────────────
# `reverted_files` used to be filled straight from cp_recent_files(session, 20) —
# the last 20 files Claude touched THIS SESSION, never intersected with the paths
# the git command actually names. Measured on a real history.jsonl: 21 records
# held exactly 20 files (the cap), and one record filed under project Clade for
# `cd ../codex-statusline-patch && git checkout -- codex-rs/Cargo.lock` listed 20
# files, none of them Cargo.lock. `repeat` then intersected two such session lists,
# so it measured session overlap, not recurrence.
#
# So: intersect the shadow with the command's OWN pathspec. Only two of the four
# matched command forms carry one — `git revert <commit>` takes no pathspec and
# `git reset --hard` cannot take one (git rejects pathspec + --hard). Their file
# set is only recoverable by querying git, and this hook is wired async on
# PreToolUse, so such a query would race the very command it describes. For those
# the honest answer is "not knowable here": reverted_files [] and repeat null.
# The loose session list is still recorded, under its true name `session_files`.

# rd_segments <command> — split a shell command into rough segments on ; | & and
# newlines. tr (not sed) because BSD sed has no \n in the replacement. The
# trailing newline from printf is required: `read` returns non-zero on a final
# unterminated line, so without it a while-read loop silently drops the last
# segment — which for a one-segment command is the whole command.
rd_segments() {
  # set2 repeats \n deliberately: POSIX leaves short-set2 padding unspecified.
  # shellcheck disable=SC2020
  printf '%s\n' "$1" | tr ';|&' '\n\n\n'
}

# rd_unquote <token> — strip one layer of surrounding quotes.
rd_unquote() {
  local t="$1"
  t="${t#\"}"; t="${t%\"}"
  t="${t#\'}"; t="${t%\'}"
  printf '%s' "$t"
}

# rd_restore_index_only <segment> — true when the segment is a `git restore` that
# names --staged (-S) and not --worktree (-W). That form rewrites the index only:
# every working-tree file keeps its content, so nothing was reverted. It is how
# agents unstage before re-committing (`git reset --soft HEAD~2 && git restore
# --staged . && committer …`). Measured on the author's machine, 2026-09-02 →
# 10-26: 37 implicit-revert records whose only "revert" was this form, 34 of
# them filed as `paths` (12% of the 280 `paths` records), 4 carrying 36
# `reverted_files` in all — one record alone named 14 files under `--staged .`.
rd_restore_index_only() {
  local -a words
  local i n tok staged=false worktree=false
  read -ra words <<< "$1"
  n=${#words[@]}
  for (( i=0; i<n-1; i++ )); do
    [[ "${words[$i]}" == "git" && "${words[$((i+1))]}" == "restore" ]] && break
  done
  (( i < n-1 )) || return 1
  for (( i=i+2; i<n; i++ )); do
    tok="${words[$i]}"
    case "$tok" in
      --)         break ;;
      --staged)   staged=true ;;
      --worktree) worktree=true ;;
      -s)         i=$((i+1)) ;;   # --source's short form; its value follows
      -s*|--*)    : ;;            # an attached -s value, any other long flag
      -*)         [[ "$tok" == *S* ]] && staged=true
                  [[ "$tok" == *W* ]] && worktree=true ;;
    esac
  done
  $staged && ! $worktree
}

# rd_is_revert_segment <segment> — true when this one segment is itself a revert.
rd_is_revert_segment() {
  local seg="$1" pattern
  for pattern in "${REVERT_PATTERNS[@]}"; do
    if [[ "$seg" =~ $pattern ]]; then
      rd_restore_index_only "$seg" && return 1
      return 0
    fi
  done
  return 1
}

# The coarse match above reads the whole command at once. This one reads each
# segment, so a command whose only match is an index-only restore writes nothing.
_rd_any_revert=false
while IFS= read -r _rd_seg; do
  if rd_is_revert_segment "$_rd_seg"; then _rd_any_revert=true; break; fi
done < <(rd_segments "$COMMAND")
$_rd_any_revert || exit 0

# rd_revert_base <command> <input_json> — the directory the git command ran in.
# `cd <dir> && git ...` is the dominant real-world shape (68 of 68 informative
# records on the author's machine begin with it), and it is exactly the case that
# made the old records wrong: the session shadow is from one repo, the command
# operates on another.
#
# Three ways the literal `cd` token was still the wrong answer, all measured in
# history.jsonl between 2026-09-21 and 2026-09-28:
# - `WT=/abs/path … cd "$WT"` filed records under a project literally named `$WT`
#   (twice) and `$SCR/repo` (once). A variable the same command assigns is
#   resolved here; one it does not assign is unknowable, and the session's own
#   directory is the honest fallback — never the unexpanded text.
# - `cd ~/projects/Clade` filed under `~/projects/Clade`, a second key for a repo
#   every other record spells `/home/…/Clade`.
# - The LAST `cd` won, even one AFTER the revert: `cd svc && git checkout -- src
#   && cd .. && committer …` was filed under the parent. Only a `cd` that runs
#   before the first revert segment can be where the revert ran.
rd_revert_base() {
  local cmd="$1" input="$2" seg base="" cwd="" assigns="" tok w line name rest val
  local re_var='^\$\{?([A-Za-z_][A-Za-z0-9_]*)\}?(.*)$'
  local re_assign='^[A-Za-z_][A-Za-z0-9_]*='
  local -a words
  if command -v jq >/dev/null 2>&1; then
    cwd=$(printf '%s' "$input" | jq -r '.cwd // empty' 2>/dev/null || true)
  fi
  cwd="${cwd:-${CLAUDE_PROJECT_DIR:-$(pwd)}}"
  while IFS= read -r seg; do
    rd_is_revert_segment "$seg" && break
    read -ra words <<< "$seg"
    [[ ${#words[@]} -ge 1 ]] || continue
    # remember NAME=value words in order; bash 3.2 has no associative arrays
    for w in "${words[@]}"; do
      [[ "$w" =~ $re_assign ]] && assigns="${assigns}${w}"$'\n'
    done
    [[ ${#words[@]} -ge 2 && "${words[0]}" == "cd" ]] || continue
    tok="$(rd_unquote "${words[1]}")"
    if [[ "$tok" =~ $re_var ]]; then
      name="${BASH_REMATCH[1]}"; rest="${BASH_REMATCH[2]}"; val=""
      while IFS= read -r line; do
        [[ "$line" == "$name="* ]] && val="$(rd_unquote "${line#"$name="}")"
      done <<< "$assigns"
      tok="${val:+$val$rest}"
    fi
    case "$tok" in
      '~')   tok="$HOME" ;;
      '~/'*) tok="$HOME/${tok#\~/}" ;;
    esac
    # still carrying an expansion we cannot perform → unknowable, not a path
    case "$tok" in
      ''|*'$'*|*'`'*) base=""; continue ;;
    esac
    if [[ "$tok" == /* ]]; then base="$tok"; else base="${base:-$cwd}/$tok"; fi
  done < <(rd_segments "$cmd")
  printf '%s' "${base:-$cwd}"
}

# rd_is_probe <command> — true when the command puts back what it reverts, so the
# revert is the agent's own mutation test rather than a rejected change.
#
# The global CLAUDE.md requires exactly this ("A self-test is not evidence until
# a mutation makes it fail"), and agents follow it with one command: save the
# diff, `git checkout -- src`, run the tests expecting red, `git apply` the diff
# back. Every such command was recorded as an implicit-revert correction. Measured
# on the author's machine, 2026-09-23 05:20–05:49: seven records, all mutation
# probes, two of them `repeat:true`, up to 13 files in `reverted_files` and 20 in
# `session_files` — and
# correction-detector.sh surfaces those files to the NEXT explicit correction in
# that project as "files behind this correction". The instrument the stack
# mandates was feeding false evidence to the instrument that learns from it.
#
# Four signals, strongest first:
# - a `git apply` / `git stash pop|apply` in a segment AFTER the revert — the
#   round-trip itself, independent of anything the agent chose to print;
# - a diff the command itself SAVED (`git diff … > F`) and then applies
#   (`git apply … F`), before the revert or after it. The change still exists:
#   restored after a probe, or moved to another worktree before the original
#   checkout is cleaned — `git diff -- a b > $S/x.patch && cd $WT && git apply
#   $S/x.patch && cd - && git restore -- a b`, which on 2026-10-21 filed two
#   files as rejected and came back `repeat:true`, the week's only one. Saving
#   alone is not enough: a backup taken before a discard is still a discard;
# - the same command EDITS a path it reverts (rd_mutates_reverted_path below) —
#   `sed -i … file; <test>; git checkout -- file`, where the revert IS the
#   restore step. Wired at the call site, because it needs the pathspec;
# - the uppercase word MUTATION anywhere in the command — the label agents print
#   for the probe. Weakest (a convention, not a mechanism). Case-sensitive on
#   purpose: `git checkout -- orchestrator/task_factory/mutation_scan.py` is a
#   real revert of a real file.
rd_is_probe() {
  local cmd="$1" seg after=false saved="" t
  local re_label='(^|[^A-Za-z0-9_])MUTATION([^A-Za-z0-9_]|$)'
  local re_restore='^[[:space:]]*git[[:space:]]+(apply|stash[[:space:]]+(pop|apply))([[:space:]]|$)'
  local re_save='^[[:space:]]*git[[:space:]]+diff([[:space:]]|$)'
  local re_apply='^[[:space:]]*git[[:space:]]+(-C[[:space:]]+[^[:space:]]+[[:space:]]+)?apply([[:space:]]|$)'
  [[ "$cmd" =~ $re_label ]] && return 0
  while IFS= read -r seg; do
    if [[ "$seg" =~ $re_save ]]; then
      saved="${saved}$(rd_redirect_targets "$seg")"$'\n'
    elif [[ -n "$saved" && "$seg" =~ $re_apply ]]; then
      while IFS= read -r t; do
        [[ -n "$t" && "$seg" == *"$t"* ]] && return 0
      done <<< "$saved"
    fi
    if ! $after; then
      rd_is_revert_segment "$seg" && after=true
      continue
    fi
    [[ "$seg" =~ $re_restore ]] && return 0
  done < <(rd_segments "$cmd")
  return 1
}

# rd_mutates_reverted_path <command> <raw_command> <pathspec_lines> — true when
# the same command also EDITS a path it reverts, so the change being "reverted"
# never existed outside this one command and nobody can have rejected it.
#
# Measured on the author's machine, 2026-10-05 15:00Z → 2026-10-12: 115
# implicit-revert records, every one `revert_scope:"paths"`, not one marked
# `probe` — the hook carrying rd_is_probe had been installed since 2026-10-10
# 01:12Z, and 55 of the 115 came after that. Replayed through this hook on
# 2026-10-16 (a Python mirror written 2026-10-12 had predicted the same count),
# 62 edit and revert the same file in one command — `sed -i` or `python3 -
# "$f" <<'EOF'` → test → `git checkout -- "$f"`, or a chain that restores f and
# applies the next mutation — and the older signals catch 2 more: 64 of 115
# (56%) become `probe`, 50 stay `paths`, and one, a `git checkout` that only
# ever ran inside a python heredoc body, now writes no record at all. Without it the
# probe the global CLAUDE.md requires was the bulk of Lane C's "rejection"
# evidence. NOT handled here, so still recorded as `paths`: 22 that restore a
# file edited in an EARLIER tool call before re-running the tests. (The 5 bare
# `git restore --staged` of that replay are not reverts at all; see
# rd_restore_index_only.)
#
# An edit is an in-place `sed`/`perl`/`ruby -i`, a `python3 -c`, a heredoc fed
# to an interpreter (`python3 - <<'EOF'`, node/ruby/perl likewise) whose opener
# line or BODY names the file, or a stdout redirect or `tee` INTO the file
# (`git show REV:f > f`, `echo … >> f`; rd_redirects_into). A body only counts
# behind an interpreter: `cat > notes.md <<EOF` that merely mentions the file is
# prose, not an edit. A `$VAR` pathspec matches `$VAR`/`${VAR}` in an editing
# segment; heredoc bodies are not searched for variables, because a python body
# names the path literally. Every miss fails toward the old behaviour (a `paths`
# record), never toward a lost one.
rd_mutates_reverted_path() {
  local cmd="$1" raw="$2" specs="$3" p var base seg bodies
  local re_var='^\$\{?([A-Za-z_][A-Za-z0-9_]*)\}?$'
  # The interpreter opener is itself an editing segment: the dominant real shape
  # passes the file as an argument, `python3 - "$f" <<'EOF'` (sys.argv[1]).
  local re_interp='(^|[[:space:](])(python3?|node|ruby|perl)[[:space:]]+-([[:space:]].*)?<<'
  local re_edit='(^|[[:space:](])((sed|perl|ruby)[[:space:]](.*[[:space:]])?(-[A-Za-z]*i|--in-place)|python3?[[:space:]]+-c([[:space:]]|$)|(python3?|node|ruby|perl)[[:space:]]+-([[:space:]].*)?<<)'
  [[ -n "$specs" ]] || return 1
  bodies=""
  [[ "$cmd" =~ $re_interp ]] && bodies=$(rd_heredoc_bodies "$raw")
  while IFS= read -r p; do
    p="$(rd_unquote "$p")"; p="${p%/}"
    var=""; base=""
    if [[ "$p" =~ $re_var ]]; then var="${BASH_REMATCH[1]}"; else base="${p##*/}"; fi
    [[ -n "$var" || ( -n "$base" && "$base" != "." && "$base" != ".." ) ]] || continue
    while IFS= read -r seg; do
      rd_is_revert_segment "$seg" && continue
      rd_redirects_into "$seg" "$p" "$var" && return 0
      [[ "$seg" =~ $re_edit ]] || continue
      if [[ -n "$var" ]]; then
        [[ "$seg" == *"\$$var"* || "$seg" == *"\${$var}"* ]] && return 0
      else
        [[ "$seg" == *"$base"* ]] && return 0
      fi
    done < <(rd_segments "$cmd")
    [[ -n "$base" && -n "$bodies" && "$bodies" == *"$base"* ]] && return 0
  done <<< "$specs"
  return 1
}

# rd_is_redirect <token> — true when the token OPENS a shell redirection, so it
# is part of the plumbing rather than a pathspec. `rd_segments` splits on ; | &
# but not on redirections, so without this every `git checkout -- src/ 2>/dev/null`
# filed `2>/dev/null` as a path it reverted. Measured on this machine's real
# history.jsonl: 4 of the 7 `revert_scope:"paths"` records carried such a token
# (`2>/dev/null`, `>/dev/null`, `2>`).
#
# This is the SECOND time a parser here has read the `>` of `2>/dev/null` as
# content: `workflow-scorecard.py`'s mutation guard did it too, and reported
# zero polls for every session ever scanned (see CLAUDE.md). Splitting a command
# string on whitespace and keeping what does not look like a flag is the shape
# that keeps producing it.
#
# Digit-prefixed forms cover `2>`/`2>>`; the bare `&>`/`>&` arrive as `>` because
# `rd_segments` already split them on `&`.
rd_is_redirect() {
  case "$1" in
    '>'*|'<'*)                     return 0 ;;
    [0-9]'>'*|[0-9]'<'*)           return 0 ;;
    [0-9][0-9]'>'*|[0-9][0-9]'<'*) return 0 ;;
    *)                             return 1 ;;
  esac
}

# rd_redirect_is_bare <token> — true when the token is the operator ALONE (`>`,
# `2>`, `<<<`), so its target is the NEXT token and must be skipped too.
# `>/dev/null` carries its own target and consumes nothing further.
rd_redirect_is_bare() {
  case "$1" in
    *'>'|*'<') return 0 ;;
    *)         return 1 ;;
  esac
}

# rd_redirect_targets <segment> — one file per line that the segment writes
# through stdout: the target of `>`, `>>`, `1>`, `1>>` (attached or separated)
# and every non-flag argument of a `tee` that starts the segment (`rd_segments`
# has already split the pipe). Never stderr (`2>`), never /dev/null.
rd_redirect_targets() {
  local -a words
  local i n tok t tee=false
  read -ra words <<< "$1"
  n=${#words[@]}
  for (( i=0; i<n; i++ )); do
    tok="${words[$i]}"
    if $tee; then
      [[ "$tok" == -* ]] || printf '%s\n' "$(rd_unquote "$tok")"
      continue
    fi
    case "$tok" in
      tee)                  [[ $i -eq 0 ]] && tee=true; continue ;;
      '>'|'>>'|'1>'|'1>>')  t="${words[$((i+1))]:-}"; i=$((i+1)) ;;
      '>>'*|'1>>'*)         t="${tok#1}"; t="${t#>>}" ;;
      '>'*|'1>'*)           t="${tok#1}"; t="${t#>}" ;;
      *)                    continue ;;
    esac
    t="$(rd_unquote "$t")"
    [[ -n "$t" && "$t" != /dev/null ]] && printf '%s\n' "$t"
  done
}

# rd_redirects_into <segment> <pathspec> <var> — true when the segment writes the
# reverted path through a redirect or `tee`: `git show REV:f > f; <tests>; git
# checkout -- f` is a probe whose mutation is a redirect, not a `sed -i` (4 such
# records in the whole history.jsonl at the 2026-10-19 sweep). The target must
# BE the path (equal, or ending in `/<path>`), not merely share its basename:
# `git show HEAD:src/app.py > /tmp/app.py` is a backup, and a revert after it is
# still a revert.
rd_redirects_into() {
  local seg="$1" p="${2#./}" var="$3" t
  while IFS= read -r t; do
    [[ -n "$t" ]] || continue
    if [[ -n "$var" ]]; then
      [[ "$t" == "\$$var" || "$t" == "\${$var}" ]] && return 0
    else
      t="${t#./}"
      [[ "$t" == "$p" || "$t" == */"$p" ]] && return 0
    fi
  done < <(rd_redirect_targets "$seg")
  return 1
}

# rd_revert_pathspec <command> — one pathspec token per line, empty when the
# command names none. Tokens are emitted RAW: a glob or $(...) is not expanded,
# it simply fails to match, which is the correct fail-open here. Splitting is on
# whitespace, so a quoted path containing a space splits into fragments that
# match nothing — also fail-open (an empty set, never a wrong file). Dropping a
# redirection likewise only ever SHRINKS the set, so the failure direction stays
# "no file" rather than "the wrong file".
rd_revert_pathspec() {
  local seg tok i n ddash seen_ddash
  local -a words
  while IFS= read -r seg; do
    read -ra words <<< "$seg"
    n=${#words[@]}
    [[ $n -ge 2 ]] || continue
    [[ "${words[0]}" == "git" ]] || continue
    case "${words[1]}" in
      checkout)
        # only the `--` form is a pathspec revert; `git checkout <branch>` is not
        ddash=-1
        for (( i=2; i<n; i++ )); do
          if [[ "${words[$i]}" == "--" ]]; then ddash=$i; break; fi
        done
        for (( i=ddash+1; ddash >= 0 && i<n; i++ )); do
          tok="${words[$i]}"
          if rd_is_redirect "$tok"; then
            rd_redirect_is_bare "$tok" && i=$((i+1))
            continue
          fi
          printf '%s\n' "$(rd_unquote "$tok")"
        done
        ;;
      restore)
        # an index-only restore reverts no file (rd_restore_index_only)
        rd_restore_index_only "$seg" && continue
        seen_ddash=false
        for (( i=2; i<n; i++ )); do
          tok="${words[$i]}"
          if rd_is_redirect "$tok"; then
            rd_redirect_is_bare "$tok" && i=$((i+1))
            continue
          fi
          if $seen_ddash; then printf '%s\n' "$(rd_unquote "$tok")"; continue; fi
          case "$tok" in
            --)             seen_ddash=true ;;
            --source|-s)    i=$((i+1)) ;;   # its value is the next token
            -*)             : ;;            # any other flag (--staged, -SW, …)
            *)              printf '%s\n' "$(rd_unquote "$tok")" ;;
          esac
        done
        ;;
    esac
  done < <(rd_segments "$1")
}

# rd_match_shadow <base_dir> <pathspec_lines> <shadow_lines> — the intersection.
# Exact hit on $base/$P; else a suffix hit, because `cd` prefixes, worktrees and
# relative pathspecs make exact resolution unreliable and the cost of a suffix
# false positive is one extra path in an evidence list. Order follows the shadow,
# each shadow path emitted at most once.
rd_match_shadow() {
  local base="${1%/}" specs="$2" shadow="$3" s p cand
  [[ -n "$specs" && -n "$shadow" ]] || return 0
  while IFS= read -r s; do
    [[ -n "$s" ]] || continue
    while IFS= read -r p; do
      [[ -n "$p" ]] || continue
      p="${p#./}"; p="${p%/}"
      if [[ -z "$p" || "$p" == "." ]]; then
        # `git checkout -- .` — everything under the base directory
        [[ -n "$base" && "$s" == "$base"/* ]] && { printf '%s\n' "$s"; break; }
        continue
      fi
      if [[ "$p" == /* ]]; then cand="$p"; else cand="$base/$p"; fi
      if [[ "$s" == "$cand" || "$s" == "$cand"/* ]]; then printf '%s\n' "$s"; break; fi
      [[ "${4:-}" == exact ]] && continue
      if [[ "$s" == */"$p" || "$s" == */"$p"/* ]]; then printf '%s\n' "$s"; break; fi
    done <<< "$specs"
  done <<< "$shadow"
}

# rd_json_array <newline_separated> — JSON array of the non-empty lines.
rd_json_array() {
  if [[ -z "$1" ]] || ! command -v jq >/dev/null 2>&1; then printf '[]'; return 0; fi
  printf '%s\n' "$1" | jq -Rn '[inputs | select(length > 0)]' 2>/dev/null || printf '[]'
}

_session_files=""
if declare -f cp_recent_files >/dev/null 2>&1 && command -v jq >/dev/null 2>&1; then
  _session_files=$(cp_recent_files "$(cp_session_key "$INPUT")" 20)
fi

_paths=$(rd_revert_pathspec "$COMMAND")
if [[ -n "$_paths" ]]; then
  REVERT_SCOPE="paths"
elif echo "$COMMAND" | grep -qE 'git[[:space:]]+(revert|reset)' 2>/dev/null; then
  REVERT_SCOPE="commit"     # no pathspec exists to intersect — see the note above
else
  REVERT_SCOPE="unknown"    # e.g. `git restore --worktree` with no path
fi
# A mutation probe is recorded — dropping it would make a misclassified real
# revert vanish without a trace — but it carries no evidence: no reverted_files,
# no session_files (correction-detector.sh surfaces both as "files behind this
# correction"), and repeat stays null. revert_paths keeps the raw pathspec.
if rd_is_probe "$COMMAND" || rd_mutates_reverted_path "$COMMAND" "$RAW_COMMAND" "$_paths"; then
  REVERT_SCOPE="probe"
  _session_files=""
fi

# The repository the command actually operated on, which is not necessarily the
# session's. `cd <other repo> && git checkout -- <path>` is the dominant real
# shape — 68 of 92 informative records on the author's machine began with it —
# and every one of those was filed under the session's project instead. That
# made `repeat` compare a file against reverts in a repository it was never in,
# so recurrence could neither be detected across sessions in the right repo nor
# be trusted when it did fire. rd_revert_base already computed the right answer
# for shadow matching; only the record kept using the wrong one.
PROJECT=$(rd_revert_base "$COMMAND" "$INPUT")

# `project` is a directory, and one repository is many of them: its main
# checkout, a subdirectory, every linked worktree, so one repository spread
# over many `project` keys in history.jsonl. `repeat` needed exact `project`
# equality, so the same file reverted in three worktrees read as three first
# offences. `repo` (the main worktree) and `worktree` (this
# checkout's root) are additive: readers of `project` see what they always saw.
REPO="$PROJECT"
WORKTREE="$PROJECT"
if declare -f cp_repo_info >/dev/null 2>&1; then
  _rd_tab=$'\t'
  _info=$(cp_repo_info "$PROJECT")
  if [[ "$_info" == *"$_rd_tab"* ]]; then
    REPO="${_info%%"$_rd_tab"*}"
    WORKTREE="${_info#*"$_rd_tab"}"
  fi
fi

_matched="" _exact=""
if [[ "$REVERT_SCOPE" == "paths" ]]; then
  _matched=$(rd_match_shadow "$PROJECT" "$_paths" "$_session_files")
  _exact=$(rd_match_shadow "$PROJECT" "$_paths" "$_session_files" exact)
fi

# Keep the existing signal intact. Only exact matches count towards the
# additional observation, since suffixes can span unrelated checkouts.
_turn_hits=null
if [[ "$REVERT_SCOPE" == paths ]] && declare -f cp_turn_hits >/dev/null; then
  _sid=$(printf '%s' "$INPUT" | jq -r '.session_id | strings' 2>/dev/null)
  _turn_hits=$(cp_turn_hits "$_sid" "$(rd_json_array "$_exact")" 2>/dev/null) || _turn_hits=null
fi
# Bash writes are not observed in a shared main checkout (cp_shared_checkout), so
# finding none there is unknown, not zero; the same holds for repeat below.
_unobserved=false
if declare -f cp_shared_checkout >/dev/null 2>&1 && cp_shared_checkout "$WORKTREE"; then _unobserved=true; fi
if $_unobserved && [[ "$_turn_hits" == 0 ]]; then _turn_hits=null; fi
# There a suffix match is most likely another worktree's file, so repeat is decided
# on exact matches alone; reverted_files keeps the loose list as evidence. The files
# repeat was decided on go into the record too (repeat_files), for a later revert to
# compare with: against the loose list, `git restore a.txt` at the root made the first
# restore of an edited sub/a.txt a repeat.
_repeat_files="$_matched"
if $_unobserved; then _repeat_files="$_exact"; fi

REVERTED_FILES_JSON=$(rd_json_array "$_matched")
REPEAT_FILES_JSON=$(rd_json_array "$_repeat_files")
SESSION_FILES_JSON=$(rd_json_array "$_session_files")
REVERT_PATHS_JSON=$(rd_json_array "$_paths")

# repeat = has any of these files already been reverted before in this repository?
# (a repeated revert is a stronger signal than a one-off — surfaced as data for
# auto-audit / humans; it does NOT auto-write a rule.)
#
# Only meaningful when the command named paths. `null` — not `false` — when it did
# not: false would assert "checked, no recurrence", which this hook cannot know for
# a commit-scoped revert. Pre-2026-09 records already carry null, so readers of
# history.jsonl already tolerate it.
#
# Keyed on the repository, not the directory, and compared on paths relative to
# each record's own checkout: reverted_files are absolute shadow paths, so the
# same file in two worktrees differs until the worktree root is stripped. A
# record written before `repo` existed is mapped from its `project` at read time
# (cp_repo_map), and one without `repeat_files` counts by its reverted_files;
# history.jsonl is the user's file and is never rewritten.
#
# The comparison is file-by-file. Until 2026-12 it read
# `any($past[]; ($now | index(.)) != null)`, where `.` inside index() is $now
# itself, so it was true whenever ANY earlier revert in the project had named
# any file at all.
REPEAT=null
if [[ "$REVERT_SCOPE" == "paths" ]]; then
  REPEAT=false
  if $_unobserved && [[ "$REPEAT_FILES_JSON" == "[]" ]]; then REPEAT=null; fi
  if [[ "$REPEAT_FILES_JSON" != "[]" ]] && [[ -f "$HISTORY_FILE" ]] && command -v jq >/dev/null 2>&1; then
    _window=$(tail -n 500 "$HISTORY_FILE" 2>/dev/null)
    # Only legacy records that name a file ending in one of ours can match, so
    # only their directories are resolved: each is a git call, some sit on a
    # network mount, and this hook is killed at 5 s before it appends.
    _map='{}'
    if declare -f cp_repo_map >/dev/null 2>&1; then
      # shellcheck disable=SC2016
      _map=$(jq -rR --argjson now "$REPEAT_FILES_JSON" --arg wt "$WORKTREE" "$CP_REPO_JQ_DEFS"'
               ($now | map(cp_rel($wt))) as $mine
               | fromjson? | select(.type == "implicit-revert" and (.repo // "") == "")
               | select(any((.reverted_files // [])[]; . as $f
                            | any($mine[]; . as $m | $f == $m or ($f | endswith("/" + $m)))))
               | .project // empty' <<< "$_window" 2>/dev/null | sort -u | cp_repo_map 10)
    fi
    # Without lib/repo-key.sh (a partial install) the key is `project`, as before.
    # shellcheck disable=SC2016
    _defs=${CP_REPO_JQ_DEFS:-'def cp_key($m): {repo: (.project // ""), worktree: (.project // "")}; def cp_rel($wt): .;'}
    # shellcheck disable=SC2016
    if jq -enR --argjson now "$REPEAT_FILES_JSON" --arg repo "$REPO" --arg wt "$WORKTREE" \
         --argjson map "${_map:-"{}"}" "$_defs"'
           ($now | map(cp_rel($wt))) as $mine
           | [ inputs | fromjson? | select(.type == "implicit-revert")
               | cp_key($map) as $k | select($k.repo == $repo)
               | ((.repeat_files // .reverted_files) // [])[] | cp_rel($k.worktree) ] as $past
           | any($mine[]; . as $f | any($past[]; . == $f))
         ' <<< "$_window" >/dev/null 2>&1; then
      REPEAT=true
    fi
  fi
fi

# ─── Session link: which transcript holds this revert ────────────────
# Without it a record could not be traced back to the session that produced it,
# and Claude Code deletes that session's transcript after 30 days. The filter is
# correction-detector.sh's, character for character; the note there says why
# each part is what it is, and tests/test-correction-pairing.sh feeds both hooks
# the same inputs. A probe keeps its link: it is still a record of the session.
RD_TAB=$'\t'
_link=$(printf '%s' "$INPUT" | jq -r '
  [ (.session_id // "" | tostring | explode
       | map(select((. >= 48 and . <= 57) or (. >= 65 and . <= 90) or (. >= 97 and . <= 122) or . == 45 or . == 95))
       | implode),
    (.transcript_path // ""
       | if type == "string" and length <= 1024
            and (explode | all(. >= 32 and . != 127 and (. < 128 or . > 159)))
         then . else "" end) ]
  | join("\t")' 2>/dev/null)
[[ "$_link" == *"$RD_TAB"* ]] || _link="$RD_TAB"
SESSION_ID="${_link%%"$RD_TAB"*}"
TRANSCRIPT_PATH="${_link#*"$RD_TAB"}"

# jq filter, not a shell string — the $-names are jq variables bound by the
# --arg/--argjson flags below.
# shellcheck disable=SC2016
RECORD='{timestamp:$ts, prompt:$prompt, project:$project, repo:$repo, worktree:$wt, type:$type,
         reverted_files:$files, session_files:$session, revert_scope:$scope,
         revert_paths:$paths, repeat_files:$repeat_files, repeat:$repeat, turn_shadow_hits:$turn_hits,
         session_id:($sid | if . == "" then null else . end),
         transcript_path:($tp | if . == "" then null else . end)}'

if declare -f cp_append_history >/dev/null 2>&1; then
  cp_append_history "$HISTORY_FILE" \
    --arg ts "$TIMESTAMP" \
    --arg prompt "$(cp_bound_prompt "$RAW_COMMAND")" \
    --arg project "$PROJECT" \
    --arg repo "$REPO" \
    --arg wt "$WORKTREE" \
    --arg type "implicit-revert" \
    --argjson files "$REVERTED_FILES_JSON" \
    --argjson session "$SESSION_FILES_JSON" \
    --arg scope "$REVERT_SCOPE" \
    --argjson paths "$REVERT_PATHS_JSON" \
    --argjson repeat_files "$REPEAT_FILES_JSON" \
    --argjson turn_hits "${_turn_hits:-null}" --argjson repeat "$REPEAT" \
    --arg sid "$SESSION_ID" \
    --arg tp "$TRANSCRIPT_PATH" \
    "$RECORD"
else
  jq -nc \
    --arg ts "$TIMESTAMP" \
    --arg prompt "$RAW_COMMAND" \
    --arg project "$PROJECT" \
    --arg repo "$REPO" \
    --arg wt "$WORKTREE" \
    --arg type "implicit-revert" \
    --argjson files "$REVERTED_FILES_JSON" \
    --argjson session "$SESSION_FILES_JSON" \
    --arg scope "$REVERT_SCOPE" \
    --argjson paths "$REVERT_PATHS_JSON" \
    --argjson repeat_files "$REPEAT_FILES_JSON" \
    --argjson turn_hits "${_turn_hits:-null}" --argjson repeat "$REPEAT" \
    --arg sid "$SESSION_ID" \
    --arg tp "$TRANSCRIPT_PATH" \
    "$RECORD" \
    >> "$HISTORY_FILE" 2>/dev/null
fi

exit 0
