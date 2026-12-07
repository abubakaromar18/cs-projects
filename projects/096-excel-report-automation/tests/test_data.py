import io
from decimal import Decimal

import pytest

from xlreport.data import DataError, group_by, load_sales, monthly, pivot, read_sales


def test_parses_typed_records(sales):
    assert len(sales) == 5
    first = sales[0]
    assert first.units == 10 and first.unit_price == Decimal("2.50")
    assert first.revenue == Decimal("25.00")
    assert first.month == "2026-07"


def test_decimal_money_is_exact(sales):
    # 3 * 0.10 is exactly 0.30 with Decimal; float would give 0.30000000000000004
    assert sales[-1].revenue == Decimal("0.30")


def test_group_by_sorts_by_revenue_desc(sales):
    groups = group_by(sales, lambda s: s.region)
    assert [g.key for g in groups] == ["North", "South", "East"]
    north = groups[0]
    assert (north.orders, north.units, north.revenue) == (2, 11, Decimal("35.00"))
    assert sum(g.revenue for g in groups) == sum(s.revenue for s in sales)


def test_monthly_is_chronological(sales):
    assert [g.key for g in monthly(sales)] == ["2026-07", "2026-08", "2026-09"]


def test_pivot_cells(sales):
    rows, cols, cells = pivot(sales, lambda s: s.region, lambda s: s.product)
    assert rows == ["East", "North", "South"]
    assert cols == ["Gadget", "Widget"]
    assert cells[("North", "Gadget")] == Decimal("10.00")
    assert ("East", "Gadget") not in cells


def test_header_whitespace_and_bom_tolerated(tmp_path):
    p = tmp_path / "bom.csv"
    p.write_text(" date , region,rep,product,units,unit_price\n2026-01-01,N,A,W,1,1\n", encoding="utf-8-sig")
    assert load_sales(p)[0].region == "N"


@pytest.mark.parametrize("body, message", [
    ("2026-13-01,N,A,W,1,1", "bad date"),
    ("2026-01-01,N,A,W,one,1", "units must be an integer"),
    ("2026-01-01,N,A,W,1,abc", "unit_price must be a number"),
    ("2026-01-01,,A,W,1,1", "missing value for 'region'"),
    ("2026-01-01,N,A,W,-1,1", "units and unit_price must be non-negative"),
])
def test_bad_rows_report_line_numbers(body, message):
    text = "date,region,rep,product,units,unit_price\n" + body + "\n"
    with pytest.raises(DataError, match=f"line 2: {message}"):
        read_sales(io.StringIO(text))


def test_missing_columns():
    with pytest.raises(DataError, match="missing column.*unit_price"):
        read_sales(io.StringIO("date,region,rep,product,units\n"))


def test_empty_file():
    with pytest.raises(DataError, match="no data rows"):
        read_sales(io.StringIO("date,region,rep,product,units,unit_price\n"))
