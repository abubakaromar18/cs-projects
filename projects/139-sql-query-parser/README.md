# 139 · SQL Query Parser

A from-scratch parser that turns SQL `SELECT` statements into a typed
**abstract syntax tree**, written in plain Python with no dependencies.
It has a hand-written lexer, a recursive-descent parser for clauses and joins,
and a precedence-climbing (Pratt-style) parser for expressions. On top of the
AST there is a **SQL pretty-printer** that inverts the parser, a tree viewer,
JSON export, and a small **semantic checker** like the "binder" phase of a
real query engine.

```text
$ sqlast "SELECT u.name, COUNT(*) AS n FROM users u LEFT JOIN orders o ON o.user_id = u.id
          WHERE u.active AND o.total > 10 GROUP BY u.name ORDER BY n DESC LIMIT 5"
Select
├── items
│   ├── SelectItem
│   │   └── expr: Column name='name' table='u'
│   └── SelectItem alias='n'
│       └── expr: FuncCall name='COUNT' star=True
├── from
│   └── Join kind='LEFT'
│       ├── left: TableRef name='users' alias='u'
│       ├── right: TableRef name='orders' alias='o'
│       └── on: Binary op='='
│           ├── left: Column name='user_id' table='o'
│           └── right: Column name='id' table='u'
├── where: Binary op='AND'
│   ├── left: Column name='active' table='u'
│   └── right: Binary op='>'
│       ├── left: Column name='total' table='o'
│       └── right: Literal value=10 kind='number'
├── group_by
│   └── Column name='name' table='u'
├── order_by
│   └── OrderItem desc=True
│       └── expr: Column name='n'
└── limit: Literal value=5 kind='number'
```

## Supported SQL

| Area | Syntax |
|---|---|
| Select list | `*`, `t.*`, expressions, `AS alias` or bare alias, `DISTINCT` / `ALL` |
| FROM | `schema.table [AS] alias`, comma lists, `(SELECT …) AS alias` |
| Joins | `[INNER] JOIN`, `LEFT/RIGHT/FULL [OUTER] JOIN`, `CROSS JOIN`, `ON expr`, `USING (a, b)` |
| Clauses | `WHERE`, `GROUP BY`, `HAVING`, `ORDER BY … ASC/DESC NULLS FIRST/LAST`, `LIMIT`, `OFFSET` |
| Operators | `OR AND NOT`, `= <> != < <= > >=`, `\|\|`, `+ - * / %`, unary `+ -` |
| Predicates | `IS [NOT] NULL`, `[NOT] IN (list)`, `[NOT] IN (SELECT …)`, `[NOT] BETWEEN … AND …`, `[NOT] LIKE` |
| Values | integers, decimals, exponents, `'strings'` with `''` escapes, `TRUE/FALSE/NULL` |
| Other | function calls, `COUNT(*)`, `COUNT(DISTINCT x)`, `CASE` (simple and searched), `EXISTS (…)`, scalar subqueries |
| Lexical | `-- line` and `/* block */` comments, `"quoted"` and `` `quoted` `` identifiers |

## CS concepts demonstrated

| Concept | Where |
|---|---|
| **Lexical analysis**: a hand-coded scanner (a DFA) with longest-match operators, escapes, comments and line/column tracking | `lexer.py` |
| **Recursive-descent parsing**: one method per grammar rule, with the EBNF in the module docstring | `parser.py` |
| **Precedence climbing / Pratt parsing**: 8 precedence levels and left associativity in a single loop | `Parser.parse_expr` |
| **Contextual keywords and bounded lookahead**: `FIRST`/`LAST` stay usable as column names; three tokens of lookahead tell `t.*` apart from `t.x` | `parse_order_item`, `parse_select_item` |
| **Immutable algebraic data types**: frozen dataclasses give structural equality and hashing | `nodes.py` |
| **Generic tree traversal**: pre-order DFS driven by `dataclasses.fields`, with no visitor boilerplate | `walk`, `iter_children` |
| **Pretty-printing as the inverse of parsing**: the printer adds parentheses only where precedence needs them, so `parse(to_sql(t)) == t` | `formatter.py` |
| **Property-based testing**: 500 random expression trees are printed and re-parsed | `tests/test_roundtrip.py` |
| **Semantic analysis / scopes**: GROUP BY validity, aggregates in WHERE, alias resolution and duplicate aliases, done per nested scope | `analysis.py` |
| **Error reporting**: precise positions, caret diagnostics and hints (e.g. "reserved word; quote it") | `errors.py` |

## Build, run, test

Needs Python 3.10+ (it uses `match` statements). There are no runtime dependencies.

```bash
make install        # pip install -e '.[dev]'   (installs pytest)
make test           # python -m pytest           -> 124 tests
make demo
```

Without installing, run `PYTHONPATH=src python3 -m sqlast …`.

### CLI

```text
sqlast [-f tree|json|sql|pretty|tokens] [--analyze] [SQL]     # reads stdin if SQL omitted
```

```text
$ sqlast -f pretty --analyze "select a, b from t1 join t2 using (id) where a in (select x from t3) and b between 1 and 9"
SELECT a, b
FROM t1 INNER JOIN t2 USING (id)
WHERE a IN (SELECT x FROM t3) AND b BETWEEN 1 AND 9

tables:    t1, t2, t3
columns:   a, b, x
depth:     2
warnings:  none

$ sqlast -f sql --analyze "SELECT d, name, COUNT(*) FROM emp e WHERE SUM(x) > 0 GROUP BY d"
SELECT d, name, COUNT(*) FROM emp AS e WHERE SUM(x) > 0 GROUP BY d
…
warnings:
  - aggregate SUM() is not allowed in WHERE
  - column name must appear in GROUP BY or be used in an aggregate

$ echo "SELECT a,
  FROM t" | sqlast
SyntaxError: expected expression, got 'FROM' at line 2, column 3
    FROM t
    ^
```

`-f json` prints the AST as nested objects (`{"type": "Select", "items": [...], ...}`),
and `-f tokens` prints the lexer output.

### Library

```python
from sqlast import parse, parse_expression, to_sql, format_tree, check, walk
from sqlast.nodes import Column

tree = parse("SELECT a FROM t WHERE (a + 1) * 2 > b")
print(to_sql(tree))                       # SELECT a FROM t WHERE (a + 1) * 2 > b
print([n.name for n in walk(tree) if isinstance(n, Column)])   # ['a', 'a', 'b']
parse_expression("a OR b AND c")          # Binary('OR', a, Binary('AND', b, c))
```

## Design notes

- **Grouping parentheses are not stored.** The shape of the tree already
  records the grouping. The printer works out the minimal parentheses again
  from each operator's precedence, so a right child at equal precedence gets
  wrapped (`a - (b - c)`).
- **`!=` is normalised to `<>`.** Both spellings give the same AST.
- **`BETWEEN` owns its `AND`.** The bounds are parsed above comparison
  precedence, so `a BETWEEN 1 AND 2 AND b` reads as `(a BETWEEN 1 AND 2) AND b`.
- **Identifiers keep their spelling.** The printer quotes a name only when it
  would not lex back as the same identifier (reserved words, spaces, quotes).
  One consequence: the case-sensitivity that quoting implies (`"MyCol"`) is
  not tracked.
- The semantic checker needs no schema, so it can only catch errors that are
  visible in the query's structure. Correlated references to an outer query
  are allowed.

## Possible extensions

- `UNION` / `INTERSECT` / `EXCEPT` and `WITH` (CTEs), as a `SetOp` node above `Select`
- `INSERT`, `UPDATE`, `DELETE`, and `CREATE TABLE` DDL
- Window functions: `OVER (PARTITION BY … ORDER BY …)`
- `CAST(x AS type)`, `::` casts, and bound parameters `?` / `$1`
- A schema-aware binder that resolves every column to a table and infers types
- A tiny executor: plan the AST into scan → filter → join → aggregate operators over in-memory tables
- Rewrite rules (constant folding, predicate pushdown) as AST → AST transforms
