package main

import (
	"os"
	"path"
	"regexp"
	"strings"
	"unicode/utf8"

	"mvdan.cc/sh/v3/syntax"
)

type lint struct {
	zsh, split   bool
	array, multi map[string]bool
	ignore       map[*syntax.Stmt]bool
}

func newLint(depth int) lint {
	tool := os.Getenv("CLAUDE_CODE_SHELL")
	if tool == "" {
		tool = os.Getenv("SHELL")
	}
	return lint{zsh: depth == 0 && path.Base(tool) == "zsh", array: map[string]bool{}, multi: map[string]bool{}, ignore: map[*syntax.Stmt]bool{}}
}

func (s *script) trap(msg string) { s.warn("Shell safety (shell traps, warn only): " + msg) }
func (s *script) scalar(w word) string {
	if s.lint.split || !strings.HasPrefix(w.raw, "$") {
		return ""
	}
	name := w.raw[1:]
	if !variable.MatchString(name) || s.lint.array[name] || member(name, "argv path fpath cdpath manpath mailpath module_path pipestatus signals psvar watch fignore historychars") {
		return ""
	}
	return name
}

var modifier = regexp.MustCompile(`^\$([a-zA-Z_][a-zA-Z0-9_]*):(gs|[aAcehlqQPrstu])`)

func (s *script) traps(n syntax.Node) {
	if s.runtime != "claude" {
		return
	}
	switch v := n.(type) {
	case *syntax.BinaryCmd:
		if v.Op == syntax.Pipe {
			if cmd, ok := v.Y.Cmd.(*syntax.CallExpr); ok {
				a := s.words(cmd)
				if at(a, 0) == "grep" && strings.HasPrefix(at(a, 1), "-") && strings.Contains(at(a, 1), "v") {
					s.lint.ignore[v.X] = true
				}
			}
		}
	case *syntax.Stmt:
		if loop, ok := v.Cmd.(*syntax.WhileClause); ok && (s.pipes[v] != nil || inputRedirect(v)) {
			s.readLoop(loop)
		}
	case *syntax.Assign:
		if !s.lint.zsh || v.Name == nil || v.Naked {
			return
		}
		name := v.Name.Value
		if name == "path" {
			s.trap("In zsh path=... replaces the command search path. Use another variable.")
		}
		s.lint.array[name] = v.Array != nil
		if v.Value != nil {
			w := s.word(v.Value)
			s.lint.multi[name] = !w.dynamic && strings.ContainsAny(w.s, " \t")
		}
	case *syntax.DeclClause:
		if !s.lint.zsh {
			return
		}
		array := false
		for _, a := range v.Args {
			value := s.text(a)
			if member(value, "-a -A") {
				array = true
				continue
			}
			if array && variable.MatchString(value) {
				s.lint.array[value] = true
			}
		}
	case *syntax.WordIter:
		if !s.lint.zsh {
			return
		}
		if v.Name != nil && v.Name.Value == "path" {
			s.trap("A loop variable named path replaces PATH in zsh.")
		}
		if len(v.Items) == 1 {
			if name := s.scalar(s.word(v.Items[0])); name != "" {
				s.trap("In zsh for ... in $" + name + " runs ONCE. Use an array or ${=" + name + "}.")
			}
		}
	case *syntax.ParamExp:
		if s.lint.zsh && v.Short {
			if m := modifier.FindStringSubmatch(s.src[int(v.Pos().Offset()):]); m != nil {
				s.trap("zsh applies the :" + m[2] + " modifier. Write ${" + m[1] + "}:" + m[2] + " to preserve the colon.")
			}
		}
	}
}

func (s *script) commandTraps(st *syntax.Stmt, orig, a []word) {
	if s.runtime != "claude" {
		return
	}
	exe := path.Base(a[0].s)
	if exe == "pgrep" && !s.lint.ignore[st] {
		full := false
		for i := 1; i < len(a); i++ {
			v := a[i].s
			if member(v, "-u -U -g -G -P -s -t -F -d --ns --nslist --signal --euid --uid --group --pgroup --parent --session --terminal --pidfile") {
				i++
				continue
			}
			if strings.HasPrefix(v, "-") {
				full = full || v == "--full" || (shortFlags.MatchString(v) && strings.Contains(v, "f"))
				continue
			}
			if full && v != "" && !a[i].dynamic && !strings.ContainsAny(v, "[$") {
				_, n := utf8.DecodeRuneInString(v)
				s.trap("pgrep -f " + v + " also matches its launcher. Use [" + v[:n] + "]" + v[n:] + " or a PID.")
			}
			break
		}
	}
	if !s.lint.zsh {
		return
	}
	if exe == "emulate" || (exe == "setopt" && strings.Contains(strings.ReplaceAll(strings.ToLower(join(a)), "_", ""), "shwordsplit")) {
		s.lint.split = true
	}
	if exe == "read" && has(a[1:], "path") {
		s.trap("In zsh read path replaces PATH. Use another variable.")
	}
	if exe == "set" && at(a, 1) == "--" && len(a) == 3 {
		if name := s.scalar(a[2]); name != "" {
			s.trap("In zsh use set -- ${=" + name + "} for word splitting.")
		}
	}
	if member(exe, "echo printf print eval") {
		return
	}
	for _, w := range orig[1:] {
		name := s.scalar(w)
		if name != "" && s.lint.multi[name] {
			s.trap(path.Base(orig[0].s) + " gets $" + name + " as ONE argument in zsh. Use an array.")
		}
	}
}

func inputRedirect(st *syntax.Stmt) bool {
	for _, r := range st.Redirs {
		if (r.N == nil || r.N.Value == "0") && strings.HasPrefix(r.Op.String(), "<") {
			return true
		}
	}
	return false
}

func reader(a []word) string {
	if len(a) == 0 {
		return ""
	}
	cmd := path.Base(a[0].s)
	if cmd == "ssh" {
		for _, x := range a[1:] {
			if shortFlags.MatchString(x.s) && strings.ContainsAny(x.s, "nf") {
				return ""
			}
		}
		return "ssh"
	}
	if !member(cmd, "git gh gcloud") {
		return ""
	}
	for i, v := range a {
		if cmd == "gcloud" && v.s == "ssh" {
			return "gcloud ssh"
		}
		if v.s == "--stdin" || v.s == "-" || strings.HasSuffix(v.s, "=-") {
			return cmd + " " + v.s
		}
		if member(v.s, "-F --file --body-file --input --data-file") && at(a, i+1) == "-" {
			return cmd + " " + v.s + " -"
		}
	}
	if cmd == "git" && member(at(a, 1), "apply am") && len(a) == 2 {
		return cmd + " " + a[1].s
	}
	if cmd == "gh" && member(at(a, 1), "variable secret") && at(a, 2) == "set" && !has(a, "-b --body -f --env-file") {
		return "gh " + a[1].s + " set"
	}
	return ""
}

func (s *script) readLoop(loop *syntax.WhileClause) {
	if len(loop.Cond) == 0 {
		return
	}
	c, ok := loop.Cond[0].Cmd.(*syntax.CallExpr)
	if !ok {
		return
	}
	a := s.words(c)
	if at(a, 0) != "read" || has(a, "-u") {
		return
	}
	for _, body := range loop.Do {
		piped := map[*syntax.Stmt]bool{}
		syntax.Walk(body, func(n syntax.Node) bool {
			if pipe, ok := n.(*syntax.BinaryCmd); ok && pipe.Op == syntax.Pipe {
				piped[pipe.Y] = true
			}
			st, ok := n.(*syntax.Stmt)
			if !ok || piped[st] || inputRedirect(st) {
				return true
			}
			cmd, ok := st.Cmd.(*syntax.CallExpr)
			if !ok {
				return true
			}
			if what := reader(unwrap(s.words(cmd))); what != "" {
				s.trap(what + " inside a while read loop consumes its input. Redirect stdin or use ssh -n.")
			}
			return true
		})
	}
}
