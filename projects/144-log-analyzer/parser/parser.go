// Package parser turns raw web-server access-log lines into structured
// Entry values.
//
// Supported formats:
//
//	Common Log Format (CLF):
//	  127.0.0.1 - frank [10/Oct/2000:13:55:36 -0700] "GET /a.gif HTTP/1.0" 200 2326
//
//	Combined Log Format (CLF + referrer + user agent):
//	  ... 200 2326 "http://ref/" "Mozilla/5.0"
//
//	Either of the above followed by an optional request duration: a
//	decimal is read as seconds (nginx $request_time, e.g. 0.123) and an
//	integer as microseconds (Apache %D, e.g. 123000).
//
// The parser is a small hand-written scanner rather than a regular
// expression: it walks the line once, left to right, which is both faster
// and gives more precise error messages.
package parser

import (
	"errors"
	"fmt"
	"strconv"
	"strings"
	"time"
)

// TimeLayout is the timestamp layout used inside the square brackets.
const TimeLayout = "02/Jan/2006:15:04:05 -0700"

// Entry is one parsed log line.
type Entry struct {
	RemoteAddr string
	User       string
	Time       time.Time
	Method     string
	Path       string
	Protocol   string
	Status     int
	Bytes      int64 // 0 when the log shows "-"
	Referrer   string
	UserAgent  string
	// Duration is the request processing time, or -1 if the line has none.
	Duration time.Duration
}

// ErrEmpty is returned for blank lines, which callers usually skip silently.
var ErrEmpty = errors.New("empty line")

// ParseError describes why a line could not be parsed.
type ParseError struct {
	Col int    // 0-based byte offset where parsing failed
	Msg string // human-readable reason
}

func (e *ParseError) Error() string { return fmt.Sprintf("col %d: %s", e.Col, e.Msg) }

// scanner is a tiny cursor over a single line.
type scanner struct {
	s   string
	pos int
}

func (sc *scanner) fail(format string, args ...any) error {
	return &ParseError{Col: sc.pos, Msg: fmt.Sprintf(format, args...)}
}

func (sc *scanner) skipSpaces() {
	for sc.pos < len(sc.s) && sc.s[sc.pos] == ' ' {
		sc.pos++
	}
}

func (sc *scanner) eof() bool { return sc.pos >= len(sc.s) }

// field reads a run of non-space characters.
func (sc *scanner) field(name string) (string, error) {
	sc.skipSpaces()
	start := sc.pos
	for sc.pos < len(sc.s) && sc.s[sc.pos] != ' ' {
		sc.pos++
	}
	if start == sc.pos {
		return "", sc.fail("missing %s", name)
	}
	return sc.s[start:sc.pos], nil
}

// delimited reads text between open and close, e.g. [ ... ] or " ... ".
// Inside quotes, a backslash escapes the next character (nginx escapes
// embedded quotes as \").
func (sc *scanner) delimited(open, close byte, name string) (string, error) {
	sc.skipSpaces()
	if sc.eof() || sc.s[sc.pos] != open {
		return "", sc.fail("expected %q to start %s", open, name)
	}
	sc.pos++
	var b strings.Builder
	for sc.pos < len(sc.s) {
		c := sc.s[sc.pos]
		switch {
		case c == '\\' && close == '"' && sc.pos+1 < len(sc.s):
			b.WriteByte(sc.s[sc.pos+1])
			sc.pos += 2
		case c == close:
			sc.pos++
			return b.String(), nil
		default:
			b.WriteByte(c)
			sc.pos++
		}
	}
	return "", sc.fail("unterminated %s", name)
}

// Parse parses a single log line.
func Parse(line string) (Entry, error) {
	line = strings.TrimRight(line, "\r\n")
	if strings.TrimSpace(line) == "" {
		return Entry{}, ErrEmpty
	}
	sc := &scanner{s: line}
	var e Entry
	var err error

	if e.RemoteAddr, err = sc.field("remote address"); err != nil {
		return e, err
	}
	if _, err = sc.field("ident"); err != nil { // RFC 1413 ident, almost always "-"
		return e, err
	}
	if e.User, err = sc.field("user"); err != nil {
		return e, err
	}

	ts, err := sc.delimited('[', ']', "timestamp")
	if err != nil {
		return e, err
	}
	if e.Time, err = time.Parse(TimeLayout, ts); err != nil {
		return e, sc.fail("bad timestamp %q", ts)
	}

	req, err := sc.delimited('"', '"', "request line")
	if err != nil {
		return e, err
	}
	// A request line is normally "METHOD PATH PROTO". Malformed requests
	// (e.g. scanners sending garbage) are kept, with whatever we can get.
	parts := strings.Fields(req)
	switch len(parts) {
	case 3:
		e.Method, e.Path, e.Protocol = parts[0], parts[1], parts[2]
	case 2:
		e.Method, e.Path = parts[0], parts[1]
	default:
		e.Method, e.Path = "-", req
	}

	statusStr, err := sc.field("status")
	if err != nil {
		return e, err
	}
	if e.Status, err = strconv.Atoi(statusStr); err != nil || e.Status < 100 || e.Status > 599 {
		return e, sc.fail("bad status %q", statusStr)
	}

	bytesStr, err := sc.field("bytes")
	if err != nil {
		return e, err
	}
	if bytesStr != "-" {
		if e.Bytes, err = strconv.ParseInt(bytesStr, 10, 64); err != nil || e.Bytes < 0 {
			return e, sc.fail("bad byte count %q", bytesStr)
		}
	}

	e.Duration = -1
	sc.skipSpaces()
	if sc.eof() {
		return e, nil // Common Log Format ends here.
	}

	// Combined format: quoted referrer and user agent.
	if sc.s[sc.pos] == '"' {
		if e.Referrer, err = sc.delimited('"', '"', "referrer"); err != nil {
			return e, err
		}
		if e.UserAgent, err = sc.delimited('"', '"', "user agent"); err != nil {
			return e, err
		}
		sc.skipSpaces()
	}
	if !sc.eof() {
		durStr, _ := sc.field("duration")
		if e.Duration, err = parseDuration(durStr); err != nil {
			return e, sc.fail("bad duration %q", durStr)
		}
	}
	sc.skipSpaces()
	if !sc.eof() {
		return e, sc.fail("unexpected trailing data %q", sc.s[sc.pos:])
	}
	return e, nil
}

// parseDuration accepts either fractional seconds ("0.042", nginx
// $request_time) or integer microseconds ("42000", Apache %D).
func parseDuration(s string) (time.Duration, error) {
	if strings.Contains(s, ".") {
		f, err := strconv.ParseFloat(s, 64)
		if err != nil || f < 0 {
			return 0, errors.New("bad seconds")
		}
		return time.Duration(f * float64(time.Second)), nil
	}
	us, err := strconv.ParseInt(s, 10, 64)
	if err != nil || us < 0 {
		return 0, errors.New("bad microseconds")
	}
	return time.Duration(us) * time.Microsecond, nil
}
