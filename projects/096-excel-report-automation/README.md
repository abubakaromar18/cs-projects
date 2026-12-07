# Excel Report Automation

Turn a raw sales CSV into a polished, **formula-driven** Excel workbook in one command — KPI tiles, ranked
summary tables, a region × product pivot, a heat map, data bars and native Excel charts — using
[openpyxl](https://openpyxl.readthedocs.io/).

```
$ xlreport sample/sales.csv -o sales_report.xlsx --title "Q3 Sales Report"
Wrote sales_report.xlsx (120 orders, revenue $79,174.05)
  East         28 orders  $   22,414.19
  West         30 orders  $   20,058.93
  South        26 orders  $   19,913.58
  North        36 orders  $   16,787.35
```

## The generated workbook

| Sheet | Contents |
|-------|----------|
| **Summary** | Title + period line, four KPI tiles (revenue, orders, units, avg order value), *Revenue by region* table with share-of-total data bars and a bar chart, *Monthly trend* table with a line chart |
| **Pivot** | Region × product revenue matrix with row/column totals, white→blue colour-scale heat map, frozen headers |
| **Data** | The cleaned input as an Excel Table (filter buttons, banded rows), per-row `Revenue = Units × Unit Price` formula, frozen header |

Every number on Summary and Pivot is an Excel formula (`SUM`, `COUNTIFS`, `SUMIFS`) pointing at the Data
sheet, so the report stays live: fix a row in Data and everything — tables and charts — updates.

## CS / engineering concepts

- **Separation of concerns** — `data.py` (parse, validate, aggregate) knows nothing about Excel; `report.py`
  only does presentation. Each is tested in isolation.
- **Input validation with precise errors** — every bad row raises `DataError` with its line number
  (`line 7: units must be an integer, got 'ten'`); tolerates a UTF-8 BOM and padded headers.
- **Exact decimal arithmetic** — money uses `decimal.Decimal`, so `3 × 0.10 == 0.30` exactly.
- **Hash aggregation / group-by and cross-tabs** — the same algorithms a database uses for `GROUP BY` and
  `PIVOT`, implemented with dictionaries in O(n).
- **Declarative vs. computed output** — Python decides *layout* (which rows exist, their order), while the
  spreadsheet engine computes *values*. Absolute (`$H$2`) vs. mixed (`$A9`, `B$3`) references make the
  formulas correct when copied across a grid.
- **Differential testing** — `tests/test_recalc.py` has LibreOffice recalculate the workbook headlessly and
  checks every formula result against the pure-Python aggregates.

## Layout

```
src/xlreport/
  data.py      CSV -> validated Sale records; group_by, monthly, pivot
  styles.py    fonts, fills, borders, number formats shared by all sheets
  report.py    builds the three sheets, charts and conditional formatting
  cli.py       argparse front end
sample/sales.csv   120 generated demo rows (Jul–Sep 2026)
tests/             pytest suite (data, report structure, CLI, LibreOffice recalculation)
```

## Build, run, test

Requires Python 3.10+.

```bash
make install          # pip install -e '.[test]'
make demo             # writes sales_report.xlsx from the sample data
make test             # runs pytest (24 tests)

# or directly
xlreport data.csv -o out/report.xlsx --title "Monthly Sales" --region North --region East
python -m xlreport data.csv            # without installing (PYTHONPATH=src)
```

Input format (header required; extra columns are ignored):

```csv
date,region,rep,product,units,unit_price
2026-07-03,North,Alice,Widget,10,2.50
```

The recalculation test runs only when `soffice`/`libreoffice` is on `PATH`; otherwise it is skipped. Excel
itself recalculates on open (the workbook sets `fullCalcOnLoad`).

## Possible extensions

- A YAML/JSON *report spec* so users choose group-by fields, filters and charts without code.
- Per-rep sheets, or one workbook per region, generated in a loop.
- Period-over-period comparison columns (Δ and %Δ vs. previous month).
- Read directly from SQLite/PostgreSQL instead of CSV.
- Email or upload the finished report on a schedule.
