"""Convert Scheme values back into their textual representation."""

from __future__ import annotations

from typing import Any

from .types import NIL, Pair, String, Symbol

_QUOTE_PREFIX = {"quote": "'", "quasiquote": "`", "unquote": ",", "unquote-splicing": ",@"}


def to_string(value: Any, display: bool = False) -> str:
    """Render ``value``. With ``display=True`` strings print without quotes."""
    if value is True:
        return "#t"
    if value is False:
        return "#f"
    if isinstance(value, String):
        return value.value if display else repr(value)
    if isinstance(value, float):
        if value != value:
            return "+nan.0"
        if value in (float("inf"), float("-inf")):
            return "+inf.0" if value > 0 else "-inf.0"
        return repr(value)
    if value is NIL:
        return "()"
    if isinstance(value, Pair):
        # 'x shorthand for (quote x)
        if (
            isinstance(value.car, Symbol)
            and value.car in _QUOTE_PREFIX
            and isinstance(value.cdr, Pair)
            and value.cdr.cdr is NIL
        ):
            return _QUOTE_PREFIX[value.car] + to_string(value.cdr.car, display)
        parts = []
        node: Any = value
        while isinstance(node, Pair):
            parts.append(to_string(node.car, display))
            node = node.cdr
        if node is not NIL:
            parts.append(".")
            parts.append(to_string(node, display))
        return "(" + " ".join(parts) + ")"
    return str(value) if isinstance(value, (int, Symbol)) else repr(value)
