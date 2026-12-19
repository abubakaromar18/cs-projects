"""Lexer and parser: turn source text into Scheme data (S-expressions)."""

from __future__ import annotations

import re
from typing import Any, Iterator

from .types import NIL, Pair, SchemeError, String, Symbol

# One regex captures every token kind. Order matters: strings and comments
# are matched before bare atoms so their contents are not split.
_TOKEN_RE = re.compile(
    r"""
    \s+                          # whitespace (skipped)
  | ;[^\n]*                      # line comment (skipped)
  | (?P<string>"(?:\\.|[^"\\])*")
  | (?P<unterminated>"(?:\\.|[^"\\])*$)
  | (?P<punct>,@|[()'`,])
  | (?P<atom>[^\s()'`,";]+)
    """,
    re.VERBOSE,
)

_QUOTES = {
    "'": Symbol("quote"),
    "`": Symbol("quasiquote"),
    ",": Symbol("unquote"),
    ",@": Symbol("unquote-splicing"),
}


def tokenize(source: str) -> list[str]:
    """Split source text into a flat list of tokens."""
    tokens: list[str] = []
    pos = 0
    while pos < len(source):
        m = _TOKEN_RE.match(source, pos)
        if m is None:  # pragma: no cover - the atom rule matches anything else
            raise SchemeError(f"unexpected character {source[pos]!r}")
        if m.group("unterminated"):
            raise SchemeError("unterminated string literal")
        tok = m.group("string") or m.group("punct") or m.group("atom")
        if tok:
            tokens.append(tok)
        pos = m.end()
    return tokens


_INT_RE = re.compile(r"[+-]?\d+")
_FLOAT_RE = re.compile(r"[+-]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?")
_SPECIAL_FLOATS = {"+inf.0": float("inf"), "-inf.0": float("-inf"), "+nan.0": float("nan")}


def _parse_atom(token: str) -> Any:
    if token == "#t" or token == "#true":
        return True
    if token == "#f" or token == "#false":
        return False
    if token.startswith('"'):
        body = token[1:-1]
        return String(re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), body))
    # Match numbers with explicit regexes: Python's int()/float() would also
    # accept things like "inf", "nan" and "1_000", which are symbols in Scheme.
    if _INT_RE.fullmatch(token):
        return int(token)
    if _FLOAT_RE.fullmatch(token):
        return float(token)
    if token in _SPECIAL_FLOATS:
        return _SPECIAL_FLOATS[token]
    return Symbol(token)


class _Parser:
    def __init__(self, tokens: list[str]) -> None:
        self.tokens = tokens
        self.pos = 0

    def at_end(self) -> bool:
        return self.pos >= len(self.tokens)

    def next(self) -> str:
        if self.at_end():
            raise SchemeError("unexpected end of input")
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def peek(self) -> str | None:
        return None if self.at_end() else self.tokens[self.pos]

    def expr(self) -> Any:
        tok = self.next()
        if tok == "(":
            return self.list_tail()
        if tok == ")":
            raise SchemeError("unexpected ')'")
        if tok in _QUOTES:
            return Pair(_QUOTES[tok], Pair(self.expr(), NIL))
        return _parse_atom(tok)

    def list_tail(self) -> Any:
        """Parse the rest of a list after '(' — supports dotted pairs."""
        items: list[Any] = []
        tail: Any = NIL
        while True:
            tok = self.peek()
            if tok is None:
                raise SchemeError("unexpected end of input: missing ')'")
            if tok == ")":
                self.next()
                break
            if tok == "." and items:
                self.next()
                tail = self.expr()
                if self.next() != ")":
                    raise SchemeError("expected ')' after dotted tail")
                break
            items.append(self.expr())
        result = tail
        for item in reversed(items):
            result = Pair(item, result)
        return result


def parse_all(source: str) -> Iterator[Any]:
    """Yield every top-level expression in ``source``."""
    parser = _Parser(tokenize(source))
    while not parser.at_end():
        yield parser.expr()


def parse(source: str) -> Any:
    """Parse exactly one expression."""
    exprs = list(parse_all(source))
    if len(exprs) != 1:
        raise SchemeError(f"expected one expression, got {len(exprs)}")
    return exprs[0]


def is_balanced(source: str) -> bool:
    """True if the source has no unclosed '(' — used by the REPL for multi-line input."""
    try:
        depth = 0
        for tok in tokenize(source):
            depth += tok == "("
            depth -= tok == ")"
        return depth <= 0
    except SchemeError:
        return False
