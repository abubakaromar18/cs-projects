package middleware

import (
	"encoding/json"
	"net/http"
	"sync/atomic"

	"github.com/abubakaromar18/cs-projects/projects/134-rate-limiter-service/limiter"
)

// Stats counts allowed and rejected requests. Its Observe method plugs into
// Options.Observe, and it serves itself as JSON.
type Stats struct {
	allowed  atomic.Int64
	rejected atomic.Int64
}

// Observe records one decision.
func (s *Stats) Observe(_ string, d limiter.Decision) {
	if d.Allowed {
		s.allowed.Add(1)
	} else {
		s.rejected.Add(1)
	}
}

// Snapshot returns the current counts.
func (s *Stats) Snapshot() (allowed, rejected int64) {
	return s.allowed.Load(), s.rejected.Load()
}

// ServeHTTP writes the counts as JSON.
func (s *Stats) ServeHTTP(w http.ResponseWriter, _ *http.Request) {
	a, r := s.Snapshot()
	w.Header().Set("Content-Type", "application/json")
	_ = json.NewEncoder(w).Encode(map[string]int64{"allowed": a, "rejected": r})
}
