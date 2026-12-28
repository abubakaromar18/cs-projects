PYTHON ?= python3

.PHONY: install test demo clean

install:
	$(PYTHON) -m pip install -e '.[dev]'

test:
	$(PYTHON) -m pytest

# Generates a synthetic capture (no network access needed) and decodes it.
demo:
	PYTHONPATH=src $(PYTHON) -m pktsniff demo --out demo.pcap
	PYTHONPATH=src $(PYTHON) -m pktsniff read demo.pcap --stats

clean:
	rm -rf build dist *.egg-info .pytest_cache demo.pcap
	find . -name __pycache__ -type d -exec rm -rf {} +
