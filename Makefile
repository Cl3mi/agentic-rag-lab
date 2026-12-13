export PYTHONPATH := app:.

.PHONY: install test app sync up down logs seed seed-local scenario

install:
	uv sync

test:
	uv run pytest -q

app:
	uv run streamlit run app/kmu_rag/ui/streamlit_app.py

sync:
	uv run python -m kmu_rag.ingestion.sync

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f --tail=100

seed:
	docker compose run --rm seed

seed-local:
	uv run python -m seed.seed

ACTION ?= apply
NAME ?= all
scenario:
	uv run python -m seed.scenarios $(ACTION) $(NAME)
