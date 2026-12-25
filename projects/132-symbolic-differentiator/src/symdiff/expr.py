"""Expression tree.

Every expression is an immutable, hashable node. Only six node types exist:

    Num(value)          exact rational constant (fractions.Fraction)
    Const(name)         named constant: ``pi`` or ``e``
    Sym(name)           a variable
    Add(args)           n-ary sum        a + b + c ...
    Mul(args)           n-ary product    a * b * c ...
    Pow(base, exp)      exponentiation   base ^ exp
    Func(name, arg)     unary elementary function: sin(arg), ln(arg) ...

Subtraction, division and negation are *not* separate nodes. They are
encoded with the primitives above::

    a - b   ->  Add(a, Mul(-1, b))
    a / b   ->  Mul(a, Pow(b, -1))
    -a      ->  Mul(-1, a)

Keeping the node set tiny makes differentiation and simplification much
simpler: there are fewer cases, and "like terms" have a single canonical
shape. The printer turns these encodings back into readable ``-`` and ``/``.

Because the nodes are frozen dataclasses they compare structurally and can
be used as dictionary keys, which the simplifier relies on to collect like
terms and like bases.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from typing import Callable, Mapping, Union

# Elementary functions understood by the evaluator, differentiator and parser.
FUNCTIONS: dict[str, Callable[[float], float]] = {
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "asin": math.asin,
    "acos": math.acos,
    "atan": math.atan,
    "sinh": math.sinh,
    "cosh": math.cosh,
    "tanh": math.tanh,
    "exp": math.exp,
    "ln": math.log,
    "abs": abs,
}

CONSTANTS: dict[str, float] = {"pi": math.pi, "e": math.e}


class Expr:
    """Base class. Python operators build *raw* (unsimplified) trees."""

    __slots__ = ()

    def __add__(self, other: ExprLike) -> Expr:
        return Add((self, as_expr(other)))

    def __radd__(self, other: ExprLike) -> Expr:
        return Add((as_expr(other), self))

    def __sub__(self, other: ExprLike) -> Expr:
        return Add((self, neg(as_expr(other))))

    def __rsub__(self, other: ExprLike) -> Expr:
        return Add((as_expr(other), neg(self)))

    def __mul__(self, other: ExprLike) -> Expr:
        return Mul((self, as_expr(other)))

    def __rmul__(self, other: ExprLike) -> Expr:
        return Mul((as_expr(other), self))

    def __truediv__(self, other: ExprLike) -> Expr:
        return Mul((self, Pow(as_expr(other), MINUS_ONE)))

    def __rtruediv__(self, other: ExprLike) -> Expr:
        return Mul((as_expr(other), Pow(self, MINUS_ONE)))

    def __pow__(self, other: ExprLike) -> Expr:
        return Pow(self, as_expr(other))

    def __rpow__(self, other: ExprLike) -> Expr:
        return Pow(as_expr(other), self)

    def __neg__(self) -> Expr:
        return neg(self)

    def __str__(self) -> str:
        from .printer import to_str  # local import avoids a cycle

        return to_str(self)


@dataclass(frozen=True)
class Num(Expr):
    value: Fraction

    def __post_init__(self) -> None:
        # Normalise ints (and Fractions) so Num(2) == Num(Fraction(2)).
        object.__setattr__(self, "value", Fraction(self.value))


@dataclass(frozen=True)
class Const(Expr):
    name: str

    def __post_init__(self) -> None:
        if self.name not in CONSTANTS:
            raise ValueError(f"unknown constant {self.name!r}")


@dataclass(frozen=True)
class Sym(Expr):
    name: str


@dataclass(frozen=True)
class Add(Expr):
    args: tuple[Expr, ...]


@dataclass(frozen=True)
class Mul(Expr):
    args: tuple[Expr, ...]


@dataclass(frozen=True)
class Pow(Expr):
    base: Expr
    exp: Expr


@dataclass(frozen=True)
class Func(Expr):
    name: str
    arg: Expr

    def __post_init__(self) -> None:
        if self.name not in FUNCTIONS:
            raise ValueError(f"unknown function {self.name!r}")


ExprLike = Union[Expr, int, float, Fraction, str]

ZERO = Num(0)
ONE = Num(1)
MINUS_ONE = Num(-1)
HALF = Num(Fraction(1, 2))


def as_expr(value: ExprLike) -> Expr:
    """Coerce numbers (and variable names) into expression nodes."""
    if isinstance(value, Expr):
        return value
    if isinstance(value, bool):
        raise TypeError("booleans are not expressions")
    if isinstance(value, (int, Fraction)):
        return Num(value)
    if isinstance(value, float):
        # str() round-trips the decimal the user typed: 0.1 -> 1/10, not 3602879701896397/36028797018963968
        return Num(Fraction(str(value)))
    if isinstance(value, str):
        return Sym(value)
    raise TypeError(f"cannot convert {type(value).__name__} to an expression")


def neg(e: Expr) -> Expr:
    """-e, folding the sign directly into numeric literals."""
    if isinstance(e, Num):
        return Num(-e.value)
    return Mul((MINUS_ONE, e))


def children(e: Expr) -> tuple[Expr, ...]:
    if isinstance(e, (Add, Mul)):
        return e.args
    if isinstance(e, Pow):
        return (e.base, e.exp)
    if isinstance(e, Func):
        return (e.arg,)
    return ()


def free_symbols(e: Expr) -> frozenset[str]:
    """Names of all variables occurring in ``e``."""
    if isinstance(e, Sym):
        return frozenset((e.name,))
    out: set[str] = set()
    for c in children(e):
        out |= free_symbols(c)
    return frozenset(out)


def substitute(e: Expr, mapping: Mapping[str, ExprLike]) -> Expr:
    """Replace variables by expressions (result is not simplified)."""
    repl = {k: as_expr(v) for k, v in mapping.items()}

    def go(x: Expr) -> Expr:
        if isinstance(x, Sym):
            return repl.get(x.name, x)
        if isinstance(x, Add):
            return Add(tuple(go(a) for a in x.args))
        if isinstance(x, Mul):
            return Mul(tuple(go(a) for a in x.args))
        if isinstance(x, Pow):
            return Pow(go(x.base), go(x.exp))
        if isinstance(x, Func):
            return Func(x.name, go(x.arg))
        return x

    return go(e)


def evaluate(e: Expr, env: Mapping[str, float] | None = None) -> float:
    """Numerically evaluate ``e`` with floats.

    Raises ``KeyError`` for an unbound variable and ``ValueError`` /
    ``ZeroDivisionError`` outside a function's real domain.
    """
    env = env or {}

    def go(x: Expr) -> float:
        if isinstance(x, Num):
            return float(x.value)
        if isinstance(x, Const):
            return CONSTANTS[x.name]
        if isinstance(x, Sym):
            if x.name not in env:
                raise KeyError(f"no value given for variable {x.name!r}")
            return float(env[x.name])
        if isinstance(x, Add):
            return math.fsum(go(a) for a in x.args)
        if isinstance(x, Mul):
            result = 1.0
            for a in x.args:
                result *= go(a)
            return result
        if isinstance(x, Pow):
            base, exp = go(x.base), go(x.exp)
            if base == 0 and exp < 0:
                raise ZeroDivisionError("0 raised to a negative power")
            return math.pow(base, exp)  # raises ValueError instead of returning complex
        if isinstance(x, Func):
            return FUNCTIONS[x.name](go(x.arg))
        raise TypeError(f"not an expression: {x!r}")

    return go(e)
