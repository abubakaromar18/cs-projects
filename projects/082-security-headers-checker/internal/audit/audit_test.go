package audit

import (
	"net/http"
	"strings"
	"testing"
)

// hdr builds an http.Header from alternating name/value pairs.
func hdr(kv ...string) http.Header {
	h := http.Header{}
	for i := 0; i+1 < len(kv); i += 2 {
		h.Add(kv[i], kv[i+1])
	}
	return h
}

func strongHeaders() http.Header {
	return hdr(
		"Strict-Transport-Security", "max-age=31536000; includeSubDomains",
		"Content-Security-Policy", "default-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'",
		"X-Content-Type-Options", "nosniff",
		"Referrer-Policy", "no-referrer",
		"Permissions-Policy", "camera=()",
		"Cross-Origin-Opener-Policy", "same-origin",
		"Cross-Origin-Resource-Policy", "same-origin",
	)
}

func find(t *testing.T, r Result, header string) Finding {
	t.Helper()
	for _, f := range r.Findings {
		if f.Header == header {
			return f
		}
	}
	t.Fatalf("no finding for %q in %+v", header, r.Findings)
	return Finding{}
}

func TestScoredChecksSumTo100(t *testing.T) {
	r := Run(Input{Headers: http.Header{}, HTTPS: true})
	total := 0
	for _, f := range r.Findings {
		total += f.Max
	}
	if total != 100 {
		t.Fatalf("max points = %d, want 100", total)
	}
}

func TestPerfectHeadersGetAPlus(t *testing.T) {
	r := Run(Input{Headers: strongHeaders(), HTTPS: true})
	if r.Score != 100 || r.Grade != "A+" {
		t.Fatalf("got score %d grade %s; findings %+v", r.Score, r.Grade, r.Findings)
	}
}

func TestNoHeadersGetF(t *testing.T) {
	r := Run(Input{Headers: nil, HTTPS: true})
	if r.Grade != "F" {
		t.Fatalf("grade = %s (score %d), want F", r.Grade, r.Score)
	}
	if r.Counts()[Fail] < 4 {
		t.Fatalf("expected at least 4 failures, got %v", r.Counts())
	}
}

func TestPlainHTTPFailsHSTS(t *testing.T) {
	r := Run(Input{Headers: strongHeaders(), HTTPS: false})
	f := find(t, r, "Strict-Transport-Security")
	if f.Status != Fail || !strings.Contains(f.Message, "plain HTTP") {
		t.Fatalf("got %+v", f)
	}
	if r.Grade == "A+" {
		t.Fatal("A+ must not be awarded when a check fails")
	}
}

func TestFindingsSortedWorstFirst(t *testing.T) {
	r := Run(Input{Headers: hdr("X-Content-Type-Options", "nosniff"), HTTPS: true})
	for i := 1; i < len(r.Findings); i++ {
		if r.Findings[i-1].Status < r.Findings[i].Status {
			t.Fatalf("findings not sorted by severity at %d: %v", i, r.Findings)
		}
	}
}

func TestHSTS(t *testing.T) {
	cases := []struct {
		value string
		want  Status
	}{
		{"max-age=31536000", Pass},
		{"MAX-AGE=\"63072000\"; includeSubDomains; preload", Pass},
		{"max-age=86400", Warn},
		{"max-age=0", Fail},
		{"includeSubDomains", Fail},
		{"max-age=abc", Fail},
	}
	for _, c := range cases {
		got := checkHSTS(Input{Headers: hdr("Strict-Transport-Security", c.value), HTTPS: true})[0]
		if got.Status != c.want {
			t.Errorf("HSTS %q: status %v, want %v (%s)", c.value, got.Status, c.want, got.Message)
		}
	}
}

func TestParseHSTS(t *testing.T) {
	d := ParseHSTS(" max-age=100 ; INCLUDESUBDOMAINS;preload")
	if d.MaxAge != 100 || !d.IncludeSubDomains || !d.Preload {
		t.Fatalf("got %+v", d)
	}
}

func TestParseCSPFirstDirectiveWins(t *testing.T) {
	p := ParseCSP("script-src 'self'; SCRIPT-SRC *; img-src data:")
	if got := strings.Join(p["script-src"], " "); got != "'self'" {
		t.Fatalf("script-src = %q", got)
	}
	if _, ok := p.Effective("style-src"); ok {
		t.Fatal("style-src should be unset without default-src")
	}
}

func TestCSPEffectiveFallsBackToDefaultSrc(t *testing.T) {
	p := ParseCSP("default-src 'none'")
	s, ok := p.Effective("script-src")
	if !ok || len(s) != 1 || s[0] != "'none'" {
		t.Fatalf("got %v %v", s, ok)
	}
}

func TestCSP(t *testing.T) {
	good := "default-src 'self'; object-src 'none'; base-uri 'none'"
	cases := []struct {
		name, value string
		want        Status
		mentions    string
	}{
		{"strict", good, Pass, ""},
		{"unsafe-inline", "script-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'", Warn, "unsafe-inline"},
		{"unsafe-inline neutralised by nonce", "script-src 'nonce-abc' 'unsafe-inline'; object-src 'none'; base-uri 'none'", Pass, ""},
		{"unsafe-eval", "default-src 'self' 'unsafe-eval'; object-src 'none'; base-uri 'none'", Warn, "unsafe-eval"},
		{"wildcard", "script-src *; object-src 'none'; base-uri 'none'", Warn, "broad source *"},
		{"no script restriction", "img-src 'self'", Warn, "unrestricted"},
	}
	for _, c := range cases {
		f := checkCSP(Input{Headers: hdr("Content-Security-Policy", c.value)})[0]
		if f.Status != c.want || !strings.Contains(f.Message, c.mentions) {
			t.Errorf("%s: got %v %q", c.name, f.Status, f.Message)
		}
		if f.Earned < 5 || f.Earned > f.Max {
			t.Errorf("%s: earned %d out of range", c.name, f.Earned)
		}
	}
}

func TestCSPReportOnly(t *testing.T) {
	f := checkCSP(Input{Headers: hdr("Content-Security-Policy-Report-Only", "default-src 'self'")})[0]
	if f.Status != Warn || f.Earned != 5 {
		t.Fatalf("got %+v", f)
	}
}

func TestClickjacking(t *testing.T) {
	cases := []struct {
		h    http.Header
		want Status
	}{
		{hdr("X-Frame-Options", "DENY"), Pass},
		{hdr("X-Frame-Options", "sameorigin"), Pass},
		{hdr("X-Frame-Options", "ALLOW-FROM https://a.test"), Warn},
		{hdr("X-Frame-Options", "bogus"), Fail},
		{hdr(), Fail},
		{hdr("Content-Security-Policy", "frame-ancestors 'self'"), Pass},
		{hdr("Content-Security-Policy", "frame-ancestors *", "X-Frame-Options", "DENY"), Fail},
	}
	for i, c := range cases {
		if got := checkClickjacking(Input{Headers: c.h})[0].Status; got != c.want {
			t.Errorf("case %d: got %v want %v", i, got, c.want)
		}
	}
}

func TestContentTypeOptions(t *testing.T) {
	for v, want := range map[string]Status{"nosniff": Pass, "NoSniff": Pass, "sniff": Fail, "": Fail} {
		if got := checkContentTypeOptions(Input{Headers: hdr("X-Content-Type-Options", v)})[0].Status; got != want {
			t.Errorf("%q: got %v want %v", v, got, want)
		}
	}
}

func TestReferrerPolicyUsesLastKnownToken(t *testing.T) {
	cases := map[string]Status{
		"no-referrer":                         Pass,
		"unsafe-url":                          Fail,
		"origin":                              Warn,
		"unsafe-url, strict-origin":           Pass,
		"strict-origin, made-up-future-value": Pass,
		"nonsense":                            Fail,
	}
	for v, want := range cases {
		if got := checkReferrerPolicy(Input{Headers: hdr("Referrer-Policy", v)})[0].Status; got != want {
			t.Errorf("%q: got %v want %v", v, got, want)
		}
	}
}

func TestPermissionsPolicyLegacy(t *testing.T) {
	f := checkPermissionsPolicy(Input{Headers: hdr("Feature-Policy", "camera 'none'")})[0]
	if f.Status != Warn || f.Earned != 5 {
		t.Fatalf("got %+v", f)
	}
}

func TestCrossOriginPolicies(t *testing.T) {
	if s := checkCrossOriginOpener(Input{Headers: hdr("Cross-Origin-Opener-Policy", "unsafe-none")})[0].Status; s != Warn {
		t.Errorf("COOP unsafe-none: %v", s)
	}
	f := checkCrossOriginResource(Input{Headers: hdr("Cross-Origin-Resource-Policy", "cross-origin")})[0]
	if f.Status != Info || f.Earned != f.Max {
		t.Errorf("CORP cross-origin: %+v", f)
	}
}

func TestInfoDisclosure(t *testing.T) {
	fs := checkInfoDisclosure(Input{Headers: hdr("Server", "nginx/1.18.0", "X-Powered-By", "Express")})
	if len(fs) != 2 || fs[0].Status != Warn || fs[1].Header != "X-Powered-By" {
		t.Fatalf("got %+v", fs)
	}
	fs = checkInfoDisclosure(Input{Headers: hdr("Server", "cloudflare")})
	if len(fs) != 1 || fs[0].Status != Info || fs[0].Earned != 0 {
		t.Fatalf("versionless server: %+v", fs)
	}
}

func TestCookies(t *testing.T) {
	h := hdr(
		"Set-Cookie", "good=1; Secure; HttpOnly; SameSite=Strict",
		"Set-Cookie", "bad=2; Path=/",
		"Set-Cookie", "none=3; HttpOnly; SameSite=None",
	)
	fs := checkCookies(Input{Headers: h, HTTPS: true})
	if len(fs) != 3 {
		t.Fatalf("want 3 findings, got %+v", fs)
	}
	if fs[0].Status != Pass {
		t.Errorf("good cookie: %+v", fs[0])
	}
	if fs[1].Status != Warn || !strings.Contains(fs[1].Message, "SameSite") || !strings.Contains(fs[1].Message, "HttpOnly") {
		t.Errorf("bad cookie: %+v", fs[1])
	}
	if !strings.Contains(fs[2].Message, "required with SameSite=None") {
		t.Errorf("SameSite=None cookie: %+v", fs[2])
	}
	// Over plain HTTP the Secure flag cannot be set meaningfully, so it isn't demanded.
	fs = checkCookies(Input{Headers: hdr("Set-Cookie", "a=1; HttpOnly; SameSite=Lax"), HTTPS: false})
	if fs[0].Status != Pass {
		t.Errorf("http cookie: %+v", fs[0])
	}
}

func TestPenaltyIsCapped(t *testing.T) {
	h := strongHeaders()
	h.Set("Server", "Apache/2.4.1")
	h.Set("X-Powered-By", "PHP/8.1")
	h.Set("X-AspNet-Version", "4.0.30319")
	for _, n := range []string{"a", "b", "c", "d"} {
		h.Add("Set-Cookie", n+"=1")
	}
	r := Run(Input{Headers: h, HTTPS: true})
	if r.Score != 100-MaxPenalty {
		t.Fatalf("score = %d, want %d", r.Score, 100-MaxPenalty)
	}
}

func TestLegacyXSSProtection(t *testing.T) {
	if fs := checkLegacyXSSProtection(Input{Headers: hdr("X-XSS-Protection", "0")}); len(fs) != 0 {
		t.Errorf("'0' should be silent: %+v", fs)
	}
	if fs := checkLegacyXSSProtection(Input{Headers: hdr("X-XSS-Protection", "1; mode=block")}); len(fs) != 1 || fs[0].Status != Info {
		t.Errorf("got %+v", fs)
	}
}

func TestGradeBoundaries(t *testing.T) {
	cases := map[int]string{100: "A+", 95: "A+", 94: "A", 85: "A", 84: "B", 70: "B", 69: "C", 55: "C", 54: "D", 40: "D", 39: "F", 0: "F"}
	for score, want := range cases {
		if got := grade(score, nil); got != want {
			t.Errorf("grade(%d) = %s, want %s", score, got, want)
		}
	}
	if got := grade(99, []Finding{{Status: Fail}}); got != "A" {
		t.Errorf("A+ with a failure: got %s", got)
	}
}
