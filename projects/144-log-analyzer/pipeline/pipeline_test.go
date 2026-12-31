package pipeline

import (
	"fmt"
	"os"
	"strings"
	"testing"
	"time"

	"github.com/abubakaromar18/cs-projects/projects/144-log-analyzer/parser"
)

func TestRunSampleFile(t *testing.T) {
	f, err := os.Open("../testdata/sample.log")
	if err != nil {
		t.Fatal(err)
	}
	defer f.Close()
	var badLines []int
	agg, err := Run(f, Options{
		Workers: 3, BatchSize: 4, BucketSize: time.Hour,
		OnError: func(n int, _ string, _ error) { badLines = append(badLines, n) },
	})
	if err != nil {
		t.Fatal(err)
	}
	if agg.Requests != 18 || agg.ParseErrors != 1 {
		t.Errorf("requests=%d errors=%d, want 18 and 1", agg.Requests, agg.ParseErrors)
	}
	if len(badLines) != 1 || badLines[0] != 8 {
		t.Errorf("bad lines reported: %v, want [8]", badLines)
	}
	if len(agg.Clients) != 4 {
		t.Errorf("unique clients = %d", len(agg.Clients))
	}
	if agg.StatusClass[5] != 2 || agg.ErrorPaths["/api/report"] != 2 {
		t.Errorf("5xx tracking wrong: %v %v", agg.StatusClass, agg.ErrorPaths)
	}
	if agg.Latency.Count() != 17 {
		t.Errorf("latency samples = %d, want 17", agg.Latency.Count())
	}
	if len(agg.PerBucket) != 3 {
		t.Errorf("hour buckets = %d, want 3", len(agg.PerBucket))
	}
}

// The result must not depend on how many workers or how big the batches
// are: aggregation is order-independent.
func TestRunDeterministicAcrossConfigs(t *testing.T) {
	var b strings.Builder
	t0 := time.Date(2026, 5, 1, 0, 0, 0, 0, time.UTC)
	for i := 0; i < 5000; i++ {
		status := []int{200, 200, 200, 301, 404, 500}[i%6]
		fmt.Fprintf(&b, "10.0.%d.%d - - [%s] \"GET /p%d HTTP/1.1\" %d %d \"-\" \"ua%d\" 0.%03d\n",
			i%7, i%13, t0.Add(time.Duration(i)*time.Second).Format(parser.TimeLayout),
			i%50, status, i, i%3, i%1000)
		if i%997 == 0 {
			b.WriteString("corrupt\n")
		}
	}
	input := b.String()

	var ref string
	for _, cfg := range []Options{{Workers: 1, BatchSize: 1}, {Workers: 4, BatchSize: 7}, {Workers: 16, BatchSize: 1000}} {
		cfg.BucketSize = 10 * time.Minute
		agg, err := Run(strings.NewReader(input), cfg)
		if err != nil {
			t.Fatal(err)
		}
		got := fmt.Sprint(agg.Requests, agg.ParseErrors, agg.Bytes, agg.StatusClass,
			agg.Paths.TopK(5), agg.Clients.TopK(5), len(agg.PerBucket),
			agg.Latency.Quantile(0.5), agg.Latency.Quantile(0.99), agg.First, agg.Last)
		if ref == "" {
			ref = got
			if agg.Requests != 5000 || agg.ParseErrors != 6 {
				t.Fatalf("requests=%d errors=%d", agg.Requests, agg.ParseErrors)
			}
		} else if got != ref {
			t.Errorf("config %+v gave\n %s\nwant\n %s", cfg, got, ref)
		}
	}
}

func TestRunFilter(t *testing.T) {
	f, _ := os.Open("../testdata/sample.log")
	defer f.Close()
	agg, err := Run(f, Options{Filter: func(e parser.Entry) bool { return strings.HasPrefix(e.Path, "/api") }})
	if err != nil {
		t.Fatal(err)
	}
	if agg.Requests != 8 {
		t.Errorf("filtered requests = %d, want 8", agg.Requests)
	}
}

func TestRunLineTooLong(t *testing.T) {
	_, err := Run(strings.NewReader(strings.Repeat("x", maxLineLen+10)), Options{})
	if err == nil {
		t.Fatal("expected error for oversized line")
	}
}
