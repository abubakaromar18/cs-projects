"""Backtracking N-Queens solver that narrates every decision it makes.

The solver places one queen per row. For each row it tries every column
left-to-right; a column is *safe* if no earlier queen shares its column or
either diagonal. Conflicts are checked in O(1) using three boolean sets:

* ``cols``   - columns already holding a queen
* ``diag1``  - "/" diagonals, identified by ``row + col``
* ``diag2``  - "\\" diagonals, identified by ``row - col``

Instead of only returning answers, :func:`solve_steps` is a *generator* that
yields a :class:`Step` event for each action (try, conflict, place, backtrack,
solution). A renderer can consume this stream to animate the search, and the
same stream lets tests verify the algorithm's behaviour precisely.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Iterator


class Action(str, Enum):
    """The kinds of events the search emits."""

    TRY = "try"              # considering a square
    CONFLICT = "conflict"    # square is attacked; skip it
    PLACE = "place"          # square is safe; queen placed
    BACKTRACK = "backtrack"  # queen removed after its subtree was exhausted
    SOLUTION = "solution"    # all N queens placed


@dataclass(frozen=True)
class Step:
    """A single event in the search.

    ``queens`` is a snapshot of the board *after* the action: ``queens[r]`` is
    the column of the queen in row ``r``. Its length is the number of queens
    currently on the board.
    """

    action: Action
    row: int
    col: int
    queens: tuple[int, ...]
    attackers: tuple[tuple[int, int], ...] = field(default=())


def attackers_of(queens: tuple[int, ...] | list[int], row: int, col: int) -> list[tuple[int, int]]:
    """Return the (row, col) of every placed queen that attacks ``(row, col)``.

    This is the slow, explanatory check used for visualisation; the solver
    itself uses the O(1) set lookups.
    """
    hits = []
    for r, c in enumerate(queens):
        if c == col or r - c == row - col or r + c == row + col:
            hits.append((r, c))
    return hits


def is_valid_solution(queens: tuple[int, ...] | list[int]) -> bool:
    """Check that ``queens`` is a complete, non-attacking placement."""
    n = len(queens)
    if sorted(queens) != list(range(n)):
        return False  # some column empty or doubled (also catches out-of-range)
    return (
        len({r + c for r, c in enumerate(queens)}) == n
        and len({r - c for r, c in enumerate(queens)}) == n
    )


def solve_steps(n: int, *, first_only: bool = False) -> Iterator[Step]:
    """Yield every step of a backtracking search on an ``n``x``n`` board.

    If ``first_only`` is true the generator stops right after the first
    SOLUTION event.
    """
    if n < 1:
        raise ValueError("n must be at least 1")

    queens: list[int] = []
    cols: set[int] = set()
    diag1: set[int] = set()
    diag2: set[int] = set()

    # Iterative DFS: ``next_col[row]`` is the next column to try in that row.
    # An explicit stack keeps the generator simple and avoids recursion limits.
    next_col = [0] * n
    row = 0
    while row >= 0:
        if row == n:
            yield Step(Action.SOLUTION, n - 1, queens[-1], tuple(queens))
            if first_only:
                return
            # Lift the last queen and keep searching the final row.
            row = n - 1
            removed = _pop(queens, cols, diag1, diag2, row)
            yield Step(Action.BACKTRACK, row, removed, tuple(queens))
            continue

        placed = False
        while next_col[row] < n:
            col = next_col[row]
            next_col[row] += 1
            snapshot = tuple(queens)
            yield Step(Action.TRY, row, col, snapshot)
            if col in cols or (row + col) in diag1 or (row - col) in diag2:
                yield Step(Action.CONFLICT, row, col, snapshot,
                           tuple(attackers_of(snapshot, row, col)))
                continue
            queens.append(col)
            cols.add(col)
            diag1.add(row + col)
            diag2.add(row - col)
            yield Step(Action.PLACE, row, col, tuple(queens))
            placed = True
            break

        if placed:
            row += 1
            if row < n:
                next_col[row] = 0
            continue

        # Row exhausted: undo the previous row's queen and resume there.
        row -= 1
        if row < 0:
            return
        removed = _pop(queens, cols, diag1, diag2, row)
        yield Step(Action.BACKTRACK, row, removed, tuple(queens))


# --- helpers -----------------------------------------------------------------

def _pop(queens: list[int], cols: set[int], diag1: set[int], diag2: set[int], row: int) -> int:
    """Remove the queen in ``row`` (the last one) and return its column."""
    col = queens.pop()
    cols.discard(col)
    diag1.discard(row + col)
    diag2.discard(row - col)
    return col


def solutions(n: int) -> Iterator[tuple[int, ...]]:
    """Yield every solution (as a column tuple) without step overhead."""
    for step in solve_steps(n):
        if step.action is Action.SOLUTION:
            yield step.queens


def count_solutions(n: int) -> int:
    """Count solutions with a fast bitmask search (no event stream).

    Each bit of ``cols``/``ld``/``rd`` marks an attacked square in the current
    row; shifting ``ld`` left and ``rd`` right moves the diagonal attacks down
    one row. ``avail & -avail`` isolates the lowest free square.
    """
    if n < 1:
        raise ValueError("n must be at least 1")
    full = (1 << n) - 1

    def go(cols: int, ld: int, rd: int) -> int:
        if cols == full:
            return 1
        total = 0
        avail = full & ~(cols | ld | rd)
        while avail:
            bit = avail & -avail
            avail ^= bit
            total += go(cols | bit, ((ld | bit) << 1) & full, (rd | bit) >> 1)
        return total

    return go(0, 0, 0)
