"""Daily sales ETL: raw CSV order drops -> cleaned, enriched warehouse tables.

Graph (run `python -m minflow graph sales_daily`)::

    extract_orders ──> clean_orders ──> enrich ──> load_orders ──> daily_summary ──> check_quality ─┬─> publish_report
    extract_customers ───────────────────┘   └──> quarantine_rejects                               └─> alert_low_quality
                                                                                     ...all ──> cleanup (all_done)

Every load is idempotent (partition replace / upsert), so re-running or
backfilling any date yields the same warehouse state.
"""
from __future__ import annotations

import os
from datetime import date, timedelta
from pathlib import Path

from minflow import DAG, BranchPythonOperator, PythonOperator, SkipTask, TriggerRule, task
from minflow.etl import SQLiteOperator, extract, load, transform

HERE = Path(__file__).resolve().parent
RAW = Path(os.environ.get("MINFLOW_RAW_DIR", HERE / "data" / "raw"))
WAREHOUSE = os.environ.get("MINFLOW_WAREHOUSE", str(HERE.parent / ".minflow" / "warehouse.db"))
REPORTS = Path(os.environ.get("MINFLOW_REPORTS_DIR", HERE.parent / ".minflow" / "reports"))

ORDER_SCHEMA = {
    "order_id": "str",
    "customer_id": "str",
    "product": "str",
    "quantity": "int",
    "unit_price": "money",
    "order_date": "date",
}
QUALITY_THRESHOLD = 0.8  # fraction of raw rows that must survive cleaning


with DAG(
    "sales_daily",
    schedule="@daily",
    start_date=date(2024, 1, 1),
    end_date=date(2024, 1, 3),
    description="Clean, enrich and aggregate daily order drops",
    pools={"warehouse": 1},  # serialise warehouse writers
    default_args={"retries": 2, "retry_delay": timedelta(seconds=0.2), "retry_exponential_backoff": True},
) as dag:

    @task
    def extract_orders(ds):
        path = RAW / f"orders_{ds}.csv"
        if not path.exists():
            raise SkipTask(f"no order file for {ds}")
        return extract.read_csv(path)

    @task
    def extract_customers():
        result = transform.apply_schema(
            extract.read_csv(RAW / "customers.csv"),
            {"customer_id": "str", "name": "str", "region": "str", "signup_date": "date"},
            required=["customer_id"],
        )
        return result.good

    @task
    def clean_orders(rows, customers):
        typed = transform.apply_schema(rows, ORDER_SCHEMA, required=["order_id", "customer_id", "quantity"])
        known = {c["customer_id"] for c in customers}
        checked = transform.validate(
            typed.good,
            {
                "positive_quantity": lambda r: r["quantity"] > 0,
                "non_negative_price": lambda r: r["unit_price"] is not None and r["unit_price"] >= 0,
                "known_customer": lambda r: r["customer_id"] in known,
            },
        )
        # A re-sent order line (same order_id) is a correction: keep the last one.
        good = transform.dedupe(checked.good, key=["order_id"], keep="last")
        rejected = [r.to_dict() for r in typed.rejected + checked.rejected]
        return {"good": good, "rejected": rejected, "raw_count": len(rows)}

    @task
    def enrich(cleaned, customers):
        rows = transform.join(cleaned["good"], customers, on="customer_id", how="left")
        return transform.derive(rows, line_total=lambda r: round(r["quantity"] * r["unit_price"], 2))

    @task
    def quarantine_rejects(cleaned, ds):
        rows = [{"reason": r["reason"], "raw": r["record"]} for r in cleaned["rejected"]]
        return load.replace_partition(WAREHOUSE, "rejected_orders", rows, "batch_date", ds)

    @task(pool="warehouse")
    def load_orders(rows, ds):
        cols = ["order_id", "customer_id", "name", "region", "product", "quantity", "unit_price", "line_total"]
        slim = [{c: r.get(c) for c in cols} for r in rows]
        return load.replace_partition(WAREHOUSE, "fact_orders", slim, "order_date", ds)

    cleaned = clean_orders(extract_orders(), customers := extract_customers())
    enriched = enrich(cleaned, customers)
    loaded = load_orders(enriched)
    quarantine_rejects(cleaned)

    daily_summary = SQLiteOperator(
        "daily_summary",
        db_path=WAREHOUSE,
        pool="warehouse",
        sql="""
            CREATE TABLE IF NOT EXISTS daily_revenue (
                day TEXT, region TEXT, orders INTEGER, units INTEGER, revenue REAL,
                PRIMARY KEY (day, region));
            DELETE FROM daily_revenue WHERE day = '{ds}';
            INSERT INTO daily_revenue
                SELECT order_date, COALESCE(region, 'UNKNOWN'), COUNT(*), SUM(quantity), ROUND(SUM(line_total), 2)
                FROM fact_orders WHERE order_date = '{ds}' GROUP BY 1, 2;
            SELECT region, orders, units, revenue FROM daily_revenue WHERE day = '{ds}' ORDER BY region
        """,
    )
    loaded >> daily_summary

    def _choose(ti):
        stats = ti.xcom_pull(task_ids="clean_orders")
        ratio = len(stats["good"]) / max(stats["raw_count"], 1)
        ti.xcom_push("quality_ratio", round(ratio, 3))
        return "publish_report" if ratio >= QUALITY_THRESHOLD else "alert_low_quality"

    check_quality = BranchPythonOperator("check_quality", python_callable=_choose)

    def _publish(ti, ds):
        summary = ti.xcom_pull(task_ids="daily_summary") or []
        return load.write_csv(REPORTS / f"revenue_{ds}.csv", summary)

    def _alert(ti, ds):
        ratio = ti.xcom_pull(task_ids="check_quality", key="quality_ratio")
        msg = f"[ALERT] {ds}: only {ratio:.0%} of order rows passed validation (threshold {QUALITY_THRESHOLD:.0%})"
        print(msg)  # a real deployment would page/email here
        return msg

    publish = PythonOperator("publish_report", python_callable=_publish)
    alert = PythonOperator("alert_low_quality", python_callable=_alert)
    cleanup = PythonOperator(
        "cleanup", python_callable=lambda ds: f"run for {ds} complete", trigger_rule=TriggerRule.ALL_DONE
    )

    daily_summary >> check_quality >> [publish, alert]
    [publish, alert] >> cleanup
