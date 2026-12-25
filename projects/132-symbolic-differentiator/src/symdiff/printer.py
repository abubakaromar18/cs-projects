"""Turn expression trees back into readable text.

The internal encodings (``a + -1*b``, ``a * b^-1``) are rendered as the
subtraction and division a human would write. Parentheses are inserted only
where precedence requires them, and the output can be fed back to
``parse`` (round-trip property, checked in the tests).

Two renderers share the same structure: ``to_str`` (plain text) and
``to_latex``.
"""

from __future__ import annotations

from fractions import Fraction

from .expr import Add, Const, Expr, Func, Mul, Num, Pow, Sym

# Precedence levels: an operand whose level is too low gets parentheses.
ADD, MUL, NEG, POW, ATOM = 1, 2, 3, 4, 5


def _is_negative(e: Expr) -> bool:
    if isinstance(e, Num):
        return e.value < 0
    return isinstance(e, Mul) and bool(e.args) and isinstance(e.args[0], Num) and e.args[0].value < 0


def _negate(e: Expr) -> Expr:
    """Flip the sign of a term for which _is_negative is true."""
    if isinstance(e, Num):
        return Num(-e.value)
    assert isinstance(e, Mul)
    c = -e.args[0].value  # type: ignore[union-attr]
    rest = e.args[1:]
    if c == 1:
        return rest[0] if len(rest) == 1 else Mul(rest)
    return Mul((Num(c),) + rest)


def _split_fraction(e: Mul) -> tuple[Fraction, list[Expr], list[Expr]]:
    """Split a product into (coefficient, numerator factors, denominator factors)."""
    coeff = Fraction(1)
    num: list[Expr] = []
    den: list[Expr] = []
    for i, f in enumerate(e.args):
        if i == 0 and isinstance(f, Num):
            coeff = f.value
        elif isinstance(f, Pow) and isinstance(f.exp, Num) and f.exp.value < 0:
            den.append(f.base if f.exp.value == -1 else Pow(f.base, Num(-f.exp.value)))
        else:
            num.append(f)
    return coeff, num, den


# ------------------------------------------------------------ plain text


def to_str(e: Expr) -> str:
    return _s(e)[0]


def _wrap(e: Expr, min_level: int) -> str:
    s, level = _s(e)
    return f"({s})" if level < min_level else s


def _s(e: Expr) -> tuple[str, int]:
    if isinstance(e, Num):
        v = e.value
        s = str(v.numerator) if v.denominator == 1 else f"{v.numerator}/{v.denominator}"
        if v < 0:
            return s, NEG
        return s, ATOM if v.denominator == 1 else MUL
    if isinstance(e, (Sym, Const)):
        return e.name, ATOM
    if isinstance(e, Func):
        return f"{e.name}({to_str(e.arg)})", ATOM
    if isinstance(e, Pow):
        if e.exp == Num(Fraction(1, 2)):
            return f"sqrt({to_str(e.base)})", ATOM
        if isinstance(e.exp, Num) and e.exp.value < 0:
            return _s(Mul((e,)))  # render as a fraction 1/...
        # right-associative: the base needs more than POW, the exponent POW
        return f"{_wrap(e.base, ATOM)}^{_wrap(e.exp, POW)}", POW
    if isinstance(e, Mul):
        return _s_mul(e)
    if isinstance(e, Add):
        if not e.args:
            return "0", ATOM
        parts = [to_str(e.args[0])]
        for t in e.args[1:]:
            if _is_negative(t):
                parts.append(f"- {_wrap(_negate(t), MUL)}")
            else:
                parts.append(f"+ {_wrap(t, MUL) if _s(t)[1] == ADD else to_str(t)}")
        return " ".join(parts), ADD
    raise TypeError(f"not an expression: {e!r}")


def _factor_str(f: Expr) -> str:
    s, level = _s(f)
    return f"({s})" if level < MUL or level == NEG else s


def _s_mul(e: Mul) -> tuple[str, int]:
    if not e.args:
        return "1", ATOM
    coeff, num, den = _split_fraction(e)
    negative = coeff < 0
    p, q = abs(coeff.numerator), coeff.denominator

    num_parts = ([str(p)] if p != 1 or not num else []) + [_factor_str(f) for f in num]
    text = "*".join(num_parts)

    den_parts = ([str(q)] if q != 1 else []) + [_factor_str(f) for f in den]
    if den_parts:
        # A lone denominator needs no extra parentheses unless it is itself a
        # product (a/(b*c) must not print as a/b*c). _factor_str already
        # wrapped sums and negatives.
        if len(den_parts) == 1 and (q != 1 or _s(den[0])[1] != MUL):
            text += "/" + den_parts[0]
        else:
            text += "/(" + "*".join(den_parts) + ")"

    if negative:
        return "-" + text, NEG
    if len(num_parts) == 1 and not den_parts:
        return text, _s(num[0])[1] if num else ATOM
    return text, MUL


# ----------------------------------------------------------------- LaTeX

_LATEX_FUNCS = {"asin": r"\arcsin", "acos": r"\arccos", "atan": r"\arctan", "exp": r"\exp"}


def to_latex(e: Expr) -> str:
    return _l(e)[0]


def _lwrap(e: Expr, min_level: int) -> str:
    s, level = _l(e)
    return rf"\left({s}\right)" if level < min_level else s


def _l(e: Expr) -> tuple[str, int]:
    if isinstance(e, Num):
        v = e.value
        if v.denominator == 1:
            return str(v.numerator), NEG if v < 0 else ATOM
        s = rf"\frac{{{abs(v.numerator)}}}{{{v.denominator}}}"
        return ("-" + s, NEG) if v < 0 else (s, ATOM)
    if isinstance(e, Const):
        return (r"\pi" if e.name == "pi" else "e"), ATOM
    if isinstance(e, Sym):
        return (e.name if len(e.name) == 1 else rf"\mathrm{{{e.name}}}"), ATOM
    if isinstance(e, Func):
        if e.name == "abs":
            return rf"\left|{to_latex(e.arg)}\right|", ATOM
        name = _LATEX_FUNCS.get(e.name, "\\" + e.name)
        return rf"{name}\left({to_latex(e.arg)}\right)", ATOM
    if isinstance(e, Pow):
        if e.exp == Num(Fraction(1, 2)):
            return rf"\sqrt{{{to_latex(e.base)}}}", ATOM
        if isinstance(e.exp, Num) and e.exp.value < 0:
            return _l(Mul((e,)))
        if isinstance(e.base, Func) and e.base.name != "abs":
            # sin^2(x) style is ambiguous for some readers; use (sin x)^2
            return rf"{_lwrap(e.base, ATOM + 1)}^{{{to_latex(e.exp)}}}", POW
        return rf"{_lwrap(e.base, ATOM)}^{{{to_latex(e.exp)}}}", POW
    if isinstance(e, Mul):
        if not e.args:
            return "1", ATOM
        coeff, num, den = _split_fraction(e)
        p, q = abs(coeff.numerator), coeff.denominator

        def factors(c: int, fs: list[Expr]) -> str:
            parts = ([str(c)] if c != 1 or not fs else [])
            for f in fs:
                s, level = _l(f)
                parts.append(rf"\left({s}\right)" if level < MUL or level == NEG else s)
            return r" \cdot ".join(parts)

        top = factors(p, num)
        text = rf"\frac{{{top}}}{{{factors(q, den)}}}" if (q != 1 or den) else top
        return ("-" + text, NEG) if coeff < 0 else (text, MUL)
    if isinstance(e, Add):
        if not e.args:
            return "0", ATOM
        parts = [to_latex(e.args[0])]
        for t in e.args[1:]:
            if _is_negative(t):
                parts.append(f"- {_lwrap(_negate(t), MUL)}")
            else:
                parts.append(f"+ {_lwrap(t, MUL)}")
        return " ".join(parts), ADD
    raise TypeError(f"not an expression: {e!r}")
