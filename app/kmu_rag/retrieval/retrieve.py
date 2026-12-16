"""Final retrieval: RBAC pre-filter, dense | hybrid (RRF), optional re-ranking."""
from __future__ import annotations

from typing import Callable

from langchain_core.documents import Document

from kmu_rag.config import PipelineConfig, ensure_embedding_available
from kmu_rag.ingestion.store import IndexStore, get_store
from kmu_rag.retrieval.bm25 import get_bm25
from kmu_rag.retrieval.fusion import rrf
from kmu_rag.retrieval.rerank import copy_with_score, rerank
from kmu_rag.types import ROLES

RERANK_POOL = 20
CANDIDATE_FACTOR = 8


def _allowed(role: str, config: PipelineConfig) -> Callable[[Document], bool]:
    """Deny by default: a chunk without `access_roles` (or without `role` in it) is never allowed."""
    types = set(config.source_types) if config.source_types else None

    def ok(doc: Document) -> bool:
        md = doc.metadata
        roles = md.get("access_roles")
        # only real collections count: a str would make `role in roles` a substring test
        if not isinstance(roles, (list, tuple, set, frozenset)) or role not in roles:
            return False
        return types is None or md.get("source_type") in types

    return ok


def _key(doc: Document) -> str:
    return doc.metadata.get("chunk_id") or str(id(doc))


def _dense_candidates(store, question: str, n: int,
                      ok: Callable[[Document], bool]) -> list[tuple[Document, float]]:
    """Fetch n*CANDIDATE_FACTOR candidates, filter, and keep doubling the fetch size until
    n allowed docs are found or the index is exhausted (never returns forbidden docs)."""
    total = store.ntotal()
    vector = store.embed_query(question)  # once, not per doubling iteration
    fetch = n * CANDIDATE_FACTOR
    while True:
        hits = store.dense_search_by_vector(vector, min(fetch, total))
        kept = [(d, s) for d, s in hits if ok(d)]
        if len(kept) >= n or fetch >= total:
            return kept[:n]
        fetch *= 2


def _resolve_live(store, hits: list[tuple[Document, float]],
                  ok: Callable[[Document], bool]) -> list[tuple[Document, float]]:
    """Defence in depth: map BM25 hits to the LIVE store docs by chunk_id, re-apply the RBAC /
    source_type predicate on live metadata, drop hits whose chunk no longer exists."""
    live: list[tuple[Document, float]] = []
    for doc, score in hits:
        current = store.get_doc(doc.metadata.get("chunk_id", ""))
        if current is not None and ok(current):
            live.append((current, score))
    return live


def retrieve(question: str, role: str, config: PipelineConfig,
             store: IndexStore | None = None) -> list[Document]:
    if role not in ROLES:
        raise ValueError(f"Unknown role {role!r}")
    if store is None:
        ensure_embedding_available(config)  # fail early and clearly, before loading any store
        store = get_store(config.index_key())
    if store.is_empty():
        return []
    ok = _allowed(role, config)
    pool = max(config.k, RERANK_POOL) if config.rerank else config.k

    dense = _dense_candidates(store, question, pool, ok)
    if config.retrieval == "hybrid":
        sparse = _resolve_live(store, get_bm25(store).search(question, pool, allowed=ok), ok)
        by_key: dict[str, Document] = {}
        for doc, _ in dense + sparse:
            by_key.setdefault(_key(doc), doc)
        fused = rrf([[_key(d) for d, _ in dense], [_key(d) for d, _ in sparse]])
        candidates = [(by_key[key], score) for key, score in fused[:pool]]
    else:
        candidates = dense

    if config.rerank and candidates:
        return rerank(question, [d for d, _ in candidates], config.k)
    return [copy_with_score(d, s) for d, s in candidates[:config.k]]
