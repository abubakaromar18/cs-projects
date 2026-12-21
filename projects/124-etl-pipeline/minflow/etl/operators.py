"""ETL-specific operators."""
from __future__ import annotations

import sqlite3
from typing import Any

from ..task import BaseOperator


class SQLiteOperator(BaseOperator):
    """Run SQL (possibly several statements) against a SQLite database.

    ``sql`` and ``db_path`` are *template fields*: ``{ds}``, ``{ds_nodash}``
    etc. are substituted per run, so one definition serves every date.
    The SQL runs as a single transaction. If the final statement is a SELECT,
    its rows are returned (and pushed to XCom).
    """

    template_fields = ("sql", "db_path")

    def __init__(self, task_id: str, *, sql: str, db_path: str, **kwargs) -> None:
        super().__init__(task_id, **kwargs)
        self.sql = sql
        self.db_path = db_path

    def execute(self, context: dict[str, Any]) -> Any:
        statements = [s.strip() for s in self.sql.split(";") if s.strip()]
        conn = sqlite3.connect(self.db_path)
        try:
            conn.row_factory = sqlite3.Row
            with conn:
                rows = None
                for stmt in statements:
                    cur = conn.execute(stmt)
                    rows = cur.fetchall() if cur.description else None
            return [dict(r) for r in rows] if rows is not None else None
        finally:
            conn.close()
