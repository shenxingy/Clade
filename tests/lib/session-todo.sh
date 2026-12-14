# shellcheck shell=bash
# Sourced by test-session-context.sh inside its sandbox.
# ─── Next TODO selection ─────────────────────────────────────────────
# The hook is global, so fixtures include both this repository's emoji markers
# and the plain TODO.md files used by other projects. Conversation mode keeps
# these runs offline without changing the TODO selection path.
section "session-context.sh — Next TODO selection"

TODO_HOME="$TMP_ROOT/todo-home"
TODO_PROJ="$TMP_ROOT/todo-proj"
mkdir -p "$TODO_HOME/.claude" "$TODO_PROJ/.claude"
touch "$TODO_PROJ/.claude/conversation-mode"
git -C "$TODO_PROJ" init -q -b main . >/dev/null 2>&1
git -C "$TODO_PROJ" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init >/dev/null 2>&1

todo_ctx() {
  echo '{}' | env HOME="$TODO_HOME" CLAUDE_PROJECT_DIR="$TODO_PROJ" \
    bash "$SESSION_CONTEXT" | jq -r '.hookSpecificOutput.additionalContext // empty'
}

cat > "$TODO_PROJ/TODO.md" <<'EOF'
- [ ] Unmarked item comes first
- [ ] 🟠 Orange item outranks it
EOF
OUT=$(todo_ctx)
assert_contains "$OUT" "$NEXT_LABEL - [ ] 🟠 Orange item outranks it" \
  "an orange item after an unmarked item wins"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
- [ ] 🟠 Orange item comes first
- [ ] 🔴 Red item wins from later in the file
EOF
OUT=$(todo_ctx)
assert_contains "$OUT" "$NEXT_LABEL - [ ] 🔴 Red item wins from later in the file" \
  "red beats orange regardless of file order"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
- [ ] 🔵 Blue item comes first
- [ ] 🟡 Yellow item outranks it
EOF
OUT=$(todo_ctx)
assert_contains "$OUT" "$NEXT_LABEL - [ ] 🟡 Yellow item outranks it" \
  "yellow beats blue regardless of file order"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
- [ ] Unmarked item comes first
- [ ] 🔵 Blue item outranks it
EOF
OUT=$(todo_ctx)
assert_contains "$OUT" "$NEXT_LABEL - [ ] 🔵 Blue item outranks it" \
  "a blue item after an unmarked item wins"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
- [ ] 🔴 First red item stays selected
- [ ] 🔴 Second red item does not replace it
EOF
OUT=$(todo_ctx)
assert_contains "$OUT" "$NEXT_LABEL - [ ] 🔴 First red item stays selected" \
  "file order breaks ties within a priority tier"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
## Needs ThE OwNeR — reconciled today
- [ ] 🔴 Owner-section red item is skipped
### Nested details
- [ ] 🟠 Nested owner-section orange item is skipped
## Agent work
- [ ] 🟡 Agent yellow item is eligible
EOF
OUT=$(todo_ctx)
assert_contains "$OUT" "$NEXT_LABEL - [ ] 🟡 Agent yellow item is eligible" \
  "a level-two owner section skips even red items until its section ends"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
## Backlog
### Owner decisions
- [ ] 🔴 Level-three owner-section red item is skipped
#### Nested details
- [ ] 🟠 Deeply nested owner-section orange item is skipped
### Agent work
- [ ] 🔵 Agent blue item after the owner section is eligible
EOF
OUT=$(todo_ctx)
assert_contains "$OUT" "$NEXT_LABEL - [ ] 🔵 Agent blue item after the owner section is eligible" \
  "a level-three owner section ends at the next same-level heading"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
## Backlog
### Owner decisions
- [ ] 🔴 Level-three owner-section red item is skipped
## Agent work
- [ ] 🟠 Agent orange item after the higher-level heading is eligible
EOF
OUT=$(todo_ctx)
assert_contains "$OUT" "$NEXT_LABEL - [ ] 🟠 Agent orange item after the higher-level heading is eligible" \
  "an owner section also ends at a higher-level heading"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
- [ ] 🔴 Inline item (Needs The Owner) is skipped
- [ ] 🟠 Agent orange item is eligible
EOF
OUT=$(todo_ctx)
assert_contains "$OUT" "$NEXT_LABEL - [ ] 🟠 Agent orange item is eligible" \
  "an inline needs-the-owner item is skipped case-insensitively"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
- [ ] 🔴 This is an OWNER DECISION, not agent work
- [ ] 🟠 Agent orange item is eligible
EOF
OUT=$(todo_ctx)
assert_contains "$OUT" "$NEXT_LABEL - [ ] 🟠 Agent orange item is eligible" \
  "an inline owner-decision item is skipped case-insensitively"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
- [ ] 🔴 Owner: make this choice yourself
- [ ] 🟠 Agent orange item is eligible
EOF
OUT=$(todo_ctx)
assert_contains "$OUT" "$NEXT_LABEL - [ ] 🟠 Agent orange item is eligible" \
  "an inline Owner-colon item is skipped"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
## Needs the owner
- [ ] Owner item must not win the fallback
## Agent work
- [ ] First unmarked agent item's unmatched quote stays safe
- [ ] Second unmarked agent item
EOF
OUT=$(todo_ctx)
assert_contains "$OUT" "$NEXT_LABEL - [ ] First unmarked agent item's unmatched quote stays safe" \
  "without markers the first open item outside owner sections wins"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
- [x] Completed item
EOF
OUT=$(todo_ctx)
assert_not_contains "$OUT" "$NEXT_LABEL" "no open items produce no Next TODO line"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
## Needs the owner
- [ ] 🔴 Owner red item is the only open item
EOF
OUT=$(todo_ctx)
assert_not_contains "$OUT" "$NEXT_LABEL" "only owner-only open items produce no Next TODO line"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
  - [ ] 🔴 Indented item retains the old top-level-only exclusion
- [ ] Unmarked top-level item
EOF
OUT=$(todo_ctx)
assert_contains "$OUT" "$NEXT_LABEL - [ ] Unmarked top-level item" \
  "indented checkboxes remain outside the top-level-only matcher"

for spec in \
  '🔴|Red marked bold title' \
  '🟠|Orange marked bold title' \
  '🟡|Yellow marked bold title' \
  '🔵|Blue marked bold title'
do
  marker=${spec%%|*}
  title=${spec#*|}
  printf -- '- [ ] %s **%s** marked-bold-body\n' "$marker" "$title" > "$TODO_PROJ/TODO.md"
  OUT=$(todo_ctx)
  assert_line "$OUT" "$NEXT_LABEL $marker $title" \
    "a $marker marked bold item prints its title"
  assert_not_contains "$OUT" "marked-bold-body" \
    "a $marker marked bold item omits the body after its title"
done

cat > "$TODO_PROJ/TODO.md" <<'EOF'
- [ ] 🔴 **Don't break on a quote** quote-body
EOF
OUT=$(todo_ctx)
assert_line "$OUT" "$NEXT_LABEL 🔴 Don't break on a quote" \
  "a marked bold title preserves an unmatched quote"
assert_not_contains "$OUT" "quote-body" "a quoted marked bold item omits its body"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
- [ ] **Old style title** old-style-body
EOF
OUT=$(todo_ctx)
# Control: this unmarked old-style shape prints the same line on HEAD too.
assert_line "$OUT" "$NEXT_LABEL Old style title" \
  "control: an unmarked bold title keeps its old rendering"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
- [ ] ** Spaced bold title ** spaced-body
EOF
OUT=$(todo_ctx)
# Control: passes on origin/main too, where a sed trimmed; it pins the awk trim of both ends.
assert_line "$OUT" "$NEXT_LABEL Spaced bold title" \
  "control: the printed title is trimmed at both ends"

# ─── Next TODO: fenced blocks are code, not structure (#204 residue) ──
# A column-0 `#` inside a fence was read as a heading, so a shell comment in a
# code sample ended an owner section and its items became eligible. Each spec is
# open|inner|close; the inner line must not close the fence (another fence
# character, a shorter run, a run with an info string after it, or a run indented
# four columns, which outside a list item is an indented code line).
for spec in \
  '```bash||```' \
  '~~~|```|~~~' \
  '````markdown|```|````' \
  '```|```bash|```' \
  '```markdown|    ```|```'
do
  IFS='|' read -r f_open f_inner f_close <<< "$spec"
  {
    printf '%s\n' '## Needs the owner' '- [ ] 🔴 Owner red item before the fence is skipped' "$f_open"
    [[ -n "$f_inner" ]] && printf '%s\n' "$f_inner"
    printf '%s\n' '# a column-0 comment inside the fence' "$f_close" \
      '- [ ] 🔴 Owner red item after the fence is skipped' \
      '## Agent work' '- [ ] 🟠 Agent orange item is eligible'
  } > "$TODO_PROJ/TODO.md"
  OUT=$(todo_ctx)
  assert_line "$OUT" "$NEXT_LABEL - [ ] 🟠 Agent orange item is eligible" \
    "a column-0 # inside a fence (open '$f_open', inner '$f_inner') keeps the owner section open"
done

cat > "$TODO_PROJ/TODO.md" <<'EOF'
## Agent work
~~~markdown
## Owner decisions
~~~
- [ ] 🔴 Agent red item after the fence is eligible
EOF
OUT=$(todo_ctx)
assert_line "$OUT" "$NEXT_LABEL - [ ] 🔴 Agent red item after the fence is eligible" \
  "a fenced owner heading does not open an owner section"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
```markdown
- [ ] 🔴 Example item inside a fence is not a task
```
- [ ] 🔵 Real blue item is eligible
EOF
OUT=$(todo_ctx)
assert_line "$OUT" "$NEXT_LABEL - [ ] 🔵 Real blue item is eligible" \
  "a checkbox inside a fence is not an open item"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
```inline``` code at the start of a line opens no fence
- [ ] 🔴 Red item after the inline code is eligible
EOF
OUT=$(todo_ctx)
# Control: passes on HEAD too; it pins that fence tracking cannot swallow the file.
assert_line "$OUT" "$NEXT_LABEL - [ ] 🔴 Red item after the inline code is eligible" \
  "control: a backtick run with a backtick after it is inline code, not a fence"

# ─── Next TODO: the owner check reads the whole item (#204 residue) ───
# An item is its `- [ ]` line plus every indented or blank line after it, up to
# the next column-0 line. The check read only the first line, so a TODO.md
# wrapped at 80 columns hid any owner phrase that landed on line two.
cat > "$TODO_PROJ/TODO.md" <<'EOF'
- [ ] 🔴 **Pick the storage backend**
  Owner: choose between SQLite and Postgres.
- [ ] 🟠 Agent orange item is eligible
EOF
OUT=$(todo_ctx)
assert_line "$OUT" "$NEXT_LABEL - [ ] 🟠 Agent orange item is eligible" \
  "an owner phrase on an item's continuation line skips the item"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
- [ ] 🔴 **Retire the dormant GUI** — this needs
  the owner to sign off first.
- [ ] 🟠 Agent orange item is eligible
EOF
OUT=$(todo_ctx)
assert_line "$OUT" "$NEXT_LABEL - [ ] 🟠 Agent orange item is eligible" \
  "an owner phrase wrapped across the line break skips the item"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
- [ ] 🔴 **Item with a second paragraph**

  Needs the owner: a pricing call.
- [ ] 🟠 Agent orange item is eligible
EOF
OUT=$(todo_ctx)
assert_line "$OUT" "$NEXT_LABEL - [ ] 🟠 Agent orange item is eligible" \
  "an owner phrase after a blank line inside the item skips the item"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
- [ ] 🔴 **Item with a code sample**
  ```bash
  # an indented comment inside the item's own fence
  ```
  Owner: decide this first.
- [ ] 🟠 Agent orange item is eligible
EOF
OUT=$(todo_ctx)
assert_line "$OUT" "$NEXT_LABEL - [ ] 🟠 Agent orange item is eligible" \
  "an owner phrase after the item's own closed fence skips the item"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
- [ ] 🔴 **Add an owner field to the manifest**
  ```yaml

  owner: alice
  ```
- [ ] 🟠 Orange item
EOF
OUT=$(todo_ctx)
# Control: passes on HEAD too (it read one line); it pins that an item's own fence is
# code, and that a blank line inside it neither closes the fence nor ends the item.
assert_line "$OUT" "$NEXT_LABEL 🔴 Add an owner field to the manifest" \
  "an owner phrase inside the item's own fence is code, not an owner marker"

# Control: passes on HEAD too; it pins that inside a list item (here a nested one)
# a fence indented four columns is still a fence, not an indented code line, and
# that a fence inside an item opens at all. Both fence characters: read as item
# text, either fence's lines would carry the owner phrase.
for fence in '```' '~~~'; do
  printf '%s\n' '- [ ] 🔴 **Add an owner field to each step**' '  - [ ] Write the manifest' \
    "    ${fence}yaml" '    owner: alice' "    $fence" '- [ ] 🟠 Orange item' > "$TODO_PROJ/TODO.md"
  OUT=$(todo_ctx)
  assert_line "$OUT" "$NEXT_LABEL 🔴 Add an owner field to each step" \
    "a nested item's $fence fence indented four columns is code, not an owner marker"
done

# An owner phrase counts wherever it sits in the item, inside an inline code span
# too. Removing spans with a regex (a backtick, no backtick, a backtick) printed
# owner items, because CommonMark pairs backticks in ways a regex does not: a run
# closes only on a run of the same length, an escaped backtick pairs with nothing,
# and no span crosses a blank line or a block. markdown-it skips every item below
# except the first, whose phrase is code there; skipping it as well errs on the
# safe side. Three removals were tried: over the whole item, the same but not
# when the item holds `` or \`, and that one line by line. Each fixture after the
# lone-backtick one printed its 🔴 item under at least one of them.
owner_span_case() {   # owner_span_case <label> <item line>...: the item is skipped, 🟠 is picked
  local label="$1"; shift
  printf '%s\n' "$@" '- [ ] 🟠 Orange item' > "$TODO_PROJ/TODO.md"
  assert_line "$(todo_ctx)" "$NEXT_LABEL - [ ] 🟠 Orange item" \
    "an owner phrase $label still skips the item"
}
owner_span_case 'inside an inline code span' \
  '- [ ] 🔴 Red item that adds a field' '  named `metadata.owner: str` to the schema'
owner_span_case 'after a lone backtick' \
  '- [ ] 🔴 Rename the `owner` column; one lone ` backtick, and' '  Owner: decide the new name'
owner_span_case 'after a run of three backticks' \
  '- [ ] 🔴 Handle ``` inline and Owner: x decides `foo`'
owner_span_case 'after an escaped backtick' \
  '- [ ] 🔴 **Escape** the \` char; Owner: x picks `y`'
owner_span_case 'between lone backticks in two paragraphs' \
  '- [ ] 🔴 Fix the ` key parsing' '' '  Owner: decide the format; also the ` char'
owner_span_case 'in a sub-bullet between a lone backtick and a span' \
  '- [ ] 🔴 A lone ` backtick here' '  - sub: Owner: decide' '  - sub: run `make`'
owner_span_case 'after a span that wraps onto the next line' \
  '- [ ] 🔴 Parse the `key' '  name` and Owner: x picks `y`'

# A fence opened inside a list item ends when the item does: at the next column-0
# line, or at a fence line indented less than the item's content (the section
# after these). CommonMark; markdown-it agrees on every fixture below. Kept open,
# one unclosed sample hid every later item and heading until EOF.
cat > "$TODO_PROJ/TODO.md" <<'EOF'
- [ ] 🟡 **Fix the parser** for lines that open with
  ``` three backticks and never close them
- [ ] 🔴 Red item later in the file
EOF
OUT=$(todo_ctx)
assert_line "$OUT" "$NEXT_LABEL - [ ] 🔴 Red item later in the file" \
  "an unclosed fence inside an item ends with the item"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
## Needs the owner
- [ ] 🔴 Owner item with an unclosed sample
  ```bash
## Agent work
- [ ] 🟠 Agent orange item is eligible
EOF
OUT=$(todo_ctx)
assert_line "$OUT" "$NEXT_LABEL - [ ] 🟠 Agent orange item is eligible" \
  "an unclosed fence inside a skipped owner item ends with it, so the next heading is read"

for opener in '- [x] Done item' '1. Numbered step' '* Plain bullet' '+ Plus bullet' '1) Paren step'; do
  printf '%s\n' "$opener with an unclosed sample" '   ```bash' '- [ ] 🔴 Red item after it' \
    > "$TODO_PROJ/TODO.md"
  OUT=$(todo_ctx)
  assert_line "$OUT" "$NEXT_LABEL - [ ] 🔴 Red item after it" \
    "an unclosed fence inside a '$opener' list item ends with that item"
done

cat > "$TODO_PROJ/TODO.md" <<'EOF'
- [ ] 🟡 Yellow item
  ```bash
  code
```
- [ ] 🔴 Red item inside the fence the column-0 run opens
EOF
OUT=$(todo_ctx)
# The column-0 run ends the item, so it opens a top-level fence, not closes this one.
assert_line "$OUT" "$NEXT_LABEL - [ ] 🟡 Yellow item" \
  "a column-0 fence run after an item's fence ends the item and opens a new fence"

# Once the item has ended, a run indented four columns (four spaces or a tab) is
# an indented code line, not a fence: it opens nothing that could hide the rest.
fence_run='```'
for indent in '    ' $'\t'; do
  label='four spaces'; [[ "$indent" == $'\t' ]] && label='a tab'
  printf '%s\n' '- [ ] 🟡 Yellow item with an indented sample' "$indent${fence_run}bash" \
    '# a column-0 comment ends the item and its fence' "$indent$fence_run" \
    '- [ ] 🔴 Red item after an indented code line' > "$TODO_PROJ/TODO.md"
  OUT=$(todo_ctx)
  assert_line "$OUT" "$NEXT_LABEL - [ ] 🔴 Red item after an indented code line" \
    "a fence run indented by $label in no list item opens no fence"
done

cat > "$TODO_PROJ/TODO.md" <<'EOF'
## Needs the owner
  ```bash
# a column-0 comment in an indented fence that is in no list item
  ```
- [ ] 🔴 Owner red item after the fence is skipped
## Agent work
- [ ] 🟠 Agent orange item is eligible
EOF
OUT=$(todo_ctx)
assert_line "$OUT" "$NEXT_LABEL - [ ] 🟠 Agent orange item is eligible" \
  "an indented fence outside a list item is top-level: a column-0 line does not end it"

# ─── Next TODO: a fence left of an item's content is not the item's ──
# An item's content starts after its marker and the whitespace that follows
# (column 2 under "- ", 3 under "1. "; a tab reaches the next multiple of 4). A
# fence run indented less than that is not in the item, because CommonMark never
# continues an item lazily with a fence: the item ends there and the run opens a
# top-level fence, which a column-0 line does not end. Read as the item's fence,
# the column-0 `#` below ended it and was read as a heading, so the owner section
# ended early (or, with the closer then opening a new fence, nothing printed).
cat > "$TODO_PROJ/TODO.md" <<'EOF'
## Needs the owner
1. Run the migration:
  ```bash
# column-0 comment inside the fence
  ```
2. Then check it:
  ```bash
  make check
  ```
- [ ] 🔴 Owner red item is skipped
## Agent work
- [ ] 🟠 Agent orange item is eligible
EOF
OUT=$(todo_ctx)
assert_line "$OUT" "$NEXT_LABEL - [ ] 🟠 Agent orange item is eligible" \
  "a fence two columns in under a '1.' step is top-level, so its column-0 # keeps the owner section"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
## Needs the owner
- [ ] 🔴 Owner red item
 ```bash
# column-0 comment inside the fence
 ```
## Agent work
- [ ] 🟠 Agent orange item is eligible
EOF
OUT=$(todo_ctx)
assert_line "$OUT" "$NEXT_LABEL - [ ] 🟠 Agent orange item is eligible" \
  "a fence one column in under a '- [ ]' item is top-level, so its own closer closes it"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
1. Run this
  ```bash
# comment
  ```
- [ ] 🔴 Red item after a numbered step
EOF
OUT=$(todo_ctx)
assert_line "$OUT" "$NEXT_LABEL - [ ] 🔴 Red item after a numbered step" \
  "a fence left of a numbered step's content closes at its own closer"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
- [ ] 🟡 Yellow item
  ```
  code
 ```
- [ ] 🔴 Red item inside the fence the under-indented run opens
EOF
OUT=$(todo_ctx)
# Inside the item's own fence too: the run left of the content ends the item and
# its fence, then opens a top-level fence (markdown-it parses it the same way).
assert_line "$OUT" "$NEXT_LABEL - [ ] 🟡 Yellow item" \
  "a fence run left of the content inside the item's fence ends the item and opens a new fence"

printf '%s\n' $'-\tStep with a tab after its marker' '  ```bash' '# comment' '  ```' \
  '- [ ] 🔴 Red item after it' > "$TODO_PROJ/TODO.md"
OUT=$(todo_ctx)
assert_line "$OUT" "$NEXT_LABEL - [ ] 🔴 Red item after it" \
  "a tab after the marker puts the content at column 4, so a fence two columns in is top-level"

printf '%s\n' '- [ ] 🟡 Yellow item' $'\t```' '- [ ] 🔴 Red item after it' > "$TODO_PROJ/TODO.md"
OUT=$(todo_ctx)
# Control: passes on HEAD too; it pins that a leading tab reaches column 4, past the content.
assert_line "$OUT" "$NEXT_LABEL - [ ] 🔴 Red item after it" \
  "a tab-indented fence inside an item is the item's and ends with it"

printf '%s\n' '100. Step with a three-digit number' '    ```bash' '- [ ] 🔴 Red item after it' \
  > "$TODO_PROJ/TODO.md"
OUT=$(todo_ctx)
# Control: passes on HEAD too; it pins that a run left of the content and four
# columns in ends the item and, in no item, opens nothing.
assert_line "$OUT" "$NEXT_LABEL - [ ] 🔴 Red item after it" \
  "a run four columns in, left of a '100.' step's content, opens no fence"

# ─── Next TODO: a list marker 1-3 columns in starts an item too ──────
# CommonMark starts a list item at a marker indented up to three columns, unless
# the marker is at or past the open item's content column, which nests it in that
# item. Read as no item, a fence three columns in under " - Run:" was top-level,
# and left unclosed it hid every later item. Read as part of the open item, a new
# item's line kept that item's column. markdown-it agrees on every fixture below.
for bullet in '-' '*' '+'; do
  printf '%s\n' '## Setup' " $bullet Run the installer:" '   ```bash' '   ./install.sh' \
    '- [ ] 🔴 Red item after the setup note' > "$TODO_PROJ/TODO.md"
  OUT=$(todo_ctx)
  assert_line "$OUT" "$NEXT_LABEL - [ ] 🔴 Red item after the setup note" \
    "an unclosed fence under a '$bullet' bullet one column in ends with that item"
done

cat > "$TODO_PROJ/TODO.md" <<'EOF'
 - [ ] 🟡 Indented yellow item, for lines that open with
   ``` three backticks and never close them
- [ ] 🔴 Red item later in the file
EOF
OUT=$(todo_ctx)
assert_line "$OUT" "$NEXT_LABEL - [ ] 🔴 Red item later in the file" \
  "an unclosed fence under an item one column in, at the top of the file, ends with it"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
Notes for the next session:
 * Rebuild with
   ```
   make

## Agent work
- [ ] 🟠 Agent orange item
EOF
OUT=$(todo_ctx)
assert_line "$OUT" "$NEXT_LABEL - [ ] 🟠 Agent orange item" \
  "a bullet one column in after a paragraph starts an item, so the next heading ends its fence"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
## Needs the owner
- [ ] 🔴 Owner red item
 - Steps:
  ```bash
# column-0 comment
  ```
## Agent work
- [ ] 🟠 Agent orange item
EOF
OUT=$(todo_ctx)
assert_line "$OUT" "$NEXT_LABEL - [ ] 🟠 Agent orange item" \
  "a bullet one column in, left of an item's content, starts a new item, so a fence two columns in is top-level"

# Controls: pass on 5914775 too, which tracks no indented marker. Each pins a part of
# the rule above: a new item left of the open one's content (in "1.", "1)" and a
# bullet two columns in), the new item's own content column, and a nested marker.
for sibling in ' 1. Then a numbered sibling' ' 1) Then a numbered sibling' '  - Then a bullet two columns in'; do
  printf '%s\n' '## Needs the owner' ' - Steps:' "$sibling" '   ```bash' '# column-0 comment' '   ```' \
    '- [ ] 🔴 Owner red item' '## Agent work' '- [ ] 🟠 Agent orange item' > "$TODO_PROJ/TODO.md"
  OUT=$(todo_ctx)
  assert_line "$OUT" "$NEXT_LABEL - [ ] 🟠 Agent orange item" \
    "a new item '${sibling#"${sibling%%[! ]*}"}' after a bullet one column in moves the content column past a fence three columns in"
done

for gap in '  ' $'\t'; do
  label='two spaces'; [[ "$gap" == $'\t' ]] && label='a tab'
  printf '%s\n' '## Needs the owner' " -${gap}Wide gap after the marker" '   ```bash' '# column-0 comment' \
    '   ```' '- [ ] 🔴 Owner red item' '## Agent work' '- [ ] 🟠 Agent orange item' > "$TODO_PROJ/TODO.md"
  OUT=$(todo_ctx)
  assert_line "$OUT" "$NEXT_LABEL - [ ] 🟠 Agent orange item" \
    "$label after a bullet one column in puts its content at column 4, so a fence three columns in is top-level"
done

cat > "$TODO_PROJ/TODO.md" <<'EOF'
- [ ] 🟡 Yellow item with nested steps
  - Step one:
  ```bash
  make
- [ ] 🔴 Red item after it
EOF
OUT=$(todo_ctx)
assert_line "$OUT" "$NEXT_LABEL - [ ] 🔴 Red item after it" \
  "a marker at the open item's content column is nested, so the item keeps its column for the fence"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
## Needs the owner
Run it with
 -v for verbose output
   ```bash
# column-0 comment
   ```
- [ ] 🔴 Owner red item
## Agent work
- [ ] 🟠 Agent orange item
EOF
OUT=$(todo_ctx)
assert_line "$OUT" "$NEXT_LABEL - [ ] 🟠 Agent orange item" \
  "a dash one column in with no space after it starts no item"

# The bounds: a marker four columns in starts no item, and one three columns in
# does. Read the other way, each opens a fence where markdown-it opens none (or the
# reverse), and the fence three columns in then runs to the end of the file.
printf '%s\n' 'Example output:' '    - Four columns in, which is paragraph text' '      ```' \
  ' - Run the installer:' '   ```bash' '   ./install.sh' '- [ ] 🔴 Red item after the setup note' \
  > "$TODO_PROJ/TODO.md"
OUT=$(todo_ctx)
assert_line "$OUT" "$NEXT_LABEL - [ ] 🔴 Red item after the setup note" \
  "a marker four columns in starts no item, so a fence six columns in under it opens nothing"

printf '%s\n' 'Notes:' $'-\tTab after the marker' '   - Three columns in' '    ```' \
  ' - Run the installer:' '   ```bash' '   ./install.sh' '- [ ] 🔴 Red item after the setup note' \
  > "$TODO_PROJ/TODO.md"
OUT=$(todo_ctx)
assert_line "$OUT" "$NEXT_LABEL - [ ] 🔴 Red item after the setup note" \
  "a marker three columns in, left of a tab item's content, starts an item, so a fence four columns in is not the tab item's"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
- [ ] 🔴 Agent red item is eligible
- [ ] 🟠 Owner: the next item's phrase is not this item's
EOF
OUT=$(todo_ctx)
# Control: passes on HEAD too; it pins the item boundary the fix introduces.
assert_line "$OUT" "$NEXT_LABEL - [ ] 🔴 Agent red item is eligible" \
  "control: an item ends at the next column-0 line"

# Only the owner check reads the whole item. The tier, the pick and the fallback
# read its first line, so a body that mentions a marker cannot promote it and a
# wrapped body is not appended to the printed line. Every eligible item above is
# one line long, so none of these three uses was pinned. Unbolded titles on
# purpose: the "**" trim would cut an appended body off a bold one.
cat > "$TODO_PROJ/TODO.md" <<'EOF'
- [ ] 🔵 Blue item whose body
  mentions a 🔴 marker in passing
- [ ] 🟠 Orange item
EOF
OUT=$(todo_ctx)
# Control: passes on HEAD too (it read one line); it pins that the whole item stays out of the tier.
assert_line "$OUT" "$NEXT_LABEL - [ ] 🟠 Orange item" \
  "an item's tier comes from its first line, not a marker in its body"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
- [ ] 🟠 Orange item whose body
  wraps onto a second line
EOF
OUT=$(todo_ctx)
# Control: passes on HEAD too; it pins that the pick prints the first line only.
assert_line "$OUT" "$NEXT_LABEL - [ ] 🟠 Orange item whose body" \
  "a picked item that wraps prints its first line only"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
- [ ] Unmarked item whose body
  wraps onto a second line
EOF
OUT=$(todo_ctx)
# Control: passes on HEAD too; it pins that the fallback prints the first line only.
assert_line "$OUT" "$NEXT_LABEL - [ ] Unmarked item whose body" \
  "an unmarked fallback that wraps prints its first line only"

# ─── Next TODO: one marker list (#204 residue) ────────────────────────
# The four markers were written twice, in the awk tiers and again in a sed that
# trims the title, so a marker added to one was half-supported. Prepend a new
# marker to the single definition in a copy of the hook: it must outrank 🔴 and
# have its title trimmed, i.e. both uses read the one list.
DRIFT_HOOKS="$TMP_ROOT/drift-hooks"
cp -R "$REPO_ROOT/configs/hooks" "$DRIFT_HOOKS"
sed "s/^TODO_PRIORITY_MARKERS='/TODO_PRIORITY_MARKERS='🟣 /" \
  "$SESSION_CONTEXT" > "$DRIFT_HOOKS/session-context.sh"
if cmp -s "$SESSION_CONTEXT" "$DRIFT_HOOKS/session-context.sh"; then
  fail "fixture: the marker definition is one TODO_PRIORITY_MARKERS line" \
    "no line starts with TODO_PRIORITY_MARKERS=' — the anchor is gone"
else
  printf '%s\n' '- [ ] 🔴 **Red title** red-body' '- [ ] 🟣 **Purple title** purple-body' \
    > "$TODO_PROJ/TODO.md"
  OUT=$(echo '{}' | env HOME="$TODO_HOME" CLAUDE_PROJECT_DIR="$TODO_PROJ" \
    bash "$DRIFT_HOOKS/session-context.sh" | jq -r '.hookSpecificOutput.additionalContext // empty')
  assert_line "$OUT" "$NEXT_LABEL 🟣 Purple title" \
    "a marker added to the one definition sets both its tier and its title trim"
fi
for marker in 🔴 🟠 🟡 🔵; do
  assert_eq "$(grep -c -- "$marker" "$SESSION_CONTEXT")" "1" \
    "the $marker marker is written on one line of the hook"
done

# The owner phrases are one definition too. Add a phrase to TODO_OWNER_PHRASES in
# a copy of the hook: an item carrying it must then be skipped, which it is not
# by the shipped list (the control below), so the match reads the definition.
printf '%s\n' '- [ ] 🔴 Red item waiting on legal' '- [ ] 🟠 Orange item' > "$TODO_PROJ/TODO.md"
OUT=$(todo_ctx)
assert_line "$OUT" "$NEXT_LABEL - [ ] 🔴 Red item waiting on legal" \
  "control: the shipped owner phrases do not match 'waiting on legal'"
sed "s/^TODO_OWNER_PHRASES='/TODO_OWNER_PHRASES='waiting on legal|/" \
  "$SESSION_CONTEXT" > "$DRIFT_HOOKS/session-context.sh"
if cmp -s "$SESSION_CONTEXT" "$DRIFT_HOOKS/session-context.sh"; then
  fail "fixture: the owner phrases are one TODO_OWNER_PHRASES line" \
    "no line starts with TODO_OWNER_PHRASES=' — the anchor is gone"
else
  OUT=$(echo '{}' | env HOME="$TODO_HOME" CLAUDE_PROJECT_DIR="$TODO_PROJ" \
    bash "$DRIFT_HOOKS/session-context.sh" | jq -r '.hookSpecificOutput.additionalContext // empty')
  assert_line "$OUT" "$NEXT_LABEL - [ ] 🟠 Orange item" \
    "an owner phrase added to the one definition skips the item that carries it"
fi
for phrase in 'needs the owner' 'owner decision' 'owner:'; do
  assert_eq "$(grep -c -- "$phrase" "$SESSION_CONTEXT")" "1" \
    "the owner phrase '$phrase' is written on one line of the hook"
done

# ─── Next TODO: dormant layers are skipped ───────────────────────────
# The pick named items in code docs/layers.json marks dormant (built and tested,
# not run): this repository's first open 🔵 item was one. A dormant heading
# skips its section; an item is skipped when every path and file it names is
# dormant. Each case below picks the 🔴 item against the pre-change hook.
LAYERS_OK='{"layers":[{"name":"cli","status":"load-bearing","paths":["configs/hooks","mcp"]},
 {"name":"orchestrator","status":"dormant","paths":["orchestrator"]},
 {"name":"adapters-x","status":"dormant","paths":["adapters"]}]}'
# dormant_pick <layers.json text, or "" for none> <expected line> <msg>; TODO.md on stdin
dormant_pick() {
  cat > "$TODO_PROJ/TODO.md"
  rm -f "$TODO_PROJ/docs/layers.json"
  [[ -n "$1" ]] && { mkdir -p "$TODO_PROJ/docs"; printf '%s\n' "$1" > "$TODO_PROJ/docs/layers.json"; }
  assert_line "$(todo_ctx)" "$NEXT_LABEL $2" "$3"
}
dormant_pick "$LAYERS_OK" '- [ ] 🟠 Live item' "an item naming only a dormant path is skipped" <<'EOF'
- [ ] 🔴 Wire `orchestrator/reactions.py` to a kill path
- [ ] 🟠 Live item
EOF
dormant_pick "$LAYERS_OK" '- [ ] 🟠 Live item' "a ./-prefixed dormant path and a later wrapped line count" <<'EOF'
- [ ] 🔴 Package the GUI. Startup stays
  `./orchestrator/start.sh` for now.
- [ ] 🟠 Live item
EOF
dormant_pick "$LAYERS_OK" '- [ ] 🔵 Live item after the section' \
  "a heading naming a dormant layer skips its section, nested headings included" <<'EOF'
## Orchestrator follow-ups
- [ ] 🔴 Item with no path in a dormant section
### Detail
- [ ] 🟠 Nested item
## Agent work
- [ ] 🔵 Live item after the section
EOF
dormant_pick "$LAYERS_OK" '- [ ] 🟡 Live item' "a heading saying dormant, or naming a dormant path, skips its section" <<'EOF'
### Dormant layer
- [ ] 🔴 Skipped by the word
### `adapters/` monitor
- [ ] 🟠 Skipped by the path
### Agent work
- [ ] 🟡 Live item
EOF
dormant_pick "$LAYERS_OK" '- [ ] 🔴 Fix orchestrator/x.py and configs/hooks/y.sh together' \
  "an item naming a path of a live layer too, outside a code span, stays eligible" <<'EOF'
- [ ] 🔴 Fix orchestrator/x.py and configs/hooks/y.sh together
- [ ] 🟠 Live item
EOF
dormant_pick "$LAYERS_OK" '- [ ] 🔴 Prior art: `orchestrator/config.py`; the work is in `context-census.py`' \
  "an item naming another file in a code span stays eligible" <<'EOF'
- [ ] 🔴 Prior art: `orchestrator/config.py`; the work is in `context-census.py`
- [ ] 🟠 Live item
EOF
dormant_pick "$LAYERS_OK" '- [ ] 🔴 Read ~/.claude/orchestrator/usage.db, unlike the orchestrator layer' \
  "a dormant name inside a longer path, or as a bare word, is not a dormant path" <<'EOF'
- [ ] 🔴 Read ~/.claude/orchestrator/usage.db, unlike the orchestrator layer
- [ ] 🟠 Live item
EOF
dormant_pick "$LAYERS_OK" '- [ ] 🔴 Item in an orchestrator-free section' \
  "a layer name inside a longer word does not make a dormant heading" <<'EOF'
## Orchestrators-elsewhere notes
- [ ] 🔴 Item in an orchestrator-free section
EOF
for _lj in '' '{"layers": [' '{"layers":[{"name":"o","status":"load-bearing","paths":["orchestrator"]}]}'; do
  dormant_pick "$_lj" '- [ ] 🔴 Wire `orchestrator/reactions.py`' \
    "control: no layers.json, an unreadable one, or no dormant layer skips nothing (${_lj:0:12})" <<'EOF'
### Dormant ideas
- [ ] 🔴 Wire `orchestrator/reactions.py`
- [ ] 🟠 Live item
EOF
done
printf '%s\n' "$LAYERS_OK" > "$TODO_PROJ/docs/layers.json"
printf '%s\n' '- [ ] 🔴 Only `adapters/monitor.py` is open' > "$TODO_PROJ/TODO.md"
assert_not_contains "$(todo_ctx)" "$NEXT_LABEL" "only dormant open items produce no Next TODO line"
rm -f "$TODO_PROJ/docs/layers.json"

cat > "$TODO_PROJ/TODO.md" <<'EOF'
- [ ] 🔴 Unscheduled
## Execution queue
- [x] Finished
- [ ] Owner: decide
- [ ] 🔵 First queued
- [ ] 🟠 Later
## Other
- [ ] 🔴 Unscheduled too
EOF
assert_line "$(todo_ctx)" "$NEXT_LABEL - [ ] 🔵 First queued" "queue order wins after the usual exclusions"
printf '%s\n' '## Execution queue' '## Other' '- [ ] 🔴 Unscheduled' > "$TODO_PROJ/TODO.md"
assert_not_contains "$(todo_ctx)" "$NEXT_LABEL" "empty queue stays empty"
