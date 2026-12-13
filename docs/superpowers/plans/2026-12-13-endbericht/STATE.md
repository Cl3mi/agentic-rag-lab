# State: Endbericht final system

Plan: `docs/superpowers/plans/2026-12-13-endbericht/00-index.md` (index + contracts; milestone files `01-…` to `09-…` in the same directory)
Milestone: M1 foundation — COMPLETE and checkpointed (task 18 of 18). Next: M2 `02-docker-and-data.md`.

## Completed task IDs
- M1 Tasks 1-18 (all), plus the M1 review-fix round (8 fixes: C1 FAISS duplicate-id corruption, C2 AccessPolicy fail-open, C3 upload shadowing, I1 locks, I3 failed-sync store drop, I4 unreadable file keeps index entry, I6 answer() error boundary + Ollama timeout, empty env values)

## What's done
- Branch `feat/endbericht-final-system` in `/home/clemi/mci/mci-rag-fork`; last M1 commit is the `fix(settings): empty env values...` one; `uv run pytest -q` = 56 passed, 1 deselected (integration).
- Real-model gate passed: dedicated container `ollama-dev` (ollama/ollama:0.40.17, GPU, published on :11434, llama3.2:3b pulled) is RUNNING and should stay up; `intfloat/multilingual-e5-base` is downloaded; `var/index/fixed-base` is built from the 8 PDFs (104 chunks). S0 answered "20 days of paid annual leave" with source `file:HRPolicies_ElectricInc.pdf`; GPU use confirmed (100% GPU). Latency: ~93 s cold first call, 9.5-16 s warm S0 queries — NOTE for the Endbericht (the Zwischenbericht's "<3 s" does not hold for S0 on this GPU).
- M1 delivers: uv project, data relocation (`data/documents`, `data/structured`, `data/uploads`), test fakes, Settings, types, PipelineConfig + presets, llm helper, AccessPolicy + `sources.yaml`, FileConnector, fixed chunking, E5 embeddings + FAISS IndexStore, Manifest, incremental sync + CLI, dense retrieve with role pre-filter, S0 single-agent graph, `answer()` + CLI, minimal Streamlit chat.

## What's next
- M2 (`02-docker-and-data.md`): compose stack, synthetic mail/chat fixtures + `FACTS.md`, seed, IMAP/Mattermost/CSV/SQLite connectors. NOTE: it creates its own Ollama service in compose with `${OLLAMA_PORT:-11434}`; the running `ollama-dev` container holds :11434 — before `make up`, either stop/remove `ollama-dev` (`docker rm -f ollama-dev`) or set `OLLAMA_PORT=11435` in `.env` and point `OLLAMA_URL` accordingly. Models live in the container volume, so re-pull `llama3.2:3b` if switching.
- Image tags guessed in M2 (GreenMail, Roundcube, mattermost-preview, Phoenix) must be verified in M2's Task 14 step.
- Execution method: one fresh Sonnet implementer subagent per task (read only that task's line range of the milestone file), controller verifies commit + `uv run pytest -q`, tasks with logic get a reviewer; one milestone-level review (code-reviewer agent) per milestone, fixes dispatched as a separate task. Commit trailer: `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>` (overrides the plan's Opus line).

## Decisions / deviations since the plan was written
- `tests/conftest.py` imports kmu_rag modules via `_optional()` (see Execution note in `01-foundation.md` Task 3).
- `fetch_all` returns a 3-tuple; `keep_ids` added to `Manifest.diff`/`sync_index`; `drop_store`; locks; `answer()` error boundary — all listed in `00-index.md` under "M1 API additions made during the M1 review fixes".
- Carry-overs for M3/M4/M5/M6/M8 from the M1 review are in `00-index.md` under "M1 review carry-overs" (candidate expansion in retrieve, empty-retrieval refusal, stale store across processes, get_preset KeyError→ValueError, etc.).
- Unrelated pre-existing dirty files in the fork (`app/agent/chat_history.json`, untracked PDFs in `app/agent/data/`) are deliberately NOT committed; leave them alone.
