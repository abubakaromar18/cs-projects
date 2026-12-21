"""minflow -- a small, dependency-free, Airflow-style workflow engine for ETL.

Core ideas:

* A :class:`DAG` is a graph of tasks; ``a >> b`` declares that b depends on a.
* Operators (:class:`PythonOperator`, ``@task`` functions, ...) define work.
* :class:`DagRunner` executes a DAG for a *logical date*, in parallel where
  the graph allows, with retries, trigger rules and branching.
* :class:`MetadataStore` persists run state and XComs in SQLite so runs can
  be resumed and backfilled idempotently.
"""
from .dag import DAG, DagCycleError, DuplicateTaskError
from .executor import DagRunner, DagRunResult, TaskTimeout
from .schedule import Schedule
from .store import MetadataStore, State
from .task import (
    BaseOperator,
    BranchPythonOperator,
    PythonOperator,
    SkipTask,
    TriggerRule,
    XComArg,
    chain,
    task,
)

__version__ = "1.0.0"

__all__ = [
    "DAG",
    "DagCycleError",
    "DuplicateTaskError",
    "DagRunner",
    "DagRunResult",
    "TaskTimeout",
    "Schedule",
    "MetadataStore",
    "State",
    "BaseOperator",
    "BranchPythonOperator",
    "PythonOperator",
    "SkipTask",
    "TriggerRule",
    "XComArg",
    "chain",
    "task",
]
