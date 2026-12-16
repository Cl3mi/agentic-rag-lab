# M7 — Embedding Fine-Tuning

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Read `00-index.md` (conventions + contracts) first.

**Goal:** Fine-tune `intfloat/multilingual-e5-base` on synthetic question↔chunk pairs from the Electric Inc corpus, measure base vs. fine-tuned on held-out documents, and make `embedding=finetuned` (presets R4/S1/S2) usable.

**Prerequisites:** M1–M6 complete. The `structure-base` index is populated (`PYTHONPATH=app uv run python -m kmu_rag.ingestion.sync --index structure-base` has run against the seeded stack). Ollama is reachable with `llama3.2:3b`. NVIDIA GPU with CUDA visible to PyTorch (`uv run python -c "import torch;print(torch.cuda.is_available())"` → `True`); CPU works but is slow.

**Contract additions (owned by this milestone):**
- `kmu_rag/eval/__init__.py` and `kmu_rag/eval/metrics.py` with the core IR functions `reciprocal_rank`, `recall_at_k`, `precision_at_k`, `ndcg_at_k`, `dedupe` (ported from legacy `app/evaluation/metrics.py`). M8 extends this module; it does not recreate it.
- `kmu_rag/finetune/pairs.py`: `Pair`, `parse_questions`, `split_by_document`, `read_jsonl`, `write_jsonl`.
- Runtime files: `var/finetune/pairs.jsonl`, `var/finetune/train.jsonl`, `var/finetune/test.jsonl`; model dir `models/e5-electric-ft` (= `settings.embed_model_finetuned`); metrics `results/finetune/metrics.json`.

**Architecture:** Pure logic (parsing, splitting, metrics) lives in small modules with unit tests. Three thin CLIs — `generate_pairs`, `train`, `evaluate` — wire that logic to the index store, Ollama and sentence-transformers. The fine-tuned model is saved without prefixes baked in; `E5Embeddings` (M1) adds `query: `/`passage: ` at runtime, and training uses the same prefixes so both sides match.

**Tech Stack:** sentence-transformers ≥3 (`SentenceTransformerTrainer`, `MultipleNegativesRankingLoss`), `datasets`, `accelerate`, numpy, LangChain `ChatOllama` via `kmu_rag.llm.get_chat`.

---

## File map

| Path | Action | Responsibility |
|---|---|---|
| `app/kmu_rag/eval/__init__.py` | Create | package marker |
| `app/kmu_rag/eval/metrics.py` | Create | IR metric functions (shared with M8) |
| `app/kmu_rag/finetune/__init__.py` | Create | package marker |
| `app/kmu_rag/finetune/pairs.py` | Create | `Pair`, LLM-output parsing, doc-level split, JSONL io |
| `app/kmu_rag/finetune/generate_pairs.py` | Create | CLI: questions per chunk via Ollama, resumable, writes split |
| `app/kmu_rag/finetune/train.py` | Create | CLI: MNRL fine-tune → `models/e5-electric-ft` |
| `app/kmu_rag/finetune/evaluate.py` | Create | CLI: held-out Recall@1/5 + MRR, base vs fine-tuned |
| `tests/eval/__init__.py`, `tests/finetune/__init__.py` | Create | empty |
| `tests/eval/test_metrics.py` | Create | metric unit tests |
| `tests/finetune/test_pairs.py` | Create | parsing + split tests |
| `tests/finetune/test_generate_pairs.py` | Create | resumable generation loop test (no Ollama) |
| `tests/finetune/test_evaluate.py` | Create | ranking/metrics glue test (no model) |
| `Makefile` | Modify | `finetune` target |
| `pyproject.toml` / `uv.lock` | Modify | add `datasets`, `accelerate` |

---

### Task 1: Shared IR metrics module

**Files:**
- Create: `app/kmu_rag/eval/__init__.py`, `app/kmu_rag/eval/metrics.py`
- Create: `tests/eval/__init__.py`, `tests/eval/test_metrics.py`

- [ ] **Step 1: Write the failing tests**

`tests/eval/__init__.py`: empty file.

`tests/eval/test_metrics.py`:

```python
import math

import pytest

from kmu_rag.eval.metrics import dedupe, ndcg_at_k, precision_at_k, recall_at_k, reciprocal_rank


def test_dedupe_keeps_first_occurrence_order():
    assert dedupe(["a", "b", "a", "c", "b"]) == ["a", "b", "c"]


def test_reciprocal_rank_first_hit_position():
    assert reciprocal_rank(["x", "y", "a"], {"a"}) == pytest.approx(1 / 3)
    assert reciprocal_rank(["a"], {"a"}) == 1.0
    assert reciprocal_rank(["x", "y"], {"a"}) == 0.0


def test_recall_at_k():
    assert recall_at_k(["a", "x", "b"], {"a", "b"}, 1) == 0.5
    assert recall_at_k(["a", "x", "b"], {"a", "b"}, 3) == 1.0
    assert recall_at_k(["a"], set(), 5) == 0.0


def test_precision_at_k():
    assert precision_at_k(["a", "x"], {"a"}, 2) == 0.5
    assert precision_at_k([], {"a"}, 5) == 0.0


def test_ndcg_perfect_and_partial():
    assert ndcg_at_k(["a", "b"], {"a", "b"}, 5) == pytest.approx(1.0)
    # one relevant doc at rank 2: DCG = 1/log2(3), IDCG = 1
    assert ndcg_at_k(["x", "a"], {"a"}, 5) == pytest.approx(1 / math.log2(3))
    assert ndcg_at_k(["x"], set(), 5) == 0.0
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/eval/test_metrics.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'kmu_rag.eval'`

- [ ] **Step 3: Implement**

`app/kmu_rag/eval/__init__.py`: empty file.

`app/kmu_rag/eval/metrics.py`:

```python
"""Information-retrieval metrics (binary relevance).

Ported from the legacy app/evaluation/metrics.py. Inputs are ranked id lists
(source ids or chunk ids) and the set of relevant ids.
"""

from __future__ import annotations

import math
from collections.abc import Iterable


def dedupe(ids: Iterable[str]) -> list[str]:
    """Keep the first occurrence of every id, preserving rank order."""
    seen: set[str] = set()
    out: list[str] = []
    for i in ids:
        if i not in seen:
            seen.add(i)
            out.append(i)
    return out


def reciprocal_rank(ranked: list[str], relevant: set[str]) -> float:
    for pos, doc_id in enumerate(ranked, start=1):
        if doc_id in relevant:
            return 1.0 / pos
    return 0.0


def recall_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    if not relevant:
        return 0.0
    return sum(1 for d in ranked[:k] if d in relevant) / len(relevant)


def precision_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    top = ranked[:k]
    if not top:
        return 0.0
    return sum(1 for d in top if d in relevant) / len(top)


def ndcg_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    if not relevant:
        return 0.0
    dcg = sum(1.0 / math.log2(pos + 1) for pos, d in enumerate(ranked[:k], start=1) if d in relevant)
    idcg = sum(1.0 / math.log2(pos + 1) for pos in range(1, min(len(relevant), k) + 1))
    return dcg / idcg if idcg else 0.0
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/eval/test_metrics.py -q`
Expected: `5 passed`

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/eval tests/eval
git commit -m "feat(eval): shared IR metrics module

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Pair parsing, doc-level split, JSONL io

**Files:**
- Create: `app/kmu_rag/finetune/__init__.py`, `app/kmu_rag/finetune/pairs.py`
- Create: `tests/finetune/__init__.py`, `tests/finetune/test_pairs.py`

- [ ] **Step 1: Write the failing tests**

`tests/finetune/__init__.py`: empty file.

`tests/finetune/test_pairs.py`:

```python
from kmu_rag.finetune.pairs import Pair, parse_questions, read_jsonl, split_by_document, write_jsonl


def _pairs(n_docs: int, per_doc: int = 3) -> list[Pair]:
    return [
        Pair(question=f"q{d}-{i}?", passage=f"passage {d}", chunk_id=f"file:d{d}.pdf#{i}", source_id=f"file:d{d}.pdf")
        for d in range(n_docs)
        for i in range(per_doc)
    ]


def test_parse_questions_dict_form():
    raw = '{"questions": ["Wie viele Urlaubstage gibt es?", "How many sick days are granted?"]}'
    assert parse_questions(raw) == ["Wie viele Urlaubstage gibt es?", "How many sick days are granted?"]


def test_parse_questions_list_form_and_limit():
    raw = '["Frage eins ist hier?", "Frage zwei ist hier?", "Frage drei ist hier?", "Frage vier ist hier?"]'
    assert len(parse_questions(raw)) == 3


def test_parse_questions_json_embedded_in_prose():
    raw = 'Sure! Here you go:\n{"questions": ["Was ist die Mission von Electric Inc?"]}\nHope this helps.'
    assert parse_questions(raw) == ["Was ist die Mission von Electric Inc?"]


def test_parse_questions_falls_back_to_question_lines():
    raw = "1. Wer ist für IT-Support zuständig?\n2) What is the helpdesk extension?\nnot a question"
    assert parse_questions(raw) == ["Wer ist für IT-Support zuständig?", "What is the helpdesk extension?"]


def test_parse_questions_garbage_returns_empty():
    assert parse_questions("") == []
    assert parse_questions("{not json at all") == []
    assert parse_questions('{"questions": [1, null, "x?"]}') == []  # too short / not strings


def test_parse_questions_dedupes():
    raw = '{"questions": ["Wie lange gilt das NDA?", "wie lange gilt das NDA?"]}'
    assert parse_questions(raw) == ["Wie lange gilt das NDA?"]


def test_split_never_leaks_a_document():
    pairs = _pairs(10)
    train, test = split_by_document(pairs, test_ratio=0.2, seed=42)
    train_docs = {p.source_id for p in train}
    test_docs = {p.source_id for p in test}
    assert train_docs.isdisjoint(test_docs)
    assert len(train) + len(test) == len(pairs)
    assert len(test_docs) == 2


def test_split_is_deterministic_and_keeps_one_test_doc():
    pairs = _pairs(3)
    a = split_by_document(pairs, test_ratio=0.2, seed=7)
    b = split_by_document(list(reversed(pairs)), test_ratio=0.2, seed=7)
    assert {p.source_id for p in a[1]} == {p.source_id for p in b[1]}
    assert len({p.source_id for p in a[1]}) == 1


def test_jsonl_roundtrip(tmp_path):
    path = tmp_path / "p.jsonl"
    pairs = _pairs(2, 1)
    write_jsonl(path, pairs)
    assert read_jsonl(path) == pairs
    assert read_jsonl(tmp_path / "missing.jsonl") == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/finetune/test_pairs.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'kmu_rag.finetune'`

- [ ] **Step 3: Implement**

`app/kmu_rag/finetune/__init__.py`: empty file.

`app/kmu_rag/finetune/pairs.py`:

```python
"""Synthetic training pairs: parsing LLM output, document-level split, JSONL io."""

from __future__ import annotations

import json
import random
import re
from dataclasses import asdict, dataclass
from pathlib import Path

MAX_QUESTIONS = 3
_MIN_LEN, _MAX_LEN = 8, 300
_QUESTION_LINE = re.compile(r"^\s*(?:[-*•]|\d+[.)])?\s*(.+\?)\s*$")


@dataclass(frozen=True)
class Pair:
    question: str
    passage: str
    chunk_id: str
    source_id: str


def _clean(candidates: list) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for c in candidates:
        if not isinstance(c, str):
            continue
        q = c.strip()
        if not (_MIN_LEN <= len(q) <= _MAX_LEN):
            continue
        key = q.casefold()
        if key in seen:
            continue
        seen.add(key)
        out.append(q)
    return out[:MAX_QUESTIONS]


def _from_json(value) -> list | None:
    if isinstance(value, dict):
        value = value.get("questions")
    return value if isinstance(value, list) else None


def parse_questions(raw: str) -> list[str]:
    """Extract up to 3 questions from an LLM response; never raises."""
    if not raw or not raw.strip():
        return []
    try:
        found = _from_json(json.loads(raw))
        if found is not None:
            return _clean(found)
    except json.JSONDecodeError:
        pass
    for pattern in (r"\{.*\}", r"\[.*\]"):
        m = re.search(pattern, raw, flags=re.DOTALL)
        if m:
            try:
                found = _from_json(json.loads(m.group(0)))
                if found is not None:
                    return _clean(found)
            except json.JSONDecodeError:
                continue
    lines = [m.group(1) for line in raw.splitlines() if (m := _QUESTION_LINE.match(line))]
    return _clean(lines)


def split_by_document(pairs: list[Pair], test_ratio: float = 0.2, seed: int = 42) -> tuple[list[Pair], list[Pair]]:
    """Split so that all pairs of one source document land on the same side."""
    docs = sorted({p.source_id for p in pairs})
    rng = random.Random(seed)
    rng.shuffle(docs)
    n_test = max(1, round(len(docs) * test_ratio)) if len(docs) > 1 else 0
    test_docs = set(docs[:n_test])
    train = [p for p in pairs if p.source_id not in test_docs]
    test = [p for p in pairs if p.source_id in test_docs]
    return train, test


def write_jsonl(path: Path, pairs: list[Pair]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for p in pairs:
            f.write(json.dumps(asdict(p), ensure_ascii=False) + "\n")


def append_jsonl(path: Path, pairs: list[Pair]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        for p in pairs:
            f.write(json.dumps(asdict(p), ensure_ascii=False) + "\n")


def read_jsonl(path: Path) -> list[Pair]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return [Pair(**json.loads(line)) for line in f if line.strip()]
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/finetune/test_pairs.py -q`
Expected: `9 passed`

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/finetune tests/finetune
git commit -m "feat(finetune): pair parsing and document-level split

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Resumable pair generation CLI

**Files:**
- Create: `app/kmu_rag/finetune/generate_pairs.py`
- Create: `tests/finetune/test_generate_pairs.py`

- [ ] **Step 1: Write the failing test**

`tests/finetune/test_generate_pairs.py`:

```python
from langchain_core.documents import Document

from kmu_rag.finetune.generate_pairs import eligible_docs, generate_for_docs
from kmu_rag.finetune.pairs import read_jsonl


def _doc(cid: str, text: str, stype: str = "pdf") -> Document:
    return Document(page_content=text, metadata={"chunk_id": cid, "source_id": cid.split("#")[0], "source_type": stype})


def test_eligible_docs_skips_short_and_tabular():
    docs = [
        _doc("file:a.pdf#0", "x" * 200),
        _doc("file:a.pdf#1", "too short"),
        _doc("csv:r.csv#0", "y" * 200, stype="csv"),
        _doc("sql:staff#0", "z" * 200, stype="sql"),
    ]
    assert [d.metadata["chunk_id"] for d in eligible_docs(docs)] == ["file:a.pdf#0"]


def test_generate_is_resumable_and_skips_failures(tmp_path):
    out = tmp_path / "pairs.jsonl"
    docs = [_doc(f"file:a.pdf#{i}", f"Passage number {i} " * 20) for i in range(3)]
    calls: list[str] = []

    def ask(prompt: str) -> str:
        calls.append(prompt)
        if "Passage number 1" in prompt:
            return "garbage"
        return '{"questions": ["Was steht in dieser Passage?", "What does this passage say?"]}'

    n = generate_for_docs(docs, ask, out)
    assert n == 4  # chunk 1 produced nothing
    assert len(calls) == 3

    calls.clear()
    n2 = generate_for_docs(docs, ask, out)
    assert len(calls) == 1  # only the failed chunk is retried
    assert n2 == 0
    assert len(read_jsonl(out)) == 4
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/finetune/test_generate_pairs.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'kmu_rag.finetune.generate_pairs'`

- [ ] **Step 3: Implement**

`app/kmu_rag/finetune/generate_pairs.py`:

```python
"""Generate synthetic question↔chunk pairs with the local LLM.

Usage: PYTHONPATH=app uv run python -m kmu_rag.finetune.generate_pairs [--index structure-base] [--limit N]
Resumable: chunks that already have pairs in var/finetune/pairs.jsonl are skipped.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from pathlib import Path

from langchain_core.documents import Document
from langchain_core.messages import HumanMessage, SystemMessage

from kmu_rag.finetune.pairs import Pair, append_jsonl, parse_questions, read_jsonl, split_by_document, write_jsonl
from kmu_rag.ingestion.store import get_store
from kmu_rag.llm import get_chat
from kmu_rag.settings import get_settings

MIN_CHARS = 120
SKIP_TYPES = {"csv", "sql"}  # tabular chunks make poor retrieval questions

SYSTEM = (
    "You write search questions for an internal company knowledge base. "
    "Given a PASSAGE, write exactly 3 questions an employee might type to find this passage: "
    "2 questions in German and 1 question in English. Each question must be answerable from the passage alone, "
    "must not quote it verbatim and must not mention 'the passage' or 'the text'. "
    'Respond only with JSON: {"questions": ["...", "...", "..."]}'
)


def eligible_docs(docs: list[Document]) -> list[Document]:
    return [
        d for d in docs
        if len(d.page_content) >= MIN_CHARS and d.metadata.get("source_type") not in SKIP_TYPES
    ]


def generate_for_docs(docs: list[Document], ask: Callable[[str], str], out_path: Path) -> int:
    """Ask the LLM for questions for every doc not yet in out_path. Returns number of new pairs."""
    done = {p.chunk_id for p in read_jsonl(out_path)}
    added = 0
    todo = [d for d in docs if d.metadata["chunk_id"] not in done]
    for i, doc in enumerate(todo, start=1):
        questions = parse_questions(ask(f"PASSAGE:\n{doc.page_content}"))
        pairs = [
            Pair(question=q, passage=doc.page_content, chunk_id=doc.metadata["chunk_id"], source_id=doc.metadata["source_id"])
            for q in questions
        ]
        append_jsonl(out_path, pairs)
        added += len(pairs)
        print(f"[{i}/{len(todo)}] {doc.metadata['chunk_id']}: {len(pairs)} questions")
    return added


def _ollama_ask() -> Callable[[str], str]:
    chat = get_chat(json_mode=True, temperature=0.7)

    def ask(prompt: str) -> str:
        try:
            return chat.invoke([SystemMessage(content=SYSTEM), HumanMessage(content=prompt)]).content
        except Exception as exc:  # network hiccup: skip this chunk, a re-run retries it
            print(f"  LLM error: {exc}")
            return ""

    return ask


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--index", default="structure-base")
    parser.add_argument("--limit", type=int, default=None, help="only the first N eligible chunks (smoke test)")
    parser.add_argument("--test-ratio", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    out_dir = get_settings().var_dir / "finetune"
    pairs_path = out_dir / "pairs.jsonl"
    store = get_store(args.index)
    if store.is_empty():
        raise SystemExit(f"Index {args.index} is empty — run: PYTHONPATH=app uv run python -m kmu_rag.ingestion.sync --index {args.index}")

    docs = eligible_docs(store.all_docs())
    if args.limit:
        docs = docs[: args.limit]
    added = generate_for_docs(docs, _ollama_ask(), pairs_path)

    pairs = read_jsonl(pairs_path)
    train, test = split_by_document(pairs, test_ratio=args.test_ratio, seed=args.seed)
    write_jsonl(out_dir / "train.jsonl", train)
    write_jsonl(out_dir / "test.jsonl", test)
    print(
        f"new pairs: {added}; total: {len(pairs)}; train: {len(train)} "
        f"({len({p.source_id for p in train})} docs); test: {len(test)} ({len({p.source_id for p in test})} docs)"
    )


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/finetune -q`
Expected: `11 passed`

- [ ] **Step 5: Smoke-run against Ollama (manual, needs stack)**

Run: `PYTHONPATH=app uv run python -m kmu_rag.finetune.generate_pairs --limit 3`
Expected: three lines `[i/3] <chunk_id>: 2|3 questions` and a final line `new pairs: N; total: N; train: …; test: …`. Inspect: `head -3 var/finetune/pairs.jsonl` shows German and English questions that make sense for the passage. If questions are nonsense, fix the prompt in `SYSTEM` before the full run.

- [ ] **Step 6: Commit**

```bash
git add app/kmu_rag/finetune/generate_pairs.py tests/finetune/test_generate_pairs.py
git commit -m "feat(finetune): resumable synthetic pair generation

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Training CLI

**Files:**
- Create: `app/kmu_rag/finetune/train.py`
- Modify: `pyproject.toml`, `uv.lock` (via `uv add`)

- [ ] **Step 1: Add dependencies**

Run: `uv add "datasets>=2.19" "accelerate>=0.30"`
Expected: `pyproject.toml` lists both; `uv.lock` updated. (`sentence-transformers` is already a dependency from M1's embeddings; verify with `grep sentence-transformers pyproject.toml` — if missing, `uv add "sentence-transformers>=3.0"`.)

- [ ] **Step 2: Implement**

`app/kmu_rag/finetune/train.py`:

```python
"""Fine-tune the e5 embedding model with MultipleNegativesRankingLoss.

Usage: PYTHONPATH=app uv run python -m kmu_rag.finetune.train [--epochs 3] [--batch-size 16] [--loss mnrl|cached]
Free the GPU first: docker compose exec ollama ollama stop llama3.2:3b
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import torch
from datasets import Dataset
from sentence_transformers import SentenceTransformer, SentenceTransformerTrainer, SentenceTransformerTrainingArguments
from sentence_transformers.losses import CachedMultipleNegativesRankingLoss, MultipleNegativesRankingLoss
from sentence_transformers.training_args import BatchSamplers

from kmu_rag.finetune.pairs import read_jsonl
from kmu_rag.settings import get_settings


def build_dataset(train_path: Path) -> Dataset:
    pairs = read_jsonl(train_path)
    if not pairs:
        raise SystemExit(f"No training pairs in {train_path} — run kmu_rag.finetune.generate_pairs first")
    return Dataset.from_dict({
        "anchor": [f"query: {p.question}" for p in pairs],
        "positive": [f"passage: {p.passage}" for p in pairs],
    })


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--lr", type=float, default=2e-5)
    parser.add_argument("--max-seq-length", type=int, default=256)
    parser.add_argument("--loss", choices=["mnrl", "cached"], default="mnrl",
                        help="cached = CachedMNRL (same effective batch, far less VRAM) — use on CUDA OOM")
    args = parser.parse_args()

    settings = get_settings()
    out_dir = Path(settings.embed_model_finetuned)
    work_dir = settings.var_dir / "finetune"
    dataset = build_dataset(work_dir / "train.jsonl")

    cuda = torch.cuda.is_available()
    print(f"pairs: {len(dataset)}; device: {'cuda' if cuda else 'cpu'}; base: {settings.embed_model_base}")
    model = SentenceTransformer(settings.embed_model_base, device="cuda" if cuda else "cpu")
    model.max_seq_length = args.max_seq_length

    loss = (
        CachedMultipleNegativesRankingLoss(model, mini_batch_size=4)
        if args.loss == "cached"
        else MultipleNegativesRankingLoss(model)
    )
    training_args = SentenceTransformerTrainingArguments(
        output_dir=str(work_dir / "checkpoints"),
        num_train_epochs=args.epochs,
        per_device_train_batch_size=args.batch_size,
        learning_rate=args.lr,
        warmup_ratio=0.1,
        fp16=cuda,
        batch_sampler=BatchSamplers.NO_DUPLICATES,  # duplicate passages in a batch would be false negatives
        save_strategy="no",
        logging_steps=10,
        report_to="none",
        seed=42,
    )
    started = time.time()
    SentenceTransformerTrainer(model=model, args=training_args, train_dataset=dataset, loss=loss).train()
    out_dir.mkdir(parents=True, exist_ok=True)
    model.save(str(out_dir))
    info = {
        "base_model": settings.embed_model_base,
        "pairs": len(dataset),
        "epochs": args.epochs,
        "batch_size": args.batch_size,
        "loss": args.loss,
        "lr": args.lr,
        "max_seq_length": args.max_seq_length,
        "device": "cuda" if cuda else "cpu",
        "train_seconds": round(time.time() - started, 1),
    }
    (out_dir / "training_info.json").write_text(json.dumps(info, indent=2))
    print(f"saved fine-tuned model to {out_dir}: {info}")


if __name__ == "__main__":
    main()
```

- [ ] **Step 3: Verify the module imports**

Run: `PYTHONPATH=app uv run python -c "import kmu_rag.finetune.train as t; print(t.build_dataset.__name__)"`
Expected: `build_dataset`

- [ ] **Step 4: Commit**

```bash
git add app/kmu_rag/finetune/train.py pyproject.toml uv.lock
git commit -m "feat(finetune): MNRL training CLI for e5

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Held-out evaluation CLI

**Files:**
- Create: `app/kmu_rag/finetune/evaluate.py`
- Create: `tests/finetune/test_evaluate.py`

- [ ] **Step 1: Write the failing test**

`tests/finetune/test_evaluate.py`:

```python
import numpy as np

from kmu_rag.finetune.evaluate import rank_corpus, score_rankings


def test_rank_corpus_orders_by_cosine():
    corpus_ids = ["c1", "c2", "c3"]
    corpus = np.array([[1.0, 0.0], [0.0, 1.0], [0.7, 0.7]])
    queries = np.array([[0.0, 2.0], [1.0, 0.1]])
    ranked = rank_corpus(queries, corpus, corpus_ids, top_k=2)
    assert ranked == [["c2", "c3"], ["c1", "c3"]]


def test_score_rankings_chunk_and_source_level():
    ranked = [["file:a#0", "file:b#0"], ["file:b#1", "file:a#2"]]
    gold_chunks = ["file:a#0", "file:a#1"]
    m = score_rankings(ranked, gold_chunks)
    assert m["n"] == 2
    assert m["chunk_recall@1"] == 0.5
    assert m["chunk_mrr"] == 0.5
    # source level: query 2's gold source file:a is at rank 2
    assert m["source_recall@1"] == 0.5
    assert m["source_recall@5"] == 1.0
    assert m["source_mrr"] == 0.75
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/finetune/test_evaluate.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'kmu_rag.finetune.evaluate'`

- [ ] **Step 3: Implement**

`app/kmu_rag/finetune/evaluate.py`:

```python
"""Held-out retrieval metrics: base vs fine-tuned embedding model.

Queries: var/finetune/test.jsonl (documents never seen in training).
Corpus: all chunks of the structure index (embedded once per model).
Usage: PYTHONPATH=app uv run python -m kmu_rag.finetune.evaluate
Writes results/finetune/metrics.json.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from kmu_rag.eval.metrics import dedupe, recall_at_k, reciprocal_rank
from kmu_rag.finetune.pairs import read_jsonl
from kmu_rag.ingestion.embeddings import get_embedder
from kmu_rag.ingestion.store import get_store
from kmu_rag.settings import get_settings


def _source(chunk_id: str) -> str:
    return chunk_id.rsplit("#", 1)[0]


def rank_corpus(queries: np.ndarray, corpus: np.ndarray, corpus_ids: list[str], top_k: int = 20) -> list[list[str]]:
    q = queries / np.linalg.norm(queries, axis=1, keepdims=True)
    c = corpus / np.linalg.norm(corpus, axis=1, keepdims=True)
    sims = q @ c.T
    order = np.argsort(-sims, axis=1)[:, :top_k]
    return [[corpus_ids[j] for j in row] for row in order]


def score_rankings(ranked: list[list[str]], gold_chunks: list[str]) -> dict[str, float]:
    n = len(ranked)
    m: dict[str, float] = {"n": n}
    for level in ("chunk", "source"):
        r1 = r5 = mrr = 0.0
        for ids, gold in zip(ranked, gold_chunks, strict=True):
            if level == "source":
                ids, gold = dedupe(_source(i) for i in ids), _source(gold)
            rel = {gold}
            r1 += recall_at_k(ids, rel, 1)
            r5 += recall_at_k(ids, rel, 5)
            mrr += reciprocal_rank(ids, rel)
        m[f"{level}_recall@1"] = round(r1 / n, 4) if n else 0.0
        m[f"{level}_recall@5"] = round(r5 / n, 4) if n else 0.0
        m[f"{level}_mrr"] = round(mrr / n, 4) if n else 0.0
    return m


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--index", default="structure-base", help="chunk corpus to search")
    parser.add_argument("--out", default="results/finetune/metrics.json")
    args = parser.parse_args()

    settings = get_settings()
    test = read_jsonl(settings.var_dir / "finetune" / "test.jsonl")
    if not test:
        raise SystemExit("No test pairs — run kmu_rag.finetune.generate_pairs first")
    if not Path(settings.embed_model_finetuned).exists():
        raise SystemExit(f"{settings.embed_model_finetuned} missing — run kmu_rag.finetune.train first")

    docs = get_store(args.index).all_docs()
    corpus_ids = [d.metadata["chunk_id"] for d in docs]
    texts = [d.page_content for d in docs]
    results: dict[str, dict] = {}
    for kind in ("base", "finetuned"):
        emb = get_embedder(kind)
        corpus = np.array(emb.embed_documents(texts))
        queries = np.array([emb.embed_query(p.question) for p in test])
        results[kind] = score_rankings(rank_corpus(queries, corpus, corpus_ids), [p.chunk_id for p in test])
        print(kind, results[kind])

    payload = {
        "test_pairs": len(test),
        "test_documents": sorted({p.source_id for p in test}),
        "corpus_chunks": len(docs),
        "models": {"base": settings.embed_model_base, "finetuned": settings.embed_model_finetuned},
        "metrics": results,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/finetune -q`
Expected: `13 passed`

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/finetune/evaluate.py tests/finetune/test_evaluate.py
git commit -m "feat(finetune): held-out base vs fine-tuned retrieval metrics

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: `make finetune` and the full run

**Files:**
- Modify: `Makefile`

- [ ] **Step 1: Add the target**

Append to `Makefile` (the Makefile from M1 already exports `PYTHONPATH=app`; recipe lines must be indented with a TAB):

```makefile
.PHONY: finetune
finetune:
	uv run python -m kmu_rag.finetune.generate_pairs
	docker compose exec ollama ollama stop llama3.2:3b || true
	uv run python -m kmu_rag.finetune.train
	uv run python -m kmu_rag.finetune.evaluate
	uv run python -m kmu_rag.ingestion.sync --index structure-finetuned
```

- [ ] **Step 2: Run it (needs the stack: `make up`, seeded, `structure-base` synced)**

Run: `make finetune`
Expected, in order:
- generation lines for every eligible chunk, ending `new pairs: … total: … train: … test: …` (expect a few hundred pairs; generation takes roughly 2–5 s per chunk);
- trainer loss logs every 10 steps, decreasing, then `saved fine-tuned model to models/e5-electric-ft`;
- two metric lines `base {...}` and `finetuned {...}` then `wrote results/finetune/metrics.json`;
- a SyncReport for `structure-finetuned` with `chunks` > 0.

If training fails with `CUDA out of memory`: confirm Ollama released the GPU (`nvidia-smi` shows no `ollama` process), then rerun only the training with `PYTHONPATH=app uv run python -m kmu_rag.finetune.train --loss cached` and continue with the evaluate and sync commands from the Makefile by hand.

- [ ] **Step 3: Verify the results honestly**

Run: `cat results/finetune/metrics.json`
Expected: JSON with `metrics.base` and `metrics.finetuned`, each having `chunk_recall@1`, `chunk_recall@5`, `chunk_mrr`, `source_recall@1`, `source_recall@5`, `source_mrr`. Record both rows in `STATE.md` under "Decisions/notes" whether fine-tuning helped or not — **do not** tune hyperparameters against the test split to make it look better. One permitted retry: if `finetuned` is worse on every metric, rerun training once with `--epochs 1` (overfitting on a small corpus), re-evaluate, and keep whichever model you report together with both runs' numbers in `STATE.md`.

- [ ] **Step 4: Verify the app can use the fine-tuned index**

Run: `PYTHONPATH=app uv run python -c "from kmu_rag.answer import answer; r = answer('Wie viele Krankenstandstage gibt es pro Jahr?', 'user', 'R4'); print(r.answer[:200]); print([s.source_id for s in r.sources])"`
Expected: an answer mentioning 10 days and a source list containing `file:HRPolicies_ElectricInc.pdf`.

- [ ] **Step 5: Run the full unit suite and commit**

Run: `uv run pytest -q`
Expected: all tests pass.

```bash
git add Makefile
git commit -m "chore(finetune): make finetune target

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(`models/`, `var/` and `results/` are gitignored — the model and metrics are not committed here; M9 snapshots `results/`.)

> **Milestone: M7 Embedding fine-tune** - state must be checkpointed here before continuing.
