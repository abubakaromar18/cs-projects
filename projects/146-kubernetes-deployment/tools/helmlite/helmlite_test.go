package main

import (
	"strings"
	"testing"
)

func TestToYAMLLayout(t *testing.T) {
	v := map[string]interface{}{
		"b": []interface{}{"x", map[string]interface{}{"k": int64(1), "a": true}},
		"a": map[string]interface{}{"nested": "value", "empty": map[string]interface{}{}},
		"c": []interface{}{[]interface{}{"p", "q"}},
		"d": []interface{}{},
	}
	want := strings.Join([]string{
		"a:",
		"  empty: {}",
		"  nested: value",
		"b:",
		"- x",
		"- a: true",
		"  k: 1",
		"c:",
		"- - p",
		"  - q",
		"d: []",
	}, "\n")
	if got := toYAML(v); got != want {
		t.Fatalf("toYAML:\n%s\nwant:\n%s", got, want)
	}
}

func TestScalarQuoting(t *testing.T) {
	cases := map[interface{}]string{
		"plain":          "plain",
		"":               `""`,
		"true":           `"true"`,
		"No":             `"No"`,
		"8080":           `"8080"`,
		"1.5":            `"1.5"`,
		"1e3":            `"1e3"`,
		"25%":            "25%", // plain: a string in YAML
		"*":              `"*"`,
		"a: b":           `"a: b"`,
		"line\nbreak":    `"line\nbreak"`,
		" padded":        `" padded"`,
		"100m":           "100m",
		"RuntimeDefault": "RuntimeDefault",
		int64(42):        "42",
		3.0:              "3",
		0.25:             "0.25",
		false:            "false",
	}
	for in, want := range cases {
		if got := scalar(in); got != want {
			t.Errorf("scalar(%#v) = %s, want %s", in, got, want)
		}
	}
	if scalar(nil) != "null" {
		t.Error("nil should be null")
	}
}

func TestStringFuncs(t *testing.T) {
	if got := trunc(3, "abcdef"); got != "abc" {
		t.Errorf("trunc = %q", got)
	}
	if got := trunc(-2, "abcdef"); got != "ef" {
		t.Errorf("trunc negative = %q", got)
	}
	if got := trunc(10, "abc"); got != "abc" {
		t.Errorf("trunc short = %q", got)
	}
	if got := indent(2, "a\nb"); got != "  a\n  b" {
		t.Errorf("indent = %q", got)
	}
	if got := strval(int64(7)); got != "7" {
		t.Errorf("strval = %q", got)
	}
}

func TestDefaultAndEmpty(t *testing.T) {
	for _, v := range []interface{}{nil, "", int64(0), 0.0, false,
		map[string]interface{}{}, []interface{}{}} {
		if !isEmpty(v) {
			t.Errorf("isEmpty(%#v) = false", v)
		}
		if defaultFn("d", v) != "d" {
			t.Errorf("default should replace %#v", v)
		}
	}
	if defaultFn("d", "set") != "set" || defaultFn("d") != "d" {
		t.Error("default mishandles a set value or a missing argument")
	}
	if toInt("12") != 12 || toInt(int64(3)) != 3 || toInt(2.9) != 2 || toInt("x") != 0 {
		t.Error("toInt conversions")
	}
	if _, err := dict("odd"); err == nil {
		t.Error("dict with odd args should fail")
	}
}

func render(t *testing.T, values map[string]interface{}, notes bool) (string, error) {
	t.Helper()
	return Render(&Input{
		ChartDir: "testdata/mini",
		Values:   values,
		Chart:    map[string]interface{}{"Name": "mini"},
		Release:  map[string]interface{}{"Name": "rel"},
		Notes:    notes,
	})
}

func TestRenderChart(t *testing.T) {
	out, err := render(t, map[string]interface{}{
		"name":   "abcdefgh",
		"labels": map[string]interface{}{"tier": "web"},
		"count":  int64(3),
	}, false)
	if err != nil {
		t.Fatal(err)
	}
	for _, want := range []string{
		"# Source: mini/templates/cm.yaml",
		"name: abcde",   // include + default + trunc across files
		"    tier: web", // toYaml | nindent
		`missing: ""`,   // <no value> erased
		"release: rel",  // .Release merged over defaults
		"template: mini/templates/cm.yaml",
		"count: 3",
		"big: true",
	} {
		if !strings.Contains(out, want) {
			t.Errorf("output lacks %q:\n%s", want, out)
		}
	}
	if strings.Contains(out, "Disabled") || strings.Contains(out, "off.yaml") {
		t.Error("a template whose `if` is false must produce no document")
	}
	if strings.Contains(out, "Installed") || strings.Contains(out, "_helpers") {
		t.Error("NOTES.txt and partials must not be rendered as manifests")
	}
}

func TestRenderErrors(t *testing.T) {
	if _, err := render(t, map[string]interface{}{"explode": true, "count": int64(1)}, false); err == nil ||
		!strings.Contains(err.Error(), "boom: explode is set") {
		t.Errorf("fail() not surfaced: %v", err)
	}
	if _, err := render(t, map[string]interface{}{}, false); err == nil ||
		!strings.Contains(err.Error(), "count is required") {
		t.Errorf("required() not surfaced: %v", err)
	}
}

func TestRenderNotes(t *testing.T) {
	out, err := render(t, map[string]interface{}{"count": int64(1)}, true)
	if err != nil {
		t.Fatal(err)
	}
	if strings.TrimSpace(out) != "Installed mini." {
		t.Errorf("notes = %q", out)
	}
}

func TestDecodeKeepsIntegers(t *testing.T) {
	in, err := decodeInput(strings.NewReader(
		`{"chartDir":"x","values":{"n":3,"f":0.5,"l":[1]},"chart":{"Name":"c"}}`))
	if err != nil {
		t.Fatal(err)
	}
	if _, ok := in.Values["n"].(int64); !ok {
		t.Errorf("n decoded as %T", in.Values["n"])
	}
	if _, ok := in.Values["f"].(float64); !ok {
		t.Errorf("f decoded as %T", in.Values["f"])
	}
	if _, ok := in.Values["l"].([]interface{})[0].(int64); !ok {
		t.Error("list items not normalised")
	}
}
