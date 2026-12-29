"""Abstract syntax tree node definitions.

Every node is a frozen dataclass, which gives us structural equality (two
parses of equivalent SQL compare ``==``), hashing, and a readable ``repr``
for free. Child collections are tuples so nodes stay immutable.

Generic traversal (:func:`walk`, :func:`iter_children`) is driven by
``dataclasses.fields`` so new node types need no visitor boilerplate.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Iterator, Optional, Union


@dataclass(frozen=True)
class Node:
    """Base class for all AST nodes."""


# ---------------------------------------------------------------------------
# Expressions
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Literal(Node):
    value: Union[int, float, str, bool, None]
    kind: str  # "number" | "string" | "bool" | "null"


@dataclass(frozen=True)
class Column(Node):
    name: str
    table: Optional[str] = None  # qualifier, e.g. the ``u`` in ``u.id``


@dataclass(frozen=True)
class Star(Node):
    """``*`` or ``t.*`` in a select list."""

    table: Optional[str] = None


@dataclass(frozen=True)
class Unary(Node):
    op: str  # "NOT" | "-" | "+"
    operand: Node


@dataclass(frozen=True)
class Binary(Node):
    op: str  # "OR" "AND" "=" "<>" "<" "<=" ">" ">=" "||" "+" "-" "*" "/" "%"
    left: Node
    right: Node


@dataclass(frozen=True)
class FuncCall(Node):
    name: str
    args: tuple[Node, ...] = ()
    distinct: bool = False  # COUNT(DISTINCT x)
    star: bool = False  # COUNT(*)


@dataclass(frozen=True)
class InList(Node):
    expr: Node
    items: tuple[Node, ...]
    negated: bool = False


@dataclass(frozen=True)
class InSubquery(Node):
    expr: Node
    query: "Select"
    negated: bool = False


@dataclass(frozen=True)
class Between(Node):
    expr: Node
    low: Node
    high: Node
    negated: bool = False


@dataclass(frozen=True)
class Like(Node):
    expr: Node
    pattern: Node
    negated: bool = False


@dataclass(frozen=True)
class IsNull(Node):
    expr: Node
    negated: bool = False  # IS NOT NULL


@dataclass(frozen=True)
class WhenClause(Node):
    condition: Node
    result: Node


@dataclass(frozen=True)
class Case(Node):
    operand: Optional[Node]  # CASE x WHEN ... (simple form) vs CASE WHEN ... (searched)
    whens: tuple[WhenClause, ...]
    else_: Optional[Node] = None


@dataclass(frozen=True)
class Exists(Node):
    query: "Select"


@dataclass(frozen=True)
class ScalarSubquery(Node):
    """A parenthesised SELECT used as a value, e.g. ``(SELECT MAX(x) FROM t)``."""

    query: "Select"


# ---------------------------------------------------------------------------
# FROM clause
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TableRef(Node):
    name: str
    schema: Optional[str] = None
    alias: Optional[str] = None


@dataclass(frozen=True)
class SubqueryRef(Node):
    query: "Select"
    alias: str


@dataclass(frozen=True)
class Join(Node):
    kind: str  # "INNER" | "LEFT" | "RIGHT" | "FULL" | "CROSS"
    left: Node  # TableRef | SubqueryRef | Join  (joins are left-deep)
    right: Node  # TableRef | SubqueryRef
    on: Optional[Node] = None
    using: tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# Statement
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SelectItem(Node):
    expr: Node
    alias: Optional[str] = None


@dataclass(frozen=True)
class OrderItem(Node):
    expr: Node
    desc: bool = False
    nulls: Optional[str] = None  # "FIRST" | "LAST"


@dataclass(frozen=True)
class Select(Node):
    items: tuple[SelectItem, ...]
    distinct: bool = False
    from_: tuple[Node, ...] = ()  # comma-separated FROM items
    where: Optional[Node] = None
    group_by: tuple[Node, ...] = ()
    having: Optional[Node] = None
    order_by: tuple[OrderItem, ...] = ()
    limit: Optional[Node] = None
    offset: Optional[Node] = None


# ---------------------------------------------------------------------------
# Generic traversal
# ---------------------------------------------------------------------------


def iter_children(node: Node) -> Iterator[Node]:
    """Yield the direct child nodes of ``node`` in field order."""
    for f in fields(node):
        value = getattr(node, f.name)
        if isinstance(value, Node):
            yield value
        elif isinstance(value, tuple):
            for item in value:
                if isinstance(item, Node):
                    yield item


def walk(node: Node) -> Iterator[Node]:
    """Pre-order depth-first traversal of the whole tree, including ``node``."""
    stack = [node]
    while stack:
        current = stack.pop()
        yield current
        # Reverse so children come out left-to-right.
        stack.extend(reversed(list(iter_children(current))))


def to_dict(node: object) -> object:
    """Convert an AST to plain dicts/lists, e.g. for JSON serialisation."""
    if isinstance(node, Node):
        out: dict[str, object] = {"type": type(node).__name__}
        for f in fields(node):
            out[f.name.rstrip("_")] = to_dict(getattr(node, f.name))
        return out
    if isinstance(node, tuple):
        return [to_dict(x) for x in node]
    return node
