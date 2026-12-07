"""End-to-end check: let a real spreadsheet engine evaluate our formulas.

openpyxl writes formulas but never computes them. Here LibreOffice (headless)
recalculates the workbook and we compare its results with the pure-Python
aggregates from data.py. Skipped automatically when LibreOffice is absent.
"""

import shutil
import subprocess

import pytest
from openpyxl import load_workbook

from xlreport.data import group_by
from xlreport.report import generate_report

SOFFICE = shutil.which("soffice") or shutil.which("libreoffice")
pytestmark = pytest.mark.skipif(SOFFICE is None, reason="LibreOffice not installed")


def test_formulas_match_python(sales, tmp_path):
    src = generate_report(sales, tmp_path / "src" / "report.xlsx")
    outdir = tmp_path / "calc"
    subprocess.run(
        [SOFFICE, "--headless", f"-env:UserInstallation=file://{tmp_path}/lo-profile",
         "--convert-to", "xlsx", "--outdir", str(outdir), str(src)],
        check=True, capture_output=True, timeout=120,
    )
    ws = load_workbook(outdir / "report.xlsx", data_only=True)["Summary"]

    total = float(sum(s.revenue for s in sales))
    assert ws["A5"].value == pytest.approx(total)            # total revenue
    assert ws["C5"].value == len(sales)                      # orders
    assert ws["G5"].value == pytest.approx(total / len(sales))  # avg order value

    for row, g in enumerate(group_by(sales, lambda s: s.region), start=9):
        assert ws.cell(row=row, column=1).value == g.key
        assert ws.cell(row=row, column=2).value == g.orders
        assert ws.cell(row=row, column=4).value == pytest.approx(float(g.revenue))
    assert ws["E12"].value == pytest.approx(1.0)             # shares sum to 100%
