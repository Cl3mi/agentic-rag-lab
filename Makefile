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
	# --build: the seed image bakes in seed/ and app/, so a stale image would run old code.
	# --user: files written into the bind-mounted data/ and var/ (incl. the 0600 Mattermost token) must belong to the host user.
	docker compose run --rm --build --user $$(id -u):$$(id -g) seed

seed-local:
	uv run python -m seed.seed

ACTION ?= apply
NAME ?= all
scenario:
	uv run python -m seed.scenarios $(ACTION) $(NAME)

.PHONY: finetune
finetune:
	uv run python -m kmu_rag.finetune.generate_pairs
	docker compose exec ollama ollama stop llama3.2:3b || true
	uv run python -m kmu_rag.finetune.train
	uv run python -m kmu_rag.finetune.evaluate
	uv run python -m kmu_rag.ingestion.sync --index structure-finetuned

ifndef EVAL_OUT
EVAL_OUT := results/$(shell date +%Y%m%d-%H%M)
endif

.PHONY: eval eval-report eval-smoke
eval:
	uv run python -m kmu_rag.eval.validate_testset
	docker compose exec ollama ollama pull qwen2.5:7b
	uv run python -m kmu_rag.eval.run --presets R0,R1,R2,R3,R4 --out $(EVAL_OUT)
	uv run python -m kmu_rag.eval.run --presets S0,S1,S2 --out $(EVAL_OUT)

eval-smoke:
	uv run python -m kmu_rag.eval.run --presets R0,S2 --limit 1 --out results/smoke

eval-report:
	uv run python -m kmu_rag.eval.report $(EVAL_OUT)

.PHONY: screenshots
screenshots:
	PYTHONPATH=app:. uv run python -m scripts.screenshots.capture

REPORT_RESULTS ?= results/final

.PHONY: report
report:
	uv run python scripts/fill_report.py --results $(REPORT_RESULTS) --strict
