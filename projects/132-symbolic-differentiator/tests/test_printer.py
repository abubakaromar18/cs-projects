import random

import pytest
from test_diff import random_expr

from symdiff import Mul, Num, Pow, Sym, evaluate, parse, simplify, to_latex, to_str


@pytest.mark.parametrize(
    "src, expected",
    [
        ("x - y", "x - y"),
        ("-x + 1", "-x + 1"),
        ("x - (y + z)", "x - y - z"),
        ("a - 2b", "a - 2*b"),
        ("x/2", "x/2"),
        ("-x/2", "-x/2"),
        ("1/(x*y)", "1/(x*y)"),
        ("2/(3x)", "2/(3*x)"),
        ("x^(1/2)", "sqrt(x)"),
        ("x^(3/2)", "x^(3/2)"),
        ("x^(-1/2)", "1/sqrt(x)"),
        ("(x+1)^2", "(x + 1)^2"),
        ("(-2)^x", "(-2)^x"),
        ("x^y^z", "x^y^z"),
        ("(x^y)^z", "(x^y)^z"),
        ("x^(2y)", "x^(2*y)"),
        ("-(x + 1)", "-x - 1"),
        ("y - (x + 1)*z", "-z*(x + 1) + y"),
    ],
)
def test_plain(src, expected):
    assert to_str(simplify(parse(src))) == expected


def test_unsimplified_trees_print_safely():
    x = Sym("x")
    e = Mul((x, Num(-2), Pow(x, Num(-1))))
    text = to_str(e)
    assert evaluate(parse(text), {"x": 3.0}) == evaluate(e, {"x": 3.0})


def test_round_trip_random():
    rng = random.Random(99)
    for _ in range(300):
        e = simplify(random_expr(rng, 4))
        text = to_str(e)
        assert simplify(parse(text)) == e, text


@pytest.mark.parametrize(
    "src, expected",
    [
        ("x^2/2", r"\frac{x^{2}}{2}"),
        ("sqrt(x) + pi", r"\sqrt{x} + \pi"),
        ("atan(x)", r"\arctan\left(x\right)"),
        ("-3/x", r"-\frac{3}{x}"),
        ("sin(x)^2", r"\left(\sin\left(x\right)\right)^{2}"),
        ("abs(t)", r"\left|t\right|"),
        ("x - 1/2", r"x - \frac{1}{2}"),
        ("theta*y", r"\mathrm{theta} \cdot y"),
    ],
)
def test_latex(src, expected):
    assert to_latex(simplify(parse(src))) == expected
