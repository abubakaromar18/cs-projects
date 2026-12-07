"""Command-line entry point: xlreport INPUT.csv -o report.xlsx"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .data import DataError, group_by, load_sales
from .report import generate_report


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="xlreport", description="Generate a formatted Excel sales report from a CSV file.")
    p.add_argument("csv", type=Path, help="input CSV with columns date,region,rep,product,units,unit_price")
    p.add_argument("-o", "--output", type=Path, default=Path("report.xlsx"), help="output .xlsx path (default: report.xlsx)")
    p.add_argument("-t", "--title", default="Sales Report", help="title shown on the Summary sheet")
    p.add_argument("--region", action="append", metavar="NAME",
                   help="only include this region (repeatable)")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.output.suffix.lower() != ".xlsx":
        print("error: output file must end in .xlsx", file=sys.stderr)
        return 2
    try:
        sales = load_sales(args.csv)
    except FileNotFoundError:
        print(f"error: no such file: {args.csv}", file=sys.stderr)
        return 1
    except DataError as exc:
        print(f"error: {args.csv}: {exc}", file=sys.stderr)
        return 1

    if args.region:
        wanted = {r.casefold() for r in args.region}
        sales = [s for s in sales if s.region.casefold() in wanted]
        if not sales:
            print("error: region filter matched no rows", file=sys.stderr)
            return 1

    out = generate_report(sales, args.output, args.title)
    total = sum(s.revenue for s in sales)
    print(f"Wrote {out} ({len(sales)} orders, revenue ${total:,.2f})")
    for g in group_by(sales, lambda s: s.region):
        print(f"  {g.key:<10} {g.orders:>4} orders  ${g.revenue:>12,.2f}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
