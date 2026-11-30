package fetch

import (
	"context"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"
)

func TestNormalizeURL(t *testing.T) {
	ok := map[string]string{
		"example.test":           "https://example.test",
		"http://localhost:8080/": "http://localhost:8080/",
		"  https://a.test/x?y=1": "https://a.test/x?y=1",
	}
	for in, want := range ok {
		got, err := NormalizeURL(in)
		if err != nil || got != want {
			t.Errorf("NormalizeURL(%q) = %q, %v; want %q", in, got, err, want)
		}
	}
	for _, bad := range []string{"", "ftp://a.test", "https://", "file:///etc/passwd"} {
		if _, err := NormalizeURL(bad); err == nil {
			t.Errorf("NormalizeURL(%q) should fail", bad)
		}
	}
}

func newServer() *httptest.Server {
	mux := http.NewServeMux()
	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("X-Content-Type-Options", "nosniff")
		w.Header().Set("X-Seen-UA", r.UserAgent())
		w.Write([]byte("hello"))
	})
	mux.HandleFunc("/old", func(w http.ResponseWriter, r *http.Request) {
		http.Redirect(w, r, "/", http.StatusMovedPermanently)
	})
	return httptest.NewServer(mux)
}

func TestURLFetchesHeaders(t *testing.T) {
	srv := newServer()
	defer srv.Close()
	resp, err := URL(context.Background(), srv.URL, Options{UserAgent: "test-agent"})
	if err != nil {
		t.Fatal(err)
	}
	if resp.StatusCode != 200 || resp.Headers.Get("X-Content-Type-Options") != "nosniff" {
		t.Fatalf("unexpected response %+v", resp)
	}
	if resp.HTTPS {
		t.Error("plain httptest server reported as HTTPS")
	}
	if resp.Headers.Get("X-Seen-UA") != "test-agent" {
		t.Errorf("user agent not sent: %q", resp.Headers.Get("X-Seen-UA"))
	}
}

func TestURLRedirectHandling(t *testing.T) {
	srv := newServer()
	defer srv.Close()

	resp, err := URL(context.Background(), srv.URL+"/old", Options{})
	if err != nil {
		t.Fatal(err)
	}
	if resp.StatusCode != http.StatusMovedPermanently {
		t.Fatalf("without -follow expected the 301 itself, got %d", resp.StatusCode)
	}

	resp, err = URL(context.Background(), srv.URL+"/old", Options{FollowRedirects: true})
	if err != nil {
		t.Fatal(err)
	}
	if resp.StatusCode != 200 || len(resp.Redirects) != 1 || !strings.HasSuffix(resp.URL, "/") {
		t.Fatalf("follow: %+v", resp)
	}
}

func TestURLDetectsTLS(t *testing.T) {
	srv := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {}))
	defer srv.Close()
	resp, err := URL(context.Background(), srv.URL, Options{Client: srv.Client()})
	if err != nil {
		t.Fatal(err)
	}
	if !resp.HTTPS {
		t.Fatal("TLS server not detected as HTTPS")
	}
}

func TestURLTimeout(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		time.Sleep(300 * time.Millisecond)
	}))
	defer srv.Close()
	if _, err := URL(context.Background(), srv.URL, Options{Timeout: 50 * time.Millisecond}); err == nil {
		t.Fatal("expected timeout error")
	}
}

func TestParseRawWithStatusLine(t *testing.T) {
	raw := "HTTP/1.1 404 Not Found\r\nX-Frame-Options: DENY\r\nset-cookie: a=1\r\nSet-Cookie: b=2\r\n\r\n"
	resp, err := ParseRaw(strings.NewReader(raw))
	if err != nil {
		t.Fatal(err)
	}
	if resp.StatusCode != 404 || resp.Headers.Get("x-frame-options") != "DENY" {
		t.Fatalf("got %+v", resp)
	}
	if n := len(resp.Headers.Values("Set-Cookie")); n != 2 {
		t.Fatalf("want 2 cookies, got %d", n)
	}
}

func TestParseRawUsesLastResponse(t *testing.T) {
	raw := "HTTP/2 301\nlocation: /x\n\nHTTP/2 200\nserver: test\n"
	resp, err := ParseRaw(strings.NewReader(raw))
	if err != nil {
		t.Fatal(err)
	}
	if resp.StatusCode != 200 || resp.Headers.Get("Location") != "" || resp.Headers.Get("Server") != "test" {
		t.Fatalf("got %+v", resp)
	}
}

func TestParseRawWithoutStatusLine(t *testing.T) {
	resp, err := ParseRaw(strings.NewReader("Referrer-Policy: no-referrer\n"))
	if err != nil {
		t.Fatal(err)
	}
	if resp.StatusCode != 0 || resp.Headers.Get("Referrer-Policy") != "no-referrer" {
		t.Fatalf("got %+v", resp)
	}
}

func TestParseRawEmpty(t *testing.T) {
	if _, err := ParseRaw(strings.NewReader("\n\n")); err == nil {
		t.Fatal("expected error for empty input")
	}
}
