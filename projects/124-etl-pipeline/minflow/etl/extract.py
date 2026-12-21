"""Extractors: read raw records from sources into lists of dicts.

Records are plain ``dict[str, Any]`` so they serialise to JSON for XCom and
compose with any transform. Each extractor is a pure function of its inputs.
"""
from __future__ import annotations

import csv
import json
import sqlite3
from pathlib import Path
from typing import Any, Iterable

Record = dict[str, Any]


def read_csv(path: str | Path, *, delimiter: str = ",", encoding: str = "utf-8") -> list[Record]:
    """Read a CSV with a header row. Values stay strings; cast them in a transform."""
    with open(path, newline="", encoding=encoding) as f:
        reader = csv.DictReader(f, delimiter=delimiter)
        # Normalise header whitespace -- a classic source of silent bugs.
        reader.fieldnames = [h.strip() for h in (reader.fieldnames or [])]
        return [{k: (v.strip() if isinstance(v, str) else v) for k, v in row.items()} for row in reader]


def read_jsonl(path: str | Path, *, encoding: str = "utf-8") -> list[Record]:
    """Read newline-delimited JSON, skipping blank lines; errors report the line number."""
    out: list[Record] = []
    with open(path, encoding=encoding) as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as e:
                raise ValueError(f"{path}:{lineno}: invalid JSON: {e.msg}") from e
            if not isinstance(obj, dict):
                raise ValueError(f"{path}:{lineno}: expected a JSON object")
            out.append(obj)
    return out


def read_glob(directory: str | Path, pattern: str) -> list[Record]:
    """Read and concatenate every CSV/JSONL file matching `pattern`, in name order.

    Each record gains a ``_source`` field naming the file it came from (lineage).
    """
    records: list[Record] = []
    for p in sorted(Path(directory).glob(pattern)):
        reader = read_jsonl if p.suffix in {".jsonl", ".ndjson"} else read_csv
        for r in reader(p):
            r["_source"] = p.name
            records.append(r)
    return records


def read_sql(db_path: str | Path, query: str, params: Iterable[Any] = ()) -> list[Record]:
    """Run a query against SQLite and return rows as dicts."""
    conn = sqlite3.connect(str(db_path))
    try:
        conn.row_factory = sqlite3.Row
        return [dict(r) for r in conn.execute(query, tuple(params))]
    finally:
        conn.close()
