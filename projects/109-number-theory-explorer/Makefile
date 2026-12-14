PY ?= python3

.PHONY: install lab notebooks test test-fast clean

install:        ## library + JupyterLab + widgets + test tools
	$(PY) -m pip install -e ".[notebook,dev]"

lab:            ## open the notebooks with live sliders
	jupyter lab notebooks/

notebooks:      ## regenerate and execute notebooks/*.ipynb from build_notebooks.py
	$(PY) build_notebooks.py --execute

test:           ## unit tests + execute every notebook
	$(PY) -m pytest -q

test-fast:      ## unit tests only
	$(PY) -m pytest -q -m "not slow"

clean:
	rm -rf .pytest_cache __pycache__ */__pycache__ *.egg-info .ipynb_checkpoints notebooks/.ipynb_checkpoints
