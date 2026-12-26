// Package limiter implements per-key rate-limiting algorithms:
//
//   - TokenBucket: a bucket of capacity N refilled at a constant rate.
//     Allows short bursts up to N while enforcing a long-run average rate.
//   - SlidingWindowLog: remembers the timestamp of every accepted request
//     in the last window. Exact, but O(limit) memory per key.
//   - SlidingWindowCounter: keeps one counter for the current fixed window
//     and one for the previous, and weights the previous by how much of it
//     still overlaps the sliding window. O(1) memory, approximate.
//
// All limiters are safe for concurrent use and take an injectable Clock so
// that tests are deterministic.
package limiter

import (
	"sync"
	"time"
)

// Decision is the result of asking a limiter whether a request may proceed.
// The fields map directly onto the conventional X-RateLimit-* HTTP headers.
type Decision struct {
	Allowed    bool          // whether the request may proceed
	Limit      int           // maximum requests (or bucket capacity)
	Remaining  int           // requests still available right now
	RetryAfter time.Duration // when denied: how long until one more request would be allowed
	ResetAfter time.Duration // how long until the key is back at full capacity
}

// Limiter decides, per key, whether a request is allowed. Calling Allow
// consumes capacity when it returns Allowed == true.
type Limiter interface {
	Allow(key string) Decision
	// Sweep drops state for keys that have been idle long enough that
	// forgetting them is indistinguishable from remembering them.
	// It returns the number of keys removed.
	Sweep() int
	// Len reports how many keys currently hold state.
	Len() int
}

// Clock abstracts time.Now so tests can control time.
type Clock interface {
	Now() time.Time
}

// SystemClock is the real wall clock (monotonic reading included).
type SystemClock struct{}

// Now returns time.Now().
func (SystemClock) Now() time.Time { return time.Now() }

// FakeClock is a manually-advanced clock for tests and simulations.
type FakeClock struct {
	mu  sync.Mutex
	now time.Time
}

// NewFakeClock returns a FakeClock starting at t.
func NewFakeClock(t time.Time) *FakeClock { return &FakeClock{now: t} }

// Now returns the clock's current time.
func (c *FakeClock) Now() time.Time {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.now
}

// Advance moves the clock forward by d.
func (c *FakeClock) Advance(d time.Duration) {
	c.mu.Lock()
	c.now = c.now.Add(d)
	c.mu.Unlock()
}

// StartJanitor calls l.Sweep every interval in a background goroutine until
// the returned stop function is called. This bounds memory when many
// distinct keys (e.g. client IPs) appear once and never return.
func StartJanitor(l Limiter, interval time.Duration) (stop func()) {
	done := make(chan struct{})
	ticker := time.NewTicker(interval)
	go func() {
		defer ticker.Stop()
		for {
			select {
			case <-ticker.C:
				l.Sweep()
			case <-done:
				return
			}
		}
	}()
	var once sync.Once
	return func() { once.Do(func() { close(done) }) }
}

// ceilDur clamps negative durations (which can appear from clock arithmetic
// at exact boundaries) to zero.
func ceilDur(d time.Duration) time.Duration {
	if d < 0 {
		return 0
	}
	return d
}
