"""Turn solver steps into text boards for the terminal.

Rendering is kept pure (it returns strings) so it can be unit-tested and
reused; the CLI is responsible for printing, colour and timing.
"""

from __future__ import annotations

from .solver import Action, Step

QUEEN = "Q"
EMPTY = "."
TRY = "?"
CONFLICT = "x"
ATTACKER = "!"

# ANSI colours, only used when ``color=True``.
_RESET = "\033[0m"
_STYLES = {
    QUEEN: "\033[1;32m",      # bold green
    TRY: "\033[1;33m",        # bold yellow
    CONFLICT: "\033[1;31m",   # bold red
    ATTACKER: "\033[1;35m",   # bold magenta
}

_DESCRIPTIONS = {
    Action.TRY: "try      row {row}, col {col}",
    Action.CONFLICT: "conflict row {row}, col {col} (attacked by {who})",
    Action.PLACE: "place    row {row}, col {col}",
    Action.BACKTRACK: "backtrack: remove queen at row {row}, col {col}",
    Action.SOLUTION: "SOLUTION {queens}",
}


def board_cells(n: int, step: Step) -> list[list[str]]:
    """Build an n x n grid of cell symbols for ``step``."""
    grid = [[EMPTY] * n for _ in range(n)]
    for r, c in enumerate(step.queens):
        grid[r][c] = QUEEN
    for r, c in step.attackers:
        grid[r][c] = ATTACKER
    if step.action is Action.TRY:
        grid[step.row][step.col] = TRY
    elif step.action is Action.CONFLICT:
        grid[step.row][step.col] = CONFLICT
    return grid


def render_board(n: int, step: Step, *, color: bool = False) -> str:
    """Render ``step`` as a framed board with row/column labels."""
    grid = board_cells(n, step)
    width = len(str(n - 1))
    header = " " * (width + 1) + " ".join(_col_label(c) for c in range(n))
    lines = [header]
    for r, row in enumerate(grid):
        cells = " ".join(_paint(sym, color) for sym in row)
        lines.append(f"{r:>{width}} {cells}")
    return "\n".join(lines)


def render_solution(queens: tuple[int, ...], *, color: bool = False) -> str:
    """Render a finished placement (no highlights)."""
    n = len(queens)
    return render_board(n, Step(Action.SOLUTION, n - 1, queens[-1], queens), color=color)


def describe(step: Step) -> str:
    """One-line human description of a step."""
    who = ", ".join(f"({r},{c})" for r, c in step.attackers) or "-"
    return _DESCRIPTIONS[step.action].format(
        row=step.row, col=step.col, who=who, queens=list(step.queens)
    )


def _col_label(c: int) -> str:
    # Single-character labels keep the grid aligned: 0-9 then a-z.
    return "0123456789abcdefghijklmnopqrstuvwxyz"[c] if c < 36 else "#"


def _paint(sym: str, color: bool) -> str:
    if color and sym in _STYLES:
        return f"{_STYLES[sym]}{sym}{_RESET}"
    return sym
