"""Embedding models (multilingual-e5, optionally fine-tuned)."""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable, Literal

from langchain_core.embeddings import Embeddings

from kmu_rag.settings import get_settings

_factory: Callable[[str], Embeddings] | None = None
_cache: dict[str, Embeddings] = {}
_cache_lock = threading.Lock()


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
    with _cache_lock:
        if kind not in _cache:
            from langchain_huggingface import HuggingFaceEmbeddings

            s = get_settings()
            name = s.embed_model_base if kind == "base" else s.embed_model_finetuned
            if kind == "finetuned" and not Path(name).exists():
                from kmu_rag.config import FinetunedModelMissing

                raise FinetunedModelMissing(
                    f"Fine-tuned embedding model missing: {name} (run `make finetune`, M7 fine-tuning step)")
            inner = HuggingFaceEmbeddings(model_name=name, encode_kwargs={"normalize_embeddings": True})
            _cache[kind] = E5Embeddings(inner)
        return _cache[kind]
