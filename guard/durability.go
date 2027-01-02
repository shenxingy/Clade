package main

import (
	"path"
	"regexp"
	"strings"

	"mvdan.cc/sh/v3/syntax"
)

var transientPath = regexp.MustCompile(`^(?:(?:/private)?(?:/var)?/tmp/[^/]|(?:/private)?/var/folders/[^/]|(?:~|\$HOME|\$\{HOME\}|/Users/[^/]+|/var/root)/Library/Caches(?:/|$))`)
var unitDirective = regexp.MustCompile(`(?m)^\s*(Exec[a-zA-Z]*|WorkingDirectory|EnvironmentFile|BindPaths|BindReadOnlyPaths|RootDirectory|ReadWritePaths|Volume)=(.*)$`)
var composeSource = regexp.MustCompile(`(?m)^[\t ]*(?:-[\t ]+)?(?:source|src):[\t ]*["']?([^\s"']+)|^[\t ]*-[\t ]+["']?([^:\s"']+):/`)

func (s *script) durable(host, why string) {
	if !transientPath.MatchString(host) || member(host, "/tmp/.X11-unix /tmp/.ICE-unix") {
		return
	}
	s.warn("pre-tool-guardian (warn only): " + why + " depends on " + host + ". Move the host path to durable storage before restart.")
}

func (s *script) mounts(exe string, args []word) {
	if s.runtime != "claude" {
		return
	}
	if exe == "systemctl" {
		for i, w := range args {
			if member(w.s, "link enable") {
				for _, v := range args[i+1:] {
					s.durable(v.s, "a unit file (systemctl link/enable)")
				}
				return
			}
		}
	}
	if member(exe, "docker podman") {
		args = skipOpts(args, "--context -H --host")
		if at(args, 0) == "container" {
			args = args[1:]
		}
		op := at(args, 0)
		if member(op, "run create") && !has(args, "--rm") {
			for i, w := range args {
				name, value, inline := strings.Cut(w.s, "=")
				if !inline {
					value = at(args, i+1)
				}
				if member(name, "-v --volume") || strings.HasPrefix(name, "-v/") {
					if len(name) > 2 && strings.HasPrefix(name, "-v") {
						value = name[2:]
					}
					host, _, _ := strings.Cut(value, ":")
					s.durable(host, "a container bind mount ("+exe+" "+op+" -v)")
				}
				if name == "--mount" {
					for _, pair := range strings.Split(value, ",") {
						k, v, _ := strings.Cut(pair, "=")
						if member(k, "source src") {
							s.durable(v, "a container bind mount ("+exe+" "+op+" --mount)")
						}
					}
				}
			}
		}
		if op != "compose" {
			return
		}
	} else if !member(exe, "docker-compose podman-compose") {
		return
	}
	if !has(args, "up start create run") {
		return
	}
	for i, w := range args {
		name, value, inline := strings.Cut(w.s, "=")
		if !inline {
			value = at(args, i+1)
		}
		if member(name, "-f --file --project-directory") {
			s.durable(value, "a compose project (compose -f)")
		}
	}
}

// A data file can merit configuration advice. This is a format check only,
// restricted to a recognized output file. Its text never becomes shell code.
func (s *script) configFile(st *syntax.Stmt) {
	if s.runtime != "claude" {
		return
	}
	for _, r := range st.Redirs {
		if r.Op != syntax.RdrOut && r.Op != syntax.AppOut {
			continue
		}
		file := s.word(r.Word).s
		base := path.Base(file)
		switch {
		case member(path.Ext(base), ".service .timer .socket .mount .container .volume .target .path"):
			for _, directive := range unitDirective.FindAllStringSubmatch(s.stdin(st), -1) {
				for _, v := range strings.Fields(directive[2]) {
					s.durable(strings.TrimLeft(v, "-@:+!\"'"), "a systemd unit line ("+directive[1]+"=)")
				}
			}
		case strings.Contains(base, "compose") && member(path.Ext(base), ".yaml .yml"):
			for _, m := range composeSource.FindAllStringSubmatch(s.stdin(st), -1) {
				s.durable(m[1]+m[2], "a compose volume")
			}
		}
	}
}
