package main

import (
	"bytes"
	"encoding/json"
	"strings"
	"testing"
)

// runCLI invokes run() from the module root's testdata via relative paths.
func runCLI(t *testing.T, stdin string, args ...string) (int, string, string) {
	t.Helper()
	var out, errb bytes.Buffer
	code := run(args, strings.NewReader(stdin), &out, &errb, false)
	return code, out.String(), errb.String()
}

const (
	v1yaml = "../../testdata/app-v1.yaml"
	v1json = "../../testdata/app-v1.json"
	v2yaml = "../../testdata/app-v2.yaml"
)

func TestEquivalentAcrossFormats(t *testing.T) {
	code, out, _ := runCLI(t, "", v1yaml, v1json)
	if code != exitSame || !strings.Contains(out, "No semantic differences") {
		t.Errorf("code=%d out=%s", code, out)
	}
}

func TestDifferentConfigs(t *testing.T) {
	code, out, _ := runCLI(t, "", "-key", "name", "-ignore", "metadata", v1yaml, v2yaml)
	if code != exitDiff {
		t.Fatalf("want exit 1, got %d", code)
	}
	for _, want := range []string{
		"+ containers[name=metrics]",
		`~ containers[name=web].image: "checkout:1.4.0" -> "checkout:1.5.0"`,
		`~ database.port: 5432 -> "5432"  (type number -> string)`,
		"~ database.pool.max: 10 -> 20",
		`+ features[2]: "wishlist"`,
		"- service.debug: false",
		"8 change(s)",
	} {
		if !strings.Contains(out, want) {
			t.Errorf("missing %q in:\n%s", want, out)
		}
	}
	if strings.Contains(out, "metadata") {
		t.Error("ignored path was reported")
	}
}

func TestJSONOutputAndQuiet(t *testing.T) {
	code, out, _ := runCLI(t, "", "-o", "json", "-ignore", "metadata,containers,features", v1yaml, v2yaml)
	if code != exitDiff {
		t.Fatalf("exit %d", code)
	}
	var r struct {
		Changes []struct{ Path string }
	}
	if err := json.Unmarshal([]byte(out), &r); err != nil {
		t.Fatalf("bad JSON: %v", err)
	}
	if len(r.Changes) != 4 {
		t.Errorf("want 4 changes, got %+v", r.Changes)
	}

	code, out, _ = runCLI(t, "", "-q", v1yaml, v2yaml)
	if code != exitDiff || out != "" {
		t.Errorf("quiet mode: code=%d out=%q", code, out)
	}
}

func TestStdin(t *testing.T) {
	code, _, errOut := runCLI(t, "service: {name: checkout}\n", "-ignore", "service.*,database,features,containers,metadata", "-", v1yaml)
	if code != exitSame {
		t.Errorf("stdin compare: code=%d err=%s", code, errOut)
	}
}

func TestErrors(t *testing.T) {
	cases := [][]string{
		{},                                  // no files
		{v1yaml},                            // one file
		{"-", "-"},                          // both stdin
		{"-o", "xml", v1yaml, v2yaml},       // bad output
		{"-format", "toml", v1yaml, v2yaml}, // bad format
		{"-color", "rainbow", v1yaml, v2yaml},
		{v1yaml, "does-not-exist.yaml"},
		{"-format", "json", v1yaml, v2yaml}, // YAML forced through the JSON decoder
		{"-nope", v1yaml, v2yaml},
	}
	for _, args := range cases {
		if code, _, _ := runCLI(t, "", args...); code != exitError {
			t.Errorf("args %v: want exit 2, got %d", args, code)
		}
	}
}

func TestHelp(t *testing.T) {
	code, _, errOut := runCLI(t, "", "-h")
	if code != exitSame || !strings.Contains(errOut, "usage: configdiff") {
		t.Errorf("help: code=%d stderr=%s", code, errOut)
	}
}

func TestColorMode(t *testing.T) {
	t.Setenv("NO_COLOR", "")
	if c, _ := colorMode("auto", true); !c {
		t.Error("auto on a tty should colour")
	}
	if c, _ := colorMode("auto", false); c {
		t.Error("auto off a tty should not colour")
	}
	t.Setenv("NO_COLOR", "1")
	if c, _ := colorMode("auto", true); c {
		t.Error("NO_COLOR should disable colour")
	}
	if c, _ := colorMode("always", false); !c {
		t.Error("always should colour")
	}
}
