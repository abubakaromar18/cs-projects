from minflow import MetadataStore, State


def test_persistence_across_instances(tmp_path):
    db = tmp_path / "meta.db"
    s = MetadataStore(db)
    s.start_dag_run("d", "2024-01-01T00:00:00")
    s.set_task_state("d", "2024-01-01T00:00:00", "t", State.RUNNING, try_number=1)
    s.set_task_state("d", "2024-01-01T00:00:00", "t", State.SUCCESS, try_number=1)
    s.xcom_push("d", "2024-01-01T00:00:00", "t", "return_value", {"n": [1, 2]})
    s.finish_dag_run("d", "2024-01-01T00:00:00", State.SUCCESS)
    s.close()

    s2 = MetadataStore(db)
    row = s2.task_states("d", "2024-01-01T00:00:00")["t"]
    assert row.state is State.SUCCESS and row.started_at and row.ended_at
    assert s2.xcom_pull("d", "2024-01-01T00:00:00", "t") == {"n": [1, 2]}
    assert s2.list_dag_runs("d") == [("2024-01-01T00:00:00", State.SUCCESS)]


def test_clear_removes_state_and_xcom():
    s = MetadataStore()
    s.set_task_state("d", "x", "a", State.SUCCESS)
    s.xcom_push("d", "x", "a", "k", 1)
    s.clear_tasks("d", "x", {"a"})
    assert s.task_states("d", "x") == {}
    assert s.xcom_pull("d", "x", "a", "k") is None


def test_try_number_preserved_when_not_given():
    s = MetadataStore()
    s.set_task_state("d", "x", "a", State.RUNNING, try_number=2)
    s.set_task_state("d", "x", "a", State.SKIPPED)
    assert s.task_states("d", "x")["a"].try_number == 2
