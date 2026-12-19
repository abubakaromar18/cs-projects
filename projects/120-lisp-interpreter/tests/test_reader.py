import pytest

from schemy import SchemeError, parse, parse_all, to_string
from schemy.reader import is_balanced, tokenize
from schemy.types import NIL, Pair, String, Symbol


def test_tokenize_basic():
    assert tokenize("(+ 1 (* 2 3))") == ["(", "+", "1", "(", "*", "2", "3", ")", ")"]


def test_tokenize_skips_comments_and_keeps_strings():
    assert tokenize('; hi\n(display "a ; b")') == ["(", "display", '"a ; b"', ")"]


def test_parse_atoms():
    assert parse("42") == 42
    assert parse("-3.5") == -3.5
    assert parse("#t") is True and parse("#f") is False
    assert parse("foo") is Symbol("foo")
    assert parse('"hi\\n"') == String("hi\n")


def test_symbols_are_interned():
    assert Symbol("abc") is Symbol("abc")


def test_parse_nested_list():
    expr = parse("(a (b c) ())")
    assert isinstance(expr, Pair)
    assert to_string(expr) == "(a (b c) ())"
    assert parse("()") is NIL


def test_quote_shorthands():
    assert to_string(parse("'(1 2)")) == "'(1 2)"
    assert to_string(parse("`(a ,b ,@c)")) == "`(a ,b ,@c)"
    assert parse("'x").car is Symbol("quote")


def test_dotted_pair():
    p = parse("(1 . 2)")
    assert p.car == 1 and p.cdr == 2
    assert to_string(parse("(1 2 . 3)")) == "(1 2 . 3)"


def test_parse_all_multiple():
    assert len(list(parse_all("1 2 (3)"))) == 3


@pytest.mark.parametrize("src", ["(1 2", ")", '"open', "(1 . 2 3)"])
def test_syntax_errors(src):
    with pytest.raises(SchemeError):
        list(parse_all(src))


def test_is_balanced():
    assert is_balanced("(a (b))")
    assert not is_balanced("(define (f x)")


def test_python_only_number_spellings_are_symbols():
    for tok in ["inf", "nan", "1_000", "infinity"]:
        assert isinstance(parse(tok), Symbol)
    assert parse("+inf.0") == float("inf")
    assert parse("1e3") == 1000.0
    assert parse(".5") == 0.5
