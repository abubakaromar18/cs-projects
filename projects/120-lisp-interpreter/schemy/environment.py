"""Lexical environments: a chain of frames mapping symbols to values."""

from __future__ import annotations

from typing import Any

from .types import SchemeError, Symbol


class Environment:
    """One frame of bindings plus a link to the enclosing (outer) frame.

    Closures capture an Environment; because frames are shared by reference,
    ``set!`` on a captured variable is visible to every closure that shares it.
    """

    __slots__ = ("vars", "outer")

    def __init__(self, bindings: dict[Symbol, Any] | None = None, outer: "Environment | None" = None) -> None:
        self.vars: dict[Symbol, Any] = bindings if bindings is not None else {}
        self.outer = outer

    def find(self, name: Symbol) -> "Environment":
        """Return the innermost frame that binds ``name``."""
        env: Environment | None = self
        while env is not None:
            if name in env.vars:
                return env
            env = env.outer
        raise SchemeError(f"unbound variable: {name}")

    def lookup(self, name: Symbol) -> Any:
        return self.find(name).vars[name]

    def define(self, name: Symbol, value: Any) -> None:
        self.vars[name] = value

    def assign(self, name: Symbol, value: Any) -> None:
        """Implements ``set!``: mutate an *existing* binding."""
        self.find(name).vars[name] = value
