package parser

import (
	"errors"
	"testing"
	"time"
)

func TestParseCommon(t *testing.T) {
	e, err := Parse(`127.0.0.1 - frank [10/Oct/2000:13:55:36 -0700] "GET /apache_pb.gif HTTP/1.0" 200 2326`)
	if err != nil {
		t.Fatal(err)
	}
	want := time.Date(2000, 10, 10, 20, 55, 36, 0, time.UTC)
	if !e.Time.Equal(want) {
		t.Errorf("time = %v, want %v", e.Time, want)
	}
	if e.RemoteAddr != "127.0.0.1" || e.User != "frank" || e.Method != "GET" ||
		e.Path != "/apache_pb.gif" || e.Protocol != "HTTP/1.0" || e.Status != 200 || e.Bytes != 2326 {
		t.Errorf("unexpected entry %+v", e)
	}
	if e.Duration != -1 {
		t.Errorf("duration = %v, want -1 (absent)", e.Duration)
	}
}

func TestParseCombinedWithDuration(t *testing.T) {
	e, err := Parse(`::1 - - [01/Jan/2026:00:00:00 +0000] "POST /api?x=1 HTTP/2.0" 201 - "http://ref/" "Agent \"quoted\" 1.0" 0.250`)
	if err != nil {
		t.Fatal(err)
	}
	if e.Bytes != 0 {
		t.Errorf("bytes = %d, want 0 for '-'", e.Bytes)
	}
	if e.Referrer != "http://ref/" || e.UserAgent != `Agent "quoted" 1.0` {
		t.Errorf("referrer/agent = %q / %q", e.Referrer, e.UserAgent)
	}
	if e.Duration != 250*time.Millisecond {
		t.Errorf("duration = %v", e.Duration)
	}
}

func TestParseDurationMicroseconds(t *testing.T) {
	e, err := Parse(`1.2.3.4 - - [01/Jan/2026:00:00:00 +0000] "GET / HTTP/1.1" 200 1 "-" "-" 1500`)
	if err != nil {
		t.Fatal(err)
	}
	if e.Duration != 1500*time.Microsecond {
		t.Errorf("duration = %v", e.Duration)
	}
}

func TestParseMalformedRequestLineKept(t *testing.T) {
	e, err := Parse(`1.2.3.4 - - [01/Jan/2026:00:00:00 +0000] "garbage" 400 0`)
	if err != nil {
		t.Fatal(err)
	}
	if e.Method != "-" || e.Path != "garbage" {
		t.Errorf("got method %q path %q", e.Method, e.Path)
	}
}

func TestParseErrors(t *testing.T) {
	cases := map[string]string{
		"no timestamp":  `1.2.3.4 - - "GET / HTTP/1.1" 200 1`,
		"bad timestamp": `1.2.3.4 - - [yesterday] "GET / HTTP/1.1" 200 1`,
		"unterminated":  `1.2.3.4 - - [01/Jan/2026:00:00:00 +0000] "GET / HTTP/1.1 200 1`,
		"bad status":    `1.2.3.4 - - [01/Jan/2026:00:00:00 +0000] "GET / HTTP/1.1" 999 1`,
		"bad bytes":     `1.2.3.4 - - [01/Jan/2026:00:00:00 +0000] "GET / HTTP/1.1" 200 lots`,
		"missing bytes": `1.2.3.4 - - [01/Jan/2026:00:00:00 +0000] "GET / HTTP/1.1" 200`,
		"bad duration":  `1.2.3.4 - - [01/Jan/2026:00:00:00 +0000] "GET / HTTP/1.1" 200 1 "-" "-" fast`,
		"trailing":      `1.2.3.4 - - [01/Jan/2026:00:00:00 +0000] "GET / HTTP/1.1" 200 1 "-" "-" 0.1 extra`,
		"too short":     `1.2.3.4 -`,
	}
	for name, line := range cases {
		t.Run(name, func(t *testing.T) {
			_, err := Parse(line)
			var pe *ParseError
			if !errors.As(err, &pe) {
				t.Fatalf("want *ParseError, got %v", err)
			}
		})
	}
}

func TestParseEmpty(t *testing.T) {
	for _, l := range []string{"", "   ", "\r\n"} {
		if _, err := Parse(l); !errors.Is(err, ErrEmpty) {
			t.Errorf("Parse(%q) = %v, want ErrEmpty", l, err)
		}
	}
}

func BenchmarkParse(b *testing.B) {
	line := `203.0.113.5 - - [12/Mar/2026:09:00:02 +0000] "GET /static/app.js HTTP/1.1" 200 48211 "http://localhost/" "Mozilla/5.0 (X11; Linux x86_64)" 0.004`
	for i := 0; i < b.N; i++ {
		if _, err := Parse(line); err != nil {
			b.Fatal(err)
		}
	}
}

// FuzzParse checks that Parse never panics on arbitrary input.
func FuzzParse(f *testing.F) {
	f.Add(`127.0.0.1 - frank [10/Oct/2000:13:55:36 -0700] "GET / HTTP/1.0" 200 2326`)
	f.Add(`x - - [ "\`)
	f.Fuzz(func(t *testing.T, s string) { _, _ = Parse(s) })
}
