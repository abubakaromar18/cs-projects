package lease

import (
	"bufio"
	"fmt"
	"io"
	"net/netip"
	"strings"
	"time"
)

// ISC dhcpd stores leases in a journal: every time a lease changes, a new
// "lease <ip> { ... }" block is appended, and the file is only compacted
// occasionally. So the same IP can appear many times, and the LAST block
// for an address is the authoritative one. ParseISC implements exactly that
// rule.
//
// Grammar (the subset we care about):
//
//	file      := { statement }
//	statement := "lease" IP "{" { lease-stmt } "}"
//	           | WORD { WORD } ( ";" | block )     -- ignored
//	block     := "{" { anything balanced } "}"
//	lease-stmt:= WORD { token } ";"
//
// Times look like "starts 4 2026/12/03 10:00:00;" (weekday, date, time,
// always UTC) or "ends never;" or, with db-time-format local,
// "ends epoch 1764756000; # Thu Dec 03 ...".

// token kinds produced by the lexer.
type tokKind int

const (
	tokWord tokKind = iota
	tokString
	tokLBrace
	tokRBrace
	tokSemi
	tokEOF
)

type token struct {
	kind tokKind
	text string
	line int
}

// lexer splits an ISC lease file into tokens. It understands '#' comments,
// double-quoted strings with backslash escapes, and the punctuation { } ;.
type lexer struct {
	r    *bufio.Reader
	line int
}

func newLexer(r io.Reader) *lexer { return &lexer{r: bufio.NewReader(r), line: 1} }

func (lx *lexer) next() (token, error) {
	for {
		c, err := lx.r.ReadByte()
		if err == io.EOF {
			return token{kind: tokEOF, line: lx.line}, nil
		}
		if err != nil {
			return token{}, err
		}
		switch {
		case c == '\n':
			lx.line++
		case c == ' ' || c == '\t' || c == '\r':
			// skip whitespace
		case c == '#':
			// comment until end of line
			if _, err := lx.r.ReadString('\n'); err != nil && err != io.EOF {
				return token{}, err
			}
			lx.line++
		case c == '{':
			return token{tokLBrace, "{", lx.line}, nil
		case c == '}':
			return token{tokRBrace, "}", lx.line}, nil
		case c == ';':
			return token{tokSemi, ";", lx.line}, nil
		case c == '"':
			return lx.readString()
		default:
			return lx.readWord(c)
		}
	}
}

func (lx *lexer) readString() (token, error) {
	start := lx.line
	var b strings.Builder
	for {
		c, err := lx.r.ReadByte()
		if err == io.EOF {
			return token{}, fmt.Errorf("line %d: unterminated string", start)
		}
		if err != nil {
			return token{}, err
		}
		switch c {
		case '"':
			return token{tokString, b.String(), start}, nil
		case '\\':
			// Keep escapes verbatim (e.g. octal "\001"); they only matter
			// for binary client identifiers, which we display as-is.
			n, err := lx.r.ReadByte()
			if err != nil {
				return token{}, fmt.Errorf("line %d: unterminated string", start)
			}
			b.WriteByte('\\')
			b.WriteByte(n)
		case '\n':
			lx.line++
			b.WriteByte(c)
		default:
			b.WriteByte(c)
		}
	}
}

func (lx *lexer) readWord(first byte) (token, error) {
	var b strings.Builder
	b.WriteByte(first)
	for {
		c, err := lx.r.ReadByte()
		if err == io.EOF {
			break
		}
		if err != nil {
			return token{}, err
		}
		if c == ' ' || c == '\t' || c == '\r' || c == '\n' || c == '{' || c == '}' || c == ';' || c == '"' || c == '#' {
			_ = lx.r.UnreadByte()
			break
		}
		b.WriteByte(c)
	}
	return token{tokWord, b.String(), lx.line}, nil
}

// iscParser is a small recursive-descent parser over the token stream.
type iscParser struct {
	lx   *lexer
	peek *token
}

func (p *iscParser) next() (token, error) {
	if p.peek != nil {
		t := *p.peek
		p.peek = nil
		return t, nil
	}
	return p.lx.next()
}

// ParseISC parses an ISC dhcpd.leases file. When the same address appears
// more than once, the last occurrence wins, and the result keeps the order
// in which each address was first seen.
func ParseISC(r io.Reader) ([]Lease, error) {
	p := &iscParser{lx: newLexer(r)}
	var order []netip.Addr
	byIP := map[netip.Addr]Lease{}

	for {
		t, err := p.next()
		if err != nil {
			return nil, err
		}
		switch t.kind {
		case tokEOF:
			out := make([]Lease, 0, len(order))
			for _, ip := range order {
				out = append(out, byIP[ip])
			}
			return out, nil
		case tokWord:
			if t.text == "lease" {
				l, err := p.parseLease(t.line)
				if err != nil {
					return nil, err
				}
				if _, seen := byIP[l.IP]; !seen {
					order = append(order, l.IP)
				}
				byIP[l.IP] = l
				continue
			}
			// Any other top-level statement (server-duid, failover peer,
			// host declarations, ...) is skipped.
			if err := p.skipStatement(); err != nil {
				return nil, err
			}
		default:
			return nil, fmt.Errorf("line %d: unexpected %q at top level", t.line, t.text)
		}
	}
}

// skipStatement consumes tokens up to and including the terminating ';' or
// a balanced { ... } block.
func (p *iscParser) skipStatement() error {
	for {
		t, err := p.next()
		if err != nil {
			return err
		}
		switch t.kind {
		case tokSemi:
			return nil
		case tokLBrace:
			return p.skipBlock(t.line)
		case tokRBrace:
			return fmt.Errorf("line %d: unexpected '}'", t.line)
		case tokEOF:
			return fmt.Errorf("line %d: unexpected end of file", t.line)
		}
	}
}

// skipBlock consumes a block whose '{' has already been read.
func (p *iscParser) skipBlock(start int) error {
	depth := 1
	for depth > 0 {
		t, err := p.next()
		if err != nil {
			return err
		}
		switch t.kind {
		case tokLBrace:
			depth++
		case tokRBrace:
			depth--
		case tokEOF:
			return fmt.Errorf("line %d: unclosed '{'", start)
		}
	}
	return nil
}

// parseLease parses "IP { stmt; stmt; ... }" after the "lease" keyword.
func (p *iscParser) parseLease(line int) (Lease, error) {
	ipTok, err := p.next()
	if err != nil {
		return Lease{}, err
	}
	ip, err := netip.ParseAddr(ipTok.text)
	if ipTok.kind != tokWord || err != nil {
		return Lease{}, fmt.Errorf("line %d: expected IP address after 'lease', got %q", ipTok.line, ipTok.text)
	}
	if t, err := p.next(); err != nil {
		return Lease{}, err
	} else if t.kind != tokLBrace {
		return Lease{}, fmt.Errorf("line %d: expected '{' after lease %s", t.line, ip)
	}

	l := Lease{IP: ip, State: StateUnknown, Source: string(FormatISC)}
	for {
		stmt, closed, err := p.readLeaseStatement(line)
		if err != nil {
			return Lease{}, err
		}
		if closed {
			return l, nil
		}
		if err := applyISC(&l, stmt); err != nil {
			return Lease{}, fmt.Errorf("lease %s: %w", ip, err)
		}
	}
}

// readLeaseStatement returns the tokens of one ';'-terminated statement
// inside a lease block, or closed=true when the block's '}' is reached.
// Nested blocks (e.g. "on commit { ... }") are skipped.
func (p *iscParser) readLeaseStatement(start int) (words []token, closed bool, err error) {
	for {
		t, err := p.next()
		if err != nil {
			return nil, false, err
		}
		switch t.kind {
		case tokRBrace:
			if len(words) > 0 {
				return nil, false, fmt.Errorf("line %d: missing ';' before '}'", t.line)
			}
			return nil, true, nil
		case tokSemi:
			if len(words) > 0 {
				return words, false, nil
			}
		case tokLBrace:
			if err := p.skipBlock(t.line); err != nil {
				return nil, false, err
			}
			words = nil
		case tokEOF:
			return nil, false, fmt.Errorf("line %d: lease block not closed", start)
		default:
			words = append(words, t)
		}
	}
}

// applyISC interprets one lease statement.
func applyISC(l *Lease, stmt []token) error {
	key := stmt[0].text
	args := stmt[1:]
	switch key {
	case "starts":
		t, err := parseISCTime(args)
		if err != nil {
			return fmt.Errorf("line %d: starts: %w", stmt[0].line, err)
		}
		l.Starts = t
	case "ends":
		t, err := parseISCTime(args)
		if err != nil {
			return fmt.Errorf("line %d: ends: %w", stmt[0].line, err)
		}
		l.Ends = t
	case "binding":
		// "binding state active"
		if len(args) == 2 && args[0].text == "state" {
			l.State = iscState(args[1].text)
		}
	case "hardware":
		// "hardware ethernet 00:11:22:33:44:55"
		if len(args) == 2 {
			l.MAC = NormalizeMAC(args[1].text)
		}
	case "client-hostname":
		if len(args) == 1 {
			l.Hostname = args[0].text
		}
	case "uid":
		if len(args) == 1 {
			l.ClientID = args[0].text
		}
	case "set":
		// "set vendor-class-identifier = "..."" — ignore except a hostname
		// fallback some configs record as ddns-hostname.
		if len(args) == 3 && args[0].text == "ddns-hostname" && l.Hostname == "" {
			l.Hostname = args[2].text
		}
	}
	// Unknown statements (cltt, tstp, next binding state, ...) are ignored.
	return nil
}

func iscState(s string) State {
	switch s {
	case "active":
		return StateActive
	case "free":
		return StateFree
	case "expired":
		return StateExpired
	case "released":
		return StateReleased
	case "abandoned":
		return StateAbandon
	case "backup":
		return StateBackup
	case "reserved":
		return StateReserved
	}
	return StateUnknown
}

// parseISCTime accepts the three spellings dhcpd uses:
//
//	4 2026/12/03 10:00:00   (weekday, date, time — UTC)
//	never
//	epoch 1764756000
func parseISCTime(args []token) (time.Time, error) {
	switch {
	case len(args) == 1 && args[0].text == "never":
		return time.Time{}, nil
	case len(args) == 2 && args[0].text == "epoch":
		var secs int64
		if _, err := fmt.Sscanf(args[1].text, "%d", &secs); err != nil {
			return time.Time{}, fmt.Errorf("bad epoch %q", args[1].text)
		}
		return time.Unix(secs, 0).UTC(), nil
	case len(args) == 3:
		t, err := time.Parse("2006/01/02 15:04:05", args[1].text+" "+args[2].text)
		if err != nil {
			return time.Time{}, fmt.Errorf("bad date %q", args[1].text+" "+args[2].text)
		}
		return t.UTC(), nil
	}
	parts := make([]string, len(args))
	for i, a := range args {
		parts[i] = a.text
	}
	return time.Time{}, fmt.Errorf("unrecognized time %q", strings.Join(parts, " "))
}
