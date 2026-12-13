"""Lexical BM25 search over the chunks of an IndexStore."""
from __future__ import annotations

import re
import threading
import weakref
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
        # rank_bm25 divides by the vocabulary size: an all-empty corpus must not crash
        self._bm25 = BM25Okapi(corpus) if any(corpus) else None

    def search(self, query: str, k: int,
               allowed: Callable[[Document], bool] | None = None) -> list[tuple[Document, float]]:
        """Top-k lexical hits. `allowed` (RBAC) is applied BEFORE truncating to k.

        Chunks sharing no query token are skipped (BM25 IDF can be 0 on tiny corpora,
        so token overlap, not score > 0, decides whether a chunk matches).
        """
        if self._bm25 is None or k <= 0:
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


# One entry per store. Weak keys so dead stores (and their indexes) are collected;
# the id()-keyed dict is only a fallback for stores that cannot be weakly referenced.
_cache: "weakref.WeakKeyDictionary[object, tuple[tuple[int, int], BM25Index]]" = (
    weakref.WeakKeyDictionary())
_fallback: dict[int, tuple[object, tuple[int, int], BM25Index]] = {}
_lock = threading.Lock()


def get_bm25(store) -> BM25Index:
    """BM25 index for a store, rebuilt whenever its chunk set or text changed."""
    docs = store.all_docs()
    signature = (len(docs), hash(tuple(
        (d.metadata.get("chunk_id", ""), hash(d.page_content)) for d in docs)))
    with _lock:
        try:
            cached = _cache.get(store)
            if cached and cached[0] == signature:
                return cached[1]
            index = BM25Index(docs)
            _cache[store] = (signature, index)
            return index
        except TypeError:  # not weak-referenceable / unhashable
            fb = _fallback.get(id(store))
            if fb and fb[0] is store and fb[1] == signature:
                return fb[2]
            index = BM25Index(docs)
            _fallback[id(store)] = (store, signature, index)
            return index
