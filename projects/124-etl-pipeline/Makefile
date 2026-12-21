PY ?= python3
MF := $(PY) -m minflow --dags-folder examples

.PHONY: install test demo graph clean

install:
	$(PY) -m pip install -e '.[dev]'

test:
	$(PY) -m pytest -q

graph:
	$(MF) graph sales_daily

demo:           ## backfill the example pipeline over its 3 sample days
	$(MF) backfill sales_daily --start 2024-01-01 --end 2024-01-03
	$(MF) status sales_daily 2024-01-02
	@echo; sqlite3 -header -column .minflow/warehouse.db 'SELECT * FROM daily_revenue ORDER BY day, region' 2>/dev/null || true

clean:
	rm -rf .minflow .pytest_cache __pycache__ */__pycache__ */*/__pycache__ *.egg-info
