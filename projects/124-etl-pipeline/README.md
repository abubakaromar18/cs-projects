# ETL Pipeline — `minflow`, an Airflow-style DAG engine

A small, **dependency-free** (stdlib-only) workflow engine modelled on Apache
Airflow, plus a reusable extract/transform/load toolkit and a complete example
pipeline that turns messy daily CSV order drops into clean warehouse tables.

```
extract_orders ─┐
                ├─> clean_orders ─┬─> enrich ─> load_orders ─> daily_summary ─> check_quality ─┬─> publish_report ─┐
extract_customers ┘               └─> quarantine_rejects                                       └─> alert_low_quality ┴─> cleanup
```

## Features

| Engine (`minflow/`) | ETL toolkit (`minflow/etl/`) |
| --- | --- |
| `DAG` context manager, `a >> b`, `[a, b] >> c`, `chain()` | `read_csv`, `read_jsonl`, `read_glob` (with lineage), `read_sql` |
| TaskFlow `@task` decorator — passing a result wires the edge *and* the data | `apply_schema` — typed casting (`int`, `money`, `date`, …) with a quarantine of bad rows |
| `PythonOperator`, `BranchPythonOperator`, `SQLiteOperator` with `{ds}` templates | `validate` (named rules), `dedupe` (keep first/last), `derive` |
| Parallel ready-set executor (thread pool) with **pools** to limit concurrency | `aggregate` (group-by: sum/count/avg/min/max/count_distinct) |
| Retries with fixed or exponential backoff, per-task timeouts | Hash `join` (inner / left) |
| Trigger rules: `all_success`, `all_done`, `one_success`, `one_failed`, `none_failed` | Idempotent loads: `upsert` (ON CONFLICT) and `replace_partition` |
| Skips (`SkipTask`) and branching, with correct propagation | Automatic table creation + additive schema evolution |
| SQLite metadata store: run/task state, try numbers, errors, XComs | Atomic file writes (`write_csv`, `write_jsonl` via temp + rename) |
| Resume failed runs, `clear` a task + downstream, backfill, scheduler tick with `catchup` | SQL-identifier validation (no injection via table/column names) |
| Schedules: `@hourly`, `@daily`, `@weekly`, `@monthly`, any `timedelta` | |

## Key CS concepts

- **DAGs and topological sorting** — Kahn's algorithm (O(V+E), deterministic
  tie-breaking) for ordering; DFS with white/grey/black colouring to find and
  report an actual cycle path (`a -> b -> c -> a`).
- **Dependency-driven parallel scheduling** — the runner keeps a *ready set*:
  a task becomes runnable once every upstream task is finished, the trigger
  rule is evaluated, and runnable tasks are dispatched to a worker pool.
  Independent branches run concurrently; resource pools act as counting semaphores.
- **State machines** — each task instance moves through
  `none → queued → running → (up_for_retry →)* success | failed | skipped | upstream_failed`.
- **Durability and idempotency** — every transition is persisted to SQLite,
  so a crashed or failed run *resumes*; loads use upserts or partition
  replacement inside a transaction, so re-running a date never duplicates data.
- **Logical dates and data intervals** — a daily run for `2024-01-02`
  processes `[2024-01-02, 2024-01-03)` and is only *due* once that interval
  closes; backfills enumerate intervals, `catchup=False` takes only the latest.
- **Data quality** — schema enforcement, rule-based validation and a
  dead-letter (quarantine) table instead of failing the whole batch.
- **Hash joins and group-by aggregation** implemented from scratch.
- **Inter-task communication** — XComs as small JSON messages, with
  TaskFlow `XComArg` placeholders resolved lazily at run time.

## Layout

```
minflow/
  dag.py         DAG, topological sort, cycle detection, DOT/ASCII rendering
  task.py        BaseOperator, PythonOperator, BranchPythonOperator, @task, XComArg, trigger rules
  executor.py    DagRunner: parallel ready-set scheduler, retries, timeouts, backfill, catch_up
  store.py       SQLite metadata store (dag_run, task_instance, xcom tables)
  schedule.py    interval schedules and logical-date arithmetic
  cli.py         `python -m minflow ...`
  etl/           extract.py, transform.py, load.py, operators.py (SQLiteOperator)
examples/
  sales_pipeline.py   the example DAG
  data/raw/           three days of sample orders (with deliberate defects) + customers
tests/                58 pytest tests (unit + end-to-end through the CLI)
```

## Build, run, test

Requires Python ≥ 3.10; no runtime dependencies.

```bash
make install          # pip install -e '.[dev]'   (just pytest)
make test             # python -m pytest -q
make graph            # show the example DAG
make demo             # backfill the example over 2024-01-01..03
```

CLI (all commands take `--dags-folder` (default `examples`) and `--db` (default `.minflow/minflow.db`); add `-v` for per-task logs):

```bash
python -m minflow list
python -m minflow graph sales_daily [--dot | dot -Tpng > dag.png]
python -m minflow run sales_daily 2024-01-02          # run or resume one date
python -m minflow backfill sales_daily --start 2024-01-01 --end 2024-01-03
python -m minflow status sales_daily [2024-01-02]     # run history / task states
python -m minflow clear sales_daily extract_orders 2024-01-02   # rerun it + downstream
python -m minflow test sales_daily extract_customers 2024-01-01 # run one task in isolation
python -m minflow scheduler sales_daily               # run every closed, unsuccessful interval
```

The example writes to `.minflow/warehouse.db` and `.minflow/reports/`; override
with `MINFLOW_WAREHOUSE`, `MINFLOW_REPORTS_DIR`, `MINFLOW_RAW_DIR`.

## Example output

```
$ python -m minflow backfill sales_daily --start 2024-01-01 --end 2024-01-03
[ALERT] 2024-01-02: only 57% of order rows passed validation (threshold 80%)
[ALERT] 2024-01-03: only 50% of order rows passed validation (threshold 80%)
2024-01-01T00:00:00  success  0.02s
2024-01-02T00:00:00  success  0.02s
2024-01-03T00:00:00  success  0.01s
3/3 runs succeeded

$ python -m minflow status sales_daily 2024-01-03
extract_customers        success           try=1
extract_orders           success           try=1
clean_orders             success           try=1
enrich                   success           try=1
quarantine_rejects       success           try=1
load_orders              success           try=1
daily_summary            success           try=1
check_quality            success           try=1
alert_low_quality        success           try=1
publish_report           skipped           try=0
cleanup                  success           try=1
```

Resulting `daily_revenue` table:

| day | region | orders | units | revenue |
| --- | --- | --- | --- | --- |
| 2024-01-01 | EU | 3 | 6 | 219.86 |
| 2024-01-01 | NA | 2 | 3 | 544.00 |
| 2024-01-02 | EU | 1 | 1 | 69.00 |
| 2024-01-02 | NA | 3 | 5 | 2477.48 |
| 2024-01-03 | EU | 2 | 2 | 284.45 |

`rejected_orders` holds the four quarantined rows with reasons such as
`field 'quantity': invalid literal for int() … 'one'`,
`missing required field 'customer_id'`, `rule 'positive_quantity' failed`
and `rule 'known_customer' failed`. The duplicated `O1008` line is resolved by
`dedupe(keep="last")`.

## Writing your own DAG

```python
from datetime import date
from minflow import DAG, task
from minflow.etl import extract, transform, load

with DAG("users", schedule="@daily", start_date=date(2024, 1, 1),
         default_args={"retries": 2, "retry_delay": 5}) as dag:

    @task
    def pull(ds):
        return extract.read_jsonl(f"drops/users_{ds}.jsonl")

    @task
    def clean(rows):
        return transform.apply_schema(rows, {"id": "int", "email": "str"}, required=["id"]).good

    @task
    def store(rows):
        return load.upsert("warehouse.db", "users", rows, key=["id"])

    store(clean(pull()))
```

Drop the file in a folder and point `--dags-folder` at it.

## Design notes and limitations

- Tasks run in threads, which suits I/O-bound ETL. Python can't kill a thread,
  so a timed-out task is marked failed while its thread is abandoned (daemon).
- XComs are JSON; pass paths or small summaries between tasks, not huge datasets.
- Schedules are fixed intervals, not full cron expressions.

## Possible extensions

- A process-pool or remote (queue-based) executor; task-level priorities.
- Cron-expression schedules and timezone-aware logical dates.
- Sensors (wait for a file/partition), dynamic task mapping (`.expand()`).
- A small web UI rendering the graph with live task colours.
- Data-quality metrics history and SLA alerts; column-level lineage.
- Pluggable loaders for Postgres/Parquet.
