package main

import (
	"bytes"
	"encoding/json"
	"strings"
	"testing"
)

const sample = "../../testdata/sample"

func runCLI(t *testing.T, args ...string) (int, string, string) {
	t.Helper()
	var out, errb bytes.Buffer
	code := run(args, &out, &errb)
	return code, out.String(), errb.String()
}

// The fixture tree exercises: Go and Python comments, a docstring, a
// duplicate file, a shebang script without extension, an unknown file
// and an excluded node_modules directory.
func TestEndToEndJSON(t *testing.T) {
	code, out, stderr := runCLI(t, "-format", "json", sample)
	if code != 0 {
		t.Fatalf("exit %d: %s", code, stderr)
	}
	var s struct {
		Languages []struct {
			Name                        string
			Files, Blank, Comment, Code int
		} `json:"languages"`
	}
	if err := json.Unmarshal([]byte(out), &s); err != nil {
		t.Fatal(err)
	}
	got := map[string][4]int{}
	for _, l := range s.Languages {
		got[l.Name] = [4]int{l.Files, l.Blank, l.Comment, l.Code}
	}
	want := map[string][4]int{
		"Go":     {1, 2, 4, 6},
		"Python": {1, 1, 2, 2}, // util_copy.py is a duplicate
		"Shell":  {1, 1, 2, 1}, // scripts/deploy, found by its shebang
	}
	if len(got) != len(want) {
		t.Fatalf("languages = %v", got)
	}
	for k, v := range want {
		if got[k] != v {
			t.Errorf("%s = %v, want %v", k, got[k], v)
		}
	}
}

func TestFlags(t *testing.T) {
	if code, out, _ := runCLI(t, "-keep-duplicates", "-include-lang", "python", "-format", "csv", sample); code != 0 ||
		!strings.Contains(out, "Python,2,2,4,4") {
		t.Fatalf("keep-duplicates csv: %d %q", code, out)
	}
	if code, out, _ := runCLI(t, "-no-default-excludes", "-include-lang", "JavaScript", "-format", "md", sample); code != 0 ||
		!strings.Contains(out, "| JavaScript | 1 |") {
		t.Fatalf("no-default-excludes: %d %q", code, out)
	}
	if code, out, _ := runCLI(t, "-by-file", sample); code != 0 || !strings.Contains(out, "main.go") {
		t.Fatalf("by-file: %d %q", code, out)
	}
	if code, _, errOut := runCLI(t, "-v", sample); code != 0 || !strings.Contains(errOut, "unknown language") {
		t.Fatalf("verbose: %d %q", code, errOut)
	}
	if code, out, _ := runCLI(t, "-languages"); code != 0 || !strings.Contains(out, "Rust") {
		t.Fatalf("languages: %d", code)
	}
}

func TestBadInput(t *testing.T) {
	for _, args := range [][]string{
		{"-format", "xml", sample},
		{"-sort", "size", sample},
		{"-include-lang", "Klingon", sample},
		{"-no-such-flag"},
	} {
		if code, _, _ := runCLI(t, args...); code != 2 {
			t.Errorf("%v: exit %d, want 2", args, code)
		}
	}
	if code, _, _ := runCLI(t, "/definitely/not/here"); code != 1 {
		t.Errorf("missing path: exit %d, want 1", code)
	}
}
