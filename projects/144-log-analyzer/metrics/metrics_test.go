package metrics

import (
	"fmt"
	"math"
	"math/rand"
	"sort"
	"testing"
	"time"

	"github.com/abubakaromar18/cs-projects/projects/144-log-analyzer/parser"
)

func TestHistogramQuantilesWithinError(t *testing.T) {
	rng := rand.New(rand.NewSource(1))
	h := NewHistogram()
	var raw []time.Duration
	for i := 0; i < 20000; i++ {
		// Log-normal-ish latencies between ~1ms and ~1s.
		d := time.Duration(math.Exp(rng.NormFloat64()*1.2+3) * float64(time.Millisecond))
		raw = append(raw, d)
		h.Record(d)
	}
	sort.Slice(raw, func(i, j int) bool { return raw[i] < raw[j] })
	for _, q := range []float64{0.5, 0.9, 0.99} {
		exact := raw[int(math.Ceil(q*float64(len(raw))))-1]
		got := h.Quantile(q)
		relErr := math.Abs(float64(got-exact)) / float64(exact)
		if relErr > 0.10 {
			t.Errorf("q=%.2f: got %v, exact %v (err %.1f%%)", q, got, exact, relErr*100)
		}
	}
	if h.Min() != raw[0] || h.Max() != raw[len(raw)-1] {
		t.Errorf("min/max not exact")
	}
}

func TestHistogramMergeEqualsSingle(t *testing.T) {
	a, b, all := NewHistogram(), NewHistogram(), NewHistogram()
	for i := 1; i <= 1000; i++ {
		d := time.Duration(i) * time.Millisecond
		all.Record(d)
		if i%2 == 0 {
			a.Record(d)
		} else {
			b.Record(d)
		}
	}
	a.Merge(b)
	for _, q := range []float64{0, 0.25, 0.5, 0.75, 1} {
		if a.Quantile(q) != all.Quantile(q) {
			t.Errorf("q=%v: merged %v != single %v", q, a.Quantile(q), all.Quantile(q))
		}
	}
	if a.Mean() != all.Mean() || a.Count() != 1000 {
		t.Errorf("mean/count mismatch")
	}
}

func TestHistogramEmpty(t *testing.T) {
	h := NewHistogram()
	if h.Quantile(0.5) != 0 || h.Mean() != 0 || h.Min() != 0 {
		t.Error("empty histogram should report zeros")
	}
}

func TestTopK(t *testing.T) {
	c := Counter{"a": 5, "b": 9, "c": 5, "d": 1, "e": 7}
	got := c.TopK(3)
	want := []KV{{"b", 9}, {"e", 7}, {"a", 5}} // a beats c on the tie
	if fmt.Sprint(got) != fmt.Sprint(want) {
		t.Errorf("TopK(3) = %v, want %v", got, want)
	}
	if len(c.TopK(100)) != 5 {
		t.Error("TopK larger than map should return all")
	}
	if c.TopK(0) != nil {
		t.Error("TopK(0) should be nil")
	}
}

func TestTopKMatchesSort(t *testing.T) {
	rng := rand.New(rand.NewSource(7))
	c := Counter{}
	for i := 0; i < 5000; i++ {
		c[fmt.Sprintf("k%d", rng.Intn(300))]++
	}
	var all []KV
	for k, v := range c {
		all = append(all, KV{k, v})
	}
	sort.Slice(all, func(i, j int) bool { return less(all[j], all[i]) })
	if fmt.Sprint(c.TopK(20)) != fmt.Sprint(all[:20]) {
		t.Error("heap TopK disagrees with full sort")
	}
}

func entry(ip, path string, status int, at time.Time, dur time.Duration) parser.Entry {
	return parser.Entry{RemoteAddr: ip, Method: "GET", Path: path, Status: status, Bytes: 100, Time: at, Duration: dur}
}

func TestAggregatorAddAndMerge(t *testing.T) {
	t0 := time.Date(2026, 1, 1, 9, 30, 0, 0, time.UTC)
	es := []parser.Entry{
		entry("1.1.1.1", "/a?x=1", 200, t0, 10*time.Millisecond),
		entry("1.1.1.1", "/a?x=2", 200, t0.Add(time.Minute), 20*time.Millisecond),
		entry("2.2.2.2", "/b", 500, t0.Add(time.Hour), -1),
		entry("3.3.3.3", "/b", 404, t0.Add(-time.Hour), 5*time.Millisecond),
	}
	single := New(time.Hour)
	for _, e := range es {
		single.Add(e)
	}
	x, y := New(time.Hour), New(time.Hour)
	x.Add(es[0])
	x.Add(es[2])
	y.Add(es[1])
	y.Add(es[3])
	y.AddError()
	x.Merge(y)

	for name, a := range map[string]*Aggregator{"single": single, "merged": x} {
		if a.Requests != 4 || a.Bytes != 400 {
			t.Errorf("%s: requests=%d bytes=%d", name, a.Requests, a.Bytes)
		}
		if a.Paths["/a"] != 2 {
			t.Errorf("%s: query string not normalised: %v", name, a.Paths)
		}
		if a.StatusClass[2] != 2 || a.StatusClass[4] != 1 || a.StatusClass[5] != 1 {
			t.Errorf("%s: classes %v", name, a.StatusClass)
		}
		if a.ErrorRate() != 0.25 || a.ErrorPaths["/b"] != 1 {
			t.Errorf("%s: error tracking wrong", name)
		}
		if !a.First.Equal(t0.Add(-time.Hour)) || !a.Last.Equal(t0.Add(time.Hour)) {
			t.Errorf("%s: range %v..%v", name, a.First, a.Last)
		}
		if len(a.PerBucket) != 3 || a.PerBucket[time.Date(2026, 1, 1, 9, 0, 0, 0, time.UTC)] != 2 {
			t.Errorf("%s: buckets %v", name, a.PerBucket)
		}
		if a.Latency.Count() != 3 {
			t.Errorf("%s: latency samples %d, want 3 (one had none)", name, a.Latency.Count())
		}
	}
	if x.ParseErrors != 1 {
		t.Errorf("parse errors not merged")
	}
}
