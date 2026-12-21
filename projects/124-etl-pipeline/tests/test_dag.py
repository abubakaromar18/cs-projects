import pytest

from minflow import DAG, DagCycleError, DuplicateTaskError, PythonOperator, chain, task


def noop():
    return None


def make(dag, *ids):
    return [PythonOperator(i, python_callable=noop, dag=dag) for i in ids]


def test_rshift_builds_edges_and_chains():
    with DAG("d") as dag:
        a, b, c = make(dag, "a", "b", "c")
        a >> b >> c
    assert a.downstream_task_ids == {"b"}
    assert c.upstream_task_ids == {"b"}
    assert [t.task_id for t in dag.topological_order()] == ["a", "b", "c"]


def test_fan_out_fan_in_with_lists():
    with DAG("d") as dag:
        a, b, c, d = make(dag, "a", "b", "c", "d")
        a >> [b, c] >> d  # list.__rshift__ falls back to d.__rrshift__
    assert d.upstream_task_ids == {"b", "c"}
    assert dag.roots == [a] and dag.leaves == [d]
    assert dag.to_ascii().splitlines() == ["[0] a", "[1] b  c", "[2] d"]


def test_lshift_and_chain():
    with DAG("d") as dag:
        a, b, c, d = make(dag, "a", "b", "c", "d")
        b << a
        chain(b, [c, d])
    assert b.upstream_task_ids == {"a"}
    assert c.upstream_task_ids == {"b"} and d.upstream_task_ids == {"b"}


def test_topological_order_is_deterministic_and_respects_edges():
    with DAG("d") as dag:
        t = {i: op for i, op in zip("abcdef", make(dag, *"abcdef"))}
        t["f"] >> t["a"]
        t["e"] >> t["b"]
        t["a"] >> t["c"]
        t["b"] >> t["c"]
    order = [x.task_id for x in dag.topological_order()]
    assert order == ["d", "e", "f", "b", "a", "c"]
    pos = {tid: i for i, tid in enumerate(order)}
    for op in dag:
        for down in op.downstream_task_ids:
            assert pos[op.task_id] < pos[down]


def test_cycle_detected_with_path():
    with DAG("d") as dag:
        a, b, c = make(dag, "a", "b", "c")
        a >> b >> c >> a
    with pytest.raises(DagCycleError, match="cycle"):
        dag.topological_order()
    cycle = dag.find_cycle()
    assert cycle[0] == cycle[-1] and set(cycle) == {"a", "b", "c"}
    with pytest.raises(DagCycleError, match="->"):
        dag.validate()


def test_self_dependency_and_duplicate_ids_rejected():
    with DAG("d") as dag:
        (a,) = make(dag, "a")
        with pytest.raises(ValueError):
            a >> a
        with pytest.raises(DuplicateTaskError):
            make(dag, "a")


def test_cross_dag_link_rejected():
    with DAG("one") as d1:
        (a,) = make(d1, "a")
    with DAG("two") as d2:
        (b,) = make(d2, "b")
    with pytest.raises(ValueError, match="different DAGs"):
        a >> b


def test_invalid_task_id():
    with pytest.raises(ValueError):
        PythonOperator("bad id!", python_callable=noop)


def test_closures():
    with DAG("d") as dag:
        a, b, c, d = make(dag, "a", "b", "c", "d")
        a >> b >> c
        a >> d
    assert dag.downstream_closure("a") == {"b", "c", "d"}
    assert dag.upstream_closure("c") == {"a", "b"}


def test_taskflow_wires_dependencies_and_dedupes_ids():
    with DAG("d") as dag:

        @task
        def one():
            return 1

        @task
        def add(x, y):
            return x + y

        add(one(), one())
    assert set(dag.tasks) == {"one", "one__1", "add"}
    assert dag.tasks["add"].upstream_task_ids == {"one", "one__1"}


def test_taskflow_outside_dag_errors():
    @task
    def lonely():
        return 1

    with pytest.raises(RuntimeError):
        lonely()


def test_default_args_apply():
    with DAG("d", default_args={"retries": 3, "retry_delay": 2}) as dag:
        (a,) = make(dag, "a")
        b = PythonOperator("b", python_callable=noop, retries=0)
    assert a.retries == 3 and a.retry_delay == 2.0
    assert b.retries == 0


def test_dot_output():
    with DAG("d") as dag:
        a, b = make(dag, "a", "b")
        a >> b
    dot = dag.to_dot()
    assert dot.startswith('digraph "d"') and '"a" -> "b";' in dot
