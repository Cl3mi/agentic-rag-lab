"""Cross-encoder re-ranking of retrieval candidates."""
from __future__ import annotations

import threading
from typing import Protocol

from langchain_core.documents import Document

from kmu_rag.settings import get_settings


class Reranker(Protocol):
    def score(self, query: str, texts: list[str]) -> list[float]: ...


class CrossEncoderReranker:
    """Cross-encoder on CPU. The model is loaded lazily on the first `score` call."""

    def __init__(self, model_name: str):
        self.model_name = model_name
        self._model = None
        self._load_lock = threading.Lock()

    def _load(self):
        with self._load_lock:
            if self._model is None:
                try:
                    from sentence_transformers import CrossEncoder

                    self._model = CrossEncoder(self.model_name, device="cpu", max_length=512)
                except Exception as exc:
                    raise RuntimeError(
                        f"Could not load reranker model {self.model_name!r} "
                        f"(not cached locally / download failed?): {exc}") from exc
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


def rerank(query: str, docs: list[Document], top_k: int,
           reranker: Reranker | None = None) -> list[Document]:
    if not docs:
        return []
    scorer = reranker or get_reranker()
    scores = scorer.score(query, [d.page_content for d in docs])
    ranked = sorted(zip(docs, scores), key=lambda pair: -pair[1])[:top_k]
    return [Document(page_content=d.page_content, metadata={**d.metadata, "score": float(s)})
            for d, s in ranked]
