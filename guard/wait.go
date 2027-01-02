package main

import (
	"fmt"
	"math"
	"os"
	"path"
	"regexp"
	"strconv"
	"strings"

	"mvdan.cc/sh/v3/syntax"
)

func enabled(name string) bool { return member(strings.ToLower(os.Getenv(name)), "1 true yes on") }
func longCache() bool {
	if enabled("FORCE_PROMPT_CACHING_5M") {
		return false
	}
	switch os.Getenv("CLAUDE_CODE_SUBAGENT_PROMPT_CACHE_TTL") {
	case "1h":
		return true
	case "5m":
		return false
	}
	return enabled("ENABLE_PROMPT_CACHING_1H") || (enabled("CLAUDE_CODE_USE_BEDROCK") && enabled("ENABLE_PROMPT_CACHING_1H_BEDROCK"))
}

func millis(v string, fallback int) int {
	v, _, _ = strings.Cut(strings.Trim(v, "\""), ".")
	if n, err := strconv.Atoi(v); err == nil && n > 0 && n <= 999999999999 {
		return n
	}
	return fallback
}

func (g *guard) waitBound() float64 {
	if g.runtime != "claude" || g.Agent == "" || string(g.Input["run_in_background"]) == "true" || longCache() {
		return 0
	}
	base := millis(os.Getenv("BASH_DEFAULT_TIMEOUT_MS"), g.DefaultMS)
	limit := max(base, millis(os.Getenv("BASH_MAX_TIMEOUT_MS"), g.MaxMS))
	return float64(min(limit, millis(string(g.Input["timeout"]), base))) / 1000
}

func (s *script) waitWarning(f *syntax.File) {
	bound := s.waitBound()
	if s.depth != 0 || bound <= float64(s.Wait) {
		return
	}
	total := s.waitList(f.Stmts)
	secs := min(total.seconds, bound)
	if secs <= float64(s.Wait) {
		return
	}
	s.warn(fmt.Sprintf("This subagent call can block for up to %.0f s (%s). By default the prompt cache lasts five minutes. Wait in slices of %d s or less. You can bound the loop (for i in $(seq 1 %d); do <check> && break; sleep 10; done), or give this Bash call a timeout of %d or less. To detach use nohup <job> > <log> 2>&1 & and record the log. run_in_background is no detach here.", secs, total.label, s.Wait, max(1, (s.Wait-1)/10), s.Wait*1000))
}

type delay struct {
	seconds float64
	label   string
}

func (d *delay) add(other delay) {
	if strings.Contains(other.label, "unknown") {
		d.label = "unknown"
	}
	if !strings.Contains(d.label, "unknown") && other.label != "" && (d.label == "" || other.seconds > d.seconds) {
		d.label = other.label
	}
	d.seconds += other.seconds
}

func (s *script) waitList(list []*syntax.Stmt) delay {
	var total, bg delay
	for _, st := range list {
		v := s.waitStmt(st)
		if st.Background {
			if v.seconds > bg.seconds {
				bg = v
			}
			continue
		}
		if v.label == "wait" {
			v = bg
			bg = delay{}
		}
		total.add(v)
	}
	return total
}

func (s *script) waitStmt(st *syntax.Stmt) delay {
	var d delay
	switch c := st.Cmd.(type) {
	case *syntax.BinaryCmd:
		d = s.waitStmt(c.X)
		d.add(s.waitStmt(c.Y))
	case *syntax.Block:
		d = s.waitList(c.Stmts)
	case *syntax.Subshell:
		d = s.waitList(c.Stmts)
	case *syntax.WhileClause:
		d = s.waitList(c.Cond)
		d.add(s.waitList(c.Do))
		if d.label != "" {
			d = delay{math.Inf(1), "an until/while loop around " + d.label}
		}
	case *syntax.IfClause:
		d = s.waitList(c.Cond)
		d.add(s.waitList(c.Then))
	case *syntax.ForClause:
		d = s.waitList(c.Do)
		n := s.iterations(c)
		if strings.Contains(d.label, "unknown") {
			n = 0
		}
		if n > 0 && d.seconds > 0 {
			d = delay{d.seconds * float64(n), fmt.Sprintf("a for loop of %d x %s", n, d.label)}
		} else if !math.IsInf(d.seconds, 1) {
			d = delay{}
		}
	case *syntax.CallExpr:
		d = s.waitCall(st, c)
		syntax.Walk(c, func(n syntax.Node) bool {
			if sub, ok := n.(*syntax.CmdSubst); ok {
				d.add(s.waitList(sub.Stmts))
				return false
			}
			return true
		})
	}
	return d
}

var rangeWords = regexp.MustCompile(`^\{(-?\d+)\.\.(-?\d+)(?:\.\.(-?\d+))?\}$`)

func (s *script) iterations(c *syntax.ForClause) int {
	iter, ok := c.Loop.(*syntax.WordIter)
	if !ok {
		return 0
	}
	if len(iter.Items) != 1 {
		for _, item := range iter.Items {
			if strings.ContainsAny(s.text(item), "*?$[") {
				return 0
			}
		}
		return len(iter.Items)
	}
	raw := s.text(iter.Items[0])
	var args []string
	if m := rangeWords.FindStringSubmatch(raw); m != nil {
		args = []string{m[1], m[2]}
		if m[3] != "" {
			args = []string{m[1], m[3], m[2]}
		}
	} else if strings.HasPrefix(raw, "$(seq ") || strings.HasPrefix(raw, "\x60seq ") {
		args = strings.Fields(strings.TrimRight(raw[strings.IndexByte(raw, ' ')+1:], ")\x60"))
	} else {
		return 1
	}
	if len(args) < 1 || len(args) > 3 {
		return 0
	}
	nums := []int{}
	for _, v := range args {
		n, e := strconv.Atoi(v)
		if e != nil {
			return 0
		}
		nums = append(nums, n)
	}
	start, step, end := 1, 1, nums[len(nums)-1]
	if len(nums) > 1 {
		start = nums[0]
	}
	if len(nums) == 3 {
		step = nums[1]
	}
	if step == 0 {
		return 0
	}
	return max(0, 1+(end-start)/step)
}

func duration(v string) float64 {
	if v == "infinity" || v == "inf" {
		return math.Inf(1)
	}
	mul := 1.0
	if len(v) > 0 {
		switch v[len(v)-1] {
		case 'd':
			mul = 86400
		case 'h':
			mul = 3600
		case 'm':
			mul = 60
		}
		v = strings.TrimRight(v, "smhd")
	}
	n, err := strconv.ParseFloat(v, 64)
	if err != nil {
		return 0
	}
	return n * mul
}

var pySleep = regexp.MustCompile(`\btime\.sleep\(([^)]*)\)`)

func (s *script) waitCall(st *syntax.Stmt, c *syntax.CallExpr) delay {
	orig := s.words(c)
	a := unwrap(orig)
	if len(a) == 0 {
		return delay{}
	}
	bound := math.Inf(1)
	for i, w := range orig[:len(orig)-len(a)] {
		if member(path.Base(w.s), "timeout gtimeout") {
			v := skipOpts(orig[i+1:], "-s -k --signal --kill-after")
			if sec := duration(at(v, 0)); sec > 0 {
				bound = min(bound, sec)
			}
		}
	}
	cmd := path.Base(a[0].s)
	var d delay
	switch cmd {
	case "sleep":
		d.label = "sleep " + at(a, 1)
		for _, v := range a[1:] {
			if v.dynamic {
				d.label = "unknown"
			}
			d.seconds += duration(v.s)
		}
	case "wait":
		d.label = "wait"
	case "watch", "pidwait":
		d = delay{bound, cmd}
	case "tail":
		for _, v := range a[1:] {
			if v.s == "--" {
				break
			}
			if strings.HasPrefix(v.s, "--follow") || (shortFlags.MatchString(v.s) && strings.ContainsAny(v.s, "fF")) {
				d = delay{bound, "tail -f"}
			}
		}
	case "kubectl", "inotifywait":
		if cmd == "kubectl" && at(a, 1) != "wait" {
			break
		}
		d = delay{bound, cmd}
		if cmd == "kubectl" {
			d.seconds = 30
		}
		for i, w := range a {
			v := ""
			if w.s == "--timeout" || (cmd == "inotifywait" && w.s == "-t") {
				v = at(a, i+1)
			}
			if strings.HasPrefix(w.s, "--timeout=") {
				v = strings.TrimPrefix(w.s, "--timeout=")
			}
			if v != "" {
				d.seconds = duration(v)
				if d.seconds < 0 {
					d.seconds = bound
				}
			}
		}
	case "gh":
		if (at(a, 1) == "run" && at(a, 2) == "watch") || (at(a, 1) == "pr" && at(a, 2) == "checks" && strings.Contains(join(a), "--watch")) {
			d = delay{bound, "gh watch"}
		}
	case "docker":
		if at(a, 1) == "wait" {
			d = delay{bound, "docker wait"}
		}
	case "python", "python3":
		for i, w := range a {
			if w.s != "-c" {
				continue
			}
			code := at(a, i+1)
			for _, m := range pySleep.FindAllStringSubmatch(code, -1) {
				d.add(delay{duration(m[1]), "python time.sleep"})
				if strings.Contains(code, "while ") {
					d.seconds = bound
				}
			}
		}
	}
	d.add(s.nestedWait[st])
	d.seconds = min(bound, d.seconds)
	return d
}
