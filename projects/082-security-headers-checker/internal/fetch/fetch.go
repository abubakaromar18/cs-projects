// Package fetch obtains response headers either live over HTTP(S) or from a
// saved raw header dump (e.g. the output of `curl -sI https://example.test`).
package fetch

import (
	"bufio"
	"context"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/textproto"
	"net/url"
	"strings"
	"time"
)

// Response is the subset of an HTTP response the auditor cares about.
type Response struct {
	URL        string      // final URL (after redirects, if followed)
	StatusCode int         // 0 when unknown (header file without status line)
	Headers    http.Header // canonicalised header map
	HTTPS      bool        // served over TLS
	Redirects  []string    // each hop, when following redirects
}

// Options configures a live fetch.
type Options struct {
	Timeout         time.Duration
	FollowRedirects bool
	MaxRedirects    int
	UserAgent       string
	Client          *http.Client // optional override, used by tests
}

// NormalizeURL adds an https:// scheme to bare hostnames and validates the
// result. Only http and https are accepted.
func NormalizeURL(raw string) (string, error) {
	raw = strings.TrimSpace(raw)
	if raw == "" {
		return "", errors.New("empty URL")
	}
	if !strings.Contains(raw, "://") {
		raw = "https://" + raw
	}
	u, err := url.Parse(raw)
	if err != nil {
		return "", fmt.Errorf("invalid URL: %w", err)
	}
	if u.Scheme != "http" && u.Scheme != "https" {
		return "", fmt.Errorf("unsupported scheme %q (use http or https)", u.Scheme)
	}
	if u.Host == "" {
		return "", errors.New("URL has no host")
	}
	return u.String(), nil
}

// URL performs a GET request and returns the response headers. GET is used
// rather than HEAD because some servers and frameworks only attach security
// headers on full responses. The body is drained but capped and discarded.
func URL(ctx context.Context, rawURL string, opt Options) (*Response, error) {
	target, err := NormalizeURL(rawURL)
	if err != nil {
		return nil, err
	}
	if opt.Timeout == 0 {
		opt.Timeout = 10 * time.Second
	}
	if opt.MaxRedirects == 0 {
		opt.MaxRedirects = 5
	}
	if opt.UserAgent == "" {
		opt.UserAgent = "secheaders/1.0 (+security header audit)"
	}

	var hops []string
	client := opt.Client
	if client == nil {
		client = &http.Client{Timeout: opt.Timeout}
	}
	// Copy so we never mutate a caller-supplied client.
	c := *client
	c.CheckRedirect = func(req *http.Request, via []*http.Request) error {
		if !opt.FollowRedirects {
			return http.ErrUseLastResponse // audit the redirect response itself
		}
		if len(via) > opt.MaxRedirects {
			return fmt.Errorf("stopped after %d redirects", opt.MaxRedirects)
		}
		hops = append(hops, req.URL.String())
		return nil
	}

	req, err := http.NewRequestWithContext(ctx, http.MethodGet, target, nil)
	if err != nil {
		return nil, err
	}
	req.Header.Set("User-Agent", opt.UserAgent)

	resp, err := c.Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	_, _ = io.Copy(io.Discard, io.LimitReader(resp.Body, 1<<20))

	return &Response{
		URL:        resp.Request.URL.String(),
		StatusCode: resp.StatusCode,
		Headers:    resp.Header,
		HTTPS:      resp.Request.URL.Scheme == "https",
		Redirects:  hops,
	}, nil
}

// ParseRaw reads a raw header dump. An optional HTTP status line
// ("HTTP/1.1 200 OK" or "HTTP/2 200") may precede the headers. If the dump
// contains several responses (curl -IL), the last one is used.
func ParseRaw(r io.Reader) (*Response, error) {
	data, err := io.ReadAll(r)
	if err != nil {
		return nil, err
	}
	text := strings.ReplaceAll(string(data), "\r\n", "\n")

	// Split into blocks at each status line, keep the last non-empty one.
	blocks := []string{""}
	for _, line := range strings.SplitAfter(text, "\n") {
		if strings.HasPrefix(line, "HTTP/") && strings.TrimSpace(blocks[len(blocks)-1]) != "" {
			blocks = append(blocks, "")
		}
		blocks[len(blocks)-1] += line
	}
	block := strings.TrimSpace(blocks[len(blocks)-1])
	if block == "" {
		return nil, errors.New("no headers found")
	}

	out := &Response{}
	if first, rest, _ := strings.Cut(block, "\n"); strings.HasPrefix(first, "HTTP/") {
		fields := strings.Fields(first)
		if len(fields) >= 2 {
			fmt.Sscanf(fields[1], "%d", &out.StatusCode)
		}
		block = rest
	}

	tp := textproto.NewReader(bufio.NewReader(strings.NewReader(block + "\n\n")))
	mh, err := tp.ReadMIMEHeader()
	if err != nil && !errors.Is(err, io.EOF) {
		return nil, fmt.Errorf("parsing headers: %w", err)
	}
	out.Headers = http.Header(mh)
	return out, nil
}
