"""Lexical BM25 search over the chunks of an IndexStore."""
from __future__ import annotations

import re
import threading
import weakref
from typing import Callable

from langchain_core.documents import Document
from rank_bm25 import BM25Okapi

from kmu_rag.ingestion.ner import entity_text

# Decimal / thousand-separated numbers ("3,5", "1.000", "1.234,56") stay ONE token; everything
# else is a run of word characters. Same function for queries and documents.
_TOKEN = re.compile(r"\d+(?:[.,]\d+)+|\w+", re.UNICODE)


def tokenize(text: str) -> list[str]:
    """casefolded tokens; single characters survive only if they are digits ("5 Tage")."""
    return [t for t in _TOKEN.findall(text.casefold()) if len(t) > 1 or t.isdigit()]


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


class _Entry:
    """Cache slot of one store: its own build lock, the generation built from, the index."""

    __slots__ = ("lock", "generation", "index")

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.generation: int | None = None
        self.index: BM25Index | None = None


# One entry per store. Weak keys so dead stores (and their indexes) are collected;
# the id()-keyed dict is only a fallback for stores that cannot be weakly referenced.
_cache: "weakref.WeakKeyDictionary[object, _Entry]" = weakref.WeakKeyDictionary()
_fallback: dict[int, tuple[object, _Entry]] = {}
_registry_lock = threading.Lock()  # guards only the two dicts above, never an index build


def _entry_for(store) -> _Entry:
    with _registry_lock:
        try:
            entry = _cache.get(store)
            if entry is None:
                entry = _cache[store] = _Entry()
            return entry
        except TypeError:  # store is not weak-referenceable / hashable
            pass
        fb = _fallback.get(id(store))
        if fb is None or fb[0] is not store:
            fb = _fallback[id(store)] = (store, _Entry())
        return fb[1]


def get_bm25(store) -> BM25Index:
    """BM25 index for a store, rebuilt whenever `store.generation` changed.

    The key is (store, generation), NOT a hash of the content: `generation` is bumped by every
    add/delete, so a policy change that keeps chunk ids and text (new `access_roles`) also
    invalidates the cache. `retrieve()` additionally re-resolves hits against the live store.

    Known limitation: one index per store, RBAC applied at query time (hits are filtered
    before truncation); per-role indexes would give role-correct IDF but are not built.
    """
    entry = _entry_for(store)
    with entry.lock:
        generation = store.generation  # read BEFORE the docs: a race only causes a rebuild
        if entry.index is None or entry.generation != generation:
            entry.index = BM25Index(store.all_docs())
            entry.generation = generation
        return entry.index
