"""Command-line interface: ``nqueens`` / ``python -m nqueens``."""

from __future__ import annotations

import argparse
import sys
import time
from collections import Counter
from typing import Sequence, TextIO

from . import __version__
from .render import describe, render_board, render_solution
from .solver import Action, count_solutions, solutions, solve_steps

MAX_ANIMATE = 12  # step streams explode beyond this; keep the CLI responsive
MAX_LIST = 36     # column labels run out after 36


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="nqueens",
        description="Visualize backtracking on the N-Queens puzzle.",
    )
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    a = sub.add_parser("animate", help="show the search step by step")
    a.add_argument("n", type=int)
    a.add_argument("--delay", type=float, default=0.15, help="seconds between frames (0 = no wait)")
    a.add_argument("--all", action="store_true", help="keep going after the first solution")
    a.add_argument("--max-steps", type=int, default=0, help="stop after this many steps (0 = no limit)")
    a.add_argument("--no-clear", action="store_true", help="print frames one after another instead of redrawing")
    _color_flag(a)

    s = sub.add_parser("solutions", help="print every solution board")
    s.add_argument("n", type=int)
    s.add_argument("--limit", type=int, default=0, help="print at most this many (0 = all)")
    _color_flag(s)

    c = sub.add_parser("count", help="count solutions (fast bitmask search)")
    c.add_argument("n", type=int)

    st = sub.add_parser("stats", help="summarize how much work backtracking does")
    st.add_argument("n", type=int)
    return p


def _color_flag(p: argparse.ArgumentParser) -> None:
    p.add_argument("--color", choices=["auto", "always", "never"], default="auto")


def _use_color(choice: str, out: TextIO) -> bool:
    if choice == "always":
        return True
    if choice == "never":
        return False
    return hasattr(out, "isatty") and out.isatty()


def _check_n(n: int, upper: int, what: str) -> None:
    if n < 1:
        raise SystemExit("error: n must be at least 1")
    if n > upper:
        raise SystemExit(f"error: {what} supports n <= {upper}")


def cmd_animate(args, out: TextIO) -> int:
    _check_n(args.n, MAX_ANIMATE, "animate")
    color = _use_color(args.color, out)
    redraw = not args.no_clear and out.isatty() if hasattr(out, "isatty") else False
    found = 0
    for i, step in enumerate(solve_steps(args.n, first_only=not args.all), start=1):
        if redraw:
            out.write("\033[H\033[2J")  # cursor home + clear screen
        out.write(f"step {i}: {describe(step)}\n")
        out.write(render_board(args.n, step, color=color) + "\n\n")
        out.flush()
        if step.action is Action.SOLUTION:
            found += 1
        if args.max_steps and i >= args.max_steps:
            out.write(f"stopped after {i} steps\n")
            break
        if args.delay > 0:
            time.sleep(args.delay)
    out.write(f"solutions found: {found}\n")
    return 0


def cmd_solutions(args, out: TextIO) -> int:
    _check_n(args.n, MAX_LIST, "solutions")
    color = _use_color(args.color, out)
    shown = 0
    for shown, q in enumerate(solutions(args.n), start=1):
        out.write(f"#{shown}: {list(q)}\n{render_solution(q, color=color)}\n\n")
        if args.limit and shown >= args.limit:
            break
    out.write(f"{shown} solution(s) shown\n")
    return 0


def cmd_count(args, out: TextIO) -> int:
    _check_n(args.n, 32, "count")
    out.write(f"{count_solutions(args.n)}\n")
    return 0


def cmd_stats(args, out: TextIO) -> int:
    _check_n(args.n, MAX_ANIMATE, "stats")
    tally = Counter(step.action for step in solve_steps(args.n))
    brute = args.n ** args.n  # one queen per row, any column
    out.write(f"n = {args.n}\n")
    for action in Action:
        out.write(f"  {action.value:<10}{tally[action]:>10}\n")
    out.write(f"  squares tried {tally[Action.TRY]} vs {brute} brute-force placements\n")
    return 0


COMMANDS = {
    "animate": cmd_animate,
    "solutions": cmd_solutions,
    "count": cmd_count,
    "stats": cmd_stats,
}


def main(argv: Sequence[str] | None = None, out: TextIO | None = None) -> int:
    args = build_parser().parse_args(argv)
    out = out or sys.stdout
    try:
        return COMMANDS[args.command](args, out)
    except KeyboardInterrupt:
        out.write("\ninterrupted\n")
        return 130


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
