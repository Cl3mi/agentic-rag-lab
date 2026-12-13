# Final System for the Endbericht — Design

**Date:** 2026-12-13
**Repo:** `mci-rag-fork`, branch `feat/endbericht-final-system`
**Goal:** Implement everything described in the Zwischenbericht (architecture + "Weitere
Schritte zum Projektabschluss") so that the Endbericht can report working features, real
test runs, charts and screenshots. Priority: everything works and is present — not
technical excellence.

## 1. Context and decisions

The Zwischenbericht describes a local, agent-based RAG chatbot (LangGraph, Ollama, FAISS,
Streamlit, Docker) with a Manager Agent, three specialist agents (Internal Retrieval, Web
Search, Data Analysis), a Reflector Agent (max. 3 runs) and RBAC (Manager/User). Commit
`2d04f65` contained a routed multi-agent graph; current HEAD (`8ef7de1`) is reduced to a
PDF-only `retrieve → grade → generate` loop in a single 473-line `app/agent/agent_ui.py`.

| Decision | Choice |
|---|---|
| Base codebase | Extend `mci-rag-fork` (stack stays as in the Zwischenbericht) |
| Fidelity | Same roles/features as described; tools may be swapped for local equivalents, each swap justified in one sentence in the report |
| Mail / chat sources | Simulated by local Docker services: GreenMail (SMTP/IMAP) + Mattermost |
| SQL source | Existing SQLite `electronic_inc.db` |
| Frontend | Streamlit (as named in the Zwischenbericht) |
| Tracing (LangSmith substitute) | Arize Phoenix, self-hosted |
| Web search (Tavily substitute) | SearXNG, self-hosted |
| Data analysis (PandasAI substitute) | LLM-generated pandas / read-only SQL, run in a sandboxed subprocess |
| Evaluation | Ablation, baseline → each measure, on one fixed test set |
| Embedding fine-tuning | Real, small fine-tune integrated as an ablation step |
| Chunking + NLP extraction | Structure-aware chunking + spaCy NER metadata |
| Code structure | Modular package, config-driven pipeline, one headless `answer()` used by UI, eval and screenshots |

Tool swaps for the report:

| Zwischenbericht | Final system | Reason |
|---|---|---|
| LangSmith | Arize Phoenix (Docker) | LangSmith is cloud-hosted; traces contain internal data |
| Tavily | SearXNG (Docker) | No API key / third-party account; only the query leaves the network |
| PandasAI | Own pandas/SQL code generation + sandbox | Fewer dependencies, works with the small local model, same function |
| Gmail / Slack APIs | IMAP connector / Mattermost REST connector | Fully local, reproducible demo; IMAP works against any company mail server |

## 2. Architecture

### 2.1 Package layout

```
app/kmu_rag/
  config.py          # PipelineConfig (ablation flags), Settings from .env
  answer.py          # answer(question, role, config) -> AnswerResult
  agents/            # graph.py, manager.py, retrieval.py, data_analysis.py,
                     # web_search.py, generate.py, reflector.py
  ingestion/         # loaders.py, chunking.py, ner.py, indexer.py, manifest.py, sync.py
  connectors/        # files.py, imap.py, mattermost.py, sqlite.py, csv.py
  retrieval/         # dense.py, bm25.py, hybrid.py (RRF), rerank.py
  sandbox/           # runner.py (subprocess, timeout, read-only)
  eval/              # testset.yaml, run.py, judge.py, metrics.py, report.py (charts/tables)
  finetune/          # generate_pairs.py, train.py
  tracing.py         # Phoenix / OpenTelemetry setup
  ui/                # streamlit_app.py, components (source cards, trace, feedback, upload, sync)
seed/                # seed.py + fixtures/{mail,chat,scenarios}
scripts/screenshots/ # Playwright
results/             # eval outputs, screenshots (gitignored except a final snapshot)
docs/                # RUNBOOK.md, Endbericht_Entwurf.md
tests/               # pytest, no Ollama needed
```

The Streamlit app is only a client of `answer()`; no agent code reads `st.session_state`.

### 2.2 PipelineConfig (ablation flags)

```
chunking:   fixed | structure
retrieval:  dense | hybrid
rerank:     off | on
embedding:  base | finetuned
agents:     off | on        # off = single-agent PDF RAG (S0)
reflector:  off | on
web_search: off | on
```

Named presets: `R0..R4`, `S0..S2` (see §5). The UI uses the best preset by default; the
sidebar has an "Expertenmodus" to switch presets for demos.

### 2.3 Agent flow (LangGraph)

1. **Manager Agent** — rules first (keywords for aggregation/statistics → data analysis;
   explicit current/general knowledge → web), else an LLM router returning JSON
   `{route, reason}`. Every decision is recorded with its reason.
2. **Internal Retrieval Agent** — retrieves from the unified FAISS index (PDF, mail, chat,
   CSV and SQL text), RBAC pre-filter (fetch larger candidate set, filter by
   `access_roles`, then top-k), optional hybrid + rerank, LLM document grading. If no
   relevant document remains and `web_search=on` → fallback to Web Search.
3. **Data Analysis Agent** — LLM writes pandas code (CSV) or a single read-only `SELECT`
   (SQLite) given schema + sample rows; executed in a sandboxed subprocess (timeout 20 s,
   no network, SQLite opened read-only, file whitelist per role). Result table/text
   becomes context. One self-repair attempt on execution error.
4. **Web Search Agent** — SearXNG JSON API, top 5 results (title, snippet, URL) as context.
5. **Generation** — `llama3.2:3b`, answer with numbered source references.
6. **Reflector Agent** — one JSON call: `{grounded, relevant, complete, reason}`. If any is
   false: rewrite the query and restart at the Manager (i.e. retrieval is re-run, as the
   Zwischenbericht states). After 3 unsuccessful runs: answer "Es liegen keine
   ausreichenden oder widersprüchliche Daten vor" with what was found.

`AnswerResult = {answer, sources[], steps[], route, retries, latency_ms, per_step_ms}`.

### 2.4 RBAC

- Roles: `manager`, `user`; chosen in the sidebar (no login).
- Every chunk carries `access_roles`. Defaults from `sources.yaml` (glob/channel/folder
  rules, e.g. HR documents and `#management` manager-only); upload dialog lets the user
  set the role.
- Applied in retrieval (pre-filter) and data analysis (CSV/table whitelist per role).
- A user asking a manager-only question must get no manager-only content (measured as
  RBAC leak rate, target 0).

## 3. Ingestion, connectors, sync

### 3.1 Connectors → `SourceItem`

`SourceItem = {source_id, type, title, text, structure, access_roles, url, content_hash, metadata}`

| Source | Connector | Document unit |
|---|---|---|
| PDF/TXT/MD/DOCX | `data/` folder + UI upload | file |
| CSV | `data/` + upload | schema + row groups (indexed); raw file for data analysis |
| Email | IMAP (GreenMail) | thread (Message-ID / In-Reply-To) |
| Chat | Mattermost REST | thread per channel (root post + replies) |
| SQL | SQLite | table schema + row groups |

### 3.2 Chunking

- `fixed`: RecursiveCharacterTextSplitter 512/128 (current behaviour, baseline).
- `structure`: PDFs → Markdown via pymupdf4llm, split by headings, sections capped ≈512
  tokens, heading path prepended ("Report 25 > Finanzen > Q3"); mail/chat threads kept
  whole, split only if long (with subject/channel prepended); CSV/SQL as schema + ≈20-row
  groups.

### 3.3 NLP extraction

spaCy `de_core_news_md` / `en_core_web_md` (by detected language) extracts PER, ORG, DATE,
MONEY, PRODUCT entities into chunk metadata. Entities are appended to the BM25 text,
shown as tags on source cards and exported for the report.

### 3.4 Retrieval

- `dense`: FAISS with `intfloat/multilingual-e5-base` (query/passage prefixes).
- `hybrid`: `rank_bm25` + FAISS, reciprocal rank fusion.
- `rerank`: `BAAI/bge-reranker-base` cross-encoder, top 20 → top 5.

### 3.5 Automatic re-embedding and sync

Manifest: `source_id → {content_hash, chunk_ids, access_roles, indexed_at}`. A sync pass
diffs connectors against the manifest: new → embed; changed → `FAISS.delete(old ids)` +
embed; removed → delete. BM25 is rebuilt from the docstore after each pass (cheap).
Triggers: after upload, "Jetzt synchronisieren" button (shows a diff summary), background
thread every 5 min. All passes hold one process-wide lock. One index per
(chunking, embedding) combination so ablation presets don't overwrite each other.

### 3.6 Embedding fine-tuning

1. `finetune/generate_pairs.py`: `llama3.2:3b` generates 2–3 questions per chunk
   (structure chunking).
2. Train/test split **by document**.
3. `finetune/train.py`: sentence-transformers, MultipleNegativesRankingLoss, few epochs,
   small batch, fits a 6 GB GPU. Output `models/e5-electric-ft`.
4. Report held-out retrieval metrics base vs. fine-tuned, plus the R4 ablation step.

## 4. Docker stack and synthetic data

| Service | Image | Port |
|---|---|---|
| ollama (+ ollama-init) | ollama/ollama | 11434 |
| app | own Dockerfile (Streamlit + sync thread) | 8501 |
| greenmail | greenmail/standalone | 3025 / 3143 |
| roundcube | roundcube/roundcubemail | 8081 |
| mattermost | mattermost/mattermost-preview | 8065 |
| searxng | searxng/searxng | 8080 |
| phoenix | arizephoenix/phoenix | 6006 |
| seed (one-shot) | app image | – |

- Models: `llama3.2:3b` (generation), `qwen2.5:7b` (judge, eval only; Ollama swaps models on
  the 6 GB GPU). Embedder and reranker on CPU unless VRAM allows.
- Web search is the only component with internet access; only the query leaves the
  network. `web_search=off` gives a fully offline deployment. Documented as an explicit
  exception in the report.
- Config/credentials in `.env`, `example.env` committed.

Synthetic Electric Inc. data (generated once LLM-assisted, reviewed, committed as fixtures):

- Existing 8 PDFs, `electronic_inc.db`, and the two CSVs (`retail_sales_dataset.csv`,
  `spend_analysis_dataset.csv` — currently deleted in the working tree, restore from git).
- `seed/fixtures/mail/`: ~15 threads / ~40 mails (HR, sales, support, management), some
  manager-only, consistent with the PDFs.
- `seed/fixtures/chat/`: 5 channels (`#general`, `#vertrieb`, `#support`,
  `#produktentwicklung`, `#management` manager-only), ~80 posts in threads.
- `seed/fixtures/scenarios/`: change events (updated PDF, correcting follow-up mail) for
  the sync demo and test.
- `seed` is idempotent; `--reset` wipes and re-seeds.

## 5. Evaluation

### 5.1 Test set (`eval/testset.yaml`, ~50 questions)

Fields: `id, question, role, expected_route, expected_sources[], reference_answer,
answerable, category, scenario?`.

| Category | ~n |
|---|---|
| PDF facts | 12 |
| Mail / chat | 10 |
| CSV / SQL aggregations | 8 |
| General / current knowledge (web) | 5 |
| RBAC (user asks manager-only) | 6 |
| Unanswerable / contradictory | 5 |
| Sync scenario (before/after change) | 4 |

### 5.2 Tracks

- **Retrieval ablation** (internal-retrieval questions): R0 `fixed+dense+base` → R1
  `+structure` → R2 `+hybrid/NER` → R3 `+rerank` → R4 `+finetuned`. Metrics: Recall@5, MRR,
  nDCG@5 (source level), judge correctness.
- **System evaluation** (full set): S0 single-agent PDF RAG (HEAD behaviour), S1 agents
  without reflector, S2 agents with reflector (best R preset). Metrics: judge correctness
  (1–5; correct = ≥4, comparable to the Zwischenbericht's 78 %), hallucination rate,
  routing accuracy, RBAC leak rate, correct refusals, retry distribution, latency
  mean/median/p95 per route.

### 5.3 Judge

`qwen2.5:7b` with reference answer, 3 calls per row, majority vote; prompt and
unanswerable handling ported from web-rag's `judge.ts`.

### 5.4 Honesty rule

All reported numbers come from run artifacts. Latency is reported as measured per route;
the Zwischenbericht's "< 3 s" is expected not to hold for every route with reflector and a
3B model on a GTX 1660 Super, and is discussed rather than tuned around.

### 5.5 Code tests

pytest, no Ollama required: router rules, RBAC filter, manifest diff, chunkers, sandbox
limits (timeout, write/network blocked, non-SELECT rejected), connector parsing (IMAP
threading, Mattermost threads).

## 6. UI (Streamlit)

- Chat with role selector (Manager/User).
- Per answer: source cards (type icon, title, link — file / Roundcube / Mattermost
  permalink — snippet, entity tags, role badge) and an expandable "Entscheidungsweg"
  (route + reason, retrieved/graded counts, reflector verdicts per run, per-step latency).
- Feedback 👍/👎 + optional comment → `feedback.jsonl`; small statistics page.
- Knowledge page: upload (with role selection), indexed sources list, "Jetzt
  synchronisieren" with diff summary, last sync time.
- Expert mode: preset selector.

## 7. Deliverables

- `make eval` → `results/<timestamp>/{rows.jsonl, summary.csv, tables.md, charts/*.png}`
  (ablation bars, latency per route, correctness R0→R4 and S0→S2, retry distribution,
  RBAC leak matrix).
- `make screenshots` → Playwright against the live stack: routing per source, RBAC
  manager vs. user, reflector retry with Entscheidungsweg, upload → sync diff → new answer,
  feedback, Phoenix traces, Mattermost channel, Roundcube mail.
- `docs/Endbericht_Entwurf.md` (German), structured like the Zwischenbericht, filled from
  `results/`.
- `docs/RUNBOOK.md`: fresh-machine setup, start, seed, demo walkthrough, reproducing eval
  and screenshots, troubleshooting.

## 8. Build order

1. Package refactor with headless `answer()`; restore CSVs; pytest scaffold. S0 behaviour
   unchanged.
2. Docker stack, fixtures, seed, IMAP + Mattermost connectors.
3. Ingestion: structure chunking, spaCy NER, manifest sync, upload.
4. Retrieval: hybrid, rerank, config flags/presets.
5. Agents: manager, data analysis + sandbox, SearXNG web search, reflector restarting
   retrieval, RBAC pre-filter.
6. UI: source cards, Entscheidungsweg, feedback, sync button; Phoenix tracing.
7. Embedding fine-tune.
8. Test set, eval harness, judge, charts/tables.
9. Screenshots, runbook, Endbericht draft.

## 9. Out of scope

Real authentication/SSO, granular per-user permissions, multi-tenant deployment, live
Gmail/Slack connectors, a new pilot deployment at a company, a formal usability study.
