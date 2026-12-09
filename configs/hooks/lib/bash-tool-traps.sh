#!/usr/bin/env bash
# pre-tool-guardian.sh's shell-trap lint. Sourced by that hook, which calls
# gd_traps_check. WARN ONLY: it never denies and never rewrites. What it finds
# is appended to the hook's GD_WAIT_WARN, the pending warning the hook already
# sends as additionalContext when nothing refuses the call, so the command
# runs unchanged with one short line per trap naming the fix.
#
# Each trap gives a silent wrong result that reads like success or "nothing
# found", not an error. Agents kept recording them as per-repository
# memories, the same zsh facts copied from store to store, and a memory in one
# repository never reaches an agent working in another.
#
# Any shell:
#   - `pgrep -f PAT` (also `until ! pgrep -f`, `while pgrep -f`) without a [x]
#     bracket in PAT. The Bash tool's shell carries the whole command line, so
#     PAT always matches that shell: a wait for the process to exit never ends,
#     and a "still running" report is about the agent's own shell. Two waits
#     that never ended were recorded on one day.
#   - a `while read … done < file` (or `… | while read`) loop whose body runs
#     something that reads stdin it was not given: ssh without -n or -f,
#     `gcloud … ssh`, or git, gh or gcloud told to read stdin (see eater
#     below). It takes the rest of the loop's input, and the loop ends after
#     one pass with exit 0: a loop over hosts reaches the first host only.
# Only when the Bash tool's shell is zsh ($CLAUDE_CODE_SHELL, else $SHELL —
# the shell Claude Code picks for the tool), and only in text that zsh itself
# expands: not inside single quotes, a quoted heredoc, or a script handed to
# bash, sh or ssh:
#   - `$name:r`, `:t`, `:h`, `:a`, `:l`, `:u`, `:s`, … unbraced. zsh applies
#     the modifier instead of keeping the colon: `$br:refs/heads/x` becomes
#     "featefs/heads/x" and `$repo:latest` lowercases. Write ${name}:…
#   - `for x in $VAR` (the whole list one bare variable), `set -- $VAR`, and a
#     command given a bare $VAR that this call set to a quoted value with a
#     space in it. zsh does not split an unquoted variable, so the loop runs
#     once and the command gets ONE argument: a commit once received 29 paths
#     as one. Arrays, `${=VAR}`, `$@` and zsh's own array parameters are not
#     flagged, and nothing is when the command turns on SH_WORD_SPLIT or runs
#     `emulate`.
#   - a variable named `path` (`for path in`, `read path`, `path=`), which zsh
#     ties to $PATH: assigning it replaces the command search path.
#
# Decision (2026-12-08): warn under zsh rather than switch the Bash tool to
# bash; the switch changes PATH, rc files and zoxide for every session.
#
# Not seen: a script the command runs by file name; a $VAR assigned in an
# earlier call, or from a command substitution (replayed, such values were
# nearly always one path, hash or port); a command substitution inside a
# double-quoted string (skipped whole, so a quoted heredoc in
# `-m "$(cat <<'EOF' …)"` is never read as code); a script given to eval,
# whose variables the outer shell has usually expanded already.
#
# Cost: the bash tests below fork nothing. awk runs only when one of them
# matches, which is when the command names pgrep, a while-read loop with a
# stdin reader, or (under zsh) a shape the zsh checks read.

# ─── The lint (awk; one program, no single quote in it: "\047") ──────
# Prints one line per distinct trap. Reads the command as shell: quotes,
# escapes, comments, heredocs, statements, and nested `bash -c` / `ssh host` /
# `eval` scripts, each at its own depth with its own zsh flag.
# shellcheck disable=SC2016  # awk source: its $fields are awk's, not the shell's
GD_TRAPS_AWK='
function hit(key, msg) { if (!(key in HIT)) { HIT[key] = 1; NH++; HMSG[NH] = msg } }
function tstart(d) { if (!INTOK[d]) { INTOK[d] = 1; TOKV[d] = ""; TOKQ[d] = 0; TOKW[d] = 0; TOKS[d] = 0 } }
# qstart — a quote or a backslash: the token is quoted, and if it starts here,
# so is its first character (a quoted "<" is no redirect).
function qstart(d) { if (!INTOK[d]) { tstart(d); TOKS[d] = 1 }; TOKQ[d] = 1 }
function tflush(d) {
  if (INTOK[d]) { NT[d]++; TV[d, NT[d]] = TOKV[d]; TQ[d, NT[d]] = TOKQ[d]; TS[d, NT[d]] = TOKS[d]; TW[d, NT[d]] = TOKW[d]; INTOK[d] = 0 }
}
# SEPB: the separator before the statement stmt reads; SEPA: the one after it.
function seg(d, sep) { tflush(d); SEPA[d] = sep; if (NT[d] > 0) stmt(d); NT[d] = 0; SEPB[d] = sep }
# A bare, unquoted $NAME or ${NAME} word: its NAME, else "".
function bare_var(d, k,   v) {
  if (TQ[d, k]) return ""
  v = TV[d, k]
  if (v ~ /^\$[A-Za-z_][A-Za-z0-9_]*$/) return substr(v, 2)
  if (v ~ /^\$\{[A-Za-z_][A-Za-z0-9_]*\}$/) return substr(v, 3, length(v) - 3)
  return ""
}
# A variable zsh would NOT hand over as one word: an array this call made, or
# one of the array parameters zsh defines.
function splits_anyway(d, name) {
  return ((d SUBSEP name) in ARR) || name ~ /^(argv|path|fpath|cdpath|manpath|mailpath|module_path|pipestatus|signals|psvar|watch|fignore|historychars)$/
}
function zsh_mod(d, s,   m, L, nm) {
  if (!Z[d]) return
  if (match(s, /^\$[A-Za-z_][A-Za-z0-9_]*:([aAcehlqQPrstu]|gs)/)) {
    m = substr(s, 1, RLENGTH); L = substr(m, index(m, ":") + 1); nm = substr(m, 2, index(m, ":") - 2)
    hit("mod " m, "zsh reads " m " as $" nm " with the :" L " modifier (:r drops an extension, :t keeps the last path part, :l lowercases), not as the value followed by \":" L "\"; write ${" nm "}:" L " to keep the colon.")
  }
}
function is_shell(w) { return (w == "bash" || w == "sh" || w == "zsh" || w == "dash" || w == "ksh") }
# eater — what in this statement reads stdin it was not given: ssh without
# -n or -f, `gcloud … ssh`, or git, gh or gcloud told to read it (`-`, --stdin,
# `-F -`, `--input -`, `--data-file=-`, `git apply` or `git am` with no file,
# `gh secret set` or `gh variable set` with no value). Measured 2026-12-08 in a
# three-line `while read` loop: ssh ended it after one line, and so did
# `git hash-object --stdin`; git fetch, ls-remote, commit and push (to a local
# remote), gh api, pr view, pr list, and gcloud config list ran all three. So
# an ordinary git, gh or gcloud call is no trap, and is not flagged.
function eater(d, k, n, cmd,   j, v, sub_, args, want) {
  if (cmd == "ssh") {
    for (j = k + 1; j <= n; j++) {
      v = TV[d, j]
      if (v ~ /^-[BbcDEeFIiJLlmOopQRSWw]$/) { j++; continue }
      if (v !~ /^-/) break
      if (v ~ /^-[A-Za-z]+$/ && v ~ /[nf]/) return ""
    }
    return "ssh"
  }
  if (cmd != "git" && cmd != "gh" && cmd != "gcloud") return ""
  sub_ = ""; args = 0; want = ""
  for (j = k + 1; j <= n; j++) {
    v = TV[d, j]
    if (cmd == "git" && sub_ == "" && (v == "-C" || v == "-c" || v == "--git-dir" || v == "--work-tree")) { j++; continue }
    if (v == "-" || v == "--stdin" || v ~ /=-$/) return cmd " " v
    if ((v == "-F" || v == "--file" || v == "--body-file" || v == "--input" || v == "--data-file") && TV[d, j + 1] == "-") return cmd " " v " -"
    if (cmd == "gcloud" && v == "ssh") return "gcloud ssh"
    if (v ~ /^-/) { if (v == "--body" || v == "-b" || v == "--env-file" || v == "-f") want = "given"; continue }
    if (v ~ /^[0-9]*[<>]/) break
    if (sub_ == "") { sub_ = v; continue }
    if (cmd == "gh" && (sub_ == "secret" || sub_ == "variable") && args == 0 && v == "set") { want = "value"; args++; continue }
    args++
  }
  if (cmd == "git" && (sub_ == "apply" || sub_ == "am") && args == 0) return "git " sub_
  if (want == "value") return "gh " sub_ " set"
  return ""
}
function stmt(d,   n, k, w, j, v, f, name, cmd, hasf, pat, sub_, inloop) {
  n = NT[d]; k = 1
  # A pgrep -f piped straight into grep -v drops its own shell (that line
  # holds the word grep -v names), so only an unfiltered one is reported.
  if (PEND[d] != "") {
    if (!(SEPB[d] == "|" && TV[d, 1] == "grep" && TV[d, 2] ~ /^-[A-Za-z]*v/)) hit("pgrep", PEND[d])
    PEND[d] = ""
  }
  # Leading assignments: remember which names got a multi-word value.
  while (k <= n && TV[d, k] ~ /^[A-Za-z_][A-Za-z0-9_]*=/) { note_assign(d, k); k++ }
  if (k > n) return
  while (k <= n) {
    w = TV[d, k]
    if (w == "until" || w == "while") {
      f = ++LD[d]; LW[d, f] = 0; LE[d, f] = ""; LP[d, f] = (SEPB[d] == "|")
      k++
      while (k <= n && (TV[d, k] == "!" || TV[d, k] ~ /^[A-Za-z_][A-Za-z0-9_]*=/)) k++
      if (k <= n && TV[d, k] == "read") {
        LW[d, f] = 1
        for (j = k + 1; j <= n; j++) if (TV[d, j] ~ /^-[A-Za-z]*u/) LW[d, f] = 0
      }
      continue
    }
    if (w == "for" || w == "select") {
      f = ++LD[d]; LW[d, f] = 0; LE[d, f] = ""; LP[d, f] = 0
      if (Z[d] && TV[d, k + 1] == "path")
        hit("path", "zsh ties a variable named path to $PATH, so this loop replaces the command search path; name it p or file.")
      # Only a list that is one bare variable: `for c in $base $(…)` names its
      # items, so $base holds one. A substitution cuts the statement there.
      name = (TV[d, k + 2] == "in" && n == k + 3 && SEPA[d] != "$(" && SEPA[d] != "`") ? bare_var(d, k + 3) : ""
      if (Z[d] && !NOSPLIT && name != "" && !splits_anyway(d, name))
        hit("for " name, "zsh does not split an unquoted variable, so for ... in $" name " runs ONCE with the whole value; use ${=" name "} (zsh), an array, or a while IFS= read -r loop.")
      return
    }
    if (w == "done") { close_loop(d, k, n); return }
    if (w == "!" || w == "if" || w == "then" || w == "else" || w == "elif" || w == "do" || w == "time" || w == "{" || w == "}" || w == "fi" || w == "esac") { k++; continue }
    break
  }
  if (k > n) return
  # Prefixes that run the rest of the statement.
  while (k <= n) {
    w = TV[d, k]; sub(/.*\//, "", w)
    if (w == "timeout") { k++; while (k <= n && TV[d, k] ~ /^-/) k++; k++; continue }
    if (w in PFX) {
      for (k++; k <= n; k++) {
        v = TV[d, k]
        if (index(PFX[w], " " v " ") > 0) { k++; continue }
        if (v ~ /^-/ || v ~ /^[A-Za-z_][A-Za-z0-9_]*=/) continue
        break
      }
      continue
    }
    break
  }
  if (k > n) return
  cmd = TV[d, k]; sub(/.*\//, "", cmd)
  if (cmd == "local" || cmd == "export" || cmd == "typeset" || cmd == "declare" || cmd == "readonly" || cmd == "integer") {
    for (j = k + 1; j <= n; j++) {
      if (TV[d, j] ~ /^-[A-Za-z]*[aA]/) ARRFLAG = 1
      if (TV[d, j] ~ /^[A-Za-z_][A-Za-z0-9_]*(=|$)/) { if (ARRFLAG) { v = TV[d, j]; sub(/=.*/, "", v); ARR[d, v] = 1 } else note_assign(d, j) }
    }
    ARRFLAG = 0
    return
  }
  if (cmd == "read") {
    for (j = k + 1; j <= n; j++) {
      if (TV[d, j] ~ /^-[A-Za-z]*[aA]$/ && j < n) { ARR[d, TV[d, j + 1]] = 1; j++; continue }
      if (TV[d, j] ~ /^-[dtnNupk]$/) { j++; continue }
      if (Z[d] && TV[d, j] == "path" && !TQ[d, j])
        hit("path", "zsh ties a variable named path to $PATH, so read path replaces the command search path; name it p or file.")
    }
  }
  if (cmd == "pgrep") {
    hasf = 0; pat = ""
    for (j = k + 1; j <= n; j++) {
      v = TV[d, j]
      if (v == "--full" || (v ~ /^-[A-Za-z]+$/ && v ~ /f/)) { hasf = 1; continue }
      if (v ~ /^-[dgGPstuUF]$/ || v == "--ns" || v == "--nslist" || v == "--signal" || v == "--pidfile") { j++; continue }
      if (v ~ /^-/) continue
      if (v ~ /^[0-9]*[<>]/) break
      pat = v; break
    }
    if (hasf && pat != "" && index(pat, "[") == 0 && index(pat, "$") == 0)
      PEND[d] = ("pgrep -f " pat " also matches the shell running this command (its command line holds the pattern), so it always finds a process and an until ! pgrep -f wait never ends; bracket one character, pgrep -f \"" bracket(pat) "\", or wait on a PID.")
  }
  if (Z[d] && cmd == "set" && TV[d, k + 1] == "--" && !NOSPLIT)
    for (j = k + 2; j <= n; j++) {
      name = bare_var(d, j)
      if (name != "" && !splits_anyway(d, name))
        hit("set " name, "zsh does not split an unquoted variable, so set -- $" name " sets ONE argument holding the whole value; use set -- ${=" name "}.")
    }
  # A bare $NAME argument whose value this call made multi-word.
  if (Z[d] && !NOSPLIT && cmd !~ /^(echo|print|printf|cd|pushd|test|\[|\[\[|set|return|exit|local|export|unset|eval|let|read)$/)
    for (j = k + 1; j <= n; j++) {
      name = bare_var(d, j)
      if (name != "" && ((d SUBSEP name) in MULTI) && !splits_anyway(d, name))
        hit("arg " name, "zsh does not split an unquoted variable, so " cmd " gets $" name " as ONE argument; use ${=" name "} (zsh) or an array.")
    }
  # Something in a while-read loop body that reads the loop stdin.
  inloop = 0
  for (f = 1; f <= LD[d]; f++) if (LW[d, f]) inloop = 1
  if (inloop && SEPB[d] != "|" && !redirected(d, k + 1, n)) {
    sub_ = eater(d, k, n, cmd)
    if (sub_ != "")
      for (f = 1; f <= LD[d]; f++) if (LW[d, f] && LE[d, f] == "") LE[d, f] = sub_
  }
  # Nested scripts, read at their own depth.
  if (is_shell(cmd)) {
    for (j = k + 1; j <= n; j++) {
      v = TV[d, j]
      if (v == "-c" || (v ~ /^-[A-Za-z]+$/ && index(v, "c") > 0)) { if (j < n) scan(TV[d, j + 1], d + 1, cmd == "zsh"); return }
      if (v == "-o" || v == "+o" || v == "-O" || v == "+O" || v == "--rcfile" || v == "--init-file") { j++; continue }
      if (v ~ /^[-+]/ || v ~ /^[0-9]*[<>]/) continue
      return
    }
    STDIN_SH[d] = (cmd == "zsh") ? 2 : 1
    return
  }
  if (cmd == "ssh") {
    for (j = k + 1; j <= n; j++) {
      v = TV[d, j]
      if (v ~ /^-[BbcDEeFIiJLlmOopQRSWw]$/) { j++; continue }
      if (v ~ /^-/) continue
      break
    }
    if (j >= n) { STDIN_SH[d] = 1; return }
    v = TV[d, j + 1]
    for (j += 2; j <= n; j++) v = v " " TV[d, j]
    scan(v, d + 1, 0)
    return
  }
  if (cmd == "eval" && k < n) {
    v = TV[d, k + 1]
    for (j = k + 2; j <= n; j++) v = v " " TV[d, j]
    scan(v, d + 1, 0)
  }
}
function note_assign(d, k,   v) {
  v = TV[d, k]; sub(/=.*/, "", v)
  if (TW[d, k]) MULTI[d, v] = 1
  if (Z[d] && v == "path" && TV[d, k] ~ /=/)
    hit("path", "zsh ties a variable named path to $PATH, so path=... replaces the command search path; name it p or file.")
}
# Does this statement give the command its own stdin (`< f`, `<<`, `<<<`)?
function redirected(d, a, n,   j, v) {
  for (j = a; j <= n; j++) {
    v = TV[d, j]
    if (TS[d, j]) continue
    if (v ~ /^0?</ && v !~ /^<\(/ && v !~ /^<&[0-9]/ && v !~ /^<>/) return 1
  }
  return 0
}
function close_loop(d, k, n,   f) {
  f = LD[d]
  if (f < 1) return
  LD[d]--
  if (LW[d, f] && LE[d, f] != "" && (LP[d, f] || redirected(d, k + 1, n)))
    hit("loop " LE[d, f], LE[d, f] " inside a while read loop reads the rest of the loop\047s input, so the loop ends after one pass with no error; give it </dev/null" ((LE[d, f] == "ssh") ? " or ssh -n" : "") ".")
}
function bracket(p,   c) {
  c = substr(p, 1, 1)
  if (c ~ /[A-Za-z0-9_]/) return "[" c "]" substr(p, 2)
  return "[x]..."
}
# scan — read one script. z: zsh expands it. Depth d keeps its tokens, loops
# and heredocs apart from those of the script around it.
function scan(text, d, z,   n, i, c, q, nc, e, line, h, qc, word, strip, j, body, sh, depth, v) {
  if (d > 6) return
  Z[d] = z
  NT[d] = 0; INTOK[d] = 0; TOKV[d] = ""; LD[d] = 0; HDN[d] = 0; STDIN_SH[d] = 0; SEPB[d] = ""; PEND[d] = ""
  n = length(text); i = 1; q = ""
  while (i <= n) {
    c = substr(text, i, 1)
    if (q == "\047") {
      e = index(substr(text, i), "\047")
      if (e == 0) { TOKV[d] = TOKV[d] substr(text, i); i = n + 1; continue }
      if (index(substr(text, i, e - 1), " ") || index(substr(text, i, e - 1), "\t") || index(substr(text, i, e - 1), "\n")) TOKW[d] = 1
      TOKV[d] = TOKV[d] substr(text, i, e - 1); i += e; q = ""; continue
    }
    if (q == "\"") {
      if (c == "\\" && i < n) {
        nc = substr(text, i + 1, 1)
        if (nc == "\\" || nc == "\"" || nc == "$" || nc == "`") { TOKV[d] = TOKV[d] nc; i += 2; continue }
      }
      if (c == "$" && substr(text, i + 1, 1) == "(") {
        # A command substitution inside the string: skipped whole. A quoted
        # heredoc in it is data, and prose in a commit message is not code.
        depth = 1; i += 2
        while (i <= n && depth > 0) { c = substr(text, i, 1); if (c == "(") depth++; else if (c == ")") depth--; i++ }
        TOKV[d] = TOKV[d] "$(...)"; continue
      }
      if (c == "$") zsh_mod(d, substr(text, i, 64))
      if (c == "\"") q = ""; else { TOKV[d] = TOKV[d] c; if (c == " " || c == "\t" || c == "\n") TOKW[d] = 1 }
      i++; continue
    }
    if (c == "\\") {
      if (i < n && substr(text, i + 1, 1) == "\n") { i += 2; continue }
      qstart(d); if (i < n) TOKV[d] = TOKV[d] substr(text, i + 1, 1); i += 2; continue
    }
    if (c == "\047" || c == "\"") { qstart(d); q = c; i++; continue }
    if (c == " " || c == "\t") { tflush(d); i++; continue }
    if (c == "#" && !INTOK[d]) { while (i <= n && substr(text, i, 1) != "\n") i++; continue }
    if (c == "\n") {
      seg(d, "\n"); i++
      for (h = 1; h <= HDN[d]; h++) {
        body = ""
        while (i <= n) {
          e = index(substr(text, i), "\n")
          line = (e > 0) ? substr(text, i, e - 1) : substr(text, i)
          i = (e > 0) ? i + e : n + 1
          if (HDS[d, h]) sub(/^\t+/, "", line)
          if (line == HDD[d, h]) break
          body = body line "\n"
          # zsh expands an unquoted heredoc body, modifiers included.
          if (!HDQ[d, h] && Z[d]) for (j = 1; j <= length(line); j++) if (substr(line, j, 1) == "$" && substr(line, j - 1, 1) != "\\") zsh_mod(d, substr(line, j, 64))
        }
        # A heredoc is data unless a shell or ssh on its line reads its script
        # from stdin. Only zsh itself, never bash or a remote shell, gets the
        # zsh checks.
        if (STDIN_SH[d]) { sh = STDIN_SH[d]; scan(body, d + 1, sh == 2) }
      }
      HDN[d] = 0; STDIN_SH[d] = 0
      continue
    }
    # A command substitution is read as statements of its own. What it
    # assigns is not counted as multi-word: replayed, nearly every such
    # value was one path, hash or port.
    if (c == "$" && substr(text, i + 1, 1) == "(") { seg(d, "$("); i += 2; continue }
    if (c == "`") { seg(d, "`"); i++; continue }
    if (c == "<" && substr(text, i + 1, 1) == "(") { tflush(d); NT[d]++; TV[d, NT[d]] = "<("; TQ[d, NT[d]] = 0; TS[d, NT[d]] = 0; TW[d, NT[d]] = 0; seg(d, "("); i += 2; continue }
    if (c == "(") {
      if (INTOK[d] && TOKV[d] ~ /^[A-Za-z_][A-Za-z0-9_]*=$/) { v = TOKV[d]; sub(/=$/, "", v); ARR[d, v] = 1 }
      seg(d, "("); i++; continue
    }
    if (c == ")") { seg(d, ")"); i++; continue }
    if (c == ";") { seg(d, ";"); i++; continue }
    if (c == "|") { if (substr(text, i + 1, 1) == "|") { seg(d, "||"); i += 2 } else { seg(d, "|"); i++; if (substr(text, i, 1) == "&") i++ }; continue }
    if (c == "&") {
      if ((i > 1 && (substr(text, i - 1, 1) == ">" || substr(text, i - 1, 1) == "<")) || substr(text, i + 1, 1) == ">") {
        tstart(d); TOKV[d] = TOKV[d] c; i++; continue
      }
      if (substr(text, i + 1, 1) == "&") { seg(d, "&&"); i += 2; continue }
      seg(d, "&"); i++; continue
    }
    if (c == "<" && substr(text, i, 3) == "<<<") { tflush(d); tstart(d); TOKV[d] = "<<<"; tflush(d); i += 3; continue }
    if (c == "<" && substr(text, i, 2) == "<<") {
      tflush(d); NT[d]++; TV[d, NT[d]] = "<<"; TQ[d, NT[d]] = 0; TS[d, NT[d]] = 0; TW[d, NT[d]] = 0
      j = i + 2; strip = 0
      if (substr(text, j, 1) == "-") { strip = 1; j++ }
      while (substr(text, j, 1) == " " || substr(text, j, 1) == "\t") j++
      qc = substr(text, j, 1); if (qc == "\047" || qc == "\"" || qc == "\\") j++; else qc = ""
      word = ""
      while (j <= n && substr(text, j, 1) ~ /[A-Za-z0-9_]/) { word = word substr(text, j, 1); j++ }
      if (qc != "" && qc != "\\" && substr(text, j, 1) == qc) j++
      if (word != "") { HDN[d]++; HDD[d, HDN[d]] = word; HDS[d, HDN[d]] = strip; HDQ[d, HDN[d]] = (qc != "") }
      i = j; continue
    }
    if (c == "$") zsh_mod(d, substr(text, i, 64))
    tstart(d); TOKV[d] = TOKV[d] c; i++
  }
  seg(d, "")
  if (PEND[d] != "") { hit("pgrep", PEND[d]); PEND[d] = "" }
}
BEGIN {
  PFX["nice"] = " -n --adjustment "; PFX["nohup"] = " "; PFX["command"] = " "; PFX["builtin"] = " "
  PFX["sudo"] = " -u -g -h -p -C -D -r -t -U "; PFX["env"] = " -u -C -S --unset --chdir "
  PFX["stdbuf"] = " -i -o -e "; PFX["ionice"] = " -c -n -p -P -u "; PFX["exec"] = " -a "; PFX["xargs"] = " -I -n -P -d -L -s -E -a "
}
{ cmd = (NR == 1) ? $0 : cmd RS $0 }
END {
  # A command that turns word splitting on (or emulates sh/bash) splits.
  NOSPLIT = (cmd ~ /[Ss][Hh]_?[Ww][Oo][Rr][Dd]_?[Ss][Pp][Ll][Ii][Tt]/ || cmd ~ /(^|[^A-Za-z_])emulate[ \t]/)
  scan(cmd, 1, ENVIRON["GD_TRAPS_ZSH"] == "1")
  for (i = 1; i <= NH && i <= 6; i++) print HMSG[i]
}'

# gd_traps_check — append a note for each trap in $COMMAND to GD_WAIT_WARN.
# Never denies, never exits: a lint that refused correct code would be one
# agents learn to route around.
gd_traps_check() {
  local sh zsh=0 found re assign
  sh=${CLAUDE_CODE_SHELL:-${SHELL:-}}
  [[ "${sh##*/}" == *zsh* ]] && zsh=1
  re='\$[A-Za-z_][A-Za-z0-9_]*:([aAcehlqQPrstu]|gs)'
  # An assignment this call makes, read by the multi-word argument check.
  assign='[A-Za-z0-9_]=["'\''$`]'
  # The fast path: one arm per family the awk reads, each a superset of what
  # it can flag there, so skipping the awk never skips a trap.
  if ! [[ "$COMMAND" == *pgrep* ]] \
     && ! [[ "$COMMAND" == *while*read* && ( "$COMMAND" == *ssh* || "$COMMAND" == *git* || "$COMMAND" == *gh\ * || "$COMMAND" == *gcloud* ) ]] \
     && ! { (( zsh )) && { [[ "$COMMAND" =~ $re ]] || [[ "$COMMAND" == *path* ]] \
            || [[ "$COMMAND" == *for*in*'$'* || "$COMMAND" == *'set --'*'$'* ]] \
            || [[ "$COMMAND" =~ $assign ]]; }; }; then
    return 0
  fi
  found=$(printf '%s' "$COMMAND" | GD_TRAPS_ZSH="$zsh" LC_ALL=C awk 'BEGIN { RS = "\001" } '"$GD_TRAPS_AWK" 2>/dev/null || true)
  [[ -n "$found" ]] || return 0
  found="pre-tool-guardian, shell traps (a warning; the command runs unchanged):"$'\n'"$found"
  GD_WAIT_WARN="${GD_WAIT_WARN:+$GD_WAIT_WARN$'\n'}$found"
  return 0
}
