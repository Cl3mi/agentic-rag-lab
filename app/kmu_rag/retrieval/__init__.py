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
