.PHONY: install test demo clean

install:
	pip install -e ".[dev]"

test:
	python -m pytest

# Listens on a high localhost port and sends a packet to it: no LAN traffic.
demo:
	PYTHONPATH=src python -m wol packet aa:bb:cc:dd:ee:ff
	PYTHONPATH=src python -m wol listen --port 40009 --count 1 --timeout 5 & \
	sleep 0.5; PYTHONPATH=src python -m wol send aa-bb-cc-dd-ee-ff -a 127.0.0.1 -p 40009 -c 1; wait

clean:
	rm -rf build dist *.egg-info src/*.egg-info .pytest_cache
	find . -name __pycache__ -type d -exec rm -rf {} +
