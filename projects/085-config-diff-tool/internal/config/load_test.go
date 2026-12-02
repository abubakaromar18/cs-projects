package config

import (
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"testing"
)

func TestParseFormat(t *testing.T) {
	for in, want := range map[string]Format{"": Auto, "AUTO": Auto, "json": JSON, "yml": YAML, "yaml": YAML} {
		got, err := ParseFormat(in)
		if err != nil || got != want {
			t.Errorf("ParseFormat(%q) = %v, %v; want %v", in, got, err, want)
		}
	}
	if _, err := ParseFormat("toml"); err == nil {
		t.Error("expected error for unsupported format")
	}
}

func TestDetectFormat(t *testing.T) {
	cases := []struct {
		name, data string
		want       Format
	}{
		{"a.json", "", JSON},
		{"a.YAML", "", YAML},
		{"a.yml", "{}", YAML}, // extension wins over content
		{"-", `{"a":1}`, JSON},
		{"-", `[1,2]`, JSON},
		{"-", "a: 1", YAML},
		{"-", "{a: 1}", YAML}, // flow YAML, not valid JSON
	}
	for _, c := range cases {
		if got := DetectFormat(c.name, []byte(c.data)); got != c.want {
			t.Errorf("DetectFormat(%q, %q) = %v, want %v", c.name, c.data, got, c.want)
		}
	}
}

func TestJSONAndYAMLDecodeToSameTree(t *testing.T) {
	j, err := Decode("x.json", []byte(`{"a":[1,"b",{"c":null}],"d":true}`), Auto)
	if err != nil {
		t.Fatal(err)
	}
	y, err := Decode("x.yaml", []byte("d: true\na:\n  - 1\n  - b\n  - c:\n"), Auto)
	if err != nil {
		t.Fatal(err)
	}
	if !reflect.DeepEqual(j, y) {
		t.Errorf("trees differ:\njson %#v\nyaml %#v", j, y)
	}
}

func TestDecodeErrors(t *testing.T) {
	if _, err := Decode("bad.json", []byte(`{"a":`), Auto); err == nil || !strings.Contains(err.Error(), "invalid JSON") {
		t.Errorf("want invalid JSON error, got %v", err)
	}
	if _, err := Decode("two.json", []byte(`{} {}`), Auto); err == nil {
		t.Error("want error for trailing JSON value")
	}
	if _, err := Decode("bad.yaml", []byte("a: 1\na: 2"), Auto); err == nil || !strings.Contains(err.Error(), "bad.yaml") {
		t.Errorf("want YAML error naming the file, got %v", err)
	}
}

func TestLoadFileAndStdin(t *testing.T) {
	dir := t.TempDir()
	p := filepath.Join(dir, "c.yaml")
	if err := os.WriteFile(p, []byte("k: v\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	v, err := Load(p, Auto, nil)
	if err != nil || !reflect.DeepEqual(v, map[string]any{"k": "v"}) {
		t.Errorf("Load file = %#v, %v", v, err)
	}
	v, err = Load("-", JSON, strings.NewReader(`[1]`))
	if err != nil || !reflect.DeepEqual(v, []any{1.0}) {
		t.Errorf("Load stdin = %#v, %v", v, err)
	}
	if _, err := Load(filepath.Join(dir, "missing.json"), Auto, nil); err == nil {
		t.Error("want error for missing file")
	}
}
