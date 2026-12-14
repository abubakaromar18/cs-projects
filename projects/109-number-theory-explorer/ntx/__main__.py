"""Quick command-line access to the toolkit.

    python -m ntx factor 600851475143 2**67-1
    python -m ntx prime 2**89-1
    python -m ntx profile 360
    python -m ntx pell 61
    python -m ntx collatz 27
"""

from __future__ import annotations

import argparse
import ast
import operator
import sys

from . import arithmetic, diophantine, primes

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Pow: operator.pow, ast.FloorDiv: operator.floordiv}


def parse_int(text: str) -> int:
    """Accept plain integers or simple expressions like 2**67-1 (safely - no eval)."""
    def ev(node: ast.AST) -> int:
        if isinstance(node, ast.Constant) and isinstance(node.value, int):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            right = ev(node.right)
            if isinstance(node.op, ast.Pow) and right > 4096:
                raise ValueError("exponent too large")
            return _OPS[type(node.op)](ev(node.left), right)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -ev(node.operand)
        raise ValueError(f"not an integer expression: {text!r}")

    try:
        return ev(ast.parse(text.replace("^", "**").replace("_", ""), mode="eval").body)
    except (SyntaxError, ValueError) as exc:
        raise argparse.ArgumentTypeError(str(exc) or f"bad integer: {text!r}") from exc


def fmt_factors(f: dict[int, int]) -> str:
    return " * ".join(f"{p}^{e}" if e > 1 else str(p) for p, e in f.items()) or "1"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="ntx", description="Number theory explorer")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, help_ in [("factor", "prime factorisation"), ("prime", "primality test"),
                        ("profile", "divisors, sigma, phi, mu"), ("pell", "solve x^2 - n y^2 = 1"),
                        ("collatz", "Collatz trajectory")]:
        sub.add_parser(name, help=help_).add_argument("n", nargs="+", type=parse_int)
    args = ap.parse_args(argv)

    for n in args.n:
        if args.cmd == "factor":
            print(f"{n} = {fmt_factors(primes.factorize(n))}")
        elif args.cmd == "prime":
            print(f"{n} is {'prime' if primes.is_prime(n) else 'composite'}")
        elif args.cmd == "profile":
            print(f"n = {n} = {fmt_factors(primes.factorize(n))}")
            print(f"  divisors: {arithmetic.divisors(n)}")
            print(f"  tau={arithmetic.num_divisors(n)} sigma={arithmetic.sigma(n)} "
                  f"phi={arithmetic.euler_phi(n)} mu={arithmetic.mobius(n)} ({arithmetic.classify(n)})")
        elif args.cmd == "pell":
            x, y = diophantine.pell(n)
            print(f"x^2 - {n}y^2 = 1:  x = {x}, y = {y}")
        elif args.cmd == "collatz":
            seq = diophantine.collatz(n)
            print(f"{n}: {len(seq) - 1} steps, peak {max(seq)}")
            print("  " + " -> ".join(map(str, seq)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
