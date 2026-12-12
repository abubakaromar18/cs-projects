PYTHON ?= python3
CORPUS ?= corpora/lighthouse.txt

.PHONY: test demo stats char install clean

test:
	$(PYTHON) -m pytest -q

demo:
	PYTHONPATH=src $(PYTHON) -m markov generate --corpus $(CORPUS) -n 5 --seed 7 --novel

char:
	PYTHONPATH=src $(PYTHON) -m markov generate --corpus $(CORPUS) -m char -o 6 -n 3 --seed 7 --max 160

stats:
	PYTHONPATH=src $(PYTHON) -m markov stats $(CORPUS)

install:
	$(PYTHON) -m pip install -e '.[test]'

clean:
	rm -rf .pytest_cache build *.egg-info src/*.egg-info
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
