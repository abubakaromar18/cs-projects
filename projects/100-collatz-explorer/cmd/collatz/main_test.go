package main

import (
	"bytes"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func runCLI(t *testing.T, args ...string) (string, error) {
	t.Helper()
	var buf bytes.Buffer
	err := run(args, &buf)
	return buf.String(), err
}

func TestSeq(t *testing.T) {
	out, err := runCLI(t, "seq", "6")
	if err != nil {
		t.Fatal(err)
	}
	if strings.TrimSpace(out) != "6 → 3 → 10 → 5 → 16 → 8 → 4 → 2 → 1" {
		t.Errorf("unexpected output %q", out)
	}
}

func TestSeqChart(t *testing.T) {
	out, err := runCLI(t, "seq", "-chart", "-log", "-height", "6", "27")
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(out, "Trajectory of 27 (111 steps)") || !strings.Contains(out, "█") {
		t.Errorf("chart missing:\n%s", out)
	}
}

func TestStats(t *testing.T) {
	out, err := runCLI(t, "stats", "27")
	if err != nil {
		t.Fatal(err)
	}
	for _, want := range []string{"total steps     111", "peak            9232", "stopping time   96"} {
		if !strings.Contains(out, want) {
			t.Errorf("missing %q in:\n%s", want, out)
		}
	}
}

func TestRange(t *testing.T) {
	out, err := runCLI(t, "range", "-top", "3", "-workers", "2", "1", "1_000")
	if err != nil {
		t.Fatal(err)
	}
	for _, want := range []string{"Scanned 1000 starting values", "most steps      871 (178 steps)", "Top 3 by steps:", "Distribution of total steps:"} {
		if !strings.Contains(out, want) {
			t.Errorf("missing %q in:\n%s", want, out)
		}
	}
}

func TestSVGCommand(t *testing.T) {
	path := filepath.Join(t.TempDir(), "out.svg")
	if _, err := runCLI(t, "svg", "-o", path, "27"); err != nil {
		t.Fatal(err)
	}
	data, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	if !bytes.HasPrefix(data, []byte("<svg")) || !bytes.Contains(data, []byte("peak 9232")) {
		t.Error("SVG content unexpected")
	}
}

func TestErrors(t *testing.T) {
	cases := [][]string{
		{},
		{"bogus"},
		{"seq", "0"},
		{"seq", "abc"},
		{"stats"},
		{"range", "10"},
		{"range", "10", "5"},
	}
	for _, c := range cases {
		if _, err := runCLI(t, c...); err == nil {
			t.Errorf("run(%v) expected an error", c)
		}
	}
}
