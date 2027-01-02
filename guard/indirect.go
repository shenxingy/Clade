package main

import (
	"regexp"
	"slices"
	"strings"

	"mvdan.cc/sh/v3/syntax"
)

// Do not expand the stream as shell code. xargs forms arguments, and only
// an actual downstream consumer, such as sh -c, gives one shell semantics.
func (s *script) xargs(st *syntax.Stmt, c *syntax.CallExpr, a []word) {
	cmd := skipOpts(a, "-a -E -I -L -n -P -s -d --arg-file --max-args --replace --max-procs --delimiter")
	if len(cmd) == 0 {
		return
	}
	opts := a[:len(a)-len(cmd)]
	placeholder := ""
	for i, w := range opts {
		switch {
		case w.s == "-I":
			placeholder = at(opts, i+1)
		case w.s == "-i" || w.s == "--replace":
			placeholder = "{}"
		case strings.HasPrefix(w.s, "-I"):
			placeholder = w.s[2:]
		case strings.HasPrefix(w.s, "--replace="):
			placeholder = strings.TrimPrefix(w.s, "--replace=")
		}
	}
	data := s.stdin(st)
	// The child has argv from the pipe, not another copy of the same pipe.
	st = &syntax.Stmt{Cmd: c}
	saved := s.inherited
	s.inherited = ""
	defer func() { s.inherited = saved }()
	if data == "" {
		s.call(st, c, cmd)
		return
	}
	// The stream cannot safely be edited at the consumer's command offset.
	// Refuse a rewrite of a target synthesized from its input.
	if placeholder == "" {
		expanded := slices.Clone(cmd)
		for _, value := range strings.Fields(data) {
			v := strings.Trim(value, "'\"")
			expanded = append(expanded, word{s: v, raw: v, start: -1, end: -1})
		}
		s.call(st, c, expanded)
		return
	}
	budget := s.Source
	for line := range strings.Lines(data) {
		line = strings.TrimSuffix(line, "\n")
		expanded := slices.Clone(cmd)
		for i, w := range cmd {
			n := strings.Count(w.s, placeholder)
			budget -= len(w.s) + n*len(line)
			if budget < 0 {
				s.fallback = true
				return
			}
			if n > 0 {
				v := strings.ReplaceAll(w.s, placeholder, line)
				expanded[i] = word{s: v, raw: v, start: -1, end: -1}
			}
		}
		s.call(st, c, expanded)
	}
}

// Recover literal shell payloads from common Python entry points. Ignore
// comments and other strings, including examples inside multiline strings.
// Do not run Python or try to evaluate arbitrary Python expressions.
var systemCall = regexp.MustCompile(`^(?:os\.(?:system|popen)|subprocess\.(?:getoutput|getstatusoutput))\s*\(\s*`)

func (s *script) python(st *syntax.Stmt, args []word) {
	var text string
	for i, w := range args {
		switch {
		case w.s == "-m":
			if at(args, i+1) == "pytest" {
				s.pytest(args[i+2:])
			}
			return
		case w.s == "-c":
			text = at(args, i+1)
		case w.s == "-":
			text = s.stdin(st)
		case strings.HasPrefix(w.s, "-"):
			continue
		default:
			text = s.stored(w.s)
		}
		break
	}
	if len(args) == 0 {
		text = s.stdin(st)
	}
	s.program(text, false)
	for i := 0; i < len(text); {
		switch text[i] {
		case '#':
			n := strings.IndexByte(text[i:], '\n')
			if n < 0 {
				return
			}
			i += n + 1
		case '\'', '"':
			_, i = pythonString(text, i)
		default:
			if (text[i] != 'o' && text[i] != 's') || (i > 0 && identByte(text[i-1])) {
				i++
				continue
			}
			call := systemCall.FindString(text[i:])
			if call == "" {
				i++
				continue
			}
			i += len(call)
			if i >= len(text) || (text[i] != '\'' && text[i] != '"') {
				s.fallback = true
				return
			}
			code, end := pythonString(text, i)
			i = end
			rest := strings.TrimLeft(text[end:], " \n\t")
			if len(rest) == 0 || (rest[0] != ')' && rest[0] != ',') {
				s.fallback = true
				return
			}
			s.parse(ansi(code), s.depth+1, s.remote)
		}
	}
}

func identByte(b byte) bool {
	return b == '_' || b == '.' || b >= 'A' && b <= 'Z' || b >= 'a' && b <= 'z' || b >= '0' && b <= '9'
}

func pythonString(text string, start int) (string, int) {
	delim := text[start : start+1]
	if triple := strings.Repeat(delim, 3); strings.HasPrefix(text[start:], triple) {
		delim = triple
	}
	begin := start + len(delim)
	for i := begin; i < len(text); i++ {
		if text[i] == '\\' {
			i++
			continue
		}
		if strings.HasPrefix(text[i:], delim) {
			return text[begin:i], i + len(delim)
		}
	}
	return "", len(text)
}
