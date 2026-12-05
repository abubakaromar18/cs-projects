PYTHON ?= python3

.PHONY: test run demo install clean

test:
	$(PYTHON) -m pytest -q

run:
	PYTHONPATH=src $(PYTHON) -m nqueens animate 6

demo:
	PYTHONPATH=src $(PYTHON) -m nqueens stats 8

install:
	$(PYTHON) -m pip install -e '.[test]'

clean:
	rm -rf .pytest_cache build *.egg-info src/*.egg-info
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
