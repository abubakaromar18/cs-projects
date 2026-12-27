package gitlog

import (
	"context"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
)

const sample = "\x1eaaa111\x1fAda Lovelace\x1fada@example.com\x1f1700000000\x1fAdd engine\n" +
	"\n" +
	"10\t2\tengine.go\n" +
	"3\t0\tREADME.md\n" +
	"-\t-\tlogo.png\n" +
	"\x1ebbb222\x1fAlan Turing\x1falan@example.com\x1f1700086400\x1fRename\x1fwith separator\n" +
	"\n" +
	"1\t1\tsrc/{old => new}/x.go\n" +
	"\x1eccc333\x1fGrace Hopper\x1fgrace@example.com\x1f1700172800\x1fEmpty merge\n"

func TestParse(t *testing.T) {
	cs, err := Parse(strings.NewReader(sample))
	if err != nil {
		t.Fatal(err)
	}
	if len(cs) != 3 {
		t.Fatalf("got %d commits, want 3", len(cs))
	}
	c := cs[0]
	if c.Hash != "aaa111" || c.Author != "Ada Lovelace" || c.Email != "ada@example.com" || c.Subject != "Add engine" {
		t.Errorf("bad header: %+v", c)
	}
	if c.Time.Unix() != 1700000000 {
		t.Errorf("time = %v", c.Time)
	}
	if len(c.Files) != 3 || c.Added() != 13 || c.Deleted() != 2 {
		t.Errorf("files=%v added=%d deleted=%d", c.Files, c.Added(), c.Deleted())
	}
	if !c.Files[2].Binary || c.Files[2].Path != "logo.png" {
		t.Errorf("binary file not detected: %+v", c.Files[2])
	}
	// SplitN(…,5) keeps any extra separators inside the subject.
	if cs[1].Subject != "Rename\x1fwith separator" {
		t.Errorf("subject = %q", cs[1].Subject)
	}
	if cs[1].Files[0].Path != "src/new/x.go" {
		t.Errorf("rename path = %q", cs[1].Files[0].Path)
	}
	if len(cs[2].Files) != 0 {
		t.Errorf("expected no files for commit 3")
	}
}

func TestParseErrors(t *testing.T) {
	cases := map[string]string{
		"orphan numstat": "1\t2\tfile\n",
		"bad header":     "\x1eonly\x1ftwo\n",
		"bad timestamp":  "\x1eh\x1fa\x1fe\x1fnotanumber\x1fs\n",
		"bad counts":     "\x1eh\x1fa\x1fe\x1f1\x1fs\nx\ty\tfile\n",
		"short numstat":  "\x1eh\x1fa\x1fe\x1f1\x1fs\n1\t2\n",
	}
	for name, in := range cases {
		if _, err := Parse(strings.NewReader(in)); err == nil {
			t.Errorf("%s: expected error", name)
		}
	}
}

func TestNormalizeRename(t *testing.T) {
	cases := map[string]string{
		"plain.go":             "plain.go",
		"old.go => new.go":     "new.go",
		"src/{a => b}/x.go":    "src/b/x.go",
		"src/{ => sub}/x.go":   "src/sub/x.go",
		"src/{old => }/x.go":   "src/x.go",
		"{lib => pkg}/util.go": "pkg/util.go",
		"docs/{a.md => b.md}":  "docs/b.md",
	}
	for in, want := range cases {
		if got := NormalizeRename(in); got != want {
			t.Errorf("NormalizeRename(%q) = %q, want %q", in, got, want)
		}
	}
}

func TestArgs(t *testing.T) {
	a := Args(Options{RepoDir: "/r", Since: "2024-01-01", NoMerges: true, MaxCommits: 5, Rev: "main", Paths: []string{"src"}})
	got := strings.Join(a, " ")
	for _, want := range []string{"-C /r", "log", "--numstat", "--no-merges", "--since=2024-01-01", "-n 5", "main -- src"} {
		if !strings.Contains(got, want) {
			t.Errorf("args %q missing %q", got, want)
		}
	}
}

// TestReadRealRepo builds a tiny repository with git and reads it back.
func TestReadRealRepo(t *testing.T) {
	if _, err := exec.LookPath("git"); err != nil {
		t.Skip("git not installed")
	}
	dir := t.TempDir()
	gitc := func(env []string, args ...string) {
		t.Helper()
		cmd := exec.Command("git", append([]string{"-C", dir}, args...)...)
		cmd.Env = append(os.Environ(), env...)
		if out, err := cmd.CombinedOutput(); err != nil {
			t.Fatalf("git %v: %v\n%s", args, err, out)
		}
	}
	gitc(nil, "init", "-q")
	commit := func(name, email, date, file, content string) {
		if err := os.WriteFile(filepath.Join(dir, file), []byte(content), 0o644); err != nil {
			t.Fatal(err)
		}
		gitc(nil, "add", file)
		env := []string{
			"GIT_AUTHOR_NAME=" + name, "GIT_AUTHOR_EMAIL=" + email, "GIT_AUTHOR_DATE=" + date,
			"GIT_COMMITTER_NAME=" + name, "GIT_COMMITTER_EMAIL=" + email, "GIT_COMMITTER_DATE=" + date,
		}
		gitc(env, "-c", "commit.gpgsign=false", "commit", "-q", "-m", "edit "+file)
	}

	// Empty repo: no commits, no error.
	cs, err := Read(context.Background(), Options{RepoDir: dir})
	if err != nil || len(cs) != 0 {
		t.Fatalf("empty repo: %v, %d commits", err, len(cs))
	}

	commit("Ada", "ada@x.io", "2024-03-01T10:00:00Z", "a.txt", "1\n2\n3\n")
	commit("Bob", "bob@x.io", "2024-03-02T11:00:00Z", "a.txt", "1\n2\n")
	commit("Ada", "ada@x.io", "2024-03-03T12:00:00Z", "b.txt", "hello\n")

	cs, err = Read(context.Background(), Options{RepoDir: dir})
	if err != nil {
		t.Fatal(err)
	}
	if len(cs) != 3 {
		t.Fatalf("got %d commits, want 3", len(cs))
	}
	// git log is newest-first.
	if cs[0].Files[0].Path != "b.txt" || cs[1].Author != "Bob" || cs[1].Deleted() != 1 || cs[2].Added() != 3 {
		t.Errorf("unexpected commits: %+v", cs)
	}

	cs, err = Read(context.Background(), Options{RepoDir: dir, Paths: []string{"a.txt"}})
	if err != nil || len(cs) != 2 {
		t.Errorf("path filter: %v, %d commits", err, len(cs))
	}

	if _, err := Read(context.Background(), Options{RepoDir: filepath.Join(dir, "missing")}); err == nil {
		t.Error("expected error for missing repo")
	}
}
