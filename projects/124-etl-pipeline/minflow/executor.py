"""DAG runner: schedules task instances onto workers respecting dependencies.

The core loop is a *ready-set* scheduler. At every step it asks: which tasks
have all their upstream tasks in a finished state? For each such task the
trigger rule decides whether it runs, is skipped, or is marked
upstream_failed. Runnable tasks are submitted to a worker pool; when any
worker finishes, its outcome may unlock more tasks. This is a parallel
topological traversal -- independent branches of the DAG run concurrently.

State is persisted after every transition so an interrupted or failed run can
be resumed: succeeded/skipped tasks are not executed again.
"""
from __future__ import annotations

import concurrent.futures as cf
import copy
import logging
import threading
import time
import traceback
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Callable

from .dag import DAG
from .schedule import as_datetime
from .store import FINISHED, MetadataStore, State
from .task import BaseOperator, SkipTask, TriggerRule

log = logging.getLogger("minflow")

_FAILED = {State.FAILED, State.UPSTREAM_FAILED}


class TaskTimeout(Exception):
    """Raised when a task exceeds its `timeout`."""


class TaskInstance:
    """Runtime view of one task for one logical date (``ti`` in the context)."""

    def __init__(self, runner: "DagRunner", task: BaseOperator, logical_date: str, try_number: int) -> None:
        self.runner = runner
        self.task = task
        self.task_id = task.task_id
        self.logical_date = logical_date
        self.try_number = try_number

    def xcom_push(self, key: str, value: Any) -> None:
        self.runner.store.xcom_push(self.runner.dag.dag_id, self.logical_date, self.task_id, key, value)

    def xcom_pull(self, task_ids: str | list[str] | None = None, key: str = "return_value") -> Any:
        """Pull from one task (value) or several (list of values, same order)."""
        dag_id = self.runner.dag.dag_id
        if task_ids is None:
            task_ids = sorted(self.task.upstream_task_ids)
        if isinstance(task_ids, str):
            return self.runner.store.xcom_pull(dag_id, self.logical_date, task_ids, key)
        return [self.runner.store.xcom_pull(dag_id, self.logical_date, t, key) for t in task_ids]

    def skip_downstream(self, task_ids: set[str]) -> None:
        self.runner._request_skip(self.logical_date, task_ids)


@dataclass
class DagRunResult:
    dag_id: str
    logical_date: str
    state: State
    task_states: dict[str, State]
    duration: float
    errors: dict[str, str] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.state is State.SUCCESS

    def summary(self) -> str:
        width = max((len(t) for t in self.task_states), default=4)
        lines = [f"DAG {self.dag_id} @ {self.logical_date}: {self.state.value.upper()} ({self.duration:.2f}s)"]
        for tid, st in self.task_states.items():
            lines.append(f"  {tid:<{width}}  {st.value}")
        return "\n".join(lines)


def logical_key(d: date | datetime | str) -> str:
    """Canonical string form of a logical date (used as a DB key)."""
    if isinstance(d, str):
        d = datetime.fromisoformat(d)
    return as_datetime(d).isoformat(timespec="seconds")


def decide(rule: TriggerRule, upstream: list[State]) -> State | None:
    """Apply a trigger rule to finished upstream states.

    Returns ``None`` if the task should run, otherwise the terminal state to
    assign without running it (SKIPPED or UPSTREAM_FAILED).
    """
    if not upstream:
        return None
    any_failed = any(s in _FAILED for s in upstream)
    any_success = any(s is State.SUCCESS for s in upstream)
    any_skipped = any(s is State.SKIPPED for s in upstream)
    if rule is TriggerRule.ALL_DONE:
        return None
    if rule is TriggerRule.ALL_SUCCESS:
        if any_failed:
            return State.UPSTREAM_FAILED
        return State.SKIPPED if any_skipped else None
    if rule is TriggerRule.ONE_SUCCESS:
        if any_success:
            return None
        return State.UPSTREAM_FAILED if any_failed else State.SKIPPED
    if rule is TriggerRule.ONE_FAILED:
        return None if any_failed else State.SKIPPED
    if rule is TriggerRule.NONE_FAILED:
        return State.UPSTREAM_FAILED if any_failed else None
    raise ValueError(f"unknown trigger rule {rule}")  # pragma: no cover


class DagRunner:
    """Execute a DAG for given logical dates.

    :param max_workers: 1 gives a sequential executor; >1 runs independent
        tasks in parallel threads (good for I/O-bound ETL work).
    :param pools: optional ``{pool_name: slots}`` limits, e.g. ``{"db": 1}``
        to serialise every task that writes to the same database.
    :param sleep: injectable sleep function (tests pass a no-op).
    """

    def __init__(
        self,
        dag: DAG,
        store: MetadataStore | None = None,
        *,
        max_workers: int = 4,
        pools: dict[str, int] | None = None,
        params: dict[str, Any] | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if max_workers < 1:
            raise ValueError("max_workers must be >= 1")
        self.dag = dag
        self.store = store if store is not None else MetadataStore()
        self.max_workers = max_workers
        self.pools = {**dag.pools, **(pools or {})}
        self.params = dict(params or {})
        self.sleep = sleep
        self._skip_lock = threading.Lock()
        self._pending_skips: dict[str, set[str]] = {}

    # -- public API ----------------------------------------------------------------
    def run(self, logical_date: date | datetime | str, *, rerun_failed: bool = True) -> DagRunResult:
        """Run (or resume) the DAG for one logical date."""
        self.dag.validate()
        ld = logical_key(logical_date)
        dag_id = self.dag.dag_id
        t0 = time.perf_counter()
        self.store.start_dag_run(dag_id, ld)

        states = self._initial_states(ld, rerun_failed)
        errors: dict[str, str] = {}
        order = [t.task_id for t in self.dag.topological_order()]
        pool_use = {p: 0 for p in self.pools}
        log.info("dag %s run %s: %d tasks", dag_id, ld, len(order))

        with cf.ThreadPoolExecutor(max_workers=self.max_workers, thread_name_prefix=f"minflow-{dag_id}") as pool:
            running: dict[cf.Future, str] = {}
            while True:
                self._apply_skips(ld, states)
                # 1. Resolve every task whose upstreams are all finished.
                progressed = True
                while progressed:
                    progressed = False
                    for tid in order:
                        if states[tid] is not State.NONE:
                            continue
                        task = self.dag.tasks[tid]
                        ups = [states[u] for u in task.upstream_task_ids]
                        if not all(s in FINISHED for s in ups):
                            continue
                        verdict = decide(task.trigger_rule, ups)
                        if verdict is None:
                            states[tid] = State.QUEUED
                        else:
                            states[tid] = verdict
                            self.store.set_task_state(dag_id, ld, tid, verdict)
                            log.info("  %s -> %s", tid, verdict.value)
                            progressed = True

                # 2. Submit queued tasks while worker & pool capacity allows.
                for tid in order:
                    if states[tid] is not State.QUEUED or len(running) >= self.max_workers:
                        continue
                    p = self.dag.tasks[tid].pool
                    if p in self.pools and pool_use[p] >= self.pools[p]:
                        continue
                    if p in self.pools:
                        pool_use[p] += 1
                    states[tid] = State.RUNNING
                    running[pool.submit(self._run_task, self.dag.tasks[tid], ld)] = tid

                if not running:
                    break  # nothing in flight and nothing runnable: done

                # 3. Wait for at least one worker to finish.
                done, _ = cf.wait(running, return_when=cf.FIRST_COMPLETED)
                for fut in done:
                    tid = running.pop(fut)
                    p = self.dag.tasks[tid].pool
                    if p in self.pools:
                        pool_use[p] -= 1
                    state, err = fut.result()
                    states[tid] = state
                    if err:
                        errors[tid] = err

        final = State.FAILED if any(s in _FAILED for s in states.values()) else State.SUCCESS
        self.store.finish_dag_run(dag_id, ld, final)
        result = DagRunResult(dag_id, ld, final, {t: states[t] for t in order}, time.perf_counter() - t0, errors)
        log.info("dag %s run %s finished: %s", dag_id, ld, final.value)
        return result

    def backfill(self, start: date | datetime, end: date | datetime, **kw) -> list[DagRunResult]:
        """Run every logical date in [start, end] according to the DAG's schedule, oldest first."""
        return [self.run(d, **kw) for d in self.dag.timetable.run_dates(start, end)]

    def catch_up(self, now: datetime | None = None) -> list[DagRunResult]:
        """Scheduler tick: run every interval that has closed and hasn't succeeded yet."""
        if self.dag.start_date is None:
            raise ValueError("catch_up needs dag.start_date")
        now = now or datetime.now()
        due = list(self.dag.timetable.due_runs(self.dag.start_date, now))
        if self.dag.end_date is not None:
            due = [d for d in due if d <= as_datetime(self.dag.end_date)]
        if not self.dag.catchup:
            due = due[-1:]
        out = []
        for d in due:
            if self.store.dag_run_state(self.dag.dag_id, logical_key(d)) is not State.SUCCESS:
                out.append(self.run(d))
        return out

    def clear(self, logical_date: date | datetime | str, task_id: str, *, downstream: bool = True) -> set[str]:
        """Reset a task (and by default everything after it) so the next run redoes it."""
        ids = {task_id} | (self.dag.downstream_closure(task_id) if downstream else set())
        self.store.clear_tasks(self.dag.dag_id, logical_key(logical_date), ids)
        return ids

    def test_task(self, task_id: str, logical_date: date | datetime | str) -> Any:
        """Run one task in isolation (no dependency checks), returning its value."""
        ld = logical_key(logical_date)
        task = self.dag.tasks[task_id]
        ctx = self._context(task, ld, TaskInstance(self, task, ld, 1))
        op = copy.copy(task)
        op.render_templates(ctx)
        return op.execute(ctx)

    # -- internals -------------------------------------------------------------------
    def _initial_states(self, ld: str, rerun_failed: bool) -> dict[str, State]:
        """Resume semantics: keep SUCCESS/SKIPPED, retry the rest."""
        prior = self.store.task_states(self.dag.dag_id, ld)
        states: dict[str, State] = {}
        keep = {State.SUCCESS, State.SKIPPED} | (set() if rerun_failed else _FAILED)
        for tid in self.dag.tasks:
            row = prior.get(tid)
            states[tid] = row.state if row and row.state in keep else State.NONE
        return states

    def _request_skip(self, ld: str, task_ids: set[str]) -> None:
        with self._skip_lock:
            self._pending_skips.setdefault(ld, set()).update(task_ids)

    def _apply_skips(self, ld: str, states: dict[str, State]) -> None:
        with self._skip_lock:
            ids = self._pending_skips.pop(ld, set())
        for tid in ids:
            if states[tid] is State.NONE:
                states[tid] = State.SKIPPED
                self.store.set_task_state(self.dag.dag_id, ld, tid, State.SKIPPED)
                log.info("  %s -> skipped (branch)", tid)

    def _context(self, task: BaseOperator, ld: str, ti: TaskInstance) -> dict[str, Any]:
        logical = datetime.fromisoformat(ld)
        tt = self.dag.timetable
        start, end = (logical, tt.following(logical)) if not tt.is_manual else (logical, logical)
        return {
            "dag": self.dag,
            "task": task,
            "ti": ti,
            "logical_date": logical,
            "ds": logical.strftime("%Y-%m-%d"),
            "ds_nodash": logical.strftime("%Y%m%d"),
            "ts": ld,
            "data_interval_start": start,
            "data_interval_end": end,
            "run_id": f"{self.dag.dag_id}__{ld}",
            "params": self.params,
        }

    def _run_task(self, task: BaseOperator, ld: str) -> tuple[State, str | None]:
        """Execute one task with retries. Runs in a worker thread."""
        dag_id = self.dag.dag_id
        attempts = task.retries + 1
        last_err: str | None = None
        for attempt in range(1, attempts + 1):
            self.store.set_task_state(dag_id, ld, task.task_id, State.RUNNING, try_number=attempt)
            ti = TaskInstance(self, task, ld, attempt)
            ctx = self._context(task, ld, ti)
            try:
                op = copy.copy(task)  # templates are rendered per run, never mutating the DAG
                op.render_templates(ctx)
                value = self._call_with_timeout(op, ctx)
                if value is not None:
                    ti.xcom_push("return_value", value)
                self.store.set_task_state(dag_id, ld, task.task_id, State.SUCCESS, try_number=attempt)
                log.info("  %s -> success (try %d)", task.task_id, attempt)
                return State.SUCCESS, None
            except SkipTask as e:
                self.store.set_task_state(dag_id, ld, task.task_id, State.SKIPPED, error=str(e) or None)
                log.info("  %s -> skipped: %s", task.task_id, e)
                return State.SKIPPED, None
            except Exception as e:  # noqa: BLE001 - task code may raise anything
                last_err = f"{type(e).__name__}: {e}"
                log.debug("task %s failed:\n%s", task.task_id, traceback.format_exc())
                if attempt < attempts:
                    wait = task.retry_wait(attempt)
                    self.store.set_task_state(
                        dag_id, ld, task.task_id, State.UP_FOR_RETRY, try_number=attempt, error=last_err
                    )
                    log.warning("  %s failed (try %d/%d): %s; retrying in %.1fs",
                                task.task_id, attempt, attempts, last_err, wait)
                    self.sleep(wait)
        self.store.set_task_state(dag_id, ld, task.task_id, State.FAILED, try_number=attempts, error=last_err)
        log.error("  %s -> failed after %d tries: %s", task.task_id, attempts, last_err)
        return State.FAILED, last_err

    @staticmethod
    def _call_with_timeout(op: BaseOperator, ctx: dict[str, Any]) -> Any:
        if not op.timeout:
            return op.execute(ctx)
        # Python threads can't be killed; we stop *waiting* and fail the task.
        # The orphaned thread is a daemon, so it won't block interpreter exit.
        box: dict[str, Any] = {}

        def target():
            try:
                box["value"] = op.execute(ctx)
            except BaseException as e:  # noqa: BLE001
                box["error"] = e

        th = threading.Thread(target=target, daemon=True)
        th.start()
        th.join(op.timeout)
        if th.is_alive():
            raise TaskTimeout(f"exceeded timeout of {op.timeout}s")
        if "error" in box:
            raise box["error"]
        return box.get("value")
