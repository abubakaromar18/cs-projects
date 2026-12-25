"""Symbolic differentiation by structural recursion.

``diff`` applies one rule per node type and recurses into the children.
It produces a correct but bloated tree (``0 * x + 1 * 1`` and the like);
``derivative`` therefore runs the simplifier afterwards.

Rules (u, v are sub-expressions, c is free of the variable):

    d c         = 0
    d x         = 1
    d (u + v)   = du + dv                               linearity
    d (u v w)   = du v w + u dv w + u v dw               product rule (n-ary)
    d u^c       = c u^(c-1) du                           power rule
    d c^v       = c^v ln(c) dv                           exponential rule
    d u^v       = u^v (dv ln u + v du / u)               general power rule
    d f(u)      = f'(u) du                               chain rule
"""

from __future__ import annotations

from fractions import Fraction
from typing import Callable, Iterable

from .expr import (
    HALF,
    MINUS_ONE,
    ONE,
    ZERO,
    Add,
    Const,
    Expr,
    ExprLike,
    Func,
    Mul,
    Num,
    Pow,
    Sym,
    as_expr,
    free_symbols,
    neg,
    substitute,
)
from .simplify import simplify as _simplify


def _one_minus_sq(u: Expr) -> Expr:
    return Add((ONE, neg(Pow(u, Num(2)))))


# f'(u) for each elementary function f, as an expression in u.
_OUTER: dict[str, Callable[[Expr], Expr]] = {
    "sin": lambda u: Func("cos", u),
    "cos": lambda u: neg(Func("sin", u)),
    "tan": lambda u: Pow(Func("cos", u), Num(-2)),          # sec^2 u
    "asin": lambda u: Pow(_one_minus_sq(u), -HALF),         # 1/sqrt(1-u^2)
    "acos": lambda u: neg(Pow(_one_minus_sq(u), -HALF)),
    "atan": lambda u: Pow(Add((ONE, Pow(u, Num(2)))), MINUS_ONE),
    "sinh": lambda u: Func("cosh", u),
    "cosh": lambda u: Func("sinh", u),
    "tanh": lambda u: Pow(Func("cosh", u), Num(-2)),
    "exp": lambda u: Func("exp", u),
    "ln": lambda u: Pow(u, MINUS_ONE),
    "abs": lambda u: Mul((u, Pow(Func("abs", u), MINUS_ONE))),  # sign(u), u != 0
}


def diff(e: Expr, var: str) -> Expr:
    """Raw derivative of ``e`` with respect to ``var`` (not simplified)."""
    if isinstance(e, (Num, Const)):
        return ZERO
    if isinstance(e, Sym):
        return ONE if e.name == var else ZERO
    if var not in free_symbols(e):
        return ZERO  # shortcut: whole subtree is constant
    if isinstance(e, Add):
        return Add(tuple(diff(a, var) for a in e.args))
    if isinstance(e, Mul):
        terms = []
        for i, factor in enumerate(e.args):
            d = diff(factor, var)
            if d != ZERO:
                terms.append(Mul(e.args[:i] + (d,) + e.args[i + 1 :]))
        return Add(tuple(terms))
    if isinstance(e, Pow):
        base, exp = e.base, e.exp
        if var not in free_symbols(exp):
            return Mul((exp, Pow(base, Add((exp, MINUS_ONE))), diff(base, var)))
        if var not in free_symbols(base):
            return Mul((e, Func("ln", base), diff(exp, var)))
        return Mul((
            e,
            Add((
                Mul((diff(exp, var), Func("ln", base))),
                Mul((exp, diff(base, var), Pow(base, MINUS_ONE))),
            )),
        ))
    if isinstance(e, Func):
        return Mul((_OUTER[e.name](e.arg), diff(e.arg, var)))
    raise TypeError(f"not an expression: {e!r}")


def derivative(e: Expr, var: str, order: int = 1, simplify: bool = True) -> Expr:
    """The ``order``-th derivative of ``e`` with respect to ``var``."""
    if order < 0:
        raise ValueError("order must be non-negative")
    result = _simplify(e) if simplify else e
    for _ in range(order):
        result = diff(result, var)
        if simplify:
            # Simplifying between steps keeps higher derivatives small.
            result = _simplify(result)
    return result


def gradient(e: Expr, variables: Iterable[str] | None = None) -> dict[str, Expr]:
    """Map each variable (default: all free ones, sorted) to its partial derivative."""
    names = sorted(free_symbols(e)) if variables is None else list(variables)
    return {v: derivative(e, v) for v in names}


def taylor(e: Expr, var: str, point: ExprLike = 0, order: int = 5) -> Expr:
    """Taylor polynomial of ``e`` about ``var = point`` up to ``(var-point)^order``.

    ``sum_{k=0..order} f^(k)(point) / k! * (var - point)^k``
    """
    if order < 0:
        raise ValueError("order must be non-negative")
    a = as_expr(point)
    shift = Add((Sym(var), neg(a)))
    terms: list[Expr] = []
    d = _simplify(e)
    factorial = 1
    for k in range(order + 1):
        coeff = _simplify(substitute(d, {var: a}))
        terms.append(Mul((coeff, Num(Fraction(1, factorial)), Pow(shift, Num(k)))))
        d = _simplify(diff(d, var))
        factorial *= k + 1
    return _simplify(Add(tuple(terms)))


def jacobian(exprs: Iterable[Expr], variables: Iterable[str]) -> list[list[Expr]]:
    """Matrix of partial derivatives: row i, column j is d exprs[i] / d variables[j]."""
    vs = list(variables)
    return [[derivative(f, v) for v in vs] for f in exprs]


__all__ = ["diff", "derivative", "gradient", "taylor", "jacobian"]
