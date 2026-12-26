package limiter

import (
	"fmt"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

// epoch is aligned to a whole minute so fixed windows start at known times.
var epoch = time.Date(2026, 1, 1, 12, 0, 0, 0, time.UTC)

func mustAllow(t *testing.T, l Limiter, key string, n int) {
	t.Helper()
	for i := 0; i < n; i++ {
		if d := l.Allow(key); !d.Allowed {
			t.Fatalf("request %d for %q unexpectedly denied: %+v", i+1, key, d)
		}
	}
}

func mustDeny(t *testing.T, l Limiter, key string) Decision {
	t.Helper()
	d := l.Allow(key)
	if d.Allowed {
		t.Fatalf("request for %q unexpectedly allowed: %+v", key, d)
	}
	return d
}

// ---------------------------------------------------------------------------
// Token bucket
// ---------------------------------------------------------------------------

func TestTokenBucketBurstThenRefill(t *testing.T) {
	clk := NewFakeClock(epoch)
	tb, err := NewTokenBucket(5, 1, clk) // 5 burst, 1 token/s
	if err != nil {
		t.Fatal(err)
	}
	mustAllow(t, tb, "a", 5)
	d := mustDeny(t, tb, "a")
	if d.RetryAfter != time.Second {
		t.Errorf("RetryAfter = %v, want 1s", d.RetryAfter)
	}
	if d.Remaining != 0 || d.Limit != 5 {
		t.Errorf("Remaining/Limit = %d/%d, want 0/5", d.Remaining, d.Limit)
	}

	clk.Advance(500 * time.Millisecond)
	d = mustDeny(t, tb, "a")
	if d.RetryAfter != 500*time.Millisecond {
		t.Errorf("RetryAfter after 0.5s = %v, want 500ms", d.RetryAfter)
	}

	clk.Advance(500 * time.Millisecond)
	mustAllow(t, tb, "a", 1)
	mustDeny(t, tb, "a")

	// After a long idle period the bucket is full again, but never over capacity.
	clk.Advance(time.Hour)
	mustAllow(t, tb, "a", 5)
	mustDeny(t, tb, "a")
}

func TestTokenBucketKeysAreIndependent(t *testing.T) {
	clk := NewFakeClock(epoch)
	tb, _ := NewTokenBucket(2, 1, clk)
	mustAllow(t, tb, "a", 2)
	mustDeny(t, tb, "a")
	mustAllow(t, tb, "b", 2)
}

func TestTokenBucketFractionalRate(t *testing.T) {
	clk := NewFakeClock(epoch)
	tb, _ := NewTokenBucket(1, 0.1, clk) // one token every 10s
	mustAllow(t, tb, "k", 1)
	d := mustDeny(t, tb, "k")
	if d.RetryAfter != 10*time.Second {
		t.Fatalf("RetryAfter = %v, want 10s", d.RetryAfter)
	}
	// Ten 1s steps must add up to exactly one token despite float drift.
	for i := 0; i < 10; i++ {
		clk.Advance(time.Second)
	}
	mustAllow(t, tb, "k", 1)
}

func TestTokenBucketSweep(t *testing.T) {
	clk := NewFakeClock(epoch)
	tb, _ := NewTokenBucket(3, 1, clk)
	tb.Allow("a")
	tb.Allow("b")
	mustAllow(t, tb, "b", 2)
	clk.Advance(1500 * time.Millisecond)
	// a has refilled (2+1.5 capped at 3) — b has 1.5 tokens.
	if n := tb.Sweep(); n != 1 {
		t.Fatalf("Sweep removed %d, want 1", n)
	}
	if tb.Len() != 1 {
		t.Fatalf("Len = %d, want 1", tb.Len())
	}
	clk.Advance(2 * time.Second)
	tb.Sweep()
	if tb.Len() != 0 {
		t.Fatalf("Len after full refill = %d, want 0", tb.Len())
	}
}

// ---------------------------------------------------------------------------
// Sliding window log
// ---------------------------------------------------------------------------

func TestSlidingLogExactWindow(t *testing.T) {
	clk := NewFakeClock(epoch)
	sl, _ := NewSlidingWindowLog(3, 10*time.Second, clk)

	sl.Allow("k") // t=0
	clk.Advance(4 * time.Second)
	sl.Allow("k") // t=4
	clk.Advance(4 * time.Second)
	sl.Allow("k") // t=8
	d := mustDeny(t, sl, "k")
	// oldest (t=0) leaves the window at t=10: 2s from t=8
	if d.RetryAfter != 2*time.Second {
		t.Errorf("RetryAfter = %v, want 2s", d.RetryAfter)
	}
	if d.ResetAfter != 10*time.Second {
		t.Errorf("ResetAfter = %v, want 10s", d.ResetAfter)
	}

	clk.Advance(2 * time.Second) // t=10: t=0 entry expires exactly now
	mustAllow(t, sl, "k", 1)
	mustDeny(t, sl, "k")
	clk.Advance(4 * time.Second) // t=14: t=4 expires
	d = sl.Allow("k")
	if !d.Allowed || d.Remaining != 0 {
		t.Errorf("at t=14 got %+v, want allowed with 0 remaining", d)
	}
}

func TestSlidingLogNoBoundaryBurst(t *testing.T) {
	// A fixed window would allow 2*limit across a boundary; the log must not.
	clk := NewFakeClock(epoch.Add(9 * time.Second))
	sl, _ := NewSlidingWindowLog(5, 10*time.Second, clk)
	mustAllow(t, sl, "k", 5)     // t=9
	clk.Advance(2 * time.Second) // t=11 — a new fixed window would reset here
	mustDeny(t, sl, "k")
}

func TestSlidingLogRingWraps(t *testing.T) {
	clk := NewFakeClock(epoch)
	sl, _ := NewSlidingWindowLog(3, time.Second, clk)
	// Many cycles exercise head/count wrap-around in the ring buffer.
	for cycle := 0; cycle < 50; cycle++ {
		mustAllow(t, sl, "k", 3)
		mustDeny(t, sl, "k")
		clk.Advance(time.Second)
	}
}

func TestSlidingLogSweep(t *testing.T) {
	clk := NewFakeClock(epoch)
	sl, _ := NewSlidingWindowLog(3, 10*time.Second, clk)
	sl.Allow("old")
	clk.Advance(6 * time.Second)
	sl.Allow("new")
	clk.Advance(5 * time.Second)
	if n := sl.Sweep(); n != 1 || sl.Len() != 1 {
		t.Fatalf("Sweep removed %d, Len %d; want 1, 1", n, sl.Len())
	}
}

// ---------------------------------------------------------------------------
// Sliding window counter
// ---------------------------------------------------------------------------

func TestSlidingCounterWeighting(t *testing.T) {
	clk := NewFakeClock(epoch) // window-aligned
	sc, _ := NewSlidingWindowCounter(10, 10*time.Second, clk)

	mustAllow(t, sc, "k", 10) // fill window [0,10)
	mustDeny(t, sc, "k")

	// At t=12 we're 20% into the next window: estimate = 10*0.8 + 0 = 8,
	// so exactly 2 more fit.
	clk.Advance(12 * time.Second)
	mustAllow(t, sc, "k", 2)
	d := mustDeny(t, sc, "k")
	// Need 10*(1-f) + 2 + 1 <= 10  =>  f >= 0.3  =>  t=13: 1s from now.
	if d.RetryAfter != time.Second {
		t.Errorf("RetryAfter = %v, want 1s", d.RetryAfter)
	}
	clk.Advance(time.Second)
	mustAllow(t, sc, "k", 1)
}

func TestSlidingCounterSkipsStaleWindows(t *testing.T) {
	clk := NewFakeClock(epoch)
	sc, _ := NewSlidingWindowCounter(4, time.Second, clk)
	mustAllow(t, sc, "k", 4)
	clk.Advance(5 * time.Second) // several windows later: nothing carries over
	mustAllow(t, sc, "k", 4)
	mustDeny(t, sc, "k")
}

func TestSlidingCounterRetryAfterIntoNextWindow(t *testing.T) {
	clk := NewFakeClock(epoch.Add(5 * time.Second)) // halfway through [0,10)
	sc, _ := NewSlidingWindowCounter(4, 10*time.Second, clk)
	mustAllow(t, sc, "k", 4)
	d := mustDeny(t, sc, "k")
	// Next window starts in 5s; then 4*(1-g)+1 <= 4 => g >= 0.25 => +2.5s.
	if d.RetryAfter != 7500*time.Millisecond {
		t.Fatalf("RetryAfter = %v, want 7.5s", d.RetryAfter)
	}
	clk.Advance(d.RetryAfter)
	mustAllow(t, sc, "k", 1)
}

func TestSlidingCounterSweep(t *testing.T) {
	clk := NewFakeClock(epoch)
	sc, _ := NewSlidingWindowCounter(4, time.Second, clk)
	sc.Allow("k")
	clk.Advance(time.Second)
	if sc.Sweep() != 0 {
		t.Fatal("key still has weight from previous window; should not be swept")
	}
	clk.Advance(time.Second)
	if sc.Sweep() != 1 || sc.Len() != 0 {
		t.Fatal("key should be swept after two idle windows")
	}
}

// ---------------------------------------------------------------------------
// Shared behaviour
// ---------------------------------------------------------------------------

func TestRetryAfterIsHonest(t *testing.T) {
	// For every algorithm: waiting exactly RetryAfter must be enough, and
	// the request before that must still be denied.
	for _, algo := range Algorithms {
		t.Run(algo, func(t *testing.T) {
			clk := NewFakeClock(epoch.Add(3700 * time.Millisecond))
			l, err := New(algo, 5, 10*time.Second, clk)
			if err != nil {
				t.Fatal(err)
			}
			for i := 0; i < 20; i++ {
				d := l.Allow("k")
				if d.Allowed {
					clk.Advance(700 * time.Millisecond)
					continue
				}
				if d.RetryAfter <= 0 {
					t.Fatalf("denied with non-positive RetryAfter %v", d.RetryAfter)
				}
				if d.RetryAfter > time.Millisecond {
					clk.Advance(d.RetryAfter - time.Millisecond)
					if l.Allow("k").Allowed {
						t.Fatalf("allowed before RetryAfter (%v) elapsed", d.RetryAfter)
					}
					clk.Advance(time.Millisecond)
				} else {
					clk.Advance(d.RetryAfter)
				}
				if !l.Allow("k").Allowed {
					t.Fatalf("still denied after waiting RetryAfter %v", d.RetryAfter)
				}
			}
		})
	}
}

func TestLongRunRateMatchesLimit(t *testing.T) {
	// Hammer each limiter every 10ms for 100s of fake time. Accepted
	// requests should be close to limit*windows (+ initial burst).
	for _, algo := range Algorithms {
		t.Run(algo, func(t *testing.T) {
			clk := NewFakeClock(epoch)
			l, _ := New(algo, 10, time.Second, clk)
			accepted := 0
			for i := 0; i < 10000; i++ {
				if l.Allow("k").Allowed {
					accepted++
				}
				clk.Advance(10 * time.Millisecond)
			}
			// 100 windows * 10 = 1000; token bucket may add one burst of 10.
			// The sliding counter is an approximation that errs on the side
			// of caution: under constant saturation the previous window's
			// weight never decays to exactly zero between samples, so it
			// settles about one request per window below the limit.
			lo := 990
			if algo == AlgoSlidingCounter {
				lo = 880
			}
			if accepted < lo || accepted > 1011 {
				t.Fatalf("accepted %d, want about 1000", accepted)
			}
		})
	}
}

func TestConcurrentAllowNeverExceedsLimit(t *testing.T) {
	for _, algo := range Algorithms {
		t.Run(algo, func(t *testing.T) {
			clk := NewFakeClock(epoch) // frozen time: no refill during the test
			l, _ := New(algo, 100, time.Minute, clk)
			var ok atomic.Int64
			var wg sync.WaitGroup
			for g := 0; g < 32; g++ {
				wg.Add(1)
				go func() {
					defer wg.Done()
					for i := 0; i < 50; i++ {
						if l.Allow("shared").Allowed {
							ok.Add(1)
						}
					}
				}()
			}
			wg.Wait()
			if ok.Load() != 100 {
				t.Fatalf("allowed %d concurrent requests, want exactly 100", ok.Load())
			}
		})
	}
}

func TestConstructorValidation(t *testing.T) {
	bad := []struct {
		algo   string
		limit  int
		window time.Duration
	}{
		{AlgoTokenBucket, 0, time.Second},
		{AlgoTokenBucket, 1, 0},
		{AlgoSlidingLog, -1, time.Second},
		{AlgoSlidingLog, 1, -time.Second},
		{AlgoSlidingCounter, 0, time.Second},
		{AlgoSlidingCounter, 1, 0},
		{"leaky", 1, time.Second},
	}
	for _, c := range bad {
		if _, err := New(c.algo, c.limit, c.window, nil); err == nil {
			t.Errorf("New(%q, %d, %v) succeeded, want error", c.algo, c.limit, c.window)
		}
	}
}

func TestJanitorSweeps(t *testing.T) {
	clk := NewFakeClock(epoch)
	sl, _ := NewSlidingWindowLog(1, time.Second, clk)
	sl.Allow("k")
	clk.Advance(2 * time.Second)
	stop := StartJanitor(sl, 5*time.Millisecond)
	defer stop()
	deadline := time.Now().Add(2 * time.Second)
	for sl.Len() != 0 {
		if time.Now().After(deadline) {
			t.Fatal("janitor never swept the idle key")
		}
		time.Sleep(5 * time.Millisecond)
	}
	stop()
	stop() // idempotent
}

// ---------------------------------------------------------------------------
// Benchmarks
// ---------------------------------------------------------------------------

func BenchmarkAllow(b *testing.B) {
	for _, algo := range Algorithms {
		b.Run(algo, func(b *testing.B) {
			l, _ := New(algo, 1000, time.Second, nil)
			keys := make([]string, 1024)
			for i := range keys {
				keys[i] = fmt.Sprintf("client-%d", i)
			}
			b.ResetTimer()
			b.RunParallel(func(pb *testing.PB) {
				i := 0
				for pb.Next() {
					l.Allow(keys[i&1023])
					i++
				}
			})
		})
	}
}

func TestSlidingCounterHugeLimitNoOverflow(t *testing.T) {
	// limit*window(ns) = 1e9 * 3.6e12 overflows int64; 128-bit math must cope.
	clk := NewFakeClock(epoch.Add(30 * time.Minute))
	sc, _ := NewSlidingWindowCounter(1_000_000_000, time.Hour, clk)
	d := sc.Allow("k")
	if !d.Allowed || d.Remaining != 999_999_999 {
		t.Fatalf("got %+v", d)
	}
}
