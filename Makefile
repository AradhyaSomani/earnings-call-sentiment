.PHONY: install test lint data score events backtest holdout db api app all
install:
	pip install -r requirements.txt -e .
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
	python -m ecs.ingest.release_times
	python -m ecs.parse.batch
	python -m ecs.ingest.company_sites  # needs the first parse to know which filings are letters
	python -m ecs.ingest.investor_pages
	python -m ecs.parse.batch
	python -m ecs.ingest.companies
	python -m ecs.ingest.fundamentals
	python -m ecs.ingest.call_times
score:
	python -m ecs.score.run lm_dictionary
	python -m ecs.score.run finbert
	python -m ecs.score.run llm
	python -m ecs.score.evasive
	python -m ecs.score.features
	python -m ecs.score.validate
events:
	python -m ecs.events.panel
	python -m ecs.events.results
	python -m ecs.events.out_of_sample
	python -m ecs.events.report
backtest:
	python -m ecs.backtest.run
	python -m ecs.backtest.optimiser
	python -m ecs.backtest.report
holdout:  # refused without the holdout-frozen tag
	python -m ecs.events.panel --holdout
	python -m ecs.events.results --holdout
	python -m ecs.events.out_of_sample --holdout
	python -m ecs.backtest.run --holdout
	python -m ecs.backtest.optimiser --holdout
	python -m ecs.backtest.holdout_report
db:  # needs a database: createdb ecs
	python -m ecs.db.load $${ECS_DATABASE_URL:-postgresql:///ecs}
api: db
	uvicorn ecs.api.main:app
app:
	streamlit run src/ecs/app/main.py --server.address localhost
all: data score events backtest holdout
