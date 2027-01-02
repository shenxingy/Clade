package main

import (
	"regexp"
	"slices"
	"strings"
)

func (s *script) remove(args []word) {
	recursive, force, options := false, false, true
	var targets []word
	for _, a := range args {
		v := a.s
		if options && v == "--" {
			options = false
			continue
		}
		if options && strings.HasPrefix(v, "--") {
			opt, _, _ := strings.Cut(v, "=")
			recursive = recursive || opt == "--recursive"
			force = force || opt == "--force"
			continue
		}
		if options && strings.HasPrefix(v, "-") && len(v) > 1 {
			recursive = recursive || strings.ContainsAny(v, "rR")
			force = force || strings.Contains(v, "f")
			continue
		}
		targets = append(targets, a)
	}
	if !recursive || !force {
		return
	}
	// As in the original guards, one unproven operand cancels the depth
	// exemption for a statement containing a protected target.
	hit := false
	shallow := ""
	for _, t := range targets {
		value := s.anchor(t.s)
		if s.protectedPath(value) {
			hit = true
		}
		if shallow == "" && !s.deep(value) {
			shallow = t.raw
		}
	}
	if hit && shallow != "" {
		s.deny("Catastrophic rm -rf blocked on system/home directory. Target: " + shallow + ". Not refused: a literal path two levels below a home directory, or under /tmp or /var/tmp. Check the exact path before continuing.")
		return
	}
	for _, t := range targets {
		if t.subst {
			s.deny("Recursive delete refused: a command substitution decides the target at run time.")
			return
		}
		if (bareGlob.MatchString(t.s) && !strings.ContainsAny(t.raw, "'\"\\")) || t.s == "." || t.s == "./" || t.s == ".." {
			s.deny("Recursive delete refused: a bare glob resolves against the working directory.")
			return
		}
		if t.param == nil || t.param.Param == nil {
			continue
		}
		name := t.param.Param.Value
		if slices.Contains(s.Variables, name) || s.assigned[name] {
			continue
		}
		raw := s.text(t.param)
		if raw != "$"+name && raw != "${"+name+"}" {
			if !strings.HasPrefix(raw, "${"+name+":?") {
				s.deny("Recursive delete refused: the target is unresolved.")
			}
			continue
		}
		if s.depth != 0 || !variable.MatchString(name) {
			s.deny("Recursive delete refused: cannot rewrite a nested target.")
			return
		}
		who := "pre-tool-guardian"
		if s.runtime == "codex" {
			who = "pre_tool_guardian"
		}
		value := "${" + name + ":?" + who + ": refusing a recursive delete on unset " + name + "}"
		s.edits = append(s.edits, edit{int(t.param.Pos().Offset()), int(t.param.End().Offset()), value})
	}
}

var variable = regexp.MustCompile("^[a-zA-Z_][a-zA-Z0-9_]*$")
var bareGlob = regexp.MustCompile("^(?:[.]/?)?[*]+$|^[.]/.*[*]$")
var plainPath = regexp.MustCompile("^~?[A-Za-z0-9._/*+@%=,:-]*$")

func (s *script) anchor(v string) string {
	for _, name := range []string{"$HOME", "${HOME}"} {
		if v == name || strings.HasPrefix(v, name+"/") {
			v = "~" + v[len(name):]
			break
		}
	}
	if !strings.Contains(v, "/") {
		return v
	}
	parts := strings.Split(v, "/")
	clean := parts[:0]
	for i, p := range parts {
		if i > 0 && (p == "" || p == ".") {
			continue
		}
		clean = append(clean, p)
	}
	for len(clean) > 1 && clean[len(clean)-1] == "*" {
		clean = clean[:len(clean)-1]
	}
	if len(clean) == 1 && clean[0] == "" {
		return "/"
	}
	return strings.Join(clean, "/")
}

func (s *script) protectedPath(v string) bool {
	if v == "/" || strings.HasPrefix(v, "~") {
		return true
	}
	if !strings.HasPrefix(v, "/") {
		for _, p := range strings.Split(v, "/") {
			if slices.Contains(s.System, p) || slices.Contains(s.Homes, p) {
				return true
			}
		}
		return false
	}
	root, _, _ := strings.Cut(v[1:], "/")
	return root == "root" || root == ".." || strings.Contains(root, "*") || slices.Contains(s.System, root) || slices.Contains(s.Homes, root) || strings.Contains(v, "/../") || strings.HasSuffix(v, "/..")
}

func (s *script) deep(v string) bool {
	if len(v) > s.Operand || !plainPath.MatchString(v) || v == "/" || strings.Contains("/"+v+"/", "/../") {
		return false
	}
	p := strings.Split(v, "/")
	for i, x := range p {
		if strings.Contains(x, "*") && (i < len(p)-1 || strings.HasPrefix(x, ".")) {
			return false
		}
	}
	var rest []string
	switch {
	case strings.HasPrefix(v, "~"):
		rest = p[1:]
	case len(p) < 2 || p[0] != "":
		return false
	case slices.Contains(s.Homes, p[1]):
		if len(p) < 3 {
			return false
		}
		rest = p[3:]
	case p[1] == "root":
		rest = p[2:]
	case strings.HasPrefix(v, "/var/tmp/"):
		return true
	default:
		return !slices.Contains(s.System, p[1]) && !strings.Contains(p[1], "*")
	}
	return len(rest) >= 2 && (!strings.HasPrefix(rest[0], ".") || len(rest) >= 3)
}
