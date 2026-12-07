import datetime as dt

import pytest
from openpyxl import load_workbook

from xlreport.report import build_workbook, generate_report


@pytest.fixture
def wb(sales, tmp_path):
    # Round-trip through a real file so we test what Excel would open.
    path = generate_report(sales, tmp_path / "r.xlsx", "Test Report")
    return load_workbook(path)


def test_sheet_order(wb):
    assert wb.sheetnames == ["Summary", "Pivot", "Data"]


def test_data_sheet_rows_and_formulas(wb, sales):
    ws = wb["Data"]
    assert [c.value for c in ws[1]] == ["Date", "Month", "Region", "Rep", "Product", "Units", "Unit Price", "Revenue"]
    assert ws.max_row == len(sales) + 1
    assert ws["A2"].value == dt.datetime(2026, 7, 3)
    assert ws["H2"].value == "=F2*G2"
    assert ws["H2"].number_format == '"$"#,##0.00'
    assert ws.freeze_panes == "A2"
    assert "SalesData" in ws.tables
    assert ws.tables["SalesData"].ref == "A1:H6"


def test_summary_kpis_reference_data(wb):
    ws = wb["Summary"]
    assert ws["A1"].value == "Test Report"
    assert ws["A5"].value == "=SUM(Data!$H$2:$H$6)"
    assert ws["C5"].value == "=COUNTA(Data!$A$2:$A$6)"


def test_region_table_ordered_by_revenue(wb):
    ws = wb["Summary"]
    assert [ws.cell(row=r, column=1).value for r in range(9, 12)] == ["North", "South", "East"]
    assert ws["D9"].value == "=SUMIFS(Data!$H$2:$H$6,Data!$C$2:$C$6,$A9)"
    assert ws["A12"].value == "Total"
    assert ws["E9"].value == "=IFERROR(D9/$D$12,0)"




def test_pivot_formulas_and_totals(wb):
    ws = wb["Pivot"]
    assert [c.value for c in ws[3]][:4] == ["Region", "Gadget", "Widget", "Total"]
    assert ws["B4"].value == "=SUMIFS(Data!$H$2:$H$6,Data!$C$2:$C$6,$A4,Data!$E$2:$E$6,B$3)"
    assert ws["D4"].value == "=SUM(B4:C4)"
    assert ws["A7"].value == "Total"
    assert ws["D7"].value == "=SUM(D4:D6)"


def test_charts_and_formatting(sales):
    wb = build_workbook(sales)
    assert len(wb["Summary"]._charts) == 2
    assert len(wb["Summary"].conditional_formatting) == 2
    assert len(wb["Pivot"].conditional_formatting) == 1
    assert wb.calculation.fullCalcOnLoad


def test_empty_sales_rejected():
    with pytest.raises(ValueError):
        build_workbook([])
