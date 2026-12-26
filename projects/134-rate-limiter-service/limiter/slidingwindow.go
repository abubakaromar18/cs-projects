package limiter

import (
	"fmt"
	"math"
	"math/bits"
	"sync"
	"time"
)

// ---------------------------------------------------------------------------
// Sliding window log
// ---------------------------------------------------------------------------

// SlidingWindowLog keeps, per key, the timestamps of accepted requests in
// the trailing window. A request is allowed if fewer than Limit timestamps
// fall inside (now-window, now]. It is exact — there is no boundary burst —
// at the cost of storing up to Limit timestamps per key.
//
// Timestamps are kept in a fixed-size ring buffer, oldest first, so expiring
// old entries and appending new ones are both amortised O(1).
type SlidingWindowLog struct {
	limit  int
	window time.Duration
	clock  Clock

	mu   sync.Mutex
	logs map[string]*ring
}

// ring is a fixed-capacity FIFO of timestamps.
type ring struct {
	buf   []time.Time
	head  int // index of the oldest element
	count int
}

func newRing(n int) *ring { return &ring{buf: make([]time.Time, n)} }

func (r *ring) oldest() time.Time { return r.buf[r.head] }

func (r *ring) newest() time.Time { return r.buf[(r.head+r.count-1)%len(r.buf)] }

func (r *ring) push(t time.Time) {
	r.buf[(r.head+r.count)%len(r.buf)] = t
	r.count++
}

func (r *ring) pop() {
	r.head = (r.head + 1) % len(r.buf)
	r.count--
}

// NewSlidingWindowLog creates an exact sliding-window limiter.
func NewSlidingWindowLog(limit int, window time.Duration, clock Clock) (*SlidingWindowLog, error) {
	if limit <= 0 {
		return nil, fmt.Errorf("sliding log: limit must be > 0, got %d", limit)
	}
	if window <= 0 {
		return nil, fmt.Errorf("sliding log: window must be > 0, got %v", window)
	}
	if clock == nil {
		clock = SystemClock{}
	}
	return &SlidingWindowLog{limit: limit, window: window, clock: clock, logs: make(map[string]*ring)}, nil
}

// expire drops timestamps that are at least one window old.
func (s *SlidingWindowLog) expire(r *ring, now time.Time) {
	cutoff := now.Add(-s.window)
	for r.count > 0 && !r.oldest().After(cutoff) {
		r.pop()
	}
}

// Allow records a request for key if the window has room.
func (s *SlidingWindowLog) Allow(key string) Decision {
	now := s.clock.Now()

	s.mu.Lock()
	defer s.mu.Unlock()

	r, ok := s.logs[key]
	if !ok {
		r = newRing(s.limit)
		s.logs[key] = r
	}
	s.expire(r, now)

	d := Decision{Limit: s.limit}
	if r.count < s.limit {
		r.push(now)
		d.Allowed = true
	} else {
		// The next slot frees up when the oldest entry leaves the window.
		d.RetryAfter = ceilDur(r.oldest().Add(s.window).Sub(now))
	}
	d.Remaining = s.limit - r.count
	if r.count > 0 {
		d.ResetAfter = ceilDur(r.newest().Add(s.window).Sub(now))
	}
	return d
}

// Sweep removes keys whose logs have fully expired.
func (s *SlidingWindowLog) Sweep() int {
	now := s.clock.Now()
	s.mu.Lock()
	defer s.mu.Unlock()
	removed := 0
	for k, r := range s.logs {
		s.expire(r, now)
		if r.count == 0 {
			delete(s.logs, k)
			removed++
		}
	}
	return removed
}

// Len reports the number of tracked keys.
func (s *SlidingWindowLog) Len() int {
	s.mu.Lock()
	defer s.mu.Unlock()
	return len(s.logs)
}

// ---------------------------------------------------------------------------
// Sliding window counter
// ---------------------------------------------------------------------------

// SlidingWindowCounter approximates a sliding window using two fixed-window
// counters. Time is split into windows aligned to multiples of the window
// length. If we are a fraction f of the way through the current window, the
// estimated count in the trailing window is
//
//	estimate = prev * (1 - f) + curr
//
// which assumes the previous window's requests were spread evenly. It uses
// O(1) memory per key and avoids the 2x burst a plain fixed window permits
// at window boundaries (Cloudflare reported ~0.003% error in practice).
type SlidingWindowCounter struct {
	limit  int
	window time.Duration
	clock  Clock

	mu       sync.Mutex
	counters map[string]*windowCounter
}

type windowCounter struct {
	start int64 // start of the current window, in ns since the Unix epoch
	curr  int
	prev  int
}

// NewSlidingWindowCounter creates an approximate sliding-window limiter.
func NewSlidingWindowCounter(limit int, window time.Duration, clock Clock) (*SlidingWindowCounter, error) {
	if limit <= 0 {
		return nil, fmt.Errorf("sliding counter: limit must be > 0, got %d", limit)
	}
	if window <= 0 {
		return nil, fmt.Errorf("sliding counter: window must be > 0, got %v", window)
	}
	if clock == nil {
		clock = SystemClock{}
	}
	return &SlidingWindowCounter{limit: limit, window: window, clock: clock, counters: make(map[string]*windowCounter)}, nil
}

// roll advances c so that c.start is the window containing now.
func (s *SlidingWindowCounter) roll(c *windowCounter, nowNs int64) {
	w := int64(s.window)
	start := nowNs - mod(nowNs, w)
	switch {
	case start == c.start:
		// still in the same window
	case start == c.start+w:
		// moved exactly one window ahead: current becomes previous
		c.prev, c.curr, c.start = c.curr, 0, start
	default:
		// skipped one or more whole windows: everything is stale
		c.prev, c.curr, c.start = 0, 0, start
	}
}

// mod is a non-negative modulo (times before 1970 still align correctly).
func mod(a, b int64) int64 {
	m := a % b
	if m < 0 {
		m += b
	}
	return m
}

// The admission test "prev*(1-f) + curr + 1 <= limit" is evaluated exactly,
// in integers, by multiplying through by the window length w (in ns) and
// writing f = e/w where e is the elapsed ns in the current window:
//
//	prev*(w-e) + (curr+1)*w <= limit*w
//
// Products can exceed 64 bits (e.g. a 1e9 limit over an hour-long window),
// so they are computed as 128-bit values with math/bits.

// u128 is an unsigned 128-bit integer.
type u128 struct{ hi, lo uint64 }

func mul(a, b uint64) u128 {
	hi, lo := bits.Mul64(a, b)
	return u128{hi, lo}
}

func (x u128) add(y u128) u128 {
	lo, carry := bits.Add64(x.lo, y.lo, 0)
	hi, _ := bits.Add64(x.hi, y.hi, carry)
	return u128{hi, lo}
}

func (x u128) lessEq(y u128) bool {
	return x.hi < y.hi || (x.hi == y.hi && x.lo <= y.lo)
}

// mulDivFloor returns floor(a*b/c) when the result fits in 64 bits.
func mulDivFloor(a, b, c uint64) uint64 {
	hi, lo := bits.Mul64(a, b)
	if hi >= c { // quotient would overflow; saturate
		return math.MaxUint64
	}
	q, _ := bits.Div64(hi, lo, c)
	return q
}

// admits reports whether one more request fits at elapsed offset e.
func (s *SlidingWindowCounter) admits(c *windowCounter, e int64) bool {
	w := uint64(s.window)
	lhs := mul(uint64(c.prev), w-uint64(e)).add(mul(uint64(c.curr)+1, w))
	return lhs.lessEq(mul(uint64(s.limit), w))
}

// Allow counts a request for key if the weighted estimate is under limit.
func (s *SlidingWindowCounter) Allow(key string) Decision {
	nowNs := s.clock.Now().UnixNano()

	s.mu.Lock()
	defer s.mu.Unlock()

	c, ok := s.counters[key]
	if !ok {
		c = &windowCounter{start: nowNs - mod(nowNs, int64(s.window))}
		s.counters[key] = c
	}
	s.roll(c, nowNs)
	e := nowNs - c.start

	d := Decision{Limit: s.limit}
	if s.admits(c, e) {
		c.curr++
		d.Allowed = true
	} else {
		d.RetryAfter = s.retryAfter(c, e)
	}
	// Remaining is informational, so float precision is fine here.
	frac := float64(e) / float64(s.window)
	est := float64(c.prev)*(1-frac) + float64(c.curr)
	d.Remaining = int(math.Max(0, math.Floor(float64(s.limit)-est+1e-9)))
	// After the next boundary curr becomes prev and decays linearly to zero
	// over one more window, so two windows from the current start the key
	// is fully reset (one window if nothing was counted in this one).
	resetAt := c.start + 2*int64(s.window)
	if c.curr == 0 {
		resetAt = c.start + int64(s.window)
	}
	d.ResetAfter = ceilDur(time.Duration(resetAt - nowNs))
	return d
}

// retryAfter returns the exact wait until admits() would become true,
// assuming no further traffic. e is the elapsed ns in the current window.
func (s *SlidingWindowCounter) retryAfter(c *windowCounter, e int64) time.Duration {
	w := uint64(s.window)
	L := uint64(s.limit)
	curr, prev := uint64(c.curr), uint64(c.prev)

	// Case 1: later in this window, as prev's weight decays. We need
	//   prev*(w-e') <= (L-1-curr)*w  <=>  e' >= w - floor((L-1-curr)*w/prev)
	if prev > 0 && curr+1 <= L {
		x := mulDivFloor(L-1-curr, w, prev)
		if x >= 1 && x <= w {
			eNeed := int64(w - x)
			if eNeed < e {
				eNeed = e
			}
			return time.Duration(eNeed - e)
		}
	}
	// Case 2: in the next window, where curr becomes prev and curr' = 0:
	//   curr*(w-g) + w <= L*w  <=>  g >= w - floor((L-1)*w/curr)
	var g uint64
	if curr > 0 {
		x := mulDivFloor(L-1, w, curr)
		if x < w {
			g = w - x
		}
	}
	return time.Duration((w - uint64(e)) + g)
}

// Sweep removes keys with no requests in the current or previous window.
func (s *SlidingWindowCounter) Sweep() int {
	nowNs := s.clock.Now().UnixNano()
	s.mu.Lock()
	defer s.mu.Unlock()
	removed := 0
	for k, c := range s.counters {
		s.roll(c, nowNs)
		if c.curr == 0 && c.prev == 0 {
			delete(s.counters, k)
			removed++
		}
	}
	return removed
}

// Len reports the number of tracked keys.
func (s *SlidingWindowCounter) Len() int {
	s.mu.Lock()
	defer s.mu.Unlock()
	return len(s.counters)
}
