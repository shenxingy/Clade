package main

import (
	"bytes"
	"crypto/hmac"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"io"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"syscall"
	"time"
)

type observation struct {
	Old  string `json:"old"`
	New  string `json:"new"`
	Hash string `json:"hash"`
}

// Pin the directory and check each opened descriptor before use. Never
// follow a symlink, write through another name or wait for a FIFO reader.
func privateFile(dir *os.File, name string, flags int) *os.File {
	fd, err := syscall.Openat(int(dir.Fd()), name, flags|syscall.O_CLOEXEC|syscall.O_NOFOLLOW|syscall.O_NONBLOCK, 0600)
	if err != nil {
		return nil
	}
	f := os.NewFile(uintptr(fd), name)
	var st syscall.Stat_t
	if syscall.Fstat(fd, &st) != nil || st.Uid != uint32(os.Geteuid()) || st.Nlink != 1 || st.Mode != syscall.S_IFREG|0600 {
		f.Close()
		return nil
	}
	return f
}

func verdict(a answer, fallback bool, old string, replacement []byte) string {
	switch {
	case fallback:
		return "fallback"
	case a.Decision == "deny":
		return "deny"
	case a.Updated != nil:
		var text string
		if old == "rewrite" && (json.Unmarshal(a.Updated["command"], &text) != nil || text != string(replacement)) {
			return "rewrite-different"
		}
		return "rewrite"
	case a.Context != "":
		return "warn"
	default:
		return "pass"
	}
}

// The only input is the event, a NUL delimiter and, for a rewrite, the
// replacement command. An observation never produces a hook response.
func shadow(client, old string) {
	defer func() { recover() }()
	time.AfterFunc(3*time.Second, func() { os.Exit(0) })
	if syscall.Setrlimit(syscall.RLIMIT_CORE, &syscall.Rlimit{}) != nil ||
		!slices.Contains([]string{"claude", "codex", "kimi"}, client) ||
		!slices.Contains([]string{"pass", "warn", "rewrite", "deny"}, old) {
		return
	}
	home := os.Getenv("HOME")
	if !filepath.IsAbs(home) {
		return
	}
	dir, err := os.OpenFile(filepath.Join(home, ".clade-guard-shadow"), syscall.O_DIRECTORY|syscall.O_NOFOLLOW, 0)
	if err != nil {
		return
	}
	defer dir.Close()
	var st syscall.Stat_t
	if syscall.Fstat(int(dir.Fd()), &st) != nil || st.Uid != uint32(os.Geteuid()) || st.Mode != syscall.S_IFDIR|0700 {
		return
	}
	keyFile := privateFile(dir, "key", os.O_RDONLY)
	if keyFile == nil {
		return
	}
	key, err := io.ReadAll(io.LimitReader(keyFile, 33))
	keyFile.Close()
	if err != nil || len(key) != 32 {
		return
	}
	const limit = 2 << 20
	data, err := io.ReadAll(io.LimitReader(os.Stdin, limit+1))
	if err != nil || len(data) > limit {
		return
	}
	input, replacement, ok := bytes.Cut(data, []byte{0})
	if !ok || (old == "rewrite") != (len(replacement) > 0) || bytes.IndexByte(replacement, 0) >= 0 {
		return
	}
	// Only the observer process changes environment. A traced Git invocation
	// could otherwise persist a branch name taken from a command argument.
	for _, entry := range os.Environ() {
		if strings.HasPrefix(entry, "GIT_TRACE") {
			name, _, _ := strings.Cut(entry, "=")
			os.Unsetenv(name)
		}
	}
	os.Setenv("PATH", "/usr/bin:/bin")
	os.Setenv("GIT_NO_LAZY_FETCH", "1")
	os.Setenv("GIT_TERMINAL_PROMPT", "0")
	os.Setenv("GIT_OPTIONAL_LOCKS", "0")
	g := guard{runtime: client}
	result, fallback := g.evaluate(input, "")
	if g.original == "" {
		return
	}
	mac := hmac.New(sha256.New, key)
	mac.Write([]byte(g.original))
	row := observation{old, verdict(result, fallback, old, replacement), hex.EncodeToString(mac.Sum(nil))}
	line, err := json.Marshal(row)
	if err != nil {
		return
	}
	log := privateFile(dir, client+".jsonl", os.O_WRONLY|os.O_CREATE|os.O_APPEND)
	if log != nil {
		defer log.Close()
		// A single O_APPEND write keeps concurrent observations together.
		_, _ = log.Write(append(line, '\n'))
	}
}
