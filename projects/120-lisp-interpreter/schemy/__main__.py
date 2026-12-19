"""Command-line entry point: ``python -m schemy [file.scm ...]`` or an interactive REPL."""

from __future__ import annotations

import argparse
import sys

from .interpreter import Interpreter
from .printer import to_string
from .reader import is_balanced, parse_all
from .types import Unspecified, SchemeError


def repl(interp: Interpreter) -> None:
    """Read-eval-print loop with multi-line input for unbalanced parentheses."""
    print("schemy — a small Scheme. Ctrl-D to exit.")
    buffer = ""
    while True:
        try:
            line = input("... " if buffer else "> ")
        except EOFError:
            print()
            return
        except KeyboardInterrupt:
            print("\n(interrupted)")
            buffer = ""
            continue
        buffer += line + "\n"
        if not is_balanced(buffer):
            continue
        source, buffer = buffer, ""
        try:
            for expr in parse_all(source):
                value = interp.eval(expr)
                if not isinstance(value, Unspecified):
                    print(to_string(value))
        except SchemeError as exc:
            print(f"error: {exc}")
        sys.stdout.flush()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="schemy", description="A Scheme subset interpreter.")
    parser.add_argument("files", nargs="*", help="Scheme source files to run")
    parser.add_argument("-e", "--eval", dest="expr", help="evaluate an expression and print the result")
    parser.add_argument("-i", "--interactive", action="store_true", help="start a REPL after running files")
    args = parser.parse_args(argv)

    interp = Interpreter()
    try:
        for path in args.files:
            with open(path, encoding="utf-8") as fh:
                interp.run(fh.read())
        if args.expr is not None:
            value = interp.run(args.expr)
            if not isinstance(value, Unspecified):
                print(to_string(value))
    except SchemeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.interactive or (not args.files and args.expr is None):
        repl(interp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
