from openpyxl import load_workbook

from xlreport.cli import main


def test_cli_writes_report(tmp_path, csv_text, capsys):
    src = tmp_path / "in.csv"
    src.write_text(csv_text)
    out = tmp_path / "out" / "report.xlsx"
    assert main([str(src), "-o", str(out), "-t", "My Report"]) == 0
    assert out.exists()
    assert load_workbook(out)["Summary"]["A1"].value == "My Report"
    assert "5 orders, revenue $65.30" in capsys.readouterr().out


def test_cli_region_filter(tmp_path, csv_text):
    src = tmp_path / "in.csv"
    src.write_text(csv_text)
    out = tmp_path / "r.xlsx"
    assert main([str(src), "-o", str(out), "--region", "north"]) == 0
    assert load_workbook(out)["Data"].max_row == 3


def test_cli_errors(tmp_path, capsys):
    assert main([str(tmp_path / "nope.csv"), "-o", str(tmp_path / "x.xlsx")]) == 1
    bad = tmp_path / "bad.csv"
    bad.write_text("date,region\n")
    assert main([str(bad), "-o", str(tmp_path / "x.xlsx")]) == 1
    assert main([str(bad), "-o", str(tmp_path / "x.csv")]) == 2
    assert "missing column" in capsys.readouterr().err
