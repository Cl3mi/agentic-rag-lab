"""FAISS index per (chunking, embedding) combination, with per-source deletion."""
from __future__ import annotations

import functools
import os
import shutil
import tempfile
import threading
import time
from pathlib import Path

from langchain_community.vectorstores import FAISS
from langchain_community.vectorstores.utils import DistanceStrategy
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from kmu_rag.ingestion.embeddings import get_embedder
from kmu_rag.settings import get_settings

_STRATEGY = DistanceStrategy.MAX_INNER_PRODUCT  # embeddings are L2-normalized -> cosine


def _locked(method):
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)

    return wrapper


class IndexStore:
    def __init__(self, index_key: str, embedder: Embeddings, root: Path):
        self.index_key = index_key
        self.embedder = embedder
        self.path = Path(root) / index_key
        self._faiss: FAISS | None = None
        self._lock = threading.RLock()
        self._disk_stamp = self._stamp()
        for attempt in range(3):  # save() swaps the directory; tolerate hitting that tiny window
            if not (self.path / "index.faiss").exists():
                break
            try:
                self._faiss = FAISS.load_local(
                    str(self.path), embedder, allow_dangerous_deserialization=True, distance_strategy=_STRATEGY
                )
                break
            except FileNotFoundError:
                if attempt == 2:
                    raise
                time.sleep(0.05)
        self._disk_stamp = self._stamp()

    def _stamp(self) -> tuple[int, int] | None:
        """(mtime_ns, size) of index.faiss, None if it does not exist yet."""
        try:
            st = (self.path / "index.faiss").stat()
        except FileNotFoundError:
            return None
        return (st.st_mtime_ns, st.st_size)

    @_locked
    def is_stale(self) -> bool:
        """True if index.faiss changed on disk (e.g. `make sync` in another process) since load/save."""
        return self._stamp() != self._disk_stamp

    @_locked
    def add(self, docs: list[Document]) -> list[str]:
        if not docs:
            return []
        ids = [d.metadata["chunk_id"] for d in docs]
        # Validate BEFORE touching FAISS: a failure after the vector was added would leave
        # index and docstore out of sync (every later search raises KeyError).
        existing = self._faiss.docstore._dict if self._faiss is not None else {}
        clashes = sorted({i for i in ids if i in existing} | {i for i in ids if ids.count(i) > 1})
        if clashes:
            raise ValueError(f"Duplicate chunk ids: {clashes[:5]}")
        if self._faiss is None:
            self._faiss = FAISS.from_documents(docs, self.embedder, ids=ids, distance_strategy=_STRATEGY)
        else:
            self._faiss.add_documents(docs, ids=ids)
        return ids

    @_locked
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

    @_locked
    def all_docs(self) -> list[Document]:
        if self._faiss is None:
            return []
        return list(self._faiss.docstore._dict.values())

    @_locked
    def is_empty(self) -> bool:
        return self._faiss is None or self._faiss.index.ntotal == 0

    @_locked
    def dense_search(self, query: str, k: int) -> list[tuple[Document, float]]:
        if self.is_empty():
            return []
        k = min(k, self._faiss.index.ntotal)
        return [(d, float(s)) for d, s in self._faiss.similarity_search_with_score(query, k=k)]

    @_locked
    def save(self) -> None:
        """Atomically replace the on-disk index.

        index.faiss + index.pkl are written into a temp dir next to the index dir (carrying over
        other files such as manifest.json), then the directories are swapped, so an interrupted
        save never leaves a mismatched faiss/pkl pair.
        """
        parent = self.path.parent
        parent.mkdir(parents=True, exist_ok=True)
        if self._faiss is not None:
            tmp = Path(tempfile.mkdtemp(dir=parent, prefix=f".{self.index_key}.tmp-"))
            old = parent / f".{self.index_key}.old-{tmp.name.rsplit('-', 1)[-1]}"
            try:
                if self.path.is_dir():
                    for f in self.path.iterdir():
                        if f.is_file() and f.name not in ("index.faiss", "index.pkl"):
                            shutil.copy2(f, tmp / f.name)
                self._faiss.save_local(str(tmp))
                if self.path.exists():
                    os.replace(self.path, old)
                try:
                    os.replace(tmp, self.path)
                except BaseException:
                    if old.exists():
                        os.replace(old, self.path)  # roll back
                    raise
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
                shutil.rmtree(old, ignore_errors=True)
        else:
            self.path.mkdir(parents=True, exist_ok=True)
        self._disk_stamp = self._stamp()


_STORES: dict[str, IndexStore] = {}
_STORES_LOCK = threading.Lock()


def get_store(index_key: str) -> IndexStore:
    with _STORES_LOCK:
        if index_key not in _STORES:
            kind = index_key.split("-", 1)[1]
            _STORES[index_key] = IndexStore(index_key, get_embedder(kind), get_settings().var_dir / "index")
        return _STORES[index_key]


def set_store(index_key: str, store: IndexStore) -> None:
    with _STORES_LOCK:
        _STORES[index_key] = store


def drop_store(index_key: str) -> None:
    """Forget the cached store so the next get_store() reloads it from disk."""
    with _STORES_LOCK:
        _STORES.pop(index_key, None)


def clear_stores() -> None:
    with _STORES_LOCK:
        _STORES.clear()
