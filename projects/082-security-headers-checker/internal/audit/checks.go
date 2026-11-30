package audit

import (
	"fmt"
	"net/http"
	"regexp"
	"strconv"
	"strings"
)

// oneYear is the HSTS max-age recommended for preload-list eligibility.
const oneYear = 31536000

// get returns the trimmed value of a header (first occurrence).
func get(h http.Header, name string) string { return strings.TrimSpace(h.Get(name)) }

// ---------------------------------------------------------------------------
// Strict-Transport-Security (20 points)

func checkHSTS(in Input) []Finding {
	const name, max = "Strict-Transport-Security", 20
	v := get(in.Headers, name)
	if !in.HTTPS {
		return []Finding{{Header: name, Status: Fail, Max: max,
			Message: "response served over plain HTTP; serve over HTTPS and add HSTS"}}
	}
	if v == "" {
		return []Finding{{Header: name, Status: Fail, Max: max,
			Message: "missing; browsers may be downgraded to HTTP (add max-age=31536000; includeSubDomains)"}}
	}
	d := ParseHSTS(v)
	switch {
	case d.MaxAge < 0:
		return []Finding{{Header: name, Status: Fail, Max: max, Value: v,
			Message: "max-age directive missing or invalid"}}
	case d.MaxAge == 0:
		return []Finding{{Header: name, Status: Fail, Max: max, Value: v,
			Message: "max-age=0 instructs browsers to forget HSTS"}}
	case d.MaxAge < oneYear:
		return []Finding{{Header: name, Status: Warn, Earned: max / 2, Max: max, Value: v,
			Message: fmt.Sprintf("max-age=%d is shorter than the recommended 1 year (%d)", d.MaxAge, oneYear)}}
	}
	msg := "enabled for one year or more"
	if d.IncludeSubDomains {
		msg += ", includes subdomains"
	} else {
		msg += "; consider includeSubDomains"
	}
	if d.Preload {
		msg += ", preload requested"
	}
	return []Finding{{Header: name, Status: Pass, Earned: max, Max: max, Value: v, Message: msg}}
}

// HSTS holds the parsed directives of a Strict-Transport-Security header.
type HSTS struct {
	MaxAge            int // -1 when absent or unparsable
	IncludeSubDomains bool
	Preload           bool
}

// ParseHSTS parses an HSTS header value. Directive names are case-insensitive
// and max-age may be quoted (RFC 6797 §6.1).
func ParseHSTS(v string) HSTS {
	d := HSTS{MaxAge: -1}
	for _, part := range strings.Split(v, ";") {
		part = strings.TrimSpace(part)
		key, val, _ := strings.Cut(part, "=")
		switch strings.ToLower(strings.TrimSpace(key)) {
		case "max-age":
			n, err := strconv.Atoi(strings.Trim(strings.TrimSpace(val), `"`))
			if err == nil && n >= 0 {
				d.MaxAge = n
			}
		case "includesubdomains":
			d.IncludeSubDomains = true
		case "preload":
			d.Preload = true
		}
	}
	return d
}

// ---------------------------------------------------------------------------
// Content-Security-Policy (25 points)

// CSP maps lower-cased directive names to their source lists.
type CSP map[string][]string

// ParseCSP splits a policy into directives. Per CSP3, the first occurrence of
// a duplicated directive wins and later ones are ignored.
func ParseCSP(v string) CSP {
	p := CSP{}
	for _, raw := range strings.Split(v, ";") {
		fields := strings.Fields(raw)
		if len(fields) == 0 {
			continue
		}
		name := strings.ToLower(fields[0])
		if _, dup := p[name]; dup {
			continue
		}
		p[name] = fields[1:]
	}
	return p
}

// Effective returns the source list that governs a fetch directive, falling
// back to default-src as browsers do. ok is false if neither is set.
func (p CSP) Effective(directive string) (sources []string, ok bool) {
	if s, found := p[directive]; found {
		return s, true
	}
	s, found := p["default-src"]
	return s, found
}

func hasSource(list []string, want string) bool {
	for _, s := range list {
		if strings.EqualFold(s, want) {
			return true
		}
	}
	return false
}

// hasNonceOrHash reports whether a source list uses nonces or hashes. When it
// does, CSP2+ browsers ignore 'unsafe-inline', so it is not a weakness.
func hasNonceOrHash(list []string) bool {
	for _, s := range list {
		ls := strings.ToLower(s)
		if strings.HasPrefix(ls, "'nonce-") || strings.HasPrefix(ls, "'sha256-") ||
			strings.HasPrefix(ls, "'sha384-") || strings.HasPrefix(ls, "'sha512-") {
			return true
		}
	}
	return false
}

func checkCSP(in Input) []Finding {
	const name, max = "Content-Security-Policy", 25
	v := get(in.Headers, name)
	if v == "" {
		if ro := get(in.Headers, name+"-Report-Only"); ro != "" {
			return []Finding{{Header: name, Status: Warn, Earned: 5, Max: max, Value: ro,
				Message: "only a Report-Only policy is set; it reports violations but blocks nothing"}}
		}
		return []Finding{{Header: name, Status: Fail, Max: max,
			Message: "missing; no defence-in-depth against XSS and data injection"}}
	}

	p := ParseCSP(v)
	var problems []string
	script, ok := p.Effective("script-src")
	if !ok {
		problems = append(problems, "no script-src or default-src, so scripts are unrestricted")
	} else {
		if hasSource(script, "'unsafe-inline'") && !hasNonceOrHash(script) {
			problems = append(problems, "script-src allows 'unsafe-inline'")
		}
		if hasSource(script, "'unsafe-eval'") {
			problems = append(problems, "script-src allows 'unsafe-eval'")
		}
		for _, s := range script {
			if s == "*" || strings.EqualFold(s, "http:") || strings.EqualFold(s, "https:") || strings.EqualFold(s, "data:") {
				problems = append(problems, fmt.Sprintf("script-src allows overly broad source %s", s))
			}
		}
	}
	if obj, ok := p.Effective("object-src"); !ok || !hasSource(obj, "'none'") {
		problems = append(problems, "object-src is not 'none' (plugins can load content)")
	}
	if _, ok := p["base-uri"]; !ok {
		problems = append(problems, "base-uri not set (<base> tag injection possible)")
	}

	earned := max - 5*len(problems)
	if earned < 5 {
		earned = 5 // a weak policy is still better than none
	}
	if len(problems) == 0 {
		return []Finding{{Header: name, Status: Pass, Earned: max, Max: max, Value: v,
			Message: "restrictive policy with no unsafe script sources"}}
	}
	return []Finding{{Header: name, Status: Warn, Earned: earned, Max: max, Value: v,
		Message: strings.Join(problems, "; ")}}
}

// ---------------------------------------------------------------------------
// Clickjacking: X-Frame-Options or CSP frame-ancestors (15 points)

func checkClickjacking(in Input) []Finding {
	const name, max = "X-Frame-Options", 15
	if csp := get(in.Headers, "Content-Security-Policy"); csp != "" {
		if fa, ok := ParseCSP(csp)["frame-ancestors"]; ok {
			if hasSource(fa, "*") {
				return []Finding{{Header: "CSP frame-ancestors", Status: Fail, Max: max, Value: strings.Join(fa, " "),
					Message: "frame-ancestors * lets any site frame this page"}}
			}
			return []Finding{{Header: "CSP frame-ancestors", Status: Pass, Earned: max, Max: max,
				Value: strings.Join(fa, " "), Message: "framing restricted by CSP (supersedes X-Frame-Options)"}}
		}
	}
	v := get(in.Headers, name)
	switch u := strings.ToUpper(v); {
	case v == "":
		return []Finding{{Header: name, Status: Fail, Max: max,
			Message: "missing and no CSP frame-ancestors; page can be framed (clickjacking)"}}
	case u == "DENY" || u == "SAMEORIGIN":
		return []Finding{{Header: name, Status: Pass, Earned: max, Max: max, Value: v,
			Message: "framing restricted"}}
	case strings.HasPrefix(u, "ALLOW-FROM"):
		return []Finding{{Header: name, Status: Warn, Earned: 5, Max: max, Value: v,
			Message: "ALLOW-FROM is obsolete and ignored by modern browsers; use CSP frame-ancestors"}}
	default:
		return []Finding{{Header: name, Status: Fail, Max: max, Value: v,
			Message: "unrecognised value; expected DENY or SAMEORIGIN"}}
	}
}

// ---------------------------------------------------------------------------
// X-Content-Type-Options (10 points)

func checkContentTypeOptions(in Input) []Finding {
	const name, max = "X-Content-Type-Options", 10
	v := get(in.Headers, name)
	switch {
	case v == "":
		return []Finding{{Header: name, Status: Fail, Max: max,
			Message: "missing; browsers may MIME-sniff responses into executable types"}}
	case strings.EqualFold(v, "nosniff"):
		return []Finding{{Header: name, Status: Pass, Earned: max, Max: max, Value: v,
			Message: "MIME sniffing disabled"}}
	default:
		return []Finding{{Header: name, Status: Fail, Max: max, Value: v,
			Message: "the only valid value is nosniff"}}
	}
}

// ---------------------------------------------------------------------------
// Referrer-Policy (10 points)

// referrerRatings classifies each standard policy token.
var referrerRatings = map[string]Status{
	"no-referrer":                     Pass,
	"same-origin":                     Pass,
	"strict-origin":                   Pass,
	"strict-origin-when-cross-origin": Pass,
	"origin":                          Warn,
	"origin-when-cross-origin":        Warn,
	"no-referrer-when-downgrade":      Warn,
	"unsafe-url":                      Fail,
}

func checkReferrerPolicy(in Input) []Finding {
	const name, max = "Referrer-Policy", 10
	v := get(in.Headers, name)
	if v == "" {
		return []Finding{{Header: name, Status: Warn, Earned: 5, Max: max,
			Message: "missing; browsers default to strict-origin-when-cross-origin, but set it explicitly"}}
	}
	// The header may list fallbacks; browsers use the last token they understand.
	effective := ""
	for _, tok := range strings.Split(v, ",") {
		tok = strings.ToLower(strings.TrimSpace(tok))
		if _, known := referrerRatings[tok]; known {
			effective = tok
		}
	}
	if effective == "" {
		return []Finding{{Header: name, Status: Fail, Max: max, Value: v, Message: "no recognised policy token"}}
	}
	switch referrerRatings[effective] {
	case Pass:
		return []Finding{{Header: name, Status: Pass, Earned: max, Max: max, Value: v,
			Message: "effective policy " + effective + " limits URL leakage"}}
	case Warn:
		return []Finding{{Header: name, Status: Warn, Earned: 5, Max: max, Value: v,
			Message: "effective policy " + effective + " can leak origins or full URLs"}}
	default:
		return []Finding{{Header: name, Status: Fail, Max: max, Value: v,
			Message: "unsafe-url sends the full URL (path and query) to every site"}}
	}
}

// ---------------------------------------------------------------------------
// Permissions-Policy (10 points)

func checkPermissionsPolicy(in Input) []Finding {
	const name, max = "Permissions-Policy", 10
	if v := get(in.Headers, name); v != "" {
		return []Finding{{Header: name, Status: Pass, Earned: max, Max: max, Value: v,
			Message: "browser features explicitly scoped"}}
	}
	if v := get(in.Headers, "Feature-Policy"); v != "" {
		return []Finding{{Header: name, Status: Warn, Earned: 5, Max: max, Value: v,
			Message: "only the legacy Feature-Policy header is set; migrate to Permissions-Policy"}}
	}
	return []Finding{{Header: name, Status: Warn, Max: max,
		Message: "missing; consider disabling unused features, e.g. camera=(), microphone=(), geolocation=()"}}
}

// ---------------------------------------------------------------------------
// Cross-Origin-Opener-Policy / Cross-Origin-Resource-Policy (5 points each)

func checkCrossOriginOpener(in Input) []Finding {
	const name, max = "Cross-Origin-Opener-Policy", 5
	v := strings.ToLower(get(in.Headers, name))
	switch v {
	case "same-origin", "same-origin-allow-popups", "noopener-allow-popups":
		return []Finding{{Header: name, Status: Pass, Earned: max, Max: max, Value: v,
			Message: "browsing context isolated from cross-origin openers"}}
	case "":
		return []Finding{{Header: name, Status: Warn, Max: max,
			Message: "missing; cross-origin windows can keep a reference to this page"}}
	default:
		return []Finding{{Header: name, Status: Warn, Max: max, Value: v,
			Message: v + " provides no isolation"}}
	}
}

func checkCrossOriginResource(in Input) []Finding {
	const name, max = "Cross-Origin-Resource-Policy", 5
	v := strings.ToLower(get(in.Headers, name))
	switch v {
	case "same-origin", "same-site":
		return []Finding{{Header: name, Status: Pass, Earned: max, Max: max, Value: v,
			Message: "cross-origin embedding blocked"}}
	case "cross-origin":
		return []Finding{{Header: name, Status: Info, Earned: max, Max: max, Value: v,
			Message: "explicitly allows cross-origin embedding (fine for public CDNs/APIs)"}}
	case "":
		return []Finding{{Header: name, Status: Warn, Max: max,
			Message: "missing; resources may be embedded by other origins (Spectre-style leaks)"}}
	default:
		return []Finding{{Header: name, Status: Warn, Max: max, Value: v, Message: "unrecognised value"}}
	}
}

// ---------------------------------------------------------------------------
// Penalty checks

// versionRe matches software banners that carry a version number,
// e.g. "nginx/1.18.0" or "Apache/2.4.41 (Ubuntu)".
var versionRe = regexp.MustCompile(`\d+\.\d+`)

func checkInfoDisclosure(in Input) []Finding {
	var out []Finding
	if v := get(in.Headers, "Server"); v != "" {
		if versionRe.MatchString(v) {
			out = append(out, Finding{Header: "Server", Status: Warn, Earned: -5, Value: v,
				Message: "reveals software version; helps attackers match known CVEs"})
		} else {
			out = append(out, Finding{Header: "Server", Status: Info, Value: v,
				Message: "product name disclosed (no version)"})
		}
	}
	for _, h := range []string{"X-Powered-By", "X-AspNet-Version", "X-AspNetMvc-Version"} {
		if v := get(in.Headers, h); v != "" {
			out = append(out, Finding{Header: h, Status: Warn, Earned: -5, Value: v,
				Message: "discloses backend technology; remove this header"})
		}
	}
	return out
}

// Cookie flags are parsed with net/http's own Set-Cookie parser.
func checkCookies(in Input) []Finding {
	var out []Finding
	resp := http.Response{Header: in.Headers}
	for _, c := range resp.Cookies() {
		var missing []string
		if in.HTTPS && !c.Secure {
			missing = append(missing, "Secure")
		}
		if !c.HttpOnly {
			missing = append(missing, "HttpOnly")
		}
		// Zero value means no SameSite attribute; DefaultMode means an empty or
		// unrecognised one. Both leave the browser's default in charge.
		if c.SameSite == 0 || c.SameSite == http.SameSiteDefaultMode {
			missing = append(missing, "SameSite")
		}
		if c.SameSite == http.SameSiteNoneMode && !c.Secure {
			missing = append(missing, "Secure (required with SameSite=None)")
		}
		label := "Set-Cookie: " + c.Name
		if len(missing) == 0 {
			out = append(out, Finding{Header: label, Status: Pass, Message: "cookie flags look good"})
			continue
		}
		out = append(out, Finding{Header: label, Status: Warn, Earned: -3,
			Message: "missing " + strings.Join(missing, ", ")})
	}
	return out
}

func checkLegacyXSSProtection(in Input) []Finding {
	v := get(in.Headers, "X-XSS-Protection")
	if v == "" || strings.HasPrefix(v, "0") {
		return nil // absent or explicitly disabled: both are the modern recommendation
	}
	return []Finding{{Header: "X-XSS-Protection", Status: Info, Value: v,
		Message: "legacy XSS auditor is removed from modern browsers and could introduce leaks; prefer '0' plus a strong CSP"}}
}
