import sqlite3

import pytest

from minflow.etl import extract, load, transform


def test_apply_schema_casts_and_quarantines():
    rows = [
        {"id": "1", "amt": "$1,234.567", "day": "03/04/2024", "ok": "yes", "junk": "x"},
        {"id": "two", "amt": "1", "day": "2024-01-01", "ok": "no"},
        {"id": "", "amt": "1", "day": "2024-01-01", "ok": "no"},
        {"id": "3", "amt": "", "day": "2024.01.01", "ok": "t"},
    ]
    res = transform.apply_schema(rows, {"id": "int", "amt": "money", "day": "date", "ok": "bool"}, required=["id"])
    assert res.good == [{"id": 1, "amt": 1234.57, "day": "2024-03-04", "ok": True}]
    reasons = [r.reason for r in res.rejected]
    assert "field 'id'" in reasons[0]
    assert reasons[1] == "missing required field 'id'"
    assert "unrecognised date" in reasons[2]


def test_apply_schema_unknown_type():
    with pytest.raises(ValueError):
        transform.apply_schema([], {"x": "uuid"})


def test_validate_and_dedupe():
    rows = [{"k": 1, "v": 1}, {"k": 2, "v": -1}, {"k": 1, "v": 5}, {"k": 3, "v": 2}]
    res = transform.validate(rows, {"non_negative": lambda r: r["v"] >= 0})
    assert [r.reason for r in res.rejected] == ["rule 'non_negative' failed"]
    assert transform.dedupe(res.good, ["k"]) == [{"k": 1, "v": 5}, {"k": 3, "v": 2}]
    assert transform.dedupe(res.good, ["k"], keep="first") == [{"k": 1, "v": 1}, {"k": 3, "v": 2}]


def test_aggregate():
    rows = [
        {"r": "EU", "x": 1.0, "u": "a"},
        {"r": "NA", "x": 2.5, "u": "a"},
        {"r": "EU", "x": 3.0, "u": "b"},
        {"r": "EU", "x": None, "u": "b"},
    ]
    out = transform.aggregate(
        rows,
        by=["r"],
        metrics={"n": ("count", "*"), "total": ("sum", "x"), "avg": ("avg", "x"), "users": ("count_distinct", "u")},
    )
    assert out == [
        {"r": "EU", "n": 3, "total": 4.0, "avg": 2.0, "users": 2},
        {"r": "NA", "n": 1, "total": 2.5, "avg": 2.5, "users": 1},
    ]


def test_hash_join_inner_and_left():
    orders = [{"id": 1, "c": "a"}, {"id": 2, "c": "z"}]
    cust = [{"c": "a", "name": "Ada", "id": 99}]
    assert transform.join(orders, cust, on="c") == [{"id": 1, "c": "a", "name": "Ada", "id_right": 99}]
    left = transform.join(orders, cust, on="c", how="left")
    assert left[1] == {"id": 2, "c": "z", "name": None, "id_right": None}


def test_derive():
    assert transform.derive([{"q": 2, "p": 1.5}], t=lambda r: r["q"] * r["p"]) == [{"q": 2, "p": 1.5, "t": 3.0}]


def test_read_csv_strips_headers_and_values(tmp_path):
    p = tmp_path / "a.csv"
    p.write_text(" a , b\n 1 , x \n")
    assert extract.read_csv(p) == [{"a": "1", "b": "x"}]


def test_read_jsonl_and_glob(tmp_path):
    (tmp_path / "1.jsonl").write_text('{"a": 1}\n\n{"a": 2}\n')
    (tmp_path / "2.csv").write_text("a\n3\n")
    assert extract.read_jsonl(tmp_path / "1.jsonl") == [{"a": 1}, {"a": 2}]
    rows = extract.read_glob(tmp_path, "*")
    assert [(r["a"], r["_source"]) for r in rows] == [(1, "1.jsonl"), (2, "1.jsonl"), ("3", "2.csv")]
    (tmp_path / "bad.jsonl").write_text('{"a": 1}\n{oops\n')
    with pytest.raises(ValueError, match="bad.jsonl:2"):
        extract.read_jsonl(tmp_path / "bad.jsonl")


def test_upsert_is_idempotent_and_evolves_schema(tmp_path):
    db = tmp_path / "w.db"
    load.upsert(db, "t", [{"id": 1, "v": "a"}, {"id": 2, "v": "b"}], key=["id"])
    load.upsert(db, "t", [{"id": 1, "v": "a"}, {"id": 2, "v": "b"}], key=["id"])
    load.upsert(db, "t", [{"id": 2, "v": "B", "extra": 1.5}], key=["id"])
    rows = extract.read_sql(db, "SELECT * FROM t ORDER BY id")
    assert rows == [{"id": 1, "v": "a", "extra": None}, {"id": 2, "v": "B", "extra": 1.5}]


def test_replace_partition(tmp_path):
    db = tmp_path / "w.db"
    load.replace_partition(db, "f", [{"x": 1}, {"x": 2}], "day", "2024-01-01")
    load.replace_partition(db, "f", [{"x": 3}], "day", "2024-01-02")
    load.replace_partition(db, "f", [{"x": 9}], "day", "2024-01-01")  # rerun day 1
    rows = extract.read_sql(db, "SELECT day, x FROM f ORDER BY day, x")
    assert rows == [{"day": "2024-01-01", "x": 9}, {"day": "2024-01-02", "x": 3}]
    assert load.replace_partition(tmp_path / "new.db", "none", [], "day", "d") == 0


def test_identifier_injection_rejected(tmp_path):
    with pytest.raises(ValueError, match="unsafe"):
        load.upsert(tmp_path / "w.db", "t; DROP TABLE x", [{"id": 1}], key=["id"])


def test_failed_load_rolls_back(tmp_path):
    db = tmp_path / "w.db"
    load.upsert(db, "t", [{"id": 1}], key=["id"])
    with pytest.raises(sqlite3.Error):
        # Row 2 inserts fine, row 3 can't be bound -> the whole batch must roll back.
        load.upsert(db, "t", [{"id": 2}, {"id": object()}], key=["id"])
    assert extract.read_sql(db, "SELECT COUNT(*) AS n FROM t") == [{"n": 1}]


def test_write_csv_and_jsonl(tmp_path):
    rows = [{"a": 1, "b": "x"}, {"a": 2, "c": True}]
    assert load.write_csv(tmp_path / "o" / "out.csv", rows) == 2
    assert (tmp_path / "o" / "out.csv").read_text().splitlines() == ["a,b,c", "1,x,", "2,,True"]
    load.write_jsonl(tmp_path / "out.jsonl", rows)
    assert extract.read_jsonl(tmp_path / "out.jsonl") == rows
    assert not list(tmp_path.glob("**/*.tmp"))
