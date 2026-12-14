package lang

import "testing"

func TestDetect(t *testing.T) {
	tests := []struct {
		path, head, want string
	}{
		{"main.go", "", "Go"},
		{"src/App.TSX", "", "TypeScript"},
		{"lib/x.H", "", "C"},
		{"Makefile", "", "Make"},
		{"build/Dockerfile", "", "Dockerfile"},
		{"analysis.R", "", "R"},
		{"bin/tool", "#!/usr/bin/env python3\nprint(1)\n", "Python"},
		{"bin/tool", "#!/usr/bin/python3.12\n", "Python"},
		{"run", "#!/bin/bash -e\n", "Shell"},
		{"run", "#!/usr/bin/env -S node --no-warnings\n", "JavaScript"},
		{"README", "hello", ""},
		{"x.unknown", "", ""},
		{"script", "#!\n", ""},
	}
	for _, tt := range tests {
		got := ""
		if l := Detect(tt.path, []byte(tt.head)); l != nil {
			got = l.Name
		}
		if got != tt.want {
			t.Errorf("Detect(%q, %q) = %q, want %q", tt.path, tt.head, got, tt.want)
		}
	}
}

// Every extension and filename must belong to exactly one language,
// otherwise detection would silently depend on table order.
func TestNoDuplicateKeys(t *testing.T) {
	ext, names := map[string]string{}, map[string]string{}
	for _, l := range All {
		for _, e := range l.Extensions {
			if prev, ok := ext[e]; ok {
				t.Errorf("extension %s claimed by %s and %s", e, prev, l.Name)
			}
			ext[e] = l.Name
		}
		for _, f := range l.Filenames {
			if prev, ok := names[f]; ok {
				t.Errorf("filename %s claimed by %s and %s", f, prev, l.Name)
			}
			names[f] = l.Name
		}
	}
}

func TestByNameAndNames(t *testing.T) {
	if ByName("gO") == nil || ByName("nope") != nil {
		t.Fatal("ByName lookup is wrong")
	}
	n := Names()
	if len(n) != len(All) {
		t.Fatalf("Names() returned %d, want %d", len(n), len(All))
	}
	for i := 1; i < len(n); i++ {
		if n[i-1] > n[i] {
			t.Fatalf("Names() not sorted: %q > %q", n[i-1], n[i])
		}
	}
}
