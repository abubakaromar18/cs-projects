// Package lexer turns Monkey source text into a stream of tokens.
//
// The lexer is a hand-written scanner that works over runes, so string
// literals and identifiers may contain Unicode characters.
package lexer

import (
	"strings"
	"unicode"

	"github.com/abubakaromar18/cs-projects/projects/140-tree-walking-interpreter/token"
)

// Lexer holds scanning state over an input string.
type Lexer struct {
	input []rune
	pos   int  // index of ch
	next  int  // index of the rune after ch
	ch    rune // current rune, 0 at EOF
	line  int
	col   int
}

// New creates a lexer positioned at the first rune of input.
func New(input string) *Lexer {
	l := &Lexer{input: []rune(input), line: 1}
	l.readChar()
	return l
}

func (l *Lexer) readChar() {
	if l.ch == '\n' {
		l.line++
		l.col = 0
	}
	if l.next >= len(l.input) {
		l.ch = 0
	} else {
		l.ch = l.input[l.next]
	}
	l.pos = l.next
	l.next++
	l.col++
}

func (l *Lexer) peekChar() rune {
	if l.next >= len(l.input) {
		return 0
	}
	return l.input[l.next]
}

// NextToken returns the next token in the input, or EOF when exhausted.
func (l *Lexer) NextToken() token.Token {
	l.skipWhitespaceAndComments()
	pos := token.Position{Line: l.line, Column: l.col}
	mk := func(t token.Type, lit string) token.Token {
		return token.Token{Type: t, Literal: lit, Pos: pos}
	}

	// two-character operators first
	two := func(second rune, both, single token.Type) token.Token {
		if l.peekChar() == second {
			first := l.ch
			l.readChar()
			l.readChar()
			return mk(both, string([]rune{first, second}))
		}
		ch := l.ch
		l.readChar()
		return mk(single, string(ch))
	}

	switch l.ch {
	case '=':
		return two('=', token.EQ, token.ASSIGN)
	case '!':
		return two('=', token.NOT_EQ, token.BANG)
	case '<':
		return two('=', token.LE, token.LT)
	case '>':
		return two('=', token.GE, token.GT)
	case '&':
		return two('&', token.AND, token.ILLEGAL)
	case '|':
		return two('|', token.OR, token.ILLEGAL)
	case '"':
		lit, ok := l.readString()
		if !ok {
			return mk(token.ILLEGAL, "unterminated string")
		}
		return mk(token.STRING, lit)
	case 0:
		return mk(token.EOF, "")
	}

	if single, ok := singleCharTokens[l.ch]; ok {
		ch := l.ch
		l.readChar()
		return mk(single, string(ch))
	}
	if isLetter(l.ch) {
		ident := l.readWhile(func(r rune) bool { return isLetter(r) || unicode.IsDigit(r) })
		return mk(token.LookupIdent(ident), ident)
	}
	if isDigit(l.ch) {
		return mk(token.INT, l.readWhile(isDigit))
	}
	ch := l.ch
	l.readChar()
	return mk(token.ILLEGAL, string(ch))
}

var singleCharTokens = map[rune]token.Type{
	'+': token.PLUS, '-': token.MINUS, '*': token.ASTERISK, '/': token.SLASH,
	'%': token.PERCENT, ',': token.COMMA, ';': token.SEMICOLON, ':': token.COLON,
	'(': token.LPAREN, ')': token.RPAREN, '{': token.LBRACE, '}': token.RBRACE,
	'[': token.LBRACKET, ']': token.RBRACKET,
}

// skipWhitespaceAndComments consumes spaces and '//' line comments.
func (l *Lexer) skipWhitespaceAndComments() {
	for {
		for unicode.IsSpace(l.ch) {
			l.readChar()
		}
		if l.ch == '/' && l.peekChar() == '/' {
			for l.ch != '\n' && l.ch != 0 {
				l.readChar()
			}
			continue
		}
		return
	}
}

func (l *Lexer) readWhile(pred func(rune) bool) string {
	start := l.pos
	for l.ch != 0 && pred(l.ch) {
		l.readChar()
	}
	return string(l.input[start:l.pos])
}

// readString reads a double-quoted string, handling \n, \t, \" and \\ escapes.
func (l *Lexer) readString() (string, bool) {
	var b strings.Builder
	l.readChar() // opening quote
	for {
		switch l.ch {
		case 0:
			return b.String(), false
		case '"':
			l.readChar()
			return b.String(), true
		case '\\':
			l.readChar()
			switch l.ch {
			case 'n':
				b.WriteRune('\n')
			case 't':
				b.WriteRune('\t')
			case '"':
				b.WriteRune('"')
			case '\\':
				b.WriteRune('\\')
			case 0:
				return b.String(), false
			default:
				b.WriteRune('\\')
				b.WriteRune(l.ch)
			}
		default:
			b.WriteRune(l.ch)
		}
		l.readChar()
	}
}

func isLetter(r rune) bool { return unicode.IsLetter(r) || r == '_' }
func isDigit(r rune) bool  { return '0' <= r && r <= '9' }
