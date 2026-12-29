// Package token defines the lexical tokens of the Monkey language.
package token

import "fmt"

// Type identifies the kind of a token.
type Type string

// Position records where a token starts in the source, for error messages.
type Position struct {
	Line   int
	Column int
}

func (p Position) String() string { return fmt.Sprintf("%d:%d", p.Line, p.Column) }

// Token is a single lexeme together with its type and location.
type Token struct {
	Type    Type
	Literal string
	Pos     Position
}

const (
	ILLEGAL Type = "ILLEGAL"
	EOF     Type = "EOF"

	// Identifiers and literals.
	IDENT  Type = "IDENT"
	INT    Type = "INT"
	STRING Type = "STRING"

	// Operators.
	ASSIGN   Type = "="
	PLUS     Type = "+"
	MINUS    Type = "-"
	BANG     Type = "!"
	ASTERISK Type = "*"
	SLASH    Type = "/"
	PERCENT  Type = "%"
	LT       Type = "<"
	GT       Type = ">"
	LE       Type = "<="
	GE       Type = ">="
	EQ       Type = "=="
	NOT_EQ   Type = "!="
	AND      Type = "&&"
	OR       Type = "||"

	// Delimiters.
	COMMA     Type = ","
	SEMICOLON Type = ";"
	COLON     Type = ":"
	LPAREN    Type = "("
	RPAREN    Type = ")"
	LBRACE    Type = "{"
	RBRACE    Type = "}"
	LBRACKET  Type = "["
	RBRACKET  Type = "]"

	// Keywords.
	FUNCTION Type = "FUNCTION"
	LET      Type = "LET"
	TRUE     Type = "TRUE"
	FALSE    Type = "FALSE"
	IF       Type = "IF"
	ELSE     Type = "ELSE"
	RETURN   Type = "RETURN"
	WHILE    Type = "WHILE"
	NULL     Type = "NULL"
)

var keywords = map[string]Type{
	"fn":     FUNCTION,
	"let":    LET,
	"true":   TRUE,
	"false":  FALSE,
	"if":     IF,
	"else":   ELSE,
	"return": RETURN,
	"while":  WHILE,
	"null":   NULL,
}

// LookupIdent classifies an identifier as a keyword or a user identifier.
func LookupIdent(ident string) Type {
	if tok, ok := keywords[ident]; ok {
		return tok
	}
	return IDENT
}
