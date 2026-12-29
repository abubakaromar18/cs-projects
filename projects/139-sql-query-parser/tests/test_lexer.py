import pytest

from sqlast import SQLSyntaxError, TokenType, tokenize


def kinds(sql):
    return [(t.type, t.value) for t in tokenize(sql)][:-1]  # drop EOF


def test_keywords_are_case_insensitive_and_upper_cased():
    assert kinds("select From") == [(TokenType.KEYWORD, "SELECT"), (TokenType.KEYWORD, "FROM")]


def test_identifiers_keep_spelling():
    assert kinds("userName _x1") == [(TokenType.IDENT, "userName"), (TokenType.IDENT, "_x1")]


def test_quoted_identifiers_escape_reserved_words():
    toks = tokenize('"order" `group` "a""b"')
    assert [(t.type, t.value, t.quoted) for t in toks[:-1]] == [
        (TokenType.IDENT, "order", True),
        (TokenType.IDENT, "group", True),
        (TokenType.IDENT, 'a"b', True),
    ]


@pytest.mark.parametrize("text", ["0", "42", "3.14", ".5", "1e10", "2.5E-3"])
def test_numbers(text):
    assert kinds(text) == [(TokenType.NUMBER, text)]


def test_number_followed_by_letter_is_an_error():
    with pytest.raises(SQLSyntaxError, match="invalid number"):
        tokenize("12abc")


def test_string_with_doubled_quote():
    assert kinds("'it''s'") == [(TokenType.STRING, "it's")]


def test_operators_longest_match():
    assert [v for _, v in kinds("<= >= <> != || < > = + - * / %")] == [
        "<=", ">=", "<>", "!=", "||", "<", ">", "=", "+", "-", "*", "/", "%",
    ]


def test_comments_are_skipped():
    sql = "SELECT -- line comment\n /* block\ncomment */ 1"
    assert kinds(sql) == [(TokenType.KEYWORD, "SELECT"), (TokenType.NUMBER, "1")]


def test_positions_are_tracked():
    toks = tokenize("SELECT\n  a,\n\tb")
    a, comma, b = toks[1], toks[2], toks[3]
    assert (a.line, a.col) == (2, 3)
    assert (comma.line, comma.col) == (2, 4)
    assert (b.line, b.col) == (3, 2)


def test_eof_token_always_present():
    toks = tokenize("   ")
    assert len(toks) == 1 and toks[0].type is TokenType.EOF


@pytest.mark.parametrize(
    "sql, message",
    [
        ("'abc", "unterminated string"),
        ('"abc', "unterminated quoted identifier"),
        ("/* never closed", "unterminated block comment"),
        ("SELECT #", "unexpected character '#'"),
        ('""', "empty quoted identifier"),
    ],
)
def test_lexical_errors(sql, message):
    with pytest.raises(SQLSyntaxError, match=message):
        tokenize(sql)
