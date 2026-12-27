package main

import (
	"bytes"
	"context"
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

const logText = "\x1e1\x1fAda\x1fada@x.io\x1f1714989600\x1ffirst\n\n5\t0\ta.go\n" +
	"\x1e2\x1fBob\x1fbob@x.io\x1f1715076000\x1fsecond\n\n1\t1\ta.go\n2\t0\tb.go\n"

func TestRunFromStdinJSON(t *testing.T) {
	var out bytes.Buffer
	err := run(context.Background(), []string{"-input", "-", "-format", "json", "-tz", "UTC"}, strings.NewReader(logText), &out)
	if err != nil {
		t.Fatal(err)
	}
	var r struct {
		Summary struct{ Commits, Authors int }
	}
	if err := json.Unmarshal(out.Bytes(), &r); err != nil {
		t.Fatal(err)
	}
	if r.Summary.Commits != 2 || r.Summary.Authors != 2 {
		t.Errorf("summary: %+v", r.Summary)
	}
}

func TestRunAuthorFilterAndFile(t *testing.T) {
	p := filepath.Join(t.TempDir(), "log.txt")
	if err := os.WriteFile(p, []byte(logText), 0o644); err != nil {
		t.Fatal(err)
	}
	var out bytes.Buffer
	if err := run(context.Background(), []string{"-input", p, "-author", "BOB", "-tz", "UTC"}, nil, &out); err != nil {
		t.Fatal(err)
	}
	s := out.String()
	if !strings.Contains(s, "Bob") || strings.Contains(s, "Ada") {
		t.Errorf("author filter failed:\n%s", s)
	}
}

func TestRunBadFlags(t *testing.T) {
	var out bytes.Buffer
	if err := run(context.Background(), []string{"-input", "-", "-format", "xml"}, strings.NewReader(logText), &out); err == nil {
		t.Error("expected error for bad format")
	}
	if err := run(context.Background(), []string{"-tz", "Not/AZone"}, nil, &out); err == nil {
		t.Error("expected error for bad tz")
	}
}

// TestRunOnThisRepo runs the real git path against the enclosing repository,
// if there is one.
func TestRunOnThisRepo(t *testing.T) {
	var out bytes.Buffer
	err := run(context.Background(), []string{"-repo", ".", "-n", "5", "-format", "markdown"}, nil, &out)
	if err != nil {
		t.Skipf("not inside a git repo with history: %v", err)
	}
	if !strings.Contains(out.String(), "# Git statistics") {
		t.Errorf("markdown output:\n%s", out.String())
	}
}

func TestExcludePaths(t *testing.T) {
	var out bytes.Buffer
	err := run(context.Background(), []string{"-input", "-", "-format", "json", "-exclude", "b.go"}, strings.NewReader(logText), &out)
	if err != nil {
		t.Fatal(err)
	}
	var r struct {
		Summary struct{ Commits, FilesTouched, Added int } `json:"summary"`
	}
	if err := json.Unmarshal(out.Bytes(), &r); err != nil {
		t.Fatal(err)
	}
	if r.Summary.Commits != 2 || r.Summary.Added != 6 {
		t.Errorf("summary after exclude: %+v", r.Summary)
	}
}

func TestMatchAny(t *testing.T) {
	cases := []struct {
		p    string
		want bool
	}{
		{"web/package-lock.json", true},
		{"Cargo.lock", true},
		{"vendor/x/y.go", true},
		{"src/main.go", false},
	}
	globs := []string{"package-lock.json", "*.lock", "vendor/*"}
	for _, c := range cases {
		if got := matchAny(c.p, globs); got != c.want {
			t.Errorf("matchAny(%q) = %v", c.p, got)
		}
	}
}
