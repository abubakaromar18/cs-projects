"""Error type shared by the lexer and the parser."""

from __future__ import annotations


class SQLSyntaxError(Exception):
    """Raised for any lexical or grammatical error.

    Carries a 1-based line/column so callers can point at the exact spot,
    and keeps the original source so :meth:`pretty` can draw a caret.
    """

    def __init__(self, message: str, line: int, col: int, source: str | None = None):
        super().__init__(f"{message} at line {line}, column {col}")
        self.message = message
        self.line = line
        self.col = col
        self.source = source

    def pretty(self) -> str:
        """Render the error with the offending source line and a caret."""
        head = f"SyntaxError: {self}"
        if not self.source:
            return head
        lines = self.source.splitlines() or [""]
        text = lines[self.line - 1] if 0 < self.line <= len(lines) else ""
        # Expand tabs so the caret lines up with what the user sees.
        prefix = text[: self.col - 1].expandtabs(4)
        return f"{head}\n  {text.expandtabs(4)}\n  {' ' * len(prefix)}^"
