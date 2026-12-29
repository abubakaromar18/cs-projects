import pytest

from sqlast import parse, parse_expression
from sqlast.nodes import (
    Between,
    Binary,
    Case,
    Column,
    Exists,
    FuncCall,
    InList,
    InSubquery,
    IsNull,
    Join,
    Like,
    Literal,
    OrderItem,
    ScalarSubquery,
    Select,
    SelectItem,
    Star,
    SubqueryRef,
    TableRef,
    Unary,
    WhenClause,
)

a, b, c, d = (Column(x) for x in "abcd")


def num(n):
    return Literal(n, "number")


# -- select list ----------------------------------------------------------------


def test_minimal_select():
    assert parse("SELECT 1") == Select(items=(SelectItem(num(1)),))


def test_star_and_qualified_star():
    q = parse("SELECT *, t.* FROM t")
    assert q.items == (SelectItem(Star()), SelectItem(Star("t")))


def test_aliases_with_and_without_as():
    q = parse("SELECT a AS x, b y, u.c FROM t")
    assert q.items == (
        SelectItem(a, "x"),
        SelectItem(b, "y"),
        SelectItem(Column("c", "u")),
    )


def test_distinct_and_all():
    assert parse("SELECT DISTINCT a FROM t").distinct is True
    assert parse("SELECT ALL a FROM t").distinct is False


def test_trailing_semicolon_allowed():
    assert parse("SELECT 1;") == parse("SELECT 1")


# -- FROM / JOIN -----------------------------------------------------------------


def test_table_with_schema_and_alias():
    q = parse("SELECT * FROM public.users AS u")
    assert q.from_ == (TableRef("users", "public", "u"),)


def test_comma_separated_from():
    q = parse("SELECT * FROM a, b x")
    assert q.from_ == (TableRef("a"), TableRef("b", alias="x"))


@pytest.mark.parametrize(
    "kw, kind",
    [
        ("JOIN", "INNER"),
        ("INNER JOIN", "INNER"),
        ("LEFT JOIN", "LEFT"),
        ("LEFT OUTER JOIN", "LEFT"),
        ("RIGHT JOIN", "RIGHT"),
        ("FULL OUTER JOIN", "FULL"),
    ],
)
def test_join_kinds(kw, kind):
    q = parse(f"SELECT * FROM a {kw} b ON a.id = b.id")
    assert q.from_ == (
        Join(kind, TableRef("a"), TableRef("b"), Binary("=", Column("id", "a"), Column("id", "b"))),
    )


def test_cross_join_and_using():
    q = parse("SELECT * FROM a CROSS JOIN b JOIN c USING (id, k)")
    inner = Join("CROSS", TableRef("a"), TableRef("b"))
    assert q.from_ == (Join("INNER", inner, TableRef("c"), using=("id", "k")),)


def test_joins_are_left_deep():
    q = parse("SELECT * FROM a JOIN b ON x JOIN c ON y JOIN d ON z")
    j = q.from_[0]
    assert j.right == TableRef("d")
    assert j.left.right == TableRef("c")
    assert j.left.left.right == TableRef("b")
    assert j.left.left.left == TableRef("a")


def test_subquery_in_from():
    q = parse("SELECT s.n FROM (SELECT COUNT(*) AS n FROM t) AS s")
    sub = q.from_[0]
    assert isinstance(sub, SubqueryRef) and sub.alias == "s"
    assert sub.query.items[0] == SelectItem(FuncCall("COUNT", star=True), "n")


# -- other clauses ---------------------------------------------------------------


def test_full_clause_set():
    q = parse(
        "SELECT a, SUM(b) FROM t WHERE c > 0 GROUP BY a HAVING SUM(b) > 10 "
        "ORDER BY a DESC NULLS LAST, 2 LIMIT 10 OFFSET 20"
    )
    assert q.where == Binary(">", c, num(0))
    assert q.group_by == (a,)
    assert q.having == Binary(">", FuncCall("SUM", (b,)), num(10))
    assert q.order_by == (OrderItem(a, desc=True, nulls="LAST"), OrderItem(num(2)))
    assert q.limit == num(10) and q.offset == num(20)


def test_offset_without_limit():
    q = parse("SELECT a FROM t OFFSET 5")
    assert q.limit is None and q.offset == num(5)


def test_first_and_last_remain_usable_as_identifiers():
    q = parse("SELECT first, last FROM t ORDER BY first NULLS FIRST")
    assert q.items == (SelectItem(Column("first")), SelectItem(Column("last")))
    assert q.order_by[0].nulls == "FIRST"


# -- expressions: precedence and associativity -----------------------------------


@pytest.mark.parametrize(
    "sql, expected",
    [
        ("a + b * c", Binary("+", a, Binary("*", b, c))),
        ("a * b + c", Binary("+", Binary("*", a, b), c)),
        ("a - b - c", Binary("-", Binary("-", a, b), c)),
        ("a - (b - c)", Binary("-", a, Binary("-", b, c))),
        ("a OR b AND c", Binary("OR", a, Binary("AND", b, c))),
        ("NOT a AND b", Binary("AND", Unary("NOT", a), b)),
        ("NOT a = b", Unary("NOT", Binary("=", a, b))),
        ("a = b AND c < d", Binary("AND", Binary("=", a, b), Binary("<", c, d))),
        ("-a * b", Binary("*", Unary("-", a), b)),
        ("a || b = c", Binary("=", Binary("||", a, b), c)),
        ("a != b", Binary("<>", a, b)),
        ("a + b > c * d", Binary(">", Binary("+", a, b), Binary("*", c, d))),
    ],
)
def test_precedence(sql, expected):
    assert parse_expression(sql) == expected


def test_predicates():
    assert parse_expression("a IS NULL") == IsNull(a)
    assert parse_expression("a IS NOT NULL") == IsNull(a, negated=True)
    assert parse_expression("a IN (1, 2)") == InList(a, (num(1), num(2)))
    assert parse_expression("a NOT IN (b)") == InList(a, (b,), negated=True)
    assert parse_expression("a LIKE 'x%'") == Like(a, Literal("x%", "string"))
    assert parse_expression("a NOT LIKE b") == Like(a, b, negated=True)


def test_between_binds_its_own_and():
    expr = parse_expression("a BETWEEN 1 AND 2 AND b")
    assert expr == Binary("AND", Between(a, num(1), num(2)), b)


def test_between_bounds_can_be_arithmetic():
    expr = parse_expression("a NOT BETWEEN b + 1 AND c * 2")
    assert expr == Between(a, Binary("+", b, num(1)), Binary("*", c, num(2)), negated=True)


def test_predicate_applies_to_whole_arithmetic_expression():
    assert parse_expression("a + b IN (1)") == InList(Binary("+", a, b), (num(1),))


def test_literals():
    assert parse_expression("NULL") == Literal(None, "null")
    assert parse_expression("TRUE") == Literal(True, "bool")
    assert parse_expression("FALSE") == Literal(False, "bool")
    assert parse_expression("1.5") == Literal(1.5, "number")
    assert parse_expression("'hi'") == Literal("hi", "string")


def test_function_calls():
    assert parse_expression("now()") == FuncCall("now")
    assert parse_expression("COUNT(*)") == FuncCall("COUNT", star=True)
    assert parse_expression("COUNT(DISTINCT a)") == FuncCall("COUNT", (a,), distinct=True)
    assert parse_expression("coalesce(a, b, 0)") == FuncCall("coalesce", (a, b, num(0)))
    assert parse_expression("f(g(a))") == FuncCall("f", (FuncCall("g", (a,)),))


def test_case_searched_and_simple():
    searched = parse_expression("CASE WHEN a > 0 THEN 'pos' ELSE 'neg' END")
    assert searched == Case(
        None,
        (WhenClause(Binary(">", a, num(0)), Literal("pos", "string")),),
        Literal("neg", "string"),
    )
    simple = parse_expression("CASE a WHEN 1 THEN b WHEN 2 THEN c END")
    assert simple.operand == a and len(simple.whens) == 2 and simple.else_ is None


def test_subquery_expressions():
    assert isinstance(parse_expression("a IN (SELECT x FROM t)"), InSubquery)
    assert isinstance(parse_expression("EXISTS (SELECT 1)"), Exists)
    not_exists = parse_expression("NOT EXISTS (SELECT 1)")
    assert isinstance(not_exists, Unary) and isinstance(not_exists.operand, Exists)
    assert isinstance(parse_expression("(SELECT MAX(x) FROM t) + 1").left, ScalarSubquery)


def test_quoted_identifiers_allow_reserved_words():
    q = parse('SELECT "select" FROM "order" AS "group"')
    assert q.items[0].expr == Column("select")
    assert q.from_[0] == TableRef("order", alias="group")


def test_deep_nesting_correlated_subquery():
    q = parse(
        "SELECT name FROM emp e WHERE salary > "
        "(SELECT AVG(salary) FROM emp WHERE dept = e.dept)"
    )
    sub = q.where.right
    assert isinstance(sub, ScalarSubquery)
    assert sub.query.where == Binary("=", Column("dept"), Column("dept", "e"))
