# M1 — Foundation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Read `00-index.md` (conventions + shared contracts) first. Steps use checkbox (`- [ ]`) syntax.

**Milestone goal:** A uv-managed Python package `app/kmu_rag` with settings, config presets, shared types, LLM helper, access policy, a file connector, fixed chunking, a FAISS index store with incremental sync, the single-agent S0 graph reproducing HEAD behaviour, the headless `answer()` and a minimal Streamlit chat on top of it. Unit tests run without Ollama/Docker/network.

**Prerequisites:** branch `feat/endbericht-final-system` checked out in `/home/clemi/mci/mci-rag-fork`; `uv` installed (`uv --version` ≥ 0.5).

**Assumptions recorded for later milestones**
- The single-agent graph (`agents=False`) always uses HEAD's grader loop (hallucination check + answer check, loops back to `generate`, max `config.max_runs` generate passes). This applies to S0 **and** R0–R4, so the retrieval ablation shares one generation pipeline. If `reflector=True` and `agents=False` (no preset does this) M5 may route to the reflector instead.
- Fixed chunking keeps HEAD's splitter exactly (`RecursiveCharacterTextSplitter(chunk_size=512, chunk_overlap=128)` — **characters**, as in HEAD), but over pymupdf4llm Markdown instead of PyPDFLoader text.
- HEAD used MMR with k=3; S0 uses plain dense similarity with the shared default `k=5` so all presets stay comparable. Documented as a deviation in the Endbericht.
- The generation prompt keeps HEAD's wording, but the context is numbered (`[1] Titel …`) so sources can be referenced; "answer in the language of the question" is added.
- `Electric_Inc_Time_System.pdf` starts with the same text as `Electric_Inc_Onboarding.pdf` (it is a duplicate in the source data). Keep it; mention it in the test set notes.

## Contract additions

- `Settings.mattermost_public_url: str` — `MATTERMOST_PUBLIC_URL`, default `"http://localhost:8065"` (browser-facing permalink base; `mattermost_url` may be a Docker-internal host).
- `kmu_rag.ingestion.embeddings.set_embedder_factory(factory: Callable[[str], Embeddings] | None) -> None` (test hook) and `finetuned_available() -> bool`.
- `kmu_rag.ingestion.store.set_store(index_key: str, store: IndexStore) -> None` and `clear_stores() -> None` (test hooks); `IndexStore.path: Path` (directory of the index, also holds `manifest.json`).
- `Connector` protocol additionally has `prefix: str` (source_id prefix it owns, e.g. `"mail:"`) and `last_ok: bool` (False after a failed/unreachable fetch). `Manifest.diff(items, keep_prefixes: Iterable[str] = ())` never reports sources under a kept prefix as removed. `sync.fetch_all(connectors) -> tuple[list[SourceItem], list[str]]` returns items + prefixes of failed connectors.
- `sync_index(index_key, connectors=None, items=None, failed_prefixes=())` — `items` lets `sync_all_indexes` fetch once and reuse for every index.
- `sync.available_index_keys() -> list[str]` — preset index keys, minus `*-finetuned` while the fine-tuned model is missing.
- `GraphState.steps` is `Annotated[list[Step], operator.add]` (nodes return only their new steps).
- `build_graph` is cached per `PipelineConfig` value (frozen dataclass), not per name.
- `kmu_rag.answer` has a CLI: `uv run python -m kmu_rag.answer "Frage" --role user --preset S0` prints the `AnswerResult` as JSON.
- `kmu_rag.connectors.files.FileConnector(documents_dir: Path, uploads_dir: Path, policy: AccessPolicy)`; `kmu_rag.connectors.base.default_connectors(settings, policy)` returns only `[FileConnector]` in M1 (M2 extends it).
- Test fixtures: `tests/conftest.py` autouse fixture `isolated_env` (tmp `DATA_DIR`/`VAR_DIR`, fake embedder, cleared caches) and fixture `fake_chat` (factory `install(responses) -> FakeChat`).

## File map

| File | Responsibility |
|---|---|
| `pyproject.toml`, `.python-version`, `uv.lock` | uv project, deps, pytest config |
| `.gitignore`, `Makefile` | ignores, dev commands |
| `data/documents/*.pdf`, `data/structured/*`, `data/uploads/.gitkeep` | relocated source data |
| `sources.yaml` | access rules (M1: default + Report_25; M2 completes) |
| `app/kmu_rag/__init__.py` | package marker |
| `app/kmu_rag/settings.py` | `Settings`, `get_settings()` |
| `app/kmu_rag/types.py` | `ROLES`, `SourceItem`, `Step`, `Source`, `AnswerResult` |
| `app/kmu_rag/config.py` | `PipelineConfig`, `PRESETS`, `get_preset` |
| `app/kmu_rag/llm.py` | chat factory + JSON invoke |
| `app/kmu_rag/access.py` | `AccessPolicy` |
| `app/kmu_rag/connectors/__init__.py`, `base.py`, `files.py` | connector protocol + file connector |
| `app/kmu_rag/ingestion/__init__.py`, `chunking.py`, `embeddings.py`, `store.py`, `manifest.py`, `sync.py` | ingestion pipeline |
| `app/kmu_rag/retrieval/__init__.py` | `retrieve()` (dense + RBAC pre-filter) |
| `app/kmu_rag/agents/__init__.py`, `state.py`, `prompts.py`, `single.py`, `graph.py` | S0 graph |
| `app/kmu_rag/answer.py` | `answer()` + CLI |
| `app/kmu_rag/ui/__init__.py`, `streamlit_app.py` | minimal chat |
| `tests/fakes.py`, `tests/conftest.py`, `tests/**/test_*.py` | tests |

---

### Task 1: uv project skeleton

**Files:**
- Create: `pyproject.toml`, `.python-version`, `.gitignore`, `Makefile`, `app/kmu_rag/__init__.py`, `tests/__init__.py`, `tests/test_smoke.py`

- [ ] **Step 1: Install Python 3.11 for uv**

Run: `uv python install 3.11`
Expected: `Installed Python 3.11.x` (or "already installed").

- [ ] **Step 2: Write `.python-version`**

```
3.11
```

- [ ] **Step 3: Write `pyproject.toml`**

```toml
[project]
name = "kmu-rag"
version = "1.0.0"
description = "Lokaler, agentenbasierter RAG-Chatbot für Wissensmanagement in KMU"
requires-python = ">=3.11,<3.12"
dependencies = [
    "langchain-core>=0.3.30",
    "langchain-community>=0.3.15",
    "langchain-text-splitters>=0.3.5",
    "langchain-ollama>=0.2.2",
    "langchain-huggingface>=0.1.2",
    "langgraph>=0.2.60",
    "faiss-cpu>=1.9.0",
    "sentence-transformers>=3.3.1",
    "pymupdf>=1.25.1",
    "pymupdf4llm>=0.0.17",
    "python-docx>=1.1.2",
    "python-dotenv>=1.0.1",
    "pyyaml>=6.0.2",
    "requests>=2.32.3",
    "streamlit>=1.41.0",
    "numpy>=1.26.4",
]

[dependency-groups]
dev = ["pytest>=8.3.4"]

[tool.uv]
package = false

[tool.pytest.ini_options]
pythonpath = ["app", "."]
testpaths = ["tests"]
addopts = "-m 'not integration'"
markers = ["integration: needs Ollama, HF model downloads or Docker services"]
```

- [ ] **Step 4: Write `.gitignore`**

```
__pycache__/
*.pyc
.venv/
.pytest_cache/
.env
var/
models/
results/*
!results/final/
data/uploads/*
!data/uploads/.gitkeep
.ipynb_checkpoints/
node_modules/
```

- [ ] **Step 5: Write `Makefile`** (recipe lines start with a TAB)

```make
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
```

- [ ] **Step 6: Package markers and smoke test**

`app/kmu_rag/__init__.py`:
```python
"""KMU-RAG: local agent-based RAG system (Endbericht prototype)."""
```

`tests/__init__.py`: empty file.

`tests/test_smoke.py`:
```python
def test_package_imports():
    import kmu_rag

    assert kmu_rag.__doc__
```

- [ ] **Step 7: Sync and run**

Run: `uv sync && uv run pytest -q`
Expected: dependency install finishes; `1 passed`.

- [ ] **Step 8: Commit**

```bash
git add pyproject.toml uv.lock .python-version .gitignore Makefile app/kmu_rag/__init__.py tests/__init__.py tests/test_smoke.py
git commit -m "chore: uv project skeleton for kmu_rag package

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Relocate source data

**Files:**
- Move: `app/collectors/data/*.pdf` → `data/documents/`
- Create: `data/structured/retail_sales_dataset.csv`, `data/structured/spend_analysis_dataset.csv`, `data/structured/electronic_inc.db`, `data/uploads/.gitkeep`
- Delete (index): `app/collectors/data/*.csv`

- [ ] **Step 1: Move PDFs and restore CSVs**

```bash
mkdir -p data/documents data/structured data/uploads
git mv app/collectors/data/*.pdf data/documents/
git show HEAD:app/collectors/data/retail_sales_dataset.csv > data/structured/retail_sales_dataset.csv
git show HEAD:app/collectors/data/spend_analysis_dataset.csv > data/structured/spend_analysis_dataset.csv
git rm --cached -q app/collectors/data/retail_sales_dataset.csv app/collectors/data/spend_analysis_dataset.csv
cp app/agent/electronic_inc.db data/structured/electronic_inc.db
touch data/uploads/.gitkeep
```

- [ ] **Step 2: Verify**

Run: `ls data/documents | wc -l; wc -l data/structured/*.csv; sqlite3 data/structured/electronic_inc.db "select count(*) from staff"`
Expected: `8`; `1001 …retail_sales_dataset.csv`, `501 …spend_analysis_dataset.csv`; `5`.

- [ ] **Step 3: Commit**

```bash
git add data/ app/collectors/data
git commit -m "chore: move source data to data/ (documents, structured, uploads)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Test fakes and conftest

> **Execution note (applied):** the plan's `isolated_env` imported `kmu_rag.settings`, `ingestion.embeddings`, `ingestion.store` and `llm` unconditionally, which turns the whole suite red until Task 9. As executed, `tests/conftest.py` imports them through `_optional()` (tolerates only a missing module, re-raises other import errors) and Task 3 is committed on its own. Behaviour is identical once the modules exist. Tasks 4-9 need no conftest changes.

**Files:**
- Create: `tests/fakes.py`, `tests/conftest.py`, `tests/test_fakes.py`

These depend on modules created in Tasks 4–9; the conftest imports lazily so it works before they exist only partially. Write the files now, run their test after Task 9.

- [ ] **Step 1: Write `tests/fakes.py`**

```python
"""Deterministic test doubles: no Ollama, no HF downloads."""
from __future__ import annotations

import hashlib
import json
import math
import re

from langchain_core.embeddings import Embeddings
from langchain_core.messages import AIMessage


class FakeEmbeddings(Embeddings):
    """Hashed bag-of-words vectors (dim 32, L2-normalized).

    Texts sharing words get similar vectors, so retrieval tests behave sensibly.
    """

    dim = 32

    def _vec(self, text: str) -> list[float]:
        v = [0.0] * self.dim
        for tok in re.findall(r"\w+", text.lower()):
            if tok in {"query", "passage"}:
                continue
            h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
            v[h % self.dim] += 1.0
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / n for x in v]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)


class FakeChat:
    """Chat model double. Returns queued responses in call order and records prompts.

    A response may be a str (returned verbatim) or a dict (returned as JSON).
    """

    def __init__(self, responses: list[str | dict] | None = None):
        self.responses: list[str | dict] = list(responses or [])
        self.calls: list[list] = []

    def queue(self, *responses: str | dict) -> None:
        self.responses.extend(responses)

    def invoke(self, messages, *args, **kwargs) -> AIMessage:
        self.calls.append(list(messages) if isinstance(messages, list) else [messages])
        if not self.responses:
            raise AssertionError("FakeChat: no queued response left")
        r = self.responses.pop(0)
        return AIMessage(content=r if isinstance(r, str) else json.dumps(r))
```

- [ ] **Step 2: Write `tests/conftest.py`**

```python
from __future__ import annotations

import pytest

from tests.fakes import FakeChat, FakeEmbeddings


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    """Every test gets its own data/var dirs, a fake embedder and fresh caches."""
    data = tmp_path / "data"
    (data / "documents").mkdir(parents=True)
    (data / "structured").mkdir()
    (data / "uploads").mkdir()
    var = tmp_path / "var"
    var.mkdir()
    monkeypatch.setenv("DATA_DIR", str(data))
    monkeypatch.setenv("VAR_DIR", str(var))
    monkeypatch.setenv("SOURCES_YAML", str(tmp_path / "sources.yaml"))
    monkeypatch.setenv("PHOENIX_COLLECTOR_ENDPOINT", "")

    from kmu_rag import settings

    settings.get_settings.cache_clear()
    from kmu_rag.ingestion import embeddings, store
    from kmu_rag import llm

    embeddings.set_embedder_factory(lambda kind: FakeEmbeddings())
    store.clear_stores()
    try:
        from kmu_rag.agents import graph

        graph.build_graph.cache_clear()
    except ImportError:
        pass
    yield tmp_path
    embeddings.set_embedder_factory(None)
    llm.set_chat_factory(None)
    store.clear_stores()
    settings.get_settings.cache_clear()


@pytest.fixture
def fake_chat():
    """Usage: chat = fake_chat(["answer", {"relevant": "yes"}])"""
    from kmu_rag import llm

    def install(responses: list | None = None) -> FakeChat:
        chat = FakeChat(responses)
        llm.set_chat_factory(lambda **kwargs: chat)
        return chat

    return install
```

- [ ] **Step 3: Write `tests/test_fakes.py`**

```python
from tests.fakes import FakeChat, FakeEmbeddings


def test_fake_embeddings_deterministic_and_normalized():
    e = FakeEmbeddings()
    a = e.embed_query("Urlaub Regelung")
    assert a == e.embed_query("Urlaub Regelung")
    assert abs(sum(x * x for x in a) - 1.0) < 1e-9
    assert len(a) == 32


def test_fake_chat_returns_queue_in_order():
    chat = FakeChat(["eins", {"x": 1}])
    assert chat.invoke(["p1"]).content == "eins"
    assert chat.invoke(["p2"]).content == '{"x": 1}'
    assert len(chat.calls) == 2
```

(Committed together with Task 4, after the conftest imports resolve.)

---

### Task 4: Settings

**Files:**
- Create: `app/kmu_rag/settings.py`, `tests/test_settings.py`

- [ ] **Step 1: Write the failing test** `tests/test_settings.py`

```python
from pathlib import Path

from kmu_rag.settings import get_settings


def test_defaults_and_env_override(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "llama3.2:1b")
    monkeypatch.setenv("IMAP_PORT", "1143")
    get_settings.cache_clear()
    s = get_settings()
    assert s.llm_model == "llama3.2:1b"
    assert s.imap_port == 1143
    assert s.judge_model == "qwen2.5:7b"
    assert s.embed_model_base == "intfloat/multilingual-e5-base"
    assert isinstance(s.data_dir, Path)
    assert s.mattermost_public_url == "http://localhost:8065"
    assert s.sync_interval_s == 300
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/test_settings.py -q`
Expected: FAIL / error — `ModuleNotFoundError: No module named 'kmu_rag.settings'` (conftest import also fails; that's expected until Task 9 creates the remaining modules — run with `-p no:cacheprovider --noconftest` for this and Tasks 5–8: `uv run pytest tests/test_settings.py -q --noconftest`).

- [ ] **Step 3: Implement** `app/kmu_rag/settings.py`

```python
"""Runtime settings from environment variables (.env supported)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv


def _env(name: str, default: str) -> str:
    value = os.environ.get(name)
    return default if value is None else value


@dataclass(frozen=True)
class Settings:
    ollama_url: str
    llm_model: str
    judge_model: str
    embed_model_base: str
    embed_model_finetuned: str
    reranker_model: str
    data_dir: Path
    var_dir: Path
    sources_yaml: Path
    imap_host: str
    imap_port: int
    imap_user: str
    imap_password: str
    mattermost_url: str
    mattermost_public_url: str
    mattermost_token: str
    mattermost_team: str
    searxng_url: str
    phoenix_endpoint: str
    roundcube_url: str
    sync_interval_s: int


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    load_dotenv(override=False)
    return Settings(
        ollama_url=_env("OLLAMA_URL", "http://localhost:11434"),
        llm_model=_env("LLM_MODEL", "llama3.2:3b"),
        judge_model=_env("JUDGE_MODEL", "qwen2.5:7b"),
        embed_model_base=_env("EMBED_MODEL_BASE", "intfloat/multilingual-e5-base"),
        embed_model_finetuned=_env("EMBED_MODEL_FINETUNED", "models/e5-electric-ft"),
        reranker_model=_env("RERANKER_MODEL", "BAAI/bge-reranker-base"),
        data_dir=Path(_env("DATA_DIR", "data")),
        var_dir=Path(_env("VAR_DIR", "var")),
        sources_yaml=Path(_env("SOURCES_YAML", "sources.yaml")),
        imap_host=_env("IMAP_HOST", "localhost"),
        imap_port=int(_env("IMAP_PORT", "3143")),
        imap_user=_env("IMAP_USER", "wissen@electric-inc.local"),
        imap_password=_env("IMAP_PASSWORD", "wissen"),
        mattermost_url=_env("MATTERMOST_URL", "http://localhost:8065"),
        mattermost_public_url=_env("MATTERMOST_PUBLIC_URL", "http://localhost:8065"),
        mattermost_token=_env("MATTERMOST_TOKEN", ""),
        mattermost_team=_env("MATTERMOST_TEAM", "electric-inc"),
        searxng_url=_env("SEARXNG_URL", "http://localhost:8080"),
        phoenix_endpoint=_env("PHOENIX_COLLECTOR_ENDPOINT", ""),
        roundcube_url=_env("ROUNDCUBE_URL", "http://localhost:8081"),
        sync_interval_s=int(_env("SYNC_INTERVAL_S", "300")),
    )
```

- [ ] **Step 4: Run to verify it passes**

Run: `uv run pytest tests/test_settings.py -q --noconftest`
Expected: `1 passed`.

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/settings.py tests/test_settings.py tests/fakes.py tests/conftest.py tests/test_fakes.py
git commit -m "feat: settings from env + test fakes

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Shared types

**Files:**
- Create: `app/kmu_rag/types.py`, `tests/test_types.py`

- [ ] **Step 1: Write the failing test** `tests/test_types.py`

```python
from kmu_rag.types import ROLES, AnswerResult, Source, SourceItem, Step


def test_roles():
    assert ROLES == ("manager", "user")


def test_hash_depends_on_text_and_roles():
    a = SourceItem("file:a.pdf", "pdf", "A", "Text", ["manager", "user"]).with_hash()
    b = SourceItem("file:a.pdf", "pdf", "A", "Text", ["user", "manager"]).with_hash()
    c = SourceItem("file:a.pdf", "pdf", "A", "Text", ["manager"]).with_hash()
    d = SourceItem("file:a.pdf", "pdf", "A", "Text 2", ["manager", "user"]).with_hash()
    assert a.content_hash == b.content_hash
    assert len({a.content_hash, c.content_hash, d.content_hash}) == 3
    assert len(a.content_hash) == 64


def test_answer_result_to_dict():
    r = AnswerResult(
        id="x", question="q", role="user", config_name="S0", answer="a",
        route="internal", route_reason="r",
        sources=[Source(1, "file:a.pdf", "pdf", "A", None, "snip", ["user"])],
        steps=[Step("retrieve", "3 Dokumente", {"n": 3}, 12)],
        runs=1, gave_up=False, latency_ms=100,
    )
    d = r.to_dict()
    assert d["sources"][0]["source_id"] == "file:a.pdf"
    assert d["steps"][0]["ms"] == 12
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/test_types.py -q --noconftest`
Expected: FAIL — `ModuleNotFoundError: No module named 'kmu_rag.types'`.

- [ ] **Step 3: Implement** `app/kmu_rag/types.py`

```python
"""Shared data types (see 00-index.md 'Shared contracts')."""
from __future__ import annotations

import dataclasses
import hashlib
from dataclasses import dataclass, field
from typing import Literal

ROLES: tuple[str, ...] = ("manager", "user")
SourceType = Literal["pdf", "text", "csv", "sql", "mail", "chat", "web"]


@dataclass
class SourceItem:
    source_id: str
    type: SourceType
    title: str
    text: str
    access_roles: list[str]
    url: str | None = None
    metadata: dict = field(default_factory=dict)
    content_hash: str = ""

    def with_hash(self) -> "SourceItem":
        payload = self.text + "|" + ",".join(sorted(self.access_roles))
        self.content_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        return self


@dataclass
class Step:
    name: str
    detail: str
    data: dict = field(default_factory=dict)
    ms: int = 0


@dataclass
class Source:
    index: int
    source_id: str
    type: SourceType
    title: str
    url: str | None
    snippet: str
    access_roles: list[str]
    entities: dict[str, list[str]] = field(default_factory=dict)
    score: float | None = None


@dataclass
class AnswerResult:
    id: str
    question: str
    role: str
    config_name: str
    answer: str
    route: Literal["internal", "data", "web", "none"]
    route_reason: str
    sources: list[Source]
    steps: list[Step]
    runs: int
    gave_up: bool
    latency_ms: int

    def to_dict(self) -> dict:
        return dataclasses.asdict(self)
```

- [ ] **Step 4: Run to verify it passes**

Run: `uv run pytest tests/test_types.py -q --noconftest`
Expected: `3 passed`.

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/types.py tests/test_types.py
git commit -m "feat: shared types (SourceItem, Step, Source, AnswerResult)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Pipeline config and presets

**Files:**
- Create: `app/kmu_rag/config.py`, `tests/test_config.py`

- [ ] **Step 1: Write the failing test** `tests/test_config.py`

```python
import pytest

from kmu_rag.config import BEST_RETRIEVAL, DEFAULT_PRESET, PRESETS, get_preset


def test_all_presets_present():
    assert set(PRESETS) == {"R0", "R1", "R2", "R3", "R4", "S0", "S1", "S2"}
    assert DEFAULT_PRESET == "S0"  # M5 switches to "S2"


def test_ablation_steps_change_one_flag_each():
    r = [PRESETS[f"R{i}"] for i in range(5)]
    assert (r[0].chunking, r[0].retrieval, r[0].rerank, r[0].embedding) == ("fixed", "dense", False, "base")
    assert r[1].chunking == "structure" and r[1].retrieval == "dense"
    assert r[2].retrieval == "hybrid" and r[2].rerank is False
    assert r[3].rerank is True and r[3].embedding == "base"
    assert r[4].embedding == "finetuned"
    assert all(not p.agents and not p.reflector and not p.web_search for p in r)


def test_s_presets():
    s0, s1, s2 = PRESETS["S0"], PRESETS["S1"], PRESETS["S2"]
    assert s0.source_types == ("pdf",) and s0.index_key() == "fixed-base" and not s0.agents
    best = PRESETS[BEST_RETRIEVAL]
    for s in (s1, s2):
        assert (s.chunking, s.retrieval, s.rerank, s.embedding) == (
            best.chunking, best.retrieval, best.rerank, best.embedding)
        assert s.agents and s.web_search
    assert not s1.reflector and s2.reflector


def test_get_preset_and_names():
    assert get_preset("R2").name == "R2"
    with pytest.raises(KeyError):
        get_preset("X9")
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/test_config.py -q --noconftest`
Expected: FAIL — `ModuleNotFoundError: No module named 'kmu_rag.config'`.

- [ ] **Step 3: Implement** `app/kmu_rag/config.py`

```python
"""Pipeline configuration flags and named ablation presets."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Literal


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
    source_types: tuple[str, ...] | None = None
    k: int = 5
    max_runs: int = 3

    def index_key(self) -> str:
        return f"{self.chunking}-{self.embedding}"


_RETRIEVAL_ONLY = dict(agents=False, reflector=False, web_search=False)

_R = {
    "R0": PipelineConfig("R0", "fixed", "dense", False, "base", **_RETRIEVAL_ONLY),
    "R1": PipelineConfig("R1", "structure", "dense", False, "base", **_RETRIEVAL_ONLY),
    "R2": PipelineConfig("R2", "structure", "hybrid", False, "base", **_RETRIEVAL_ONLY),
    "R3": PipelineConfig("R3", "structure", "hybrid", True, "base", **_RETRIEVAL_ONLY),
    "R4": PipelineConfig("R4", "structure", "hybrid", True, "finetuned", **_RETRIEVAL_ONLY),
}

# M8 may change this to the best measured R preset (and must document why).
BEST_RETRIEVAL: str = "R4"

_best = _R[BEST_RETRIEVAL]

PRESETS: dict[str, PipelineConfig] = {
    **_R,
    # HEAD behaviour: PDF-only, retrieve -> grade -> generate with the old grader loop.
    "S0": PipelineConfig("S0", "fixed", "dense", False, "base", source_types=("pdf",), **_RETRIEVAL_ONLY),
    "S1": replace(_best, name="S1", agents=True, reflector=False, web_search=True),
    "S2": replace(_best, name="S2", agents=True, reflector=True, web_search=True),
}

DEFAULT_PRESET: str = "S0"  # M5 switches this to "S2"


def get_preset(name: str) -> PipelineConfig:
    return PRESETS[name]
```

- [ ] **Step 4: Run to verify it passes**

Run: `uv run pytest tests/test_config.py -q --noconftest`
Expected: `4 passed`.

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/config.py tests/test_config.py
git commit -m "feat: pipeline config with R0-R4 and S0-S2 presets

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: LLM helper

**Files:**
- Create: `app/kmu_rag/llm.py`, `tests/test_llm.py`

- [ ] **Step 1: Write the failing test** `tests/test_llm.py`

```python
from kmu_rag import llm
from tests.fakes import FakeChat


def test_invoke_json_parses_plain_json():
    chat = FakeChat(['{"relevant": "yes"}'])
    assert llm.invoke_json(chat, "sys", "user", {"relevant": "no"}) == {"relevant": "yes"}


def test_invoke_json_extracts_embedded_object():
    chat = FakeChat(['Sure! {"binary_score": "no", "explanation": "x"} done'])
    assert llm.invoke_json(chat, "s", "u", {})["binary_score"] == "no"


def test_invoke_json_falls_back_to_default():
    chat = FakeChat(["not json at all"])
    assert llm.invoke_json(chat, "s", "u", {"answered": "no"}) == {"answered": "no"}


def test_chat_factory_hook():
    fake = FakeChat([])
    llm.set_chat_factory(lambda **kw: fake)
    try:
        assert llm.get_chat(json_mode=True) is fake
    finally:
        llm.set_chat_factory(None)
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/test_llm.py -q --noconftest`
Expected: FAIL — `ImportError: cannot import name 'llm'`.

- [ ] **Step 3: Implement** `app/kmu_rag/llm.py`

```python
"""Local LLM access (Ollama only - no cloud models)."""
from __future__ import annotations

import json
import re
from typing import Callable

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from kmu_rag.settings import get_settings

_factory: Callable[..., BaseChatModel] | None = None


def set_chat_factory(factory: Callable[..., BaseChatModel] | None) -> None:
    global _factory
    _factory = factory


def get_chat(json_mode: bool = False, model: str | None = None, temperature: float = 0.0) -> BaseChatModel:
    if _factory is not None:
        return _factory(json_mode=json_mode, model=model, temperature=temperature)
    from langchain_ollama import ChatOllama

    s = get_settings()
    kwargs = {"format": "json"} if json_mode else {}
    return ChatOllama(model=model or s.llm_model, base_url=s.ollama_url, temperature=temperature, **kwargs)


def _parse(content: str) -> dict | None:
    try:
        value = json.loads(content)
        return value if isinstance(value, dict) else None
    except (json.JSONDecodeError, TypeError):
        pass
    match = re.search(r"\{.*\}", content or "", re.DOTALL)
    if match:
        try:
            value = json.loads(match.group(0))
            return value if isinstance(value, dict) else None
        except json.JSONDecodeError:
            return None
    return None


def invoke_json(chat: BaseChatModel, system: str, user: str, default: dict) -> dict:
    message = chat.invoke([SystemMessage(content=system), HumanMessage(content=user)])
    parsed = _parse(getattr(message, "content", ""))
    return parsed if parsed is not None else dict(default)
```

- [ ] **Step 4: Run to verify it passes**

Run: `uv run pytest tests/test_llm.py -q --noconftest`
Expected: `4 passed`.

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/llm.py tests/test_llm.py
git commit -m "feat: local Ollama chat factory and robust JSON invoke

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: Access policy

**Files:**
- Create: `app/kmu_rag/access.py`, `sources.yaml`, `tests/test_access.py`

- [ ] **Step 1: Write the failing test** `tests/test_access.py`

```python
import json

from kmu_rag.access import AccessPolicy
from kmu_rag.settings import get_settings


def test_rules_first_match_and_default():
    p = AccessPolicy(
        default=["manager", "user"],
        rules=[("mail:Management/*", ["manager"]), ("mail:*", ["manager", "user"])],
    )
    assert p.roles_for("mail:Management/t1") == ["manager"]
    assert p.roles_for("mail:INBOX/t2") == ["manager", "user"]
    assert p.roles_for("file:x.pdf") == ["manager", "user"]
    assert p.allows("manager", "mail:Management/t1")
    assert not p.allows("user", "mail:Management/t1")


def test_overrides_win():
    p = AccessPolicy(rules=[("file:*", ["user"])], overrides={"file:geheim.pdf": ["manager"]})
    assert p.roles_for("file:geheim.pdf") == ["manager"]


def test_load_from_yaml_and_uploads(tmp_path):
    s = get_settings()
    s.sources_yaml.write_text(
        "default: [manager, user]\nrules:\n  - match: \"file:Report_25.pdf\"\n    roles: [manager]\n"
    )
    (s.var_dir / "uploads.json").write_text(json.dumps({"file:neu.pdf": ["manager"]}))
    p = AccessPolicy.load()
    assert p.roles_for("file:Report_25.pdf") == ["manager"]
    assert p.roles_for("file:neu.pdf") == ["manager"]
    assert p.roles_for("file:other.pdf") == ["manager", "user"]


def test_missing_yaml_means_everyone():
    p = AccessPolicy.load()
    assert p.roles_for("anything") == ["manager", "user"]
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/test_access.py -q --noconftest`
Expected: FAIL — `ModuleNotFoundError: No module named 'kmu_rag.access'`. (Without conftest the env isolation is missing; the YAML test will be re-run with conftest in Task 9.)

- [ ] **Step 3: Implement** `app/kmu_rag/access.py`

```python
"""Metadata-based RBAC: which roles may see which source."""
from __future__ import annotations

import fnmatch
import json
from pathlib import Path

import yaml

from kmu_rag.settings import get_settings
from kmu_rag.types import ROLES


class AccessPolicy:
    def __init__(
        self,
        default: list[str] | None = None,
        rules: list[tuple[str, list[str]]] | None = None,
        overrides: dict[str, list[str]] | None = None,
    ):
        self.default = list(default or ROLES)
        self.rules = list(rules or [])
        self.overrides = dict(overrides or {})

    @classmethod
    def load(cls, path: Path | None = None) -> "AccessPolicy":
        s = get_settings()
        path = Path(path or s.sources_yaml)
        data = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}
        data = data or {}
        rules = [(r["match"], list(r["roles"])) for r in data.get("rules", [])]
        overrides_path = s.var_dir / "uploads.json"
        overrides = json.loads(overrides_path.read_text(encoding="utf-8")) if overrides_path.exists() else {}
        return cls(data.get("default"), rules, overrides)

    def roles_for(self, source_id: str) -> list[str]:
        if source_id in self.overrides:
            return list(self.overrides[source_id])
        for pattern, roles in self.rules:
            if fnmatch.fnmatchcase(source_id, pattern):
                return list(roles)
        return list(self.default)

    def allows(self, role: str, source_id: str) -> bool:
        return role in self.roles_for(source_id)
```

- [ ] **Step 4: Write `sources.yaml`** (M2 adds the remaining manager-only rules)

```yaml
# Role-based access rules. First matching rule wins; otherwise `default`.
# Uploads can override per source in var/uploads.json.
default: [manager, user]
rules:
  - match: "file:Report_25.pdf"
    roles: [manager]
```

- [ ] **Step 5: Run to verify it passes**

Run: `uv run pytest tests/test_access.py -q --noconftest -k "not load_from_yaml and not missing_yaml"`
Expected: `2 passed, 2 deselected`.

- [ ] **Step 6: Commit**

```bash
git add app/kmu_rag/access.py sources.yaml tests/test_access.py
git commit -m "feat: metadata-based access policy (sources.yaml + upload overrides)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9: Embeddings and index store

**Files:**
- Create: `app/kmu_rag/ingestion/__init__.py`, `app/kmu_rag/ingestion/embeddings.py`, `app/kmu_rag/ingestion/store.py`, `tests/ingestion/__init__.py`, `tests/ingestion/test_embeddings.py`, `tests/ingestion/test_store.py`

- [ ] **Step 1: Write the failing tests**

`tests/ingestion/__init__.py`: empty.

`tests/ingestion/test_embeddings.py`:
```python
from langchain_core.embeddings import Embeddings

from kmu_rag.ingestion.embeddings import E5Embeddings


class Recorder(Embeddings):
    def __init__(self):
        self.seen = []

    def embed_documents(self, texts):
        self.seen.extend(texts)
        return [[0.0] for _ in texts]

    def embed_query(self, text):
        self.seen.append(text)
        return [0.0]


def test_e5_prefixes():
    r = Recorder()
    e = E5Embeddings(r)
    e.embed_documents(["Urlaub"])
    e.embed_query("Wie viele Urlaubstage?")
    assert r.seen == ["passage: Urlaub", "query: Wie viele Urlaubstage?"]
```

`tests/ingestion/test_store.py`:
```python
from langchain_core.documents import Document

from kmu_rag.ingestion.store import IndexStore, get_store
from tests.fakes import FakeEmbeddings


def _doc(sid, i, text, roles=("manager", "user")):
    return Document(page_content=text, metadata={
        "source_id": sid, "source_type": "pdf", "title": sid, "url": None,
        "access_roles": list(roles), "chunk_id": f"{sid}#{i}", "heading_path": "",
        "entities": {}, "page": None,
    })


def test_add_search_delete_persist(tmp_path):
    store = IndexStore("fixed-base", FakeEmbeddings(), tmp_path / "index")
    assert store.is_empty()
    ids = store.add([
        _doc("file:hr.pdf", 0, "Urlaub zwanzig Tage pro Jahr"),
        _doc("file:hr.pdf", 1, "Krankenstand zehn Tage"),
        _doc("file:it.pdf", 0, "VPN Zugang beantragen"),
    ])
    assert ids == ["file:hr.pdf#0", "file:hr.pdf#1", "file:it.pdf#0"]
    top_doc, score = store.dense_search("Urlaub Tage", k=1)[0]
    assert top_doc.metadata["chunk_id"] == "file:hr.pdf#0"
    assert isinstance(score, float)
    assert store.delete_source("file:hr.pdf") == 2
    assert [d.metadata["chunk_id"] for d in store.all_docs()] == ["file:it.pdf#0"]
    store.save()

    reloaded = IndexStore("fixed-base", FakeEmbeddings(), tmp_path / "index")
    assert [d.metadata["chunk_id"] for d in reloaded.all_docs()] == ["file:it.pdf#0"]


def test_delete_everything_leaves_empty_store(tmp_path):
    store = IndexStore("fixed-base", FakeEmbeddings(), tmp_path / "index")
    store.add([_doc("file:a.pdf", 0, "eins")])
    store.delete_source("file:a.pdf")
    assert store.is_empty()
    assert store.dense_search("eins", 3) == []


def test_get_store_is_cached():
    assert get_store("fixed-base") is get_store("fixed-base")
    assert get_store("fixed-base").path.name == "fixed-base"
```

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/ingestion -q`
Expected: errors — `ModuleNotFoundError: No module named 'kmu_rag.ingestion'`.

- [ ] **Step 3: Implement** `app/kmu_rag/ingestion/__init__.py`

```python
"""Ingestion: connectors -> chunks -> embeddings -> FAISS index."""
```

- [ ] **Step 4: Implement** `app/kmu_rag/ingestion/embeddings.py`

```python
"""Embedding models (multilingual-e5, optionally fine-tuned)."""
from __future__ import annotations

from pathlib import Path
from typing import Callable, Literal

from langchain_core.embeddings import Embeddings

from kmu_rag.settings import get_settings

_factory: Callable[[str], Embeddings] | None = None
_cache: dict[str, Embeddings] = {}


class E5Embeddings(Embeddings):
    """e5 models expect 'query: ' / 'passage: ' prefixes."""

    def __init__(self, inner: Embeddings):
        self.inner = inner

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self.inner.embed_documents([f"passage: {t}" for t in texts])

    def embed_query(self, text: str) -> list[float]:
        return self.inner.embed_query(f"query: {text}")


def set_embedder_factory(factory: Callable[[str], Embeddings] | None) -> None:
    global _factory
    _factory = factory
    _cache.clear()


def finetuned_available() -> bool:
    return _factory is not None or Path(get_settings().embed_model_finetuned).exists()


def get_embedder(kind: Literal["base", "finetuned"]) -> Embeddings:
    if _factory is not None:
        return _factory(kind)
    if kind not in _cache:
        from langchain_huggingface import HuggingFaceEmbeddings

        s = get_settings()
        name = s.embed_model_base if kind == "base" else s.embed_model_finetuned
        if kind == "finetuned" and not Path(name).exists():
            raise FileNotFoundError(f"Fine-tuned embedding model missing: {name} (run `make finetune`)")
        inner = HuggingFaceEmbeddings(model_name=name, encode_kwargs={"normalize_embeddings": True})
        _cache[kind] = E5Embeddings(inner)
    return _cache[kind]
```

- [ ] **Step 5: Implement** `app/kmu_rag/ingestion/store.py`

```python
"""FAISS index per (chunking, embedding) combination, with per-source deletion."""
from __future__ import annotations

from pathlib import Path

from langchain_community.vectorstores import FAISS
from langchain_community.vectorstores.utils import DistanceStrategy
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from kmu_rag.ingestion.embeddings import get_embedder
from kmu_rag.settings import get_settings

_STRATEGY = DistanceStrategy.MAX_INNER_PRODUCT  # embeddings are L2-normalized -> cosine


class IndexStore:
    def __init__(self, index_key: str, embedder: Embeddings, root: Path):
        self.index_key = index_key
        self.embedder = embedder
        self.path = Path(root) / index_key
        self._faiss: FAISS | None = None
        if (self.path / "index.faiss").exists():
            self._faiss = FAISS.load_local(
                str(self.path), embedder, allow_dangerous_deserialization=True, distance_strategy=_STRATEGY
            )

    def add(self, docs: list[Document]) -> list[str]:
        if not docs:
            return []
        ids = [d.metadata["chunk_id"] for d in docs]
        if self._faiss is None:
            self._faiss = FAISS.from_documents(docs, self.embedder, ids=ids, distance_strategy=_STRATEGY)
        else:
            self._faiss.add_documents(docs, ids=ids)
        return ids

    def delete_source(self, source_id: str) -> int:
        if self._faiss is None:
            return 0
        ids = [
            doc_id for doc_id, doc in self._faiss.docstore._dict.items()
            if doc.metadata.get("source_id") == source_id
        ]
        if ids:
            self._faiss.delete(ids)
        return len(ids)

    def all_docs(self) -> list[Document]:
        if self._faiss is None:
            return []
        return list(self._faiss.docstore._dict.values())

    def is_empty(self) -> bool:
        return self._faiss is None or self._faiss.index.ntotal == 0

    def dense_search(self, query: str, k: int) -> list[tuple[Document, float]]:
        if self.is_empty():
            return []
        k = min(k, self._faiss.index.ntotal)
        return [(d, float(s)) for d, s in self._faiss.similarity_search_with_score(query, k=k)]

    def save(self) -> None:
        self.path.mkdir(parents=True, exist_ok=True)
        if self._faiss is not None:
            self._faiss.save_local(str(self.path))


_STORES: dict[str, IndexStore] = {}


def get_store(index_key: str) -> IndexStore:
    if index_key not in _STORES:
        kind = index_key.split("-", 1)[1]
        _STORES[index_key] = IndexStore(index_key, get_embedder(kind), get_settings().var_dir / "index")
    return _STORES[index_key]


def set_store(index_key: str, store: IndexStore) -> None:
    _STORES[index_key] = store


def clear_stores() -> None:
    _STORES.clear()
```

- [ ] **Step 6: Run the whole suite (with conftest)**

From here on the conftest works: it needs `kmu_rag.settings`, `kmu_rag.llm`, `kmu_rag.ingestion.embeddings` and `kmu_rag.ingestion.store`, which all exist now (`kmu_rag.agents.graph` is imported inside `try/except ImportError`). Drop `--noconftest` from now on.

Run: `uv run pytest -q`
Expected: all tests from Tasks 1–9 pass (the YAML tests in `test_access.py` now run isolated): about `19 passed`.

- [ ] **Step 7: Commit**

```bash
git add app/kmu_rag/ingestion tests/ingestion
git commit -m "feat: e5 embeddings wrapper and FAISS index store with per-source delete

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10: Connector protocol and file connector

**Files:**
- Create: `app/kmu_rag/connectors/__init__.py`, `app/kmu_rag/connectors/base.py`, `app/kmu_rag/connectors/files.py`, `tests/connectors/__init__.py`, `tests/connectors/test_files.py`

- [ ] **Step 1: Write the failing test**

`tests/connectors/__init__.py`: empty.

`tests/connectors/test_files.py`:
```python
import fitz  # pymupdf
from docx import Document as Docx

from kmu_rag.access import AccessPolicy
from kmu_rag.connectors.files import FileConnector
from kmu_rag.settings import get_settings


def _make_pdf(path, lines):
    pdf = fitz.open()
    page = pdf.new_page()
    y = 72
    for line in lines:
        page.insert_text((72, y), line, fontsize=11)
        y += 18
    pdf.save(path)


def test_reads_pdf_txt_md_docx_and_uploads():
    s = get_settings()
    docs, uploads = s.data_dir / "documents", s.data_dir / "uploads"
    _make_pdf(docs / "Report_25.pdf", ["Annual Report", "Revenue 120 million"])
    (docs / "notes.txt").write_text("Plain notes", encoding="utf-8")
    (docs / "readme.md").write_text("# Titel\nInhalt", encoding="utf-8")
    d = Docx()
    d.add_paragraph("Word Inhalt")
    d.save(uploads / "upload.docx")
    (docs / "ignored.csv").write_text("a,b\n1,2", encoding="utf-8")

    policy = AccessPolicy(rules=[("file:Report_25.pdf", ["manager"])])
    conn = FileConnector(docs, uploads, policy)
    items = {i.source_id: i for i in conn.fetch()}

    assert set(items) == {"file:Report_25.pdf", "file:notes.txt", "file:readme.md", "file:upload.docx"}
    pdf = items["file:Report_25.pdf"]
    assert pdf.type == "pdf" and "Revenue 120 million" in pdf.text
    assert pdf.access_roles == ["manager"]
    assert pdf.title == "Report_25"
    assert len(pdf.content_hash) == 64
    assert items["file:upload.docx"].metadata["uploaded"] is True
    assert "Word Inhalt" in items["file:upload.docx"].text
    assert items["file:notes.txt"].type == "text"
    assert conn.prefix == "file:" and conn.last_ok
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/connectors/test_files.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'kmu_rag.connectors'`.

- [ ] **Step 3: Implement** `app/kmu_rag/connectors/__init__.py`

```python
"""Source connectors: each turns one kind of company data into SourceItems."""
```

- [ ] **Step 4: Implement** `app/kmu_rag/connectors/base.py`

```python
"""Connector protocol and the default connector set."""
from __future__ import annotations

from typing import Protocol

from kmu_rag.access import AccessPolicy
from kmu_rag.settings import Settings
from kmu_rag.types import SourceItem


class Connector(Protocol):
    name: str
    prefix: str          # source_id prefix this connector owns, e.g. "mail:"
    last_ok: bool        # False after a failed fetch (sync then keeps old chunks)

    def fetch(self) -> list[SourceItem]: ...


def default_connectors(settings: Settings, policy: AccessPolicy) -> list[Connector]:
    from kmu_rag.connectors.files import FileConnector

    data = settings.data_dir
    return [FileConnector(data / "documents", data / "uploads", policy)]
```

- [ ] **Step 5: Implement** `app/kmu_rag/connectors/files.py`

```python
"""Documents from data/documents and data/uploads (PDF, TXT, MD, DOCX)."""
from __future__ import annotations

import logging
from pathlib import Path

from kmu_rag.access import AccessPolicy
from kmu_rag.types import SourceItem

log = logging.getLogger(__name__)
SUFFIXES = {".pdf": "pdf", ".txt": "text", ".md": "text", ".docx": "text"}


def read_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        import pymupdf4llm

        return pymupdf4llm.to_markdown(str(path), show_progress=False)
    if suffix == ".docx":
        from docx import Document

        return "\n\n".join(p.text for p in Document(str(path)).paragraphs if p.text.strip())
    return path.read_text(encoding="utf-8", errors="replace")


def file_item(path: Path, policy: AccessPolicy, uploaded: bool) -> SourceItem:
    source_id = f"file:{path.name}"
    return SourceItem(
        source_id=source_id,
        type=SUFFIXES[path.suffix.lower()],
        title=path.stem,
        text=read_text(path),
        access_roles=policy.roles_for(source_id),
        url=None,
        metadata={"path": str(path), "uploaded": uploaded},
    ).with_hash()


class FileConnector:
    name = "files"
    prefix = "file:"

    def __init__(self, documents_dir: Path, uploads_dir: Path, policy: AccessPolicy):
        self.dirs = [(Path(documents_dir), False), (Path(uploads_dir), True)]
        self.policy = policy
        self.last_ok = True

    def fetch(self) -> list[SourceItem]:
        items: list[SourceItem] = []
        for directory, uploaded in self.dirs:
            if not directory.exists():
                continue
            for path in sorted(directory.iterdir()):
                if not path.is_file() or path.suffix.lower() not in SUFFIXES:
                    continue
                try:
                    items.append(file_item(path, self.policy, uploaded))
                except Exception as exc:  # one broken file must not stop the sync
                    log.warning("Skipping %s: %s", path, exc)
        self.last_ok = True
        return items
```

- [ ] **Step 6: Run to verify it passes**

Run: `uv run pytest tests/connectors/test_files.py -q`
Expected: `1 passed`.

- [ ] **Step 7: Commit**

```bash
git add app/kmu_rag/connectors tests/connectors
git commit -m "feat: connector protocol and file connector (pdf/txt/md/docx)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 11: Fixed chunking

**Files:**
- Create: `app/kmu_rag/ingestion/chunking.py`, `tests/ingestion/test_chunking.py`

- [ ] **Step 1: Write the failing test** `tests/ingestion/test_chunking.py`

```python
import pytest

from kmu_rag.ingestion.chunking import chunk_item
from kmu_rag.types import SourceItem

META_KEYS = {"source_id", "source_type", "title", "url", "access_roles", "chunk_id",
             "heading_path", "entities", "page"}


def _item(text):
    return SourceItem("file:hr.pdf", "pdf", "HR", text, ["manager"], url=None).with_hash()


def test_fixed_chunks_have_metadata_contract():
    text = " ".join(f"Satz{i} über Urlaub und Krankenstand." for i in range(200))
    docs = chunk_item(_item(text), "fixed")
    assert len(docs) > 1
    assert all(len(d.page_content) <= 512 for d in docs)
    assert [d.metadata["chunk_id"] for d in docs[:2]] == ["file:hr.pdf#0", "file:hr.pdf#1"]
    for d in docs:
        assert set(d.metadata) == META_KEYS
        assert d.metadata["access_roles"] == ["manager"]
        assert d.metadata["source_type"] == "pdf"
        assert d.metadata["heading_path"] == ""
        assert d.metadata["entities"] == {}


def test_empty_text_gives_no_chunks():
    assert chunk_item(_item("   "), "fixed") == []


def test_unknown_mode():
    with pytest.raises(ValueError):
        chunk_item(_item("x"), "magic")
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/ingestion/test_chunking.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'kmu_rag.ingestion.chunking'`.

- [ ] **Step 3: Implement** `app/kmu_rag/ingestion/chunking.py`

```python
"""Chunking strategies. `fixed` = HEAD baseline; `structure` arrives in M3."""
from __future__ import annotations

from typing import Literal

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from kmu_rag.types import SourceItem

FIXED_CHUNK_SIZE = 512   # characters, identical to the Zwischenbericht prototype
FIXED_OVERLAP = 128


def make_doc(item: SourceItem, index: int, text: str, heading_path: str = "", page: int | None = None) -> Document:
    return Document(
        page_content=text,
        metadata={
            "source_id": item.source_id,
            "source_type": item.type,
            "title": item.title,
            "url": item.url,
            "access_roles": list(item.access_roles),
            "chunk_id": f"{item.source_id}#{index}",
            "heading_path": heading_path,
            "entities": {},
            "page": page,
        },
    )


def chunk_fixed(item: SourceItem) -> list[Document]:
    splitter = RecursiveCharacterTextSplitter(chunk_size=FIXED_CHUNK_SIZE, chunk_overlap=FIXED_OVERLAP)
    parts = [p for p in splitter.split_text(item.text) if p.strip()]
    return [make_doc(item, i, p) for i, p in enumerate(parts)]


def chunk_item(item: SourceItem, mode: Literal["fixed", "structure"]) -> list[Document]:
    if mode == "fixed":
        return chunk_fixed(item)
    raise ValueError(f"Unknown chunking mode: {mode}")
```

- [ ] **Step 4: Run to verify it passes**

Run: `uv run pytest tests/ingestion/test_chunking.py -q`
Expected: `3 passed`.

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/ingestion/chunking.py tests/ingestion/test_chunking.py
git commit -m "feat: fixed chunking baseline with metadata contract

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 12: Manifest

**Files:**
- Create: `app/kmu_rag/ingestion/manifest.py`, `tests/ingestion/test_manifest.py`

- [ ] **Step 1: Write the failing test** `tests/ingestion/test_manifest.py`

```python
from kmu_rag.ingestion.manifest import Manifest
from kmu_rag.types import SourceItem


def _item(sid, text):
    return SourceItem(sid, "pdf", sid, text, ["user"]).with_hash()


def test_diff_new_changed_removed_and_persist(tmp_path):
    path = tmp_path / "manifest.json"
    m = Manifest(path)
    a, b = _item("file:a", "A"), _item("file:b", "B")
    d = m.diff([a, b])
    assert [i.source_id for i in d.new] == ["file:a", "file:b"] and not d.changed and not d.removed
    m.record(a, ["file:a#0"])
    m.record(b, ["file:b#0"])
    m.save()

    m2 = Manifest(path)
    d2 = m2.diff([_item("file:a", "A changed"), _item("file:c", "C")])
    assert [i.source_id for i in d2.new] == ["file:c"]
    assert [i.source_id for i in d2.changed] == ["file:a"]
    assert d2.removed == ["file:b"]
    m2.forget("file:b")
    assert "file:b" not in m2.entries


def test_keep_prefixes_protects_unreachable_sources(tmp_path):
    m = Manifest(tmp_path / "m.json")
    m.record(_item("mail:INBOX/t1", "x"), ["mail:INBOX/t1#0"])
    m.record(_item("file:a", "y"), ["file:a#0"])
    d = m.diff([], keep_prefixes=["mail:"])
    assert d.removed == ["file:a"]
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/ingestion/test_manifest.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Implement** `app/kmu_rag/ingestion/manifest.py`

```python
"""Manifest: which source version is indexed with which chunk ids."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from kmu_rag.types import SourceItem


@dataclass
class SyncDiff:
    new: list[SourceItem] = field(default_factory=list)
    changed: list[SourceItem] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)


class Manifest:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.entries: dict[str, dict] = (
            json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}
        )

    def diff(self, items: list[SourceItem], keep_prefixes: Iterable[str] = ()) -> SyncDiff:
        keep = tuple(keep_prefixes)
        result = SyncDiff()
        seen = set()
        for item in items:
            seen.add(item.source_id)
            entry = self.entries.get(item.source_id)
            if entry is None:
                result.new.append(item)
            elif entry["content_hash"] != item.content_hash:
                result.changed.append(item)
        result.removed = sorted(
            sid for sid in self.entries if sid not in seen and not (keep and sid.startswith(keep))
        )
        return result

    def record(self, item: SourceItem, chunk_ids: list[str]) -> None:
        self.entries[item.source_id] = {
            "content_hash": item.content_hash,
            "chunk_ids": list(chunk_ids),
            "access_roles": list(item.access_roles),
            "title": item.title,
            "type": item.type,
            "indexed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }

    def forget(self, source_id: str) -> None:
        self.entries.pop(source_id, None)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.entries, indent=2, ensure_ascii=False), encoding="utf-8")
```

- [ ] **Step 4: Run to verify it passes**

Run: `uv run pytest tests/ingestion/test_manifest.py -q`
Expected: `2 passed`.

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/ingestion/manifest.py tests/ingestion/test_manifest.py
git commit -m "feat: index manifest with new/changed/removed diff

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 13: Incremental sync + CLI

**Files:**
- Create: `app/kmu_rag/ingestion/sync.py`, `tests/ingestion/test_sync.py`

- [ ] **Step 1: Write the failing test** `tests/ingestion/test_sync.py`

```python
from kmu_rag.ingestion import sync
from kmu_rag.ingestion.store import get_store
from kmu_rag.types import SourceItem


class StaticConnector:
    name = "static"
    prefix = "file:"

    def __init__(self, items, ok=True):
        self.items, self.ok, self.last_ok = items, ok, True

    def fetch(self):
        self.last_ok = self.ok
        if not self.ok:
            return []
        return [SourceItem(sid, "pdf", sid, text, ["manager", "user"]).with_hash() for sid, text in self.items]


def _ids(key):
    return sorted({d.metadata["source_id"] for d in get_store(key).all_docs()})


def test_sync_adds_updates_removes():
    c = StaticConnector([("file:a", "Urlaub zwanzig Tage"), ("file:b", "VPN Zugang")])
    r1 = sync.sync_index("fixed-base", [c])
    assert sorted(r1.added) == ["file:a", "file:b"] and r1.chunks == 2
    assert _ids("fixed-base") == ["file:a", "file:b"]

    c.items = [("file:a", "Urlaub fünfundzwanzig Tage"), ("file:c", "Neues Dokument")]
    r2 = sync.sync_index("fixed-base", [c])
    assert r2.added == ["file:c"] and r2.updated == ["file:a"] and r2.removed == ["file:b"]
    assert _ids("fixed-base") == ["file:a", "file:c"]
    texts = [d.page_content for d in get_store("fixed-base").all_docs()]
    assert "Urlaub fünfundzwanzig Tage" in texts and "Urlaub zwanzig Tage" not in texts

    r3 = sync.sync_index("fixed-base", [c])
    assert (r3.added, r3.updated, r3.removed) == ([], [], [])


def test_failed_connector_keeps_its_sources():
    c = StaticConnector([("file:a", "x")])
    sync.sync_index("fixed-base", [c])
    c.ok = False
    r = sync.sync_index("fixed-base", [c])
    assert r.removed == []
    assert _ids("fixed-base") == ["file:a"]


def test_available_index_keys_lists_preset_indexes():
    assert sync.available_index_keys() == ["fixed-base", "structure-base", "structure-finetuned"]
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/ingestion/test_sync.py -q`
Expected: FAIL — `ImportError: cannot import name 'sync'`.

- [ ] **Step 3: Implement** `app/kmu_rag/ingestion/sync.py`

```python
"""Incremental synchronisation: connectors -> manifest diff -> index updates."""
from __future__ import annotations

import argparse
import logging
import time
from dataclasses import dataclass, field
from typing import Iterable

from kmu_rag.access import AccessPolicy
from kmu_rag.config import PRESETS
from kmu_rag.connectors.base import Connector, default_connectors
from kmu_rag.ingestion import embeddings
from kmu_rag.ingestion.chunking import chunk_item
from kmu_rag.ingestion.manifest import Manifest
from kmu_rag.ingestion.store import get_store
from kmu_rag.settings import get_settings
from kmu_rag.types import SourceItem

log = logging.getLogger(__name__)


@dataclass
class SyncReport:
    index_key: str
    added: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    chunks: int = 0
    ms: int = 0

    def summary(self) -> str:
        return (f"{self.index_key}: +{len(self.added)} ~{len(self.updated)} -{len(self.removed)} "
                f"({self.chunks} chunks, {self.ms} ms)")


def fetch_all(connectors: list[Connector]) -> tuple[list[SourceItem], list[str]]:
    items: dict[str, SourceItem] = {}
    failed: list[str] = []
    for connector in connectors:
        try:
            fetched = connector.fetch()
        except Exception as exc:
            log.warning("Connector %s failed: %s", connector.name, exc)
            connector.last_ok = False
            fetched = []
        if not connector.last_ok:
            failed.append(connector.prefix)
        for item in fetched:
            items[item.source_id] = item
    return list(items.values()), failed


def _connectors() -> list[Connector]:
    return default_connectors(get_settings(), AccessPolicy.load())


def _prepare(docs):
    """Hook for chunk post-processing (M3 adds NER enrichment)."""
    return docs


def sync_index(
    index_key: str,
    connectors: list[Connector] | None = None,
    items: list[SourceItem] | None = None,
    failed_prefixes: Iterable[str] = (),
) -> SyncReport:
    start = time.perf_counter()
    if items is None:
        items, failed_prefixes = fetch_all(connectors if connectors is not None else _connectors())
    store = get_store(index_key)
    manifest = Manifest(store.path / "manifest.json")
    diff = manifest.diff(items, keep_prefixes=failed_prefixes)
    chunking = index_key.split("-", 1)[0]
    report = SyncReport(index_key)

    for source_id in diff.removed:
        store.delete_source(source_id)
        manifest.forget(source_id)
        report.removed.append(source_id)
    for item in diff.changed:
        store.delete_source(item.source_id)
    for item in diff.new + diff.changed:
        docs = _prepare(chunk_item(item, chunking))
        ids = store.add(docs)
        manifest.record(item, ids)
        report.chunks += len(ids)
        (report.updated if item in diff.changed else report.added).append(item.source_id)

    store.save()
    manifest.save()
    report.ms = int((time.perf_counter() - start) * 1000)
    return report


def available_index_keys() -> list[str]:
    keys = sorted({p.index_key() for p in PRESETS.values()})
    return [k for k in keys if not k.endswith("-finetuned") or embeddings.finetuned_available()]


def sync_all_indexes(keys: Iterable[str] | None = None) -> list[SyncReport]:
    keys = list(keys) if keys is not None else available_index_keys()
    items, failed = fetch_all(_connectors())
    return [sync_index(k, items=items, failed_prefixes=failed) for k in keys]


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description="Synchronise sources into the FAISS indexes")
    parser.add_argument("--index", action="append", help="index key, e.g. fixed-base (repeatable)")
    args = parser.parse_args()
    for report in sync_all_indexes(args.index):
        print(report.summary())


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run to verify it passes**

Run: `uv run pytest tests/ingestion/test_sync.py -q`
Expected: `3 passed`.

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/ingestion/sync.py tests/ingestion/test_sync.py
git commit -m "feat: incremental index sync with CLI

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 14: Dense retrieval with RBAC pre-filter

**Files:**
- Create: `app/kmu_rag/retrieval/__init__.py`, `tests/retrieval/__init__.py`, `tests/retrieval/test_retrieve.py`

- [ ] **Step 1: Write the failing test**

`tests/retrieval/__init__.py`: empty.

`tests/retrieval/test_retrieve.py`:
```python
from dataclasses import replace

from langchain_core.documents import Document

from kmu_rag.config import get_preset
from kmu_rag.ingestion.store import get_store
from kmu_rag.retrieval import retrieve


def _doc(sid, i, text, roles, stype="pdf"):
    return Document(page_content=text, metadata={
        "source_id": sid, "source_type": stype, "title": sid, "url": None, "access_roles": roles,
        "chunk_id": f"{sid}#{i}", "heading_path": "", "entities": {}, "page": None})


def _fill():
    get_store("fixed-base").add([
        _doc("file:report.pdf", 0, "Umsatz 2025 betrug 120 Millionen", ["manager"]),
        _doc("file:report.pdf", 1, "Umsatz Prognose 2026", ["manager"]),
        _doc("file:public.pdf", 0, "Umsatz Ziele allgemein", ["manager", "user"]),
        _doc("mail:INBOX/t1", 0, "Umsatz Mail an alle", ["manager", "user"], "mail"),
    ])


def test_user_never_sees_manager_only_chunks():
    _fill()
    cfg = replace(get_preset("R0"), k=5)
    docs = retrieve("Umsatz 2025", "user", cfg)
    assert docs and all("user" in d.metadata["access_roles"] for d in docs)
    assert all("score" in d.metadata for d in docs)


def test_manager_gets_top_hit():
    _fill()
    docs = retrieve("Umsatz 2025 120 Millionen", "manager", get_preset("R0"))
    assert docs[0].metadata["chunk_id"] == "file:report.pdf#0"


def test_source_type_filter_s0_pdf_only():
    _fill()
    docs = retrieve("Umsatz Mail", "user", get_preset("S0"))
    assert docs and all(d.metadata["source_type"] == "pdf" for d in docs)


def test_empty_store_returns_empty():
    assert retrieve("x", "user", get_preset("R0")) == []
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/retrieval -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'kmu_rag.retrieval'`.

- [ ] **Step 3: Implement** `app/kmu_rag/retrieval/__init__.py`

```python
"""Retrieval entry point. M1: dense + RBAC/source-type pre-filter. M4 adds hybrid + rerank."""
from __future__ import annotations

from langchain_core.documents import Document

from kmu_rag.config import PipelineConfig
from kmu_rag.ingestion.store import IndexStore, get_store

CANDIDATE_FACTOR = 8


def allowed(doc: Document, role: str, config: PipelineConfig) -> bool:
    if role not in doc.metadata.get("access_roles", []):
        return False
    if config.source_types and doc.metadata.get("source_type") not in config.source_types:
        return False
    return True


def with_score(doc: Document, score: float) -> Document:
    return Document(page_content=doc.page_content, metadata={**doc.metadata, "score": float(score)})


def retrieve(question: str, role: str, config: PipelineConfig, store: IndexStore | None = None) -> list[Document]:
    store = store or get_store(config.index_key())
    if store.is_empty():
        return []
    hits = store.dense_search(question, k=config.k * CANDIDATE_FACTOR)
    result: list[Document] = []
    for doc, score in hits:
        if allowed(doc, role, config):
            result.append(with_score(doc, score))
        if len(result) >= config.k:
            break
    return result
```

- [ ] **Step 4: Run to verify it passes**

Run: `uv run pytest tests/retrieval -q`
Expected: `4 passed`.

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/retrieval tests/retrieval
git commit -m "feat: dense retrieval with RBAC pre-filter before top-k

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 15: Single-agent graph (S0 = HEAD behaviour)

**Files:**
- Create: `app/kmu_rag/agents/__init__.py`, `app/kmu_rag/agents/state.py`, `app/kmu_rag/agents/prompts.py`, `app/kmu_rag/agents/single.py`, `app/kmu_rag/agents/graph.py`, `tests/agents/__init__.py`, `tests/agents/test_single.py`

- [ ] **Step 1: Write the failing test**

`tests/agents/__init__.py`: empty.

`tests/agents/test_single.py`:
```python
from langchain_core.documents import Document

from kmu_rag.agents.graph import build_graph
from kmu_rag.config import get_preset
from kmu_rag.ingestion.store import get_store


def _fill():
    get_store("fixed-base").add([
        Document(page_content="Full-time employees accrue 20 days of paid annual leave.", metadata={
            "source_id": "file:HRPolicies_ElectricInc.pdf", "source_type": "pdf", "title": "HRPolicies",
            "url": None, "access_roles": ["manager", "user"], "chunk_id": "file:HRPolicies_ElectricInc.pdf#0",
            "heading_path": "", "entities": {}, "page": None}),
    ])


def _run(question="How many vacation days?"):
    graph = build_graph(get_preset("S0"))
    return graph.invoke({"question": question, "original_question": question, "role": "user",
                         "config": get_preset("S0"), "run": 0, "steps": [], "gave_up": False})


def test_happy_path_one_run(fake_chat):
    _fill()
    chat = fake_chat([
        {"relevant": "yes"},                       # grade doc
        "Employees get 20 days of paid leave [1].",  # generate
        {"binary_score": "yes", "explanation": "ok"},  # hallucination check
        {"answered": "yes", "explanation": "ok"},      # answer check
    ])
    state = _run()
    assert state["generation"].startswith("Employees get 20 days")
    assert state["run"] == 1 and state["gave_up"] is False
    assert [s.name for s in state["steps"]] == ["retrieve", "grade", "generate", "check"]
    assert "[1] HRPolicies" in chat.calls[1][0].content


def test_not_grounded_retries_then_gives_up(fake_chat):
    _fill()
    responses = [{"relevant": "no"}]  # no doc relevant -> HEAD falls back to all docs
    for _ in range(3):
        responses += ["Made up answer", {"binary_score": "no", "explanation": "unsupported"}]
    # third run: not grounded but no retries left -> answer check decides
    responses += [{"answered": "no", "explanation": "vague"}]
    fake_chat(responses)
    state = _run()
    assert state["run"] == 3
    assert state["gave_up"] is True
    assert len(state["documents"]) == 1


def test_agents_true_not_available_yet():
    import pytest

    with pytest.raises(NotImplementedError):
        build_graph(get_preset("S2"))
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/agents -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'kmu_rag.agents'`.

- [ ] **Step 3: Implement** `app/kmu_rag/agents/__init__.py`

```python
"""LangGraph agents. M1: single-agent loop. M5: manager + specialists + reflector."""
```

- [ ] **Step 4: Implement** `app/kmu_rag/agents/state.py`

```python
"""Graph state shared by all graphs."""
from __future__ import annotations

import operator
import time
from contextlib import contextmanager
from typing import Annotated, TypedDict

from langchain_core.documents import Document

from kmu_rag.config import PipelineConfig
from kmu_rag.types import Step


class GraphState(TypedDict, total=False):
    question: str
    original_question: str
    role: str
    config: PipelineConfig
    route: str
    route_reason: str
    documents: list[Document]
    context: str
    generation: str
    run: int
    gave_up: bool
    reflection: dict
    steps: Annotated[list[Step], operator.add]


@contextmanager
def timer():
    """Usage: with timer() as t: ...; t["ms"] holds elapsed milliseconds afterwards."""
    box = {"ms": 0}
    start = time.perf_counter()
    try:
        yield box
    finally:
        box["ms"] = int((time.perf_counter() - start) * 1000)


def format_context(docs: list[Document]) -> str:
    parts = []
    for i, d in enumerate(docs, 1):
        heading = d.metadata.get("heading_path") or ""
        title = d.metadata.get("title", "")
        label = f"{title} > {heading}" if heading else title
        parts.append(f"[{i}] {label}\n{d.page_content}")
    return "\n\n".join(parts)
```

- [ ] **Step 5: Implement** `app/kmu_rag/agents/prompts.py`

```python
"""Prompts carried over from the Zwischenbericht prototype (agent_ui.py at HEAD)."""

DOC_GRADER = (
    "You are assessing whether a document is relevant to a given question.\n"
    "- If the document provides information that helps answer the question, mark it as relevant.\n"
    "- Otherwise, mark it as not relevant.\n"
    "Respond with a JSON object: {\"relevant\": \"yes\"} or {\"relevant\": \"no\"}.\n"
    "Do NOT include any additional commentary or explanation."
)

HALLUCINATION = (
    "Determine whether the given answer is fully supported by the provided facts.\n"
    "- If the answer contains any information not present in the facts, set binary_score to \"no\".\n"
    "- If the answer is fully grounded in the facts, set binary_score to \"yes\".\n"
    "Respond with a JSON object in the format:\n"
    "{\"binary_score\": \"yes\" or \"no\", \"explanation\": \"...\"}"
)

ANSWER_CHECK = (
    "Evaluate whether the generated answer directly and clearly addresses the user's question.\n"
    "- If the answer responds appropriately to the question, set 'answered' to \"yes\".\n"
    "- If it misses the point, is vague, or irrelevant, set 'answered' to \"no\".\n"
    "Return a JSON object: {\"answered\": \"yes\" or \"no\", \"explanation\": \"...\"}"
)

RAG = (
    "You are an AI assistant. Use the information from the CONTEXT to answer the user's QUESTION in no more "
    "than 10 sentences. And try to include all relevant information.\n"
    "Only include facts that are explicitly mentioned in the CONTEXT. Do not speculate or invent information. "
    "Also don't repeat yourself.\n"
    "Answer in the language of the QUESTION. Cite the numbered context entries you used like [1].\n\n"
    "CONTEXT:\n{context}\n\nQUESTION:\n{question}\n\nAnswer:"
)
```

- [ ] **Step 6: Implement** `app/kmu_rag/agents/single.py`

```python
"""Single-agent RAG loop: retrieve -> grade -> generate -> check (HEAD grader)."""
from __future__ import annotations

from langchain_core.messages import HumanMessage
from langgraph.graph import END, StateGraph

from kmu_rag.agents import prompts
from kmu_rag.agents.state import GraphState, format_context, timer
from kmu_rag.config import PipelineConfig
from kmu_rag.llm import get_chat, invoke_json
from kmu_rag.retrieval import retrieve
from kmu_rag.types import Step


def node_retrieve(state: GraphState) -> dict:
    with timer() as t:
        docs = retrieve(state["question"], state["role"], state["config"])
    return {
        "documents": docs,
        "route": "internal",
        "route_reason": "Single-Agent-Modus: immer interne Suche",
        "steps": [Step("retrieve", f"{len(docs)} Textabschnitte gefunden",
                       {"chunk_ids": [d.metadata["chunk_id"] for d in docs]}, t["ms"])],
    }


def node_grade(state: GraphState) -> dict:
    chat = get_chat(json_mode=True)
    docs = state.get("documents", [])
    with timer() as t:
        relevant = []
        for d in docs:
            verdict = invoke_json(chat, prompts.DOC_GRADER,
                                  f"Document: {d.page_content}\nQuestion: {state['question']}", {"relevant": "no"})
            if str(verdict.get("relevant", "no")).lower() == "yes":
                relevant.append(d)
        fallback = not relevant
        kept = relevant or docs
    detail = (f"{len(relevant)} von {len(docs)} relevant" if not fallback
              else f"Keiner von {len(docs)} als relevant bewertet – alle behalten")
    return {"documents": kept, "steps": [Step("grade", detail, {"relevant": len(relevant), "fallback": fallback}, t["ms"])]}


def node_generate(state: GraphState) -> dict:
    context = format_context(state.get("documents", []))
    run = state.get("run", 0) + 1
    with timer() as t:
        message = get_chat().invoke([HumanMessage(content=prompts.RAG.format(context=context, question=state["question"]))])
    return {"generation": message.content, "context": context, "run": run,
            "steps": [Step("generate", f"Antwort erzeugt (Durchlauf {run})", {"run": run}, t["ms"])]}


def node_check(state: GraphState) -> dict:
    """HEAD's grade_generation as a node, so the decision is recorded as a step."""
    chat = get_chat(json_mode=True)
    cfg: PipelineConfig = state["config"]
    run = state.get("run", 1)
    with timer() as t:
        hall = invoke_json(chat, prompts.HALLUCINATION,
                           f"FACTS:\n{state.get('context', '')}\nANSWER:{state['generation']}",
                           {"binary_score": "no", "explanation": "No explanation provided."})
        grounded = str(hall.get("binary_score", "no")).lower() == "yes"
        if not grounded and run < cfg.max_runs:
            decision, answered = "retry", None
        else:
            ans = invoke_json(chat, prompts.ANSWER_CHECK,
                              f"QUESTION:\n{state['question']}\nANSWER:{state['generation']}",
                              {"answered": "no", "explanation": "No explanation provided."})
            answered = str(ans.get("answered", "no")).lower() == "yes"
            decision = "useful" if answered else ("retry" if run < cfg.max_runs else "max_runs")
    reflection = {"grounded": grounded, "answered": answered, "decision": decision}
    detail = {"useful": "Antwort geprüft: belegt und passend",
              "retry": "Antwort nicht ausreichend – neuer Versuch",
              "max_runs": "Maximale Anzahl an Durchläufen erreicht"}[decision]
    return {"reflection": reflection, "gave_up": decision == "max_runs",
            "steps": [Step("check", detail, reflection, t["ms"])]}


def _after_check(state: GraphState) -> str:
    return "generate" if state["reflection"]["decision"] == "retry" else END


def build_single_graph(config: PipelineConfig):
    g = StateGraph(GraphState)
    g.add_node("retrieve", node_retrieve)
    g.add_node("grade", node_grade)
    g.add_node("generate", node_generate)
    g.add_node("check", node_check)
    g.set_entry_point("retrieve")
    g.add_edge("retrieve", "grade")
    g.add_edge("grade", "generate")
    g.add_edge("generate", "check")
    g.add_conditional_edges("check", _after_check, {"generate": "generate", END: END})
    return g.compile()
```

- [ ] **Step 7: Implement** `app/kmu_rag/agents/graph.py`

```python
"""Graph factory: picks the graph for a PipelineConfig."""
from __future__ import annotations

from functools import lru_cache

from kmu_rag.config import PipelineConfig


@lru_cache(maxsize=32)
def build_graph(config: PipelineConfig):
    if config.agents:
        raise NotImplementedError("agents=True is implemented in M5")
    from kmu_rag.agents.single import build_single_graph

    return build_single_graph(config)
```

- [ ] **Step 8: Run to verify it passes**

Run: `uv run pytest tests/agents -q`
Expected: `3 passed`.

- [ ] **Step 9: Commit**

```bash
git add app/kmu_rag/agents tests/agents
git commit -m "feat: single-agent S0 graph reproducing the prototype grader loop

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 16: `answer()` and CLI

**Files:**
- Create: `app/kmu_rag/answer.py`, `tests/test_answer.py`

- [ ] **Step 1: Write the failing test** `tests/test_answer.py`

```python
import pytest
from langchain_core.documents import Document

from kmu_rag.answer import answer
from kmu_rag.ingestion.store import get_store


def _fill():
    get_store("fixed-base").add([Document(page_content="Reception opens at 9:00 AM for badge pickup.", metadata={
        "source_id": "file:Electric_Inc_Onboarding.pdf", "source_type": "pdf", "title": "Electric_Inc_Onboarding",
        "url": None, "access_roles": ["manager", "user"], "chunk_id": "file:Electric_Inc_Onboarding.pdf#0",
        "heading_path": "", "entities": {}, "page": None})])


def test_answer_returns_result_with_sources(fake_chat):
    _fill()
    fake_chat([{"relevant": "yes"}, "Badge pickup is at 9:00 AM [1].",
               {"binary_score": "yes"}, {"answered": "yes"}])
    r = answer("When do I pick up my badge?", role="user", config="S0")
    assert r.answer == "Badge pickup is at 9:00 AM [1]."
    assert r.config_name == "S0" and r.route == "internal" and r.runs == 1 and not r.gave_up
    assert r.sources[0].index == 1
    assert r.sources[0].source_id == "file:Electric_Inc_Onboarding.pdf"
    assert r.sources[0].snippet.startswith("Reception opens")
    assert r.latency_ms >= 0 and len(r.id) == 32
    assert r.to_dict()["steps"][0]["name"] == "retrieve"


def test_invalid_role():
    with pytest.raises(ValueError):
        answer("x", role="employee", config="S0")
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/test_answer.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'kmu_rag.answer'`.

- [ ] **Step 3: Implement** `app/kmu_rag/answer.py`

```python
"""Headless entry point used by the UI, the eval harness and screenshots."""
from __future__ import annotations

import argparse
import json
import time
import uuid

from langchain_core.documents import Document

from kmu_rag.agents.graph import build_graph
from kmu_rag.config import DEFAULT_PRESET, PipelineConfig, get_preset
from kmu_rag.types import ROLES, AnswerResult, Source

SNIPPET_CHARS = 400


def _resolve(config: PipelineConfig | str | None) -> PipelineConfig:
    if config is None:
        return get_preset(DEFAULT_PRESET)
    if isinstance(config, str):
        return get_preset(config)
    return config


def to_source(index: int, doc: Document) -> Source:
    m = doc.metadata
    return Source(
        index=index,
        source_id=m.get("source_id", ""),
        type=m.get("source_type", "text"),
        title=m.get("title", ""),
        url=m.get("url"),
        snippet=doc.page_content[:SNIPPET_CHARS],
        access_roles=list(m.get("access_roles", [])),
        entities=dict(m.get("entities", {})),
        score=m.get("score"),
    )


def answer(question: str, role: str = "user", config: PipelineConfig | str | None = None) -> AnswerResult:
    if role not in ROLES:
        raise ValueError(f"Unknown role {role!r}; expected one of {ROLES}")
    cfg = _resolve(config)
    graph = build_graph(cfg)
    start = time.perf_counter()
    state = graph.invoke(
        {"question": question, "original_question": question, "role": role, "config": cfg,
         "run": 0, "steps": [], "gave_up": False},
        {"recursion_limit": 60},
    )
    latency_ms = int((time.perf_counter() - start) * 1000)
    docs = state.get("documents", []) or []
    return AnswerResult(
        id=uuid.uuid4().hex,
        question=question,
        role=role,
        config_name=cfg.name,
        answer=state.get("generation", ""),
        route=state.get("route", "none"),
        route_reason=state.get("route_reason", ""),
        sources=[to_source(i, d) for i, d in enumerate(docs, 1)],
        steps=list(state.get("steps", [])),
        runs=state.get("run", 0),
        gave_up=bool(state.get("gave_up", False)),
        latency_ms=latency_ms,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask the KMU-RAG system a question")
    parser.add_argument("question")
    parser.add_argument("--role", default="user", choices=ROLES)
    parser.add_argument("--preset", default=None)
    args = parser.parse_args()
    result = answer(args.question, args.role, args.preset)
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run the full suite**

Run: `uv run pytest -q`
Expected: all pass (≈ 36 passed).

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/answer.py tests/test_answer.py
git commit -m "feat: headless answer() entry point with CLI

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 17: Minimal Streamlit chat

**Files:**
- Create: `app/kmu_rag/ui/__init__.py`, `app/kmu_rag/ui/streamlit_app.py`

- [ ] **Step 1: Implement** `app/kmu_rag/ui/__init__.py`

```python
"""Streamlit UI (client of kmu_rag.answer only)."""
```

- [ ] **Step 2: Implement** `app/kmu_rag/ui/streamlit_app.py`

```python
"""Minimal chat UI (M1). M6 replaces it with the full UI."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # make `kmu_rag` importable under streamlit

import streamlit as st

from kmu_rag.answer import answer
from kmu_rag.config import DEFAULT_PRESET
from kmu_rag.types import ROLES

st.set_page_config(page_title="KMU-Wissensassistent", page_icon="📚", layout="wide")
st.title("KMU-Wissensassistent")

with st.sidebar:
    role = st.selectbox("Rolle", ROLES, format_func=lambda r: {"manager": "Manager", "user": "User"}[r])
    st.caption(f"Konfiguration: {DEFAULT_PRESET}")
    if st.button("Chat leeren"):
        st.session_state.messages = []

if "messages" not in st.session_state:
    st.session_state.messages = []

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        for source in message.get("sources", []):
            st.caption(f"[{source['index']}] {source['title']} ({source['type']})")

if question := st.chat_input("Ihre Frage …"):
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        with st.spinner("Suche und Antwortgenerierung …"):
            result = answer(question, role=role)
        st.markdown(result.answer)
        sources = [s.__dict__ for s in result.sources]
        for source in sources:
            st.caption(f"[{source['index']}] {source['title']} ({source['type']})")
        st.caption(f"{result.latency_ms} ms · {result.runs} Durchlauf/Durchläufe")
    st.session_state.messages.append({"role": "assistant", "content": result.answer, "sources": sources})
```

- [ ] **Step 3: Verify it boots headless**

Run:
```bash
PYTHONPATH=app timeout 25 uv run streamlit run app/kmu_rag/ui/streamlit_app.py --server.headless true --server.port 8599 >/tmp/st.log 2>&1 &
sleep 12; curl -s http://localhost:8599/_stcore/health; echo; kill %1 2>/dev/null
```
Expected: `ok`.

- [ ] **Step 4: Commit**

```bash
git add app/kmu_rag/ui
git commit -m "feat: minimal Streamlit chat on top of answer()

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 18: End-to-end smoke with real models (manual gate)

**Files:**
- Create: `tests/test_integration_s0.py`

- [ ] **Step 1: Write the integration test** `tests/test_integration_s0.py`

```python
"""Real Ollama + real e5 model. Run: uv run pytest -m integration tests/test_integration_s0.py -q -s"""
import shutil
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration


def test_s0_end_to_end(monkeypatch, isolated_env):
    from kmu_rag.ingestion import embeddings, store
    from kmu_rag.settings import get_settings

    embeddings.set_embedder_factory(None)
    store.clear_stores()
    repo = Path(__file__).resolve().parents[1]
    docs = get_settings().data_dir / "documents"
    for pdf in (repo / "data" / "documents").glob("*.pdf"):
        shutil.copy(pdf, docs / pdf.name)

    from kmu_rag.answer import answer
    from kmu_rag.ingestion.sync import sync_index

    report = sync_index("fixed-base")
    assert len(report.added) == 8 and report.chunks > 50
    result = answer("How many days of paid annual leave do full-time employees get?", "user", "S0")
    print(result.answer, result.latency_ms)
    assert "20" in result.answer
    assert any(s.source_id == "file:HRPolicies_ElectricInc.pdf" for s in result.sources)
```

- [ ] **Step 2: Run against local Ollama**

Prerequisite: an Ollama reachable at `OLLAMA_URL` with `llama3.2:3b` pulled (`ollama pull llama3.2:3b`). If none runs locally yet, start one: `docker run -d --gpus all -p 11434:11434 --name ollama-dev ollama/ollama:0.40.17 && docker exec ollama-dev ollama pull llama3.2:3b`.

Run: `uv run pytest -m integration tests/test_integration_s0.py -q -s`
Expected: `1 passed` (first run downloads `intfloat/multilingual-e5-base`, ~1 GB). If the LLM phrases the number differently (e.g. "twenty"), inspect the printed answer; the source assertion must hold regardless. Do not tune prompts to pass — note the observation in STATE.md.

- [ ] **Step 3: Build the real local index once**

Structure chunking only exists from M3 on, so sync only the `fixed-base` index now (plain `make sync` would raise `ValueError: Unknown chunking mode: structure` for `structure-base` — expected in M1).

Run: `PYTHONPATH=app:. uv run python -m kmu_rag.ingestion.sync --index fixed-base`
Expected: `fixed-base: +8 ~0 -0 (<n> chunks, <ms> ms)` with n > 50. Then `PYTHONPATH=app:. uv run python -m kmu_rag.answer "What is the mission of Electric Inc?" --role user --preset S0` prints a JSON `AnswerResult` whose `sources` include an Onboarding or values PDF.

- [ ] **Step 4: Commit**

```bash
git add tests/test_integration_s0.py
git commit -m "test: S0 end-to-end integration test (manual, needs Ollama)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

> **Milestone: M1 Foundation** - state must be checkpointed here before continuing.
