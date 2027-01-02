package main

import (
	"encoding/json"
	"strings"
	"testing"
)

func TestScope(t *testing.T) {
	for _, tc := range []struct {
		command string
		rewrite bool
	}{
		{"(OUT=cache); rm -rf $OUT", true},
		{"OUT=cache | cat; rm -rf $OUT", true},
		{"OUT=cache; rm -rf $OUT", false},
		{"echo 'OUT=cache'; rm -rf $OUT", true},
		{"# OUT=cache\nrm -rf $OUT", true},
	} {
		cmd, _ := json.Marshal(tc.command)
		result := run([]byte(`{"tool_name":"Bash","tool_input":{"command":`+string(cmd)+`}}`), "claude", "", "")
		if result.Decision != "" || (result.Updated != nil) != tc.rewrite {
			t.Errorf("%q: expected rewrite=%t, got %+v", tc.command, tc.rewrite, result)
		}
	}
}

func TestGuardLimits(t *testing.T) {
	for _, tc := range []struct {
		command  string
		fallback bool
	}{
		{"echo ok", false},
		{"echo '", true},
		{"cat <<'END'\nunfinished", true},
		{"echo \x00", true},
		{"sh -c 'echo ok'", true},
		{strings.Repeat("x", 33), true},
	} {
		g := guard{policy: policy{Shells: []string{"sh"}, Nesting: 0}, remaining: 32}
		g.parse(tc.command, 0, false)
		if g.fallback != tc.fallback {
			t.Errorf("%q: fallback=%v", tc.command, g.fallback)
		}
	}
}

func TestOverlappingEditsFailClosed(t *testing.T) {
	g := guard{original: "echo", edits: []edit{{1, 3, "one"}, {2, 3, "two"}}}
	if g.result().Decision != "deny" {
		t.Fatal("ambiguous replacement was accepted")
	}
}
