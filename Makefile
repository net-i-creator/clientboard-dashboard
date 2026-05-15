.PHONY: install test run

install:
	python3 -m venv .venv
	.venv/bin/python -m pip install -r requirements.txt

test:
	.venv/bin/python -m compileall app tests
	.venv/bin/python -m pytest -q

run:
	.venv/bin/uvicorn app.main:app --reload
