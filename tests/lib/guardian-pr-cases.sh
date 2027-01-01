#!/usr/bin/env bash
# Real guardian, local repository, real gate. No command under test is executed.
guardian_pr_cases() {
  local repo="$NOREPO_CWD/with workflows" create='gh pr create --title change --body test'
  section "a direct PR in a workflow repository needs a verified head"
  git init -q "$repo" || exit 1
  assert_verdict "no workflows" "$create" ALLOW "$repo"
  mkdir -p "$repo/.github/workflows"
  cat > "$repo/.github/workflows/check.yml" <<'EOF'
name: CI
on: [pull_request]
jobs:
  tiny:
    runs-on: self-hosted
    steps:
      - name: Check
        run: echo checked
EOF
  git -C "$repo" add -- .github/workflows/check.yml || exit 1
  git -C "$repo" -c user.name=Test -c user.email=test@example.com commit -qm first || exit 1
  git -C "$repo" branch checked || exit 1
  assert_verdict "missing proof" "$create" BLOCK "$repo"
  assert_verdict "global repo option" "gh -R owner/repo pr create --fill" BLOCK "$repo"
  assert_verdict "global repo value" "gh --repo=owner/repo pr create --fill" BLOCK "$repo"
  assert_verdict "draft still starts CI" "$create --draft" BLOCK "$repo"
  assert_verdict "literal cd resolves from hook cwd" "cd 'with workflows' && $create" BLOCK "$NOREPO_CWD"
  assert_verdict "example in a quoted argument" "printf '%s' '$create'" ALLOW "$repo"
  assert_verdict "dry run" "gh pr create --dry-run" ALLOW "$repo"
  assert_verdict "read PR" "gh pr view 42" ALLOW "$repo"
  assert_verdict "a title is not an option" "gh pr create --title '--dry-run' --body x" BLOCK "$repo"
  # An apostrophe in a here-document: the words of such a command cannot be split.
  local note=$'cd . && cat > note.md <<\'EOF\'\nIt\'s a github pr note, create nothing.\nEOF\n'
  assert_verdict "a text that cannot be split, no creation" "$note" ALLOW "$repo"
  assert_verdict "a text that cannot be split, and a creation" "$note$create" BLOCK "$repo"
  python3 "$REPO_ROOT/configs/scripts/ci-local.py" --repo "$repo" --json >/dev/null || exit 1
  assert_verdict "passing record" "$create" ALLOW "$repo"
  assert_verdict "unknown named head cannot borrow the current record" "$create --head other" BLOCK "$repo"
  git -C "$repo" -c user.name=Test -c user.email=test@example.com commit -qm second --allow-empty || exit 1
  assert_verdict "a later commit needs a new record" "$create" BLOCK "$repo"
  assert_verdict "explicit local head uses its own record" "$create --head checked" ALLOW "$repo"
  assert_verdict "same when attached" "$create --head=checked" ALLOW "$repo"
  local record="$repo/.git/clade-gate/$(git -C "$repo" rev-parse checked).json"
  printf 'broken\n' > "$record"
  assert_verdict "unreadable record" "$create -H checked" BLOCK "$repo"
}
