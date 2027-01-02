package main

import (
	"encoding/json"
	"os"
	"path"
	"path/filepath"
	"regexp"
	"strings"

	"mvdan.cc/sh/v3/syntax"
)

var drop = regexp.MustCompile(`(?i)\bdrop\s+(?:database|table|schema)\b`)
var fullPattern = regexp.MustCompile(`^-[a-zA-Z]*f[a-zA-Z]*$`)

// A comment, redirect or quoted example is not a later operation.
func (s *script) selfKill(pattern string) {
	s.deny("pkill -f " + pattern + " will match the command line of the shell running it, so this kills its own launcher and loses later work. Use a bracketed pattern or run it separately.")
}

func sqlClient(exe string) bool {
	return member(exe, "psql mysql mariadb sqlite3 sqlcmd duckdb clickhouse clickhouse-client bq sqlplus pgcli")
}

func (s *script) commandRules(st *syntax.Stmt, a []word) {
	exe := path.Base(a[0].s)
	if s.pendingKill != "" && !(len(a) == 1 && member(exe, "true :")) {
		s.selfKill(s.pendingKill)
		return
	}
	if exe == "pgrep" {
		for _, v := range a[1:] {
			s.searches[v.s] = true
		}
	}
	// Restrict payload checks to tools that actually interpret SQL or scripts.
	if sqlClient(exe) {
		if drop.MatchString(join(a[1:])) || drop.MatchString(s.stdin(st)) {
			s.deny("SQL DROP statement blocked. Review destructive SQL manually.")
		}
	}
	switch exe {
	case "DROP", "drop":
		if drop.MatchString(join(a)) {
			s.deny("SQL DROP statement blocked. Review destructive SQL manually.")
		}
	case "pkill":
		if len(a) < 3 || !(a[1].s == "--full" || fullPattern.MatchString(a[1].s)) {
			return
		}
		pat := a[2].s
		if pat != "" {
			if s.depth > 0 || (!strings.Contains(pat, "[") && s.searches[pat]) {
				s.selfKill(pat)
			}
			if !strings.Contains(pat, "[") {
				s.pendingKill = pat
			}
		}
	case "gh":
		if s.runtime != "codex" && !s.remote {
			s.pullRequest(a)
		}
	}
	if member(exe, "npm npx pnpm yarn bun bunx rake bundle pipenv python python3 uv make env") || strings.Contains(exe, ":") || len(a) > 1 {
		s.migration(a)
	}
}

// A generated file can reach an external launcher whose implementation
// is unknown. Mark it for review only if the client enforces this rule.
func (s *script) migrationText(text string) bool {
	if s.runtime == "codex" {
		text = strings.ToLower(text)
	}
	for _, pattern := range s.Migrations {
		if strings.Contains(text, pattern) {
			return !s.devMode()
		}
	}
	return false
}

func (s *script) devMode() bool {
	home, _ := os.UserHomeDir()
	dir := ".claude"
	if s.runtime == "codex" {
		dir = ".clade"
	}
	info, err := os.Stat(filepath.Join(home, dir, ".dev-mode"))
	return err == nil && (s.runtime == "codex" || info.Mode().IsRegular())
}

func (s *script) migration(a []word) {
	exe := path.Base(a[0].s)
	if member(exe, "npm pnpm yarn bun bunx bundle") {
		a = skipOpts(a[1:], "--prefix --filter -C --dir --workspace -w --cwd")
		if member(at(a, 0), "run run-script exec x dlx") {
			a = skipOpts(a[1:], "")
		}
	} else if member(exe, "python python3") && at(a, 1) == "-m" {
		a = a[2:]
	}
	if len(a) == 0 {
		return
	}
	name := path.Base(a[0].s)
	next := at(a, 1)
	if s.runtime == "codex" {
		name = strings.ToLower(name)
		next = strings.ToLower(next)
	}
	for _, pattern := range s.Migrations {
		if pattern != name && pattern != name+" "+next {
			continue
		}
		if s.devMode() {
			return
		}
		s.deny("Database migration detected (" + pattern + "). Review it manually.")
		return
	}
}

var commitID = regexp.MustCompile(`^[0-9a-f]{40}(?:[0-9a-f]{24})?$`)

func (s *script) pullRequest(words []word) {
	args := skipOpts(words[1:], "-R --repo")
	if at(args, 0) != "pr" || s.cwd == "" {
		return
	}
	args = skipOpts(args[1:], "-R --repo")
	if at(args, 0) != "create" {
		return
	}
	ref := "HEAD"
	for i := 1; i < len(args); i++ {
		v := args[i].s
		if v == "--" {
			break
		}
		if member(v, "--help -h --dry-run") {
			return
		}
		switch {
		case v == "-H" || v == "--head":
			i++
			ref = "refs/heads/" + at(args, i)
		case strings.HasPrefix(v, "--head="):
			ref = "refs/heads/" + strings.TrimPrefix(v, "--head=")
		case strings.HasPrefix(v, "-H"):
			ref = "refs/heads/" + v[2:]
		case member(v, "-a --assignee -B --base -b --body -F --body-file -l --label -m --milestone -p --project --recover -R --repo -r --reviewer -T --template -t --title"):
			i++
		}
	}
	top := git(s.cwd, "rev-parse", "--show-toplevel")
	if top == "" {
		return
	}
	files, _ := os.ReadDir(filepath.Join(top, ".github", "workflows"))
	for _, f := range files {
		if !member(filepath.Ext(f.Name()), ".yml .yaml") {
			continue
		}
		var head string
		if ref == "HEAD" {
			head = git(s.cwd, "rev-parse", "--verify", "HEAD")
		} else {
			head = git(s.cwd, "show-ref", "--verify", "--hash", ref)
		}
		common := git(s.cwd, "rev-parse", "--path-format=absolute", "--git-common-dir")
		if !commitID.MatchString(head) || common == "" || !certified(common, head) {
			s.deny("No passing local gate for this head. Run ci-local.py --json on the clean commit before opening the PR.")
		}
		return
	}
}

func certified(common, head string) bool {
	data, err := os.ReadFile(filepath.Join(common, "clade-gate", head+".json"))
	if err != nil {
		return false
	}
	var record struct {
		Head    string
		Dirty   bool
		Verdict *string
		Left    []any `json:"left_out"`
		Flaky   []any
		Exit    *int
	}
	if json.Unmarshal(data, &record) != nil || record.Head != head || record.Dirty || len(record.Left) != 0 || len(record.Flaky) != 0 {
		return false
	}
	if record.Verdict != nil {
		return *record.Verdict == "pass"
	}
	return record.Exit != nil && *record.Exit == 0
}
