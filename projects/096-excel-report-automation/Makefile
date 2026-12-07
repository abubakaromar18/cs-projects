PYTHON ?= python3

.PHONY: test demo install clean

test:
	$(PYTHON) -m pytest -q

demo:
	PYTHONPATH=src $(PYTHON) -m xlreport sample/sales.csv -o sales_report.xlsx --title "Q3 Sales Report"

install:
	$(PYTHON) -m pip install -e '.[test]'

clean:
	rm -rf .pytest_cache build *.egg-info src/*.egg-info *.xlsx
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
