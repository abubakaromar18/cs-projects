"""Command-line interface.

    symdiff "x^2*sin(x)"                  derivative w.r.t. the only variable
    symdiff "x^2*y^3" -x x -x y           partial derivatives
    symdiff "x^5" -n 3                    third derivative
    symdiff "x^3" --at x=2                also evaluate the result numerically
    symdiff "sin(x)" --taylor 7           Taylor polynomial about 0
    symdiff "(x+1)^2 - (x+1)^2" --simplify   simplify only
    symdiff "x^2/2" --latex               LaTeX output
    symdiff                                interactive REPL (reads stdin)
"""

from __future__ import annotations

import argparse
import sys
from typing import Sequence

from .diff import derivative, taylor
from .expr import Expr, evaluate, free_symbols
from .parser import ParseError, parse
from .printer import to_latex, to_str
from .simplify import simplify


def _parse_bindings(text: str) -> dict[str, float]:
    """'x=1, y=pi/2' -> {'x': 1.0, 'y': 1.5707...} (values may be expressions)."""
    env: dict[str, float] = {}
    for item in filter(None, (s.strip() for s in text.split(","))):
        name, sep, value = item.partition("=")
        if not sep or not name.strip():
            raise ValueError(f"bad binding {item!r}; expected name=value")
        env[name.strip()] = evaluate(simplify(parse(value)))
    return env


def _choose_vars(e: Expr, requested: list[str] | None) -> list[str]:
    if requested:
        return requested
    names = sorted(free_symbols(e))
    if len(names) == 1:
        return names
    if not names:
        return ["x"]  # derivative of a constant is 0 w.r.t. anything
    raise ValueError(f"expression has several variables ({', '.join(names)}); pick with -x")


def run(args: argparse.Namespace) -> list[str]:
    """Compute the output lines for one expression."""
    fmt = to_latex if args.latex else to_str
    expr = parse(args.expression)
    env = _parse_bindings(args.at) if args.at else None

    def show(label: str, result: Expr) -> str:
        line = f"{label}{fmt(result)}"
        if env is not None:
            line += f"    = {evaluate(result, env):.12g}"
        return line

    if args.simplify:
        return [show("", simplify(expr))]

    variables = _choose_vars(expr, args.var)
    if args.taylor is not None:
        if len(variables) != 1:
            raise ValueError("--taylor needs exactly one variable")
        point = simplify(parse(args.point))
        return [show("", taylor(expr, variables[0], point, args.taylor))]

    lines = []
    for v in variables:
        result = derivative(expr, v, order=args.order, simplify=not args.no_simplify)
        prime = f"d/d{v}" if args.order == 1 else f"d^{args.order}/d{v}^{args.order}"
        label = f"{prime}: " if len(variables) > 1 else ""
        lines.append(show(label, result))
    return lines


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="symdiff",
        description="Symbolic differentiation and simplification.",
        epilog='examples: symdiff "x^2*sin(x)"   symdiff "x*y^2" -x x -x y   symdiff "e^x" --taylor 4',
    )
    p.add_argument("expression", nargs="?", help="expression; omit to start a REPL")
    p.add_argument("-x", "--var", action="append", metavar="VAR",
                   help="differentiate with respect to VAR (repeat for partials)")
    p.add_argument("-n", "--order", type=int, default=1, help="derivative order (default 1)")
    p.add_argument("--at", metavar="BINDINGS", help="evaluate the result, e.g. --at x=2,y=pi/3")
    p.add_argument("--simplify", action="store_true", help="only simplify, do not differentiate")
    p.add_argument("--taylor", type=int, metavar="N", help="Taylor polynomial up to degree N")
    p.add_argument("--point", default="0", help="expansion point for --taylor (default 0)")
    p.add_argument("--no-simplify", action="store_true", help="print the raw derivative tree")
    p.add_argument("--latex", action="store_true", help="LaTeX output")
    return p


def repl(args: argparse.Namespace, stdin=sys.stdin, stdout=sys.stdout) -> int:
    interactive = stdin.isatty()
    if interactive:
        print("symdiff REPL. Enter an expression (blank line or Ctrl-D to quit).", file=stdout)
    while True:
        if interactive:
            print("> ", end="", file=stdout, flush=True)
        line = stdin.readline()
        if not line or not line.strip():
            return 0
        args.expression = line.strip()
        try:
            for out in run(args):
                print(out, file=stdout)
        except (ParseError, ValueError, KeyError, ZeroDivisionError) as exc:
            print(f"error: {exc}", file=stdout)


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.order < 0:
        print("symdiff: error: order must be non-negative", file=sys.stderr)
        return 2
    if args.expression is None:
        return repl(args)
    try:
        for line in run(args):
            print(line)
    except (ParseError, ValueError, KeyError, ZeroDivisionError) as exc:
        msg = exc.args[0] if isinstance(exc, KeyError) else exc
        print(f"symdiff: error: {msg}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
