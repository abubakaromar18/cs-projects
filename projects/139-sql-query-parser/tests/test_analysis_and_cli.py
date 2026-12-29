import io
import json

from sqlast import check, format_tree, parse, referenced_columns, referenced_tables, subquery_depth, walk
from sqlast.cli import main
from sqlast.nodes import Column


def messages(sql):
    return [d.message for d in check(parse(sql))]


def test_referenced_tables_and_columns():
    q = parse("SELECT u.name FROM s.users u JOIN orders o ON o.uid = u.id WHERE x IN (SELECT y FROM z)")
    assert referenced_tables(q) == ["s.users", "orders", "z"]
    assert referenced_columns(q) == ["u.name", "o.uid", "u.id", "x", "y"]


def test_subquery_depth():
    assert subquery_depth(parse("SELECT 1")) == 1
    assert subquery_depth(parse("SELECT (SELECT 1 FROM (SELECT 2) s) FROM t")) == 3


def test_walk_is_preorder():
    q = parse("SELECT a + b FROM t")
    cols = [n.name for n in walk(q) if isinstance(n, Column)]
    assert cols == ["a", "b"]


def test_clean_query_has_no_diagnostics():
    assert messages("SELECT d, COUNT(*) FROM e GROUP BY d HAVING SUM(s) > 1") == []
    assert messages("SELECT e.a FROM emp e JOIN dept ON dept.id = e.d") == []


def test_ungrouped_column():
    assert messages("SELECT d, name, COUNT(*) FROM e GROUP BY d") == [
        "column name must appear in GROUP BY or be used in an aggregate"
    ]


def test_grouped_expression_counts_as_grouped():
    assert messages("SELECT a + 1, COUNT(*) FROM t GROUP BY a + 1") == []


def test_aggregate_in_where():
    assert messages("SELECT a FROM t WHERE SUM(a) > 1") == ["aggregate SUM() is not allowed in WHERE"]


def test_unknown_qualifier_and_duplicate_alias():
    assert messages("SELECT x.a FROM t") == ["unknown table or alias 'x' in x.a"]
    assert messages("SELECT 1 FROM t a JOIN u a ON TRUE") == [
        "table name or alias 'a' specified more than once"
    ]


def test_nested_query_checked_once():
    msgs = messages("SELECT 1 FROM (SELECT (SELECT n, COUNT(*) FROM q) AS v FROM r) s")
    assert msgs == ["column n must appear in GROUP BY or be used in an aggregate"]


def test_correlated_reference_is_not_flagged():
    assert messages("SELECT 1 FROM emp e WHERE EXISTS (SELECT 1 FROM d WHERE d.id = e.d)") == []


def test_format_tree_shape():
    text = format_tree(parse("SELECT a FROM t"))
    assert text.splitlines() == [
        "Select",
        "├── items",
        "│   └── SelectItem",
        "│       └── expr: Column name='a'",
        "└── from",
        "    └── TableRef name='t'",
    ]


def test_cli_json(capsys):
    assert main(["-f", "json", "SELECT a FROM t"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["type"] == "Select"
    assert data["from"][0] == {"type": "TableRef", "name": "t", "schema": None, "alias": None}


def test_cli_reads_stdin_and_analyzes(capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO("select x.a from t"))
    assert main(["-f", "sql", "--analyze"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("SELECT x.a FROM t\n")
    assert "unknown table or alias 'x'" in out


def test_cli_tokens(capsys):
    assert main(["-f", "tokens", "SELECT 1"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0].split() == ["1:1", "KEYWORD", "'SELECT'"]
    assert out[-1].split()[1] == "EOF"


def test_cli_syntax_error(capsys):
    assert main(["SELECT FROM"]) == 1
    err = capsys.readouterr().err
    assert "expected expression, got 'FROM'" in err and "^" in err
