package main

import (
	"bytes"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func runCLI(args []string, stdin string) (int, string, string) {
	var out, errb bytes.Buffer
	code := run(args, strings.NewReader(stdin), &out, &errb)
	return code, out.String(), errb.String()
}

func TestFileWeak(t *testing.T) {
	code, out, _ := runCLI([]string{"-file", "../../testdata/weak.txt"}, "")
	if code != 0 || !strings.Contains(out, "Grade: F") {
		t.Fatalf("code %d, out:\n%s", code, out)
	}
}

func TestFileStrongJSON(t *testing.T) {
	code, out, _ := runCLI([]string{"-json", "-file", "../../testdata/strong.txt"}, "")
	if code != 0 {
		t.Fatalf("exit %d", code)
	}
	var r struct {
		Grade string `json:"grade"`
		Score int    `json:"score"`
	}
	if err := json.Unmarshal([]byte(out), &r); err != nil {
		t.Fatal(err)
	}
	if r.Grade != "A+" || r.Score != 100 {
		t.Fatalf("got %+v", r)
	}
}

func TestStdinAndHTTPSFlag(t *testing.T) {
	dump := "Strict-Transport-Security: max-age=31536000\n"
	_, out, _ := runCLI([]string{"-https=false", "-file", "-"}, dump)
	if !strings.Contains(out, "plain HTTP") {
		t.Fatalf("expected plain-HTTP HSTS failure:\n%s", out)
	}
}

func TestFailUnder(t *testing.T) {
	code, _, errOut := runCLI([]string{"-fail-under", "50", "-file", "../../testdata/weak.txt"}, "")
	if code != 2 || !strings.Contains(errOut, "below threshold") {
		t.Fatalf("code %d stderr %q", code, errOut)
	}
}

func TestLiveLocalServer(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("X-Frame-Options", "DENY")
	}))
	defer srv.Close()
	code, out, _ := runCLI([]string{"-no-color", srv.URL}, "")
	if code != 0 || !strings.Contains(out, "[PASS] X-Frame-Options") || !strings.Contains(out, "HTTP status: 200") {
		t.Fatalf("code %d out:\n%s", code, out)
	}
}

func TestUsageErrors(t *testing.T) {
	if code, _, errOut := runCLI(nil, ""); code != 1 || !strings.Contains(errOut, "usage") {
		t.Fatalf("no args: %d %q", code, errOut)
	}
	if code, _, _ := runCLI([]string{"-file", "does-not-exist.txt"}, ""); code != 1 {
		t.Fatalf("missing file: %d", code)
	}
	if code, _, _ := runCLI([]string{"ftp://x"}, ""); code != 1 {
		t.Fatalf("bad scheme: %d", code)
	}
}
