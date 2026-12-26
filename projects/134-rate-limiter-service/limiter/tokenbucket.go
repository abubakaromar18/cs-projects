package limiter

import (
	"fmt"
	"math"
	"sync"
	"time"
)

// TokenBucket is the classic token-bucket algorithm.
//
// Each key owns a bucket holding up to Capacity tokens. Tokens are added
// continuously at Rate tokens per second; a request removes one token.
// Rather than running a timer per bucket, refill is computed lazily: on each
// call we add (elapsed * rate) tokens, capped at capacity. That makes the
// whole algorithm O(1) time and O(1) memory per key.
type TokenBucket struct {
	capacity float64
	rate     float64 // tokens per second
	clock    Clock

	mu      sync.Mutex
	buckets map[string]*bucket
}

type bucket struct {
	tokens float64
	last   time.Time // time of the last refill computation
}

// NewTokenBucket creates a limiter allowing bursts of up to capacity
// requests and a sustained rate of `rate` requests per second.
func NewTokenBucket(capacity int, rate float64, clock Clock) (*TokenBucket, error) {
	if capacity <= 0 {
		return nil, fmt.Errorf("token bucket: capacity must be > 0, got %d", capacity)
	}
	if rate <= 0 || math.IsNaN(rate) || math.IsInf(rate, 0) {
		return nil, fmt.Errorf("token bucket: rate must be a positive finite number, got %v", rate)
	}
	if clock == nil {
		clock = SystemClock{}
	}
	return &TokenBucket{
		capacity: float64(capacity),
		rate:     rate,
		clock:    clock,
		buckets:  make(map[string]*bucket),
	}, nil
}

// refill brings b up to date as of now.
func (tb *TokenBucket) refill(b *bucket, now time.Time) {
	elapsed := now.Sub(b.last).Seconds()
	if elapsed > 0 {
		b.tokens = math.Min(tb.capacity, b.tokens+elapsed*tb.rate)
		b.last = now
	}
}

// secondsToDuration converts a fractional number of seconds to a Duration,
// rounding up to the next nanosecond so callers never retry too early.
func secondsToDuration(s float64) time.Duration {
	if s <= 0 {
		return 0
	}
	return time.Duration(math.Ceil(s * float64(time.Second)))
}

// Allow consumes one token for key if available.
func (tb *TokenBucket) Allow(key string) Decision {
	now := tb.clock.Now()

	tb.mu.Lock()
	defer tb.mu.Unlock()

	b, ok := tb.buckets[key]
	if !ok {
		// New keys start with a full bucket.
		b = &bucket{tokens: tb.capacity, last: now}
		tb.buckets[key] = b
	} else {
		tb.refill(b, now)
	}

	d := Decision{Limit: int(tb.capacity)}
	// A tiny epsilon absorbs floating-point drift (e.g. 0.9999999 tokens
	// after exactly one refill interval).
	const eps = 1e-9
	if b.tokens+eps >= 1 {
		b.tokens = math.Max(0, b.tokens-1)
		d.Allowed = true
	} else {
		d.RetryAfter = secondsToDuration((1 - b.tokens) / tb.rate)
	}
	d.Remaining = int(math.Floor(b.tokens + eps))
	d.ResetAfter = secondsToDuration((tb.capacity - b.tokens) / tb.rate)
	return d
}

// Sweep removes buckets that have refilled completely: a full bucket is
// identical to a brand-new one, so dropping it changes no future decision.
func (tb *TokenBucket) Sweep() int {
	now := tb.clock.Now()
	tb.mu.Lock()
	defer tb.mu.Unlock()
	removed := 0
	for k, b := range tb.buckets {
		tb.refill(b, now)
		if b.tokens >= tb.capacity {
			delete(tb.buckets, k)
			removed++
		}
	}
	return removed
}

// Len reports the number of tracked keys.
func (tb *TokenBucket) Len() int {
	tb.mu.Lock()
	defer tb.mu.Unlock()
	return len(tb.buckets)
}
