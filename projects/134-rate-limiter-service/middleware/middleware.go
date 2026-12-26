// Package middleware wraps a limiter.Limiter as net/http middleware.
//
// For every request it derives a key (client IP, API key header, ...), asks
// the limiter for a decision, and either forwards to the next handler or
// replies 429 Too Many Requests. In both cases it sets the de-facto standard
// headers so well-behaved clients can pace themselves:
//
//	X-RateLimit-Limit      the configured limit
//	X-RateLimit-Remaining  requests left right now
//	X-RateLimit-Reset      seconds until fully reset
//	Retry-After            (429 only) seconds to wait before retrying
package middleware

import (
	"encoding/json"
	"math"
	"net"
	"net/http"
	"strconv"
	"strings"
	"time"

	"github.com/abubakaromar18/cs-projects/projects/134-rate-limiter-service/limiter"
)

// KeyFunc extracts the rate-limit key from a request. Returning ok == false
// means "do not rate-limit this request" (for example, a health check).
type KeyFunc func(r *http.Request) (key string, ok bool)

// Options configures the middleware.
type Options struct {
	// Key extracts the per-client key. Defaults to ByRemoteIP.
	Key KeyFunc
	// OnLimited, if set, replaces the default JSON 429 response.
	OnLimited http.HandlerFunc
	// Observe, if set, is called with every decision (useful for metrics).
	Observe func(key string, d limiter.Decision)
}

// RateLimit returns middleware enforcing l on every request.
func RateLimit(l limiter.Limiter, opts Options) func(http.Handler) http.Handler {
	keyFn := opts.Key
	if keyFn == nil {
		keyFn = ByRemoteIP
	}
	onLimited := opts.OnLimited
	if onLimited == nil {
		onLimited = defaultLimited
	}
	return func(next http.Handler) http.Handler {
		return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			key, ok := keyFn(r)
			if !ok {
				next.ServeHTTP(w, r)
				return
			}
			d := l.Allow(key)
			if opts.Observe != nil {
				opts.Observe(key, d)
			}
			h := w.Header()
			h.Set("X-RateLimit-Limit", strconv.Itoa(d.Limit))
			h.Set("X-RateLimit-Remaining", strconv.Itoa(d.Remaining))
			h.Set("X-RateLimit-Reset", strconv.FormatInt(ceilSeconds(d.ResetAfter), 10))
			if !d.Allowed {
				// Retry-After must be a whole number of seconds; round up so
				// the client never retries too early, and never send 0.
				secs := ceilSeconds(d.RetryAfter)
				if secs < 1 {
					secs = 1
				}
				h.Set("Retry-After", strconv.FormatInt(secs, 10))
				onLimited(w, r)
				return
			}
			next.ServeHTTP(w, r)
		})
	}
}

func ceilSeconds(d time.Duration) int64 {
	return int64(math.Ceil(d.Seconds()))
}

func defaultLimited(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(http.StatusTooManyRequests)
	_ = json.NewEncoder(w).Encode(map[string]string{
		"error":       "rate limit exceeded",
		"retry_after": w.Header().Get("Retry-After"),
	})
}

// ---------------------------------------------------------------------------
// Key functions
// ---------------------------------------------------------------------------

// ByRemoteIP keys on the TCP peer address (port stripped). It ignores
// X-Forwarded-For, which clients can forge; see ByForwardedFor.
func ByRemoteIP(r *http.Request) (string, bool) {
	host, _, err := net.SplitHostPort(r.RemoteAddr)
	if err != nil {
		host = r.RemoteAddr
	}
	return "ip:" + host, host != ""
}

// ByForwardedFor trusts X-Forwarded-For only when the immediate peer is one
// of the given trusted proxies, and then uses the right-most untrusted hop.
// Taking the left-most entry would let any client choose its own key.
func ByForwardedFor(trusted ...string) KeyFunc {
	trust := make(map[string]bool, len(trusted))
	for _, t := range trusted {
		trust[t] = true
	}
	return func(r *http.Request) (string, bool) {
		peer, ok := ByRemoteIP(r)
		if !ok {
			return "", false
		}
		peerIP := strings.TrimPrefix(peer, "ip:")
		if !trust[peerIP] {
			return peer, true
		}
		hops := strings.Split(r.Header.Get("X-Forwarded-For"), ",")
		for i := len(hops) - 1; i >= 0; i-- {
			ip := strings.TrimSpace(hops[i])
			if ip != "" && !trust[ip] {
				return "ip:" + ip, true
			}
		}
		return peer, true
	}
}

// ByHeader keys on a header such as X-API-Key, falling back to the remote IP
// when the header is absent so anonymous clients are still limited.
func ByHeader(name string) KeyFunc {
	return func(r *http.Request) (string, bool) {
		if v := r.Header.Get(name); v != "" {
			return "hdr:" + v, true
		}
		return ByRemoteIP(r)
	}
}

// SkipPaths wraps a KeyFunc so that requests to the given exact paths are
// never limited (health checks, metrics scrapes).
func SkipPaths(inner KeyFunc, paths ...string) KeyFunc {
	skip := make(map[string]bool, len(paths))
	for _, p := range paths {
		skip[p] = true
	}
	return func(r *http.Request) (string, bool) {
		if skip[r.URL.Path] {
			return "", false
		}
		return inner(r)
	}
}
