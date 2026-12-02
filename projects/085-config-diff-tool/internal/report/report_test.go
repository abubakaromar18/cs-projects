package report

import (
	"bytes"
	"encoding/json"
	"math"
	"strings"
	"testing"

	"github.com/abubakaromar18/cs-projects/projects/085-config-diff-tool/internal/diff"
)

func sampleChanges() []diff.Change {
	old := map[string]any{"port": 5432.0, "gone": nil, "ratio": 1.0}
	new := map[string]any{"port": "5432", "added": false, "ratio": math.Inf(1)}
	return diff.Compare(old, new, diff.Options{})
}

func TestText(t *testing.T) {
	var buf bytes.Buffer
	if err := Text(&buf, "a.yaml", "b.json", sampleChanges(), false); err != nil {
		t.Fatal(err)
	}
	out := buf.String()
	for _, want := range []string{
		"--- a.yaml", "+++ b.json",
		"+ added: false",
		"- gone: null",
		`~ port: 5432 -> "5432"  (type number -> string)`,
		"~ ratio: 1 -> .inf",
		"4 change(s): 1 added, 1 removed, 2 changed",
	} {
		if !strings.Contains(out, want) {
			t.Errorf("text output missing %q:\n%s", want, out)
		}
	}
	if strings.Contains(out, "\x1b[") {
		t.Error("colour codes emitted with color=false")
	}
}

func TestTextColorAndEqual(t *testing.T) {
	var buf bytes.Buffer
	Text(&buf, "a", "b", sampleChanges(), true)
	if !strings.Contains(buf.String(), "\x1b[32m+ added") {
		t.Errorf("expected green added line:\n%q", buf.String())
	}
	buf.Reset()
	Text(&buf, "a", "b", nil, true)
	if !strings.Contains(buf.String(), "No semantic differences") {
		t.Errorf("unexpected equal output %q", buf.String())
	}
}

func TestJSON(t *testing.T) {
	var buf bytes.Buffer
	if err := JSON(&buf, "a", "b", sampleChanges()); err != nil {
		t.Fatal(err)
	}
	var got struct {
		Equal   bool
		Summary Summary
		Changes []map[string]any
	}
	if err := json.Unmarshal(buf.Bytes(), &got); err != nil {
		t.Fatalf("invalid JSON: %v\n%s", err, buf.String())
	}
	if got.Equal || got.Summary != (Summary{Added: 1, Removed: 1, Changed: 2}) {
		t.Errorf("bad summary: %+v", got)
	}
	byPath := map[string]map[string]any{}
	for _, c := range got.Changes {
		byPath[c["path"].(string)] = c
	}
	if c := byPath["added"]; c["new"] != false || c["old"] != nil {
		t.Errorf("added entry wrong: %v", c)
	}
	if _, hasNew := byPath["gone"]["new"]; hasNew {
		t.Error("removed entry should not have a new field")
	}
	if v, hasOld := byPath["gone"]["old"]; !hasOld || v != nil {
		t.Error("removed null should keep an explicit old: null")
	}
	if byPath["port"]["type_changed"] != true {
		t.Error("type_changed not set")
	}
	if byPath["ratio"]["new"] != ".inf" {
		t.Errorf("infinity not made JSON-safe: %v", byPath["ratio"])
	}
}

func TestJSONEqual(t *testing.T) {
	var buf bytes.Buffer
	JSON(&buf, "a", "b", nil)
	if !strings.Contains(buf.String(), `"equal": true`) || !strings.Contains(buf.String(), `"changes": []`) {
		t.Errorf("unexpected: %s", buf.String())
	}
}
