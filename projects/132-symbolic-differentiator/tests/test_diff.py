import math
import random

import pytest
from conftest import numeric_derivative

from symdiff import (
    Add, Func, Mul, Num, Pow, Sym, derivative, diff, evaluate, free_symbols,
    gradient, jacobian, parse, simplify, taylor, to_str,
)


def d(src: str, var: str = "x", order: int = 1) -> str:
    return to_str(derivative(parse(src), var, order))


@pytest.mark.parametrize(
    "src, expected",
    [
        ("5", "0"),
        ("x", "1"),
        ("y", "0"),
        ("x^3", "3*x^2"),
        ("3x^2 + 2x + 1", "6*x + 2"),
        ("1/x", "-1/x^2"),
        ("sqrt(x)", "1/(2*sqrt(x))"),
        ("sin(x)", "cos(x)"),
        ("cos(x)", "-sin(x)"),
        ("tan(x)", "1/cos(x)^2"),
        ("exp(x)", "exp(x)"),
        ("e^x", "e^x"),
        ("2^x", "2^x*ln(2)"),
        ("ln(x)", "1/x"),
        ("log(x, 10)", "1/(x*ln(10))"),
        ("x^x", "x^x*(ln(x) + 1)"),
        ("x^2*sin(x)", "x^2*cos(x) + 2*x*sin(x)"),
        ("sin(x^2)", "2*x*cos(x^2)"),
        ("exp(2x)", "2*exp(2*x)"),
        ("(3x + 1)^5", "15*(3*x + 1)^4"),
        ("atan(x)", "1/(x^2 + 1)"),
        ("ln(sin(x))", "cos(x)/sin(x)"),
        ("sin(x)^2 + cos(x)^2", "0"),
        ("sinh(x)", "cosh(x)"),
        ("cosh(x)", "sinh(x)"),
    ],
)
def test_known_derivatives(src, expected):
    assert d(src) == expected


def test_higher_order():
    assert d("x^5", order=3) == "60*x^2"
    assert d("sin(x)", order=4) == "sin(x)"
    assert d("exp(3x)", order=2) == "9*exp(3*x)"
    assert d("x^3", order=4) == "0"
    assert d("x^2", order=0) == "x^2"
    with pytest.raises(ValueError):
        derivative(parse("x"), "x", -1)


def test_partial_derivatives_and_gradient():
    f = parse("x^2*y^3 + sin(x*y)")
    g = gradient(f)
    assert set(g) == {"x", "y"}
    assert to_str(g["x"]) == "2*x*y^3 + y*cos(x*y)"
    assert to_str(g["y"]) == "3*x^2*y^2 + x*cos(x*y)"


def test_jacobian():
    J = jacobian([parse("x*y"), parse("x + y^2")], ["x", "y"])
    assert [[to_str(c) for c in row] for row in J] == [["y", "x"], ["1", "2*y"]]


def test_raw_diff_is_unsimplified_but_equal():
    raw = diff(parse("x^2"), "x")
    assert raw != simplify(raw)
    assert to_str(simplify(raw)) == "2*x"


# -- numeric oracle ---------------------------------------------------------
NUMERIC_CASES = [
    "x^3 - 2x + 7",
    "sin(x) * cos(x)",
    "exp(-x^2/2)",
    "ln(x^2 + 1)",
    "x / (x^2 + 1)",
    "sqrt(x^2 + 3) * atan(x)",
    "x^x",
    "x^sin(x)",
    "tan(x/3) + tanh(x)",
    "asin(x/4) + acos(x/5)",
    "abs(x - 3) * x",
    "(2x + 1)^(5/2)",
    "log(x + 4, 3)",
    "exp(sin(ln(x + 2)))",
    "2^x * 3^(x^2)",
    "pi*x^2 + e^x",
    "cosh(x)^2 - sinh(x)^2",
]


@pytest.mark.parametrize("src", NUMERIC_CASES)
@pytest.mark.parametrize("x0", [0.3, 1.1, 2.7])
def test_matches_finite_difference(src, x0, close):
    f = parse(src)
    symbolic = evaluate(derivative(f, "x"), {"x": x0})
    close(symbolic, numeric_derivative(f, {"x": x0}, "x"), rel=1e-5, abs_=1e-6)


def test_second_derivative_numeric(close):
    f = parse("x^3*exp(x)")
    f2 = derivative(f, "x", 2)
    f1 = derivative(f, "x", 1)
    close(evaluate(f2, {"x": 0.7}), numeric_derivative(f1, {"x": 0.7}, "x"))


# -- randomized property test -----------------------------------------------
_FUNCS = ["sin", "cos", "exp", "atan", "sinh"]


def random_expr(rng: random.Random, depth: int):
    if depth == 0 or rng.random() < 0.2:
        return rng.choice([Sym("x"), Sym("x"), Sym("y"), Num(rng.randint(-3, 4))])
    kind = rng.choice(["add", "mul", "pow", "func", "div"])
    a = random_expr(rng, depth - 1)
    if kind == "add":
        return Add((a, random_expr(rng, depth - 1)))
    if kind == "mul":
        return Mul((a, random_expr(rng, depth - 1)))
    if kind == "div":
        return Mul((a, Pow(Add((random_expr(rng, depth - 1), Pow(Sym("x"), Num(2)), Num(2))), Num(-1))))
    if kind == "pow":
        return Pow(a, Num(rng.randint(0, 3)))
    return Func(rng.choice(_FUNCS), Mul((Num(1) if rng.random() < .5 else Num(-1), a)))


def test_random_expressions_against_oracle(close):
    rng = random.Random(1234)
    checked = 0
    for _ in range(300):
        f = random_expr(rng, 4)
        try:
            env = {"x": 0.37, "y": -0.61}
            expected = numeric_derivative(f, env, "x")
            if not math.isfinite(expected) or abs(expected) > 1e6:
                continue
        except (OverflowError, ValueError, ZeroDivisionError):
            continue
        got = evaluate(derivative(f, "x"), env)
        close(got, expected, rel=1e-4, abs_=1e-4)
        # simplification must preserve value too
        close(evaluate(simplify(f), env), evaluate(f, env), rel=1e-9, abs_=1e-9)
        checked += 1
    assert checked > 200


# -- Taylor series ----------------------------------------------------------
def test_taylor_known_series():
    assert to_str(taylor(parse("sin(x)"), "x", 0, 7)) == "-x^7/5040 + x^5/120 - x^3/6 + x"
    assert to_str(taylor(parse("exp(x)"), "x", 0, 4)) == "x^4/24 + x^3/6 + x^2/2 + x + 1"
    assert to_str(taylor(parse("1/(1-x)"), "x", 0, 3)) == "x^3 + x^2 + x + 1"
    assert to_str(taylor(parse("x^2"), "x", 0, 10)) == "x^2"


def test_taylor_about_other_point(close):
    t = taylor(parse("ln(x)"), "x", 1, 6)
    assert free_symbols(t) == {"x"}
    close(evaluate(t, {"x": 1.1}), math.log(1.1), rel=1e-8)
    with pytest.raises(ValueError):
        taylor(parse("x"), "x", 0, -1)
