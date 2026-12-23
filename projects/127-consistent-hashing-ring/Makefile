.PHONY: test demo install clean

install:
	pip install -e ".[dev]"

test:
	python -m pytest -q

demo:
	python -m hashring vnodes
	python -m hashring remap
	python -m hashring rebalance -v

clean:
	rm -rf .pytest_cache build *.egg-info
	find . -name __pycache__ -type d -exec rm -rf {} +
