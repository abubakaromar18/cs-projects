"""Static analysis over the AST: the kind of thing a query planner's
binder / semantic-check phase does before execution.

All functions are pure tree walks; none of them needs a database.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .nodes import (
    Column,
    Exists,
    FuncCall,
    InSubquery,
    Join,
    Node,
    ScalarSubquery,
    Select,
    SubqueryRef,
    TableRef,
    iter_children,
    walk,
)

AGGREGATES = frozenset({"COUNT", "SUM", "AVG", "MIN", "MAX"})

_SUBQUERY_NODES = (SubqueryRef, InSubquery, Exists, ScalarSubquery)


def is_aggregate(node: Node) -> bool:
    return isinstance(node, FuncCall) and node.name.upper() in AGGREGATES


def _walk_same_scope(node: Node):
    """Pre-order walk that does not descend into nested SELECTs."""
    yield node
    for child in iter_children(node):
        if isinstance(child, Select):
            continue
        yield from _walk_same_scope(child)


def _nested_selects(select: Select):
    """SELECTs nested directly inside ``select`` (one level down)."""
    for node in _walk_same_scope(select):
        for child in iter_children(node):
            if isinstance(child, Select):
                yield child


def referenced_tables(query: Node) -> list[str]:
    """Every base table named anywhere in the query, in order, de-duplicated."""
    seen: dict[str, None] = {}
    for node in walk(query):
        if isinstance(node, TableRef):
            qualified = f"{node.schema}.{node.name}" if node.schema else node.name
            seen.setdefault(qualified, None)
    return list(seen)


def referenced_columns(query: Node) -> list[str]:
    """Every column reference (``t.c`` or ``c``), in order, de-duplicated."""
    seen: dict[str, None] = {}
    for node in walk(query):
        if isinstance(node, Column):
            seen.setdefault(f"{node.table}.{node.name}" if node.table else node.name, None)
    return list(seen)


def subquery_depth(query: Node) -> int:
    """Maximum nesting depth of SELECTs (a flat query has depth 1)."""
    own = 1 if isinstance(query, Select) else 0
    return own + max((subquery_depth(c) for c in iter_children(query)), default=0)


def table_aliases(select: Select) -> dict[str, str]:
    """Map each name usable as a qualifier in this SELECT's scope to its source."""
    out: dict[str, str] = {}

    def visit(item: Node) -> None:
        if isinstance(item, TableRef):
            out[item.alias or item.name] = item.name
        elif isinstance(item, SubqueryRef):
            out[item.alias] = "<subquery>"
        elif isinstance(item, Join):
            visit(item.left)
            visit(item.right)

    for item in select.from_:
        visit(item)
    return out


@dataclass
class Diagnostic:
    message: str
    node: Node = field(repr=False)


def _ungrouped_columns(expr: Node, group_by: tuple[Node, ...]) -> list[Column]:
    """Columns in ``expr`` that are neither grouped nor inside an aggregate."""
    if expr in group_by:  # structural equality: the whole expression is grouped
        return []
    if is_aggregate(expr) or isinstance(expr, Select) or isinstance(expr, _SUBQUERY_NODES):
        return []
    if isinstance(expr, Column):
        return [expr]
    found: list[Column] = []
    for child in iter_children(expr):
        found.extend(_ungrouped_columns(child, group_by))
    return found


def check(select: Select) -> list[Diagnostic]:
    """Semantic checks that need no schema. Nested SELECTs are checked too.

    * aggregates are not allowed in WHERE / GROUP BY
    * in a grouped query, every selected column must be grouped or aggregated
    * a qualifier like ``x.col`` must refer to a table or alias in scope
    * the same alias must not be introduced twice in one FROM clause
    """
    diags: list[Diagnostic] = []

    for clause, exprs in (("WHERE", (select.where,)), ("GROUP BY", select.group_by)):
        for expr in exprs:
            if expr is None:
                continue
            for node in _walk_same_scope(expr):
                if is_aggregate(node):
                    diags.append(Diagnostic(f"aggregate {node.name}() is not allowed in {clause}", node))

    grouped = bool(select.group_by) or any(
        is_aggregate(n) for item in select.items for n in _walk_same_scope(item)
    ) or select.having is not None
    if grouped:
        for item in select.items:
            for col in _ungrouped_columns(item.expr, select.group_by):
                diags.append(
                    Diagnostic(
                        f"column {_col_name(col)} must appear in GROUP BY or be used in an aggregate",
                        col,
                    )
                )

    # Duplicate aliases / unknown qualifiers in this scope.
    names: list[str] = []

    def collect(item: Node) -> None:
        if isinstance(item, TableRef):
            names.append(item.alias or item.name)
        elif isinstance(item, SubqueryRef):
            names.append(item.alias)
        elif isinstance(item, Join):
            collect(item.left)
            collect(item.right)

    for item in select.from_:
        collect(item)
    lowered = [n.lower() for n in names]
    for n in sorted({n for n in lowered if lowered.count(n) > 1}):
        diags.append(Diagnostic(f"table name or alias {n!r} specified more than once", select))

    if select.from_:
        in_scope = set(lowered)
        for node in _walk_same_scope(select):
            if isinstance(node, Column) and node.table and node.table.lower() not in in_scope:
                diags.append(Diagnostic(f"unknown table or alias {node.table!r} in {_col_name(node)}", node))

    # Recurse into nested queries (correlated references to outer aliases
    # are not tracked, so nested unknown-qualifier checks stay conservative).
    for nested in _nested_selects(select):
        diags.extend(d for d in check(nested) if "unknown table" not in d.message)

    return diags


def _col_name(col: Column) -> str:
    return f"{col.table}.{col.name}" if col.table else col.name
