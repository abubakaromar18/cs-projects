PYTHON ?= python3
HIST ?= samples/dev.zsh_history
# The sample timestamps were generated in UTC; pin TZ so output is reproducible.
RUN = TZ=UTC PYTHONPATH=src $(PYTHON) -m histan

.PHONY: test demo times aliases json mine samples install clean

test:
	$(PYTHON) -m pytest -q

demo:
	$(RUN) report $(HIST)

times:
	$(RUN) times $(HIST)

aliases:
	$(RUN) aliases $(HIST)

json:
	$(RUN) report $(HIST) --json -n 5

# Analyze your own history ($HISTFILE, ~/.zsh_history, ~/.bash_history, fish).
mine:
	PYTHONPATH=src $(PYTHON) -m histan report

samples:
	TZ=UTC $(PYTHON) samples/generate.py > samples/dev.zsh_history

install:
	$(PYTHON) -m pip install -e '.[test]'

clean:
	rm -rf .pytest_cache build *.egg-info src/*.egg-info
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
