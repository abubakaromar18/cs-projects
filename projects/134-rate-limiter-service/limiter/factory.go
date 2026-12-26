package limiter

import (
	"fmt"
	"time"
)

// Algorithm names accepted by New.
const (
	AlgoTokenBucket    = "token-bucket"
	AlgoSlidingLog     = "sliding-log"
	AlgoSlidingCounter = "sliding-counter"
)

// Algorithms lists the supported algorithm names.
var Algorithms = []string{AlgoTokenBucket, AlgoSlidingLog, AlgoSlidingCounter}

// New builds a limiter that allows roughly `limit` requests per `window`
// using the named algorithm. For the token bucket, limit is the burst
// capacity and the refill rate is limit/window, so the long-run rate matches
// the window-based algorithms.
func New(algo string, limit int, window time.Duration, clock Clock) (Limiter, error) {
	switch algo {
	case AlgoTokenBucket:
		if window <= 0 {
			return nil, fmt.Errorf("token bucket: window must be > 0, got %v", window)
		}
		return NewTokenBucket(limit, float64(limit)/window.Seconds(), clock)
	case AlgoSlidingLog:
		return NewSlidingWindowLog(limit, window, clock)
	case AlgoSlidingCounter:
		return NewSlidingWindowCounter(limit, window, clock)
	default:
		return nil, fmt.Errorf("unknown algorithm %q (want one of %v)", algo, Algorithms)
	}
}
