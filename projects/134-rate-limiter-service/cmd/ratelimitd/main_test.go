package main

import (
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"github.com/abubakaromar18/cs-projects/projects/134-rate-limiter-service/limiter"
	"github.com/abubakaromar18/cs-projects/projects/134-rate-limiter-service/middleware"
)

// TestEndToEnd runs the real handler tree over a real (loopback) HTTP server.
func TestEndToEnd(t *testing.T) {
	l, err := limiter.New(limiter.AlgoSlidingLog, 3, time.Minute, nil)
	if err != nil {
		t.Fatal(err)
	}
	stats := &middleware.Stats{}
	srv := httptest.NewServer(newHandler(l, "", stats))
	defer srv.Close()

	codes := []int{}
	for i := 0; i < 5; i++ {
		resp, err := http.Get(srv.URL + "/api/hello")
		if err != nil {
			t.Fatal(err)
		}
		resp.Body.Close()
		codes = append(codes, resp.StatusCode)
	}
	want := []int{200, 200, 200, 429, 429}
	for i := range want {
		if codes[i] != want[i] {
			t.Fatalf("codes = %v, want %v", codes, want)
		}
	}

	// /healthz and /stats are exempt even while the client is limited.
	resp, err := http.Get(srv.URL + "/healthz")
	if err != nil || resp.StatusCode != 200 {
		t.Fatalf("healthz: %v %v", resp, err)
	}
	resp.Body.Close()

	resp, err = http.Get(srv.URL + "/stats")
	if err != nil {
		t.Fatal(err)
	}
	defer resp.Body.Close()
	body, _ := io.ReadAll(resp.Body)
	if !strings.Contains(string(body), `"rejected":2`) {
		t.Fatalf("stats body %q", body)
	}
}
