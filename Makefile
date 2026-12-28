.PHONY: install test validate demo play

install:
	pip install -e ".[dev]"

test:
	ruff check . && pytest

validate:
	crashdock validate --seeds 100

demo:
	crashdock demo

play:
	crashdock play
