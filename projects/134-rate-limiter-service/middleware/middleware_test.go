package middleware

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"

	"github.com/abubakaromar18/cs-projects/projects/134-rate-limiter-service/limiter"
)

var epoch = time.Date(2026, 1, 1, 12, 0, 0, 0, time.UTC)

func okHandler() http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusOK)
	})
}

func do(h http.Handler, remote string, hdr map[string]string, path string) *httptest.ResponseRecorder {
	req := httptest.NewRequest(http.MethodGet, path, nil)
	req.RemoteAddr = remote
	for k, v := range hdr {
		req.Header.Set(k, v)
	}
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, req)
	return rec
}

func TestMiddlewareHeadersAnd429(t *testing.T) {
	clk := limiter.NewFakeClock(epoch)
	l, _ := limiter.NewTokenBucket(2, 0.5, clk) // refill one token per 2s
	h := RateLimit(l, Options{})(okHandler())

	for i, wantRemaining := range []string{"1", "0"} {
		rec := do(h, "10.0.0.1:5555", nil, "/")
		if rec.Code != http.StatusOK {
			t.Fatalf("request %d: code %d", i, rec.Code)
		}
		if got := rec.Header().Get("X-RateLimit-Remaining"); got != wantRemaining {
			t.Errorf("request %d: Remaining %q, want %q", i, got, wantRemaining)
		}
		if got := rec.Header().Get("X-RateLimit-Limit"); got != "2" {
			t.Errorf("Limit header %q, want 2", got)
		}
	}

	rec := do(h, "10.0.0.1:6666", nil, "/") // same IP, different port
	if rec.Code != http.StatusTooManyRequests {
		t.Fatalf("third request: code %d, want 429", rec.Code)
	}
	if got := rec.Header().Get("Retry-After"); got != "2" {
		t.Errorf("Retry-After %q, want 2", got)
	}
	if got := rec.Header().Get("X-RateLimit-Reset"); got != "4" {
		t.Errorf("Reset %q, want 4", got)
	}
	var body map[string]string
	if err := json.Unmarshal(rec.Body.Bytes(), &body); err != nil || body["error"] == "" {
		t.Errorf("429 body not JSON error: %q (%v)", rec.Body.String(), err)
	}

	// Another client is unaffected.
	if rec := do(h, "10.0.0.2:1", nil, "/"); rec.Code != http.StatusOK {
		t.Errorf("other IP got %d", rec.Code)
	}

	clk.Advance(2 * time.Second)
	if rec := do(h, "10.0.0.1:1", nil, "/"); rec.Code != http.StatusOK {
		t.Errorf("after refill got %d", rec.Code)
	}
}

func TestRetryAfterNeverZero(t *testing.T) {
	clk := limiter.NewFakeClock(epoch)
	l, _ := limiter.NewTokenBucket(1, 1000, clk) // refills in 1ms
	h := RateLimit(l, Options{})(okHandler())
	do(h, "1.1.1.1:1", nil, "/")
	rec := do(h, "1.1.1.1:1", nil, "/")
	if rec.Code != http.StatusTooManyRequests || rec.Header().Get("Retry-After") != "1" {
		t.Fatalf("got %d Retry-After=%q, want 429 with 1", rec.Code, rec.Header().Get("Retry-After"))
	}
}

func TestByHeaderAndSkipPaths(t *testing.T) {
	clk := limiter.NewFakeClock(epoch)
	l, _ := limiter.NewSlidingWindowLog(1, time.Minute, clk)
	key := SkipPaths(ByHeader("X-API-Key"), "/healthz")
	h := RateLimit(l, Options{Key: key})(okHandler())

	// Same IP, different API keys: limited separately.
	if do(h, "9.9.9.9:1", map[string]string{"X-API-Key": "alice"}, "/").Code != 200 {
		t.Fatal("alice first request denied")
	}
	if do(h, "9.9.9.9:1", map[string]string{"X-API-Key": "bob"}, "/").Code != 200 {
		t.Fatal("bob first request denied")
	}
	if do(h, "9.9.9.9:1", map[string]string{"X-API-Key": "alice"}, "/").Code != 429 {
		t.Fatal("alice second request allowed")
	}
	// Health checks are never limited.
	for i := 0; i < 5; i++ {
		rec := do(h, "9.9.9.9:1", nil, "/healthz")
		if rec.Code != 200 || rec.Header().Get("X-RateLimit-Limit") != "" {
			t.Fatalf("healthz limited or annotated: %d", rec.Code)
		}
	}
	// No header: fall back to IP.
	if do(h, "9.9.9.9:1", nil, "/").Code != 200 {
		t.Fatal("anonymous first request denied")
	}
	if do(h, "9.9.9.9:1", nil, "/").Code != 429 {
		t.Fatal("anonymous second request allowed")
	}
}

func TestByForwardedFor(t *testing.T) {
	kf := ByForwardedFor("10.0.0.1")
	cases := []struct {
		remote, xff, want string
	}{
		{"10.0.0.1:80", "203.0.113.7", "ip:203.0.113.7"},
		// Left-most entry is client-supplied and spoofable; use right-most untrusted.
		{"10.0.0.1:80", "6.6.6.6, 203.0.113.7", "ip:203.0.113.7"},
		{"10.0.0.1:80", "203.0.113.7, 10.0.0.1", "ip:203.0.113.7"},
		// Untrusted peer: header ignored entirely.
		{"198.51.100.2:80", "1.2.3.4", "ip:198.51.100.2"},
		{"10.0.0.1:80", "", "ip:10.0.0.1"},
	}
	for _, c := range cases {
		req := httptest.NewRequest(http.MethodGet, "/", nil)
		req.RemoteAddr = c.remote
		if c.xff != "" {
			req.Header.Set("X-Forwarded-For", c.xff)
		}
		if got, _ := kf(req); got != c.want {
			t.Errorf("remote=%s xff=%q: got %q, want %q", c.remote, c.xff, got, c.want)
		}
	}
}

func TestObserveAndStats(t *testing.T) {
	clk := limiter.NewFakeClock(epoch)
	l, _ := limiter.NewSlidingWindowCounter(3, time.Minute, clk)
	stats := &Stats{}
	h := RateLimit(l, Options{Observe: stats.Observe})(okHandler())
	for i := 0; i < 5; i++ {
		do(h, "1.2.3.4:1", nil, "/")
	}
	a, r := stats.Snapshot()
	if a != 3 || r != 2 {
		t.Fatalf("stats = %d allowed, %d rejected; want 3, 2", a, r)
	}
	rec := httptest.NewRecorder()
	stats.ServeHTTP(rec, httptest.NewRequest(http.MethodGet, "/stats", nil))
	var got map[string]int64
	if err := json.Unmarshal(rec.Body.Bytes(), &got); err != nil || got["rejected"] != 2 {
		t.Fatalf("stats JSON = %q (%v)", rec.Body.String(), err)
	}
}

func TestCustomOnLimited(t *testing.T) {
	clk := limiter.NewFakeClock(epoch)
	l, _ := limiter.NewTokenBucket(1, 1, clk)
	h := RateLimit(l, Options{OnLimited: func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusServiceUnavailable)
		_, _ = w.Write([]byte("slow down"))
	}})(okHandler())
	do(h, "1.1.1.1:1", nil, "/")
	rec := do(h, "1.1.1.1:1", nil, "/")
	if rec.Code != http.StatusServiceUnavailable || rec.Body.String() != "slow down" {
		t.Fatalf("custom handler not used: %d %q", rec.Code, rec.Body.String())
	}
	if rec.Header().Get("Retry-After") == "" {
		t.Fatal("Retry-After should still be set before custom handler")
	}
}
