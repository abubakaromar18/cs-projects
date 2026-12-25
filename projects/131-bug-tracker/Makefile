PYTHON ?= python3

.PHONY: install migrate seed run test check

install:
	$(PYTHON) -m pip install -r requirements.txt

migrate:
	$(PYTHON) manage.py migrate

seed: migrate
	$(PYTHON) manage.py seed_demo

run: seed
	$(PYTHON) manage.py runserver

test:
	$(PYTHON) manage.py test -v 2

check:
	$(PYTHON) manage.py check
	$(PYTHON) manage.py makemigrations --check --dry-run
