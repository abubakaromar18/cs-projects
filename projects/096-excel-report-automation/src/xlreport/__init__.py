"""xlreport - turn raw sales CSV data into a formatted Excel report."""

from .data import DataError, Sale, group_by, load_sales, monthly, pivot, read_sales
from .report import build_workbook, generate_report

__all__ = ["DataError", "Sale", "build_workbook", "generate_report", "group_by",
           "load_sales", "monthly", "pivot", "read_sales"]
__version__ = "1.0.0"
