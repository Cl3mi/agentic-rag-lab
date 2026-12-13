"""Incremental synchronisation: connectors -> manifest diff -> index updates."""
from __future__ import annotations

import argparse
import fcntl
import logging
import os
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Iterable

from kmu_rag.ingestion import ner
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

# Bump when chunking/NER output changes so existing indexes are rebuilt on the next sync.
PIPELINE_VERSION = "m3-1"

_SYNC_LOCKS: dict[str, threading.Lock] = {}
_SYNC_LOCKS_GUARD = threading.Lock()


def _sync_lock(index_key: str) -> threading.Lock:
    with _SYNC_LOCKS_GUARD:
        return _SYNC_LOCKS.setdefault(index_key, threading.Lock())


def pipeline_version() -> str:
    """PIPELINE_VERSION plus NER capability, e.g. "m3-1+regex" / "m3-1+spacy"."""
    return f"{PIPELINE_VERSION}+{ner.model_status()}"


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
    from kmu_rag.ingestion.uploads import prune_overrides

    try:
        prune_overrides()  # garbage-collect override entries of deleted uploads
    except Exception as exc:  # never let housekeeping break a sync
        log.warning("Could not prune upload overrides: %s", exc)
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
    # Cross-process lock (make sync vs. app thread). It lives NEXT to the index dir because
    # IndexStore.save() swaps that directory, which would orphan a lock file inside it.
    index_root = get_settings().var_dir / "index"
    index_root.mkdir(parents=True, exist_ok=True)
    with open(index_root / f".{index_key}.sync.lock", "a+") as lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)  # blocking; released when the file is closed
        store = _fresh_store(index_key)
        try:
            return _apply(index_key, store, items, failed_prefixes, failed_ids, start)
        except Exception:
            # the cached store may be half-mutated: drop it so the next get_store() reloads from disk
            drop_store(index_key)
            raise


def _fresh_store(index_key: str):
    """get_store(), but reloaded from disk if another process rewrote index.faiss since we loaded it.

    Without this a sync here would diff against stale in-memory state and overwrite the other
    process's changes on save().
    """
    store = get_store(index_key)
    if store.is_stale():
        log.info("Index %s changed on disk, reloading before sync", index_key)
        drop_store(index_key)
        store = get_store(index_key)
    return store


def _apply(index_key, store, items, failed_prefixes, failed_ids, start) -> SyncReport:
    manifest = Manifest(store.path / "manifest.json", pipeline_version=pipeline_version())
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


class SyncService:
    """Serialises sync passes and optionally runs them periodically in a daemon thread."""

    def __init__(self, sync_fn: Callable[[], list[SyncReport]] = sync_all_indexes):
        self._sync_fn = sync_fn
        self._lock = threading.Lock()
        self._start_lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.last_run: datetime | None = None
        self.last_reports: list[SyncReport] = []
        self.last_error: str | None = None

    def run_now(self) -> list[SyncReport]:
        # The default sync_fn reloads stale stores itself (see _fresh_store in sync_index).
        with self._lock:
            try:
                reports = self._sync_fn()
                self.last_reports = reports
                self.last_error = None
                return reports
            except Exception as exc:
                self.last_error = str(exc)
                log.exception("Sync failed")
                raise
            finally:
                self.last_run = datetime.now(timezone.utc)

    def start_background(self, interval_s: float, *, run_immediately: bool = False) -> None:
        """Start the periodic sync thread (no-op if running or interval_s <= 0).

        With run_immediately the first pass happens right away inside the thread, so callers
        (e.g. the UI) do not have to wait a full interval for the first index state.
        """
        if interval_s <= 0:
            log.info("Background sync disabled (interval %s <= 0)", interval_s)
            return
        with self._start_lock:
            if self.running:
                return
            self._stop.clear()

            def loop():
                if run_immediately:
                    self._safe_run()
                while not self._stop.wait(interval_s):
                    self._safe_run()

            self._thread = threading.Thread(target=loop, name="kmu-rag-sync", daemon=True)
            self._thread.start()

    def _safe_run(self) -> None:
        try:
            self.run_now()
        except Exception:
            pass  # already logged and recorded in last_error

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()


_service: SyncService | None = None
_service_lock = threading.Lock()


def get_sync_service() -> SyncService:
    global _service
    with _service_lock:
        if _service is None:
            _service = SyncService()
        return _service
