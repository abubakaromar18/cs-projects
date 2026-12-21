"""End-to-end: the example sales DAG through the CLI against temp storage."""
import shutil
import sqlite3
from pathlib import Path

import pytest

from minflow.cli import main

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


@pytest.fixture
def env(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    shutil.copytree(EXAMPLES / "data" / "raw", raw)
    monkeypatch.setenv("MINFLOW_RAW_DIR", str(raw))
    monkeypatch.setenv("MINFLOW_WAREHOUSE", str(tmp_path / "wh.db"))
    monkeypatch.setenv("MINFLOW_REPORTS_DIR", str(tmp_path / "reports"))
    base = ["--dags-folder", str(EXAMPLES), "--db", str(tmp_path / "meta.db")]
    return tmp_path, base


def revenue(db):
    with sqlite3.connect(db) as c:
        return c.execute("SELECT day, region, orders, units, revenue FROM daily_revenue ORDER BY 1, 2").fetchall()


def test_backfill_produces_expected_warehouse(env, capsys):
    tmp, base = env
    assert main(base + ["backfill", "sales_daily", "--start", "2024-01-01", "--end", "2024-01-03"]) == 0
    out = capsys.readouterr().out
    assert "3/3 runs succeeded" in out and "[ALERT] 2024-01-02" in out
    assert revenue(tmp / "wh.db") == [
        ("2024-01-01", "EU", 3, 6, 219.86),
        ("2024-01-01", "NA", 2, 3, 544.0),
        ("2024-01-02", "EU", 1, 1, 69.0),
        ("2024-01-02", "NA", 3, 5, 2477.48),
        ("2024-01-03", "EU", 2, 2, 284.45),
    ]
    with sqlite3.connect(tmp / "wh.db") as c:
        assert c.execute("SELECT COUNT(*) FROM rejected_orders").fetchone() == (4,)
    # Day 1 is clean -> report published; days 2-3 fell below the quality bar -> alert.
    assert sorted(p.name for p in (tmp / "reports").iterdir()) == ["revenue_2024-01-01.csv"]


def test_rerun_after_clear_is_idempotent(env, capsys):
    tmp, base = env
    main(base + ["backfill", "sales_daily", "--start", "2024-01-01", "--end", "2024-01-03"])
    before = revenue(tmp / "wh.db")
    assert main(base + ["clear", "sales_daily", "extract_orders", "2024-01-02"]) == 0
    assert main(base + ["run", "sales_daily", "2024-01-02"]) == 0
    assert revenue(tmp / "wh.db") == before


def test_missing_file_skips_downstream(env, capsys):
    tmp, base = env
    (tmp / "raw" / "orders_2024-01-02.csv").unlink()
    assert main(base + ["run", "sales_daily", "2024-01-02"]) == 0
    out = capsys.readouterr().out
    assert "extract_orders      skipped" in out and "load_orders         skipped" in out
    assert "cleanup             success" in out


def test_list_graph_status_test(env, capsys):
    _, base = env
    assert main(base + ["list"]) == 0
    assert "sales_daily" in capsys.readouterr().out
    assert main(base + ["graph", "sales_daily", "--dot"]) == 0
    assert '"load_orders" -> "daily_summary";' in capsys.readouterr().out
    assert main(base + ["test", "sales_daily", "extract_customers", "2024-01-01"]) == 0
    assert "Ada Lovelace" in capsys.readouterr().out
    main(base + ["run", "sales_daily", "2024-01-01"])
    capsys.readouterr()
    assert main(base + ["status", "sales_daily"]) == 0
    assert "2024-01-01T00:00:00  success" in capsys.readouterr().out
    assert main(base + ["status", "sales_daily", "2024-01-01"]) == 0
    assert "publish_report" in capsys.readouterr().out
    assert main(base + ["run", "nope"]) == 2
