"""Build the formatted Excel workbook from validated sales records.

Design choice: summary numbers are written as *Excel formulas* (SUM, SUMIFS,
COUNTIFS) that point back at the Data sheet, not as pre-computed constants.
That keeps the workbook "live": if someone fixes a row in Data, every KPI,
table and chart updates when Excel recalculates. Python still computes the
same aggregates (data.py) to decide row/column layout and ordering, and the
tests cross-check the two.

Workbook layout
---------------
Summary  KPI tiles, revenue-by-region table + bar chart, monthly trend + line chart
Pivot    region x product revenue cross-tab with row/column totals and a colour scale
Data     the raw rows as an Excel Table (filter buttons, banding, frozen header)
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Sequence

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.formatting.rule import ColorScaleRule, DataBarRule
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.worksheet.worksheet import Worksheet

from . import styles as st
from .data import Sale, group_by, monthly, pivot

DATA_SHEET = "Data"
DATA_HEADERS = ("Date", "Month", "Region", "Rep", "Product", "Units", "Unit Price", "Revenue")
# Column letters on the Data sheet, derived from the header order above.
COL = {name: get_column_letter(i) for i, name in enumerate(DATA_HEADERS, start=1)}


def _data_range(name: str, n_rows: int) -> str:
    """Absolute reference to one Data column, e.g. Data!$C$2:$C$121."""
    c = COL[name]
    return f"{DATA_SHEET}!${c}$2:${c}${n_rows + 1}"


def _header_row(ws: Worksheet, row: int, col: int, labels: Sequence[str]) -> None:
    for offset, label in enumerate(labels):
        cell = ws.cell(row=row, column=col + offset, value=label)
        cell.font = st.HEADER_FONT
        cell.fill = st.HEADER_FILL
        cell.alignment = st.CENTER
        cell.border = st.CELL_BORDER


def autofit_columns(ws: Worksheet, min_width: int = 8, max_width: int = 40) -> None:
    """Approximate Excel's 'AutoFit' by measuring the longest rendered value.

    Formulas are skipped (their text is not what the user sees); numeric
    columns get a little padding for currency symbols and separators.
    """
    widths: dict[str, int] = {}
    for row in ws.iter_rows():
        for cell in row:
            if cell.value is None or (isinstance(cell.value, str) and cell.value.startswith("=")):
                continue
            text = cell.value.isoformat() if isinstance(cell.value, (dt.date, dt.datetime)) else str(cell.value)
            pad = 4 if isinstance(cell.value, (int, float)) else 2
            letter = cell.column_letter
            widths[letter] = max(widths.get(letter, 0), len(text) + pad)
    for letter, width in widths.items():
        ws.column_dimensions[letter].width = max(min_width, min(max_width, width))


# --------------------------------------------------------------------------- Data

def write_data_sheet(ws: Worksheet, sales: Sequence[Sale]) -> None:
    """Raw rows as a styled Excel Table. Revenue is a per-row formula."""
    ws.append(list(DATA_HEADERS))
    for r, s in enumerate(sales, start=2):
        ws.append([s.date, s.month, s.region, s.rep, s.product, s.units, float(s.unit_price),
                   f"={COL['Units']}{r}*{COL['Unit Price']}{r}"])
        ws.cell(row=r, column=1).number_format = st.DATE
        ws.cell(row=r, column=6).number_format = st.INTEGER
        ws.cell(row=r, column=7).number_format = st.CURRENCY
        ws.cell(row=r, column=8).number_format = st.CURRENCY

    last = f"{get_column_letter(len(DATA_HEADERS))}{len(sales) + 1}"
    table = Table(displayName="SalesData", ref=f"A1:{last}")
    table.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
    ws.add_table(table)
    ws.freeze_panes = "A2"  # header stays visible while scrolling
    autofit_columns(ws)
    ws.column_dimensions[COL["Revenue"]].width = 14


# --------------------------------------------------------------------------- Summary

def _kpis(ws: Worksheet, n: int, row: int) -> None:
    """Four KPI tiles across the top of the Summary sheet."""
    rev, units = _data_range("Revenue", n), _data_range("Units", n)
    tiles = [
        ("Total revenue", f"=SUM({rev})", st.CURRENCY),
        ("Orders", f"=COUNTA({_data_range('Date', n)})", st.INTEGER),
        ("Units sold", f"=SUM({units})", st.INTEGER),
        ("Avg order value", f"=IFERROR(SUM({rev})/COUNTA({_data_range('Date', n)}),0)", st.CURRENCY),
    ]
    for i, (label, formula, fmt) in enumerate(tiles):
        col = 1 + i * 2
        ws.cell(row=row, column=col, value=label).font = st.KPI_LABEL_FONT
        value = ws.cell(row=row + 1, column=col, value=formula)
        value.font = st.KPI_VALUE_FONT
        value.number_format = fmt


def _group_table(ws: Worksheet, n: int, row: int, title: str, label: str,
                 field: str, keys: Sequence[str]) -> tuple[int, int]:
    """Write a 'key | orders | units | revenue | share' table using COUNTIFS/SUMIFS.

    Returns (first_data_row, last_data_row) so callers can chart it.
    """
    ws.cell(row=row, column=1, value=title).font = st.Font(bold=True, size=12)
    _header_row(ws, row + 1, 1, [label, "Orders", "Units", "Revenue", "Share"])
    first = row + 2
    total_row = first + len(keys)
    crit = _data_range(field, n)
    for i, key in enumerate(keys):
        r = first + i
        ws.cell(row=r, column=1, value=key)
        ws.cell(row=r, column=2, value=f'=COUNTIFS({crit},$A{r})').number_format = st.INTEGER
        ws.cell(row=r, column=3, value=f'=SUMIFS({_data_range("Units", n)},{crit},$A{r})').number_format = st.INTEGER
        ws.cell(row=r, column=4, value=f'=SUMIFS({_data_range("Revenue", n)},{crit},$A{r})').number_format = st.CURRENCY
        ws.cell(row=r, column=5, value=f"=IFERROR(D{r}/$D${total_row},0)").number_format = st.PERCENT
        if i % 2:
            for c in range(1, 6):
                ws.cell(row=r, column=c).fill = st.BAND_FILL
    last = total_row - 1

    ws.cell(row=total_row, column=1, value="Total")
    for c, fmt in ((2, st.INTEGER), (3, st.INTEGER), (4, st.CURRENCY)):
        letter = get_column_letter(c)
        ws.cell(row=total_row, column=c, value=f"=SUM({letter}{first}:{letter}{last})").number_format = fmt
    ws.cell(row=total_row, column=5, value=f"=SUM(E{first}:E{last})").number_format = st.PERCENT
    for c in range(1, 6):
        cell = ws.cell(row=total_row, column=c)
        cell.font, cell.fill, cell.border = st.TOTAL_FONT, st.TOTAL_FILLING, st.TOTAL_BORDER

    # In-cell bars make the share column scannable at a glance.
    ws.conditional_formatting.add(
        f"E{first}:E{last}",
        DataBarRule(start_type="num", start_value=0, end_type="num", end_value=1, color="5B9BD5"),
    )
    return first, last


def write_summary_sheet(ws: Worksheet, sales: Sequence[Sale], title: str) -> None:
    n = len(sales)
    ws["A1"] = title
    ws["A1"].font = st.TITLE_FONT
    start, end = min(s.date for s in sales), max(s.date for s in sales)
    ws["A2"] = f"Period {start:%Y-%m-%d} to {end:%Y-%m-%d} · {n} orders · generated {dt.date.today():%Y-%m-%d}"
    ws["A2"].font = st.SUBTITLE_FONT

    _kpis(ws, n, row=4)

    regions = [g.key for g in group_by(sales, lambda s: s.region)]
    r_first, r_last = _group_table(ws, n, 7, "Revenue by region", "Region", "Region", regions)

    bar = BarChart()
    bar.type = "bar"
    bar.title = "Revenue by region"
    bar.style = 10
    bar.legend = None
    bar.y_axis.numFmt = '"$"#,##0'
    bar.add_data(Reference(ws, min_col=4, min_row=r_first - 1, max_row=r_last), titles_from_data=True)
    bar.set_categories(Reference(ws, min_col=1, min_row=r_first, max_row=r_last))
    bar.height, bar.width = 7, 14
    ws.add_chart(bar, "H7")

    m_row = r_last + 4
    months = [g.key for g in monthly(sales)]
    m_first, m_last = _group_table(ws, n, m_row, "Monthly trend", "Month", "Month", months)

    line = LineChart()
    line.title = "Revenue by month"
    line.style = 12
    line.legend = None
    line.y_axis.numFmt = '"$"#,##0'
    line.add_data(Reference(ws, min_col=4, min_row=m_first - 1, max_row=m_last), titles_from_data=True)
    line.set_categories(Reference(ws, min_col=1, min_row=m_first, max_row=m_last))
    line.height, line.width = 7, 14
    ws.add_chart(line, f"H{m_row}")

    # KPI tiles sit in A, C, E, G; the tables use A-E.
    for letter, width in zip("ABCDEFG", (18, 10, 14, 14, 14, 4, 18)):
        ws.column_dimensions[letter].width = width
    ws.sheet_view.showGridLines = False


# --------------------------------------------------------------------------- Pivot

def write_pivot_sheet(ws: Worksheet, sales: Sequence[Sale]) -> None:
    """Region x Product revenue matrix built from SUMIFS with two criteria."""
    n = len(sales)
    row_keys, col_keys, _ = pivot(sales, lambda s: s.region, lambda s: s.product)
    ws["A1"] = "Revenue: region × product"
    ws["A1"].font = st.TITLE_FONT
    _header_row(ws, 3, 1, ["Region", *col_keys, "Total"])

    rev, reg, prod = _data_range("Revenue", n), _data_range("Region", n), _data_range("Product", n)
    first = 4
    last_col = len(col_keys) + 1
    for i, region in enumerate(row_keys):
        r = first + i
        ws.cell(row=r, column=1, value=region).font = st.TOTAL_FONT
        for j in range(len(col_keys)):
            c = 2 + j
            letter = get_column_letter(c)
            ws.cell(row=r, column=c, value=f"=SUMIFS({rev},{reg},$A{r},{prod},{letter}$3)").number_format = st.CURRENCY
        end_letter = get_column_letter(last_col)
        total = ws.cell(row=r, column=last_col + 1, value=f"=SUM(B{r}:{end_letter}{r})")
        total.number_format, total.font = st.CURRENCY, st.TOTAL_FONT
    last = first + len(row_keys) - 1

    total_row = last + 1
    ws.cell(row=total_row, column=1, value="Total")
    for c in range(2, last_col + 2):
        letter = get_column_letter(c)
        ws.cell(row=total_row, column=c, value=f"=SUM({letter}{first}:{letter}{last})").number_format = st.CURRENCY
    for c in range(1, last_col + 2):
        cell = ws.cell(row=total_row, column=c)
        cell.font, cell.fill, cell.border = st.TOTAL_FONT, st.TOTAL_FILLING, st.TOTAL_BORDER

    # Heat-map the body (not the totals) from white to blue.
    body = f"B{first}:{get_column_letter(last_col)}{last}"
    ws.conditional_formatting.add(body, ColorScaleRule(start_type="min", start_color="FFFFFF",
                                                       end_type="max", end_color="5B9BD5"))
    ws.column_dimensions["A"].width = 14
    for c in range(2, last_col + 2):
        ws.column_dimensions[get_column_letter(c)].width = 14
    ws.freeze_panes = "B4"


# --------------------------------------------------------------------------- entry point

def build_workbook(sales: Sequence[Sale], title: str = "Sales Report") -> Workbook:
    if not sales:
        raise ValueError("cannot build a report from zero sales")
    wb = Workbook()
    summary = wb.active
    summary.title = "Summary"
    pivot_ws = wb.create_sheet("Pivot")
    data_ws = wb.create_sheet(DATA_SHEET)

    # Data first: the other sheets' formulas reference its row count.
    write_data_sheet(data_ws, sales)
    write_summary_sheet(summary, sales, title)
    write_pivot_sheet(pivot_ws, sales)

    summary.sheet_properties.tabColor = st.BRAND
    wb.properties.title = title
    wb.properties.creator = "xlreport"
    # Ask Excel to recalculate on open; openpyxl writes formulas without cached results.
    wb.calculation.fullCalcOnLoad = True
    return wb


def generate_report(sales: Sequence[Sale], out: str | Path, title: str = "Sales Report") -> Path:
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    build_workbook(sales, title).save(out)
    return out
