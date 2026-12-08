PYTHON ?= python3

.PHONY: test run compare install clean

test:
	$(PYTHON) -m pytest -q

run:
	PYTHONPATH=src $(PYTHON) -m springsim gui

compare:
	PYTHONPATH=src $(PYTHON) -m springsim compare

install:
	$(PYTHON) -m pip install -e '.[test]'

clean:
	rm -rf .pytest_cache build *.egg-info src/*.egg-info
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
