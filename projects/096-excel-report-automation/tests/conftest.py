import io
import textwrap

import pytest

from xlreport.data import read_sales

CSV = textwrap.dedent("""\
    date,region,rep,product,units,unit_price
    2026-07-03,North,Alice,Widget,10,2.50
    2026-07-15,South,Chen,Gadget,2,10.00
    2026-08-01,North,Bilal,Gadget,1,10.00
    2026-08-20,East,Emeka,Widget,4,2.50
    2026-09-09,South,Dana,Widget,3,0.10
""")


@pytest.fixture
def csv_text():
    return CSV


@pytest.fixture
def sales():
    return read_sales(io.StringIO(CSV))
