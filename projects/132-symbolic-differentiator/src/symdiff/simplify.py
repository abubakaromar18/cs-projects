"""Algebraic simplification to a canonical form.

The simplifier works bottom-up: children are simplified first, then the
node itself is rewritten. One pass is repeated until nothing changes (a
fixed point), because a rewrite can expose new opportunities higher up.

Canonical form, which makes structurally equal expressions mathematically
equal in the common cases:

* Sums and products are *flattened*: ``(a + b) + c`` -> ``a + b + c``.
* Numeric constants are folded exactly with ``Fraction``.
* **Like terms** are collected in sums: every term is split into
  ``coefficient * rest`` and coefficients with the same ``rest`` are added
  (``2x + 3x`` -> ``5x``, ``x - x`` -> ``0``).
* **Like bases** are collected in products: every factor is split into
  ``base ^ exponent`` and exponents with the same base are added
  (``x * x^2`` -> ``x^3``, ``x / x`` -> ``1``).
* A numeric coefficient is distributed over a lone sum: ``-(a + b)`` ->
  ``-a - b``.
* Identities: ``x^0 = 1``, ``x^1 = x``, ``1^x = 1``, ``0 * x = 0``,
  ``(x^a)^n = x^(a n)`` for integer ``n``, ``(ab)^n = a^n b^n``,
  ``ln(e^u) = u``, ``exp(ln u) = u``, ``sin(0) = 0`` ...
* Operands are sorted into a deterministic order: numeric coefficient
  first in a product, and terms of a sum by descending polynomial degree.

Like most computer algebra systems this treats ``x/x`` as ``1`` and
``(x^(1/2))^2`` as ``x``, i.e. it assumes generic (non-singular) values.
It does not expand products or put rational functions over a common
denominator; those are listed as extensions in the README.
"""

from __future__ import annotations

from collections import defaultdict
from fractions import Fraction

from .expr import ONE, ZERO, Add, Const, Expr, Func, Mul, Num, Pow, Sym

_MAX_PASSES = 50


def simplify(e: Expr) -> Expr:
    """Return the canonical simplified form of ``e``."""
    for _ in range(_MAX_PASSES):
        new = _simp(e)
        if new == e:
            return new
        e = new
    return e


def _simp(e: Expr) -> Expr:
    if isinstance(e, Add):
        return _add([_simp(a) for a in e.args])
    if isinstance(e, Mul):
        return _mul([_simp(a) for a in e.args])
    if isinstance(e, Pow):
        return _pow(_simp(e.base), _simp(e.exp))
    if isinstance(e, Func):
        return _func(e.name, _simp(e.arg))
    return e  # Num, Const, Sym are already atomic


# ---------------------------------------------------------------- sums


def _split_coeff(term: Expr) -> tuple[Fraction, Expr | None]:
    """``3*x*y`` -> ``(3, x*y)``; ``5`` -> ``(5, None)``; ``x`` -> ``(1, x)``."""
    if isinstance(term, Num):
        return term.value, None
    if isinstance(term, Mul) and term.args and isinstance(term.args[0], Num):
        rest = term.args[1:]
        return term.args[0].value, rest[0] if len(rest) == 1 else Mul(rest)
    return Fraction(1), term


def _with_coeff(c: Fraction, rest: Expr) -> Expr:
    if c == 1:
        return rest
    if isinstance(rest, Mul):
        return Mul((Num(c),) + rest.args)
    return Mul((Num(c), rest))


def _add(args: list[Expr]) -> Expr:
    flat: list[Expr] = []
    for a in args:
        flat.extend(a.args if isinstance(a, Add) else (a,))

    constant = Fraction(0)
    coeffs: dict[Expr, Fraction] = defaultdict(Fraction)  # insertion-ordered
    for t in flat:
        c, rest = _split_coeff(t)
        if rest is None:
            constant += c
        else:
            coeffs[rest] += c

    terms = [_with_coeff(c, rest) for rest, c in coeffs.items() if c != 0]
    if constant != 0:
        terms.append(Num(constant))
    if not terms:
        return ZERO
    if len(terms) == 1:
        return terms[0]
    terms.sort(key=_term_key)
    return Add(tuple(terms))


# ------------------------------------------------------------ products


def _mul(args: list[Expr]) -> Expr:
    flat: list[Expr] = []
    for a in args:
        flat.extend(a.args if isinstance(a, Mul) else (a,))

    coeff = Fraction(1)
    exponents: dict[Expr, list[Expr]] = defaultdict(list)
    for f in flat:
        if isinstance(f, Num):
            coeff *= f.value
        elif isinstance(f, Pow):
            exponents[f.base].append(f.exp)
        else:
            exponents[f].append(ONE)
    if coeff == 0:
        return ZERO

    factors: list[Expr] = []
    for base, exps in exponents.items():
        p = _pow(base, _add(exps) if len(exps) > 1 else exps[0])
        # _pow may fold to a number or distribute into a product.
        for piece in p.args if isinstance(p, Mul) else (p,):
            if isinstance(piece, Num):
                coeff *= piece.value
            else:
                factors.append(piece)
    if coeff == 0:
        return ZERO

    if coeff != 1 and len(factors) == 1 and isinstance(factors[0], Add):
        # Distribute a numeric coefficient over a sum: 2(x + 1) -> 2x + 2.
        # This keeps a - (b + c) in the flat form a - b - c.
        return _add([_mul([Num(coeff), t]) for t in factors[0].args])

    factors.sort(key=_factor_key)
    if coeff != 1:
        factors.insert(0, Num(coeff))
    if not factors:
        return ONE
    if len(factors) == 1:
        return factors[0]
    return Mul(tuple(factors))


# --------------------------------------------------------------- powers


def _pow(base: Expr, exp: Expr) -> Expr:
    if exp == ZERO:
        return ONE
    if exp == ONE:
        return base
    if base == ONE:
        return ONE
    if isinstance(exp, Num):
        n = exp.value
        if base == ZERO and n > 0:
            return ZERO
        if isinstance(base, Num):
            folded = _exact_pow(base.value, n)
            if folded is not None:
                return Num(folded)
        if n.denominator == 1:
            if isinstance(base, Pow):  # (b^a)^n = b^(a*n) for integer n
                return _pow(base.base, _mul([base.exp, exp]))
            if isinstance(base, Mul):  # (a*b)^n = a^n * b^n for integer n
                return _mul([_pow(f, exp) for f in base.args])
    return Pow(base, exp)


def _int_root(n: int, k: int) -> int | None:
    """Exact integer k-th root of n >= 0, or None."""
    if n < 2:
        return n
    r = round(n ** (1.0 / k))
    for cand in (r - 1, r, r + 1):
        if cand >= 0 and cand**k == n:
            return cand
    return None


def _exact_pow(base: Fraction, exp: Fraction) -> Fraction | None:
    """base ** exp when the answer is rational (and of sane size), else None."""
    if abs(exp.numerator) > 512:
        return None  # avoid building enormous integers
    if exp.denominator == 1:
        if base == 0 and exp < 0:
            return None  # leave 0^-n unevaluated rather than divide by zero
        return base ** int(exp)
    if base < 0:
        return None  # not real
    num = _int_root(base.numerator, exp.denominator)
    den = _int_root(base.denominator, exp.denominator)
    if num is None or den is None:
        return None
    root = Fraction(num, den)
    if root == 0 and exp < 0:
        return None
    return root**exp.numerator


# ------------------------------------------------------------ functions

_AT_ZERO = {"sin": 0, "tan": 0, "asin": 0, "atan": 0, "sinh": 0, "tanh": 0,
            "cos": 1, "cosh": 1, "exp": 1}


def _func(name: str, arg: Expr) -> Expr:
    if arg == ZERO and name in _AT_ZERO:
        return Num(_AT_ZERO[name])
    if name == "ln":
        if arg == ONE:
            return ZERO
        if arg == Const("e"):
            return ONE
        if isinstance(arg, Func) and arg.name == "exp":
            return arg.arg
        if isinstance(arg, Pow) and arg.base == Const("e"):
            return arg.exp
    if name == "exp" and isinstance(arg, Func) and arg.name == "ln":
        return arg.arg
    if name == "acos" and arg == ONE:
        return ZERO
    if name in ("sin", "tan") and arg == Const("pi"):
        return ZERO
    if name == "cos" and arg == Const("pi"):
        return Num(-1)
    if name == "abs" and isinstance(arg, Num):
        return Num(abs(arg.value))
    return Func(name, arg)


# ------------------------------------------------------------- ordering
# A total order over expressions so that output is deterministic and
# like terms always end up with identical structure.

_TAGS = {Num: 0, Const: 1, Sym: 2, Pow: 3, Mul: 4, Add: 5, Func: 6}


def sort_key(e: Expr) -> tuple:
    tag = _TAGS[type(e)]
    if isinstance(e, Num):
        return (tag, float(e.value))
    if isinstance(e, (Const, Sym)):
        return (tag, e.name)
    if isinstance(e, Pow):
        return (tag, sort_key(e.base), sort_key(e.exp))
    if isinstance(e, (Add, Mul)):
        return (tag, tuple(sort_key(a) for a in e.args))
    assert isinstance(e, Func)
    return (tag, e.name, sort_key(e.arg))


def _factor_key(f: Expr) -> tuple:
    # Order factors by their base, so x^2 sits next to (and before) y.
    if isinstance(f, Pow):
        return (sort_key(f.base), sort_key(f.exp))
    return (sort_key(f), sort_key(ONE))


def degree(e: Expr) -> float:
    """Total polynomial degree (non-polynomial parts count as 0)."""
    if isinstance(e, Sym):
        return 1.0
    if isinstance(e, Pow) and isinstance(e.exp, Num):
        return degree(e.base) * float(e.exp.value)
    if isinstance(e, Mul):
        return sum(degree(a) for a in e.args)
    if isinstance(e, Add):
        return max(degree(a) for a in e.args)
    return 0.0


def _term_key(t: Expr) -> tuple:
    # Highest degree first, constants last, then the structural order.
    return (-degree(t), isinstance(t, Num), sort_key(t))
