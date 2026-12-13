# State: Endbericht final system

Plan: `docs/superpowers/plans/2026-12-13-endbericht/00-index.md` (index + contracts; milestone files `01-…` to `09-…` in the same directory)
Milestone: M2 docker and data — COMPLETE and checkpointed (tasks 1-15 of 15 + review-fix round). Next: M3 `03-ingestion-and-sync.md`.

## Completed task IDs
- M1 Tasks 1-18 (all) + M1 review-fix round (see git history up to `29c229b`).
- M2 Tasks 1-15 (all) + M2 review-fix round (`92f8f22`, `2f43f8b`, `2ee206e`).

## What's done
- Branch `feat/endbericht-final-system` in `/home/clemi/mci/mci-rag-fork`. `uv run pytest -q` = 95 passed, 1 deselected (run with `LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false`, see below).
- M2 delivers: generated `Homeoffice_Richtlinie.pdf` (v1/v2) and the `product_sales` table (99 rows); 39 German mails in 15 threads and 80 chat posts in 20 threads (`seed/fixtures/`), `FACTS.md` fact catalogue, change scenarios; IMAP / Mattermost / CSV / SQLite connectors; full manager-only rules in `sources.yaml`; seed + scenario CLIs; Docker Compose stack (ollama, ollama-init, greenmail, roundcube, mattermost, searxng, phoenix, app, seed).
- Verified live (Task 15): `make seed` → 39 mails + 80 posts, idempotent on re-run; Roundcube/Phoenix 200, SearXNG 26 results, Mattermost `admin`; `fixed-base` sync `+41 ~0 -0` (346 chunks) with type mix `chat 20, mail 15, pdf 9, sql 3, csv 2`; scenarios apply/revert both `+0 ~3 -0`; stopping GreenMail → `IMAP not reachable … keeping indexed mails`, `+0 ~0 -0`; after the review fixes a recreate + reseed + resync gave `+0 ~0 -0` against live servers (strict IMAP error handling works on a real server).
- M2 milestone review: no Critical findings; 12 of 16 findings fixed (private Mattermost channels forced to manager, CSV upload-vs-structured clash, missing structured dir → `last_ok=False`, IMAP timeout + status checks, Vienna timezone for chat text, seed robustness, 0600 token, hermetic tests, loopback-only ports, API keys blanked). The rest are recorded in `00-index.md` under "M2 review carry-overs" (M3, M5, M9).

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
- M3 (`03-ingestion-and-sync.md`): structure chunking, spaCy NER, manifest-diff sync, background sync, uploads. Read the M2/M1 carry-overs in `00-index.md` first (esp. `save_upload` must reject names in `documents/` and colliding with `structured/*.csv`; UI process is the syncer; `SyncService.run_now()` reload-from-disk).
- Execution method unchanged: one fresh Sonnet implementer per task (read only that task's line range + index), controller verifies commit + tests, milestone-level review (code-reviewer agent), fixes as a separate task, then this checkpoint. Commit trailer: `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.

## Decisions / deviations since the plan was written
- M1: `tests/conftest.py` imports kmu_rag modules via `_optional()`; `fetch_all` returns a 3-tuple; locks; `answer()` error boundary (see `00-index.md` "M1 API additions").
- M2: CSV and SQLite connectors set `last_ok=False` for an unreadable/missing source (SQLite: any unreadable db; healthy dbs' items are still returned — sync only suppresses removals). CSV connector implements `failed_ids`. IMAP raises on non-OK status so the whole `mail:` prefix is kept. Mattermost `type == "P"` channels are always manager-only.
- Unrelated pre-existing dirty files in the fork (`app/agent/chat_history.json`, untracked PDFs in `app/agent/data/`) are deliberately NOT committed; leave them alone.
- Do not touch `rag-lab-*` / `recall-*` containers or `app/agent/agent_ui.py` (legacy until M6).
