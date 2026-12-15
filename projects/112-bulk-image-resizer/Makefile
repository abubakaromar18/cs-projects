PYTHON ?= python3

.PHONY: install test demo clean

install:
	$(PYTHON) -m pip install -e ".[test]"

test:
	$(PYTHON) -m pytest -q

# Generates synthetic photos, then runs three presets over them.
demo:
	$(PYTHON) samples/generate.py samples/photos
	PYTHONPATH=src $(PYTHON) -m imgbatch samples/photos -r -o samples/out \
		--config samples/presets.toml -p thumbnail -p web -p polaroid \
		--name "{preset}/{stem}.{ext}" --existing overwrite

clean:
	rm -rf samples/photos samples/out .pytest_cache build dist src/*.egg-info
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
