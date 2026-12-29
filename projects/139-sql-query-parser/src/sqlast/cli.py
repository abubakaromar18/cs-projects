"""Command-line interface: ``sqlast [--format tree|json|sql|pretty|tokens] [SQL]``."""

from __future__ import annotations

import argparse
import json
import sys

from .analysis import check, referenced_columns, referenced_tables, subquery_depth
from .errors import SQLSyntaxError
from .formatter import format_tree, to_sql
from .lexer import tokenize
from .nodes import to_dict
from .parser import parse


def build_arg_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="sqlast",
        description="Parse a SQL SELECT statement and print its abstract syntax tree.",
    )
    ap.add_argument("sql", nargs="?", help="the query (read from stdin if omitted)")
    ap.add_argument(
        "-f",
        "--format",
        choices=["tree", "json", "sql", "pretty", "tokens"],
        default="tree",
        help="output format (default: tree)",
    )
    ap.add_argument(
        "-a", "--analyze", action="store_true", help="also print tables, columns and semantic warnings"
    )
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    sql = args.sql if args.sql is not None else sys.stdin.read()

    try:
        if args.format == "tokens":
            for tok in tokenize(sql):
                print(f"{tok.line}:{tok.col}\t{tok.type.name:<8} {tok.value!r}")
            return 0
        tree = parse(sql)
    except SQLSyntaxError as exc:
        print(exc.pretty(), file=sys.stderr)
        return 1

    if args.format == "tree":
        print(format_tree(tree))
    elif args.format == "json":
        print(json.dumps(to_dict(tree), indent=2))
    else:
        print(to_sql(tree, pretty=args.format == "pretty"))

    if args.analyze:
        print()
        print("tables:   ", ", ".join(referenced_tables(tree)) or "-")
        print("columns:  ", ", ".join(referenced_columns(tree)) or "-")
        print("depth:    ", subquery_depth(tree))
        diags = check(tree)
        if diags:
            print("warnings:")
            for d in diags:
                print("  -", d.message)
        else:
            print("warnings:  none")
    return 0
