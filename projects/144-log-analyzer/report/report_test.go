package report

import (
	"bytes"
	"encoding/json"
	"testing"
	"time"

	"github.com/abubakaromar18/cs-projects/projects/144-log-analyzer/metrics"
	"github.com/abubakaromar18/cs-projects/projects/144-log-analyzer/parser"
)

func TestHumanBytes(t *testing.T) {
	cases := map[uint64]string{0: "0 B", 1023: "1023 B", 1024: "1.0 KiB", 1536: "1.5 KiB", 5 << 30: "5.0 GiB"}
	for n, want := range cases {
		if got := HumanBytes(n); got != want {
			t.Errorf("HumanBytes(%d) = %q, want %q", n, got, want)
		}
	}
}

func TestSummarizeAndJSON(t *testing.T) {
	a := metrics.New(time.Hour)
	t0 := time.Date(2026, 1, 1, 0, 0, 0, 0, time.UTC)
	for i := 0; i < 10; i++ {
		a.Add(parser.Entry{RemoteAddr: "1.1.1.1", Method: "GET", Path: "/", Status: 200,
			Time: t0.Add(time.Duration(i) * time.Second), Duration: time.Duration(i+1) * time.Millisecond})
	}
	s := Summarize(a, 5)
	if s.Requests != 10 || s.RequestsPerSec < 1.1 || s.RequestsPerSec > 1.12 {
		t.Errorf("requests=%d rate=%v", s.Requests, s.RequestsPerSec)
	}
	if s.Latency == nil || s.Latency.MaxMs != 10 || s.Latency.MinMs != 1 {
		t.Errorf("latency %+v", s.Latency)
	}
	var buf bytes.Buffer
	if err := WriteJSON(&buf, s); err != nil {
		t.Fatal(err)
	}
	var back Summary
	if err := json.Unmarshal(buf.Bytes(), &back); err != nil || back.Requests != 10 {
		t.Errorf("round trip failed: %v %+v", err, back)
	}
}

func TestEmptySummary(t *testing.T) {
	s := Summarize(metrics.New(time.Hour), 5)
	var buf bytes.Buffer
	if err := WriteText(&buf, s); err != nil || s.Latency != nil || s.First != nil {
		t.Errorf("empty summary mishandled: %v", err)
	}
}
