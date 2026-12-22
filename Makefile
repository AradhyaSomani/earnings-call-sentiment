.PHONY: install test lint data score events backtest app all
install:
	pip install -e ".[dev]"
test:
	pytest -q
lint:
	ruff check . && black --check .
data:
	python -m ecs.ingest.universe
	python -m ecs.ingest.corporate_actions
	python -m ecs.ingest.prices
	python -m ecs.ingest.price_adjustments
	python -m ecs.ingest.transcripts
	python -m ecs.parse.batch
	python -m ecs.ingest.company_sites  # needs the first parse to know which filings are letters
	python -m ecs.ingest.investor_pages
	python -m ecs.parse.batch
# These stages are built in later phases and fail loudly until then.
score events backtest app:
	@echo "'$@' is not built yet" && exit 1
all: data score events backtest
