PYTHON ?= python3

.PHONY: install test demo clean

install:
	$(PYTHON) -m pip install -e '.[dev]'

test:
	$(PYTHON) -m pytest

demo:
	PYTHONPATH=src $(PYTHON) -m sqlast --format tree \
	  "SELECT u.name, COUNT(*) AS n FROM users u LEFT JOIN orders o ON o.user_id = u.id WHERE u.active AND o.total > 10 GROUP BY u.name ORDER BY n DESC LIMIT 5"
	PYTHONPATH=src $(PYTHON) -m sqlast --format pretty --analyze \
	  "select a, b from t1 join t2 using (id) where a in (select x from t3) and b between 1 and 9"

clean:
	rm -rf build dist *.egg-info .pytest_cache
	find . -name __pycache__ -type d -exec rm -rf {} +
