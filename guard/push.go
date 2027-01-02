package main

import (
	"context"
	"os/exec"
	"regexp"
	"slices"
	"strings"
	"time"

	"mvdan.cc/sh/v3/syntax"
)

// Only fixed, read-only Git subcommands are used. Git will never receive
// the proposed command or its inline configuration.
func git(cwd string, args ...string) string {
	ctx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
	defer cancel()
	cmd := exec.CommandContext(ctx, "git", append([]string{"-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null"}, args...)...)
	cmd.Dir = cwd
	out, err := cmd.Output()
	if err != nil {
		return ""
	}
	return strings.TrimSpace(string(out))
}

type settings map[string]string

func (m settings) add(pair string, unknown bool) {
	k, v, ok := strings.Cut(pair, "=")
	if !ok {
		v = "true"
	}
	if unknown {
		v = "?"
	}
	m[strings.ToLower(k)] = v
}

var parameter = regexp.MustCompile(`'([^']+)'`)

func (s *script) gitArgs(c *syntax.CallExpr, a []word) ([]word, settings, bool) {
	config := settings{}
	env := map[string]string{}
	for _, ass := range c.Assigns {
		if ass.Name != nil && ass.Value != nil {
			env[ass.Name.Value] = s.word(ass.Value).s
		}
	}
	for _, w := range c.Args {
		if int(w.Pos().Offset()) >= a[0].start {
			break
		}
		if k, v, ok := strings.Cut(s.word(w).s, "="); ok {
			env[k] = v
		}
	}
	for k, v := range env {
		if strings.HasPrefix(k, "GIT_CONFIG_KEY_") {
			val, ok := env["GIT_CONFIG_VALUE_"+strings.TrimPrefix(k, "GIT_CONFIG_KEY_")]
			config.add(v+"="+val, !ok)
		}
		if k == "GIT_CONFIG_PARAMETERS" {
			for _, m := range parameter.FindAllStringSubmatch(v, -1) {
				config.add(m[1], false)
			}
		}
	}
	changed := false
	for i := 1; i < len(a); i++ {
		v := a[i].s
		switch {
		case v == "-c" || v == "--config-env":
			i++
			config.add(at(a, i), v != "-c")
		case strings.HasPrefix(v, "--config-env="):
			config.add(strings.TrimPrefix(v, "--config-env="), true)
		case strings.HasPrefix(v, "-c") && len(v) > 2:
			config.add(v[2:], false)
		case member(v, "-C --git-dir --work-tree --namespace"):
			changed = true
			i++
		case strings.HasPrefix(v, "--git-dir=") || strings.HasPrefix(v, "--work-tree=") || strings.HasPrefix(v, "-C"):
			changed = true
		case !strings.HasPrefix(v, "-"):
			return a[i:], config, changed
		}
	}
	return nil, config, changed
}

func (g *guard) protectedRef(name string) bool {
	for _, branch := range g.Protected {
		for _, prefix := range []string{"", "heads/", "refs/heads/"} {
			target := prefix + branch
			if name == target {
				return true
			}
			if pre, suf, ok := strings.Cut(name, "*"); ok && len(pre)+len(suf) <= len(target) && strings.HasPrefix(target, pre) && strings.HasSuffix(target, suf) {
				return true
			}
		}
	}
	return false
}

var shortFlags = regexp.MustCompile(`^-[a-zA-Z0-9]+$`)

func (s *script) push(c *syntax.CallExpr, a []word) {
	args, cfg, changed := s.gitArgs(c, a)
	if len(args) == 0 {
		return
	}
	label := strings.Join(s.Protected, "/")
	block := func(why string) {
		s.deny("Force push to " + label + " blocked: " + why + ". This destroys shared history.")
	}
	sub := args[0]
	if sub.s != "push" {
		if _, ok := cfg["alias."+strings.ToLower(sub.s)]; ok {
			for k, v := range cfg {
				if strings.HasPrefix(k, "alias.") && (strings.Contains(v, "push") || v == "?") {
					block("an inline alias can push")
					return
				}
			}
		}
		if !sub.dynamic || !strings.Contains(sub.s, "push") {
			return
		}
	}
	var force, plus []word
	lease, all, del, protected, head, computed := false, false, false, false, false, false
	options, remote, refs := true, false, 0
	for i := 1; i < len(args); i++ {
		w := args[i]
		v := w.s
		if options && strings.HasPrefix(v, "-") {
			switch {
			case v == "--":
				options = false
			case v == "--mirror":
				block("it mirrors every remote ref")
				return
			case v == "--force":
				force = append(force, w)
			case strings.HasPrefix(v, "--force-with-lease") || v == "--force-if-includes":
				lease = true
			case v == "--all" || v == "--branches":
				all = true
			case v == "--delete":
				del = true
			case v == "--repo":
				remote = true
				i++
			case strings.HasPrefix(v, "--repo="):
				remote = true
			case member(v, "--receive-pack --exec --push-option -o"):
				i++
			case shortFlags.MatchString(v):
				if strings.Contains(v, "f") {
					force = append(force, w)
				}
				if strings.Contains(v, "d") {
					del = true
				}
			}
			continue
		}
		if !remote {
			remote = true
			continue
		}
		refs++
		if strings.HasPrefix(v, "+") {
			plus = append(plus, w)
			v = v[1:]
		}
		dst := v[strings.LastIndex(v, ":")+1:]
		if s.protectedRef(dst) || v == ":" {
			protected = true
			if strings.HasPrefix(v, ":") && v != ":" {
				del = true
			}
		}
		if dst == "HEAD" || dst == "@" {
			head = true
		}
		computed = computed || w.subst
	}
	forcing := len(force)+len(plus) > 0 || lease
	if refs == 0 {
		for k, v := range cfg {
			if (strings.HasPrefix(k, "remote.") && ((strings.HasSuffix(k, ".push") && (forcing || strings.HasPrefix(v, "+") || v == "?")) || (strings.HasSuffix(k, ".mirror") && v != "false"))) || (k == "push.default" && (v == "matching" || v == "?") && forcing) {
				block("inline Git configuration can force an update")
				return
			}
		}
	}
	if protected && del {
		block("it deletes a protected branch")
		return
	}
	if !forcing {
		return
	}
	if all || protected {
		block("it names " + label)
		return
	}
	if computed || ((refs == 0 || head) && !s.remote && !changed && s.cwd == s.Cwd) {
		if slices.Contains(s.Protected, git(s.Cwd, "symbolic-ref", "--short", "-q", "HEAD")) {
			block("it pushes the current protected branch")
			return
		}
	}
	// Offsets of a nested script are relative to its own decoded string.
	// A protected push was checked above. Never splice those offsets into the parent.
	if s.depth > 0 || sub.dynamic {
		return
	}
	for _, w := range force {
		v := "--force-with-lease"
		if w.s != "--force" {
			if rest := strings.ReplaceAll(w.s, "f", ""); rest != "-" {
				v = rest + " " + v
			}
		}
		s.edits = append(s.edits, edit{w.start, w.end, v})
	}
	for _, w := range plus {
		pos := strings.IndexByte(w.raw, '+')
		if pos < 0 {
			s.deny("Cannot safely edit a computed force refspec.")
			return
		}
		s.edits = append(s.edits, edit{w.start + pos, w.start + pos + 1, ""})
	}
	if len(plus) > 0 && len(force) == 0 && !lease {
		s.edits = append(s.edits, edit{sub.end, sub.end, " --force-with-lease"})
	}
}
