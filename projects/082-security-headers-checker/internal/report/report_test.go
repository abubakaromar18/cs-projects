package report

import (
	"bytes"
	"encoding/json"
	"strings"
	"testing"

	"github.com/abubakaromar18/cs-projects/projects/082-security-headers-checker/internal/audit"
)

func sample() audit.Result {
	return audit.Result{
		Score: 72, Grade: "B",
		Findings: []audit.Finding{
			{Header: "X-Frame-Options", Status: audit.Fail, Message: "missing", Max: 15},
			{Header: "Server", Status: audit.Warn, Message: "version", Earned: -5, Value: strings.Repeat("x", 200)},
			{Header: "X-Content-Type-Options", Status: audit.Pass, Message: "ok", Earned: 10, Max: 10, Value: "nosniff"},
		},
	}
}

func TestTextPlain(t *testing.T) {
	var buf bytes.Buffer
	if err := Text(&buf, Meta{Target: "https://a.test", StatusCode: 200, HTTPS: true}, sample(), false); err != nil {
		t.Fatal(err)
	}
	out := buf.String()
	for _, want := range []string{"https://a.test", "[FAIL] X-Frame-Options (0/15)", "[WARN] Server (-5)", "(10/10)", "Score: 72/100", "Grade: B", "1 pass, 1 warn, 1 fail"} {
		if !strings.Contains(out, want) {
			t.Errorf("output missing %q:\n%s", want, out)
		}
	}
	if strings.Contains(out, "\033[") {
		t.Error("colour codes present with colour disabled")
	}
	if strings.Contains(out, strings.Repeat("x", 100)) {
		t.Error("long value was not truncated")
	}
}

func TestTextColor(t *testing.T) {
	var buf bytes.Buffer
	Text(&buf, Meta{Target: "x"}, sample(), true)
	if !strings.Contains(buf.String(), red+"[FAIL]"+reset) {
		t.Error("expected red FAIL tag")
	}
}

func TestJSON(t *testing.T) {
	var buf bytes.Buffer
	if err := JSON(&buf, Meta{Target: "https://a.test", HTTPS: true}, sample()); err != nil {
		t.Fatal(err)
	}
	var got struct {
		Target   string `json:"target"`
		Grade    string `json:"grade"`
		Score    int    `json:"score"`
		Findings []struct {
			Header string `json:"header"`
			Status string `json:"status"`
		} `json:"findings"`
	}
	if err := json.Unmarshal(buf.Bytes(), &got); err != nil {
		t.Fatalf("invalid JSON: %v\n%s", err, buf.String())
	}
	if got.Target != "https://a.test" || got.Grade != "B" || got.Score != 72 || got.Findings[0].Status != "FAIL" {
		t.Fatalf("got %+v", got)
	}
}
