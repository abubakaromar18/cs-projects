from fractions import Fraction

import pytest

from symdiff import Num, Sym, parse, simplify, to_str


def s(src: str) -> str:
    return to_str(simplify(parse(src)))


@pytest.mark.parametrize(
    "src, expected",
    [
        ("2 + 3 * 4", "14"),
        ("1/3 + 1/6", "1/2"),
        ("x + 0", "x"),
        ("x * 1", "x"),
        ("0 * sin(x)", "0"),
        ("x - x", "0"),
        ("2x + 3x", "5*x"),
        ("x + y - x", "y"),
        ("x * x", "x^2"),
        ("x * x^2 * x^-3", "1"),
        ("x / x", "1"),
        ("x^0", "1"),
        ("x^1", "x"),
        ("1^x", "1"),
        ("0^3", "0"),
        ("(x^2)^3", "x^6"),
        ("(2x)^3", "8*x^3"),
        ("sqrt(4)", "2"),
        ("8^(1/3)", "2"),
        ("(4/9)^(1/2)", "2/3"),
        ("2^(1/2) * 2^(1/2)", "2"),
        ("ln(1)", "0"),
        ("ln(e)", "1"),
        ("ln(exp(x))", "x"),
        ("exp(ln(x))", "x"),
        ("ln(e^x)", "x"),
        ("sin(0) + cos(0)", "1"),
        ("cos(pi)", "-1"),
        ("x*y - y*x", "0"),            # commutativity via canonical order
        ("3*x*y + 2*y*x", "5*x*y"),
        ("x + x^2 + 1 + x^3", "x^3 + x^2 + x + 1"),
        ("--x", "x"),
        ("2^x * 2^x", "2^(2*x)"),
        ("abs(-3)", "3"),
    ],
)
def test_rewrites(src, expected):
    assert s(src) == expected


def test_irrational_roots_stay_symbolic():
    assert s("sqrt(2)") == "sqrt(2)"
    assert s("(-8)^(1/3)") == "(-8)^(1/3)"


def test_division_by_zero_left_unevaluated():
    # Folding 0^-1 would raise; the simplifier keeps it as an expression.
    assert s("0^-1") == "1/0"


def test_idempotent():
    for src in ["x^2*sin(x) + 3x - x", "(x+1)^2 * (x+1)^-1", "exp(x)*exp(x)"]:
        once = simplify(parse(src))
        assert simplify(once) == once


def test_simplified_is_hashable_and_canonical():
    a = simplify(parse("y*x + 2"))
    b = simplify(parse("2 + x*y"))
    assert a == b and hash(a) == hash(b)


def test_operator_overloading_builds_trees():
    x = Sym("x")
    e = simplify((x + 1) * (x + 1) - 2 * x / x)
    assert to_str(e) == "(x + 1)^2 - 2"
    assert simplify(x / 2 + x / 2) == x
    assert simplify(Num(Fraction(1, 2)) + 0.5) == Num(1)
