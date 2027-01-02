package main

import (
	"fmt"
	"os"
	"path/filepath"
	"strconv"
	"strings"
)

func resolve(cwd, name string) string {
	for _, home := range []string{"~", "$HOME", "${HOME}"} {
		if name == home || strings.HasPrefix(name, home+"/") {
			name = os.Getenv("HOME") + name[len(home):]
			break
		}
	}
	if strings.ContainsAny(name, "$*?\x60") || name == "-" {
		return ""
	}
	if filepath.IsAbs(name) {
		return filepath.Clean(name)
	}
	if cwd == "" {
		return ""
	}
	return filepath.Join(cwd, name)
}

func livePeer(top string) string {
	proc := os.Getenv("CLADE_GSC_PROC_ROOT")
	if proc == "" {
		proc = "/proc"
	}
	self := os.Getenv("CLADE_GSC_SELF_PID")
	if self == "" {
		self = strconv.Itoa(os.Getpid())
	}
	excluded := map[string]bool{}
	for len(excluded) < 128 && self != "1" && self != "0" {
		if _, err := strconv.Atoi(self); err != nil || excluded[self] {
			break
		}
		raw, err := os.ReadFile(filepath.Join(proc, self, "stat"))
		if err != nil {
			if len(excluded) == 0 {
				return ""
			}
			break
		}
		excluded[self] = true
		parts := strings.Fields(string(raw[strings.LastIndexByte(string(raw), ')')+1:]))
		if len(parts) < 2 {
			break
		}
		self = parts[1]
	}
	entries, _ := os.ReadDir(proc)
	const agents = "claude codex kimi kimi-cli kimi-code"
	for _, entry := range entries {
		id := entry.Name()
		if _, err := strconv.Atoi(id); err != nil || excluded[id] {
			continue
		}
		dir := filepath.Join(proc, id)
		raw, _ := os.ReadFile(filepath.Join(dir, "comm"))
		name := strings.TrimSpace(string(raw))
		if !member(name, agents) {
			if !member(name, "node nodejs bun deno") && !strings.HasPrefix(name, "python") {
				continue
			}
			cmd, _ := os.ReadFile(filepath.Join(dir, "cmdline"))
			for i, arg := range strings.SplitN(string(cmd), "\x00", 3) {
				if i < 2 && member(filepath.Base(arg), agents) {
					name = filepath.Base(arg)
					break
				}
			}
			if !member(name, agents) {
				continue
			}
		}
		cwd, err := os.Readlink(filepath.Join(dir, "cwd"))
		if err != nil || (cwd != top && !strings.HasPrefix(cwd, top+string(os.PathSeparator))) {
			continue
		}
		nested := false
		for p := cwd; p != top && filepath.Dir(p) != p; p = filepath.Dir(p) {
			if _, err := os.Lstat(filepath.Join(p, ".git")); err == nil {
				nested = true
				break
			}
		}
		if !nested {
			return fmt.Sprintf("PID %s (%s, in %s)", id, name, cwd)
		}
	}
	return ""
}

func has(a []word, opts string) bool {
	for _, v := range a {
		if member(v.s, opts) {
			return true
		}
	}
	return false
}

func branchChange(dir string, args []word) bool {
	var refs []string
	for i, x := range args {
		switch {
		case x.s == "--":
			return i == len(args)-1 && len(refs) == 1 && refs[0] != git(dir, "symbolic-ref", "--short", "-q", "HEAD")
		case member(x.s, "- -b -B --orphan --detach") || strings.HasPrefix(x.s, "--orphan="):
			return true
		case member(x.s, "-p --patch --ours --theirs --pathspec-from-file --help -h") || strings.HasPrefix(x.s, "--pathspec-from-file=") || strings.HasPrefix(x.s, "--conflict="):
			return false
		case shortFlags.MatchString(x.s):
			if strings.ContainsAny(x.s, "bB") {
				return true
			}
			if strings.Contains(x.s, "p") {
				return false
			}
		case !strings.HasPrefix(x.s, "-"):
			refs = append(refs, x.s)
		}
	}
	if len(refs) != 1 || refs[0] == git(dir, "symbolic-ref", "--short", "-q", "HEAD") {
		return false
	}
	return git(dir, "rev-parse", "--verify", "-q", "--end-of-options", refs[0]+"^{commit}") != "" || git(dir, "for-each-ref", "--count=1", "--format=x", "refs/remotes/*/"+refs[0]) != ""
}

func (s *script) shared(exe string, a []word) {
	if s.runtime == "codex" || s.depth > 0 || enabled("CLADE_ALLOW_SHARED_CHECKOUT") {
		return
	}
	dir := s.cwd
	i := 1
	for ; i < len(a) && strings.HasPrefix(a[i].s, "-"); i++ {
		v := a[i].s
		switch {
		case member(v, "-C --work-tree --prefix"):
			i++
			dir = resolve(dir, at(a, i))
		case strings.HasPrefix(v, "--work-tree=") || strings.HasPrefix(v, "--prefix="):
			_, p, _ := strings.Cut(v, "=")
			dir = resolve(dir, p)
		case member(v, "-c --git-dir --namespace --exec-path --config-env"):
			i++
		}
	}
	if dir == "" || i >= len(a) {
		return
	}
	sub, args := a[i].s, a[i+1:]
	warn := false
	if exe == "npm" {
		if !member(sub, "ci clean-install ic install-clean isntall-clean") {
			return
		}
		warn = true
	} else {
		switch sub {
		case "checkout":
		case "switch":
			if has(args, "-h --help") {
				return
			}
		case "stash":
			if len(args) > 0 && !strings.HasPrefix(args[0].s, "-") && !member(args[0].s, "save push apply pop") {
				return
			}
		case "reset":
			if !has(args, "--hard") {
				return
			}
		case "rebase":
			if has(args, "--abort --quit --show-current-patch --edit-todo -h --help") {
				return
			}
		case "pull":
			warn = true
		default:
			return
		}
	}
	top := git(dir, "rev-parse", "--show-toplevel")
	if top == "" {
		return
	}
	info, err := os.Lstat(filepath.Join(top, ".git"))
	if err != nil || !info.IsDir() {
		return
	}
	peer := livePeer(top)
	if peer == "" {
		return
	}
	if sub == "checkout" && !branchChange(dir, args) {
		return
	}
	label := "\x60" + exe + " " + sub + "\x60"
	guidance := " Use git worktree add <new-path> -b <branch> origin/main."
	if warn {
		s.warn("Shared checkout: " + label + " runs in " + top + ", also used by " + peer + "." + guidance)
		return
	}
	s.sharedDeny = "Shared checkout: " + label + " would change the checkout used by " + peer + "." + guidance
}
