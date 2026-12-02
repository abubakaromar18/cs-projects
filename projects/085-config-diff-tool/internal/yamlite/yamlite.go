// Package yamlite is a small, dependency-free parser for the subset of YAML
// that real-world configuration files actually use.
//
// Supported:
//   - block mappings and block sequences, nested by indentation
//   - "- key: value" sequence items that start an inline mapping
//   - flow collections: [a, b, c] and {k: v, k2: v2} (nestable)
//   - plain, 'single-quoted' and "double-quoted" scalars
//   - literal (|) and folded (>) block scalars, with optional chomping (- / +)
//   - comments (# ...), a leading "---" document marker, a trailing "..."
//   - core-schema resolution: null/~, true/false, integers (incl. 0x/0o),
//     floats, .inf/.nan
//
// Not supported (rejected with an error rather than silently misread):
// anchors/aliases, tags, multiple documents, complex (?) keys, tab indentation.
//
// The parser produces the same value shapes as encoding/json does when
// decoding into an `any`: map[string]any, []any, string, float64, bool, nil.
// That shared shape is what lets the differ compare a YAML file against a
// JSON file "semantically".
package yamlite

import (
	"fmt"
	"math"
	"strconv"
	"strings"
)

// Error reports a parse failure at a 1-based line number.
type Error struct {
	Line int
	Msg  string
}

func (e *Error) Error() string { return fmt.Sprintf("yaml: line %d: %s", e.Line, e.Msg) }

// line is one physical source line after comment stripping.
type line struct {
	num    int    // 1-based line number in the source
	indent int    // count of leading spaces
	text   string // content with indentation and trailing comment removed
	raw    string // the original line (needed for block scalars)
	blank  bool   // empty or comment-only
}

type parser struct {
	lines []line
	pos   int
}

// Parse decodes a single YAML document. An empty document yields nil.
func Parse(src []byte) (any, error) {
	lines, err := splitLines(string(src))
	if err != nil {
		return nil, err
	}
	p := &parser{lines: lines}
	p.skipBlank()
	if p.eof() {
		return nil, nil
	}
	first := p.cur()
	v, err := p.parseBlock(first.indent)
	if err != nil {
		return nil, err
	}
	p.skipBlank()
	if !p.eof() {
		return nil, p.errf(p.cur(), "unexpected content %q (bad indentation?)", p.cur().text)
	}
	return v, nil
}

// splitLines tokenises the source into lines, strips comments, and handles
// document markers.
func splitLines(src string) ([]line, error) {
	src = strings.ReplaceAll(src, "\r\n", "\n")
	src = strings.TrimPrefix(src, "\ufeff") // UTF-8 BOM
	var out []line
	seenContent := false
	for i, raw := range strings.Split(src, "\n") {
		n := i + 1
		indent := 0
		for indent < len(raw) && raw[indent] == ' ' {
			indent++
		}
		rest := raw[indent:]
		if strings.HasPrefix(rest, "\t") {
			return nil, &Error{n, "tabs are not allowed for indentation"}
		}
		text := strings.TrimRight(stripComment(rest), " \t")
		if indent == 0 && (text == "---" || strings.HasPrefix(text, "--- ")) {
			if seenContent {
				return nil, &Error{n, "multiple documents are not supported"}
			}
			text = strings.TrimSpace(strings.TrimPrefix(text, "---"))
			if text == "" {
				out = append(out, line{num: n, raw: raw, blank: true})
				continue
			}
		}
		if indent == 0 && text == "..." {
			break // explicit end of document
		}
		if strings.HasPrefix(text, "%") && indent == 0 && !seenContent {
			out = append(out, line{num: n, raw: raw, blank: true}) // %YAML directive
			continue
		}
		l := line{num: n, indent: indent, text: text, raw: raw, blank: text == ""}
		if !l.blank {
			seenContent = true
		}
		out = append(out, l)
	}
	return out, nil
}

// stripComment removes a trailing "# comment". A '#' only starts a comment
// at the beginning of the text or after whitespace, and never inside quotes.
func stripComment(s string) string {
	inSingle, inDouble := false, false
	for i := 0; i < len(s); i++ {
		c := s[i]
		switch {
		case inDouble:
			if c == '\\' {
				i++
			} else if c == '"' {
				inDouble = false
			}
		case inSingle:
			if c == '\'' {
				inSingle = false
			}
		case c == '"':
			inDouble = true
		case c == '\'':
			inSingle = true
		case c == '#' && (i == 0 || s[i-1] == ' ' || s[i-1] == '\t'):
			return s[:i]
		}
	}
	return s
}

func (p *parser) eof() bool  { return p.pos >= len(p.lines) }
func (p *parser) cur() *line { return &p.lines[p.pos] }

func (p *parser) skipBlank() {
	for !p.eof() && p.cur().blank {
		p.pos++
	}
}

func (p *parser) errf(l *line, format string, args ...any) error {
	return &Error{l.num, fmt.Sprintf(format, args...)}
}

// parseBlock parses the node starting at the current line, whose indentation
// must equal indent. It decides between a sequence, a mapping or a scalar.
func (p *parser) parseBlock(indent int) (any, error) {
	p.skipBlank()
	l := p.cur()
	if l.indent != indent {
		return nil, p.errf(l, "expected indentation %d, got %d", indent, l.indent)
	}
	if isSeqItem(l.text) {
		return p.parseSequence(indent)
	}
	if _, _, ok := splitKey(l.text); ok {
		return p.parseMapping(indent)
	}
	// A lone scalar (possibly a multi-line flow collection is not supported).
	p.pos++
	return parseInline(l.text, l.num)
}

func isSeqItem(text string) bool { return text == "-" || strings.HasPrefix(text, "- ") }

// parseSequence reads consecutive "- item" lines at exactly this indent.
func (p *parser) parseSequence(indent int) (any, error) {
	items := []any{}
	for {
		p.skipBlank()
		if p.eof() {
			break
		}
		l := p.cur()
		if l.indent < indent {
			break
		}
		if l.indent > indent {
			return nil, p.errf(l, "unexpected indentation inside sequence")
		}
		if !isSeqItem(l.text) {
			break // e.g. "key:\n- a\nnext: b" — the sequence has ended
		}
		rest := strings.TrimLeft(strings.TrimPrefix(l.text, "-"), " ")
		if rest == "" {
			// "-" alone: the item is the nested block on the following lines.
			p.pos++
			v, err := p.parseNested(indent, false)
			if err != nil {
				return nil, err
			}
			items = append(items, v)
			continue
		}
		// "- something": rewrite this line in place as if "something" began
		// on its own line at the column where it actually sits. That makes
		// "- name: x\n  port: 1" parse as a mapping with two keys, and
		// "- - a" as a nested sequence, with no special cases.
		offset := len(l.text) - len(rest)
		l.indent += offset
		l.text = rest
		if _, _, isKey := splitKey(rest); isKey || isSeqItem(rest) {
			v, err := p.parseBlock(l.indent)
			if err != nil {
				return nil, err
			}
			items = append(items, v)
			continue
		}
		v, err := p.scalarValue(l, rest, indent)
		if err != nil {
			return nil, err
		}
		items = append(items, v)
	}
	return items, nil
}

// parseMapping reads consecutive "key: value" lines at exactly this indent.
func (p *parser) parseMapping(indent int) (any, error) {
	m := map[string]any{}
	for {
		p.skipBlank()
		if p.eof() {
			break
		}
		l := p.cur()
		if l.indent < indent {
			break
		}
		if l.indent > indent {
			return nil, p.errf(l, "unexpected indentation inside mapping")
		}
		if isSeqItem(l.text) {
			break // a sequence item at this indent belongs to an outer node
		}
		key, rest, ok := splitKey(l.text)
		if !ok {
			return nil, p.errf(l, "expected \"key: value\", got %q", l.text)
		}
		if _, dup := m[key]; dup {
			return nil, p.errf(l, "duplicate key %q", key)
		}
		if rest == "" {
			p.pos++
			// YAML lets a block sequence sit at the same indent as its key.
			v, err := p.parseNested(indent, true)
			if err != nil {
				return nil, err
			}
			m[key] = v
			continue
		}
		v, err := p.scalarValue(l, rest, indent)
		if err != nil {
			return nil, err
		}
		m[key] = v
	}
	return m, nil
}

// parseNested parses the child block after a "key:" or "-" with no inline
// value. If there is no deeper-indented content the value is null.
func (p *parser) parseNested(parentIndent int, allowSameIndentSeq bool) (any, error) {
	p.skipBlank()
	if p.eof() {
		return nil, nil
	}
	l := p.cur()
	if l.indent > parentIndent {
		return p.parseBlock(l.indent)
	}
	if allowSameIndentSeq && l.indent == parentIndent && isSeqItem(l.text) {
		return p.parseSequence(l.indent)
	}
	return nil, nil
}

// scalarValue handles an inline value on the current line, including the
// block-scalar indicators | and >, which consume following lines.
func (p *parser) scalarValue(l *line, rest string, parentIndent int) (any, error) {
	if strings.HasPrefix(rest, "|") || strings.HasPrefix(rest, ">") {
		if s, ok := p.blockScalar(rest, parentIndent); ok {
			return s, nil
		}
	}
	if strings.HasPrefix(rest, "&") || strings.HasPrefix(rest, "*") {
		return nil, p.errf(l, "anchors and aliases are not supported")
	}
	if strings.HasPrefix(rest, "!") {
		return nil, p.errf(l, "tags are not supported")
	}
	p.pos++
	return parseInline(rest, l.num)
}

// blockScalar reads a literal (|) or folded (>) scalar. The header may carry
// a chomping indicator: "-" strips the final newline, "+" keeps all trailing
// newlines, default ("clip") keeps exactly one.
func (p *parser) blockScalar(header string, parentIndent int) (string, bool) {
	style := header[0]
	chomp := byte(0)
	for _, c := range []byte(strings.TrimSpace(header[1:])) {
		switch {
		case c == '-' || c == '+':
			chomp = c
		case c >= '1' && c <= '9':
			// explicit indentation indicators are accepted but auto-detected
		default:
			return "", false // not actually a block scalar header
		}
	}
	p.pos++
	// Collect raw lines (blank ones included) that are indented deeper.
	var body []string
	blockIndent := -1
	for !p.eof() {
		l := p.cur()
		if !l.blank || strings.TrimSpace(l.raw) != "" {
			ind := len(l.raw) - len(strings.TrimLeft(l.raw, " "))
			if strings.TrimSpace(l.raw) != "" && ind <= parentIndent {
				break
			}
			if blockIndent < 0 && strings.TrimSpace(l.raw) != "" {
				blockIndent = ind
			}
		}
		if blockIndent >= 0 && len(l.raw) >= blockIndent {
			body = append(body, l.raw[blockIndent:])
		} else {
			body = append(body, strings.TrimLeft(l.raw, " "))
		}
		p.pos++
	}
	// Trailing blank lines are subject to chomping, not content.
	trailing := 0
	for len(body) > 0 && strings.TrimSpace(body[len(body)-1]) == "" {
		body = body[:len(body)-1]
		trailing++
	}
	var text string
	if style == '|' {
		text = strings.Join(body, "\n")
	} else {
		text = fold(body)
	}
	switch chomp {
	case '-':
	case '+':
		text += strings.Repeat("\n", trailing+1)
	default:
		if len(body) > 0 {
			text += "\n"
		}
	}
	return text, true
}

// fold joins lines with spaces, keeping blank lines as paragraph breaks and
// keeping "more-indented" lines verbatim, per YAML folding rules.
func fold(lines []string) string {
	var b strings.Builder
	for i, ln := range lines {
		if i > 0 {
			prev := lines[i-1]
			switch {
			case ln == "":
				b.WriteString("\n") // each blank line is one line break
			case prev == "":
				// the break was already written by the blank line
			case strings.HasPrefix(ln, " ") || strings.HasPrefix(prev, " "):
				b.WriteString("\n")
			default:
				b.WriteString(" ")
			}
		}
		b.WriteString(ln)
	}
	return b.String()
}

// splitKey splits "key: value" at the first ": " (or trailing ":") that is
// outside quotes and brackets. It reports ok=false if text is not a mapping
// entry.
func splitKey(text string) (key, rest string, ok bool) {
	if text == "" || text[0] == '[' || text[0] == '{' || text[0] == '?' {
		return "", "", false
	}
	inSingle, inDouble := false, false
	for i := 0; i < len(text); i++ {
		c := text[i]
		switch {
		case inDouble:
			if c == '\\' {
				i++
			} else if c == '"' {
				inDouble = false
			}
		case inSingle:
			if c == '\'' {
				inSingle = false
			}
		case c == '"' && i == 0:
			inDouble = true
		case c == '\'' && i == 0:
			inSingle = true
		case c == ':' && (i+1 == len(text) || text[i+1] == ' '):
			rawKey := strings.TrimSpace(text[:i])
			k, err := unquoteKey(rawKey)
			if err != nil {
				return "", "", false
			}
			return k, strings.TrimSpace(text[i+1:]), true
		}
	}
	return "", "", false
}

func unquoteKey(k string) (string, error) {
	if len(k) >= 2 && (k[0] == '"' || k[0] == '\'') {
		v, err := parseQuoted(k)
		return v, err
	}
	return k, nil
}

// parseInline parses a scalar or a flow collection that fits on one line.
func parseInline(s string, lineNum int) (any, error) {
	fp := &flowParser{s: s, line: lineNum}
	v, err := fp.value(false)
	if err != nil {
		return nil, err
	}
	fp.ws()
	if fp.i != len(fp.s) {
		return nil, &Error{lineNum, fmt.Sprintf("unexpected trailing text %q", fp.s[fp.i:])}
	}
	return v, nil
}

// flowParser is a tiny recursive-descent parser for [..] and {..}.
type flowParser struct {
	s    string
	i    int
	line int
}

func (f *flowParser) ws() {
	for f.i < len(f.s) && (f.s[f.i] == ' ' || f.s[f.i] == '\t') {
		f.i++
	}
}

func (f *flowParser) fail(msg string) error { return &Error{f.line, msg} }

// value parses one node. inFlow is true inside brackets, where ',' ']' '}'
// terminate plain scalars.
func (f *flowParser) value(inFlow bool) (any, error) {
	f.ws()
	if f.i >= len(f.s) {
		return nil, nil
	}
	switch f.s[f.i] {
	case '[':
		return f.seq()
	case '{':
		return f.mapping()
	case '"', '\'':
		return f.quoted()
	}
	start := f.i
	for f.i < len(f.s) {
		c := f.s[f.i]
		if inFlow && (c == ',' || c == ']' || c == '}') {
			break
		}
		if inFlow && c == ':' && (f.i+1 == len(f.s) || f.s[f.i+1] == ' ') {
			break
		}
		f.i++
	}
	return resolve(strings.TrimSpace(f.s[start:f.i])), nil
}

func (f *flowParser) quoted() (any, error) {
	q := f.s[f.i]
	j := f.i + 1
	for j < len(f.s) {
		if q == '"' && f.s[j] == '\\' {
			j += 2
			continue
		}
		if f.s[j] == q {
			if q == '\'' && j+1 < len(f.s) && f.s[j+1] == '\'' {
				j += 2 // '' is an escaped single quote
				continue
			}
			break
		}
		j++
	}
	if j >= len(f.s) {
		return nil, f.fail("unterminated quoted string")
	}
	v, err := parseQuoted(f.s[f.i : j+1])
	if err != nil {
		return nil, f.fail(err.Error())
	}
	f.i = j + 1
	return v, nil
}

func (f *flowParser) seq() (any, error) {
	f.i++ // [
	items := []any{}
	for {
		f.ws()
		if f.i >= len(f.s) {
			return nil, f.fail("unterminated flow sequence")
		}
		if f.s[f.i] == ']' {
			f.i++
			return items, nil
		}
		v, err := f.value(true)
		if err != nil {
			return nil, err
		}
		items = append(items, v)
		f.ws()
		if f.i < len(f.s) && f.s[f.i] == ',' {
			f.i++
		} else if f.i < len(f.s) && f.s[f.i] != ']' {
			return nil, f.fail("expected ',' or ']' in flow sequence")
		}
	}
}

func (f *flowParser) mapping() (any, error) {
	f.i++ // {
	m := map[string]any{}
	for {
		f.ws()
		if f.i >= len(f.s) {
			return nil, f.fail("unterminated flow mapping")
		}
		if f.s[f.i] == '}' {
			f.i++
			return m, nil
		}
		k, err := f.value(true)
		if err != nil {
			return nil, err
		}
		f.ws()
		var v any
		if f.i < len(f.s) && f.s[f.i] == ':' {
			f.i++
			if v, err = f.value(true); err != nil {
				return nil, err
			}
		}
		key := scalarString(k)
		if _, dup := m[key]; dup {
			return nil, f.fail(fmt.Sprintf("duplicate key %q", key))
		}
		m[key] = v
		f.ws()
		if f.i < len(f.s) && f.s[f.i] == ',' {
			f.i++
		} else if f.i < len(f.s) && f.s[f.i] != '}' {
			return nil, f.fail("expected ',' or '}' in flow mapping")
		}
	}
}

// scalarString renders a resolved scalar back to text, for use as a key.
func scalarString(v any) string {
	switch t := v.(type) {
	case nil:
		return "null"
	case string:
		return t
	case bool:
		return strconv.FormatBool(t)
	case float64:
		return strconv.FormatFloat(t, 'f', -1, 64)
	default:
		return fmt.Sprint(t)
	}
}

// parseQuoted decodes a single- or double-quoted YAML string.
func parseQuoted(s string) (string, error) {
	if s[0] == '\'' {
		return strings.ReplaceAll(s[1:len(s)-1], "''", "'"), nil
	}
	// YAML double-quoted escapes are a superset of Go's for common cases.
	v, err := strconv.Unquote(s)
	if err != nil {
		return "", fmt.Errorf("invalid double-quoted string %s", s)
	}
	return v, nil
}

// resolve applies the YAML 1.2 core schema to a plain (unquoted) scalar.
func resolve(s string) any {
	switch s {
	case "", "~", "null", "Null", "NULL":
		return nil
	case "true", "True", "TRUE":
		return true
	case "false", "False", "FALSE":
		return false
	case ".inf", ".Inf", ".INF", "+.inf", "+.Inf", "+.INF":
		return math.Inf(1)
	case "-.inf", "-.Inf", "-.INF":
		return math.Inf(-1)
	case ".nan", ".NaN", ".NAN":
		return math.NaN()
	}
	if looksNumeric(s) {
		if strings.HasPrefix(s, "0x") || strings.HasPrefix(s, "0o") {
			if n, err := strconv.ParseInt(s, 0, 64); err == nil {
				return float64(n)
			}
		} else if f, err := strconv.ParseFloat(s, 64); err == nil {
			return f
		}
	}
	return s
}

// looksNumeric guards ParseFloat, which would otherwise accept strings like
// "Inf", "NaN" or "1_000" that YAML treats as plain strings.
func looksNumeric(s string) bool {
	if s == "" {
		return false
	}
	i := 0
	if s[0] == '-' || s[0] == '+' {
		i++
	}
	if i >= len(s) {
		return false
	}
	if strings.HasPrefix(s[i:], "0x") || strings.HasPrefix(s[i:], "0o") {
		return i == 0 && len(s) > 2
	}
	digits := false
	for ; i < len(s); i++ {
		c := s[i]
		switch {
		case c >= '0' && c <= '9':
			digits = true
		case c == '.' || c == 'e' || c == 'E' || c == '-' || c == '+':
		default:
			return false
		}
	}
	return digits
}
