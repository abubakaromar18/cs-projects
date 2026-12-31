PY ?= python3
RUN = PYTHONPATH=src $(PY) -m movierec

.PHONY: install test evaluate recommend similar sample clean

install:
	$(PY) -m pip install -e ".[dev]"

test:
	$(PY) -m pytest

evaluate:
	$(RUN) --model all evaluate

recommend:
	$(RUN) recommend --user 7

similar:
	$(RUN) similar --movie "Neon Tide"

sample:
	$(PY) scripts/make_sample.py

clean:
	rm -rf .pytest_cache build dist src/*.egg-info
	find . -name __pycache__ -type d -exec rm -rf {} +
