"""Tokenizer and Pratt (top-down operator precedence) parser.

Grammar, informally::

    expr    := expr ('+' | '-') expr
             | expr ('*' | '/') expr
             | expr expr                 implicit multiplication: 2x, 3(x+1), x y
             | ('-' | '+') expr
             | expr ('^' | '**') expr    right-associative
             | NUMBER | NAME | NAME '(' expr (',' expr)* ')' | '(' expr ')'

Binding powers (higher binds tighter)::

    + -        10   left
    * / (imp)  20   left
    unary - +  30
    ^ **       40   right

So ``-x^2`` is ``-(x^2)`` and ``2^3^2`` is ``2^(3^2)``, matching normal
mathematical convention.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from fractions import Fraction

from .expr import (
    CONSTANTS,
    FUNCTIONS,
    HALF,
    MINUS_ONE,
    Add,
    Const,
    Expr,
    Func,
    Mul,
    Num,
    Pow,
    Sym,
    neg,
)


class ParseError(ValueError):
    """Raised for malformed input; ``pos`` is the 0-based column."""

    def __init__(self, message: str, pos: int) -> None:
        super().__init__(f"{message} (at column {pos + 1})")
        self.pos = pos


@dataclass(frozen=True)
class Token:
    kind: str  # NUM | NAME | OP | END
    text: str
    pos: int


_TOKEN_RE = re.compile(
    r"""
      (?P<num>(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?)
    | (?P<name>[A-Za-z_][A-Za-z_0-9]*)
    | (?P<op>\*\*|[-+*/^(),])
    """,
    re.VERBOSE,
)

# Names accepted in call position. sqrt and log are sugar, rewritten below.
_CALLABLE = set(FUNCTIONS) | {"sqrt", "log"}

_BINARY = {  # operator -> (binding power, right associative?)
    "+": (10, False),
    "-": (10, False),
    "*": (20, False),
    "/": (20, False),
    "^": (40, True),
    "**": (40, True),
}
_IMPLICIT_BP = 20
_UNARY_BP = 30


def tokenize(source: str) -> list[Token]:
    tokens: list[Token] = []
    pos = 0
    while pos < len(source):
        if source[pos].isspace():
            pos += 1
            continue
        m = _TOKEN_RE.match(source, pos)
        if not m:
            raise ParseError(f"unexpected character {source[pos]!r}", pos)
        kind = m.lastgroup.upper()  # type: ignore[union-attr]
        tokens.append(Token(kind, m.group(), pos))
        pos = m.end()
    tokens.append(Token("END", "", len(source)))
    return tokens


class _Parser:
    def __init__(self, source: str) -> None:
        self.tokens = tokenize(source)
        self.i = 0

    # -- token helpers -------------------------------------------------
    def peek(self) -> Token:
        return self.tokens[self.i]

    def advance(self) -> Token:
        tok = self.tokens[self.i]
        self.i += 1
        return tok

    def expect(self, text: str) -> Token:
        tok = self.advance()
        if tok.text != text:
            found = tok.text or "end of input"
            raise ParseError(f"expected {text!r}, found {found!r}", tok.pos)
        return tok

    # -- grammar -------------------------------------------------------
    def parse(self) -> Expr:
        if self.peek().kind == "END":
            raise ParseError("empty expression", 0)
        e = self.expression(0)
        tok = self.peek()
        if tok.kind != "END":
            raise ParseError(f"unexpected {tok.text!r}", tok.pos)
        return e

    def expression(self, min_bp: int) -> Expr:
        left = self.prefix()
        while True:
            tok = self.peek()
            if tok.kind == "OP" and tok.text in _BINARY:
                bp, right_assoc = _BINARY[tok.text]
                if bp <= min_bp:
                    break
                self.advance()
                right = self.expression(bp - 1 if right_assoc else bp)
                left = _binary(tok.text, left, right)
            elif tok.kind in ("NUM", "NAME") or tok.text == "(":
                # Juxtaposition means multiplication: 2x, 3(x+1), sin(x)cos(x)
                if _IMPLICIT_BP <= min_bp:
                    break
                right = self.expression(_IMPLICIT_BP)
                left = _product(left, right)
            else:
                break
        return left

    def prefix(self) -> Expr:
        tok = self.advance()
        if tok.kind == "NUM":
            return Num(Fraction(tok.text))
        if tok.kind == "NAME":
            return self.name(tok)
        if tok.text == "(":
            inner = self.expression(0)
            self.expect(")")
            return inner
        if tok.text == "-":
            return neg(self.expression(_UNARY_BP))
        if tok.text == "+":
            return self.expression(_UNARY_BP)
        found = tok.text or "end of input"
        raise ParseError(f"unexpected {found!r}", tok.pos)

    def name(self, tok: Token) -> Expr:
        name = tok.text
        if name in _CALLABLE:
            if self.peek().text != "(":
                raise ParseError(f"function {name!r} needs parentheses", tok.pos)
            self.advance()
            args = [self.expression(0)]
            while self.peek().text == ",":
                self.advance()
                args.append(self.expression(0))
            self.expect(")")
            return _call(name, args, tok.pos)
        if name in CONSTANTS:
            return Const(name)
        return Sym(name)


def _binary(op: str, left: Expr, right: Expr) -> Expr:
    if op == "+":
        return Add((left, right))
    if op == "-":
        return Add((left, neg(right)))
    if op == "*":
        return _product(left, right)
    if op == "/":
        return _product(left, Pow(right, MINUS_ONE))
    return Pow(left, right)  # ^ or **


def _product(left: Expr, right: Expr) -> Expr:
    """Append a factor, keeping a chain ``a*b/c*d`` as one flat product.

    A flat n-ary product lets the simplifier see every factor at once, so the
    result of ``simplify(parse(to_str(e)))`` does not depend on how a
    left-associative parse would otherwise have nested the chain.
    """
    if isinstance(left, Mul):
        return Mul(left.args + (right,))
    return Mul((left, right))


def _call(name: str, args: list[Expr], pos: int) -> Expr:
    if name == "log" and len(args) == 2:
        # log(x, b) = ln(x) / ln(b)
        return Mul((Func("ln", args[0]), Pow(Func("ln", args[1]), MINUS_ONE)))
    if len(args) != 1:
        raise ParseError(f"{name}() takes 1 argument, got {len(args)}", pos)
    if name == "sqrt":
        return Pow(args[0], HALF)
    if name == "log":
        return Func("ln", args[0])
    return Func(name, args[0])


def parse(source: str) -> Expr:
    """Parse a string into a raw (unsimplified) expression tree."""
    return _Parser(source).parse()
