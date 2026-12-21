"""DAG: a directed acyclic graph of tasks.

A DAG owns a set of tasks and the dependency edges between them. It knows how
to validate itself (no cycles, no dangling references) and how to produce a
topological ordering, which is what every executor needs to decide what may run.

Usage mirrors Airflow::

    with DAG("sales", schedule="@daily", start_date=date(2024, 1, 1)) as dag:
        a = PythonOperator(task_id="extract", python_callable=...)
        b = PythonOperator(task_id="load", python_callable=...)
        a >> b
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Iterator

from .schedule import Schedule

if TYPE_CHECKING:  # pragma: no cover
    from .task import BaseOperator


class DagCycleError(ValueError):
    """Raised when the dependency graph contains a cycle."""


class DuplicateTaskError(ValueError):
    """Raised when two tasks in one DAG share a task_id."""


# Stack of DAGs opened with ``with DAG(...)`` so operators can auto-register.
_DAG_CONTEXT: list["DAG"] = []


def current_dag() -> "DAG | None":
    return _DAG_CONTEXT[-1] if _DAG_CONTEXT else None


@dataclass
class DAG:
    dag_id: str
    schedule: str | timedelta | None = None
    start_date: date | datetime | None = None
    end_date: date | datetime | None = None
    catchup: bool = True
    default_args: dict = field(default_factory=dict)
    description: str = ""
    pools: dict[str, int] = field(default_factory=dict)  # default slot limits per pool
    tasks: dict[str, "BaseOperator"] = field(default_factory=dict, repr=False)

    # -- context manager: operators created inside register themselves --------
    def __enter__(self) -> "DAG":
        _DAG_CONTEXT.append(self)
        return self

    def __exit__(self, *exc) -> None:
        _DAG_CONTEXT.pop()

    # -- task registry ---------------------------------------------------------
    def add_task(self, task: "BaseOperator") -> None:
        if task.task_id in self.tasks:
            raise DuplicateTaskError(f"task_id {task.task_id!r} already exists in DAG {self.dag_id!r}")
        self.tasks[task.task_id] = task
        task.dag = self

    def get_task(self, task_id: str) -> "BaseOperator":
        return self.tasks[task_id]

    def __iter__(self) -> Iterator["BaseOperator"]:
        return iter(self.tasks.values())

    def __len__(self) -> int:
        return len(self.tasks)

    @property
    def roots(self) -> list["BaseOperator"]:
        """Tasks with no upstream dependencies."""
        return [t for t in self.tasks.values() if not t.upstream_task_ids]

    @property
    def leaves(self) -> list["BaseOperator"]:
        """Tasks nothing depends on."""
        return [t for t in self.tasks.values() if not t.downstream_task_ids]

    @property
    def timetable(self) -> Schedule:
        return Schedule.parse(self.schedule)

    # -- graph algorithms ------------------------------------------------------
    def topological_order(self) -> list["BaseOperator"]:
        """Kahn's algorithm: repeatedly emit nodes whose in-degree is zero.

        Ties are broken by task_id so the order is deterministic, which keeps
        logs and tests stable. Runs in O(V + E). If fewer than V nodes are
        emitted the leftovers all sit on (or behind) a cycle.
        """
        indegree = {tid: len(t.upstream_task_ids) for tid, t in self.tasks.items()}
        ready = deque(sorted(tid for tid, d in indegree.items() if d == 0))
        order: list[BaseOperator] = []
        while ready:
            tid = ready.popleft()
            order.append(self.tasks[tid])
            newly_ready = []
            for child in self.tasks[tid].downstream_task_ids:
                indegree[child] -= 1
                if indegree[child] == 0:
                    newly_ready.append(child)
            ready.extend(sorted(newly_ready))
        if len(order) != len(self.tasks):
            stuck = sorted(tid for tid, d in indegree.items() if d > 0)
            raise DagCycleError(f"cycle detected in DAG {self.dag_id!r} involving: {', '.join(stuck)}")
        return order

    def find_cycle(self) -> list[str] | None:
        """Return one concrete cycle (as a list of task_ids) or None.

        Uses iterative DFS with white/grey/black colouring; a back edge to a
        grey node closes a cycle, which we reconstruct from the parent map.
        """
        WHITE, GREY, BLACK = 0, 1, 2
        color = {tid: WHITE for tid in self.tasks}
        parent: dict[str, str] = {}
        for start in sorted(self.tasks):
            if color[start] != WHITE:
                continue
            stack = [(start, iter(sorted(self.tasks[start].downstream_task_ids)))]
            color[start] = GREY
            while stack:
                node, children = stack[-1]
                nxt = next(children, None)
                if nxt is None:
                    color[node] = BLACK
                    stack.pop()
                elif color[nxt] == GREY:
                    cycle = [nxt, node]
                    while cycle[-1] != nxt:
                        cycle.append(parent[cycle[-1]])
                    return list(reversed(cycle))
                elif color[nxt] == WHITE:
                    parent[nxt] = node
                    color[nxt] = GREY
                    stack.append((nxt, iter(sorted(self.tasks[nxt].downstream_task_ids))))
        return None

    def validate(self) -> None:
        """Check that every edge points to a known task and the graph is acyclic."""
        for t in self.tasks.values():
            for ref in t.upstream_task_ids | t.downstream_task_ids:
                if ref not in self.tasks:
                    raise ValueError(f"task {t.task_id!r} references unknown task {ref!r}")
        cycle = self.find_cycle()
        if cycle:
            raise DagCycleError(f"cycle detected in DAG {self.dag_id!r}: {' -> '.join(cycle)}")

    def upstream_closure(self, task_id: str) -> set[str]:
        """All transitive ancestors of a task (used for partial runs)."""
        seen: set[str] = set()
        todo = [task_id]
        while todo:
            for up in self.tasks[todo.pop()].upstream_task_ids:
                if up not in seen:
                    seen.add(up)
                    todo.append(up)
        return seen

    def downstream_closure(self, task_id: str) -> set[str]:
        """All transitive descendants of a task (used to clear/rerun)."""
        seen: set[str] = set()
        todo = [task_id]
        while todo:
            for down in self.tasks[todo.pop()].downstream_task_ids:
                if down not in seen:
                    seen.add(down)
                    todo.append(down)
        return seen

    # -- rendering ---------------------------------------------------------------
    def to_dot(self) -> str:
        """Graphviz DOT source for the DAG."""
        lines = [f'digraph "{self.dag_id}" {{', "  rankdir=LR;", "  node [shape=box, style=rounded];"]
        for t in self.topological_order():
            lines.append(f'  "{t.task_id}";')
        for t in self.topological_order():
            for d in sorted(t.downstream_task_ids):
                lines.append(f'  "{t.task_id}" -> "{d}";')
        lines.append("}")
        return "\n".join(lines)

    def to_ascii(self) -> str:
        """Layered text rendering: each line is one 'generation' of the DAG."""
        depth: dict[str, int] = {}
        for t in self.topological_order():
            depth[t.task_id] = max((depth[u] + 1 for u in t.upstream_task_ids), default=0)
        layers: dict[int, list[str]] = {}
        for tid, d in depth.items():
            layers.setdefault(d, []).append(tid)
        out = []
        for d in sorted(layers):
            out.append(f"[{d}] " + "  ".join(sorted(layers[d])))
        return "\n".join(out)
