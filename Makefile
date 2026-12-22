.PHONY: install test lint data score events backtest app all
install:
	pip install -e ".[dev]"
test:
	pytest -q
lint:
	ruff check . && black --check .
data:
	python -m ecs.ingest.universe
	python -m ecs.ingest.prices
# These stages are built in later phases and fail loudly until then.
score events backtest app:
	@echo "'$@' is not built yet" && exit 1
all: data score events backtest
