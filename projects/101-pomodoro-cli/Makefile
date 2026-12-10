PYTHON ?= python3

.PHONY: test run demo stats install clean

test:
	$(PYTHON) -m pytest -q

run:
	PYTHONPATH=src $(PYTHON) -m pomodoro start

# A full cycle compressed into seconds, logged to a throwaway file.
demo:
	PYTHONPATH=src $(PYTHON) -m pomodoro --log /tmp/pomodoro-demo.jsonl start \
		--work 0.05 --short 0.02 --long 0.03 --cycles 2 --no-notify

stats:
	PYTHONPATH=src $(PYTHON) -m pomodoro stats

install:
	$(PYTHON) -m pip install -e '.[test]'

clean:
	rm -rf .pytest_cache build *.egg-info src/*.egg-info
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
