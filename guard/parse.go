package main

import (
	"maps"
	"strconv"
	"strings"

	"mvdan.cc/sh/v3/syntax"
)

type word struct {
	s, raw         string
	start, end     int
	param          *syntax.ParamExp
	substitution   *syntax.CmdSubst
	subst, dynamic bool
}

type script struct {
	*guard
	src         string
	depth       int
	remote      bool
	assigned    map[string]bool
	literals    map[string]string
	pipes       map[*syntax.Stmt]*syntax.Stmt
	lint        lint
	cwd         string
	nestedWait  map[*syntax.Stmt]delay
	pendingKill string
	searches    map[string]bool
	wrappers    int
	inherited   string
	active      *syntax.Stmt
	localOnly   map[*syntax.Stmt]bool
	functions   map[string]*syntax.Stmt
	positional  []word
}

func (s *script) text(n syntax.Node) string {
	a, b := int(n.Pos().Offset()), int(n.End().Offset())
	if a < 0 || a > b || b > len(s.src) {
		s.fallback = true
		return ""
	}
	return s.src[a:b]
}

func unescape(v string, quoted bool) string {
	if !strings.Contains(v, "\\") {
		return v
	}
	var b strings.Builder
	for i := 0; i < len(v); i++ {
		if v[i] == '\\' && i+1 < len(v) && (!quoted || strings.ContainsRune("\\$\"\x60\n", rune(v[i+1]))) {
			i++
			if v[i] == '\n' {
				continue
			}
		}
		b.WriteByte(v[i])
	}
	return b.String()
}

func (s *script) word(w *syntax.Word) word {
	t := word{start: int(w.Pos().Offset()), end: int(w.End().Offset()), raw: s.text(w)}
	var b strings.Builder
	var parts func([]syntax.WordPart, bool)
	parts = func(xs []syntax.WordPart, quoted bool) {
		for _, x := range xs {
			switch v := x.(type) {
			case *syntax.Lit:
				b.WriteString(unescape(v.Value, quoted))
			case *syntax.SglQuoted:
				if v.Dollar {
					b.WriteString(ansi(v.Value))
				} else {
					b.WriteString(v.Value)
				}
			case *syntax.DblQuoted:
				parts(v.Parts, true)
			case *syntax.ParamExp:
				if b.Len() == 0 {
					t.param = v
				}
				t.dynamic = true
				b.WriteString(s.text(v))
			case *syntax.CmdSubst, *syntax.ProcSubst:
				t.substitution, _ = x.(*syntax.CmdSubst)
				t.dynamic = true
				t.subst = true
				b.WriteString(s.text(v))
			default:
				t.dynamic = true
				b.WriteString(s.text(v))
			}
		}
	}
	parts(w.Parts, false)
	t.s = b.String()
	return t
}

// Retain a literal value only in the shell where it was assigned. Do not
// evaluate it. Only an executor can turn one of these values into shell code.
func (s *script) assign(v *syntax.Assign) {
	if v.Name == nil || v.Naked {
		return
	}
	name := v.Name.Value
	delete(s.literals, name)
	delete(s.assigned, name)
	if v.Value == nil || v.Append || v.Index != nil {
		return
	}
	w := s.word(v.Value)
	if w.s != "" {
		s.assigned[name] = true
	}
	if !w.dynamic && w.s != "" {
		s.literals[name] = w.s
	}
}

func (s *script) expandLiteral(w word) word {
	if w.param == nil || w.param.Param == nil {
		return w
	}
	name := w.param.Param.Value
	value, ok := s.literals[name]
	raw := s.text(w.param)
	if !ok || (raw != "$"+name && raw != "${"+name+"}") || !strings.HasPrefix(w.s, raw) {
		return w
	}
	if len(value) > s.remaining {
		s.fallback = true
		return w
	}
	s.remaining -= len(value)
	w.s = value + w.s[len(raw):]
	// Never splice edits into an expansion using offsets from its binding.
	w.param = nil
	return w
}

func (s *script) words(c *syntax.CallExpr) []word {
	args := make([]word, 0, len(c.Args))
	for _, a := range c.Args {
		if s.positional != nil && (s.text(a) == "\"$@\"" || s.text(a) == "$@") {
			cost := len(s.positional) * 64
			for _, w := range s.positional {
				cost += len(w.s)
			}
			if cost > s.remaining {
				s.fallback = true
				return nil
			}
			s.remaining -= cost
			args = append(args, s.positional...)
			continue
		}
		args = append(args, s.word(a))
	}
	return args
}

func (g *guard) parse(src string, depth int, remote bool) delay {
	return g.analyze(src, depth, remote, "", g.Cwd, nil)
}

func (g *guard) analyze(src string, depth int, remote bool, stdin, cwd string, pos []word) (d delay) {
	if g.reason != "" || len(src) == 0 {
		return
	}
	if depth > g.Nesting || len(src) > g.remaining || strings.IndexByte(src, 0) >= 0 {
		g.fallback = true
		return
	}
	g.remaining -= len(src)
	variant := syntax.LangZsh
	// Bash has translated strings and the legacy bracket arithmetic form.
	// These spellings have different meanings in zsh.
	if strings.Contains(src, "$\"") || strings.Contains(src, "$[") {
		variant = syntax.LangBash
	}
	f, err := syntax.NewParser(syntax.Variant(variant)).Parse(strings.NewReader(src), "")
	if err != nil {
		g.fallback = true
		return
	}
	s := script{
		guard: g, src: src, depth: depth, remote: remote, cwd: cwd, inherited: stdin,
		lint: newLint(depth), assigned: make(map[string]bool), searches: make(map[string]bool), literals: make(map[string]string),
		nestedWait: make(map[*syntax.Stmt]delay), pipes: make(map[*syntax.Stmt]*syntax.Stmt),
		localOnly: make(map[*syntax.Stmt]bool), functions: make(map[string]*syntax.Stmt),
	}
	for i, w := range pos {
		if !w.dynamic {
			s.literals[strconv.Itoa(i)] = w.s
		}
	}
	if g.runtime != "codex" && depth == 0 && (strings.Contains(src, "commit") || strings.Contains(src, "push") || strings.Contains(src, "merge") || strings.Contains(src, "land-pr")) {
		s.gateList(&flow{}, f.Stmts)
	}
	s.walk(f)
	if g.waitBound() > float64(g.Wait) {
		if depth == 0 {
			s.waitWarning(f)
		} else {
			d = s.waitList(f.Stmts)
		}
	}
	return
}

func (s *script) parse(src string, depth int, remote bool) {
	s.parseWithInput(src, depth, remote, "")
}

func (s *script) parseWithInput(src string, depth int, remote bool, stdin string) {
	s.parseWithArgs(src, depth, remote, stdin, nil)
}
func (s *script) parseWithArgs(src string, depth int, remote bool, stdin string, pos []word) {
	d := s.analyze(src, depth, remote, stdin, s.cwd, pos)
	if d.seconds > 0 && s.active != nil {
		s.nestedWait[s.active] = d
	}
}

func (s *script) walk(f syntax.Node) {
	// The parser owns traversal of substitutions and redirections. Keep
	// assignments and directory changes local to the shell that performed them.
	var restore []func()
	syntax.Walk(f, func(n syntax.Node) bool {
		if n == nil {
			last := len(restore) - 1
			if undo := restore[last]; undo != nil {
				undo()
			}
			restore = restore[:last]
			return true
		}
		if s.reason != "" {
			return false
		}
		if fn, ok := n.(*syntax.FuncDecl); ok && fn.Name != nil {
			// Retain the existing scan of literal operations in the body
			// (including trap handlers). Also resolve calls with arguments.
			s.functions[fn.Name.Value] = fn.Body
		}
		local := false
		switch node := n.(type) {
		case *syntax.Subshell, *syntax.CmdSubst, *syntax.ProcSubst:
			local = true
		case *syntax.Stmt:
			local = node.Background || s.localOnly[node]
		}
		var undo func()
		if local {
			cwd, vars, literals, functions := s.cwd, s.assigned, s.literals, s.functions
			s.assigned = maps.Clone(vars)
			s.literals = maps.Clone(literals)
			s.functions = maps.Clone(functions)
			undo = func() { s.cwd = cwd; s.assigned = vars; s.literals = literals; s.functions = functions }
		}
		restore = append(restore, undo)
		s.traps(n)
		switch node := n.(type) {
		case *syntax.Redirect:
			if (node.Op == syntax.Hdoc || node.Op == syntax.DashHdoc) && !node.ClosePos.IsValid() {
				s.fallback = true
			}
		case *syntax.DeclClause:
			for _, v := range node.Args {
				s.assign(v)
			}
		case *syntax.BinaryCmd:
			if node.Op == syntax.Pipe || node.Op == syntax.PipeAll {
				s.pipes[node.Y] = node.X
				s.localOnly[node.X] = true
				s.localOnly[node.Y] = true
			}
			if node.Op == syntax.OrStmt {
				s.localOnly[node.Y] = true
			}
		case *syntax.Stmt:
			if c, ok := node.Cmd.(*syntax.CallExpr); ok {
				s.active = node
				s.call(node, c, s.words(c))
			} else if node.Cmd == nil && len(node.Redirs) > 0 {
				s.filesWritten(node, []word{{s: ":"}})
			}
		}
		return true
	})
}

func ansi(text string) string {
	var b strings.Builder
	for len(text) > 0 {
		r, wide, rest, err := strconv.UnquoteChar(text, '\'')
		if err != nil {
			b.WriteByte(text[0])
			text = text[1:]
			continue
		}
		if wide || r >= 128 {
			b.WriteRune(r)
		} else {
			b.WriteByte(byte(r))
		}
		text = rest
	}
	return b.String()
}
