export PYTHONPATH := app:.

.PHONY: install test app sync

install:
	uv sync

test:
	uv run pytest -q

app:
	uv run streamlit run app/kmu_rag/ui/streamlit_app.py

sync:
	uv run python -m kmu_rag.ingestion.sync
