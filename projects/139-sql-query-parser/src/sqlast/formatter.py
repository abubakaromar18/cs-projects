"""Turn an AST back into SQL text (the inverse of parsing).

The printer inserts parentheses only where precedence requires them, so
``parse(to_sql(tree)) == tree`` holds for every tree the parser produces.
That round-trip property is the main correctness check in the test-suite.

Also provides :func:`format_tree`, an ASCII tree view of the AST.
"""

from __future__ import annotations

import re
from dataclasses import fields

from .lexer import KEYWORDS
from .nodes import (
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
    Node,
    OrderItem,
    ScalarSubquery,
    Select,
    SelectItem,
    Star,
    SubqueryRef,
    TableRef,
    Unary,
)
from .parser import BINARY_PRECEDENCE, PREC_CMP, PREC_NOT, PREC_UNARY

PREC_ATOM = 99
_BARE_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def quote_ident(name: str) -> str:
    """Quote an identifier only if it would not lex back as the same IDENT."""
    if _BARE_IDENT.match(name) and name.upper() not in KEYWORDS:
        return name
    return '"' + name.replace('"', '""') + '"'


# ---------------------------------------------------------------------------
# Expressions
# ---------------------------------------------------------------------------


def _wrap(node: Node, min_prec: int) -> str:
    """Format ``node``, parenthesising it if it binds looser than ``min_prec``."""
    text, prec = _expr(node)
    return f"({text})" if prec < min_prec else text


def _expr(node: Node) -> tuple[str, int]:
    """Return ``(sql_text, precedence_of_outermost_operator)``."""
    match node:
        case Literal(value=value, kind=kind):
            if kind == "null":
                return "NULL", PREC_ATOM
            if kind == "bool":
                return ("TRUE" if value else "FALSE"), PREC_ATOM
            if kind == "string":
                return "'" + str(value).replace("'", "''") + "'", PREC_ATOM
            return repr(value), PREC_ATOM
        case Column(name=name, table=table):
            text = quote_ident(name)
            return (f"{quote_ident(table)}.{text}" if table else text), PREC_ATOM
        case Star(table=table):
            return (f"{quote_ident(table)}.*" if table else "*"), PREC_ATOM
        case Unary(op="NOT", operand=operand):
            return f"NOT {_wrap(operand, PREC_NOT)}", PREC_NOT
        case Unary(op=op, operand=operand):
            inner = _wrap(operand, PREC_UNARY)
            # "- -x" must not become "--x", which would lex as a comment.
            sep = " " if inner[:1] in "+-" else ""
            return f"{op}{sep}{inner}", PREC_UNARY
        case Binary(op=op, left=left, right=right):
            prec = BINARY_PRECEDENCE[op]
            # Left-associative: an equal-precedence right child needs parens.
            return f"{_wrap(left, prec)} {op} {_wrap(right, prec + 1)}", prec
        case FuncCall(name=name, args=args, distinct=distinct, star=star):
            if star:
                inner = "*"
            else:
                inner = ("DISTINCT " if distinct else "") + ", ".join(_wrap(a, 0) for a in args)
            return f"{quote_ident(name)}({inner})", PREC_ATOM
        case InList(expr=expr, items=items, negated=negated):
            not_ = "NOT " if negated else ""
            body = ", ".join(_wrap(i, 0) for i in items)
            return f"{_wrap(expr, PREC_CMP)} {not_}IN ({body})", PREC_CMP
        case InSubquery(expr=expr, query=query, negated=negated):
            not_ = "NOT " if negated else ""
            return f"{_wrap(expr, PREC_CMP)} {not_}IN ({to_sql(query)})", PREC_CMP
        case Between(expr=expr, low=low, high=high, negated=negated):
            not_ = "NOT " if negated else ""
            return (
                f"{_wrap(expr, PREC_CMP)} {not_}BETWEEN "
                f"{_wrap(low, PREC_CMP + 1)} AND {_wrap(high, PREC_CMP + 1)}",
                PREC_CMP,
            )
        case Like(expr=expr, pattern=pattern, negated=negated):
            not_ = "NOT " if negated else ""
            return f"{_wrap(expr, PREC_CMP)} {not_}LIKE {_wrap(pattern, PREC_CMP + 1)}", PREC_CMP
        case IsNull(expr=expr, negated=negated):
            return f"{_wrap(expr, PREC_CMP)} IS {'NOT ' if negated else ''}NULL", PREC_CMP
        case Case(operand=operand, whens=whens, else_=else_):
            parts = ["CASE"]
            if operand is not None:
                parts.append(_wrap(operand, 0))
            for w in whens:
                parts.append(f"WHEN {_wrap(w.condition, 0)} THEN {_wrap(w.result, 0)}")
            if else_ is not None:
                parts.append(f"ELSE {_wrap(else_, 0)}")
            parts.append("END")
            return " ".join(parts), PREC_ATOM
        case Exists(query=query):
            return f"EXISTS ({to_sql(query)})", PREC_ATOM
        case ScalarSubquery(query=query):
            return f"({to_sql(query)})", PREC_ATOM
    raise TypeError(f"not an expression node: {type(node).__name__}")


# ---------------------------------------------------------------------------
# Clauses and statements
# ---------------------------------------------------------------------------


def _alias(alias: str | None) -> str:
    return f" AS {quote_ident(alias)}" if alias else ""


def _from_item(node: Node) -> str:
    match node:
        case TableRef(name=name, schema=schema, alias=alias):
            prefix = f"{quote_ident(schema)}." if schema else ""
            return prefix + quote_ident(name) + _alias(alias)
        case SubqueryRef(query=query, alias=alias):
            return f"({to_sql(query)}){_alias(alias)}"
        case Join(kind=kind, left=left, right=right, on=on, using=using):
            text = f"{_from_item(left)} {kind} JOIN {_from_item(right)}"
            if on is not None:
                text += f" ON {_wrap(on, 0)}"
            elif using:
                text += f" USING ({', '.join(quote_ident(c) for c in using)})"
            return text
    raise TypeError(f"not a FROM item: {type(node).__name__}")


def _select_item(item: SelectItem) -> str:
    return _wrap(item.expr, 0) + _alias(item.alias)


def _order_item(item: OrderItem) -> str:
    text = _wrap(item.expr, 0)
    if item.desc:
        text += " DESC"
    if item.nulls:
        text += f" NULLS {item.nulls}"
    return text


def to_sql(node: Node, pretty: bool = False) -> str:
    """Render a node as SQL. ``pretty`` puts each top-level clause on its own line."""
    if not isinstance(node, Select):
        if isinstance(node, (TableRef, SubqueryRef, Join)):
            return _from_item(node)
        return _wrap(node, 0)

    clauses = ["SELECT " + ("DISTINCT " if node.distinct else "") + ", ".join(map(_select_item, node.items))]
    if node.from_:
        clauses.append("FROM " + ", ".join(map(_from_item, node.from_)))
    if node.where is not None:
        clauses.append("WHERE " + _wrap(node.where, 0))
    if node.group_by:
        clauses.append("GROUP BY " + ", ".join(_wrap(e, 0) for e in node.group_by))
    if node.having is not None:
        clauses.append("HAVING " + _wrap(node.having, 0))
    if node.order_by:
        clauses.append("ORDER BY " + ", ".join(map(_order_item, node.order_by)))
    if node.limit is not None:
        clauses.append("LIMIT " + _wrap(node.limit, 0))
    if node.offset is not None:
        clauses.append("OFFSET " + _wrap(node.offset, 0))
    return ("\n" if pretty else " ").join(clauses)


# ---------------------------------------------------------------------------
# Tree view
# ---------------------------------------------------------------------------


def _is_scalar(value: object) -> bool:
    if isinstance(value, tuple):
        return all(isinstance(v, str) for v in value)
    return not isinstance(value, Node)


def _label(node: Node) -> str:
    parts = [type(node).__name__]
    for f in fields(node):
        value = getattr(node, f.name)
        if not _is_scalar(value):
            continue
        # Hide unset defaults (identity checks: 0 == False in Python), but
        # always show a literal's value, even NULL/FALSE.
        if isinstance(node, Literal) or not (value is None or value is False or value == ()):
            parts.append(f"{f.name.rstrip('_')}={value!r}")
    return " ".join(parts)


def _render(node: Node, prefix: str, lines: list[str]) -> None:
    entries = []
    for f in fields(node):
        value = getattr(node, f.name)
        if isinstance(value, Node) or (
            isinstance(value, tuple) and value and all(isinstance(v, Node) for v in value)
        ):
            entries.append((f.name.rstrip("_"), value))
    for i, (name, value) in enumerate(entries):
        last = i == len(entries) - 1
        branch, ext = ("└── ", "    ") if last else ("├── ", "│   ")
        if isinstance(value, Node):
            lines.append(f"{prefix}{branch}{name}: {_label(value)}")
            _render(value, prefix + ext, lines)
        else:
            lines.append(f"{prefix}{branch}{name}")
            for j, item in enumerate(value):
                item_last = j == len(value) - 1
                b2, e2 = ("└── ", "    ") if item_last else ("├── ", "│   ")
                lines.append(f"{prefix}{ext}{b2}{_label(item)}")
                _render(item, prefix + ext + e2, lines)


def format_tree(node: Node) -> str:
    """Render the AST as an indented box-drawing tree."""
    lines = [_label(node)]
    _render(node, "", lines)
    return "\n".join(lines)
