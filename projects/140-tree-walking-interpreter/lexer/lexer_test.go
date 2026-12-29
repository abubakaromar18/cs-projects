package lexer

import (
	"testing"

	"github.com/abubakaromar18/cs-projects/projects/140-tree-walking-interpreter/token"
)

func TestNextToken(t *testing.T) {
	input := `let five = 5;
let add = fn(x, y) { x + y; }; // comment
!-/*%<> <= >= == != && ||
if (5 < 10) { return true; } else { return false; }
"hello\n\"world\"" [1, 2]; {"k": null} while héllo_1`

	want := []struct {
		typ token.Type
		lit string
	}{
		{token.LET, "let"}, {token.IDENT, "five"}, {token.ASSIGN, "="}, {token.INT, "5"}, {token.SEMICOLON, ";"},
		{token.LET, "let"}, {token.IDENT, "add"}, {token.ASSIGN, "="}, {token.FUNCTION, "fn"},
		{token.LPAREN, "("}, {token.IDENT, "x"}, {token.COMMA, ","}, {token.IDENT, "y"}, {token.RPAREN, ")"},
		{token.LBRACE, "{"}, {token.IDENT, "x"}, {token.PLUS, "+"}, {token.IDENT, "y"}, {token.SEMICOLON, ";"},
		{token.RBRACE, "}"}, {token.SEMICOLON, ";"},
		{token.BANG, "!"}, {token.MINUS, "-"}, {token.SLASH, "/"}, {token.ASTERISK, "*"}, {token.PERCENT, "%"},
		{token.LT, "<"}, {token.GT, ">"}, {token.LE, "<="}, {token.GE, ">="}, {token.EQ, "=="}, {token.NOT_EQ, "!="},
		{token.AND, "&&"}, {token.OR, "||"},
		{token.IF, "if"}, {token.LPAREN, "("}, {token.INT, "5"}, {token.LT, "<"}, {token.INT, "10"}, {token.RPAREN, ")"},
		{token.LBRACE, "{"}, {token.RETURN, "return"}, {token.TRUE, "true"}, {token.SEMICOLON, ";"}, {token.RBRACE, "}"},
		{token.ELSE, "else"}, {token.LBRACE, "{"}, {token.RETURN, "return"}, {token.FALSE, "false"}, {token.SEMICOLON, ";"}, {token.RBRACE, "}"},
		{token.STRING, "hello\n\"world\""}, {token.LBRACKET, "["}, {token.INT, "1"}, {token.COMMA, ","}, {token.INT, "2"},
		{token.RBRACKET, "]"}, {token.SEMICOLON, ";"},
		{token.LBRACE, "{"}, {token.STRING, "k"}, {token.COLON, ":"}, {token.NULL, "null"}, {token.RBRACE, "}"},
		{token.WHILE, "while"}, {token.IDENT, "héllo_1"},
		{token.EOF, ""},
	}

	l := New(input)
	for i, w := range want {
		tok := l.NextToken()
		if tok.Type != w.typ || tok.Literal != w.lit {
			t.Fatalf("token %d: got (%s %q), want (%s %q)", i, tok.Type, tok.Literal, w.typ, w.lit)
		}
	}
}

func TestPositions(t *testing.T) {
	l := New("let x\n  = 1")
	want := []token.Position{{Line: 1, Column: 1}, {Line: 1, Column: 5}, {Line: 2, Column: 3}, {Line: 2, Column: 5}}
	for i, w := range want {
		if got := l.NextToken().Pos; got != w {
			t.Errorf("token %d: pos %v, want %v", i, got, w)
		}
	}
}

func TestIllegal(t *testing.T) {
	for _, src := range []string{"@", "&", "|", `"unterminated`} {
		if tok := New(src).NextToken(); tok.Type != token.ILLEGAL {
			t.Errorf("%q: got %s, want ILLEGAL", src, tok.Type)
		}
	}
}
