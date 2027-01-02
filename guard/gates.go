package main

import (
	"path"
	"regexp"
	"strings"

	"mvdan.cc/sh/v3/syntax"
)

// Capture status flow per statement. A separator loses an unchecked result,
// and a pipeline without pipefail replaces it with the last stage's result.
type flow struct {
	gate, filter                  string
	strict, pipefail, lost, anded bool
}

const valueOpts = "-C --prefix --filter -F --dir --cwd -w --workspace -f --file --makefile -j --jobs --manifest-path -p --package -R --repo"

var makeGate = regexp.MustCompile(`^(tests?|check)([-_:].*)?$`)
var gateScript = regexp.MustCompile(`^(gate.*\.(sh|py)|ci-local\.py)$`)

func gateAction(a []word) (gate, deliver string) {
	if len(a) == 0 {
		return
	}
	name := path.Base(a[0].s)
	if strings.HasPrefix(name, "python") || name == "pypy3" {
		for i := 1; i < len(a); i++ {
			if a[i].s == "-c" {
				return
			}
			if a[i].s == "-m" {
				if at(a, i+1) == "pytest" {
					gate = "python -m pytest"
				}
				return
			}
			if !strings.HasPrefix(a[i].s, "-") {
				return gateAction(a[i:])
			}
		}
		return
	}
	if member(name, "bash sh zsh dash ksh") {
		if len(a) > 1 && strings.HasPrefix(a[1].s, "-") && strings.Contains(a[1].s, "c") {
			return
		}
		args := skipOpts(a[1:], "-o -O")
		if len(args) == 0 {
			return
		}
		file := path.Base(args[0].s)
		if file == "ci-local.sh" {
			gate = file
		} else if strings.HasSuffix(file, ".sh") || file == "committer" {
			return gateAction(args)
		}
		return
	}
	args := skipOpts(a[1:], valueOpts)
	sub := at(args, 0)
	switch name {
	case "pytest", "py.test":
		gate = "pytest"
	case "committer", "committer.sh":
		deliver = "committer"
	case "land-pr.py":
		deliver = name
	case "delivery.py":
		if sub == "ready" {
			gate = "delivery.py ready"
		}
	case "git":
		v := at(skipOpts(a[1:], "-C -c --git-dir --work-tree --namespace --config-env"), 0)
		if member(v, "commit push") {
			deliver = "git " + v
		}
	case "gh":
		if sub == "pr" && at(skipOpts(args[1:], valueOpts), 0) == "merge" {
			deliver = "gh pr merge"
		}
	case "npm", "pnpm", "yarn", "bun":
		if member(sub, "test t tst") || (member(sub, "run run-script") && strings.HasPrefix(at(skipOpts(args[1:], valueOpts), 0), "test")) {
			gate = name + " test"
		}
	case "make", "gmake":
		for _, x := range args {
			if makeGate.MatchString(x.s) {
				gate = name + " " + x.s
				break
			}
		}
	case "xcodebuild":
		for _, x := range a[1:] {
			if member(x.s, "test test-without-building") {
				gate = name + " test"
				break
			}
		}
	case "cargo", "go":
		if sub == "test" || (name == "cargo" && sub == "nextest") {
			gate = name + " " + sub
		}
	default:
		if gateScript.MatchString(name) {
			gate = name
		}
	}
	return
}

func (f *flow) options(a []word) {
	cmd := at(a, 0)
	if !member(cmd, "set setopt unsetopt") {
		return
	}
	for i := 1; i < len(a); i++ {
		v := a[i].s
		on := cmd != "unsetopt"
		if cmd == "set" {
			if len(v) < 2 || (v[0] != '-' && v[0] != '+') {
				continue
			}
			on = v[0] == '-'
			if strings.Contains(v, "e") {
				f.strict = on
			}
			if !strings.HasSuffix(v, "o") {
				continue
			}
			i++
			v = at(a, i)
		} else {
			v = strings.ToLower(strings.ReplaceAll(v, "_", ""))
			if strings.HasPrefix(v, "no") {
				on = !on
				v = v[2:]
			}
		}
		if v == "errexit" {
			f.strict = on
		}
		if v == "pipefail" {
			f.pipefail = on
		}
	}
}

func (f *flow) clear() { *f = flow{strict: f.strict, pipefail: f.pipefail} }

func (s *script) gateList(f *flow, stmts []*syntax.Stmt) {
	for i, st := range stmts {
		if i != 0 && f.gate != "" && (!f.strict || f.anded) {
			f.lost = true
		}
		s.gateStmt(f, st)
	}
}

func (s *script) gateStmt(f *flow, st *syntax.Stmt) {
	if st.Background {
		f.clear()
		return
	}
	if st.Negated {
		// ! inverts this pipeline's result. Walk it for delivery and explicit
		// status checks, but don't let its gates or filters replace a pending
		// result. Shell option changes still take effect.
		inner := *f
		s.gateCommand(&inner, st.Cmd)
		f.strict, f.pipefail = inner.strict, inner.pipefail
		if inner.gate == "" {
			f.clear()
		}
		return
	}
	s.gateCommand(f, st.Cmd)
}

func (s *script) gateCommand(f *flow, cmd syntax.Command) {
	switch c := cmd.(type) {
	case *syntax.BinaryCmd:
		s.gateStmt(f, c.X)
		switch c.Op {
		case syntax.OrStmt:
			f.clear()
		case syntax.AndStmt:
			if f.gate != "" {
				f.anded = true
			}
		case syntax.Pipe, syntax.PipeAll:
			if f.gate != "" && !f.pipefail {
				f.filter = "filter"
				if call, ok := c.Y.Cmd.(*syntax.CallExpr); ok {
					f.filter = path.Base(at(unwrap(s.words(call)), 0))
				}
			}
		}
		s.gateStmt(f, c.Y)
	case *syntax.Block:
		s.gateList(f, c.Stmts)
	case *syntax.Subshell:
		pf, ee := f.pipefail, f.strict
		s.gateList(f, c.Stmts)
		f.pipefail = pf
		f.strict = ee
	case *syntax.IfClause:
		s.gateList(f, c.Cond)
		f.anded = true
		s.gateList(f, c.Then)
		f.clear()
		for alt := c.Else; alt != nil; alt = alt.Else {
			s.gateList(f, alt.Cond)
			s.gateList(f, alt.Then)
			f.clear()
		}
	case *syntax.WhileClause:
		s.gateList(f, c.Cond)
		f.anded = true
		s.gateList(f, c.Do)
		f.clear()
	case *syntax.ForClause:
		s.gateList(f, c.Do)
		f.clear()
	case *syntax.CallExpr:
		a := unwrap(s.words(c))
		f.options(a)
		syntax.Walk(c, func(n syntax.Node) bool {
			switch x := n.(type) {
			case *syntax.CmdSubst:
				s.gateList(f, x.Stmts)
				return false
			case *syntax.ParamExp:
				if x.Param != nil && member(x.Param.Value, "? PIPESTATUS pipestatus") && !member(at(a, 0), "echo print printf") {
					f.clear()
				}
			}
			return true
		})
		gate, action := gateAction(a)
		if f.gate != "" && action != "" {
			if f.lost {
				s.deny("A gate and a commit, push or merge are joined by ';' or a line break: '" + action + "' runs whether or not '" + f.gate + "' passed. Check the exit status before delivery.")
			} else if f.filter != "" {
				s.deny("A gate's exit status is lost before a commit, push or merge: '" + f.gate + "' is piped into '" + f.filter + "'. Use set -o pipefail or read the gate result first.")
			}
			f.clear()
		}
		if gate != "" && !f.lost && f.filter == "" {
			f.gate = gate
			f.anded = false
		}
	}
}
