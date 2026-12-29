"""The formatter is the parser's inverse: parse(to_sql(t)) == t."""

import pytest

from sqlast import parse, parse_expression, to_sql
from sqlast.nodes import Binary, Column, Literal, Unary

QUERIES = [
    "SELECT 1",
    "SELECT * FROM t",
    "SELECT DISTINCT a, b AS bee, t.* FROM s.t AS t",
    "select a from t1 join t2 on t1.id = t2.id left join t3 using (k) cross join t4",
    "SELECT a FROM t WHERE (a OR b) AND NOT (c OR d)",
    "SELECT a - (b - c), (a - b) - c, a / (b * c), -(a + b), - -a FROM t",
    "SELECT a FROM t WHERE a NOT BETWEEN b AND c + 1 AND d IS NOT NULL",
    "SELECT a FROM t WHERE (a = b) = c AND a = (b = c)",
    "SELECT a FROM t WHERE a IN (1, 2, 3) OR a NOT IN (SELECT x FROM u)",
    "SELECT a FROM t WHERE a LIKE 'it''s%' AND b NOT LIKE '%x' || c",
    "SELECT CASE WHEN a > 1 THEN 'big' WHEN a = 1 THEN 'one' ELSE NULL END AS size FROM t",
    "SELECT CASE status WHEN 1 THEN TRUE ELSE FALSE END FROM t",
    "SELECT dept, COUNT(DISTINCT emp), AVG(sal) FROM e GROUP BY dept HAVING COUNT(*) > 5",
    "SELECT a FROM t ORDER BY a DESC NULLS FIRST, b LIMIT 10 OFFSET 5",
    "SELECT s.n FROM (SELECT COUNT(*) AS n FROM t) s WHERE EXISTS (SELECT 1 FROM u WHERE u.id = s.n)",
    'SELECT "select", "has space", "Weird""Quote" FROM "order"',
    "SELECT (SELECT MAX(x) FROM u) + 1.5, 2.5e-3 FROM t",
    "SELECT a FROM t WHERE NOT a IS NULL AND (NOT b) IS NULL",
    "SELECT a FROM t WHERE (a BETWEEN 1 AND 2) BETWEEN FALSE AND TRUE",
]


@pytest.mark.parametrize("sql", QUERIES)
def test_round_trip(sql):
    tree = parse(sql)
    printed = to_sql(tree)
    assert parse(printed) == tree, printed
    # Printing is a fixed point after one normalisation step.
    assert to_sql(parse(printed)) == printed
    assert parse(to_sql(tree, pretty=True)) == tree


def test_minimal_parentheses():
    assert to_sql(parse_expression("(a + b) * c")) == "(a + b) * c"
    assert to_sql(parse_expression("a + (b * c)")) == "a + b * c"
    assert to_sql(parse_expression("((a))")) == "a"
    assert to_sql(parse_expression("(a AND b) OR c")) == "a AND b OR c"
    assert to_sql(parse_expression("a AND (b OR c)")) == "a AND (b OR c)"


def test_double_negation_does_not_become_comment():
    tree = Unary("-", Unary("-", Column("a")))
    assert to_sql(tree) == "- -a"
    assert parse_expression(to_sql(tree)) == tree


def test_pretty_layout():
    sql = to_sql(parse("select a from t where b group by a order by a limit 1"), pretty=True)
    assert sql.splitlines() == ["SELECT a", "FROM t", "WHERE b", "GROUP BY a", "ORDER BY a", "LIMIT 1"]


def _random_expr(rng, depth):
    """Build random expression trees to fuzz the printer/parser pair."""
    if depth == 0 or rng.random() < 0.2:
        return rng.choice([Column(rng.choice("xyz")), Literal(rng.randint(0, 9), "number")])
    if rng.random() < 0.15:
        return Unary(rng.choice(["NOT", "-"]), _random_expr(rng, depth - 1))
    op = rng.choice(["OR", "AND", "=", "<", "||", "+", "-", "*", "/"])
    return Binary(op, _random_expr(rng, depth - 1), _random_expr(rng, depth - 1))


def test_random_trees_round_trip():
    import random

    rng = random.Random(139)
    for _ in range(500):
        tree = _random_expr(rng, 5)
        assert parse_expression(to_sql(tree)) == tree, to_sql(tree)
