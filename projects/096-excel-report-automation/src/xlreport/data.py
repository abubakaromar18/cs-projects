"""Loading, validating and aggregating sales records.

This module is deliberately free of any openpyxl code: it turns a CSV into
typed records and grouped totals. Keeping the data layer separate from the
presentation layer (report.py) makes both easy to test on their own.
"""

from __future__ import annotations

import csv
import datetime as dt
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Callable, Iterable, TextIO

REQUIRED_COLUMNS = ("date", "region", "rep", "product", "units", "unit_price")


class DataError(ValueError):
    """Raised when the input CSV is malformed. Messages include the line number."""


@dataclass(frozen=True)
class Sale:
    """One validated row of the input file."""

    date: dt.date
    region: str
    rep: str
    product: str
    units: int
    unit_price: Decimal

    @property
    def revenue(self) -> Decimal:
        # Decimal keeps money exact (0.1 + 0.2 == 0.3), unlike float.
        return self.unit_price * self.units

    @property
    def month(self) -> str:
        """Month bucket in sortable YYYY-MM form."""
        return f"{self.date.year:04d}-{self.date.month:02d}"


@dataclass(frozen=True)
class GroupTotal:
    """Aggregate for one group key (a region, a product, a month...)."""

    key: str
    orders: int
    units: int
    revenue: Decimal


def _parse_row(row: dict[str, str], line: int) -> Sale:
    def field(name: str) -> str:
        value = (row.get(name) or "").strip()
        if not value:
            raise DataError(f"line {line}: missing value for '{name}'")
        return value

    try:
        date = dt.date.fromisoformat(field("date"))
    except ValueError:
        raise DataError(f"line {line}: bad date {row.get('date')!r} (want YYYY-MM-DD)") from None
    try:
        units = int(field("units"))
    except ValueError:
        raise DataError(f"line {line}: units must be an integer, got {row.get('units')!r}") from None
    try:
        price = Decimal(field("unit_price"))
    except InvalidOperation:
        raise DataError(f"line {line}: unit_price must be a number, got {row.get('unit_price')!r}") from None
    if units < 0 or price < 0:
        raise DataError(f"line {line}: units and unit_price must be non-negative")

    return Sale(date, field("region"), field("rep"), field("product"), units, price)


def read_sales(source: TextIO) -> list[Sale]:
    """Parse and validate CSV text. Raises DataError on the first bad row."""
    reader = csv.DictReader(source)
    header = [h.strip() for h in (reader.fieldnames or [])]
    missing = [c for c in REQUIRED_COLUMNS if c not in header]
    if missing:
        raise DataError(f"missing column(s): {', '.join(missing)}")
    reader.fieldnames = header  # tolerate stray whitespace in the header
    # Line 1 is the header, so data rows start at line 2.
    sales = [_parse_row(row, line) for line, row in enumerate(reader, start=2)]
    if not sales:
        raise DataError("no data rows found")
    return sales


def load_sales(path: str | Path) -> list[Sale]:
    with open(path, newline="", encoding="utf-8-sig") as fh:  # -sig strips Excel's BOM
        return read_sales(fh)


def group_by(sales: Iterable[Sale], key: Callable[[Sale], str]) -> list[GroupTotal]:
    """Hash-aggregate sales by key, returned sorted by revenue (desc), then key."""
    acc: dict[str, list] = defaultdict(lambda: [0, 0, Decimal(0)])
    for s in sales:
        bucket = acc[key(s)]
        bucket[0] += 1
        bucket[1] += s.units
        bucket[2] += s.revenue
    totals = [GroupTotal(k, o, u, r) for k, (o, u, r) in acc.items()]
    totals.sort(key=lambda g: (-g.revenue, g.key))
    return totals


def monthly(sales: Iterable[Sale]) -> list[GroupTotal]:
    """Totals per month in chronological order (for a time-series chart)."""
    return sorted(group_by(sales, lambda s: s.month), key=lambda g: g.key)


def pivot(sales: Iterable[Sale], rows: Callable[[Sale], str],
          cols: Callable[[Sale], str]) -> tuple[list[str], list[str], dict[tuple[str, str], Decimal]]:
    """Two-way revenue cross-tab. Returns (row_keys, col_keys, cells)."""
    cells: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
    for s in sales:
        cells[(rows(s), cols(s))] += s.revenue
    row_keys = sorted({r for r, _ in cells})
    col_keys = sorted({c for _, c in cells})
    return row_keys, col_keys, dict(cells)
