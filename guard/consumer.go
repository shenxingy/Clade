package main

import (
	"maps"
	"path"
	"slices"
	"strconv"
	"strings"

	"mvdan.cc/sh/v3/syntax"
)

func join(a []word) string {
	var b strings.Builder
	for i, x := range a {
		if i != 0 {
			b.WriteByte(' ')
		}
		b.WriteString(x.s)
	}
	return b.String()
}

func member(v, list string) bool {
	return strings.Contains(" "+list+" ", " "+v+" ") && v != "" && !strings.Contains(v, " ")
}

func at(a []word, i int) string {
	if i < 0 || i >= len(a) {
		return ""
	}
	return a[i].s
}

func skipOpts(a []word, values string) []word {
	for len(a) > 0 {
		v := a[0].s
		if v == "--" {
			return a[1:]
		}
		if v == "-" || !strings.HasPrefix(v, "-") {
			break
		}
		a = a[1:]
		if member(v, values) && len(a) > 0 {
			a = a[1:]
		}
	}
	return a
}

func assignment(v string) bool { n, _, ok := strings.Cut(v, "="); return ok && variable.MatchString(n) }

// Follow known executors. An argument that merely mentions a program is data.
func unwrap(a []word) []word {
	for len(a) > 0 {
		var values string
		switch path.Base(a[0].s) {
		case "env":
			values = "-u --unset -C --chdir -S --split-string"
		case "timeout", "gtimeout":
			a = skipOpts(a[1:], "-s --signal -k --kill-after")
			if len(a) == 0 {
				return nil
			}
			a = a[1:]
			continue
		case "sudo", "doas":
			values = "-u -g -h -p -C -D -R -T -r -t -U --user --group --host --prompt --chdir --chroot --role --type"
		case "nice", "ionice":
			values = "-n -c --adjustment --class --classdata"
		case "command", "builtin", "exec", "nohup", "time", "setsid", "npx", "chronic", "noglob", "nocorrect", "disown", "stdbuf":
			values = "-a -o -i -e -f --format"
		case "uv", "poetry", "pdm", "pipenv", "hatch", "rye", "pixi":
			if at(a, 1) != "run" {
				return a
			}
			a = a[1:]
			values = "--project --directory --with --python"
		case "pnpm", "yarn":
			if !member(at(a, 1), "exec dlx") {
				return a
			}
			a = a[1:]
		default:
			return a
		}
		a = skipOpts(a[1:], values)
		for len(a) > 0 && assignment(a[0].s) {
			a = a[1:]
		}
	}
	return a
}

func (s *script) file(name string) string {
	if path.IsAbs(name) {
		return path.Clean(name)
	}
	return path.Join(s.cwd, name)
}

// Preserve an unknown stream as data. Consult the legacy guard only if
// that stream reaches an interpreter or another policy-sensitive consumer.
type stream struct {
	text    string
	unknown bool
	program bool
}

func (s *script) consume(data stream) string {
	if data.unknown {
		s.fallback = true
		return ""
	}
	return data.text
}

func (s *script) stored(name string) string {
	data, ok := s.files[s.file(name)]
	if !ok && ((s.editedProgram && programPath(name)) || (s.remote && s.pending[path.Base(name)] > 0)) {
		// A generated program is being launched through a path we cannot
		// resolve. Do not guess at the contents of a different file.
		s.fallback = true
	}
	return s.consume(data)
}

func (s *script) stdin(st *syntax.Stmt) string {
	return s.consume(s.input(st))
}

func (s *script) input(st *syntax.Stmt) stream {
	for i := len(st.Redirs) - 1; i >= 0; i-- {
		r := st.Redirs[i]
		if r.N != nil && r.N.Value != "0" {
			continue
		}
		switch r.Op {
		case syntax.Hdoc, syntax.DashHdoc:
			if r.Hdoc == nil {
				return stream{}
			}
			return stream{text: s.text(r.Hdoc)}
		case syntax.WordHdoc:
			return stream{text: s.word(r.Word).s}
		case syntax.RdrIn:
			return s.files[s.file(s.expandLiteral(s.word(r.Word)).s)]
		}
	}
	from := s.pipes[st]
	if from == nil {
		return stream{text: s.inherited}
	}
	for {
		b, ok := from.Cmd.(*syntax.BinaryCmd)
		if !ok {
			break
		}
		from = b.Y
	}
	c, ok := from.Cmd.(*syntax.CallExpr)
	if !ok {
		return stream{}
	}
	a := unwrap(s.words(c))
	if len(a) == 0 {
		return stream{}
	}
	return s.output(from, a)
}

func (s *script) output(from *syntax.Stmt, a []word) stream {
	switch path.Base(a[0].s) {
	case "echo":
		return stream{text: join(skipOpts(a[1:], "")) + "\n"}
	case "printf":
		args := skipOpts(a[1:], "")
		if len(args) == 0 {
			return stream{}
		}
		if len(args) == 1 {
			return stream{text: ansi(args[0].s)}
		}
		var b strings.Builder
		format := ansi(args[0].s)
		spec := strings.Split(format, "%s")
		if len(spec) < 2 {
			return stream{unknown: true}
		}
		for i := 1; i < len(args); {
			b.WriteString(spec[0])
			for _, literal := range spec[1:] {
				v := at(args, i)
				i++
				if len(literal)+b.Len()+len(v) > s.Source {
					return stream{unknown: true}
				}
				b.WriteString(v)
				b.WriteString(literal)
			}
		}
		return stream{text: b.String()}
	case "cat":
		files := skipOpts(a[1:], "")
		if len(files) == 0 {
			return s.input(from)
		}
		var buf strings.Builder
		for _, f := range files {
			part, found := s.files[s.file(s.expandLiteral(f).s)]
			if !found && s.editedProgram && programPath(f.s) {
				return stream{unknown: true}
			}
			if f.s == "-" {
				part = s.input(from)
			}
			if part.unknown || len(part.text) > s.remaining-buf.Len() {
				return stream{unknown: true}
			}
			buf.WriteString(part.text)
		}
		s.remaining -= buf.Len()
		return stream{text: buf.String()}
	case "tee":
		return s.input(from)
	}
	return stream{}
}

func (s *script) filesWritten(st *syntax.Stmt, a []word) {
	name := path.Base(a[0].s)
	if name != "tee" && len(st.Redirs) == 0 {
		return
	}
	// A heredoc alone does not create a file. Only collect output if a
	// later consumer can refer to it. Avoid interpreting an unused format.
	writes := name == "tee"
	for _, r := range st.Redirs {
		if r.Op == syntax.RdrOut || r.Op == syntax.AppOut || r.Op == syntax.ClbOut {
			writes = true
		}
	}
	if !writes {
		return
	}
	s.configFile(st)
	data := s.output(st, a)
	if name == "tee" {
		for _, f := range skipOpts(a[1:], "") {
			s.save(f.s, data, has(a[1:], "-a --append"))
		}
	}
	for _, r := range st.Redirs {
		if r.Op == syntax.RdrOut || r.Op == syntax.AppOut || r.Op == syntax.ClbOut {
			s.save(s.expandLiteral(s.word(r.Word)).s, data, r.Op == syntax.AppOut)
		}
	}
}

func (s *script) save(name string, data stream, appending bool) {
	dst := s.file(name)
	previous := s.files[dst]
	if appending && (previous.text != "" || previous.unknown) {
		if previous.unknown || data.unknown || len(previous.text)+len(data.text) > s.remaining {
			data = stream{unknown: true}
		} else {
			s.remaining -= len(previous.text) + len(data.text)
			data.text = previous.text + data.text
		}
	}
	// Even an empty truncating write replaces the previous contents.
	base := path.Base(dst)
	if previous.program {
		s.pending[base]--
		if s.pending[base] == 0 {
			delete(s.pending, base)
		}
	}
	data.program = drop.MatchString(data.text) || s.migrationText(data.text) ||
		cleanupText.MatchString(data.text) || (s.editedProgram && data.unknown)
	if data.program {
		if s.pending == nil {
			s.pending = make(map[string]int)
		}
		s.pending[base]++
	}
	s.files[dst] = data
}

// Resolve the output of a single, literal producer only at a shell source
// boundary. A substitution used as an ordinary argument stays data.
func (s *script) shellSource(w word) string {
	sub := w.substitution
	if sub == nil || s.text(sub) != w.s || len(sub.Stmts) != 1 {
		return w.s
	}
	st := sub.Stmts[0]
	if call, ok := st.Cmd.(*syntax.CallExpr); ok && len(st.Redirs) == 0 {
		args := unwrap(s.words(call))
		if len(args) > 0 && member(path.Base(args[0].s), "cat echo printf") {
			return strings.TrimRight(s.consume(s.output(st, args)), "\n")
		}
	}
	return w.s
}

func (s *script) shell(st *syntax.Stmt, args []word, remote bool) {
	for i := 0; i < len(args); i++ {
		w := args[i].s
		if member(w, "-o +o -O +O --rcfile --init-file") {
			i++
			continue
		}
		if w == "-" || w == "-s" {
			break
		}
		if w == "--" {
			if i+1 < len(args) {
				s.parse(s.stored(args[i+1].s), s.depth+1, remote)
				return
			}
			break
		}
		if strings.HasPrefix(w, "-") || strings.HasPrefix(w, "+") {
			if !strings.HasPrefix(w, "--") && strings.Contains(w, "c") {
				if i+1 < len(args) {
					s.parseWithArgs(s.shellSource(args[i+1]), s.depth+1, remote, s.stdin(st), args[i+2:])
				}
				return
			}
			continue
		}
		if w != "/dev/stdin" && w != "/dev/fd/0" {
			s.parse(s.stored(w), s.depth+1, remote)
			return
		}
		break
	}
	s.parse(s.stdin(st), s.depth+1, remote)
}

func (s *script) find(st *syntax.Stmt, c *syntax.CallExpr, a []word) {
	for i := 1; i < len(a); i++ {
		if !member(a[i].s, "-exec -execdir -ok -okdir") {
			continue
		}
		j := i + 1
		for j < len(a) && a[j].s != ";" && a[j].s != "+" {
			j++
		}
		args := slices.Clone(a[i+1 : j])
		for k := range args {
			if args[k].s == "{}" && len(a) > 1 {
				args[k] = a[1]
			}
		}
		if len(args) > 0 {
			s.call(st, c, args)
		}
		i = j
	}
}

func (s *script) call(st *syntax.Stmt, c *syntax.CallExpr, a []word) {
	if s.wrappers > s.Nesting {
		s.fallback = true
		return
	}
	s.wrappers++
	defer func() { s.wrappers-- }()
	if len(a) > 0 && member(path.Base(a[0].s), "sudo doas su runuser") && len(st.Redirs) > 0 && (len(a) == 1 || member(a[1].s, "-i -s --shell --login")) {
		s.parse(s.stdin(st), s.depth+1, s.remote)
	}
	if len(a) == 0 {
		if len(st.Redirs) > 0 {
			s.filesWritten(st, []word{{s: ":"}})
		}
		for _, v := range c.Assigns {
			s.assign(v)
		}
		return
	}
	for i, w := range a {
		a[i] = s.expandLiteral(w)
	}
	if body := s.functions[a[0].s]; body != nil {
		s.function(st, body, a[1:])
		return
	}
	orig := a
	a = unwrap(a)
	if len(a) == 0 {
		return
	}
	s.commandTraps(st, orig, a)
	exe := path.Base(a[0].s)
	s.checkLauncher(a)
	if exe == "git" || exe == "npm" {
		s.shared(exe, a)
	}
	s.mounts(exe, a[1:])
	s.commandRules(st, a)
	if slices.Contains(s.Shells, exe) {
		s.shell(st, a[1:], s.remote)
		return
	}
	switch exe {
	case "docker", "podman":
		if at(a, 1) == "exec" {
			tail := skipOpts(a[2:], "-e --env --env-file -u --user -w --workdir --detach-keys")
			if len(tail) > 1 {
				if tail[1].dynamic && drop.MatchString(join(tail[2:])) {
					s.fallback = true
				}
				s.call(st, c, tail[1:])
			}
		}
	case "git":
		s.push(c, a)
	case "rm":
		s.remove(a[1:])
	case "cat", "tee", "echo", "printf", ":":
		s.filesWritten(st, a)
	case "cd", "pushd":
		target := at(skipOpts(a[1:], ""), 0)
		if target == "" {
			target = "~"
		}
		s.cwd = resolve(s.cwd, target)
	case "eval":
		s.parse(join(skipOpts(a[1:], "")), s.depth+1, s.remote)
	case "su", "runuser":
		for j, x := range a {
			if member(x.s, "-c --command") {
				s.parse(at(a, j+1), s.depth+1, s.remote)
				return
			}
		}
	case "ssh":
		tail := skipOpts(a[1:], "-B -b -c -D -E -e -F -I -i -J -L -l -m -O -o -p -Q -R -S -W -w")
		if len(tail) > 1 {
			s.parseWithInput(join(tail[1:]), s.depth+1, true, s.stdin(st))
		} else {
			s.parse(s.stdin(st), s.depth+1, true)
		}
	case "gcloud":
		if at(a, 1) == "compute" && at(a, 2) == "ssh" {
			for i, arg := range a[3:] {
				name, value, attached := strings.Cut(arg.s, "=")
				if name == "--command" {
					if !attached {
						value = at(a, i+4)
					}
					// Inspect remote cleanup only. Local process and checkout
					// heuristics cannot describe the remote host.
					if cleanupText.MatchString(value) {
						s.parseWithInput(value, s.depth+1, true, s.stdin(st))
					}
					break
				}
			}
		}
	case "scp", "rsync":
		if len(a) > 2 && strings.Contains(a[len(a)-1].s, ":") {
			_, dst, _ := strings.Cut(a[len(a)-1].s, ":")
			for _, src := range a[1 : len(a)-1] {
				if text, ok := s.files[s.file(src.s)]; ok {
					name := dst
					if dst == "" || strings.HasSuffix(dst, "/") || dst == "." {
						name = path.Join(dst, path.Base(src.s))
					}
					s.save(name, text, false)
				}
			}
		}
	case "find":
		s.find(st, c, a)
	case "python", "python3":
		s.python(st, a[1:])
	case "node", "nodejs":
		s.node(st, a[1:])
	case "pytest":
		s.pytest(a[1:])
	case "xargs":
		s.xargs(st, c, a[1:])
	case "source", ".":
		s.parse(s.stored(at(a, 1)), s.depth+1, s.remote)
	default:
		if strings.Contains(a[0].s, "/") {
			s.parse(s.stored(a[0].s), s.depth+1, s.remote)
		}
	}
}

// Walk a function at the call site. Keep argument boundaries intact and
// restore the caller's positional parameters after a nested invocation.
func (s *script) function(st, body *syntax.Stmt, args []word) {
	size := len(s.text(body))
	if size > s.remaining || s.depth >= s.Nesting {
		s.fallback = true
		return
	}
	s.remaining -= size
	outer, active, stdin, vars := s.positional, s.active, s.inherited, s.literals
	s.positional = args
	s.literals = maps.Clone(vars)
	for i := range outer {
		delete(s.literals, strconv.Itoa(i+1))
	}
	for i, w := range args {
		s.literals[strconv.Itoa(i+1)] = w.s
	}
	s.inherited = s.stdin(st)
	s.depth++
	s.walk(body)
	s.depth--
	s.positional, s.active, s.inherited, s.literals = outer, active, stdin, vars
}
