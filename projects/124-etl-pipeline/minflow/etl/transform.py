"""Transforms: pure functions from records to records.

Keeping transforms pure (no I/O, no hidden state) makes them trivially
testable and makes pipeline runs *idempotent*: the same input for the same
logical date always produces the same output.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Iterable

Record = dict[str, Any]


def _to_bool(v: Any) -> bool:
    s = str(v).strip().lower()
    if s in {"1", "true", "t", "yes", "y"}:
        return True
    if s in {"0", "false", "f", "no", "n"}:
        return False
    raise ValueError(f"not a boolean: {v!r}")


def _to_date(v: Any) -> str:
    """Accept a few common date formats; emit ISO-8601 (JSON-friendly)."""
    if isinstance(v, (date, datetime)):
        return v.strftime("%Y-%m-%d")
    s = str(v).strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            pass
    raise ValueError(f"unrecognised date: {v!r}")


def _to_money(v: Any) -> float:
    """Parse '$1,234.50' style strings exactly via Decimal, then round to cents."""
    s = str(v).strip().replace(",", "").replace("$", "")
    try:
        return float(Decimal(s).quantize(Decimal("0.01")))
    except InvalidOperation as e:
        raise ValueError(f"not a money amount: {v!r}") from e


CASTERS: dict[str, Callable[[Any], Any]] = {
    "str": lambda v: str(v).strip(),
    "int": lambda v: int(str(v).strip()),
    "float": lambda v: float(str(v).strip()),
    "bool": _to_bool,
    "date": _to_date,
    "money": _to_money,
}


@dataclass
class Rejected:
    """A record that failed validation, kept for a dead-letter / quarantine table."""

    record: Record
    reason: str

    def to_dict(self) -> Record:
        return {"record": self.record, "reason": self.reason}


@dataclass
class TransformResult:
    good: list[Record] = field(default_factory=list)
    rejected: list[Rejected] = field(default_factory=list)

    def to_dict(self) -> Record:
        return {"good": self.good, "rejected": [r.to_dict() for r in self.rejected]}


def apply_schema(
    records: Iterable[Record],
    schema: dict[str, str],
    *,
    required: Iterable[str] = (),
    drop_extra: bool = True,
) -> TransformResult:
    """Cast fields by type name and split records into good / rejected.

    Bad rows don't abort the pipeline; they are quarantined with a reason.
    Empty strings count as missing (NULL).
    """
    required = set(required)
    unknown = {t for t in schema.values() if t not in CASTERS}
    if unknown:
        raise ValueError(f"unknown types in schema: {sorted(unknown)}")
    result = TransformResult()
    for rec in records:
        out: Record = {} if drop_extra else dict(rec)
        reason = None
        for name, typ in schema.items():
            raw = rec.get(name)
            if raw is None or (isinstance(raw, str) and raw.strip() == ""):
                if name in required:
                    reason = f"missing required field {name!r}"
                    break
                out[name] = None
                continue
            try:
                out[name] = CASTERS[typ](raw)
            except (ValueError, TypeError) as e:
                reason = f"field {name!r}: {e}"
                break
        if reason:
            result.rejected.append(Rejected(rec, reason))
        else:
            result.good.append(out)
    return result


def validate(records: Iterable[Record], rules: dict[str, Callable[[Record], bool]]) -> TransformResult:
    """Apply named row-level predicates; the first failing rule names the rejection."""
    result = TransformResult()
    for rec in records:
        failed = next((name for name, ok in rules.items() if not ok(rec)), None)
        if failed:
            result.rejected.append(Rejected(rec, f"rule {failed!r} failed"))
        else:
            result.good.append(rec)
    return result


def dedupe(records: Iterable[Record], key: Iterable[str], *, keep: str = "last") -> list[Record]:
    """Remove duplicates by key columns. `keep='last'` lets later corrections win.

    Output preserves the position of each key's first appearance (stable).
    """
    key = tuple(key)
    if keep not in {"first", "last"}:
        raise ValueError("keep must be 'first' or 'last'")
    chosen: dict[tuple, Record] = {}
    for rec in records:
        k = tuple(rec.get(c) for c in key)
        if keep == "last" or k not in chosen:
            chosen[k] = rec
    return list(chosen.values())


def derive(records: Iterable[Record], **columns: Callable[[Record], Any]) -> list[Record]:
    """Add computed columns: ``derive(rows, total=lambda r: r['qty'] * r['price'])``."""
    out = []
    for rec in records:
        new = dict(rec)
        for name, fn in columns.items():
            new[name] = fn(new)
        out.append(new)
    return out


AGGREGATES: dict[str, Callable[[list[Any]], Any]] = {
    "sum": lambda xs: round(sum(xs), 2),
    "count": len,
    "min": min,
    "max": max,
    "avg": lambda xs: round(sum(xs) / len(xs), 2),
    "count_distinct": lambda xs: len(set(xs)),
}


def aggregate(
    records: Iterable[Record],
    by: Iterable[str],
    metrics: dict[str, tuple[str, str]],
) -> list[Record]:
    """Group-by with named metrics: ``metrics={'revenue': ('sum', 'total')}``.

    Nulls are ignored by every aggregate except ``count`` of ``*``.
    Results are sorted by the group key for deterministic output.
    """
    by = tuple(by)
    for out_name, (fn, _) in metrics.items():
        if fn not in AGGREGATES:
            raise ValueError(f"unknown aggregate {fn!r} for {out_name!r}")
    groups: dict[tuple, list[Record]] = defaultdict(list)
    for rec in records:
        groups[tuple(rec.get(c) for c in by)].append(rec)
    out = []
    for k in sorted(groups, key=lambda t: tuple((v is None, str(v)) for v in t)):
        rows = groups[k]
        row = dict(zip(by, k))
        for out_name, (fn, col) in metrics.items():
            if col == "*":
                vals = [1] * len(rows)
            else:
                vals = [r[col] for r in rows if r.get(col) is not None]
            row[out_name] = AGGREGATES[fn](vals) if vals else (0 if fn == "count" else None)
        out.append(row)
    return out


def join(
    left: Iterable[Record],
    right: Iterable[Record],
    on: str,
    *,
    how: str = "inner",
    suffix: str = "_right",
) -> list[Record]:
    """Hash join: build a hash table on `right`, probe with `left`. O(n + m)."""
    if how not in {"inner", "left"}:
        raise ValueError("how must be 'inner' or 'left'")
    index: dict[Any, list[Record]] = defaultdict(list)
    right = list(right)
    for r in right:
        index[r.get(on)].append(r)
    right_cols = {c for r in right for c in r} - {on}
    out = []
    for lrec in left:
        matches = index.get(lrec.get(on), [])
        if not matches and how == "left":
            row = dict(lrec)
            for c in right_cols:
                row.setdefault(c if c not in lrec else c + suffix, None)
            out.append(row)
        for rrec in matches:
            row = dict(lrec)
            for c, v in rrec.items():
                if c == on:
                    continue
                row[c + suffix if c in lrec else c] = v
            out.append(row)
    return out
