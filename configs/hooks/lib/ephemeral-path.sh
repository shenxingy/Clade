#!/usr/bin/env bash
# lib/ephemeral-path.sh — paths a reboot or an OS cleanup deletes, and the
# places they must not be cited or bound. Warn only, in both consumers:
#
#   post-edit-check.sh   a memory file, handoff, STATUS file, .claude/blockers.md,
#                        .claude/skipped.md or decisions.md whose new text cites
#                        such a path as where something lives; a unit or compose
#                        file that binds one (eph_edit_finding)
#   pre-tool-guardian.sh a command that starts a long-lived container, compose
#                        project or systemd unit on one (gd_ephemeral_check)
#
# Why. Across several repositories' agent memories (mined 2026-12-07), at least
# 14 recorded lessons were the same loss: a gate script, measured evidence, an
# approved template or a runtime venv kept only in a session scratchpad, /tmp
# or ~/Library/Caches, then gone after a reboot or a cache purge; once a
# container whose bind mount pointed into a scratchpad did not come back. The
# memories that recorded it cited the dead path, so the next session found
# nothing.
#
# Ephemeral here means: /tmp and /private/tmp (a session scratchpad lives
# there), /var/tmp (systemd-tmpfiles ages it out), the macOS per-user temp dir
# /var/folders, and ~/Library/Caches. A path must name something below the
# root: "never write to /tmp" cites no path. $TMPDIR and other variables are
# not resolved, so `${TMPDIR:-/tmp}/x` is not read as one.
#
# Not covered: `systemd-run` transient units (they end at a reboot like the
# scratchpad does), a Bash command that writes a memory file (post-edit-check
# sees Edit and Write only), and the Codex guardian mirror.

# ─── The matcher ──────────────────────────────────────────────────────
# One awk program, two modes (EPH_MODE):
#   record  each input line that cites an ephemeral path and does not already
#           mark it (ephemeral, temporary, lost, not durable, wipe, purge):
#           "<path>\t<label>\t<line>"
#   bind    each place the text binds one into something long-lived:
#           "<path>\t<label>\t<what binds it>"
# Written for mawk, gawk and BSD awk: no [[:classes:]], no ] inside a bracket,
# and the single quote built with sprintf, so the program can sit in a
# single-quoted string.
# shellcheck disable=SC2016  # awk source: its $fields are awk's, not the shell's
EPH_AWK='
function label(p) {
  if (p ~ /Library\/Caches/) return "an OS cache that macOS purges"
  if (p ~ /\/scratchpad(\/|$)/) return "a session scratchpad"
  if (p ~ /^(\/private)?\/var\/folders\//) return "the macOS per-user temp dir"
  if (p ~ /^(\/private)?\/var\/tmp\//) return "/var/tmp, which is aged out"
  return "/tmp, which a reboot empties"
}
# tidy(m) — a matched token without its boundary character or what ends a
# sentence or a markdown link around it.
function tidy(m,   k) {
  if (substr(m, 1, 1) !~ /[\/~$]/) m = substr(m, 2)
  k = index(m, "]"); if (k > 0) m = substr(m, 1, k - 1)
  sub(/[.*]+$/, "", m)
  return m
}
# scan(s) — every ephemeral path in s, into FOUND[1..n]; returns n.
function scan(s,   n) {
  n = 0
  while (match(s, B "(" TOK ")")) {
    FOUND[++n] = tidy(substr(s, RSTART, RLENGTH))
    s = substr(s, RSTART + RLENGTH)
  }
  return n
}
# The X11 and ICE socket dirs are recreated at every boot, and a GUI container
# binds them on purpose: not a path whose contents are lost.
function is_eph(p) {
  sub(/[.*]+$/, "", p)
  if (p ~ /^\/tmp\/\.(X11|ICE)-unix(\/|$)/) return 0
  return (p ~ ("^(" TOK ")$"))
}
function emit(p, what) {
  if (SEEN[p, what]++) return
  printf "%s\t%s\t%s\n", p, label(p), what
}
function unq(w) { gsub("[\"" Q "]", "", w); return w }
# statement(st) — a docker/podman run or create without --rm, a compose
# project brought up, or a unit file linked or enabled.
function statement(st,   n, W, i, j, k, b, v, F, nf, f, up, rm) {
  n = split(st, W, /[ \t]+/)
  for (i = 1; i <= n; i++) W[i] = unq(W[i])
  for (i = 1; i <= n; i++) {
    b = W[i]; sub(/.*\//, "", b)
    if (b == "docker" || b == "podman") {
      for (j = i + 1; j <= n && W[j] ~ /^-/; j++) ;
      if (W[j] == "container") j++
      if (W[j] == "compose") { compose(W, j, n); return }
      if (W[j] != "run" && W[j] != "create") return
      rm = 0
      for (k = j + 1; k <= n; k++) if (W[k] == "--rm") rm = 1
      if (rm) return
      for (k = j + 1; k <= n; k++) {
        v = ""
        if (W[k] == "-v" || W[k] == "--volume") v = W[k + 1]
        else if (W[k] ~ /^--volume=/) v = substr(W[k], 10)
        if (v != "") { sub(/:.*/, "", v); if (is_eph(v)) emit(v, "a container bind mount (" b " " W[j] " -v)") }
        v = ""
        if (W[k] == "--mount") v = W[k + 1]
        else if (W[k] ~ /^--mount=/) v = substr(W[k], 9)
        if (v != "") {
          nf = split(v, F, ",")
          for (f = 1; f <= nf; f++)
            if (F[f] ~ /^(source|src)=/) { v = F[f]; sub(/^[a-z]+=/, "", v); if (is_eph(v)) emit(v, "a container bind mount (" b " " W[j] " --mount)") }
        }
      }
      return
    }
    if (b ~ /-compose$/) { compose(W, i, n); return }
    if (b == "systemctl") {
      up = 0
      for (k = i + 1; k <= n; k++) {
        if (W[k] == "link" || W[k] == "enable") up = 1
        else if (up && is_eph(W[k])) emit(W[k], "a unit file (systemctl link/enable)")
      }
      return
    }
  }
}
# compose(W, i, n) — a compose project brought up from a file or directory
# that a reboot deletes; its relative bind mounts live there too.
function compose(W, i, n,   k, v, up) {
  up = 0
  for (k = i + 1; k <= n; k++) if (W[k] == "up" || W[k] == "create" || W[k] == "start" || W[k] == "run") up = 1
  if (!up) return
  for (k = i + 1; k <= n; k++) {
    v = ""
    if (W[k] == "-f" || W[k] == "--file" || W[k] == "--project-directory") v = W[k + 1]
    else if (W[k] ~ /^--file=/) v = substr(W[k], 8)
    else if (W[k] ~ /^--project-directory=/) v = substr(W[k], 21)
    if (v != "" && is_eph(v)) emit(v, "a compose project (compose -f)")
  }
}
# directives(line) — a systemd unit or quadlet line whose value names one:
# ExecStart=, WorkingDirectory=, EnvironmentFile=, BindPaths= and the like.
function directives(line,   name, rest, n, i) {
  while (match(line, "(^|[ \t\"" Q "])" DIR "=")) {
    name = substr(line, RSTART, RLENGTH - 1); sub(/^[ \t"]/, "", name); gsub(Q, "", name)
    line = substr(line, RSTART + RLENGTH)
    rest = line; sub(/^[-@:+!]+/, "", rest); sub(/[ \t]+[A-Za-z]+=.*/, "", rest)
    n = scan(" " rest)
    for (i = 1; i <= n; i++) emit(FOUND[i], "a systemd unit line (" name "=)")
  }
}
# compose_line(line) — a compose volume whose host side is one:
# `- /tmp/x:/data` (the short syntax) or `[- ]source: /tmp/x` (the long one).
function compose_line(line,   v) {
  v = line
  if (sub("^[ \t]*-[ \t]*[\"" Q "]?", "", v) && match(v, "^(" TOK "):/")) {
    v = substr(v, 1, RLENGTH - 2); if (is_eph(v)) emit(v, "a compose volume")
    return
  }
  v = line
  if (sub("^[ \t]*(-[ \t]+)?(source|src):[ \t]*[\"" Q "]?", "", v) && match(v, "^(" TOK ")")) {
    v = substr(v, 1, RLENGTH); if (is_eph(v)) emit(v, "a compose volume")
  }
}
BEGIN {
  Q = sprintf("%c", 39)
  PC = "[^ \t\"" Q "`),;:<>|&]"
  PN = "[^ \t\"" Q "`),;:<>|&/]"
  TOK = "(/private)?(/var)?/tmp/" PC "+|(/private)?/var/folders/" PC "+|(~|[$][{]?HOME[}]?|/Users/" PN "+|/var/root)/Library/Caches(/" PC "*)?"
  B = "(^|[ \t\"" Q "`(=,<>{[*])"
  DIR = "(Exec[A-Za-z]*|WorkingDirectory|EnvironmentFile|BindPaths|BindReadOnlyPaths|RootDirectory|ReadWritePaths|Volume)"
  MARK = "ephemeral|temporar|lost|not durable|wipe|purge"
  mode = ENVIRON["EPH_MODE"]
  # bind reads its input whole: text = text "\n" $0 per line copied it each
  # time, 2.8 s on a heredoc of 524 KB (2026-12-08). One record, no copies.
  if (mode == "bind") RS = "\001"
}
mode == "record" {
  if (tolower($0) ~ MARK) next
  n = scan($0)
  for (i = 1; i <= n; i++) if (!SEEN[FOUND[i]]++) printf "%s\t%s\t%s\n", FOUND[i], label(FOUND[i]), $0
  next
}
{ text = (NR == 1) ? $0 : text RS $0 }
END {
  if (mode != "bind") exit
  sub(/\n$/, "", text)
  gsub(/\\\n/, " ", text)
  nl = split(text, L, "\n")
  for (l = 1; l <= nl; l++) {
    directives(L[l])
    compose_line(L[l])
    ns = split(L[l], S, /[;&|]+/)
    for (s = 1; s <= ns; s++) statement(S[s])
  }
}'

# eph_scan <record|bind> — run the matcher over stdin.
eph_scan() {
  EPH_MODE="$1" LC_ALL=C awk "$EPH_AWK" 2>/dev/null
}

# eph_list <scan output> — one "  - " line per finding, at most 10.
eph_list() {
  local p label rest n=0
  while IFS=$'\t' read -r p label rest; do
    [[ -n "$p" ]] || continue
    n=$((n + 1))
    (( n > 10 )) && { printf '  - … and more\n'; break; }
    if [[ "$EPH_LIST_KIND" == record ]]; then
      rest=$(printf '%s' "$rest" | tr -s ' \t' '  ' | cut -c1-160)
      printf '  - %s (%s), in: %s\n' "$p" "$label" "$rest"
    else
      printf '  - %s: %s (%s)\n' "$rest" "$p" "$label"
    fi
  done <<< "$1"
}

# ─── post-edit-check.sh ───────────────────────────────────────────────
# eph_file_kind <file_path> — "record" for a file another session reads to
# find things, "unit" for a unit or compose file, nothing otherwise.
eph_file_kind() {
  local p="/$1" b="${1##*/}"
  case "$p" in
    */memory/*.md|*/.claude/blockers.md|*/.claude/skipped.md|*/decisions.md) echo record; return 0 ;;
  esac
  case "$b" in
    handoff-*.md|STATUS*.md|STATUS*.txt) echo record ;;
    *.service|*.container|docker-compose*.yml|docker-compose*.yaml|compose*.yml|compose*.yaml|*.compose.yml|*.compose.yaml) echo unit ;;
  esac
  return 0
}

# eph_edit_finding <file_path> <hook input JSON> — the finding for an Edit or
# Write whose NEW text (content, new_string, MultiEdit's edits) cites or binds
# an ephemeral path, or nothing. Text that was already in the file is not
# re-read, so an old line does not wake every later edit.
eph_edit_finding() {
  local kind text found
  kind=$(eph_file_kind "$1")
  [[ -n "$kind" ]] || return 0
  text=$(printf '%s' "$2" | jq -r '[.tool_input.content, .tool_input.new_string, (.tool_input.edits[]?.new_string)]
    | map(select(type == "string")) | join("\n")' 2>/dev/null) || return 0
  [[ "$text" == */tmp/* || "$text" == */var/folders/* || "$text" == *Library/Caches* ]] || return 0
  if [[ "$kind" == record ]]; then
    found=$(printf '%s\n' "$text" | eph_scan record)
    [[ -n "$found" ]] || return 0
    printf 'Not durable: %s now cites a path that a reboot or an OS cleanup deletes:\n%s\nThe next session that reads it will find nothing there. Move what the path holds into the repository or a records dir and cite that path, or mark the line (ephemeral) if it is meant to vanish.\n' \
      "$1" "$(EPH_LIST_KIND=record eph_list "$found")"
  else
    found=$(printf '%s\n' "$text" | eph_scan bind)
    [[ -n "$found" ]] || return 0
    printf 'Not durable: %s makes a container or service depend on a path that a reboot or an OS cleanup deletes:\n%s\nIt fails on its next start once the files are gone. Move what it needs to a durable path (the repository, /srv, ~/.local/share) and point the file there.\n' \
      "$1" "$(EPH_LIST_KIND=bind eph_list "$found")"
  fi
}

# ─── pre-tool-guardian.sh ─────────────────────────────────────────────
# gd_ephemeral_check — reads the hook's COMMAND; a finding is appended to
# GD_WAIT_WARN, the warning the hook sends when the command is allowed (a deny
# drops it; a rewrite, made earlier in rm-guard or the force-push walk, exits
# before this runs and so never carries it). Warn only: the command runs unchanged. A
# command that names no such path costs three string matches.
gd_ephemeral_check() {
  [[ "$COMMAND" == */tmp/* || "$COMMAND" == */var/folders/* || "$COMMAND" == *Library/Caches* ]] || return 0
  local found
  found=$(printf '%s\n' "$COMMAND" | eph_scan bind)
  [[ -n "$found" ]] || return 0
  GD_WAIT_WARN="${GD_WAIT_WARN:+$GD_WAIT_WARN
}pre-tool-guardian (warn only, the command runs unchanged): this makes a long-lived container, compose project or systemd unit depend on a path that a reboot or an OS cleanup deletes:
$(EPH_LIST_KIND=bind eph_list "$found")
It fails on its next start once the files are gone. Move what it needs to a durable path (the repository, /srv, ~/.local/share) and point the mount or unit there."
  return 0
}
