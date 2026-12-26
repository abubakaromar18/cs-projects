# Rate Limiter Service

A per-client HTTP rate limiter in **Go** (standard library only), with three
interchangeable algorithms behind one interface and a `net/http` middleware
that speaks the usual `X-RateLimit-*` / `Retry-After` headers. A small demo
server, `ratelimitd`, shows it in action.

| Algorithm | Memory per key | Exact? | Bursts | Idea |
|-----------|----------------|--------|--------|------|
| `token-bucket` | O(1) | yes | up to capacity | Tokens refill at a constant rate; each request spends one |
| `sliding-log` | O(limit) | yes | none | Remember every accepted timestamp in the trailing window |
| `sliding-counter` | O(1) | approximate | none | Weight the previous fixed window by its overlap with the sliding one |

## Key CS concepts

- **Token bucket with lazy refill.** No timers: each call adds
  `elapsed × rate` tokens (capped at capacity) before deciding, so every
  operation is O(1). An epsilon absorbs floating-point drift so that ten 1-second
  refills of 0.1 tokens really add up to one token.
- **Sliding window log on a ring buffer.** Timestamps live in a fixed-size
  circular FIFO of length `limit`, so expiring old entries and appending new ones
  are amortised O(1) with no allocation after the first request.
- **Sliding window counter.** With `f` the elapsed fraction of the current
  fixed window, `estimate = prev·(1−f) + curr`. The admission test is evaluated
  **exactly in integers** by multiplying through by the window length in
  nanoseconds; the products can exceed 64 bits, so they are done as **128-bit
  arithmetic with `math/bits`** (`Mul64`, `Add64`, `Div64`).
- **Honest `Retry-After`.** Each algorithm solves for the exact time at which
  the next request would be admitted. A property test checks, for all three,
  that the request is still denied 1 ms before `RetryAfter` and allowed at it.
- **Concurrency.** Each limiter guards its map with a mutex; tests hammer one
  key from 32 goroutines under `-race` and assert exactly `limit` successes.
- **Bounded memory.** `Sweep` drops keys whose state equals a brand-new key
  (a full bucket, an empty log, two idle windows), so forgetting them changes no
  future decision. `StartJanitor` runs it periodically.
- **Deterministic time.** Everything takes a `Clock`; tests use `FakeClock`
  and advance time by hand instead of sleeping.
- **Client identity.** `ByRemoteIP`, `ByHeader("X-API-Key")`, and
  `ByForwardedFor(trustedProxies...)`, which only honours `X-Forwarded-For` from
  trusted proxies and takes the right-most untrusted hop (the left-most entry is
  client-supplied and spoofable).

## Layout

```
limiter/            algorithms, Clock, janitor, factory
  limiter.go        Decision, Limiter interface, clocks, StartJanitor
  tokenbucket.go
  slidingwindow.go  SlidingWindowLog (ring buffer) + SlidingWindowCounter (128-bit)
  factory.go        New("token-bucket" | "sliding-log" | "sliding-counter", ...)
middleware/         net/http middleware, key functions, Stats
cmd/ratelimitd/     demo server (binds 127.0.0.1 by default)
```

## Build, run, test

Requires Go 1.22+ (uses method-pattern routing in `http.ServeMux`).

```sh
make test      # go test ./...
make race      # with the race detector
make bench     # parallel Allow() benchmarks for each algorithm
make cover     # coverage summary (limiter ~95%, middleware ~96%)
make build     # -> bin/ratelimitd

./bin/ratelimitd -algo sliding-log -limit 5 -window 10s
./bin/ratelimitd -algo token-bucket -limit 100 -window 1m -key-header X-API-Key
```

Flags: `-addr` (default `127.0.0.1:8080`), `-algo`, `-limit`, `-window`,
`-key-header`. Routes: `GET /api/hello` (limited), `GET /healthz` and
`GET /stats` (exempt).

## Example

```
$ ./bin/ratelimitd -algo token-bucket -limit 3 -window 30s
$ for i in 1 2 3 4; do curl -si localhost:8080/api/hello; done

HTTP/1.1 200 OK
X-Ratelimit-Limit: 3
X-Ratelimit-Remaining: 2
X-Ratelimit-Reset: 10
{"message":"hello","time":"..."}
...
HTTP/1.1 429 Too Many Requests
Retry-After: 10
X-Ratelimit-Limit: 3
X-Ratelimit-Remaining: 0
X-Ratelimit-Reset: 30
{"error":"rate limit exceeded","retry_after":"10"}

$ curl -s localhost:8080/stats
{"allowed":3,"rejected":1}
```

Using it as a library:

```go
l, _ := limiter.New(limiter.AlgoSlidingCounter, 100, time.Minute, nil)
stop := limiter.StartJanitor(l, time.Minute)
defer stop()

handler := middleware.RateLimit(l, middleware.Options{
    Key: middleware.SkipPaths(middleware.ByHeader("X-API-Key"), "/healthz"),
})(yourMux)
```

## Notes on the sliding counter

It is deliberately conservative. Under constant saturation the previous
window's weight never quite reaches zero between requests, so it settles about
one request per window below the limit (the long-run test allows for this).
It never lets through more than the limit in any window, and it avoids the 2×
burst a plain fixed window allows across a boundary.

## Possible extensions

- A Redis-backed store (Lua script for atomic check-and-increment) so several
  instances share limits.
- Leaky-bucket / GCRA algorithm (GCRA needs one timestamp per key).
- Sharded maps (`hash(key) % N` mutexes) to cut lock contention.
- Per-route or per-tier limits from a config file; IETF `RateLimit` headers.
- Prometheus metrics instead of the JSON `/stats` endpoint.
