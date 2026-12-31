package main

import (
	"bytes"
	"encoding/json"
	"strings"
	"testing"
)

func TestTextReport(t *testing.T) {
	var out, errb bytes.Buffer
	code := run([]string{"-top", "3", "../../testdata/sample.log"}, nil, &out, &errb)
	if code != 0 {
		t.Fatalf("exit %d: %s", code, errb.String())
	}
	s := out.String()
	for _, want := range []string{"requests        18", "unique clients  4", "5xx error rate  11.11%", "/api/report", "== Traffic =="} {
		if !strings.Contains(s, want) {
			t.Errorf("report missing %q\n%s", want, s)
		}
	}
}

func TestJSONFromStdinWithStatusFilter(t *testing.T) {
	in := strings.NewReader(
		`1.1.1.1 - - [01/Jan/2026:00:00:00 +0000] "GET /ok HTTP/1.1" 200 10` + "\n" +
			`1.1.1.1 - - [01/Jan/2026:00:00:01 +0000] "GET /nope HTTP/1.1" 404 10` + "\n" +
			`2.2.2.2 - - [01/Jan/2026:00:00:02 +0000] "GET /boom HTTP/1.1" 503 10` + "\n")
	var out, errb bytes.Buffer
	if code := run([]string{"-json", "-status", "4xx,5"}, in, &out, &errb); code != 0 {
		t.Fatalf("exit %d: %s", code, errb.String())
	}
	var got struct {
		Requests      uint64            `json:"requests"`
		StatusClasses map[string]uint64 `json:"status_classes"`
	}
	if err := json.Unmarshal(out.Bytes(), &got); err != nil {
		t.Fatal(err)
	}
	if got.Requests != 2 || got.StatusClasses["4xx"] != 1 || got.StatusClasses["5xx"] != 1 {
		t.Errorf("got %+v", got)
	}
}

func TestBadFlagsAndFiles(t *testing.T) {
	var out, errb bytes.Buffer
	if code := run([]string{"-status", "9"}, nil, &out, &errb); code != 2 {
		t.Errorf("bad -status: exit %d, want 2", code)
	}
	if code := run([]string{"/no/such/file.log"}, nil, &out, &errb); code != 1 {
		t.Errorf("missing file: exit %d, want 1", code)
	}
}
