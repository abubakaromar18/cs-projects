"""Loaders: write records into destinations, idempotently.

An ETL load must be safe to re-run: a retried task or a backfill must not
duplicate data. Two standard techniques are provided:

* ``upsert``             -- INSERT ... ON CONFLICT DO UPDATE on a natural key.
* ``replace_partition``  -- delete the rows of one partition (e.g. a date)
                            and insert fresh ones, inside one transaction.
"""
from __future__ import annotations

import csv
import json
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable, Iterator

Record = dict[str, Any]

_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

_SQL_TYPES = {bool: "INTEGER", int: "INTEGER", float: "REAL", str: "TEXT"}


def _ident(name: str) -> str:
    """Validate an SQL identifier -- table/column names can't be bound as parameters."""
    if not _IDENT.match(name):
        raise ValueError(f"unsafe SQL identifier: {name!r}")
    return f'"{name}"'


def _columns(records: list[Record]) -> list[str]:
    cols: dict[str, None] = {}
    for r in records:
        for c in r:
            cols.setdefault(c, None)
    return list(cols)


def _infer_type(records: list[Record], col: str) -> str:
    for r in records:
        v = r.get(col)
        if v is not None:
            return _SQL_TYPES.get(type(v), "TEXT")
    return "TEXT"


@contextmanager
def _tx(db_path: str | Path) -> Iterator[sqlite3.Connection]:
    """Open a connection, commit on success / roll back on error, always close."""
    conn = sqlite3.connect(str(db_path))
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def _adapt(v: Any) -> Any:
    return json.dumps(v) if isinstance(v, (dict, list)) else v


def ensure_table(conn: sqlite3.Connection, table: str, records: list[Record], key: Iterable[str] = ()) -> list[str]:
    """Create the table if absent, and add any new columns (schema evolution)."""
    cols = _columns(records)
    key = list(key)
    existing = [row[1] for row in conn.execute(f"PRAGMA table_info({_ident(table)})")]
    if not existing:
        defs = ", ".join(f"{_ident(c)} {_infer_type(records, c)}" for c in cols)
        pk = f", PRIMARY KEY ({', '.join(_ident(k) for k in key)})" if key else ""
        conn.execute(f"CREATE TABLE {_ident(table)} ({defs}{pk})")
    else:
        for c in cols:
            if c not in existing:
                conn.execute(f"ALTER TABLE {_ident(table)} ADD COLUMN {_ident(c)} {_infer_type(records, c)}")
    return cols


def upsert(db_path: str | Path, table: str, records: Iterable[Record], key: Iterable[str]) -> int:
    """Insert or update rows by primary key. Returns the number of rows written."""
    records = list(records)
    key = list(key)
    if not key:
        raise ValueError("upsert needs at least one key column")
    if not records:
        return 0
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    with _tx(db_path) as conn:  # one transaction: all rows or none
        cols = ensure_table(conn, table, records, key)
        missing = [k for k in key if k not in cols]
        if missing:
            raise ValueError(f"key columns not in records: {missing}")
        col_sql = ", ".join(_ident(c) for c in cols)
        marks = ", ".join("?" * len(cols))
        updates = ", ".join(f"{_ident(c)}=excluded.{_ident(c)}" for c in cols if c not in key)
        conflict = f"ON CONFLICT ({', '.join(_ident(k) for k in key)}) DO " + (
            f"UPDATE SET {updates}" if updates else "NOTHING"
        )
        sql = f"INSERT INTO {_ident(table)} ({col_sql}) VALUES ({marks}) {conflict}"
        conn.executemany(sql, [[_adapt(r.get(c)) for c in cols] for r in records])
    return len(records)


def replace_partition(
    db_path: str | Path, table: str, records: Iterable[Record], partition_col: str, partition_value: Any
) -> int:
    """Atomically swap out one partition's rows. Every record gets the partition value."""
    records = [{**r, partition_col: partition_value} for r in records]
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    with _tx(db_path) as conn:
        if records:
            cols = ensure_table(conn, table, records)
        else:
            exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
            if not exists:
                return 0
        conn.execute(f"DELETE FROM {_ident(table)} WHERE {_ident(partition_col)} = ?", (partition_value,))
        if records:
            col_sql = ", ".join(_ident(c) for c in cols)
            marks = ", ".join("?" * len(cols))
            conn.executemany(
                f"INSERT INTO {_ident(table)} ({col_sql}) VALUES ({marks})",
                [[_adapt(r.get(c)) for c in cols] for r in records],
            )
    return len(records)


def write_csv(path: str | Path, records: Iterable[Record]) -> int:
    """Write records to CSV atomically (temp file + rename) so readers never see half a file."""
    records = list(records)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=_columns(records))
        w.writeheader()
        w.writerows(records)
    tmp.replace(path)
    return len(records)


def write_jsonl(path: str | Path, records: Iterable[Record]) -> int:
    records = list(records)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, default=str) + "\n")
    tmp.replace(path)
    return len(records)
