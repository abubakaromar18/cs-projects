"""Core data types for the interpreter.

Scheme values map onto Python values where that is natural:

* numbers   -> int / float
* strings   -> str (wrapped in ``String`` so they are distinct from symbols)
* booleans  -> bool
* lists     -> ``Pair`` chains terminated by ``NIL``
* symbols   -> ``Symbol`` (interned, so identity comparison works)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Iterable, Iterator


class SchemeError(Exception):
    """Raised for any error in a Scheme program (syntax or runtime)."""


class Symbol(str):
    """An interned identifier. ``Symbol("x") is Symbol("x")`` holds."""

    _table: dict[str, "Symbol"] = {}

    def __new__(cls, name: str) -> "Symbol":
        sym = cls._table.get(name)
        if sym is None:
            sym = super().__new__(cls, name)
            cls._table[name] = sym
        return sym

    def __repr__(self) -> str:
        return str(self)


class String:
    """A mutable-free Scheme string, kept distinct from Symbol."""

    __slots__ = ("value",)

    def __init__(self, value: str) -> None:
        self.value = value

    def __eq__(self, other: object) -> bool:
        return isinstance(other, String) and other.value == self.value

    def __hash__(self) -> int:
        return hash(("str", self.value))

    def __repr__(self) -> str:
        escaped = self.value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
        return f'"{escaped}"'


class _Nil:
    """The empty list. A singleton."""

    _instance: "_Nil | None" = None

    def __new__(cls) -> "_Nil":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __iter__(self) -> Iterator[Any]:
        return iter(())

    def __bool__(self) -> bool:  # Python-side convenience only; Scheme truthiness is separate
        return False

    def __repr__(self) -> str:
        return "()"


NIL = _Nil()


@dataclass(eq=False)
class Pair:
    """A cons cell."""

    car: Any
    cdr: Any

    def __iter__(self) -> Iterator[Any]:
        """Iterate over a *proper* list; raise on improper tails."""
        node: Any = self
        while isinstance(node, Pair):
            yield node.car
            node = node.cdr
        if node is not NIL:
            raise SchemeError("expected a proper list")

    def __repr__(self) -> str:
        from .printer import to_string

        return to_string(self)


class Unspecified:
    """Value returned by forms with no useful result (define, set!, display)."""

    _instance: "Unspecified | None" = None

    def __new__(cls) -> "Unspecified":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __repr__(self) -> str:
        return "#<unspecified>"


UNSPECIFIED = Unspecified()


@dataclass(eq=False)
class Lambda:
    """A user-defined procedure: parameters, body and captured environment (a closure)."""

    params: list[Symbol]
    rest: Symbol | None  # name bound to extra args for variadic lambdas
    body: Any  # a Pair list of body expressions
    env: Any  # the defining Environment
    name: str = "lambda"

    def __repr__(self) -> str:
        return f"#<procedure {self.name}>"


@dataclass(eq=False)
class Primitive:
    """A procedure implemented in Python."""

    fn: Callable[..., Any]
    name: str

    def __repr__(self) -> str:
        return f"#<primitive {self.name}>"


def from_iterable(items: Iterable[Any], tail: Any = NIL) -> Any:
    """Build a Scheme list from a Python iterable."""
    result = tail
    for item in reversed(list(items)):
        result = Pair(item, result)
    return result


def is_true(value: Any) -> bool:
    """Scheme truthiness: only #f is false."""
    return value is not False
