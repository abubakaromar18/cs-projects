// Package report renders an Aggregator as a human-readable text report or
// as machine-readable JSON.
package report

import (
	"encoding/json"
	"fmt"
	"io"
	"sort"
	"strings"
	"time"

	"github.com/abubakaromar18/cs-projects/projects/144-log-analyzer/metrics"
)

// Summary is the stable, serialisable view of the metrics.
type Summary struct {
	Requests       uint64            `json:"requests"`
	ParseErrors    uint64            `json:"parse_errors"`
	UniqueClients  int               `json:"unique_clients"`
	Bytes          uint64            `json:"bytes"`
	First          *time.Time        `json:"first,omitempty"`
	Last           *time.Time        `json:"last,omitempty"`
	RequestsPerSec float64           `json:"requests_per_sec"`
	ErrorRate      float64           `json:"error_rate"`
	StatusClasses  map[string]uint64 `json:"status_classes"`
	StatusCodes    map[string]uint64 `json:"status_codes"`
	Methods        []metrics.KV      `json:"methods"`
	TopPaths       []metrics.KV      `json:"top_paths"`
	TopClients     []metrics.KV      `json:"top_clients"`
	TopErrorPaths  []metrics.KV      `json:"top_error_paths"`
	TopUserAgents  []metrics.KV      `json:"top_user_agents"`
	Latency        *Latency          `json:"latency,omitempty"`
	Timeline       []Point           `json:"timeline"`
}

// Latency holds duration statistics in milliseconds.
type Latency struct {
	Samples uint64  `json:"samples"`
	MinMs   float64 `json:"min_ms"`
	MeanMs  float64 `json:"mean_ms"`
	P50Ms   float64 `json:"p50_ms"`
	P90Ms   float64 `json:"p90_ms"`
	P99Ms   float64 `json:"p99_ms"`
	MaxMs   float64 `json:"max_ms"`
}

// Point is one bucket of the traffic time series.
type Point struct {
	Start    time.Time `json:"start"`
	Requests uint64    `json:"requests"`
}

func ms(d time.Duration) float64 { return float64(d) / float64(time.Millisecond) }

// Summarize converts an Aggregator into a Summary keeping top k of each list.
func Summarize(a *metrics.Aggregator, k int) Summary {
	s := Summary{
		Requests:      a.Requests,
		ParseErrors:   a.ParseErrors,
		UniqueClients: len(a.Clients),
		Bytes:         a.Bytes,
		ErrorRate:     a.ErrorRate(),
		StatusClasses: map[string]uint64{},
		StatusCodes:   map[string]uint64{},
		Methods:       a.Methods.TopK(len(a.Methods)),
		TopPaths:      a.Paths.TopK(k),
		TopClients:    a.Clients.TopK(k),
		TopErrorPaths: a.ErrorPaths.TopK(k),
		TopUserAgents: a.UserAgents.TopK(k),
		Timeline:      []Point{},
	}
	if a.Requests > 0 {
		first, last := a.First, a.Last
		s.First, s.Last = &first, &last
		if span := last.Sub(first).Seconds(); span > 0 {
			s.RequestsPerSec = float64(a.Requests) / span
		}
	}
	for i := 1; i <= 5; i++ {
		if a.StatusClass[i] > 0 {
			s.StatusClasses[fmt.Sprintf("%dxx", i)] = a.StatusClass[i]
		}
	}
	for code, n := range a.Status {
		s.StatusCodes[fmt.Sprint(code)] = n
	}
	if h := a.Latency; h.Count() > 0 {
		s.Latency = &Latency{
			Samples: h.Count(),
			MinMs:   ms(h.Min()),
			MeanMs:  ms(h.Mean()),
			P50Ms:   ms(h.Quantile(0.50)),
			P90Ms:   ms(h.Quantile(0.90)),
			P99Ms:   ms(h.Quantile(0.99)),
			MaxMs:   ms(h.Max()),
		}
	}
	for t, n := range a.PerBucket {
		s.Timeline = append(s.Timeline, Point{t, n})
	}
	sort.Slice(s.Timeline, func(i, j int) bool { return s.Timeline[i].Start.Before(s.Timeline[j].Start) })
	return s
}

// WriteJSON writes s as indented JSON.
func WriteJSON(w io.Writer, s Summary) error {
	enc := json.NewEncoder(w)
	enc.SetIndent("", "  ")
	return enc.Encode(s)
}

// HumanBytes formats a byte count using binary prefixes.
func HumanBytes(n uint64) string {
	const unit = 1024
	if n < unit {
		return fmt.Sprintf("%d B", n)
	}
	div, exp := uint64(unit), 0
	for m := n / unit; m >= unit; m /= unit {
		div *= unit
		exp++
	}
	return fmt.Sprintf("%.1f %ciB", float64(n)/float64(div), "KMGTPE"[exp])
}

// WriteText writes a compact terminal report with a sparkline-style
// histogram of traffic over time.
func WriteText(w io.Writer, s Summary) error {
	var b strings.Builder
	fmt.Fprintf(&b, "== Overview ==\n")
	fmt.Fprintf(&b, "  requests        %d\n", s.Requests)
	fmt.Fprintf(&b, "  parse errors    %d\n", s.ParseErrors)
	fmt.Fprintf(&b, "  unique clients  %d\n", s.UniqueClients)
	fmt.Fprintf(&b, "  bytes served    %s\n", HumanBytes(s.Bytes))
	if s.First != nil {
		fmt.Fprintf(&b, "  time range      %s → %s\n", s.First.Format(time.RFC3339), s.Last.Format(time.RFC3339))
		fmt.Fprintf(&b, "  avg rate        %.3f req/s (%.1f req/min)\n", s.RequestsPerSec, s.RequestsPerSec*60)
	}
	fmt.Fprintf(&b, "  5xx error rate  %.2f%%\n", s.ErrorRate*100)

	fmt.Fprintf(&b, "\n== Status ==\n")
	for _, cls := range []string{"1xx", "2xx", "3xx", "4xx", "5xx"} {
		if n, ok := s.StatusClasses[cls]; ok {
			fmt.Fprintf(&b, "  %s  %8d  %s\n", cls, n, bar(n, s.Requests, 30))
		}
	}

	if s.Latency != nil {
		l := s.Latency
		fmt.Fprintf(&b, "\n== Latency (ms, %d samples) ==\n", l.Samples)
		fmt.Fprintf(&b, "  min %.1f  mean %.1f  p50 %.1f  p90 %.1f  p99 %.1f  max %.1f\n",
			l.MinMs, l.MeanMs, l.P50Ms, l.P90Ms, l.P99Ms, l.MaxMs)
	}

	writeList(&b, "Methods", s.Methods)
	writeList(&b, "Top paths", s.TopPaths)
	writeList(&b, "Top clients", s.TopClients)
	writeList(&b, "Top 5xx paths", s.TopErrorPaths)
	writeList(&b, "Top user agents", s.TopUserAgents)

	if len(s.Timeline) > 1 {
		var max uint64
		for _, p := range s.Timeline {
			if p.Requests > max {
				max = p.Requests
			}
		}
		fmt.Fprintf(&b, "\n== Traffic ==\n")
		for _, p := range s.Timeline {
			fmt.Fprintf(&b, "  %s  %6d  %s\n", p.Start.Format("2006-01-02 15:04"), p.Requests, bar(p.Requests, max, 40))
		}
	}
	_, err := io.WriteString(w, b.String())
	return err
}

func writeList(b *strings.Builder, title string, kvs []metrics.KV) {
	if len(kvs) == 0 {
		return
	}
	fmt.Fprintf(b, "\n== %s ==\n", title)
	for _, kv := range kvs {
		key := kv.Key
		if len(key) > 60 {
			key = key[:57] + "..."
		}
		fmt.Fprintf(b, "  %8d  %s\n", kv.Count, key)
	}
}

// bar draws a proportional bar of at most width characters.
func bar(n, total uint64, width int) string {
	if total == 0 {
		return ""
	}
	return strings.Repeat("█", int(float64(n)/float64(total)*float64(width)+0.5))
}
