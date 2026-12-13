"""Incremental synchronisation: connectors -> manifest diff -> index updates."""
from __future__ import annotations

import argparse
import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Iterable

from kmu_rag.ingestion.ner import enrich
from kmu_rag.access import AccessPolicy
from kmu_rag.config import PRESETS
from kmu_rag.connectors.base import Connector, default_connectors
from kmu_rag.ingestion import embeddings
from kmu_rag.ingestion.chunking import chunk_item
from kmu_rag.ingestion.manifest import Manifest
from kmu_rag.ingestion.store import drop_store, get_store
from kmu_rag.settings import get_settings
from kmu_rag.types import SourceItem

log = logging.getLogger(__name__)

_SYNC_LOCKS: dict[str, threading.Lock] = {}
_SYNC_LOCKS_GUARD = threading.Lock()


def _sync_lock(index_key: str) -> threading.Lock:
    with _SYNC_LOCKS_GUARD:
        return _SYNC_LOCKS.setdefault(index_key, threading.Lock())


@dataclass
class SyncReport:
    index_key: str
    added: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    chunks: int = 0
    ms: int = 0

    def summary(self) -> str:
        return (f"{self.index_key}: +{len(self.added)} ~{len(self.updated)} -{len(self.removed)} "
                f"({self.chunks} chunks, {self.ms} ms)")


def fetch_all(connectors: list[Connector]) -> tuple[list[SourceItem], list[str], list[str]]:
    """Returns (items, failed connector prefixes, failed source ids)."""
    items: dict[str, SourceItem] = {}
    failed: list[str] = []
    failed_ids: list[str] = []
    for connector in connectors:
        try:
            fetched = connector.fetch()
        except Exception as exc:
            log.warning("Connector %s failed: %s", connector.name, exc)
            connector.last_ok = False
            fetched = []
        if not connector.last_ok:
            failed.append(connector.prefix)
        failed_ids.extend(getattr(connector, "failed_ids", []))
        for item in fetched:
            items[item.source_id] = item
    return list(items.values()), failed, failed_ids


def _connectors() -> list[Connector]:
    return default_connectors(get_settings(), AccessPolicy.load())


def _prepare(docs):
    """Chunk post-processing: NER entities into metadata (regex fallback if spaCy is missing)."""
    enrich(docs)
    return docs


def sync_index(
    index_key: str,
    connectors: list[Connector] | None = None,
    items: list[SourceItem] | None = None,
    failed_prefixes: Iterable[str] = (),
    failed_ids: Iterable[str] = (),
) -> SyncReport:
    start = time.perf_counter()
    if items is None:
        items, failed_prefixes, failed_ids = fetch_all(connectors if connectors is not None else _connectors())
    with _sync_lock(index_key):  # two syncs of one index must not interleave
        return _sync_locked(index_key, items, failed_prefixes, failed_ids, start)


def _sync_locked(index_key, items, failed_prefixes, failed_ids, start) -> SyncReport:
    store = get_store(index_key)
    try:
        return _apply(index_key, store, items, failed_prefixes, failed_ids, start)
    except Exception:
        # the cached store may be half-mutated: drop it so the next get_store() reloads from disk
        drop_store(index_key)
        raise


def _apply(index_key, store, items, failed_prefixes, failed_ids, start) -> SyncReport:
    manifest = Manifest(store.path / "manifest.json")
    diff = manifest.diff(items, keep_prefixes=failed_prefixes, keep_ids=failed_ids)
    chunking = index_key.split("-", 1)[0]
    report = SyncReport(index_key)

    for source_id in diff.removed:
        store.delete_source(source_id)
        manifest.forget(source_id)
        report.removed.append(source_id)
    changed_ids = {item.source_id for item in diff.changed}
    for item in diff.new + diff.changed:
        # also for "new": heals a lost manifest / crash between store.save() and manifest.save()
        store.delete_source(item.source_id)
        docs = _prepare(chunk_item(item, chunking))
        ids = store.add(docs)
        manifest.record(item, ids)
        report.chunks += len(ids)
        (report.updated if item.source_id in changed_ids else report.added).append(item.source_id)

    store.save()
    manifest.save()
    report.ms = int((time.perf_counter() - start) * 1000)
    return report


def available_index_keys() -> list[str]:
    keys = sorted({p.index_key() for p in PRESETS.values()})
    return [k for k in keys if not k.endswith("-finetuned") or embeddings.finetuned_available()]


def sync_all_indexes(keys: Iterable[str] | None = None) -> list[SyncReport]:
    keys = list(keys) if keys is not None else available_index_keys()
    items, failed, failed_ids = fetch_all(_connectors())
    return [sync_index(k, items=items, failed_prefixes=failed, failed_ids=failed_ids) for k in keys]


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description="Synchronise sources into the FAISS indexes")
    parser.add_argument("--index", action="append", help="index key, e.g. fixed-base (repeatable)")
    args = parser.parse_args()
    for report in sync_all_indexes(args.index):
        print(report.summary())


if __name__ == "__main__":
    main()
