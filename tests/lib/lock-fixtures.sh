# shellcheck shell=bash
# tests/lib/lock-fixtures.sh — fixtures for testing a shell lock on a host
# where mkdir is not one.
#
# racy_mkdir DIR
#   Writes DIR/mkdir: a mkdir that loses a race the way uutils before 0.11.0
#   does. 0.10.0 is the default mkdir on Ubuntu 26.04, the hosted runner: when
#   its mkdir(2) fails with EEXIST and the path is a directory, it still exits
#   0 (uutils #13970), so of two racers both "create" the directory, and a
#   lock that is a mkdir has two holders. On a hosted runner on 2026-11-08,
#   four concurrent creators of one path had more than one winner in 39 of 300
#   rounds, and GNU mkdir, a bash noclobber redirect and Python's os.mkdir had
#   none. GNU and BSD mkdir never lose a race that way, so a test that relies
#   on a real race passes there whatever the lock is. This one waits 0.2 s
#   between its check and its create, which puts every racer in that window.
#   Only a plain `mkdir DIR` is emulated: anything else, and a DIR that exists
#   already, go to the real mkdir.
#
# path_without NAME DIR
#   Fills DIR with a link to every command on PATH except NAME, each the one
#   PATH finds first, so `PATH=DIR` runs a script as a host without NAME
#   would. A command already in DIR is kept, so a racy_mkdir written first
#   stays.

racy_mkdir() {
  local dir="$1" real
  real=$(command -v mkdir)
  mkdir -p "$dir"
  rm -f "$dir/mkdir"
  cat > "$dir/mkdir" << EOF
#!/usr/bin/env bash
if [[ \$# -eq 1 && "\$1" != -* && ! -e "\$1" ]]; then
  sleep 0.2
  "$real" "\$1" 2>/dev/null || [[ -d "\$1" ]]
  exit
fi
exec "$real" "\$@"
EOF
  chmod +x "$dir/mkdir"
}

path_without() {
  local name="$1" dir="$2" d f n
  local -a dirs links
  mkdir -p "$dir"
  IFS=: read -r -a dirs <<< "$PATH"
  for d in "${dirs[@]}"; do
    [[ -d "$d" ]] || continue
    links=()
    for f in "$d"/*; do
      n=${f##*/}
      [[ "$n" == "$name" || -e "$dir/$n" || -L "$dir/$n" || -d "$f" || ! -x "$f" ]] && continue
      links+=("$f")
    done
    # One ln per PATH directory, not one per command.
    [[ ${#links[@]} -gt 0 ]] && ln -s "${links[@]}" "$dir/"
  done
  return 0
}
