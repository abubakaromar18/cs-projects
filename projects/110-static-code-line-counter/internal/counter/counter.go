// Package counter classifies each line of a source file as blank, comment
// or code.
//
// The classifier is a small finite-state machine that scans a line one byte
// at a time. Its state survives across lines, because block comments and
// some string literals (Go raw strings, JS template literals) may span many
// lines. The rules mirror the conventions used by cloc:
//
//   - a line containing only whitespace is blank (even inside a comment);
//   - a line with any non-whitespace character outside a comment is code;
//   - any other line is a comment.
package counter

import (
	"bufio"
	"bytes"
	"io"
	"strings"

	"github.com/abubakaromar18/cs-projects/projects/110-static-code-line-counter/internal/lang"
)

// Stats holds the line counts for one file or an aggregate of files.
type Stats struct {
	Blank   int `json:"blank"`
	Comment int `json:"comment"`
	Code    int `json:"code"`
}

// Total is the number of physical lines.
func (s Stats) Total() int { return s.Blank + s.Comment + s.Code }

// Add accumulates o into s.
func (s *Stats) Add(o Stats) {
	s.Blank += o.Blank
	s.Comment += o.Comment
	s.Code += o.Code
}

// state is the scanner state carried between lines.
type state struct {
	block *lang.Block // current block comment, nil when not in one
	depth int         // nesting depth for languages with nested comments
	quote *lang.Quote // current string literal, nil when not in one
}

// Count reads r to EOF and classifies every line using l's syntax.
func Count(r io.Reader, l *lang.Language) (Stats, error) {
	var s Stats
	var st state
	sc := bufio.NewScanner(r)
	sc.Buffer(make([]byte, 64*1024), 16*1024*1024) // allow very long lines
	for sc.Scan() {
		switch classify(sc.Bytes(), l, &st) {
		case blank:
			s.Blank++
		case comment:
			s.Comment++
		default:
			s.Code++
		}
	}
	return s, sc.Err()
}

// CountBytes is a convenience wrapper for in-memory content.
func CountBytes(b []byte, l *lang.Language) Stats {
	s, _ := Count(bytes.NewReader(b), l) // a bytes.Reader never fails
	return s
}

type kind int

const (
	blank kind = iota
	comment
	code
)

// classify scans one line, updating st, and reports the line's kind.
func classify(line []byte, l *lang.Language, st *state) kind {
	line = bytes.TrimRight(line, "\r") // tolerate CRLF files
	if len(bytes.TrimSpace(line)) == 0 {
		return blank
	}
	s := string(line)
	hasCode, hasComment := false, false

	i := 0
scan:
	for i < len(s) {
		rest := s[i:]

		// 1. Inside a block comment: look for its end (or a nested start).
		if st.block != nil {
			hasComment = true
			switch {
			case l.NestedBlocks && strings.HasPrefix(rest, st.block.Open):
				st.depth++
				i += len(st.block.Open)
			case strings.HasPrefix(rest, st.block.Close):
				st.depth--
				i += len(st.block.Close)
				if st.depth == 0 {
					st.block = nil
				}
			default:
				i++
			}
			continue
		}

		// 2. Inside a string literal: everything is code until it closes.
		if st.quote != nil {
			hasCode = true
			if st.quote.Escapes && s[i] == '\\' {
				i += 2
				continue
			}
			if strings.HasPrefix(rest, st.quote.Close) {
				i += len(st.quote.Close)
				st.quote = nil
				continue
			}
			i++
			continue
		}

		// 3. Normal context.
		if s[i] == ' ' || s[i] == '\t' {
			i++
			continue
		}
		// Block comments are checked first so that longer openers win:
		// Lua's --[[ over --, Julia's #= over #, Python's """ over ".
		for bi := range l.BlockComments {
			b := &l.BlockComments[bi]
			if strings.HasPrefix(rest, b.Open) {
				st.block, st.depth = b, 1
				hasComment = true
				i += len(b.Open)
				continue scan
			}
		}
		for _, lc := range l.LineComments {
			if strings.HasPrefix(rest, lc) {
				hasComment = true
				break scan // the rest of the line is a comment
			}
		}
		for qi := range l.Quotes {
			q := &l.Quotes[qi]
			if strings.HasPrefix(rest, q.Open) {
				st.quote = q
				hasCode = true
				i += len(q.Open)
				continue scan
			}
		}
		hasCode = true
		i++
	}

	// A single-line string that was never closed ends with the line; this
	// keeps one malformed line from swallowing the rest of the file.
	if st.quote != nil && !st.quote.Multiline {
		st.quote = nil
	}

	switch {
	case hasCode:
		return code
	case hasComment:
		return comment
	default:
		return code
	}
}
