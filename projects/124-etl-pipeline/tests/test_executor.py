import threading
import time
from datetime import date, datetime

import pytest

from minflow import (
    DAG,
    BranchPythonOperator,
    DagRunner,
    MetadataStore,
    PythonOperator,
    SkipTask,
    State,
    TriggerRule,
    task,
)


def runner(dag, **kw):
    kw.setdefault("sleep", lambda s: None)
    return DagRunner(dag, MetadataStore(), **kw)


def test_xcom_flows_through_taskflow():
    with DAG("d") as dag:

        @task
        def extract():
            return [1, 2, 3, 4]

        @task
        def square(xs):
            return [x * x for x in xs]

        @task
        def total(xs, ds):
            return {"ds": ds, "sum": sum(xs)}

        total(square(extract()))
    r = runner(dag)
    res = r.run(date(2024, 5, 1))
    assert res.ok
    assert r.store.xcom_pull("d", res.logical_date, "total") == {"ds": "2024-05-01", "sum": 30}


def test_failure_marks_downstream_upstream_failed_and_run_failed():
    def boom():
        raise RuntimeError("kaboom")

    with DAG("d") as dag:
        a = PythonOperator("a", python_callable=boom)
        b = PythonOperator("b", python_callable=lambda: 1)
        c = PythonOperator("c", python_callable=lambda: 1)
        side = PythonOperator("side", python_callable=lambda: 1)
        a >> b >> c
    res = runner(dag).run("2024-01-01")
    assert res.state is State.FAILED
    assert res.task_states == {
        "a": State.FAILED,
        "side": State.SUCCESS,
        "b": State.UPSTREAM_FAILED,
        "c": State.UPSTREAM_FAILED,
    }
    assert "kaboom" in res.errors["a"]


def test_retries_with_exponential_backoff():
    calls, waits = [], []

    def flaky():
        calls.append(1)
        if len(calls) < 3:
            raise ConnectionError("transient")
        return "ok"

    with DAG("d") as dag:
        PythonOperator("f", python_callable=flaky, retries=3, retry_delay=1.0, retry_exponential_backoff=True)
    r = DagRunner(dag, MetadataStore(), sleep=waits.append)
    res = r.run("2024-01-01")
    assert res.ok and len(calls) == 3
    assert waits == [1.0, 2.0]
    assert r.store.task_states("d", res.logical_date)["f"].try_number == 3


def test_retries_exhausted():
    with DAG("d") as dag:
        PythonOperator("f", python_callable=lambda: 1 / 0, retries=2)
    r = runner(dag)
    res = r.run("2024-01-01")
    assert res.task_states["f"] is State.FAILED
    row = r.store.task_states("d", res.logical_date)["f"]
    assert row.try_number == 3 and "ZeroDivisionError" in row.error


def test_resume_skips_succeeded_tasks():
    counts = {"a": 0, "b": 0}
    fail = {"on": True}

    def a():
        counts["a"] += 1
        return "A"

    def b():
        counts["b"] += 1
        if fail["on"]:
            raise ValueError("bad data")
        return "B"

    with DAG("d") as dag:
        PythonOperator("a", python_callable=a) >> PythonOperator("b", python_callable=b)
    r = runner(dag)
    assert not r.run("2024-01-01").ok
    fail["on"] = False
    res = r.run("2024-01-01")
    assert res.ok
    assert counts == {"a": 1, "b": 2}  # a was not re-executed


def test_clear_forces_rerun_of_task_and_downstream():
    counts = {"a": 0, "b": 0}
    with DAG("d") as dag:
        a = PythonOperator("a", python_callable=lambda: counts.__setitem__("a", counts["a"] + 1))
        b = PythonOperator("b", python_callable=lambda: counts.__setitem__("b", counts["b"] + 1))
        a >> b
    r = runner(dag)
    r.run("2024-01-01")
    assert r.clear("2024-01-01", "a") == {"a", "b"}
    r.run("2024-01-01")
    assert counts == {"a": 2, "b": 2}


def test_skip_propagates_but_all_done_runs():
    def skipper():
        raise SkipTask("no file today")

    with DAG("d") as dag:
        s = PythonOperator("s", python_callable=skipper)
        child = PythonOperator("child", python_callable=lambda: 1)
        cleanup = PythonOperator("cleanup", python_callable=lambda: 1, trigger_rule=TriggerRule.ALL_DONE)
        s >> child >> cleanup
    res = runner(dag).run("2024-01-01")
    assert res.ok
    assert res.task_states == {"s": State.SKIPPED, "child": State.SKIPPED, "cleanup": State.SUCCESS}


def test_one_failed_alert_and_none_failed_join():
    with DAG("d") as dag:
        bad = PythonOperator("bad", python_callable=lambda: 1 / 0)
        alert = PythonOperator("alert", python_callable=lambda: "paged", trigger_rule="one_failed")
        good = PythonOperator("good", python_callable=lambda: 1)
        quiet = PythonOperator("quiet", python_callable=lambda: 1, trigger_rule="one_failed")
        bad >> alert
        good >> quiet
    res = runner(dag).run("2024-01-01")
    assert res.task_states["alert"] is State.SUCCESS
    assert res.task_states["quiet"] is State.SKIPPED


def test_branching():
    with DAG("d") as dag:
        br = BranchPythonOperator("branch", python_callable=lambda ds: "weekend" if ds.endswith("06") else "weekday")
        weekday = PythonOperator("weekday", python_callable=lambda: 1)
        weekend = PythonOperator("weekend", python_callable=lambda: 1)
        after_weekday = PythonOperator("after_weekday", python_callable=lambda: 1)
        join = PythonOperator("join", python_callable=lambda: 1, trigger_rule=TriggerRule.NONE_FAILED)
        br >> [weekday, weekend]
        weekday >> after_weekday
        [after_weekday, weekend] >> join
    r = runner(dag)
    res = r.run("2024-01-06")
    assert res.task_states["weekend"] is State.SUCCESS
    assert res.task_states["weekday"] is State.SKIPPED
    assert res.task_states["after_weekday"] is State.SKIPPED
    assert res.task_states["join"] is State.SUCCESS
    res = r.run("2024-01-08")
    assert res.task_states["weekday"] is State.SUCCESS and res.task_states["weekend"] is State.SKIPPED


def test_branch_to_non_child_fails():
    with DAG("d") as dag:
        br = BranchPythonOperator("branch", python_callable=lambda: "nope")
        br >> PythonOperator("x", python_callable=lambda: 1)
    res = runner(dag).run("2024-01-01")
    assert res.task_states["branch"] is State.FAILED


def test_independent_tasks_run_in_parallel():
    barrier = threading.Barrier(3, timeout=5)

    def wait():
        barrier.wait()  # deadlocks (and times out) unless 3 tasks run at once
        return True

    with DAG("d") as dag:
        for i in range(3):
            PythonOperator(f"t{i}", python_callable=wait)
    assert runner(dag, max_workers=3).run("2024-01-01").ok


def test_pool_limits_concurrency():
    active, peak, lock = [0], [0], threading.Lock()

    def work():
        with lock:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
        time.sleep(0.02)
        with lock:
            active[0] -= 1

    with DAG("d", pools={"db": 1}) as dag:
        for i in range(4):
            PythonOperator(f"w{i}", python_callable=work, pool="db")
    assert runner(dag, max_workers=4).run("2024-01-01").ok
    assert peak[0] == 1


def test_timeout():
    with DAG("d") as dag:
        PythonOperator("slow", python_callable=lambda: time.sleep(1), timeout=0.05)
    res = runner(dag).run("2024-01-01")
    assert res.task_states["slow"] is State.FAILED
    assert "TaskTimeout" in res.errors["slow"]


def test_context_and_templates():
    from minflow.etl import SQLiteOperator

    seen = {}
    with DAG("d", schedule="@daily") as dag:
        PythonOperator(
            "ctx",
            python_callable=lambda ds, ds_nodash, data_interval_end, params: seen.update(
                ds=ds, nd=ds_nodash, end=data_interval_end, p=params
            ),
        )
        SQLiteOperator("sql", db_path=":memory:", sql="SELECT '{ds}' AS day, '{unknown}' AS raw")
    r = runner(dag, params={"env": "test"})
    res = r.run("2024-03-09")
    assert seen == {"ds": "2024-03-09", "nd": "20240309", "end": datetime(2024, 3, 10), "p": {"env": "test"}}
    assert r.store.xcom_pull("d", res.logical_date, "sql") == [{"day": "2024-03-09", "raw": "{unknown}"}]
    # Template rendering must not mutate the DAG's operator definition.
    assert "{ds}" in dag.tasks["sql"].sql


def test_non_serialisable_return_fails_task():
    with DAG("d") as dag:
        PythonOperator("obj", python_callable=lambda: object())
    res = runner(dag).run("2024-01-01")
    assert res.task_states["obj"] is State.FAILED and "JSON" in res.errors["obj"]


def test_backfill_and_catch_up():
    with DAG("d", schedule="@daily", start_date=date(2024, 1, 1)) as dag:

        @task
        def emit(ds):
            return ds

        emit()
    r = runner(dag)
    results = r.backfill(date(2024, 1, 1), date(2024, 1, 3))
    assert [x.logical_date[:10] for x in results] == ["2024-01-01", "2024-01-02", "2024-01-03"]
    # Scheduler tick on Jan 6 at noon: 01..03 already succeeded, 04 and 05 are due.
    ran = r.catch_up(now=datetime(2024, 1, 6, 12))
    assert [x.logical_date[:10] for x in ran] == ["2024-01-04", "2024-01-05"]
    assert r.catch_up(now=datetime(2024, 1, 6, 12)) == []


def test_catchup_false_runs_only_latest():
    with DAG("d", schedule="@daily", start_date=date(2024, 1, 1), catchup=False) as dag:
        PythonOperator("t", python_callable=lambda: 1)
    ran = runner(dag).catch_up(now=datetime(2024, 1, 10))
    assert [x.logical_date[:10] for x in ran] == ["2024-01-09"]


def test_cycle_rejected_before_running():
    with DAG("d") as dag:
        a = PythonOperator("a", python_callable=lambda: 1)
        b = PythonOperator("b", python_callable=lambda: 1)
        a >> b >> a
    with pytest.raises(ValueError, match="cycle"):
        runner(dag).run("2024-01-01")


def test_explicit_xcom_push_pull():
    def producer(ti):
        ti.xcom_push("rows", 42)

    def consumer(ti):
        return ti.xcom_pull(task_ids="p", key="rows") + 1

    with DAG("d") as dag:
        PythonOperator("p", python_callable=producer) >> PythonOperator("c", python_callable=consumer)
    r = runner(dag)
    res = r.run("2024-01-01")
    assert r.store.xcom_pull("d", res.logical_date, "c") == 43


def test_test_task_runs_in_isolation():
    with DAG("d") as dag:
        PythonOperator("only", python_callable=lambda ds: f"hello {ds}")
    assert runner(dag).test_task("only", "2024-02-02") == "hello 2024-02-02"
