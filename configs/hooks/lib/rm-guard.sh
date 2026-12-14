#!/usr/bin/env bash
# pre-tool-guardian.sh's two recursive-delete rules: the catastrophic-path
# refusal and the unresolved-target rewrite. Sourced by that hook, which calls
# gd_rm_check. They moved here when the hook sat at 1,496 of its 1,500 lines
# (test_conventions.py), with the force-push walk (force-push-walk.sh). They
# read the hook's COMMAND and answer through its gd_deny and gd_rewrite, both
# of which exit. A reason quotes GD_CMD, the hook's clipped copy of the
# command, never COMMAND itself.
#
# The hook fails closed without this file: a command with an rm word is
# refused, because no delete in it can be checked. So is one when this file
# defines no gd_rm_check (an empty or stale copy).

# ─── Catastrophic rm -rf on system/home directories ──────────────────
# Block rm with both -r and -f flags targeting /, ~, $HOME, or critical system paths.
# Handles any flag order: -rf, -fr, -r -f, -f -r, -rfi, etc.
# Root (/) matched with word-boundary-aware pattern: space+slash+(space|end|star)
# `~` needs its own anchoring, NOT the trailing \b the other alternatives use:
# \b requires a word/non-word transition, and `~` is itself a non-word char, so
# `~\b` could never match `~` or `~/...` (it only matched nonsense like `~abc`)
# — i.e. `rm -rf ~` sailed straight through. Anchor it as a home reference
# instead: start/space/`=` before it, and after the optional ~user part `/`,
# whitespace, the end, or a redirect or `)` glued on (`~>/dev/null` and
# `(rm -rf ~)` passed until 2026-11-17). That still lets a trailing-tilde
# backup file through (`rm -rf /tmp/file~`), which is not a home reference.
DANGEROUS_TILDE='(^|[[:space:]]|=)~[a-zA-Z0-9._-]*(/|[[:space:]]|$|[<>)])'
DANGEROUS_NAMED_PATHS="($DANGEROUS_TILDE|\\\$[{]?HOME\\b|(/home|/etc|/usr|/var|/sys|/proc|/boot)\\b)"  # [{]?: ${HOME} too
DANGEROUS_ROOT='(^|[[:space:]])/([[:space:]]|$|\*)'
# rm_scan_flags <statement> — sets RM_RECURSIVE / RM_FORCE from the OPTION
# tokens of an rm statement, never from its operands.
#
# The rule used to be two greps over the whole statement for `-[a-zA-Z]*r` and
# `-[a-zA-Z]*f`, so any hyphen inside a FILENAME supplied the flags. Reproduced
# 2026-09-07: `rm -f <path under /home>/.radar-write-probe` was blocked as a
# catastrophic recursive delete, with no `-r` in the command at all — the `-wr`
# of the basename matched. That is a large share of ordinary cleanup.
#
# It is the over-blocking mirror of the under-blocking fixed on 2026-09-05, and
# one root cause serves both: the guard matched command TEXT instead of
# classifying tokens. A token supplies flags only when it STARTS with `-`, and
# after a `--` nothing does. GNU rm permutes its arguments, so an option may
# legitimately follow an operand — what an operand may never do is BE one.
# Both read the text after the FIRST word rm. They read it after the LAST one
# until 2026-11-17, so `rm -rf / rm` had no flags and was let through.
#
# The word rm is not glued to a letter, digit, underscore or hyphen. The
# hyphen joined that set on 2026-12-08: before, a branch name such as
# `fix/x-rm-first-word` held the word, its `-first-word` read as -r and -f,
# and beside a home path the statement was refused as a recursive delete (hit
# live while landing #249; the branch was renamed to get past it). No shell
# runs a word glued to a hyphen as rm: `x-rm` and `rm-x` are other commands,
# and every way to run rm itself (`rm`, `\rm`, `/bin/rm`, `(rm`, `"rm"`, a
# backtick, after ; | & or a space) still puts another character before it.
RM_WORD='(^|[^A-Za-z0-9_-])rm([^A-Za-z0-9_-]|$)'
RM_AFTER_RE="${RM_WORD}(.*)"
# rm_after_first <statement> — sets RM_AFTER to the text after the first word
# rm, or to nothing. A variable, not output: as $( … ) it forked a subshell
# three times per rm statement, and `${1#*"$match"}` was quadratic in where
# the word sat. 800 short deletes in one command took 9.7 s (2026-11-26).
rm_after_first() { RM_AFTER=""; [[ "$1" =~ $RM_AFTER_RE ]] && RM_AFTER=${BASH_REMATCH[3]}; return 0; }
# rm_split <text> — sets RM_TOKS to its words, split on spaces, tabs and
# newlines, never globbed: what `tr ' \t' '\n\n'` and a read loop gave, with
# no fork. Read it as ${RM_TOKS[@]+"${RM_TOKS[@]}"}: bash 3.2 calls an empty
# array unbound under set -u.
rm_split() { local IFS=$' \t\n'; RM_TOKS=(); read -r -d '' -a RM_TOKS <<< "$1"; return 0; }
RM_RECURSIVE=false
RM_FORCE=false
rm_scan_flags() {
  local tok end_opts=false
  RM_RECURSIVE=false
  RM_FORCE=false
  rm_after_first "$1"
  rm_split "$RM_AFTER"
  for tok in ${RM_TOKS[@]+"${RM_TOKS[@]}"}; do
    if [[ "$tok" == "--" ]]; then end_opts=true; continue; fi
    $end_opts && continue
    case "$tok" in
      --recursive|--recursive=*) RM_RECURSIVE=true ;;
      --force|--force=*)         RM_FORCE=true ;;
      --*)                       : ;;
      -?*)
        if [[ "$tok" == *r* ]]; then RM_RECURSIVE=true; fi
        if [[ "$tok" == *f* ]]; then RM_FORCE=true; fi
        ;;
    esac
  done
  return 0
}

# Proven-deep operands are exempt (rm-targets.sh says why); no lib, no exemption.
# shellcheck source=SCRIPTDIR/rm-targets.sh
source "$(dirname "${BASH_SOURCE[0]}")/rm-targets.sh" 2>/dev/null \
  || rm_all_operands_deep() { return 1; }

# gd_rm_catastrophic — refuse a recursive force delete whose statement names
# a protected path, unless rm_all_operands_deep proves every operand deep.
gd_rm_catastrophic() {
  local rf=() hits=""
  CATASTROPHIC_RM=false
  while IFS= read -r _stmt; do
    [[ -z "$_stmt" ]] && continue
    rm_scan_flags "$_stmt"
    $RM_RECURSIVE || continue
    $RM_FORCE || continue
    rf[${#rf[@]}]=$_stmt
  done <<< "$RM_STATEMENTS"
  # One grep over every recursive force delete, in order, not two forks per
  # statement: a command of many such deletes stays inside the hook's timeout.
  # An array, since a string grown by += is copied whole each time.
  (( ${#rf[@]} )) && hits=$(printf '%s\n' "${rf[@]}" | grep -E "$DANGEROUS_NAMED_PATHS|$DANGEROUS_ROOT" || true)
  while IFS= read -r _stmt; do
    [[ -z "$_stmt" ]] && continue
    rm_all_operands_deep "$_stmt" && continue
    CATASTROPHIC_RM=true
    break
  done <<< "$hits"
  if [[ "$CATASTROPHIC_RM" == true ]]; then
    gd_deny "Catastrophic rm -rf blocked on system/home directory. ${RM_SHALLOW:+Target: $RM_SHALLOW. }Refused: /, a home directory or a directory directly inside one (two levels for a dot-directory such as ~/.claude), and /etc, /usr, /var, /sys, /proc, /boot. Not refused: a literal path two levels below a home directory, or under /tmp or /var/tmp. If this target really must go, it is the owner's to run in their own terminal. Command: $GD_CMD"
  fi
}

# ─── Recursive delete on a target the guardian cannot resolve ─────────
#
# The rule above matches the TEXT of the target, which is what a human types
# and not what an agent writes. Measured 2026-09-05: a recursive delete against
# $BUILD_DIR/, "$BUILD_DIR"/, ${OUT}/, $OUT/*, $(pwd)/* or a bare glob was
# ALLOWED by both guardians while every spelled-out form was blocked.
#
# What makes it dangerous is the shell lifecycle, not the regex. Each Bash tool
# call is a fresh shell, so a variable assigned in an earlier call is unset in
# this one and the target expands to the filesystem root — the very string the
# rule above exists to stop. GNU rm's --preserve-root does not save it either,
# because the expanded argument is root-plus-star rather than root.
#
# Two answers, because the two shapes differ in whether anything can be made
# safe:
#   a name  → rewrite $NAME to ${NAME:?...}. A set variable runs unchanged; an
#             unset one aborts naming itself. A correct command pays nothing.
#   no name → refuse. $(...) and a bare glob are decided at run time and there
#             is nothing to make required.
#
# Ordering matters: this runs AFTER the catastrophic-path block, so $HOME and
# the named system paths stay blocked rather than being rewritten into a
# "required" variable that is always set.
RM_VAR_HEAD='^[$][{]?([A-Za-z_][A-Za-z0-9_]*)'
gd_rm_unresolved() {
  # sed below works line by line. An apostrophe in a later line (even a
  # heredoc body) used to flip its verdict on the very first command.
  # A leading rm is unquoted by construction. Conversely a single literal
  # echo argument is data, provided no later line mentions another rm.
  # Do not extend that exemption to interpreters or compound commands.
  local direct='^[[:blank:]]*(/usr/bin/|/bin/)?rm[[:blank:]]'
  local literal="^[[:blank:]]*echo[[:blank:]]+'[^']*'[[:blank:]]*$"
  if [[ "$RM_STATEMENTS" != *$'\n'* && "$RM_STATEMENTS" =~ $literal &&
        "$COMMAND" == "$RM_STATEMENTS"$'\n'* ]]; then
    return 0
  fi
  if [[ ! "$COMMAND" =~ $direct ]]; then
    # A delete written inside a single-quoted string is text, not a command, and
    # rewriting it would corrupt the string. Count the quotes that open before the
    # first rm; an odd number means we are inside one.
    _pre_rm=$(printf '%s' "$COMMAND" | sed -E 's/(^|[^A-Za-z0-9_-])rm([^A-Za-z0-9_-].*)?$/\1rm/')
    _quotes=$(printf '%s' "$_pre_rm" | tr -cd "'" | wc -c | tr -d ' ')
    (( _quotes % 2 == 0 )) || return 0
  fi
  # Shell-owned names are always set, so requiring them proves nothing. $HOME
  # is on this list and is also blocked outright above; that block wins.
  _SHELL_OWNED=" HOME PWD OLDPWD TMPDIR XDG_RUNTIME_DIR CLAUDE_PROJECT_DIR "
  _unresolved_var=""
  _refuse_reason=""

  while IFS= read -r _stmt; do
    [[ -z "$_stmt" ]] && continue
    [[ -n "$_unresolved_var" || -n "$_refuse_reason" ]] && break
    rm_scan_flags "$_stmt"
    $RM_RECURSIVE || continue
    $RM_FORCE || continue

    # Everything after the rm, minus its flags, is a candidate target.
    rm_after_first "$_stmt"
    rm_split "$RM_AFTER"
    for _tok in ${RM_TOKS[@]+"${RM_TOKS[@]}"}; do
      case "$_tok" in -*) continue ;; esac
      _bare=${_tok//\"/}

      # No name to require: the value appears at run time.
      case "$_bare" in
        *'$('*|*'`'*)
          _refuse_reason="a command substitution decides the target at run time"
          break ;;
      esac
      case "$_bare" in
        '*'|'./'*'*'|'./*'|'.'|'./')
          _refuse_reason="a bare glob resolves against whatever the working directory happens to be"
          break ;;
      esac

      # $NAME or ${NAME} at the head of the target, read in bash: a sed per
      # word was a fork per word.
      [[ "$_bare" =~ $RM_VAR_HEAD ]] || continue
      _var=${BASH_REMATCH[1]}
      [[ "$_SHELL_OWNED" == *" $_var "* ]] && continue
      # Assigned in this same command, so this shell will have it. Once
      # found, the name joins the list above: one grep per name, not per word.
      if grep -qE "(^|[[:space:];&|(])(export[[:space:]]+)?${_var}=" <<< "$COMMAND"; then
        _SHELL_OWNED="$_SHELL_OWNED$_var "
        continue
      fi
      _unresolved_var="$_var"
      break
    done
  done <<< "$RM_STATEMENTS"

  if [[ -n "$_refuse_reason" ]]; then
    gd_deny "Recursive delete refused: ${_refuse_reason}. Name the directory explicitly, or run it manually after checking what it expands to. Command: $GD_CMD"
  fi

  if [[ -n "$_unresolved_var" ]]; then
    _guard_msg="pre-tool-guardian: refusing a recursive delete on unset ${_unresolved_var}"
    _SAFE_RM=${COMMAND//\$\{${_unresolved_var}\}/\$\{${_unresolved_var}:?${_guard_msg}\}}
    _SAFE_RM=${_SAFE_RM//\$${_unresolved_var}/\$\{${_unresolved_var}:?${_guard_msg}\}}
    gd_rewrite "$_SAFE_RM" "pre-tool-guardian rewrote \$${_unresolved_var} to \${${_unresolved_var}:?…} in a recursive delete: each Bash call is a fresh shell, so a variable set in an earlier call is unset here and the target would expand to the filesystem root. The command runs unchanged when the variable is set."
  fi
  return 0
}

# gd_rm_check — both rules, in that order; it returns when neither fires.
# Split into statements first, and require ONE statement to meet every
# condition. Per-line greps blocked `SRC=/home/me; rm -rf /tmp/x` for a home
# path on the same line, and combined `rm -r a` and `rm -f /home/b` from two
# statements into a block neither earned. `tr`, not sed \n: BSD sed rejects it.
gd_rm_check() {
  RM_STATEMENTS=$(printf '%s' "$COMMAND" | tr ';|&' '\n\n\n' | grep -E "$RM_WORD" || true)
  gd_rm_catastrophic
  gd_rm_unresolved
}
