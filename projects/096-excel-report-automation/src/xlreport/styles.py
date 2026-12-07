"""Shared visual styles so every sheet in the report looks consistent."""

from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

BRAND = "1F4E78"       # dark blue header fill
BAND = "EAF1F8"        # light blue zebra stripe
TOTAL_FILL = "D9E1F2"

CURRENCY = '"$"#,##0.00'
INTEGER = "#,##0"
PERCENT = "0.0%"
DATE = "yyyy-mm-dd"

TITLE_FONT = Font(size=16, bold=True, color=BRAND)
SUBTITLE_FONT = Font(size=10, italic=True, color="595959")
HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_FILL = PatternFill("solid", start_color=BRAND)
BAND_FILL = PatternFill("solid", start_color=BAND)
TOTAL_FONT = Font(bold=True)
TOTAL_FILLING = PatternFill("solid", start_color=TOTAL_FILL)
KPI_LABEL_FONT = Font(size=10, color="595959")
KPI_VALUE_FONT = Font(size=14, bold=True)

_thin = Side(style="thin", color="BFBFBF")
CELL_BORDER = Border(left=_thin, right=_thin, top=_thin, bottom=_thin)
TOTAL_BORDER = Border(top=Side(style="double", color="000000"))
CENTER = Alignment(horizontal="center", vertical="center")
