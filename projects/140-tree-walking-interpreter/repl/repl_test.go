package repl

import (
	"bytes"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestStartKeepsStateAndContinuesLines(t *testing.T) {
	input := strings.Join([]string{
		"let x = 2;",
		"let sq = fn(n) {",
		"  n * n",
		"};",
		"sq(x + 1)",
		"let = oops",
		"undefinedName",
	}, "\n") + "\n"
	var out bytes.Buffer
	Start(strings.NewReader(input), &out)
	s := out.String()
	for _, want := range []string{"9\n", ".. ", "syntax error(s):", "ERROR: identifier not found: undefinedName"} {
		if !strings.Contains(s, want) {
			t.Errorf("REPL output missing %q:\n%s", want, s)
		}
	}
}

func TestRunReportsErrors(t *testing.T) {
	var out bytes.Buffer
	if err := Run(`puts("hi")`, &out); err != nil || out.String() != "hi\n" {
		t.Fatalf("Run: err=%v out=%q", err, out.String())
	}
	if err := Run("let = 1", &out); err == nil || !strings.Contains(err.Error(), "syntax") {
		t.Errorf("want syntax error, got %v", err)
	}
	if err := Run("1 / 0", &out); err == nil || !strings.Contains(err.Error(), "division by zero") {
		t.Errorf("want runtime error, got %v", err)
	}
}

func TestDepthIgnoresBracketsInStrings(t *testing.T) {
	if d := depth(`puts("{[(\"")`); d != 0 {
		t.Errorf("depth = %d, want 0", d)
	}
	if d := depth("fn() {"); d != 1 {
		t.Errorf("depth = %d, want 1", d)
	}
}

// TestExamples makes sure every bundled example program runs cleanly.
func TestExamples(t *testing.T) {
	files, _ := filepath.Glob("../examples/*.mk")
	if len(files) == 0 {
		t.Fatal("no examples found")
	}
	for _, f := range files {
		src, err := os.ReadFile(f)
		if err != nil {
			t.Fatal(err)
		}
		var out bytes.Buffer
		if err := Run(string(src), &out); err != nil {
			t.Errorf("%s: %v", f, err)
		}
	}
}
