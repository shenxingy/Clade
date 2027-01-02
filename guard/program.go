package main

import (
	"path"
	"regexp"
	"strings"

	"mvdan.cc/sh/v3/syntax"
)

func programPath(name string) bool {
	return member(path.Ext(name), ".sh .bash .zsh .py .js .cjs .mjs .ts")
}

// A script passed to an opaque launcher is different from a file printed,
// copied or searched. The launcher may interpret it or send it to another
// machine. Only request legacy review when a generated input reaches it.
func (s *script) checkLauncher(a []word) {
	name := a[0].s
	switch {
	case a[0].dynamic && strings.HasSuffix(name, ".sh") && s.referencesProgram(name):
		s.fallback = true
		return
	case strings.HasSuffix(name, ".sh") && strings.Contains(name, "/"),
		path.Base(name) == "systemd-run":
		a = a[1:]
	case member(path.Base(name), "sh bash zsh dash ksh"):
		a = skipOpts(a[1:], "")
		if len(a) < 2 || !programPath(a[0].s) {
			return
		}
		a = a[1:]
	case strings.Contains(name, "/") && !strings.Contains(path.Base(name), ".") &&
		!member(path.Base(name), "python python3 node nodejs cat tee echo printf grep rg sed cp mv rsync scp"):
		a = a[1:]
	default:
		return
	}
	for i, arg := range a {
		// Launch scripts may take an interpreter and its command as separate
		// arguments. Reuse the shell parser for that literal command only.
		if member(path.Base(arg.s), "bash sh zsh dash ksh") && member(at(a, i+1), "-c -lc") &&
			cleanupText.MatchString(at(a, i+2)) {
			s.parse(at(a, i+2), s.depth+1, s.remote)
		}
		if len(s.pending) == 0 {
			continue
		}
		if arg.subst && s.referencesProgram(arg.s) {
			s.fallback = true
			return
		}
		// A wrapper can also take one command string, as SSH does.
		for field := range strings.FieldsSeq(arg.s) {
			name := strings.Trim(field, "'\";()")
			if s.pending[path.Base(name)] > 0 {
				s.fallback = true
				return
			}
			if data, ok := s.files[s.file(name)]; ok && programPath(name) && s.referencesProgram(data.text) {
				s.fallback = true
				return
			}
		}
	}
}

func (s *script) referencesProgram(text string) bool {
	for file := range s.pending {
		cost := len(text) + len(file)
		if cost > s.remaining {
			return true
		}
		s.remaining -= cost
		if strings.Contains(text, file) {
			return true
		}
	}
	return false
}

func (s *script) node(st *syntax.Stmt, args []word) {
	for i, w := range args {
		switch {
		case w.s == "-e" || w.s == "--eval":
			s.program(at(args, i+1), true)
		case w.s == "-":
			s.program(s.stdin(st), true)
		case strings.HasPrefix(w.s, "-"):
			continue
		default:
			s.program(s.stored(w.s), true)
		}
		return
	}
	s.program(s.stdin(st), true)
}

func (s *script) pytest(args []word) {
	for _, arg := range args {
		name, _, _ := strings.Cut(arg.s, "::")
		if strings.HasSuffix(name, ".py") {
			s.program(s.stored(name), false)
		}
	}
}

var sqlCall = regexp.MustCompile(`^\.(?:execute|executemany|executescript|exec|query|queryRaw|executeRaw|raw|run)\s*\(\s*`)
var processCall = regexp.MustCompile(`^(?:subprocess\.)?(?:run|call|check_call|check_output|Popen)\s*\(\s*\[\s*`)
var writeText = regexp.MustCompile(`^Path\(\s*["']([^'"]+)["']\s*\)\.write_text\(\s*`)

// Match only through the opening parenthesis. Calls in the argument or
// later in the program still need inspection. A slash in a character class
// or an escaped slash does not end the literal.
var regexpExec = regexp.MustCompile(`^/(?:\\[^\r\n]|\[(?:\\[^\r\n]|[^\]\\\r\n])*\]|[^/\\\[\r\n])+/[dgimsuvy]*\s*\.exec\s*\(`)

// Require an expression start. In a division such as x / y /gi.exec(...)
// the receiver is an identifier, even though its name looks like flags.
func jsLiteralStart(before string) bool {
	before = strings.TrimRight(before, " \t\r\n")
	if before == "" || strings.IndexByte("([{:;,=!?&|>", before[len(before)-1]) >= 0 {
		return true
	}
	prefix, ok := strings.CutSuffix(before, "return")
	return ok && (prefix == "" || strings.IndexByte(" \t\r\n{;", prefix[len(prefix)-1]) >= 0)
}

// Only an indication that unresolved script contents need further review.
// Actual operands and exemptions are evaluated by remove.
var cleanupText = regexp.MustCompile(`\brm\s+-(?:[a-zA-Z]*[rR]|-recursive\b|-force\b|[a-zA-Z]*f\s+-[a-zA-Z-]*[rR])`)

// Editing a script with a cleanup command is common. Escalate an opaque
// edit on this path only for a whole-home operand, never a descendant.
var homeCleanup = regexp.MustCompile(`\brm\s+-[a-zA-Z]+\s+[\\'"]*\$(?:HOME|\{HOME\})[\\'"]*(?:[\s;&|)]|$)`)

// Inspect only a program actually supplied to an interpreter. Skip comments
// and standalone strings so examples in documentation aren't treated as calls.
func (s *script) program(text string, js bool) {
	if len(text) > s.remaining {
		s.fallback = true
		return
	}
	s.remaining -= len(text)
	hasDDL := drop.MatchString(text)
	var replaced, wrote bool
	usesClient := hasDDL && strings.Contains(text, "psql")
	for i := 0; i < len(text); {
		tail := text[i:]
		switch {
		case (!js && text[i] == '#') || (js && strings.HasPrefix(tail, "//")):
			n := strings.IndexByte(tail, '\n')
			if n < 0 {
				return
			}
			i += n + 1
			continue
		case js && strings.HasPrefix(tail, "/*"):
			n := strings.Index(tail[2:], "*/")
			if n < 0 {
				return
			}
			i += n + 4
			continue
		case js && hasDDL && text[i] == '/' && jsLiteralStart(text[:i]):
			if call := regexpExec.FindString(tail); call != "" {
				i += len(call)
				continue
			}
		case quotedProgramByte(text[i]):
			_, i = pythonString(text, i)
			continue
		case text[i] == '.':
			replaced = replaced || strings.HasPrefix(tail, ".replace(")
			wrote = wrote || strings.HasPrefix(tail, ".write(") || strings.HasPrefix(tail, ".write_text(")
			if prefix := sqlCall.FindString(tail); prefix != "" {
				arg := strings.TrimLeft(tail[len(prefix):], "frbuFRBU")
				if hasDDL && !strings.HasPrefix(prefix, ".run") && (len(arg) == 0 || !quotedProgramByte(arg[0])) {
					s.fallback = true
				}
				if len(arg) > 0 && quotedProgramByte(arg[0]) {
					query, _ := pythonString(arg, 0)
					if drop.MatchString(query) {
						s.deny("SQL DROP statement blocked. Review destructive SQL manually.")
						return
					}
				}
			}
		case !js && (i == 0 || text[i-1] == '.' || !identByte(text[i-1])):
			// Dynamic SQL can be bound outside the call. Defer only when
			// the program actually opens a database or launches a client.
			if (hasDDL && strings.HasPrefix(tail, "connect(")) ||
				(usesClient && strings.HasPrefix(tail, "subprocess.")) {
				s.fallback = true
			}
			if m := writeText.FindStringSubmatch(tail); m != nil {
				arg := tail[len(m[0]):]
				if len(arg) > 0 && quotedProgramByte(arg[0]) {
					value, _ := pythonString(arg, 0)
					s.save(m[1], stream{text: ansi(value)}, false)
				}
			}
			if prefix := processCall.FindString(tail); prefix != "" {
				args := tail[len(prefix):]
				if len(args) > 0 && quotedProgramByte(args[0]) {
					cmd, end := pythonString(args, 0)
					if sqlClient(path.Base(cmd)) {
						for {
							args = strings.TrimLeft(args[end:], ", \t\r\n")
							if len(args) == 0 || !quotedProgramByte(args[0]) {
								break
							}
							value, next := pythonString(args, 0)
							if drop.MatchString(value) {
								s.deny("SQL DROP statement blocked. Review destructive SQL manually.")
								return
							}
							end = next
						}
					}
				}
			}
		}
		i++
	}
	// An edit alone is not an invocation. Remember unresolved edits for
	// a subsequent launcher, never for a file display or transfer.
	if wrote && replaced && (strings.Contains(text, ".sh") || strings.Contains(text, "pytest") || usesClient) &&
		(hasDDL || s.migrationText(text) || (cleanupText.MatchString(text) && homeCleanup.MatchString(text))) {
		s.editedProgram = true
	}
}

func quotedProgramByte(b byte) bool {
	return b == '\'' || b == '"' || b == '`'
}
