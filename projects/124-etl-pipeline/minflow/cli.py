"""Command-line interface: ``python -m minflow <command> ...``.

DAGs are discovered by importing every ``*.py`` file in a DAGs folder and
collecting module-level :class:`DAG` objects, just like Airflow's DagBag.
"""
from __future__ import annotations

import argparse
import importlib.util
import logging
import sys
from datetime import date, datetime
from pathlib import Path

from .dag import DAG
from .executor import DagRunner, logical_key
from .store import MetadataStore


def load_dags(folder: str | Path) -> dict[str, DAG]:
    """Import every Python file in `folder` and return the DAGs it defines."""
    dags: dict[str, DAG] = {}
    folder = Path(folder)
    if not folder.is_dir():
        raise SystemExit(f"DAGs folder not found: {folder}")
    for path in sorted(folder.glob("*.py")):
        if path.name.startswith("_"):
            continue
        spec = importlib.util.spec_from_file_location(f"minflow_dags.{path.stem}", path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        for obj in vars(module).values():
            if isinstance(obj, DAG):
                if obj.dag_id in dags and dags[obj.dag_id] is not obj:
                    raise SystemExit(f"duplicate dag_id {obj.dag_id!r} in {path}")
                dags[obj.dag_id] = obj
    return dags


def _date(s: str) -> datetime:
    try:
        return datetime.fromisoformat(s)
    except ValueError as e:
        raise argparse.ArgumentTypeError(f"invalid date {s!r}; use YYYY-MM-DD") from e


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="minflow", description="Airflow-style DAG runner for ETL pipelines")
    p.add_argument("--dags-folder", default="examples", help="folder of DAG files (default: examples)")
    p.add_argument("--db", default=".minflow/minflow.db", help="metadata database path")
    p.add_argument("-v", "--verbose", action="store_true", help="log every task transition")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list", help="list DAGs")

    g = sub.add_parser("graph", help="show a DAG's structure")
    g.add_argument("dag_id")
    g.add_argument("--dot", action="store_true", help="emit Graphviz DOT")

    r = sub.add_parser("run", help="run (or resume) a DAG for one logical date")
    r.add_argument("dag_id")
    r.add_argument("date", type=_date, nargs="?", default=None, help="logical date (default: today)")
    r.add_argument("--workers", type=int, default=4)

    b = sub.add_parser("backfill", help="run a DAG for every scheduled date in a range")
    b.add_argument("dag_id")
    b.add_argument("--start", type=_date, required=True)
    b.add_argument("--end", type=_date, required=True)
    b.add_argument("--workers", type=int, default=4)

    t = sub.add_parser("test", help="run a single task, ignoring dependencies and state")
    t.add_argument("dag_id")
    t.add_argument("task_id")
    t.add_argument("date", type=_date)

    s = sub.add_parser("status", help="show run history, or task states for one date")
    s.add_argument("dag_id")
    s.add_argument("date", type=_date, nargs="?")

    c = sub.add_parser("clear", help="reset a task (and downstream) so it reruns")
    c.add_argument("dag_id")
    c.add_argument("task_id")
    c.add_argument("date", type=_date)
    c.add_argument("--only", action="store_true", help="don't clear downstream tasks")

    sc = sub.add_parser("scheduler", help="one scheduler tick: run every due interval")
    sc.add_argument("dag_id")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(asctime)s %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
    )
    dags = load_dags(args.dags_folder)

    if args.cmd == "list":
        for dag_id, dag in sorted(dags.items()):
            sched = dag.schedule if dag.schedule is not None else "manual"
            print(f"{dag_id:<24} {str(sched):<10} {len(dag)} tasks  {dag.description}")
        return 0

    if args.dag_id not in dags:
        print(f"unknown DAG {args.dag_id!r}; known: {', '.join(sorted(dags)) or '(none)'}", file=sys.stderr)
        return 2
    dag = dags[args.dag_id]
    store = MetadataStore(args.db)
    runner = DagRunner(dag, store, max_workers=getattr(args, "workers", 4))

    if args.cmd == "graph":
        print(dag.to_dot() if args.dot else dag.to_ascii())
        return 0
    if args.cmd == "run":
        result = runner.run(args.date or date.today())
        print(result.summary())
        for tid, err in result.errors.items():
            print(f"  ! {tid}: {err}")
        return 0 if result.ok else 1
    if args.cmd == "backfill":
        results = runner.backfill(args.start, args.end)
        for res in results:
            print(f"{res.logical_date}  {res.state.value:<8} {res.duration:.2f}s")
        failed = [r for r in results if not r.ok]
        print(f"{len(results) - len(failed)}/{len(results)} runs succeeded")
        return 0 if not failed else 1
    if args.cmd == "test":
        value = runner.test_task(args.task_id, args.date)
        print(repr(value))
        return 0
    if args.cmd == "status":
        if args.date is None:
            for ld, st in store.list_dag_runs(dag.dag_id):
                print(f"{ld}  {st.value}")
        else:
            rows = store.task_states(dag.dag_id, logical_key(args.date))
            for t in dag.topological_order():
                row = rows.get(t.task_id)
                state = row.state.value if row else "none"
                extra = f"  try={row.try_number}" if row else ""
                err = f"  error={row.error}" if row and row.error else ""
                print(f"{t.task_id:<24} {state:<16}{extra}{err}")
        return 0
    if args.cmd == "clear":
        ids = runner.clear(args.date, args.task_id, downstream=not args.only)
        print("cleared: " + ", ".join(sorted(ids)))
        return 0
    if args.cmd == "scheduler":
        results = runner.catch_up()
        if not results:
            print("nothing due")
        for res in results:
            print(f"{res.logical_date}  {res.state.value}")
        return 0 if all(r.ok for r in results) else 1
    return 2  # pragma: no cover


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
