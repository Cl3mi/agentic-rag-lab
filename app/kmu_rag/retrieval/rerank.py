"""Cross-encoder re-ranking of retrieval candidates."""
from __future__ import annotations

import copy
import threading
import time
from typing import Protocol

from langchain_core.documents import Document

from kmu_rag.settings import get_settings


_monotonic = time.monotonic  # patched in tests
RELOAD_BACKOFF_SECONDS = 60.0


class Reranker(Protocol):
    def score(self, query: str, texts: list[str]) -> list[float]: ...


class CrossEncoderReranker:
    """Cross-encoder on CPU. The model is loaded lazily on the first `score` call."""

    def __init__(self, model_name: str):
        self.model_name = model_name
        self._model = None
        self._load_lock = threading.Lock()
        self._failure: tuple[float, RuntimeError] | None = None  # (monotonic time, error)

    def _load(self):
        """Load once. A failed load is remembered for RELOAD_BACKOFF_SECONDS and re-raised
        immediately (no HF download retry per call); afterwards one new attempt is made."""
        with self._load_lock:
            if self._model is not None:
                return self._model
            if self._failure is not None:
                failed_at, error = self._failure
                if _monotonic() - failed_at < RELOAD_BACKOFF_SECONDS:
                    raise error
                self._failure = None
            try:
                from sentence_transformers import CrossEncoder

                self._model = CrossEncoder(self.model_name, device="cpu", max_length=512)
            except Exception as exc:
                error = RuntimeError(
                    f"Could not load reranker model {self.model_name!r} "
                    f"(not cached locally / download failed?): {exc}")
                error.__cause__ = exc
                self._failure = (_monotonic(), error)
                raise error from exc
            return self._model

    def score(self, query: str, texts: list[str]) -> list[float]:
        if not texts:
            return []
        model = self._load()
        return [float(s) for s in model.predict([(query, t) for t in texts])]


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


def rerank_text(doc: Document) -> str:
    """What the cross-encoder sees: heading path (if any) plus the chunk text."""
    heading = doc.metadata.get("heading_path")
    return f"{heading}\n{doc.page_content}" if heading else doc.page_content


def copy_with_score(doc: Document, score: float) -> Document:
    """Copy of `doc` whose metadata is deep-copied (callers may mutate it freely)."""
    metadata = copy.deepcopy(doc.metadata)
    metadata["score"] = float(score)
    return Document(page_content=doc.page_content, metadata=metadata)


def rerank(query: str, docs: list[Document], top_k: int,
           reranker: Reranker | None = None) -> list[Document]:
    if not docs:
        return []
    scorer = reranker or get_reranker()
    scores = scorer.score(query, [rerank_text(d) for d in docs])
    if len(scores) != len(docs):
        raise ValueError(f"Reranker returned {len(scores)} scores for {len(docs)} documents")
    ranked = sorted(zip(docs, scores), key=lambda pair: -pair[1])[:top_k]
    return [copy_with_score(d, s) for d, s in ranked]
