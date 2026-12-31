// Package metrics aggregates parsed log entries into summary statistics.
//
// An Aggregator is deliberately *not* safe for concurrent use: the
// pipeline gives each worker its own Aggregator and merges them at the
// end. Every field is a commutative monoid (counts add, min/max combine,
// histograms add), so the merge order never changes the result.
package metrics

import (
	"time"

	"github.com/abubakaromar18/cs-projects/projects/144-log-analyzer/parser"
)

// Aggregator accumulates metrics over a stream of entries.
type Aggregator struct {
	Requests    uint64
	ParseErrors uint64
	Bytes       uint64

	StatusClass [6]uint64 // index 1..5 for 1xx..5xx
	Status      map[int]uint64
	Methods     Counter
	Paths       Counter
	Clients     Counter
	ErrorPaths  Counter // paths that returned 5xx
	UserAgents  Counter

	// PerBucket counts requests per time bucket (start time, UTC).
	PerBucket  map[time.Time]uint64
	BucketSize time.Duration

	First, Last time.Time
	Latency     *Histogram
}

// New returns an empty Aggregator that buckets traffic by bucketSize
// (e.g. time.Hour). A zero bucketSize disables the time series.
func New(bucketSize time.Duration) *Aggregator {
	return &Aggregator{
		Status:     map[int]uint64{},
		Methods:    Counter{},
		Paths:      Counter{},
		Clients:    Counter{},
		ErrorPaths: Counter{},
		UserAgents: Counter{},
		PerBucket:  map[time.Time]uint64{},
		BucketSize: bucketSize,
		Latency:    NewHistogram(),
	}
}

// Add records one entry.
func (a *Aggregator) Add(e parser.Entry) {
	a.Requests++
	a.Bytes += uint64(e.Bytes)
	a.StatusClass[e.Status/100]++
	a.Status[e.Status]++
	a.Methods[e.Method]++
	a.Paths[normalizePath(e.Path)]++
	a.Clients[e.RemoteAddr]++
	if e.UserAgent != "" {
		a.UserAgents[e.UserAgent]++
	}
	if e.Status >= 500 {
		a.ErrorPaths[normalizePath(e.Path)]++
	}
	t := e.Time.UTC()
	if a.BucketSize > 0 {
		a.PerBucket[t.Truncate(a.BucketSize)]++
	}
	if a.First.IsZero() || t.Before(a.First) {
		a.First = t
	}
	if t.After(a.Last) {
		a.Last = t
	}
	if e.Duration >= 0 {
		a.Latency.Record(e.Duration)
	}
}

// AddError records a line that failed to parse.
func (a *Aggregator) AddError() { a.ParseErrors++ }

// Merge folds other into a. other must not be used afterwards.
func (a *Aggregator) Merge(other *Aggregator) {
	a.Requests += other.Requests
	a.ParseErrors += other.ParseErrors
	a.Bytes += other.Bytes
	for i := range a.StatusClass {
		a.StatusClass[i] += other.StatusClass[i]
	}
	for k, v := range other.Status {
		a.Status[k] += v
	}
	a.Methods.Merge(other.Methods)
	a.Paths.Merge(other.Paths)
	a.Clients.Merge(other.Clients)
	a.ErrorPaths.Merge(other.ErrorPaths)
	a.UserAgents.Merge(other.UserAgents)
	for k, v := range other.PerBucket {
		a.PerBucket[k] += v
	}
	if !other.First.IsZero() && (a.First.IsZero() || other.First.Before(a.First)) {
		a.First = other.First
	}
	if other.Last.After(a.Last) {
		a.Last = other.Last
	}
	a.Latency.Merge(other.Latency)
}

// ErrorRate is the fraction of requests that returned 5xx.
func (a *Aggregator) ErrorRate() float64 {
	if a.Requests == 0 {
		return 0
	}
	return float64(a.StatusClass[5]) / float64(a.Requests)
}

// normalizePath strips the query string so /search?q=a and /search?q=b
// count as the same endpoint.
func normalizePath(p string) string {
	for i := 0; i < len(p); i++ {
		if p[i] == '?' {
			return p[:i]
		}
	}
	return p
}
