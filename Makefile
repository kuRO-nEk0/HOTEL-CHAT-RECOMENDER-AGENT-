.PHONY: install seed demo test lint clean

install:
	pip install -e ".[dev]"

seed:
	python -m hotel_recsys.data.generator

demo:
	python -m hotel_recsys.cli --offline

demo-live:
	python -m hotel_recsys.cli

test:
	pytest

lint:
	ruff check src tests

clean:
	rm -rf .pytest_cache .ruff_cache data/embeddings.npy
	find . -type d -name __pycache__ -exec rm -rf {} +
