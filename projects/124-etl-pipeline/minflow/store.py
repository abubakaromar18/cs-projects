"""Metadata store: persistent record of DAG runs, task instances and XComs.

Backed by SQLite so state survives process restarts. That is what makes runs
*resumable*: re-running a DAG for the same logical date skips tasks that
already succeeded and only retries what failed or never ran.

XCom values are stored as JSON, so tasks should exchange small, serialisable
payloads (rows, paths, counts) -- not huge datasets, exactly as in Airflow.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from enum import Enum
from pathlib import Path
from typing import Any, Iterator


class State(str, Enum):
    NONE = "none"  # not yet considered
    QUEUED = "queued"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    UP_FOR_RETRY = "up_for_retry"
    SKIPPED = "skipped"
    UPSTREAM_FAILED = "upstream_failed"

    @property
    def finished(self) -> bool:
        return self in FINISHED


FINISHED = {State.SUCCESS, State.FAILED, State.SKIPPED, State.UPSTREAM_FAILED}

SCHEMA = """
CREATE TABLE IF NOT EXISTS dag_run (
    dag_id       TEXT NOT NULL,
    logical_date TEXT NOT NULL,
    state        TEXT NOT NULL,
    started_at   TEXT,
    ended_at     TEXT,
    PRIMARY KEY (dag_id, logical_date)
);
CREATE TABLE IF NOT EXISTS task_instance (
    dag_id       TEXT NOT NULL,
    logical_date TEXT NOT NULL,
    task_id      TEXT NOT NULL,
    state        TEXT NOT NULL,
    try_number   INTEGER NOT NULL DEFAULT 0,
    started_at   TEXT,
    ended_at     TEXT,
    error        TEXT,
    PRIMARY KEY (dag_id, logical_date, task_id)
);
CREATE TABLE IF NOT EXISTS xcom (
    dag_id       TEXT NOT NULL,
    logical_date TEXT NOT NULL,
    task_id      TEXT NOT NULL,
    key          TEXT NOT NULL,
    value        TEXT NOT NULL,
    PRIMARY KEY (dag_id, logical_date, task_id, key)
);
"""


def _json_default(o: Any) -> Any:
    """Allow common scalar types that JSON lacks; reject everything else loudly."""
    if isinstance(o, (date, datetime)):
        return o.isoformat()
    if isinstance(o, Decimal):
        return float(o)
    if isinstance(o, (set, frozenset)):
        return sorted(o)
    raise TypeError(f"{type(o).__name__} is not JSON serialisable")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class TaskInstanceRow:
    task_id: str
    state: State
    try_number: int
    started_at: str | None
    ended_at: str | None
    error: str | None


class MetadataStore:
    """Thread-safe SQLite wrapper. Use ``":memory:"`` for ephemeral runs/tests."""

    def __init__(self, path: str | Path = ":memory:") -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        # One shared connection guarded by a lock: simple and safe for the
        # thread-pool executor, and SQLite serialises writers anyway.
        self._conn = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        if self.path != ":memory:":
            self._conn.execute("PRAGMA journal_mode=WAL")
        self._lock = threading.RLock()
        self._conn.executescript(SCHEMA)

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self._conn.execute("BEGIN")
            try:
                yield self._conn
                self._conn.execute("COMMIT")
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise

    def close(self) -> None:
        self._conn.close()

    # -- dag runs ----------------------------------------------------------------
    def start_dag_run(self, dag_id: str, logical_date: str) -> None:
        with self._tx() as c:
            c.execute(
                "INSERT INTO dag_run VALUES (?, ?, 'running', ?, NULL) "
                "ON CONFLICT(dag_id, logical_date) DO UPDATE SET state='running', ended_at=NULL",
                (dag_id, logical_date, _now()),
            )

    def finish_dag_run(self, dag_id: str, logical_date: str, state: State) -> None:
        with self._tx() as c:
            c.execute(
                "UPDATE dag_run SET state=?, ended_at=? WHERE dag_id=? AND logical_date=?",
                (state.value, _now(), dag_id, logical_date),
            )

    def dag_run_state(self, dag_id: str, logical_date: str) -> State | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT state FROM dag_run WHERE dag_id=? AND logical_date=?", (dag_id, logical_date)
            ).fetchone()
        return State(row[0]) if row else None

    def list_dag_runs(self, dag_id: str) -> list[tuple[str, State]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT logical_date, state FROM dag_run WHERE dag_id=? ORDER BY logical_date", (dag_id,)
            ).fetchall()
        return [(d, State(s)) for d, s in rows]

    # -- task instances ------------------------------------------------------------
    def set_task_state(
        self,
        dag_id: str,
        logical_date: str,
        task_id: str,
        state: State,
        *,
        try_number: int | None = None,
        error: str | None = None,
    ) -> None:
        started = _now() if state is State.RUNNING else None
        ended = _now() if state.finished else None
        with self._tx() as c:
            c.execute(
                """
                INSERT INTO task_instance (dag_id, logical_date, task_id, state, try_number, started_at, ended_at, error)
                VALUES (?, ?, ?, ?, COALESCE(?, 0), ?, ?, ?)
                ON CONFLICT(dag_id, logical_date, task_id) DO UPDATE SET
                    state=excluded.state,
                    try_number=COALESCE(?, task_instance.try_number),
                    started_at=COALESCE(excluded.started_at, task_instance.started_at),
                    ended_at=excluded.ended_at,
                    error=excluded.error
                """,
                (dag_id, logical_date, task_id, state.value, try_number, started, ended, error, try_number),
            )

    def task_states(self, dag_id: str, logical_date: str) -> dict[str, TaskInstanceRow]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT task_id, state, try_number, started_at, ended_at, error FROM task_instance "
                "WHERE dag_id=? AND logical_date=?",
                (dag_id, logical_date),
            ).fetchall()
        return {r[0]: TaskInstanceRow(r[0], State(r[1]), r[2], r[3], r[4], r[5]) for r in rows}

    def clear_tasks(self, dag_id: str, logical_date: str, task_ids: set[str]) -> None:
        """Forget state (and XComs) so these tasks run again next time."""
        if not task_ids:
            return
        marks = ",".join("?" * len(task_ids))
        params = (dag_id, logical_date, *sorted(task_ids))
        with self._tx() as c:
            c.execute(f"DELETE FROM task_instance WHERE dag_id=? AND logical_date=? AND task_id IN ({marks})", params)
            c.execute(f"DELETE FROM xcom WHERE dag_id=? AND logical_date=? AND task_id IN ({marks})", params)

    # -- xcom ------------------------------------------------------------------------
    def xcom_push(self, dag_id: str, logical_date: str, task_id: str, key: str, value: Any) -> None:
        try:
            payload = json.dumps(value, default=_json_default)
        except (TypeError, ValueError) as e:
            raise TypeError(f"XCom value from {task_id!r} is not JSON-serialisable: {e}") from e
        with self._tx() as c:
            c.execute(
                "INSERT OR REPLACE INTO xcom VALUES (?, ?, ?, ?, ?)", (dag_id, logical_date, task_id, key, payload)
            )

    def xcom_pull(self, dag_id: str, logical_date: str, task_id: str, key: str = "return_value") -> Any:
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM xcom WHERE dag_id=? AND logical_date=? AND task_id=? AND key=?",
                (dag_id, logical_date, task_id, key),
            ).fetchone()
        return json.loads(row[0]) if row else None
