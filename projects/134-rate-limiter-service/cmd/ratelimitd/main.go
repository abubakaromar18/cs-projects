// Command ratelimitd is a small demo HTTP service protected by the rate
// limiter middleware. It listens on localhost only by default.
//
//	ratelimitd -algo sliding-log -limit 5 -window 10s
//	curl -i localhost:8080/api/hello
package main

import (
	"context"
	"encoding/json"
	"flag"
	"fmt"
	"log"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"github.com/abubakaromar18/cs-projects/projects/134-rate-limiter-service/limiter"
	"github.com/abubakaromar18/cs-projects/projects/134-rate-limiter-service/middleware"
)

func main() {
	addr := flag.String("addr", "127.0.0.1:8080", "listen address")
	algo := flag.String("algo", limiter.AlgoTokenBucket, fmt.Sprintf("algorithm: %v", limiter.Algorithms))
	limit := flag.Int("limit", 10, "requests allowed per window (bucket capacity for token-bucket)")
	window := flag.Duration("window", time.Minute, "window length (token-bucket refills limit tokens per window)")
	keyHeader := flag.String("key-header", "", "limit by this header (e.g. X-API-Key) instead of client IP")
	flag.Parse()

	if err := run(*addr, *algo, *limit, *window, *keyHeader); err != nil {
		log.Fatal(err)
	}
}

// newHandler builds the full routing tree; split out from run for testing.
func newHandler(l limiter.Limiter, keyHeader string, stats *middleware.Stats) http.Handler {
	key := middleware.ByRemoteIP
	if keyHeader != "" {
		key = middleware.ByHeader(keyHeader)
	}
	rl := middleware.RateLimit(l, middleware.Options{
		Key:     middleware.SkipPaths(key, "/healthz", "/stats"),
		Observe: stats.Observe,
	})

	mux := http.NewServeMux()
	mux.HandleFunc("GET /api/hello", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(map[string]string{
			"message": "hello",
			"time":    time.Now().UTC().Format(time.RFC3339),
		})
	})
	mux.HandleFunc("GET /healthz", func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte("ok\n"))
	})
	mux.Handle("GET /stats", stats)
	return rl(mux)
}

func run(addr, algo string, limit int, window time.Duration, keyHeader string) error {
	l, err := limiter.New(algo, limit, window, nil)
	if err != nil {
		return err
	}
	stopJanitor := limiter.StartJanitor(l, window)
	defer stopJanitor()

	stats := &middleware.Stats{}
	srv := &http.Server{
		Addr:              addr,
		Handler:           newHandler(l, keyHeader, stats),
		ReadHeaderTimeout: 5 * time.Second,
	}

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	errc := make(chan error, 1)
	go func() {
		log.Printf("ratelimitd: %s, %d req / %v, listening on http://%s", algo, limit, window, addr)
		errc <- srv.ListenAndServe()
	}()

	select {
	case err := <-errc:
		return err
	case <-ctx.Done():
		log.Println("shutting down")
		shutdownCtx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()
		return srv.Shutdown(shutdownCtx)
	}
}
