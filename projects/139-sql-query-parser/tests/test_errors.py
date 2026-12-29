import pytest

from sqlast import SQLSyntaxError, parse, parse_expression


@pytest.mark.parametrize(
    "sql, message",
    [
        ("", "expected SELECT, got end of input"),
        ("SELECT", "expected expression, got end of input"),
        ("SELECT a FROM", "expected table name"),
        ("SELECT a FROM t WHERE", "expected expression"),
        ("SELECT a FROM t GROUP a", "expected BY"),
        ("SELECT a b c FROM t", "unexpected 'c' after end of statement"),
        ("SELECT a FROM t LEFT JOIN u WHERE x", "expected ON or USING after LEFT JOIN"),
        ("SELECT a FROM t CROSS JOIN u ON x", "CROSS JOIN does not take a join condition"),
        ("SELECT a FROM (SELECT 1)", "subquery in FROM must have an alias"),
        ("SELECT a FROM (t)", "expected SELECT after '\\('"),
        ("SELECT (a + 1 FROM t", "expected '\\)', got 'FROM'"),
        ("SELECT a FROM t WHERE a IN ()", "IN list cannot be empty"),
        ("SELECT a FROM t WHERE a BETWEEN 1", "expected AND"),
        ("SELECT a FROM t WHERE a IS 5", "expected NULL"),
        ("SELECT CASE END", "CASE requires at least one WHEN"),
        ("SELECT CASE WHEN a THEN b", "expected END"),
        ("SELECT COUNT(DISTINCT) FROM t", "DISTINCT requires an argument"),
        ("SELECT a FROM t ORDER BY a NULLS MIDDLE", "expected FIRST or LAST"),
        ("SELECT a AS FROM t", "alias after AS"),
        ("SELECT a FROM order", 'reserved word; quote it as "order"'),
        ("SELECT a + * FROM t", r"'\*' is only allowed"),
        ("SELECT a FROM t WHERE t.* = 1", r"'t\.\*' is only allowed in a select list"),
        ("SELECT 1; SELECT 2", "unexpected 'SELECT' after end of statement"),
    ],
)
def test_syntax_errors(sql, message):
    with pytest.raises(SQLSyntaxError, match=message):
        parse(sql)


def test_error_position_and_pretty_caret():
    sql = "SELECT a,\n       b\nFROM t WHERE AND"
    with pytest.raises(SQLSyntaxError) as info:
        parse(sql)
    err = info.value
    assert (err.line, err.col) == (3, 14)
    lines = err.pretty().splitlines()
    assert lines[1] == "  FROM t WHERE AND"
    assert lines[2] == "  " + " " * 13 + "^"


def test_parse_expression_rejects_trailing_tokens():
    with pytest.raises(SQLSyntaxError, match="after expression"):
        parse_expression("a b")
