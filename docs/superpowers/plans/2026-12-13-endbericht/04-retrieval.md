# M4 — Retrieval: Hybrid Search, Re-Ranking, RBAC Pre-Filter, Presets

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans. Read `00-index.md` (conventions + contracts) first. Steps use `- [ ]`.

**Goal:** Replace M1's dense-only `retrieve()` with its final form: dense | hybrid (BM25 + dense, reciprocal rank fusion), optional cross-encoder re-ranking, RBAC pre-filter with candidate expansion, `source_types` filter — and define all ablation presets R0–R4, S0, S1, S2 in `config.py`.

**Prerequisites:** M1–M3 complete (`IndexStore`, `get_store`, `entity_text`, `get_settings`, `PipelineConfig` exist; `uv run pytest -q` green).

**Contract additions (M4):**
- `PipelineConfig.legacy_grader: bool = False` — new field; `True` only for `S0` (keeps HEAD's hallucination/answer grader loop; consumed by M5's graph).
- `get_preset(name)` raises `ValueError` for unknown names. For presets with `agents=True` and `embedding="finetuned"` (S1/S2) it falls back to `embedding="base"` (same `name`, warning logged) while `models/e5-electric-ft` does not exist yet (before M7). `R4` never falls back.
- `kmu_rag/retrieval/fusion.py`: `rrf(rankings: Sequence[Sequence[str]], k: int = 60) -> list[tuple[str, float]]`.
- `kmu_rag/retrieval/bm25.py`: `tokenize(text) -> list[str]`, `class BM25Index(docs)` with `search(query, k, allowed=None) -> list[tuple[Document, float]]`, `get_bm25(store) -> BM25Index` (cache keyed on `id(store)` + chunk-id signature; rebuilt automatically after sync changes the store).
- `kmu_rag/retrieval/rerank.py`: `class Reranker(Protocol): score(query, texts) -> list[float]`, `CrossEncoderReranker`, `get_reranker()`, `set_reranker(r | None)` (test hook), `rerank(query, docs, top_k, reranker=None) -> list[Document]`.
- `kmu_rag/retrieval/retrieve.py`: the final `retrieve()`; `kmu_rag/retrieval/__init__.py` re-exports it. Returned Documents are **copies** (store docs are never mutated) with `metadata["score"]` set.
- CLI: `uv run python -m kmu_rag.retrieval "<frage>" --preset R3 --role user`.

## File map

| File | Action | Responsibility |
|---|---|---|
| `app/kmu_rag/config.py` | Replace | `PipelineConfig` (+ `legacy_grader`), `PRESETS`, `BEST_RETRIEVAL`, `DEFAULT_PRESET`, `get_preset` |
| `app/kmu_rag/retrieval/fusion.py` | Create | Reciprocal rank fusion |
| `app/kmu_rag/retrieval/bm25.py` | Create | BM25 index + per-store cache |
| `app/kmu_rag/retrieval/rerank.py` | Create | Cross-encoder reranker (lazy, CPU) |
| `app/kmu_rag/retrieval/retrieve.py` | Create | Final `retrieve()` |
| `app/kmu_rag/retrieval/__init__.py` | Replace | Re-export `retrieve` |
| `app/kmu_rag/retrieval/__main__.py` | Create | Debug CLI |
| `tests/test_config.py` | Create | Preset flags + fallback |
| `tests/retrieval/conftest.py` | Create | `make_doc`, `FakeStore`, `FakeReranker` |
| `tests/retrieval/test_fusion.py` | Create | RRF math |
| `tests/retrieval/test_bm25.py` | Create | Tokenizer, BM25 ranking, cache invalidation |
| `tests/retrieval/test_rerank.py` | Create | Rerank order, copies |
| `tests/retrieval/test_retrieve.py` | Create | RBAC, type filter, hybrid, rerank path |

---

### Task 1: Dependencies and inspect M1 layout

**Files:** `pyproject.toml`, `uv.lock` (via uv)

- [ ] **Step 1: Add dependencies**

Run:
```bash
cd /home/clemi/mci/mci-rag-fork
uv add rank-bm25 sentence-transformers
```
Expected: `pyproject.toml` lists `rank-bm25` and `sentence-transformers`; command exits 0.

- [ ] **Step 2: Inspect how M1 laid out retrieval**

Run: `ls app/kmu_rag/retrieval/ && grep -rn "def retrieve" app/kmu_rag/`
Expected: one `def retrieve` (M1's dense version) in some module under `app/kmu_rag/retrieval/`. Note its path: Task 6 replaces it. If it lives in `app/kmu_rag/retrieval/__init__.py` or `dense.py`, Task 6 deletes that body so only `retrieve.py` defines `retrieve`.

- [ ] **Step 3: Commit**

```bash
git add pyproject.toml uv.lock
git commit -m "chore: add rank-bm25 and sentence-transformers

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Presets in `config.py`

**Files:**
- Replace: `app/kmu_rag/config.py`
- Test: `tests/test_config.py`

- [ ] **Step 1: Write the failing test**

`tests/test_config.py`:
```python
import pytest

from kmu_rag import config as cfgmod
from kmu_rag.config import PRESETS, PipelineConfig, get_preset
from kmu_rag.settings import get_settings


@pytest.fixture
def no_finetuned_model(monkeypatch, tmp_path):
    monkeypatch.setenv("EMBED_MODEL_FINETUNED", str(tmp_path / "does-not-exist"))
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def finetuned_model(monkeypatch, tmp_path):
    model_dir = tmp_path / "e5-ft"
    model_dir.mkdir()
    monkeypatch.setenv("EMBED_MODEL_FINETUNED", str(model_dir))
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_retrieval_ablation_presets_add_one_measure_each():
    r0, r1, r2, r3, r4 = (PRESETS[n] for n in ("R0", "R1", "R2", "R3", "R4"))
    assert (r0.chunking, r0.retrieval, r0.rerank, r0.embedding) == ("fixed", "dense", False, "base")
    assert (r1.chunking, r1.retrieval, r1.rerank, r1.embedding) == ("structure", "dense", False, "base")
    assert (r2.chunking, r2.retrieval, r2.rerank, r2.embedding) == ("structure", "hybrid", False, "base")
    assert (r3.chunking, r3.retrieval, r3.rerank, r3.embedding) == ("structure", "hybrid", True, "base")
    assert (r4.chunking, r4.retrieval, r4.rerank, r4.embedding) == ("structure", "hybrid", True, "finetuned")
    for r in (r0, r1, r2, r3, r4):
        assert (r.agents, r.reflector, r.web_search, r.legacy_grader) == (False, False, False, False)


def test_s0_is_head_behaviour():
    s0 = PRESETS["S0"]
    assert (s0.chunking, s0.retrieval, s0.rerank, s0.embedding) == ("fixed", "dense", False, "base")
    assert (s0.agents, s0.reflector, s0.web_search) == (False, False, False)
    assert s0.source_types == ("pdf",)
    assert s0.legacy_grader is True
    assert s0.max_runs == 3


def test_system_presets_use_best_retrieval_flags():
    best = PRESETS[cfgmod.BEST_RETRIEVAL]
    for name, reflector in (("S1", False), ("S2", True)):
        s = PRESETS[name]
        assert s.name == name
        assert (s.chunking, s.retrieval, s.rerank, s.embedding) == (
            best.chunking, best.retrieval, best.rerank, best.embedding)
        assert (s.agents, s.reflector, s.web_search, s.legacy_grader) == (True, reflector, True, False)


def test_index_key():
    assert PipelineConfig(chunking="fixed", embedding="base").index_key() == "fixed-base"


def test_unknown_preset_raises():
    with pytest.raises(ValueError, match="Unknown preset"):
        get_preset("nope")


def test_system_preset_falls_back_to_base_without_finetuned_model(no_finetuned_model):
    s2 = get_preset("S2")
    assert s2.name == "S2"
    assert s2.embedding == "base"
    assert s2.index_key() == "structure-base"


def test_r4_never_falls_back(no_finetuned_model):
    assert get_preset("R4").embedding == "finetuned"


def test_system_preset_uses_finetuned_when_model_exists(finetuned_model):
    assert get_preset("S2").embedding == "finetuned"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_config.py -q`
Expected: FAIL (e.g. `AttributeError: ... 'legacy_grader'` or missing presets).

- [ ] **Step 3: Write the implementation**

Replace `app/kmu_rag/config.py` entirely (keep `DEFAULT_PRESET = "S0"`; M5 switches it to `"S2"`):
```python
"""Pipeline configuration: ablation flags and named presets.

Presets R0..R4 add one retrieval measure each (ablation track 1). S0 reproduces the
prototype's HEAD behaviour; S1/S2 are the agent system without/with reflector,
built on the best retrieval preset (track 2).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal

from kmu_rag.settings import get_settings

log = logging.getLogger(__name__)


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
    legacy_grader: bool = False

    def index_key(self) -> str:
        return f"{self.chunking}-{self.embedding}"


_RETRIEVAL_ONLY = dict(agents=False, reflector=False, web_search=False)

PRESETS: dict[str, PipelineConfig] = {
    "R0": PipelineConfig(name="R0", chunking="fixed", retrieval="dense", rerank=False,
                         embedding="base", **_RETRIEVAL_ONLY),
    "R1": PipelineConfig(name="R1", chunking="structure", retrieval="dense", rerank=False,
                         embedding="base", **_RETRIEVAL_ONLY),
    "R2": PipelineConfig(name="R2", chunking="structure", retrieval="hybrid", rerank=False,
                         embedding="base", **_RETRIEVAL_ONLY),
    "R3": PipelineConfig(name="R3", chunking="structure", retrieval="hybrid", rerank=True,
                         embedding="base", **_RETRIEVAL_ONLY),
    "R4": PipelineConfig(name="R4", chunking="structure", retrieval="hybrid", rerank=True,
                         embedding="finetuned", **_RETRIEVAL_ONLY),
    "S0": PipelineConfig(name="S0", chunking="fixed", retrieval="dense", rerank=False,
                         embedding="base", source_types=("pdf",), legacy_grader=True,
                         **_RETRIEVAL_ONLY),
}

# M8 may set this to the best measured R preset; document the change in the report.
BEST_RETRIEVAL: str = "R4"


def _system_preset(name: str, reflector: bool) -> PipelineConfig:
    best = PRESETS[BEST_RETRIEVAL]
    return replace(best, name=name, agents=True, reflector=reflector, web_search=True,
                   source_types=None, legacy_grader=False)


PRESETS["S1"] = _system_preset("S1", reflector=False)
PRESETS["S2"] = _system_preset("S2", reflector=True)

DEFAULT_PRESET: str = "S0"


def get_preset(name: str) -> PipelineConfig:
    try:
        cfg = PRESETS[name]
    except KeyError:
        raise ValueError(f"Unknown preset {name!r}; known: {', '.join(PRESETS)}") from None
    if cfg.agents and cfg.embedding == "finetuned":
        model_path = Path(get_settings().embed_model_finetuned)
        if not model_path.exists():
            log.warning("Fine-tuned embedding model %s missing; preset %s uses base embeddings",
                        model_path, name)
            cfg = replace(cfg, embedding="base")
    return cfg
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_config.py -q`
Expected: `8 passed`.

- [ ] **Step 5: Run the full suite (M1–M3 code reads config)**

Run: `uv run pytest -q`
Expected: all pass. If an M1 test asserted the old preset table, update that assertion to the values in `test_config.py` (the index contract is authoritative).

- [ ] **Step 6: Commit**

```bash
git add app/kmu_rag/config.py tests/test_config.py
git commit -m "feat: define ablation presets R0-R4 and S0-S2

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Test helpers for retrieval

**Files:**
- Create: `tests/retrieval/__init__.py` (empty), `tests/retrieval/conftest.py`

- [ ] **Step 1: Write the helpers**

`tests/retrieval/__init__.py`: empty file.

`tests/retrieval/conftest.py`:
```python
from langchain_core.documents import Document
import pytest

from kmu_rag.retrieval import rerank as rerank_mod


def make_doc(chunk_id: str, text: str, roles=("manager", "user"), source_type: str = "pdf",
             entities: dict | None = None) -> Document:
    source_id = chunk_id.split("#")[0]
    return Document(page_content=text, metadata={
        "source_id": source_id,
        "source_type": source_type,
        "title": source_id,
        "url": None,
        "access_roles": list(roles),
        "chunk_id": chunk_id,
        "heading_path": "",
        "entities": entities or {},
        "page": None,
    })


class FakeStore:
    """Duck-typed IndexStore: dense_search returns docs in a fixed order."""

    def __init__(self, docs: list[Document], dense_order: list[str] | None = None):
        self.docs = docs
        self.dense_order = dense_order or [d.metadata["chunk_id"] for d in docs]
        self.dense_calls: list[int] = []

    def all_docs(self) -> list[Document]:
        return list(self.docs)

    def is_empty(self) -> bool:
        return not self.docs

    def dense_search(self, query: str, k: int):
        self.dense_calls.append(k)
        by_id = {d.metadata["chunk_id"]: d for d in self.docs}
        return [(by_id[c], 1.0 / (i + 1)) for i, c in enumerate(self.dense_order[:k])]


class FakeReranker:
    """Scores a text by how often `keyword` occurs in it."""

    def __init__(self, keyword: str):
        self.keyword = keyword
        self.calls = 0

    def score(self, query: str, texts: list[str]) -> list[float]:
        self.calls += 1
        return [float(t.lower().count(self.keyword)) for t in texts]


@pytest.fixture(autouse=True)
def reset_reranker():
    yield
    rerank_mod.set_reranker(None)
```

Test modules import these helpers as `from tests.retrieval.conftest import ...`. That requires `tests/` to be a package: run `test -f tests/__init__.py || touch tests/__init__.py` (pytest's default "prepend" import mode then puts the repo root on `sys.path`).

The conftest imports `kmu_rag.retrieval.rerank`, which Task 5 implements fully; Task 4 Step 0 creates a stub so the folder's conftest loads.

- [ ] **Step 2: Commit** (together with Task 4)

---

### Task 4: Reciprocal rank fusion

**Files:**
- Create: `app/kmu_rag/retrieval/fusion.py`
- Test: `tests/retrieval/test_fusion.py`

- [ ] **Step 0: Create a stub rerank module so the conftest imports**

`app/kmu_rag/retrieval/rerank.py` (temporary; fully replaced in Task 5):
```python
"""Cross-encoder re-ranking (implemented in M4 Task 5)."""
_reranker = None


def set_reranker(reranker) -> None:
    global _reranker
    _reranker = reranker
```

- [ ] **Step 1: Write the failing test**

`tests/retrieval/test_fusion.py`:
```python
import pytest

from kmu_rag.retrieval.fusion import rrf


def test_rrf_combines_ranks_with_k60():
    fused = rrf([["a", "b", "c"], ["b", "c", "a"]])
    assert [key for key, _ in fused] == ["b", "a", "c"]
    scores = dict(fused)
    assert scores["b"] == pytest.approx(1 / 61 + 1 / 62)
    assert scores["a"] == pytest.approx(1 / 61 + 1 / 63)
    assert scores["c"] == pytest.approx(1 / 62 + 1 / 63)


def test_rrf_item_in_one_list_only():
    fused = dict(rrf([["a"], ["b", "a"]]))
    assert fused["b"] == pytest.approx(1 / 61)
    assert fused["a"] == pytest.approx(1 / 61 + 1 / 62)


def test_rrf_ties_keep_first_appearance_order():
    assert [k for k, _ in rrf([["x"], ["y"]])] == ["x", "y"]


def test_rrf_custom_k_and_empty():
    assert rrf([]) == []
    assert dict(rrf([["a"]], k=0))["a"] == pytest.approx(1.0)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/retrieval/test_fusion.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'kmu_rag.retrieval.fusion'`.

- [ ] **Step 3: Implement**

`app/kmu_rag/retrieval/fusion.py`:
```python
"""Reciprocal rank fusion (Cormack et al., 2009)."""
from __future__ import annotations

from typing import Sequence


def rrf(rankings: Sequence[Sequence[str]], k: int = 60) -> list[tuple[str, float]]:
    """Fuse ranked id lists; score(id) = sum over lists of 1 / (k + rank)."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, key in enumerate(ranking, start=1):
            scores[key] = scores.get(key, 0.0) + 1.0 / (k + rank)
    # sorted() is stable, so ties keep first-appearance order
    return sorted(scores.items(), key=lambda item: -item[1])
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/retrieval/test_fusion.py -q`
Expected: `4 passed`.

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/retrieval/fusion.py app/kmu_rag/retrieval/rerank.py tests/retrieval/
git commit -m "feat: reciprocal rank fusion and retrieval test helpers

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: BM25 index and reranker

**Files:**
- Create: `app/kmu_rag/retrieval/bm25.py`
- Replace: `app/kmu_rag/retrieval/rerank.py`
- Test: `tests/retrieval/test_bm25.py`, `tests/retrieval/test_rerank.py`

- [ ] **Step 1: Write the failing tests**

`tests/retrieval/test_bm25.py`:
```python
from kmu_rag.retrieval.bm25 import BM25Index, get_bm25, tokenize
from tests.retrieval.conftest import FakeStore, make_doc


def test_tokenize_lowercases_and_keeps_umlauts():
    assert tokenize("Urlaubsanspruch für Mitarbeiter: 25 Tage!") == [
        "urlaubsanspruch", "für", "mitarbeiter", "25", "tage"]


def test_bm25_ranks_keyword_match_first():
    docs = [
        make_doc("a#0", "General onboarding information for new staff."),
        make_doc("b#0", "Sick leave: employees get 10 sick days per year."),
        make_doc("c#0", "Marketing plan for the new product line."),
    ]
    hits = BM25Index(docs).search("sick days", k=2)
    assert hits[0][0].metadata["chunk_id"] == "b#0"
    assert all(score > 0 for _, score in hits)


def test_bm25_uses_entities_and_title():
    docs = [
        make_doc("a#0", "Quarterly numbers.", entities={"ORG": ["Siemens"]}),
        make_doc("b#0", "Unrelated text."),
    ]
    hits = BM25Index(docs).search("Siemens", k=5)
    assert [d.metadata["chunk_id"] for d, _ in hits] == ["a#0"]


def test_bm25_respects_allowed_filter_and_skips_non_matching():
    docs = [make_doc("a#0", "salary bands", roles=("manager",)),
            make_doc("b#0", "salary payment date")]
    hits = BM25Index(docs).search("salary", k=5,
                                  allowed=lambda d: "user" in d.metadata["access_roles"])
    assert [d.metadata["chunk_id"] for d, _ in hits] == ["b#0"]
    assert BM25Index(docs).search("zzz", k=5) == []


def test_bm25_empty_index():
    assert BM25Index([]).search("anything", k=3) == []


def test_get_bm25_caches_and_rebuilds_on_change():
    store = FakeStore([make_doc("a#0", "alpha")])
    first = get_bm25(store)
    assert get_bm25(store) is first
    store.docs.append(make_doc("b#0", "beta"))
    second = get_bm25(store)
    assert second is not first
    assert [d.metadata["chunk_id"] for d, _ in second.search("beta", 3)] == ["b#0"]
```

`tests/retrieval/test_rerank.py`:
```python
import pytest

from kmu_rag.retrieval import rerank as rerank_mod
from kmu_rag.retrieval.rerank import rerank
from tests.retrieval.conftest import FakeReranker, make_doc


def test_rerank_orders_by_score_and_truncates():
    docs = [make_doc("a#0", "x"), make_doc("b#0", "vpn vpn"), make_doc("c#0", "vpn")]
    out = rerank("vpn?", docs, top_k=2, reranker=FakeReranker("vpn"))
    assert [d.metadata["chunk_id"] for d in out] == ["b#0", "c#0"]
    assert out[0].metadata["score"] == pytest.approx(2.0)


def test_rerank_returns_copies():
    doc = make_doc("a#0", "vpn")
    out = rerank("q", [doc], top_k=1, reranker=FakeReranker("vpn"))
    assert out[0] is not doc
    assert "score" not in doc.metadata


def test_rerank_uses_global_reranker_hook():
    fake = FakeReranker("b")
    rerank_mod.set_reranker(fake)
    out = rerank("q", [make_doc("a#0", "a"), make_doc("b#0", "b")], top_k=1)
    assert out[0].metadata["chunk_id"] == "b#0"
    assert fake.calls == 1


def test_rerank_empty():
    assert rerank("q", [], top_k=3, reranker=FakeReranker("x")) == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/retrieval/test_bm25.py tests/retrieval/test_rerank.py -q`
Expected: FAIL (`No module named 'kmu_rag.retrieval.bm25'`, `cannot import name 'rerank'`).

- [ ] **Step 3: Implement BM25**

`app/kmu_rag/retrieval/bm25.py`:
```python
"""Lexical BM25 search over the chunks of an IndexStore."""
from __future__ import annotations

import re
import threading
from typing import Callable

from langchain_core.documents import Document
from rank_bm25 import BM25Okapi

from kmu_rag.ingestion.ner import entity_text

_TOKEN = re.compile(r"\w+", re.UNICODE)


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if len(t) > 1]


def _doc_text(doc: Document) -> str:
    md = doc.metadata
    return " ".join([md.get("title") or "", md.get("heading_path") or "",
                     doc.page_content, entity_text(doc)])


class BM25Index:
    def __init__(self, docs: list[Document]):
        self.docs = docs
        corpus = [tokenize(_doc_text(d)) for d in docs]
        self._token_sets = [set(tokens) for tokens in corpus]
        self._bm25 = BM25Okapi(corpus) if docs else None

    def search(self, query: str, k: int,
               allowed: Callable[[Document], bool] | None = None) -> list[tuple[Document, float]]:
        if self._bm25 is None:
            return []
        q = tokenize(query)
        if not q:
            return []
        q_set = set(q)
        scores = self._bm25.get_scores(q)
        order = sorted(range(len(self.docs)), key=lambda i: scores[i], reverse=True)
        hits: list[tuple[Document, float]] = []
        for i in order:
            if not (q_set & self._token_sets[i]):
                continue
            doc = self.docs[i]
            if allowed is not None and not allowed(doc):
                continue
            hits.append((doc, float(scores[i])))
            if len(hits) >= k:
                break
        return hits


# id(store) -> (store, signature, index). Keeping the store referenced prevents id reuse.
_cache: dict[int, tuple[object, tuple[int, int], BM25Index]] = {}
_lock = threading.Lock()


def get_bm25(store) -> BM25Index:
    """BM25 index for a store, rebuilt whenever its chunk set changed."""
    docs = store.all_docs()
    signature = (len(docs), hash(tuple(
        (d.metadata.get("chunk_id", ""), hash(d.page_content)) for d in docs)))
    with _lock:
        cached = _cache.get(id(store))
        if cached and cached[0] is store and cached[1] == signature:
            return cached[2]
        index = BM25Index(docs)
        _cache[id(store)] = (store, signature, index)
        return index
```

- [ ] **Step 4: Implement the reranker**

Replace `app/kmu_rag/retrieval/rerank.py`:
```python
"""Cross-encoder re-ranking of retrieval candidates."""
from __future__ import annotations

import threading
from typing import Protocol

from langchain_core.documents import Document

from kmu_rag.settings import get_settings


class Reranker(Protocol):
    def score(self, query: str, texts: list[str]) -> list[float]: ...


class CrossEncoderReranker:
    def __init__(self, model_name: str):
        from sentence_transformers import CrossEncoder

        self._model = CrossEncoder(model_name, device="cpu", max_length=512)

    def score(self, query: str, texts: list[str]) -> list[float]:
        if not texts:
            return []
        return [float(s) for s in self._model.predict([(query, t) for t in texts])]


_reranker: Reranker | None = None
_lock = threading.Lock()


def set_reranker(reranker: Reranker | None) -> None:
    global _reranker
    _reranker = reranker


def get_reranker() -> Reranker:
    global _reranker
    with _lock:
        if _reranker is None:
            _reranker = CrossEncoderReranker(get_settings().reranker_model)
        return _reranker


def rerank(query: str, docs: list[Document], top_k: int,
           reranker: Reranker | None = None) -> list[Document]:
    if not docs:
        return []
    scorer = reranker or get_reranker()
    scores = scorer.score(query, [d.page_content for d in docs])
    ranked = sorted(zip(docs, scores), key=lambda pair: -pair[1])[:top_k]
    return [Document(page_content=d.page_content, metadata={**d.metadata, "score": float(s)})
            for d, s in ranked]
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `uv run pytest tests/retrieval/test_bm25.py tests/retrieval/test_rerank.py -q`
Expected: `10 passed`.

- [ ] **Step 6: Commit**

```bash
git add app/kmu_rag/retrieval/bm25.py app/kmu_rag/retrieval/rerank.py tests/retrieval/test_bm25.py tests/retrieval/test_rerank.py
git commit -m "feat: BM25 index with store cache and cross-encoder reranker

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Final `retrieve()`

**Files:**
- Create: `app/kmu_rag/retrieval/retrieve.py`
- Replace: `app/kmu_rag/retrieval/__init__.py`
- Delete: M1's dense-only `retrieve` body (path noted in Task 1 Step 2) if it is not `__init__.py`
- Test: `tests/retrieval/test_retrieve.py`

- [ ] **Step 1: Write the failing test**

`tests/retrieval/test_retrieve.py`:
```python
import pytest

from kmu_rag.config import PipelineConfig
from kmu_rag.retrieval import retrieve
from kmu_rag.retrieval import rerank as rerank_mod
from tests.retrieval.conftest import FakeReranker, FakeStore, make_doc

DENSE = PipelineConfig(name="t-dense", retrieval="dense", rerank=False, k=3)
HYBRID = PipelineConfig(name="t-hybrid", retrieval="hybrid", rerank=False, k=3)


def ids(docs):
    return [d.metadata["chunk_id"] for d in docs]


def test_rbac_never_returns_forbidden_docs_even_if_top_ranked():
    manager_docs = [make_doc(f"m{i}#0", f"secret {i}", roles=("manager",)) for i in range(30)]
    user_docs = [make_doc("u1#0", "public one"), make_doc("u2#0", "public two")]
    store = FakeStore(manager_docs + user_docs)  # dense order: all manager docs first
    out = retrieve("secret", "user", DENSE, store=store)
    assert ids(out) == ["u1#0", "u2#0"]
    assert all("user" in d.metadata["access_roles"] for d in out)
    assert len(store.dense_calls) >= 2  # candidate pool was expanded


def test_manager_sees_manager_docs():
    store = FakeStore([make_doc("m#0", "secret", roles=("manager",)), make_doc("u#0", "x")])
    assert ids(retrieve("secret", "manager", DENSE, store=store)) == ["m#0", "u#0"]


def test_source_types_filter():
    store = FakeStore([make_doc("mail:a#0", "x", source_type="mail"),
                       make_doc("file:b.pdf#0", "y", source_type="pdf")])
    cfg = PipelineConfig(name="t-pdf", retrieval="dense", rerank=False, source_types=("pdf",))
    assert ids(retrieve("q", "user", cfg, store=store)) == ["file:b.pdf#0"]


def test_hybrid_surfaces_keyword_doc_missing_from_dense_top():
    docs = [make_doc(f"d{i}#0", f"filler text {i}") for i in range(10)]
    docs.append(make_doc("kw#0", "The VPN token must be renewed every 90 days."))
    store = FakeStore(docs, dense_order=[f"d{i}#0" for i in range(10)])
    assert "kw#0" not in ids(retrieve("VPN token", "user", DENSE, store=store))
    assert "kw#0" in ids(retrieve("VPN token", "user", HYBRID, store=store))


def test_rerank_path_reorders_pool_and_sets_score():
    docs = [make_doc("a#0", "nothing"), make_doc("b#0", "vpn"), make_doc("c#0", "vpn vpn vpn")]
    rerank_mod.set_reranker(FakeReranker("vpn"))
    cfg = PipelineConfig(name="t-rr", retrieval="dense", rerank=True, k=2)
    out = retrieve("vpn", "user", cfg, store=FakeStore(docs))
    assert ids(out) == ["c#0", "b#0"]
    assert out[0].metadata["score"] == pytest.approx(3.0)


def test_results_are_copies_with_score():
    doc = make_doc("a#0", "x")
    out = retrieve("x", "user", DENSE, store=FakeStore([doc]))
    assert out[0] is not doc
    assert "score" in out[0].metadata and "score" not in doc.metadata


def test_empty_store_and_invalid_role():
    assert retrieve("q", "user", DENSE, store=FakeStore([])) == []
    with pytest.raises(ValueError):
        retrieve("q", "admin", DENSE, store=FakeStore([make_doc("a#0", "x")]))
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/retrieval/test_retrieve.py -q`
Expected: FAIL (M1's dense `retrieve` ignores RBAC expansion / hybrid / rerank, or import error).

- [ ] **Step 3: Implement**

`app/kmu_rag/retrieval/retrieve.py`:
```python
"""Final retrieval: RBAC pre-filter, dense | hybrid (RRF), optional re-ranking."""
from __future__ import annotations

from typing import Callable

from langchain_core.documents import Document

from kmu_rag.config import PipelineConfig
from kmu_rag.ingestion.store import IndexStore, get_store
from kmu_rag.retrieval.bm25 import get_bm25
from kmu_rag.retrieval.fusion import rrf
from kmu_rag.retrieval.rerank import rerank
from kmu_rag.types import ROLES

RERANK_POOL = 20
CANDIDATE_FACTOR = 8


def _allowed(role: str, config: PipelineConfig) -> Callable[[Document], bool]:
    types = set(config.source_types) if config.source_types else None

    def ok(doc: Document) -> bool:
        md = doc.metadata
        if role not in (md.get("access_roles") or []):
            return False
        return types is None or md.get("source_type") in types

    return ok


def _key(doc: Document) -> str:
    return doc.metadata.get("chunk_id") or str(id(doc))


def _dense_candidates(store, question: str, n: int,
                      ok: Callable[[Document], bool]) -> list[tuple[Document, float]]:
    """Fetch n*8 candidates, filter, and expand x4 until n allowed docs or the store is exhausted."""
    total = len(store.all_docs())
    fetch = n * CANDIDATE_FACTOR
    while True:
        hits = store.dense_search(question, min(fetch, total))
        kept = [(d, s) for d, s in hits if ok(d)]
        if len(kept) >= n or fetch >= total:
            return kept[:n]
        fetch *= 4


def _with_score(doc: Document, score: float) -> Document:
    return Document(page_content=doc.page_content, metadata={**doc.metadata, "score": float(score)})


def retrieve(question: str, role: str, config: PipelineConfig,
             store: IndexStore | None = None) -> list[Document]:
    if role not in ROLES:
        raise ValueError(f"Unknown role {role!r}")
    store = store if store is not None else get_store(config.index_key())
    if store.is_empty():
        return []
    ok = _allowed(role, config)
    pool = max(config.k, RERANK_POOL if config.rerank else config.k)

    dense = _dense_candidates(store, question, pool, ok)
    if config.retrieval == "hybrid":
        sparse = get_bm25(store).search(question, pool, allowed=ok)
        by_key: dict[str, Document] = {}
        for doc, _ in dense + sparse:
            by_key.setdefault(_key(doc), doc)
        fused = rrf([[_key(d) for d, _ in dense], [_key(d) for d, _ in sparse]])
        candidates = [(by_key[key], score) for key, score in fused[:pool]]
    else:
        candidates = dense

    if config.rerank and candidates:
        return rerank(question, [d for d, _ in candidates], config.k)
    return [_with_score(d, s) for d, s in candidates[:config.k]]
```

Replace `app/kmu_rag/retrieval/__init__.py`:
```python
"""Retrieval package: `retrieve()` is the single entry point."""
from kmu_rag.retrieval.retrieve import retrieve

__all__ = ["retrieve"]
```

If Task 1 Step 2 showed M1's `retrieve` in another module (e.g. `app/kmu_rag/retrieval/dense.py`), delete that module (`git rm <path>`) and fix any import of it: `grep -rn "retrieval.dense\|from kmu_rag.retrieval import" app tests` — every caller must import `from kmu_rag.retrieval import retrieve`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/retrieval -q`
Expected: `21 passed` (4 fusion + 6 bm25 + 4 rerank + 7 retrieve), plus any M1 tests already in this folder — all must pass.

- [ ] **Step 5: Run the full suite**

Run: `uv run pytest -q`
Expected: all pass (M1's S0 graph calls `retrieve` with the same signature).

- [ ] **Step 6: Commit**

```bash
git add -A app/kmu_rag/retrieval tests/retrieval
git commit -m "feat: final retrieve() with RBAC pre-filter, hybrid RRF and rerank

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: Debug CLI and real-data smoke check

**Files:**
- Create: `app/kmu_rag/retrieval/__main__.py`

- [ ] **Step 1: Implement the CLI**

`app/kmu_rag/retrieval/__main__.py`:
```python
"""Debug CLI: uv run python -m kmu_rag.retrieval "<frage>" --preset R3 --role user"""
from __future__ import annotations

import argparse

from kmu_rag.config import get_preset
from kmu_rag.retrieval import retrieve
from kmu_rag.types import ROLES


def main() -> None:
    parser = argparse.ArgumentParser(description="Show top-k retrieval results for a question")
    parser.add_argument("question")
    parser.add_argument("--preset", default="R3")
    parser.add_argument("--role", default="user", choices=ROLES)
    args = parser.parse_args()

    config = get_preset(args.preset)
    docs = retrieve(args.question, args.role, config)
    print(f"Preset {config.name} ({config.index_key()}, {config.retrieval}, "
          f"rerank={config.rerank}) role={args.role}: {len(docs)} results")
    for i, doc in enumerate(docs, start=1):
        md = doc.metadata
        snippet = " ".join(doc.page_content.split())[:160]
        print(f"[{i}] {md.get('score', 0):.4f} {md['chunk_id']} roles={md['access_roles']}")
        print(f"    {snippet}")


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Build the indexes for R presets (needs HF model download, CPU is fine)**

Run:
```bash
make sync
```
Expected: SyncReports for `fixed-base` and `structure-base` with `chunks > 0`. (`structure-finetuned` may report an error/skip before M7 — acceptable.)

- [ ] **Step 3: Smoke-check each R preset on a known question**

Run:
```bash
for p in R0 R1 R2 R3; do PYTHONPATH=app uv run python -m kmu_rag.retrieval "How many sick days do employees get per year?" --preset $p --role user; done
```
Expected: each prints 5 results; `HRPolicies_ElectricInc.pdf` appears among them for R1–R3 (first run of R3 downloads `BAAI/bge-reranker-base`).

- [ ] **Step 4: Smoke-check RBAC on real data**

Run:
```bash
PYTHONPATH=app uv run python -m kmu_rag.retrieval "Report 2025 revenue" --preset R3 --role user | grep -c "Report_25" ; \
PYTHONPATH=app uv run python -m kmu_rag.retrieval "Report 2025 revenue" --preset R3 --role manager | grep -c "Report_25"
```
Expected: first number `0` (Report_25.pdf is manager-only per `sources.yaml`), second number `≥ 1`.

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/retrieval/__main__.py
git commit -m "feat: retrieval debug CLI

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

> **Milestone: Retrieval** - state must be checkpointed here before continuing.
