PYTHON ?= python3

.PHONY: test repl examples install clean

test:
	$(PYTHON) -m pytest -q

repl:
	$(PYTHON) -m schemy

examples:
	@for f in examples/*.scm; do echo "== $$f"; $(PYTHON) -m schemy $$f; done

install:
	$(PYTHON) -m pip install -e '.[dev]'

clean:
	rm -rf .pytest_cache build *.egg-info
	find . -name __pycache__ -type d -exec rm -rf {} +
