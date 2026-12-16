# Endbericht Final System — Implementation Plan (Index & Contracts)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. This plan uses milestone checkpoints (context-management:milestone-checkpoints): state lives in `docs/superpowers/plans/2026-12-13-endbericht/STATE.md`.

**Goal:** Turn the PDF-only prototype in `mci-rag-fork` into the full local, agent-based RAG system described in the Zwischenbericht (+ its "Weitere Schritte"), with an evaluation harness, screenshots and an Endbericht draft.

**Architecture:** A Python package `app/kmu_rag` exposes one headless function `answer(question, role, config)` backed by a LangGraph graph (Manager → Internal Retrieval / Data Analysis / Web Search → Generate → Reflector). Connectors normalize PDFs, CSV, SQLite, IMAP mail and Mattermost chat into `SourceItem`s; an incremental indexer chunks, NER-enriches and embeds them into FAISS (+BM25). Streamlit, the eval harness and Playwright screenshots all call `answer()`. Everything runs in Docker Compose.

**Tech Stack:** Python 3.11 (uv), LangGraph/LangChain, Ollama (`llama3.2:3b`, judge `qwen2.5:7b`), FAISS, rank_bm25, sentence-transformers (`intfloat/multilingual-e5-base`, `BAAI/bge-reranker-base`), spaCy, pymupdf4llm, Streamlit, Arize Phoenix, SearXNG, GreenMail, Roundcube, Mattermost, pytest, matplotlib, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-13-endbericht-final-system-design.md`

---

## Milestone files (execute in order)

| # | File | Produces |
|---|---|---|
| M1 | `01-foundation.md` | uv project, package skeleton, settings/config/types, file connector, fixed chunking, index store, S0 graph, `answer()`, minimal Streamlit chat |
| M2 | `02-docker-and-data.md` | Full compose stack, synthetic mail/chat fixtures, seed, IMAP / Mattermost / CSV / SQLite connectors, `sources.yaml` |
| M3 | `03-ingestion-and-sync.md` | Structure chunking, spaCy NER, manifest-diff sync, background sync, uploads |
| M4 | `04-retrieval.md` | Hybrid (BM25+RRF), reranker, RBAC pre-filter, presets R0–R4 |
| M5 | `05-agents.md` | Manager, Data Analysis + sandbox, Web Search, Reflector, graph S1/S2 |
| M6 | `06-ui-and-tracing.md` | Source cards, Entscheidungsweg, feedback, knowledge page, expert mode, Phoenix tracing; legacy UI removed |
| M7 | `07-finetune.md` | Synthetic pairs, e5 fine-tune, held-out metrics, `embedding=finetuned` |
| M8 | `08-evaluation.md` | Test set, judge, eval runner, metrics, charts/tables |
| M9 | `09-deliverables.md` | Playwright screenshots, RUNBOOK, Endbericht draft |

Each milestone file ends with a milestone marker. After it, checkpoint `STATE.md` per the milestone-checkpoints skill.

## Conventions (apply to every milestone)

- **Repo root:** `/home/clemi/mci/mci-rag-fork`, branch `feat/endbericht-final-system`. All paths below are relative to it.
- **Python:** 3.11 via uv (`uv python install 3.11` once). The system Python is 3.14 — never use it directly.
- **Commands:** `uv run pytest -q` (unit tests, no Ollama/Docker needed), `uv run ruff check app tests` is NOT used (no linter in scope). App: `uv run streamlit run app/kmu_rag/ui/streamlit_app.py`. CLIs are modules: `uv run python -m kmu_rag.<module>`.
- **Import root:** `pyproject.toml` sets `[tool.pytest.ini_options] pythonpath = ["app"]` and the package is importable as `kmu_rag` (uv `[tool.uv] package = false`; scripts run with `PYTHONPATH=app`, which the `Makefile` exports, and `[tool.pytest.ini_options]` covers tests).
- **Tests:** `tests/` mirrors `app/kmu_rag/` (e.g. `tests/ingestion/test_chunking.py`). Tests never call Ollama, HF downloads, Docker or the network: use the fakes in `tests/fakes.py` (defined in M1): `FakeEmbeddings` (deterministic hash vectors, dim 32) and `FakeChat` (returns queued responses). Tests that need real models are marked `@pytest.mark.integration` and excluded by default (`addopts = "-m 'not integration'"`).
- **Runtime state** goes to `var/` (gitignored): `var/index/<index_key>/`, `var/feedback.jsonl`, `var/uploads.json`, `var/chat_history.json`.
- **Data layout** (created in M1): `data/documents/*.pdf` (the 8 tracked Electric Inc PDFs), `data/structured/{retail_sales_dataset.csv,spend_analysis_dataset.csv,electronic_inc.db}`, `data/uploads/` (UI uploads, gitignored except `.gitkeep`). `Lastenheft.pdf` (untracked, unrelated) is NOT moved.
- **Roles:** exactly `"manager"` and `"user"` (`kmu_rag.types.ROLES`). The legacy name `"employee"` is gone.
- **Commits:** one per task minimum, conventional prefix (`feat:`, `test:`, `chore:`, `docs:`), ending with the line `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Never commit `.env`, `var/`, `models/`, `results/` (except the final snapshot committed in M9).
- **Language:** code/comments English; user-facing UI strings and the refusal message German.
- **Honesty:** never hard-code or tune numbers for the report; results come only from run artifacts.

## Shared contracts

These names/signatures are fixed. Milestones implement them where marked; later milestones may rely on them. A milestone that needs something new adds it inside its own files and documents it in its file header under "Contract additions".

### `kmu_rag/settings.py` (M1)

```python
@dataclass(frozen=True)
class Settings:
    ollama_url: str            # OLLAMA_URL, default "http://localhost:11434"
    llm_model: str             # LLM_MODEL, default "llama3.2:3b"
    judge_model: str           # JUDGE_MODEL, default "qwen2.5:7b"
    embed_model_base: str      # EMBED_MODEL_BASE, default "intfloat/multilingual-e5-base"
    embed_model_finetuned: str # EMBED_MODEL_FINETUNED, default "models/e5-electric-ft"
    reranker_model: str        # RERANKER_MODEL, default "BAAI/bge-reranker-base"
    data_dir: Path             # DATA_DIR, default "data"
    var_dir: Path              # VAR_DIR, default "var"
    sources_yaml: Path         # SOURCES_YAML, default "sources.yaml"
    imap_host: str             # IMAP_HOST, default "localhost"
    imap_port: int             # IMAP_PORT, default 3143
    imap_user: str             # IMAP_USER, default "wissen@electric-inc.local"
    imap_password: str         # IMAP_PASSWORD, default "wissen"
    mattermost_url: str        # MATTERMOST_URL, default "http://localhost:8065"
    mattermost_token: str      # MATTERMOST_TOKEN, default ""
    mattermost_team: str       # MATTERMOST_TEAM, default "electric-inc"
    searxng_url: str           # SEARXNG_URL, default "http://localhost:8080"
    phoenix_endpoint: str      # PHOENIX_COLLECTOR_ENDPOINT, default "" (empty = tracing off)
    roundcube_url: str         # ROUNDCUBE_URL, default "http://localhost:8081"
    sync_interval_s: int       # SYNC_INTERVAL_S, default 300

def get_settings() -> Settings: ...   # lru_cache'd, reads os.environ after load_dotenv()
```

### `kmu_rag/types.py` (M1)

```python
ROLES: tuple[str, ...] = ("manager", "user")
SourceType = Literal["pdf", "text", "csv", "sql", "mail", "chat", "web"]

@dataclass
class SourceItem:
    source_id: str              # "file:<name>", "csv:<name>", "sql:<table>",
                                # "mail:<folder>/<thread_id>", "chat:<channel>/<root_post_id>"
    type: SourceType
    title: str
    text: str                   # full text; Markdown for PDFs (pymupdf4llm), headed text for others
    access_roles: list[str]
    url: str | None = None
    metadata: dict = field(default_factory=dict)
    content_hash: str = ""      # set via with_hash()

    def with_hash(self) -> "SourceItem": ...   # sha256(text + "|" + ",".join(sorted(access_roles)))

@dataclass
class Step:
    name: str                   # "route", "retrieve", "grade", "data_analysis", "web_search",
                                # "generate", "reflect", "rewrite"
    detail: str                 # German one-liner shown in the UI
    data: dict = field(default_factory=dict)
    ms: int = 0

@dataclass
class Source:
    index: int                  # 1-based, matches [n] references in the answer
    source_id: str
    type: SourceType
    title: str
    url: str | None
    snippet: str                # <= 400 chars
    access_roles: list[str]
    entities: dict[str, list[str]] = field(default_factory=dict)
    score: float | None = None

@dataclass
class AnswerResult:
    id: str                     # uuid4 hex
    question: str
    role: str
    config_name: str
    answer: str
    route: Literal["internal", "data", "web", "none"]
    route_reason: str
    sources: list[Source]
    steps: list[Step]
    runs: int                   # number of generate passes (1..max_runs)
    gave_up: bool               # True if reflector exhausted max_runs
    latency_ms: int
    def to_dict(self) -> dict: ...   # dataclasses.asdict
```

Chunks are `langchain_core.documents.Document`s with this **metadata contract**:
`source_id, source_type, title, url, access_roles (list[str]), chunk_id ("<source_id>#<i>"), heading_path (str, "" if none), entities (dict[str, list[str]], {} until NER), page (int | None)`.

### `kmu_rag/config.py` (M1, presets completed in M4/M5)

```python
@dataclass(frozen=True)
class PipelineConfig:
    name: str = "custom"
    chunking: Literal["fixed", "structure"] = "structure"
    retrieval: Literal["dense", "hybrid"] = "hybrid"
    rerank: bool = True
    embedding: Literal["base", "finetuned"] = "finetuned"
    agents: bool = True
    reflector: bool = True
    web_search: bool = True
    source_types: tuple[str, ...] | None = None   # None = all; S0 = ("pdf",)
    k: int = 5
    max_runs: int = 3
    def index_key(self) -> str: return f"{self.chunking}-{self.embedding}"

PRESETS: dict[str, PipelineConfig]
#  R0: fixed,     dense,  rerank=False, base,      agents=False, reflector=False, web_search=False
#  R1: structure, dense,  rerank=False, base,      agents=False, reflector=False, web_search=False
#  R2: structure, hybrid, rerank=False, base,      agents=False, reflector=False, web_search=False
#  R3: structure, hybrid, rerank=True,  base,      agents=False, reflector=False, web_search=False
#  R4: structure, hybrid, rerank=True,  finetuned, agents=False, reflector=False, web_search=False
#  S0: fixed, dense, rerank=False, base, agents=False, reflector=False, web_search=False,
#      source_types=("pdf",)   # == HEAD behaviour: PDF-only, retrieve→grade→generate + old grader loop
#  S1: BEST_RETRIEVAL flags, agents=True, reflector=False, web_search=True
#  S2: BEST_RETRIEVAL flags, agents=True, reflector=True,  web_search=True
BEST_RETRIEVAL: str = "R4"     # M8 may change this to the best measured R preset (document it)
DEFAULT_PRESET: str = "S2"     # until M5 lands, M1 sets DEFAULT_PRESET = "S0"
def get_preset(name: str) -> PipelineConfig: ...
```

When agents=False the graph is the single-agent loop (retrieve → grade → generate, with the reflector-style grader only if `reflector=True`; S0 keeps HEAD's hallucination/answer grader that loops back to `generate`, `max_runs=3`).

### `kmu_rag/llm.py` (M1)

```python
def get_chat(json_mode: bool = False, model: str | None = None, temperature: float = 0.0) -> BaseChatModel
def invoke_json(chat: BaseChatModel, system: str, user: str, default: dict) -> dict
    # parses message.content as JSON, falls back to first {...} regex match, else default
def set_chat_factory(factory: Callable[..., BaseChatModel] | None) -> None   # test hook used by FakeChat
```

### `kmu_rag/access.py` (M1 skeleton, rules filled in M2)

```python
class AccessPolicy:
    @classmethod
    def load(cls, path: Path | None = None) -> "AccessPolicy"   # reads sources.yaml; missing file = everyone
    def roles_for(self, source_id: str) -> list[str]           # first fnmatch rule wins, else default
    def allows(self, role: str, source_id: str) -> bool
```
`sources.yaml` format:
```yaml
default: [manager, user]
rules:
  - match: "file:Report_25.pdf"
    roles: [manager]
```
Upload overrides (`var/uploads.json`: `{"file:<name>": ["manager"]}`) take precedence over rules.
Manager-only set (M2 writes it): `file:Report_25.pdf`, `sql:staff`, `csv:spend_analysis_dataset.csv`, `mail:Management/*`, `chat:management/*`.

### Connectors — `kmu_rag/connectors/` (M1: files; M2: csv, sqlite, imap, mattermost)

```python
class Connector(Protocol):
    name: str
    def fetch(self) -> list[SourceItem]: ...   # items already have access_roles + content_hash

def default_connectors(settings: Settings, policy: AccessPolicy) -> list[Connector]
    # files.FileConnector, csv.CsvConnector, sqlite.SqliteConnector,
    # imap.ImapConnector, mattermost.MattermostConnector (network connectors return [] and log a
    # warning when the service is unreachable — never raise)
```
Mail URLs: `{roundcube_url}/?_task=mail&_mbox=<folder>&_uid=<uid>&_action=show`. Chat URLs: `{mattermost_url}/<team>/pl/<root_post_id>`. File URLs: `None` (UI offers a download).

### Ingestion — `kmu_rag/ingestion/`

```python
# chunking.py (M1: fixed; M3: structure)
def chunk_item(item: SourceItem, mode: Literal["fixed", "structure"]) -> list[Document]

# ner.py (M3)
def enrich(docs: list[Document]) -> None          # sets metadata["entities"]; no-op if spaCy missing
def entity_text(doc: Document) -> str             # space-joined entities for BM25

# embeddings.py (M1)
def get_embedder(kind: Literal["base", "finetuned"]) -> Embeddings   # E5Embeddings wrapper, cached
class E5Embeddings(Embeddings): ...                # prefixes "query: " / "passage: "

# store.py (M1; M4 adds bm25)
class IndexStore:
    def __init__(self, index_key: str, embedder: Embeddings, root: Path): ...
    def add(self, docs: list[Document]) -> list[str]           # returns chunk ids
    def delete_source(self, source_id: str) -> int             # returns deleted chunk count
    def all_docs(self) -> list[Document]
    def dense_search(self, query: str, k: int) -> list[tuple[Document, float]]
    def save(self) -> None
    def is_empty(self) -> bool
def get_store(index_key: str) -> IndexStore                    # process-wide cache; loads from var/index/<key>/

# manifest.py (M1 minimal, M3 full)
@dataclass
class SyncDiff: new: list[SourceItem]; changed: list[SourceItem]; removed: list[str]
class Manifest:
    def __init__(self, path: Path): ...
    def diff(self, items: list[SourceItem]) -> SyncDiff
    def record(self, item: SourceItem, chunk_ids: list[str]) -> None
    def forget(self, source_id: str) -> None
    def save(self) -> None

# sync.py (M1 sync_index; M3 adds SyncService)
@dataclass
class SyncReport: index_key: str; added: list[str]; updated: list[str]; removed: list[str]; chunks: int; ms: int
def sync_index(index_key: str, connectors: list[Connector] | None = None) -> SyncReport
def sync_all_indexes(keys: Iterable[str] | None = None) -> list[SyncReport]   # default: keys of all PRESETS
class SyncService:                                   # M3
    def start_background(self, interval_s: int) -> None
    def run_now(self) -> list[SyncReport]
def get_sync_service() -> SyncService
```
CLI (M1): `uv run python -m kmu_rag.ingestion.sync [--index KEY]` → prints SyncReports.

### Retrieval — `kmu_rag/retrieval/` (M1 dense; M4 the rest)

```python
def retrieve(question: str, role: str, config: PipelineConfig, store: IndexStore | None = None) -> list[Document]
    # RBAC pre-filter (fetch k*8 candidates, keep docs whose access_roles contain role),
    # source_types filter, dense|hybrid (RRF k=60), optional rerank top-20 → top-k.
    # Each returned Document gets metadata["score"].
```

### Agents — `kmu_rag/agents/` (M1: single-agent graph; M5: full)

```python
class GraphState(TypedDict, total=False):
    question: str; original_question: str; role: str; config: PipelineConfig
    route: str; route_reason: str
    documents: list[Document]; context: str
    generation: str; run: int; gave_up: bool
    reflection: dict; steps: list[Step]

def build_graph(config: PipelineConfig) -> CompiledGraph      # agents/graph.py, cached per config.name
```
Module names (M5): `manager.py` (`route(state) -> dict`, rule table `RULES`), `retrieval_agent.py`, `data_analysis.py`, `web_search.py` (`search(query, n=5) -> list[Document]`), `generate.py`, `reflector.py` (`reflect(state) -> dict`, `REFUSAL_DE = "Es liegen keine ausreichenden oder widersprüchliche Daten vor, um diese Frage zuverlässig zu beantworten."`).

### Sandbox — `kmu_rag/sandbox/runner.py` (M5)

```python
@dataclass
class SandboxResult: ok: bool; output: str; error: str | None
def run_python(code: str, csv_paths: dict[str, Path], timeout_s: int = 20) -> SandboxResult
def run_sql(sql: str, db_path: Path, allowed_tables: set[str], timeout_s: int = 20) -> SandboxResult
```

### `kmu_rag/answer.py` (M1)

```python
def answer(question: str, role: str = "user", config: PipelineConfig | str | None = None) -> AnswerResult
    # None → get_preset(DEFAULT_PRESET); str → get_preset(str); builds/caches graph; converts
    # final state to AnswerResult (sources numbered in context order, latency measured here).
```

### Other modules

- `kmu_rag/tracing.py` (M6): `setup_tracing() -> bool` — idempotent; no-op when `phoenix_endpoint` empty.
- `kmu_rag/feedback.py` (M6): `record(result: AnswerResult, rating: Literal["up","down"], comment: str = "") -> None`, `load() -> list[dict]`.
- `kmu_rag/ui/streamlit_app.py` (M1 minimal, M6 full).
- `kmu_rag/finetune/` (M7), `kmu_rag/eval/` (M8), `scripts/screenshots/` (M9).

### Makefile targets (introduced where noted)

```
make install     (M1)  uv sync + spaCy models (M3 extends)
make test        (M1)  uv run pytest -q
make app         (M1)  streamlit locally
make sync        (M1)  python -m kmu_rag.ingestion.sync
make up / down   (M2)  docker compose up -d / down
make seed        (M2)  docker compose run --rm seed
make finetune    (M7)
make eval        (M8)
make screenshots (M9)
```

## Known environment facts

- GPU: GTX 1660 Super, 6 GB VRAM. Only one Ollama model resident at a time in practice.
- Another stack (`rag-lab-*`) runs an Ollama container on this machine without a published port; our compose publishes `${OLLAMA_PORT:-11434}` — if 11434 is taken, set `OLLAMA_PORT` in `.env`.
- Existing DB `electronic_inc.db` tables: `staff(id,name,role,department,email,hire_date)` (5 rows), `customers(id,name,country,age)` (3 rows). M2 extends it with fixture tables if the test set needs more SQL content (via a seed script, committed).
- CSVs (restore from git `HEAD:app/collectors/data/…`): `retail_sales_dataset.csv` (1000 rows: Transaction ID, Date, Customer ID, Gender, Age, Product Category, Quantity, Price per Unit, Total Amount), `spend_analysis_dataset.csv` (500 rows: TransactionID, ItemName, Category, Quantity, UnitPrice, TotalCost, PurchaseDate, Supplier, Buyer).
- PDFs are English. Mail/chat fixtures are German (mixed-language corpus, as in a Tyrolean KMU).
- Judge prompt to port lives in `/home/clemi/mci/web-rag/src/lib/server/evaluation/judge.ts` (`JUDGE_PROMPT`).
- Legacy evaluation code `app/evaluation/` (metrics.py has Recall/MRR/nDCG) is reused/ported in M8, then removed. Legacy `app/agent/agent_ui.py` stays runnable until M6 deletes it.

## Cross-milestone reconciliation (authoritative where milestone files disagree)

- **Scenario CLI** is M2's: `uv run python -m seed.scenarios {apply,revert} <name>` with names from
  `seed/fixtures/scenarios/scenarios.json` (`pdf-update`, `mail-correction`, `chat-edit`); Makefile
  `make scenario ACTION=apply NAME=<name>`. There is no `seed.seed --scenario`. M8/M9 use this.
- **Graph steps semantics:** M1 uses an `operator.add` reducer; M5 replaces the graph with overwrite
  semantics (`add_step` returns the full list) and deletes M1's `agents/state.py`, `agents/single.py`,
  `tests/agents/test_single.py` (see "Reconciliation with M1" in `05-agents.md`).
- **`generate` step data** carries `{"run", "context"}`; M8's judge reads the full context from it.
- **`PipelineConfig.legacy_grader`** (added in M4) is the switch for S0's legacy loop; until M4, M1's
  graph keys the legacy loop on its own logic.
- **Fine-tuned index:** S1/S2 fall back to `embedding="base"` while `models/e5-electric-ft` is missing
  (M4); sync skips unavailable index keys (`available_index_keys()`, M1). After M7, re-run `make sync`.
- **Metrics module:** M7 creates `kmu_rag/eval/metrics.py`; M8 extends it.
- **Selectors:** M6's header table is the source of truth; M9 Task 1 aligns `scripts/screenshots/selectors.py`.
- **Mattermost admin:** `MM_ADMIN_USER` / `MM_ADMIN_PASSWORD` / `MM_ADMIN_EMAIL` in `.env` (M2); bot token
  falls back to `var/mattermost_token`.
- **Image tags** guessed in M2 (GreenMail, Roundcube, mattermost-preview, Phoenix) are verified in M2 Task 14
  before anything depends on them.
- Each milestone file's "Contract additions" header extends the contracts above.

## M1 review carry-overs (from the M1 milestone review; implementers of the named milestone must handle these)

- **M4 — candidate expansion (I5):** M1's `retrieve()` filters `k*8` dense candidates by role/source type, so a `user` can get fewer than `k` hits (or none) when manager-only chunks dominate the top 40. M4's `retrieve()` must keep widening the candidate pool (e.g. double until `k` allowed hits or the index is exhausted) — never fall back to returning forbidden docs.
- **M4 — package shadowing:** when `retrieval/retrieve.py` is created and re-exported from `retrieval/__init__.py`, make sure `from kmu_rag.retrieval import retrieve` is the function and `kmu_rag.retrieval.retrieve` is not accidentally rebound; tests should import via `from kmu_rag.retrieval import retrieve`.
- **M4 — `get_preset`:** M1 raises `KeyError` for an unknown name; M4's contract says `ValueError`. Update `tests/test_config.py` and `answer.main` accordingly.
- **M4/M5 — `legacy_grader`:** until M4, every `agents=False` preset (R0–R4, S0) uses M1's legacy grader loop. After M4 only S0 does; R0–R4 then run retrieve→grade→generate and stop (no grader loop). That is intended (retrieval ablation measures retrieval; generation quality is judged afterwards).
- **M5 — empty retrieval:** M1's `node_generate` calls the LLM even if retrieval returned nothing (empty index or no accessible docs). M5 must answer with the German refusal instead. M1's grade node also keeps ALL documents when none is graded relevant (HEAD parity) — M5's retrieval agent should fall back to web search / refusal instead, and M6 should not present ungraded docs as sources.
- **M5/M8 — S0 semantics to mention in the Endbericht:** after `max_runs` an ungrounded answer that "answers the question" is declared useful (`gave_up=False`), exactly like the original prototype.
- **M3/M6 — stale store across processes (I2):** the Streamlit process is the only component that may sync a running app's index; `make sync` in another process updates disk but not the running app's cached store. M3's `SyncService.run_now()` should reload the store from disk (drop the cached store) before diffing if `index.faiss` changed on disk since load; document "UI process is the syncer" in the RUNBOOK.
- **Deferred minor items (do only if touched anyway):** non-atomic `IndexStore.save()`, no embedder-dimension check on load (store the model name next to the index and refuse mismatches), `s.__dict__` → `dataclasses.asdict` in the minimal UI.

### M1 API additions made during the M1 review fixes (authoritative)

- `ingestion/sync.fetch_all(connectors) -> (items, failed_prefixes, failed_ids)` (3-tuple); `sync_index(..., items=None, failed_prefixes=(), keep_ids=())`; `Manifest.diff(items, keep_prefixes=(), keep_ids=())`. A connector may expose `failed_ids: list[str]` (read via `getattr`, optional) for sources that exist but are currently unreadable — their previously indexed chunks are kept.
- `ingestion/store.drop_store(index_key)`; `IndexStore` methods are internally locked (`RLock`); `get_store`/`get_embedder`/`sync_index` are lock-protected (per-index-key sync lock).
- `IndexStore.add` raises `ValueError` before any side effect on duplicate chunk ids; `sync_index` deletes a source's chunks before re-adding for both `new` and `changed` items.
- `AccessPolicy`: `default: []` means nobody; string `roles` are normalised to a list; missing `sources.yaml` logs a warning (still everyone).
- `FileConnector`: an upload whose name exists in `documents/` is skipped (documents win); `last_ok=False` when `documents/` is missing. M3's `save_upload` must also reject names that exist in `documents/`.
- `answer()` has an error boundary: graph exceptions return an `AnswerResult` with `route="none"`, `gave_up=True`, one `Step("error", ...)`, German message; invalid role/preset still raise. `llm.LLM_TIMEOUT_S = 120`.
- `settings._env`: empty string counts as unset (ints included).

## M2 review carry-overs (from the M2 milestone review; implementers of the named milestone must handle these)

- **M5 — `db_path` RBAC bypass (important):** SQL items for `sql:customers` and `sql:product_sales` carry `metadata["db_path"]` = the same `electronic_inc.db` that also holds the manager-only `staff` table. A Data Analysis agent that opens `db_path` for an allowed source could `SELECT * FROM staff` as role `user`. M5's SQL tool must open the db read-only and restrict queries to the tables the caller's role may see (table allow-list / `sqlite3` authorizer, or per-table views), derived from `AccessPolicy`, never from the db file alone. Same rule for CSV: only the file the allowed `csv:` item names.
- **M5 — metadata paths are environment-specific:** `path` / `db_path` are emitted absolute (`/home/...` on the host, `/app/data/...` in the container) and the index in `var/` is shared between both. M5 must resolve by basename against `settings.data_dir` (or the connectors emit paths relative to `data_dir`) so an index built on one side works on the other.
- **M3 — `save_upload`:** must reject names that already exist in `documents/` (M1 note) AND names that collide with a CSV in `structured/` (the CSV connector now skips such an upload, but the UI must say so instead of silently ignoring it). Consider `utf-8-sig` and `;`-delimiter sniffing for German Excel CSV uploads (minor).
- **M3/M4 — default role is permissive:** `sources.yaml` has `default: [manager, user]` and manager-only data is listed by exact name. New private channels are now forced to manager in the connector, but a new IMAP folder, SQL table or CSV is visible to `user` until a rule is added. Prefer explicit rules when adding sources; M4's pre-filter tests should cover this.
- **M9 — RUNBOOK:** GreenMail has no volume, so its mail is lost whenever the container is recreated (`make up` after a config change, `docker compose down`); `mattermost-preview` keeps data in anonymous volumes, which survive a recreate but NOT `docker compose down` + `up`. An app that then sees an empty-but-healthy source de-indexes all its `mail:`/`chat:` items until `make seed` runs again — always `make seed` + `make sync` after a stack restart. `make seed` rebuilds the seed image and runs as the host user (so `var/mattermost_token`, mode 0600, stays readable by the host sync). Host ports are now bound to `127.0.0.1` (Ollama 11435, Roundcube 8082, uv installed from PyPI because ghcr.io is unreachable on the dev machine); M9 README/troubleshooting must say 11435/8082, not 11434/8081 (the plan text in `09-deliverables.md` ~l.1095 and 1160-1175 and in this file still says 11434).
- **M2 minor, not fixed:** two SQLite dbs with a same-named table, or two mail roots with the same Message-ID local part in one folder, collide on `sql:<table>` / `mail:<folder>/<thread>`; a permanently corrupt `.db` suppresses `sql:` deletions; seed container runs as root and writes root-owned files into bind-mounted `data/` and `var/`; the Mattermost token is a sysadmin token (a read-only member token would be better).
