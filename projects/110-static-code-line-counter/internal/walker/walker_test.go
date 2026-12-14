package walker

import (
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/abubakaromar18/cs-projects/projects/110-static-code-line-counter/internal/counter"
)

// write creates files under root from a path→content map.
func write(t *testing.T, root string, files map[string]string) {
	t.Helper()
	for p, c := range files {
		full := filepath.Join(root, p)
		if err := os.MkdirAll(filepath.Dir(full), 0o755); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(full, []byte(c), 0o644); err != nil {
			t.Fatal(err)
		}
	}
}

func rel(t *testing.T, root string, files []FileResult) []string {
	var out []string
	for _, f := range files {
		r, _ := filepath.Rel(root, f.Path)
		out = append(out, filepath.ToSlash(r))
	}
	return out
}

func TestWalkBasics(t *testing.T) {
	root := t.TempDir()
	write(t, root, map[string]string{
		"a.go":                "package a\n// c\n",
		"sub/b.py":            "x = 1\n",
		"sub/b_copy.py":       "x = 1\n", // duplicate content
		"node_modules/x/i.js": "var x;\n",
		".hidden/h.go":        "package h\n",
		"bin.dat":             "\x00\x01\x02",
		"notes.txt":           "hello\n",
		"tools/run":           "#!/bin/sh\necho hi\n",
	})
	res := Walk([]string{root}, Options{ExcludeDirs: DefaultExcludeDirs, Workers: 3})
	if len(res.Errors) != 0 {
		t.Fatalf("errors: %v", res.Errors)
	}
	got := strings.Join(rel(t, root, res.Files), ",")
	want := "a.go,sub/b.py,tools/run"
	if got != want {
		t.Fatalf("files = %s, want %s", got, want)
	}
	reasons := map[string]string{}
	for _, s := range res.Skipped {
		r, _ := filepath.Rel(root, s.Path)
		reasons[filepath.ToSlash(r)] = s.Reason
	}
	if reasons["bin.dat"] != "binary" || reasons["notes.txt"] != "unknown language" ||
		!strings.HasPrefix(reasons["sub/b_copy.py"], "duplicate of") {
		t.Fatalf("unexpected skip reasons: %v", reasons)
	}
	if res.Files[0].Stats != (counter.Stats{Comment: 1, Code: 1}) {
		t.Fatalf("a.go stats = %+v", res.Files[0].Stats)
	}
}

func TestWalkOptions(t *testing.T) {
	root := t.TempDir()
	write(t, root, map[string]string{
		"a.go":         "package a\n",
		"b.py":         "x = 1\n",
		"c.py":         "x = 1\n",
		".hidden/h.go": "package h\n// x\n",
		"big.go":       strings.Repeat("x := 1\n", 100),
	})

	res := Walk([]string{root}, Options{IncludeLangs: []string{"python"}, KeepDuplicate: true})
	if got := strings.Join(rel(t, root, res.Files), ","); got != "b.py,c.py" {
		t.Fatalf("include+keep-dup: got %s", got)
	}

	res = Walk([]string{root}, Options{FollowHidden: true, MaxFileSize: 50, IncludeLangs: []string{"Go"}})
	if got := strings.Join(rel(t, root, res.Files), ","); got != ".hidden/h.go,a.go" {
		t.Fatalf("hidden+max-size: got %s", got)
	}
}

func TestWalkSingleFileAndMissing(t *testing.T) {
	root := t.TempDir()
	write(t, root, map[string]string{"x.rs": "fn main() {}\n"})
	res := Walk([]string{filepath.Join(root, "x.rs"), filepath.Join(root, "missing")}, Options{})
	if len(res.Files) != 1 || res.Files[0].Language != "Rust" {
		t.Fatalf("files = %+v", res.Files)
	}
	if len(res.Errors) == 0 {
		t.Fatal("expected an error for the missing path")
	}
}

// Running many workers repeatedly must give identical, deterministic output
// (run with -race to also check for data races).
func TestWalkDeterministic(t *testing.T) {
	root := t.TempDir()
	files := map[string]string{}
	for i := 0; i < 60; i++ {
		files[filepath.Join("d", string(rune('a'+i%26)), strings.Repeat("f", i%5+1)+string(rune('0'+i%10))+".go")] =
			"package p\n" + strings.Repeat("// c\n", i%3) + "var x = 1\n"
	}
	write(t, root, files)
	first := Walk([]string{root}, Options{Workers: 8})
	for i := 0; i < 5; i++ {
		again := Walk([]string{root}, Options{Workers: 8})
		if strings.Join(rel(t, root, again.Files), ",") != strings.Join(rel(t, root, first.Files), ",") {
			t.Fatal("non-deterministic file order")
		}
	}
}
