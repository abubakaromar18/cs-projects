"""Lexical analysis: turn SQL text into a flat list of tokens.

The lexer is a hand-written scanner (a small deterministic finite automaton
expressed as code). It tracks line and column for every token so the parser
can produce precise error messages, and it strips whitespace and both
comment styles (``-- line`` and ``/* block */``).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto

from .errors import SQLSyntaxError


class TokenType(Enum):
    KEYWORD = auto()  # reserved word, value is upper-cased
    IDENT = auto()  # identifier (bare or quoted), value keeps its spelling
    NUMBER = auto()
    STRING = auto()  # value is the unescaped string contents
    OP = auto()  # operators: = <> < <= > >= + - * / % ||
    PUNCT = auto()  # ( ) , . ;
    EOF = auto()


#: Reserved words. Anything here cannot be used as a bare identifier
#: (quote it instead: ``"order"``). FIRST/LAST are deliberately *not*
#: reserved; the parser recognises them contextually after NULLS.
KEYWORDS = frozenset(
    """
    SELECT DISTINCT ALL FROM WHERE AS JOIN INNER LEFT RIGHT FULL OUTER CROSS
    ON USING GROUP BY HAVING ORDER ASC DESC LIMIT OFFSET AND OR NOT IN IS
    NULL BETWEEN LIKE TRUE FALSE CASE WHEN THEN ELSE END EXISTS NULLS
    """.split()
)

TWO_CHAR_OPS = ("<=", ">=", "<>", "!=", "||")
ONE_CHAR_OPS = "=<>+-*/%"
PUNCTUATION = "(),.;"


@dataclass(frozen=True)
class Token:
    type: TokenType
    value: str
    line: int
    col: int
    quoted: bool = False  # True for "quoted" / `quoted` identifiers

    def describe(self) -> str:
        """Human-friendly description used in error messages."""
        if self.type is TokenType.EOF:
            return "end of input"
        if self.type is TokenType.STRING:
            return f"string '{self.value}'"
        return repr(self.value)


class Lexer:
    def __init__(self, source: str):
        self.src = source
        self.i = 0
        self.line = 1
        self.col = 1

    # -- low-level cursor helpers -------------------------------------------------

    def _peek(self, k: int = 0) -> str:
        j = self.i + k
        return self.src[j] if j < len(self.src) else ""

    def _advance(self, n: int = 1) -> None:
        for _ in range(n):
            if self.i >= len(self.src):
                return
            if self.src[self.i] == "\n":
                self.line += 1
                self.col = 1
            else:
                self.col += 1
            self.i += 1

    def _error(self, msg: str, line: int | None = None, col: int | None = None) -> SQLSyntaxError:
        return SQLSyntaxError(msg, line or self.line, col or self.col, self.src)

    # -- public API ---------------------------------------------------------------

    def tokenize(self) -> list[Token]:
        tokens: list[Token] = []
        while True:
            tok = self._next_token()
            tokens.append(tok)
            if tok.type is TokenType.EOF:
                return tokens

    # -- scanner ------------------------------------------------------------------

    def _skip_trivia(self) -> None:
        while True:
            c = self._peek()
            if c and c.isspace():
                self._advance()
            elif c == "-" and self._peek(1) == "-":
                while self._peek() and self._peek() != "\n":
                    self._advance()
            elif c == "/" and self._peek(1) == "*":
                line, col = self.line, self.col
                self._advance(2)
                while not (self._peek() == "*" and self._peek(1) == "/"):
                    if not self._peek():
                        raise self._error("unterminated block comment", line, col)
                    self._advance()
                self._advance(2)
            else:
                return

    def _next_token(self) -> Token:
        self._skip_trivia()
        line, col = self.line, self.col
        c = self._peek()

        def make(tt: TokenType, value: str, quoted: bool = False) -> Token:
            return Token(tt, value, line, col, quoted)

        if not c:
            return make(TokenType.EOF, "")

        if c.isalpha() or c == "_":
            start = self.i
            while self._peek() and (self._peek().isalnum() or self._peek() == "_"):
                self._advance()
            word = self.src[start : self.i]
            upper = word.upper()
            if upper in KEYWORDS:
                return make(TokenType.KEYWORD, upper)
            return make(TokenType.IDENT, word)

        if c.isdigit() or (c == "." and self._peek(1).isdigit()):
            return make(TokenType.NUMBER, self._scan_number())

        if c == "'":
            return make(TokenType.STRING, self._scan_quoted("'", "string literal"))

        if c in "\"`":
            name = self._scan_quoted(c, "quoted identifier")
            if not name:
                raise self._error("empty quoted identifier", line, col)
            return make(TokenType.IDENT, name, quoted=True)

        two = c + self._peek(1)
        if two in TWO_CHAR_OPS:
            self._advance(2)
            return make(TokenType.OP, two)
        if c in ONE_CHAR_OPS:
            self._advance()
            return make(TokenType.OP, c)
        if c in PUNCTUATION:
            self._advance()
            return make(TokenType.PUNCT, c)

        raise self._error(f"unexpected character {c!r}")

    def _scan_number(self) -> str:
        start = self.i
        while self._peek().isdigit():
            self._advance()
        if self._peek() == "." and self._peek(1).isdigit():
            self._advance()
            while self._peek().isdigit():
                self._advance()
        if self._peek() in ("e", "E"):
            # Only treat it as an exponent if digits actually follow.
            k = 1
            if self._peek(1) in ("+", "-"):
                k = 2
            if self._peek(k).isdigit():
                self._advance(k)
                while self._peek().isdigit():
                    self._advance()
        if self._peek().isalpha() or self._peek() == "_":
            raise self._error(f"invalid number literal {self.src[start:self.i + 1]!r}")
        return self.src[start : self.i]

    def _scan_quoted(self, quote: str, what: str) -> str:
        """Scan text between ``quote`` characters; a doubled quote escapes it."""
        line, col = self.line, self.col
        self._advance()  # opening quote
        out: list[str] = []
        while True:
            c = self._peek()
            if not c:
                raise self._error(f"unterminated {what}", line, col)
            if c == quote:
                if self._peek(1) == quote:
                    out.append(quote)
                    self._advance(2)
                    continue
                self._advance()
                return "".join(out)
            out.append(c)
            self._advance()


def tokenize(source: str) -> list[Token]:
    """Convenience wrapper: ``Lexer(source).tokenize()``."""
    return Lexer(source).tokenize()
