from fractions import Fraction

import pytest

from symdiff import Add, Const, Func, Mul, Num, ParseError, Pow, Sym, evaluate, parse, simplify


@pytest.mark.parametrize(
    "src, value",
    [
        ("1 + 2 * 3", 7),
        ("(1 + 2) * 3", 9),
        ("2^3^2", 512),          # right-associative
        ("2**3", 8),
        ("-2^2", -4),            # unary minus binds looser than ^
        ("2^-1", 0.5),
        ("10 - 4 - 3", 3),       # left-associative
        ("12 / 3 / 2", 2),
        ("2(3 + 4)", 14),        # implicit multiplication
        ("1.5e2", 150),
        (".5 + 0.25", 0.75),
        ("sqrt(16)", 4),
        ("log(8, 2)", 3),
        ("--3", 3),
        ("+4", 4),
    ],
)
def test_numeric_parse(src, value, close):
    close(evaluate(parse(src)), value)


def test_tree_shapes():
    x = Sym("x")
    assert parse("x - 1") == Add((x, Num(-1)))
    assert parse("x / y") == Mul((x, Pow(Sym("y"), Num(-1))))
    assert parse("-x") == Mul((Num(-1), x))
    assert parse("2x^2") == Mul((Num(2), Pow(x, Num(2))))
    assert parse("sqrt(x)") == Pow(x, Num(Fraction(1, 2)))
    assert parse("log(x)") == Func("ln", x)
    assert parse("pi") == Const("pi")
    assert parse("sin(x)cos(x)") == Mul((Func("sin", x), Func("cos", x)))


def test_decimals_are_exact():
    assert simplify(parse("0.1 + 0.2")) == Num(Fraction(3, 10))


def test_multi_letter_names_are_single_symbols():
    assert parse("rate") == Sym("rate")
    assert parse("x y") == Mul((Sym("x"), Sym("y")))


@pytest.mark.parametrize(
    "src, fragment",
    [
        ("", "empty"),
        ("x +", "end of input"),
        ("(x", "expected ')'"),
        ("x)", "unexpected ')'"),
        ("sin x", "needs parentheses"),
        ("sin(x, y)", "takes 1 argument"),
        ("3 $ 4", "unexpected character"),
        ("*x", "unexpected '*'"),
    ],
)
def test_errors(src, fragment):
    with pytest.raises(ParseError) as info:
        parse(src)
    assert fragment in str(info.value)


def test_error_position():
    with pytest.raises(ParseError) as info:
        parse("1 + $")
    assert info.value.pos == 4
