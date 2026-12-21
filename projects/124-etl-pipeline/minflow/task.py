"""Operators (task definitions) and the TaskFlow-style ``@task`` decorator.

An *operator* is the static definition of a unit of work inside a DAG. When a
DAG runs for a particular logical date, each operator becomes a *task
instance* whose state is tracked by the executor and the metadata store.
"""
from __future__ import annotations

import inspect
from dataclasses import dataclass
from datetime import timedelta
from enum import Enum
from typing import Any, Callable, Iterable

from .dag import DAG, current_dag


class TriggerRule(str, Enum):
    """When may a task run, given the final states of its upstream tasks?"""

    ALL_SUCCESS = "all_success"  # default: every parent succeeded
    ALL_DONE = "all_done"  # every parent finished, whatever the outcome (cleanup tasks)
    ONE_SUCCESS = "one_success"  # at least one parent succeeded
    ONE_FAILED = "one_failed"  # at least one parent failed (alerting tasks)
    NONE_FAILED = "none_failed"  # no parent failed; skipped parents are fine (after branches)


class SkipTask(Exception):
    """Raise inside a task to mark it SKIPPED rather than FAILED."""


class BaseOperator:
    """Base class for all operators.

    Subclasses implement :meth:`execute`, which receives the run *context*
    (logical date, data interval, XCom accessor, params) and returns a value
    that is pushed to XCom under the key ``"return_value"``.
    """

    template_fields: tuple[str, ...] = ()

    def __init__(
        self,
        task_id: str,
        *,
        dag: DAG | None = None,
        retries: int | None = None,
        retry_delay: timedelta | float | None = None,
        retry_exponential_backoff: bool | None = None,
        timeout: float | None = None,
        trigger_rule: TriggerRule | str = TriggerRule.ALL_SUCCESS,
        pool: str | None = None,
    ) -> None:
        if not task_id or not all(c.isalnum() or c in "_-." for c in task_id):
            raise ValueError(f"invalid task_id {task_id!r}: use letters, digits, '_', '-', '.'")
        self.task_id = task_id
        self.upstream_task_ids: set[str] = set()
        self.downstream_task_ids: set[str] = set()
        self.dag: DAG | None = None

        # Note: `dag or ...` would be wrong -- an empty DAG has len 0 and is falsy.
        dag = dag if dag is not None else current_dag()
        defaults = dag.default_args if dag is not None else {}
        self.retries = retries if retries is not None else defaults.get("retries", 0)
        delay = retry_delay if retry_delay is not None else defaults.get("retry_delay", 0.0)
        self.retry_delay = delay.total_seconds() if isinstance(delay, timedelta) else float(delay)
        self.retry_exponential_backoff = (
            retry_exponential_backoff
            if retry_exponential_backoff is not None
            else defaults.get("retry_exponential_backoff", False)
        )
        self.timeout = timeout if timeout is not None else defaults.get("timeout")
        self.trigger_rule = TriggerRule(trigger_rule)
        self.pool = pool
        if dag is not None:
            dag.add_task(self)

    # -- execution -------------------------------------------------------------
    def execute(self, context: dict[str, Any]) -> Any:  # pragma: no cover - abstract
        raise NotImplementedError

    def render_templates(self, context: dict[str, Any]) -> None:
        """Substitute ``{ds}``-style placeholders in declared template fields."""
        values = {k: v for k, v in context.items() if isinstance(v, (str, int, float))}
        for name in self.template_fields:
            val = getattr(self, name)
            if isinstance(val, str):
                setattr(self, name, val.format_map(_SafeDict(values)))

    def retry_wait(self, attempt: int) -> float:
        """Seconds to wait before retry number `attempt` (1-based)."""
        if self.retry_exponential_backoff:
            return self.retry_delay * (2 ** (attempt - 1))
        return self.retry_delay

    # -- dependency wiring -------------------------------------------------------
    def set_downstream(self, other: "BaseOperator | Iterable[BaseOperator]") -> None:
        for o in _as_list(other):
            self._check_same_dag(o)
            self.downstream_task_ids.add(o.task_id)
            o.upstream_task_ids.add(self.task_id)

    def set_upstream(self, other: "BaseOperator | Iterable[BaseOperator]") -> None:
        for o in _as_list(other):
            o.set_downstream(self)

    def _check_same_dag(self, other: "BaseOperator") -> None:
        if self.dag is not None and other.dag is not None and self.dag is not other.dag:
            raise ValueError("cannot link tasks from different DAGs")
        if self.task_id == other.task_id:
            raise ValueError(f"task {self.task_id!r} cannot depend on itself")

    def __rshift__(self, other):
        """``a >> b`` means b runs after a. Returns `other` so chains work."""
        self.set_downstream(_unwrap(other))
        return other

    def __lshift__(self, other):
        """``a << b`` means a runs after b."""
        self.set_upstream(_unwrap(other))
        return other

    def __rrshift__(self, other):
        """Supports ``[a, b] >> c``."""
        self.set_upstream(_unwrap(other))
        return self

    def __rlshift__(self, other):
        """Supports ``[a, b] << c``."""
        self.set_downstream(_unwrap(other))
        return self

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self.task_id}>"


class _SafeDict(dict):
    def __missing__(self, key):  # leave unknown placeholders untouched
        return "{" + key + "}"


def _unwrap(x):
    if isinstance(x, XComArg):
        return x.operator
    if isinstance(x, (list, tuple, set)):
        return [_unwrap(i) for i in x]
    return x


def _as_list(x) -> list[BaseOperator]:
    x = _unwrap(x)
    return list(x) if isinstance(x, (list, tuple, set)) else [x]


class PythonOperator(BaseOperator):
    """Run a Python callable. Extra kwargs named in its signature get context values."""

    def __init__(
        self,
        task_id: str,
        python_callable: Callable[..., Any],
        op_args: list | None = None,
        op_kwargs: dict | None = None,
        **kwargs,
    ) -> None:
        super().__init__(task_id, **kwargs)
        if not callable(python_callable):
            raise TypeError("python_callable must be callable")
        self.python_callable = python_callable
        self.op_args = list(op_args or [])
        self.op_kwargs = dict(op_kwargs or {})

    def execute(self, context: dict[str, Any]) -> Any:
        args = [_resolve(a, context) for a in self.op_args]
        kwargs = {k: _resolve(v, context) for k, v in self.op_kwargs.items()}
        # Inject context entries the callable explicitly asks for (e.g. `ds`, `ti`).
        sig = inspect.signature(self.python_callable)
        accepts_var_kw = any(p.kind is p.VAR_KEYWORD for p in sig.parameters.values())
        for name in sig.parameters:
            if name in context and name not in kwargs:
                kwargs[name] = context[name]
        if accepts_var_kw:
            for k, v in context.items():
                kwargs.setdefault(k, v)
        return self.python_callable(*args, **kwargs)


class BranchPythonOperator(PythonOperator):
    """Callable returns the task_id(s) to follow; other direct children are skipped."""

    def execute(self, context: dict[str, Any]) -> Any:
        chosen = super().execute(context)
        chosen_ids = {chosen} if isinstance(chosen, str) else set(chosen or [])
        unknown = chosen_ids - self.downstream_task_ids
        if unknown:
            raise ValueError(f"branch returned non-downstream task(s): {sorted(unknown)}")
        context["ti"].skip_downstream(self.downstream_task_ids - chosen_ids)
        return sorted(chosen_ids)


@dataclass(frozen=True)
class XComArg:
    """A lazy reference to another task's return value.

    Passing an XComArg into a ``@task`` call both wires the dependency and,
    at run time, is replaced by the upstream task's actual output.
    """

    operator: BaseOperator
    key: str = "return_value"

    def resolve(self, context: dict[str, Any]) -> Any:
        return context["ti"].xcom_pull(task_ids=self.operator.task_id, key=self.key)

    def __rshift__(self, other):
        return self.operator >> other

    def __lshift__(self, other):
        return self.operator << other

    def __rrshift__(self, other):
        return self.operator.__rrshift__(other)  # e.g. [a, b] >> xcom_arg


def _resolve(value: Any, context: dict[str, Any]) -> Any:
    """Recursively replace XComArgs inside args/kwargs with real values."""
    if isinstance(value, XComArg):
        return value.resolve(context)
    if isinstance(value, list):
        return [_resolve(v, context) for v in value]
    if isinstance(value, tuple):
        return tuple(_resolve(v, context) for v in value)
    if isinstance(value, dict):
        return {k: _resolve(v, context) for k, v in value.items()}
    return value


def _collect_xcom_args(value: Any) -> list[XComArg]:
    if isinstance(value, XComArg):
        return [value]
    if isinstance(value, (list, tuple)):
        return [x for v in value for x in _collect_xcom_args(v)]
    if isinstance(value, dict):
        return [x for v in value.values() for x in _collect_xcom_args(v)]
    return []


def task(fn: Callable | None = None, *, task_id: str | None = None, **op_kwargs):
    """TaskFlow decorator: calling the function inside a DAG creates a task.

    ::

        @task
        def extract(): return [1, 2, 3]

        @task
        def total(rows): return sum(rows)

        total(extract())      # creates both tasks and the edge extract >> total
    """

    def decorate(func: Callable) -> Callable[..., XComArg]:
        def make(*args, **kwargs) -> XComArg:
            dag = current_dag()
            if dag is None:
                raise RuntimeError(f"@task {func.__name__} must be called inside `with DAG(...)`")
            tid = task_id or func.__name__
            # Allow the same function to be used several times in one DAG.
            if tid in dag.tasks:
                n = 1
                while f"{tid}__{n}" in dag.tasks:
                    n += 1
                tid = f"{tid}__{n}"
            op = PythonOperator(tid, python_callable=func, op_args=list(args), op_kwargs=kwargs, **op_kwargs)
            for ref in _collect_xcom_args([args, kwargs]):
                ref.operator >> op
            return XComArg(op)

        make.__wrapped__ = func
        make.__name__ = func.__name__
        make.__doc__ = func.__doc__
        return make

    return decorate(fn) if fn is not None else decorate


def chain(*tasks) -> None:
    """``chain(a, b, [c, d], e)`` == ``a >> b >> [c, d] >> e``."""
    for up, down in zip(tasks, tasks[1:]):
        ups, downs = _as_list(up), _as_list(down)
        for u in ups:
            u.set_downstream(downs)
