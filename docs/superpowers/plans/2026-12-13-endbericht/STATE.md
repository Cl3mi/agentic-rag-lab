# State: Endbericht final system

Plan: `docs/superpowers/plans/2026-12-13-endbericht/00-index.md` (index + contracts; milestone files `01-…` to `09-…` in the same directory)
Milestone: M4 retrieval — COMPLETE and checkpointed (tasks 1-7 + review-fix round). M3 complete too (spaCy wheels installed in M4). Next: M5 `05-agents.md`.

## Completed task IDs
- M4 Tasks 1-7 (all) + M4 review-fix round (commits 2a61839 … 607d97f).
- M3 Tasks 1-8 (all, Task 4 partial: spaCy from PyPI only) + M3 review-fix rounds A and B (commits 1fc95b4 … e1e3300).
- M1 Tasks 1-18 (all) + M1 review-fix round (see git history up to `29c229b`).
- M2 Tasks 1-15 (all) + M2 review-fix round (`92f8f22`, `2f43f8b`, `2ee206e`).

## What's done
- Branch `feat/endbericht-final-system` in `/home/clemi/mci/mci-rag-fork`. `uv run pytest -q` = 95 passed, 1 deselected (run with `LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false`, see below).
- M2 delivers: generated `Homeoffice_Richtlinie.pdf` (v1/v2) and the `product_sales` table (99 rows); 39 German mails in 15 threads and 80 chat posts in 20 threads (`seed/fixtures/`), `FACTS.md` fact catalogue, change scenarios; IMAP / Mattermost / CSV / SQLite connectors; full manager-only rules in `sources.yaml`; seed + scenario CLIs; Docker Compose stack (ollama, ollama-init, greenmail, roundcube, mattermost, searxng, phoenix, app, seed).
- Verified live (Task 15): `make seed` → 39 mails + 80 posts, idempotent on re-run; Roundcube/Phoenix 200, SearXNG 26 results, Mattermost `admin`; `fixed-base` sync `+41 ~0 -0` (346 chunks) with type mix `chat 20, mail 15, pdf 9, sql 3, csv 2`; scenarios apply/revert both `+0 ~3 -0`; stopping GreenMail → `IMAP not reachable … keeping indexed mails`, `+0 ~0 -0`; after the review fixes a recreate + reseed + resync gave `+0 ~0 -0` against live servers (strict IMAP error handling works on a real server).
- M2 milestone review: no Critical findings; 12 of 16 findings fixed (private Mattermost channels forced to manager, CSV upload-vs-structured clash, missing structured dir → `last_ok=False`, IMAP timeout + status checks, Vienna timezone for chat text, seed robustness, 0600 token, hermetic tests, loopback-only ports, API keys blanked). The rest are recorded in `00-index.md` under "M2 review carry-overs" (M3, M5, M9).

## M3 summary (ingestion and sync)
- `uv run pytest -q` = 186 passed, 1 skipped (real-model NER integration), 1 deselected.
- Delivered: structure chunking (document/mail/chat/table, heading paths incl. numbered-heading depth, token cap, conservative `approx_tokens` with 1.6 words factor and a table chars/token bound; max real e5 tokens per type 333 pdf / 438 csv / 351 sql, none >512), regex+spaCy NER (`ner.py`, regex hardened, no quadratic runs), NER in `sync._prepare`, `SyncService` (lock, background loop, `start_background(interval, run_immediately=)`, `stop`, store reload from disk via `IndexStore.is_stale()`), uploads (`uploads.py`), background sync + sync button + error display in `streamlit_app.py`, `.streamlit/config.toml` (maxUploadSize 50), manifest `PIPELINE_VERSION` (`sync.pipeline_version()` = `m3-1+regex|spacy…`; mismatch = changed), cross-process `fcntl.flock` (`var/index/.<key>.sync.lock`) and atomic index save/manifest write.
- Verified live: `rm -rf var/index && make sync` → `fixed-base +49 (450 chunks)`, `structure-base +49 (323 chunks)`, rerun `+0 ~0 -0`; structure type mix chat 20 / mail 15 / pdf 96 / csv 177 / sql 15 chunks; HR heading paths `1. Holiday & Leave Policy > 1.1 …`; mail entities include MONEY + PRODUCT; R1 answer to the Betriebsausflug question = 15.05.2026 with `mail:INBOX/m01-betriebsausflug`; upload + sync round trip `+1` then `-1`.
- RBAC API change (M4+ must know): `AccessPolicy.roles_for(source_id, uploaded=False)`; upload overrides apply only with `uploaded=True` and only NARROW the sources.yaml rule (override ∩ rule); corrupt `var/uploads.json` → uploads manager-only (fail closed). `save_upload` stages in `uploads/.incoming-*`, writes override before moving the file, returns effective roles, `metadata["replaced"]`.
- **Open: spaCy models.** `de_core_news_md` / `en_core_web_md` 3.8.0 wheels (github.com release URLs, see TODO in `pyproject.toml`) could not be installed: github.com and huggingface.co are unreachable from this machine. NER is regex-only (logged warning). When reachable: `uv add` the two wheels, `uv run pytest -m integration tests/ingestion/test_ner_integration.py -q` (expect 1 passed); installing them triggers one full re-index (pipeline version changes). Tell the user in the Endbericht if NER stays regex-only.
- **Carry-overs from the M3 review (not fixed):**
  - I8 (M6): `IndexStore.add`/`dense_search` embed inside the store RLock, so queries stall while a background sync embeds a large source; compute embeddings before taking the lock and swap under it. Also a source is briefly missing between `delete_source` and `add`.
  - Staleness is only checked at sync time; readers (`get_store`) don't see a `make sync` from another process until the app's next pass (≤ 300 s). RUNBOOK (M9): "UI process is the syncer".
  - `detect_language` tie defaults to `de` and runs per chunk; `_nlp` caches a failed model load for the process lifetime (restart after installing models); `enrich` also scans the prepended title/heading prefix.
  - Chat: a message line starting with `[` is read as a new post (labels only); markdown `# ` lines in code fences or short bold-only body lines can split sections; title/heading prefix is not counted against `MAX_TOKENS`.
  - utf-8-sig / `;`-CSV sniffing for German Excel uploads (deferred); sync re-parses every PDF each pass (Tesseract OCR messages, several seconds per pass) because the hash is computed over extracted text.
  - Mail/chat token sizes only covered by synthetic tests (no local real-token measurement).
- **Ops lesson:** `/home` filled up (Docker root `/home/docker` is on it) and killed Mattermost's embedded Postgres (API 500s, team 404). Fix: `docker compose restart mattermost` (data intact), then `make seed` + `make sync`. Disk was freed by the user afterwards (≈115 GB free). Watch `df -h /home` before big pulls/builds.

## M4 summary (retrieval)
- `uv run pytest -q` = 262 passed, 2 deselected (integration, run with `-m integration`).
- Delivered: presets R0–R4, S0–S2 (`config.py`, `get_preset` → ValueError, `legacy_grader` True only for S0 — NOT yet consumed, M5 must), RRF (`fusion.py`), BM25 (`bm25.py`, cache keyed on `(store, generation)`, number-aware tokens, casefold), CrossEncoder reranker (`rerank.py`, BAAI/bge-reranker-base on CPU, now cached in `~/.cache/huggingface`), final `retrieve()` (`retrieve.py`: deny-by-default RBAC, source_types, candidate doubling until k allowed hits, query embedded once, live-doc resolution of BM25 hits, deep-copied metadata), debug CLI `uv run python -m kmu_rag.retrieval "<q>" --preset R3 --role user`.
- M3 open item closed: github.com/huggingface.co became reachable again; `de_core_news_md`/`en_core_web_md` 3.8.0 are in pyproject/uv.lock (a3f4aa7), real-model NER integration test passes, indexes were re-indexed once (`~49`, then `+0 ~0 -0`). Live index now has spaCy entities. If github/HF go unreachable again, the Docker build (`uv sync --frozen`) needs those wheels.
- Verified live: R0–R3 all return HRPolicies PDF first for the sick-days question; R3 real reranker top score 0.98; `user` gets 0 `Report_25` chunks, `manager` gets them; manager-only chat/mail only for manager.
- Review (1 Critical fixed): BM25 cache ignored metadata → narrowed ACL on unchanged text still leaked via hybrid; fixed with `IndexStore.generation` + live-doc re-check. Also fixed: R4 without model fails clearly, reranker 60 s failure backoff (no silent degrade to fused order), `PipelineConfig.fallback_from`, tokenization of numbers, string `access_roles` denied, deepcopy metadata.
- **API notes for M5+:**
  - `IndexStore.generation` (process-wide counter; any derived cache must key on `(store, generation)`); store duck-typing for `retrieve()`: `ntotal()`, `embed_query()`, `dense_search_by_vector()`, `get_doc()` (FakeStore in `tests/retrieval/conftest.py` has them).
  - `FinetunedModelMissing(RuntimeError)` (config.py) is raised by `retrieve()`, `answer()` and `get_embedder` for R4 (or finetuned config) when `models/e5-electric-ft` is missing; M5/M6/M8 callers must catch and report it (not an LLM outage). `make finetune` does not exist yet (M7 Task 6).
  - `PipelineConfig.fallback_from == "finetuned"` for S1/S2 running on base (before M7): the eval harness must record it so those runs aren't mistaken for real S1/S2.
  - Reranker load errors raise RuntimeError (same error re-raised for 60 s).
  - BM25 tokenization changed → any earlier R2–R4 numbers must be re-run.
- **Carry-overs (not fixed):** BM25 IDF/avgdl are computed over all chunks including manager-only (weak rank side channel; per-role indexes would fix it; documented in `get_bm25` docstring). M5 must still honour `legacy_grader` (R0–R4 stop after generate) and M1's empty-retrieval / ungraded-docs carry-overs.

## Environment facts (differ from the plan text)
- **Ports:** `ollama-dev` (standalone, GPU, llama3.2:3b) stays on :11434 and must keep running. The compose Ollama is on **:11435** (`OLLAMA_PORT`), Roundcube on **:8082** (8081 is taken by `rag-lab-adminer`). All compose ports are bound to `127.0.0.1`. Plan text in `00-index.md` / `09-deliverables.md` still says 11434/8081 (M9 must use 11435/8082).
- **Two Ollamas on one 6 GB GPU:** `ollama-dev` has the M1 model; the compose Ollama has its own `llama3.2:3b` copy. Run generation against one at a time. App default `OLLAMA_URL` is still `http://localhost:11434` (host) — the compose app uses `http://ollama:11434` internally.
- **ghcr.io is unreachable** from this machine (TLS timeout); the Dockerfile installs `uv==0.13.11` from PyPI instead of `COPY --from=ghcr.io/...`.
- **LangSmith:** the developer `.env` has `LANGSMITH_TRACING=true` and API keys. Compose forces tracing off and blanks the keys in `app`/`seed`; **always prefix local test runs and CLIs with `LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false`** or tests try to reach api.smith.langchain.com.
- **`make seed`** now rebuilds the seed image and runs as the host user; `var/mattermost_token` is 0600 owned by the host user. GreenMail loses mail when its container is recreated → `make seed` + sync after any stack restart. Mattermost survives a recreate (anonymous volumes) but not `down`+`up`.
- `.env` in the repo is the developer's own (API keys): it was NOT replaced by `example.env`; example values are all defaults.
- Disk: Docker root is `/home/docker` (≈23 GB free at the time, 93 % used) — watch it before pulling more images/models.
- Image tags (all verified to exist): ollama 0.40.17, greenmail/standalone 2.1.2, roundcubemail 1.6.9-apache, mattermost-preview 10.5.2, phoenix version-8.0.0, searxng pinned by digest (tag 2026.12.12-24d2ed53d).

## What's next
- M5 (`05-agents.md`): agents (retrieval/SQL/web/etc.), consume `legacy_grader`, empty-retrieval refusal, SQL tool table allow-list (M2 carry-over: `db_path` RBAC bypass; resolve metadata paths by basename vs `settings.data_dir`), catch `FinetunedModelMissing`. Read M1/M2 carry-overs in `00-index.md` and the M4 summary above first.
- Execution method unchanged: one fresh Sonnet implementer per task (read only that task's line range + index), controller verifies commit + tests, milestone-level review (code-reviewer agent), fixes as a separate task, then this checkpoint. Commit trailer: `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.

## Decisions / deviations since the plan was written
- M1: `tests/conftest.py` imports kmu_rag modules via `_optional()`; `fetch_all` returns a 3-tuple; locks; `answer()` error boundary (see `00-index.md` "M1 API additions").
- M2: CSV and SQLite connectors set `last_ok=False` for an unreadable/missing source (SQLite: any unreadable db; healthy dbs' items are still returned — sync only suppresses removals). CSV connector implements `failed_ids`. IMAP raises on non-OK status so the whole `mail:` prefix is kept. Mattermost `type == "P"` channels are always manager-only.
- Unrelated pre-existing dirty files in the fork (`app/agent/chat_history.json`, untracked PDFs in `app/agent/data/`) are deliberately NOT committed; leave them alone.
- Do not touch `rag-lab-*` / `recall-*` containers or `app/agent/agent_ui.py` (legacy until M6).
