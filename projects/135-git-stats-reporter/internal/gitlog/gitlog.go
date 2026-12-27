// Package gitlog runs `git log` and parses its output into structured commits.
//
// We ask git for a machine-friendly format: every commit header starts with
// the ASCII record separator (0x1e) and its fields are split by the unit
// separator (0x1f). Those control characters never appear in author names or
// subjects in practice, so splitting on them is unambiguous. The header is
// followed by --numstat lines of the form "added<TAB>deleted<TAB>path".
package gitlog

import (
	"bufio"
	"bytes"
	"context"
	"fmt"
	"io"
	"os/exec"
	"strconv"
	"strings"
	"time"
)

const (
	recordSep = "\x1e"
	fieldSep  = "\x1f"
	// Format is the --format string Parse expects.
	Format = "--format=" + "%x1e%H%x1f%an%x1f%ae%x1f%at%x1f%s"
)

// FileChange is one numstat line: lines added/deleted in one file.
type FileChange struct {
	Path    string `json:"path"`
	Added   int    `json:"added"`
	Deleted int    `json:"deleted"`
	Binary  bool   `json:"binary,omitempty"`
}

// Commit is a single parsed commit.
type Commit struct {
	Hash    string       `json:"hash"`
	Author  string       `json:"author"`
	Email   string       `json:"email"`
	Time    time.Time    `json:"time"`
	Subject string       `json:"subject"`
	Files   []FileChange `json:"files"`
}

// Added returns the total lines added across all files in the commit.
func (c Commit) Added() int {
	n := 0
	for _, f := range c.Files {
		n += f.Added
	}
	return n
}

// Deleted returns the total lines deleted across all files in the commit.
func (c Commit) Deleted() int {
	n := 0
	for _, f := range c.Files {
		n += f.Deleted
	}
	return n
}

// Options controls which commits are read from the repository.
type Options struct {
	RepoDir    string // path to the repository (default ".")
	Since      string // passed to --since, e.g. "2024-01-01" or "3 months ago"
	Until      string // passed to --until
	Rev        string // revision range, default HEAD
	Paths      []string
	NoMerges   bool
	MaxCommits int
}

// Args builds the git command-line arguments for the given options.
func Args(o Options) []string {
	args := []string{"-C", dirOr(o.RepoDir), "log", "--numstat", "--no-color", Format}
	if o.NoMerges {
		args = append(args, "--no-merges")
	}
	if o.Since != "" {
		args = append(args, "--since="+o.Since)
	}
	if o.Until != "" {
		args = append(args, "--until="+o.Until)
	}
	if o.MaxCommits > 0 {
		args = append(args, "-n", strconv.Itoa(o.MaxCommits))
	}
	if o.Rev != "" {
		args = append(args, o.Rev)
	}
	if len(o.Paths) > 0 {
		args = append(args, "--")
		args = append(args, o.Paths...)
	}
	return args
}

func dirOr(d string) string {
	if d == "" {
		return "."
	}
	return d
}

// Read runs git log for the given options and parses the result.
func Read(ctx context.Context, o Options) ([]Commit, error) {
	cmd := exec.CommandContext(ctx, "git", Args(o)...)
	var stderr bytes.Buffer
	cmd.Stderr = &stderr
	out, err := cmd.StdoutPipe()
	if err != nil {
		return nil, err
	}
	if err := cmd.Start(); err != nil {
		return nil, fmt.Errorf("starting git: %w", err)
	}
	commits, perr := Parse(out)
	// Drain anything left so git can exit cleanly, then wait.
	_, _ = io.Copy(io.Discard, out)
	werr := cmd.Wait()
	if werr != nil {
		msg := strings.TrimSpace(stderr.String())
		// An empty repository has no HEAD; treat it as "no commits".
		if strings.Contains(msg, "does not have any commits") {
			return nil, nil
		}
		return nil, fmt.Errorf("git log failed: %v: %s", werr, msg)
	}
	return commits, perr
}

// Parse reads git log output produced with Format and --numstat.
func Parse(r io.Reader) ([]Commit, error) {
	sc := bufio.NewScanner(r)
	sc.Buffer(make([]byte, 64*1024), 4*1024*1024)

	var commits []Commit
	var cur *Commit
	lineNo := 0
	for sc.Scan() {
		lineNo++
		line := sc.Text()
		if strings.HasPrefix(line, recordSep) {
			c, err := parseHeader(strings.TrimPrefix(line, recordSep))
			if err != nil {
				return nil, fmt.Errorf("line %d: %w", lineNo, err)
			}
			commits = append(commits, c)
			cur = &commits[len(commits)-1]
			continue
		}
		if strings.TrimSpace(line) == "" {
			continue
		}
		if cur == nil {
			return nil, fmt.Errorf("line %d: numstat line before any commit header", lineNo)
		}
		fc, err := parseNumstat(line)
		if err != nil {
			return nil, fmt.Errorf("line %d: %w", lineNo, err)
		}
		cur.Files = append(cur.Files, fc)
	}
	return commits, sc.Err()
}

func parseHeader(s string) (Commit, error) {
	parts := strings.SplitN(s, fieldSep, 5)
	if len(parts) < 4 {
		return Commit{}, fmt.Errorf("malformed commit header %q", s)
	}
	ts, err := strconv.ParseInt(parts[3], 10, 64)
	if err != nil {
		return Commit{}, fmt.Errorf("bad timestamp %q: %w", parts[3], err)
	}
	c := Commit{
		Hash:   parts[0],
		Author: parts[1],
		Email:  parts[2],
		Time:   time.Unix(ts, 0).UTC(),
	}
	if len(parts) == 5 {
		c.Subject = parts[4]
	}
	return c, nil
}

func parseNumstat(line string) (FileChange, error) {
	parts := strings.SplitN(line, "\t", 3)
	if len(parts) != 3 {
		return FileChange{}, fmt.Errorf("malformed numstat line %q", line)
	}
	fc := FileChange{Path: NormalizeRename(parts[2])}
	// Binary files are reported as "-\t-\tpath".
	if parts[0] == "-" && parts[1] == "-" {
		fc.Binary = true
		return fc, nil
	}
	a, err1 := strconv.Atoi(parts[0])
	d, err2 := strconv.Atoi(parts[1])
	if err1 != nil || err2 != nil {
		return FileChange{}, fmt.Errorf("non-numeric counts in %q", line)
	}
	fc.Added, fc.Deleted = a, d
	return fc, nil
}

// NormalizeRename turns git's rename notation into the destination path:
//
//	"old.go => new.go"        -> "new.go"
//	"src/{a => b}/x.go"       -> "src/b/x.go"
//	"src/{ => sub}/x.go"      -> "src/sub/x.go"
//	"src/{old => }/x.go"      -> "src/x.go"
func NormalizeRename(p string) string {
	if !strings.Contains(p, " => ") {
		return p
	}
	open := strings.Index(p, "{")
	close := strings.Index(p, "}")
	if open >= 0 && close > open {
		inner := p[open+1 : close]
		_, after, _ := strings.Cut(inner, " => ")
		res := p[:open] + after + p[close+1:]
		// Collapse a doubled slash left by an empty side, e.g. "src//x.go".
		return strings.ReplaceAll(res, "//", "/")
	}
	_, after, _ := strings.Cut(p, " => ")
	return after
}
