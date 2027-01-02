// Command clade evaluates hook input. No input word is ever run as a program.
package main

import (
	"bytes"
	"context"
	_ "embed"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"slices"
	"strings"
	"time"
	"unicode/utf8"
)

//go:embed policy.json
var defaults []byte

type policy struct {
	Nesting    int      `json:"nesting"`
	Source     int      `json:"source_bytes"`
	Operand    int      `json:"operand_bytes"`
	Clip       int      `json:"reason_chars"`
	Wait       int      `json:"wait_seconds"`
	DefaultMS  int      `json:"default_timeout_ms"`
	MaxMS      int      `json:"max_timeout_ms"`
	Protected  []string `json:"protected"`
	System     []string `json:"system_dirs"`
	Homes      []string `json:"home_dirs"`
	Shells     []string `json:"shell_names"`
	Variables  []string `json:"shell_variables"`
	Migrations []string `json:"migrations"`
}

func readPolicy(name string) (p policy, err error) {
	data := defaults
	if name != "" {
		data, err = os.ReadFile(name)
		if err != nil {
			return
		}
	}
	d := json.NewDecoder(bytes.NewReader(data))
	d.DisallowUnknownFields()
	if err = d.Decode(&p); err != nil {
		return
	}
	if d.Decode(new(any)) != io.EOF || p.Nesting < 1 || p.Nesting > 64 || p.Source < 1 || p.Source > 128<<20 || p.Operand < 1 || p.Clip < 1 || p.Wait < 1 || p.DefaultMS < 1 || p.MaxMS < 1 {
		return p, errors.New("invalid guard limits")
	}
	for _, set := range [][]string{p.Protected, p.System, p.Homes, p.Shells, p.Variables, p.Migrations} {
		if len(set) == 0 || slices.Contains(set, "") {
			return p, errors.New("empty guard list")
		}
	}
	return
}

type event struct {
	Name  string                     `json:"tool_name"`
	Input map[string]json.RawMessage `json:"tool_input"`
	Cwd   string                     `json:"cwd"`
	Agent string                     `json:"agent_id"`
}

type answer struct {
	Event    string                     `json:"hookEventName,omitempty"`
	Decision string                     `json:"permissionDecision,omitempty"`
	Reason   string                     `json:"permissionDecisionReason,omitempty"`
	Updated  map[string]json.RawMessage `json:"updatedInput,omitempty"`
	Context  string                     `json:"additionalContext,omitempty"`
}

type reply struct {
	Output answer `json:"hookSpecificOutput"`
}

type edit struct {
	start, end int
	text       string
}

type guard struct {
	policy
	event
	runtime, original, root string
	reason, sharedDeny      string
	edits                   []edit
	warnings                []string
	fallback                bool
	remaining               int
	files                   map[string]stream
	pending                 map[string]bool
	editedProgram           bool
}

func (g *guard) deny(reason string) {
	if g.reason == "" {
		g.reason = reason
	}
}

func (g *guard) warn(reason string) {
	if g.runtime == "claude" && !slices.Contains(g.warnings, reason) {
		g.warnings = append(g.warnings, reason)
	}
}

func (g *guard) quoted() string {
	s := g.original
	if n := utf8.RuneCountInString(s); n > g.Clip {
		left := g.Clip
		for i := range s {
			left--
			if left < 0 {
				return fmt.Sprintf("%s… [command clipped: the first %d of %d characters are shown]", s[:i], g.Clip, n)
			}
		}
	}
	return s
}

func (g *guard) result() answer {
	if g.reason != "" {
		return answer{Decision: "deny", Reason: g.reason + " Command: " + g.quoted()}
	}
	out := answer{Context: strings.Join(g.warnings, "\n")}
	if len(g.edits) == 0 {
		return out
	}
	slices.SortFunc(g.edits, func(a, b edit) int { return a.start - b.start })
	var b strings.Builder
	at := 0
	for _, e := range g.edits {
		if e.start < at || e.end < e.start || e.end > len(g.original) {
			return answer{Decision: "deny", Reason: "Cannot safely combine guard rewrites."}
		}
		b.WriteString(g.original[at:e.start])
		b.WriteString(e.text)
		at = e.end
	}
	b.WriteString(g.original[at:])
	if g.runtime == "kimi" {
		return answer{Decision: "deny", Reason: "This tool cannot apply a rewrite. Review the safer command: " + b.String()}
	}
	value, _ := json.Marshal(b.String())
	if g.runtime == "codex" {
		out.Decision = "allow"
		out.Updated = map[string]json.RawMessage{"command": value}
	} else {
		out.Updated = g.Input
		out.Updated["command"] = value
		out.Context = strings.TrimSpace("pre-tool-guardian rewrote the command to protect its targets. " + out.Context)
	}
	return out
}

// Legacy paths come from the operator, never the hook event or working directory.
// Send the original JSON on stdin. A failed or malformed fallback is a denial.
func (g *guard) legacy(input []byte) answer {
	fail := answer{Decision: "deny", Reason: "The command could not be checked and the previous guard is unavailable."}
	if !filepath.IsAbs(g.root) {
		return fail
	}
	ctx, cancel := context.WithTimeout(context.Background(), 12*time.Second)
	defer cancel()
	var cmd *exec.Cmd
	if g.runtime == "codex" {
		cmd = exec.CommandContext(ctx, "python3", "-I", "-B", filepath.Join(g.root, "plugins/clade/hooks/pre_tool_guardian.py"))
	} else {
		cmd = exec.CommandContext(ctx, "bash", "--noprofile", "--norc", filepath.Join(g.root, "configs/hooks/pre-tool-guardian.sh"))
	}
	cmd.Stdin = bytes.NewReader(input)
	// A fallback answers an existing evaluation. Never count it as a new call.
	cmd.Env = append(os.Environ(), "CLADE_GUARD_NO_SHADOW=1")
	var diag bytes.Buffer
	cmd.Stderr = &diag
	data, err := cmd.Output()
	if err != nil || diag.Len() != 0 {
		return fail
	}
	if len(bytes.TrimSpace(data)) == 0 {
		return answer{}
	}
	var r reply
	decoder := json.NewDecoder(bytes.NewReader(data))
	decoder.DisallowUnknownFields()
	if decoder.Decode(&r) != nil || decoder.Decode(new(any)) != io.EOF || r.Output.Event != "PreToolUse" {
		return fail
	}
	a := r.Output
	// Validate the answer from the source protocol first. Otherwise Kimi
	// could turn a malformed refusal into silence by dropping unknown fields.
	var wire struct {
		Fields map[string]json.RawMessage `json:"hookSpecificOutput"`
	}
	if json.Unmarshal(data, &wire) != nil {
		return fail
	}
	for _, raw := range wire.Fields {
		if string(raw) == "null" {
			return fail
		}
	}
	if a.Decision == "deny" {
		if strings.TrimSpace(a.Reason) == "" || a.Updated != nil || a.Context != "" {
			return fail
		}
		return a
	}
	if a.Reason != "" {
		return fail
	}
	if a.Updated != nil {
		var command string
		if json.Unmarshal(a.Updated["command"], &command) != nil || strings.TrimSpace(command) == "" {
			return fail
		}
		if g.runtime == "codex" {
			if a.Decision != "allow" {
				return fail
			}
		} else if a.Decision != "" {
			return fail
		}
		if g.runtime == "kimi" {
			return answer{Decision: "deny", Reason: "A safer command is required but this tool cannot apply a rewrite."}
		}
		return a
	}
	if a.Decision == "" && strings.TrimSpace(a.Context) != "" && g.runtime != "codex" {
		if g.runtime == "kimi" {
			return answer{}
		}
		return a
	}
	return fail
}

func run(input []byte, runtime, root, config string) (out answer) {
	defer func() {
		if recover() != nil {
			out = answer{Decision: "deny", Reason: "The command guard failed to decide."}
		}
	}()
	g := guard{runtime: runtime, root: root}
	result, fallback := g.evaluate(input, config)
	if fallback {
		return g.legacy(input)
	}
	return result
}

// Only the deciding entry point may run a fallback. The observer already
// has that hook's verdict and must never start it again.
func (g *guard) evaluate(input []byte, config string) (answer, bool) {
	if json.Unmarshal(input, &g.event) != nil || g.Name != "Bash" || json.Unmarshal(g.Input["command"], &g.original) != nil || g.original == "" {
		return answer{}, false
	}
	if g.Cwd == "" {
		g.Cwd, _ = os.Getwd()
	}
	p, err := readPolicy(config)
	if err != nil {
		return answer{Decision: "deny", Reason: "Cannot read the command guard policy."}, false
	}
	g.policy = p
	g.remaining = p.Source
	g.files = make(map[string]stream)
	g.parse(g.original, 0, false)
	if g.sharedDeny != "" {
		g.deny(g.sharedDeny)
	}
	if g.fallback && g.reason == "" {
		return answer{}, true
	}
	return g.result(), false
}

func main() {
	if len(os.Args) >= 3 && os.Args[1] == "hook" && os.Args[2] == "shadow" {
		if len(os.Args) == 5 {
			shadow(os.Args[3], os.Args[4])
		}
		return
	}
	if len(os.Args) < 3 || os.Args[1] != "hook" || os.Args[2] != "guard" {
		fmt.Fprintln(os.Stderr, "usage: clade hook guard [--runtime claude|codex|kimi] [--policy FILE] [--legacy-root DIR]")
		os.Exit(2)
	}
	fs := flag.NewFlagSet("guard", flag.ExitOnError)
	runtime := fs.String("runtime", "claude", "hook protocol")
	root := fs.String("legacy-root", "", "absolute trusted Clade root for parse fallback")
	policy := fs.String("policy", "", "policy JSON (defaults embedded)")
	fs.Parse(os.Args[3:])
	if !slices.Contains([]string{"claude", "codex", "kimi"}, *runtime) || fs.NArg() != 0 {
		fs.Usage()
		os.Exit(2)
	}
	input, err := io.ReadAll(io.LimitReader(os.Stdin, 128<<20+1))
	a := answer{Decision: "deny", Reason: "Could not read the hook event."}
	if err == nil && len(input) <= 128<<20 {
		a = run(input, *runtime, *root, *policy)
	}
	if a.Decision == "" && a.Context == "" && a.Updated == nil {
		return
	}
	if *runtime != "kimi" {
		a.Event = "PreToolUse"
	} else {
		a.Event = ""
	}
	if json.NewEncoder(os.Stdout).Encode(reply{a}) != nil {
		os.Exit(1)
	}
}
