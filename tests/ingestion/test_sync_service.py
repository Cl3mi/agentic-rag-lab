import threading
import time

import pytest
from langchain_core.documents import Document

from kmu_rag.ingestion import sync
from kmu_rag.ingestion.store import IndexStore, get_store
from kmu_rag.ingestion.sync import SyncReport, SyncService, get_sync_service
from kmu_rag.settings import get_settings
from tests.fakes import FakeEmbeddings
from tests.ingestion.test_sync import StaticConnector


def test_run_now_records_reports():
    svc = SyncService(lambda: [SyncReport("fixed-base", added=["file:a"], chunks=3)])
    reports = svc.run_now()
    assert reports[0].added == ["file:a"]
    assert svc.last_reports == reports and svc.last_run is not None and svc.last_error is None


def test_run_now_is_serialised():
    active = {"n": 0, "max": 0}

    def slow():
        active["n"] += 1
        active["max"] = max(active["max"], active["n"])
        time.sleep(0.05)
        active["n"] -= 1
        return []

    svc = SyncService(slow)
    threads = [threading.Thread(target=svc.run_now) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert active["max"] == 1


def test_error_is_recorded_and_reraised():
    def broken():
        raise RuntimeError("kaputt")

    svc = SyncService(broken)
    with pytest.raises(RuntimeError):
        svc.run_now()
    assert svc.last_error == "kaputt"


def test_background_loop_runs_and_stops():
    calls = []
    svc = SyncService(lambda: calls.append(1) or [])
    svc.start_background(0.02)
    svc.start_background(0.02)  # second call is a no-op
    time.sleep(0.15)
    svc.stop()
    assert not svc.running
    assert len(calls) >= 2


def test_singleton():
    assert get_sync_service() is get_sync_service()


def test_sync_reloads_store_changed_on_disk_by_another_process():
    c = StaticConnector([("file:a", "Urlaub zwanzig Tage")])
    svc = SyncService(lambda: [sync.sync_index("fixed-base", [c])])
    svc.run_now()
    cached = get_store("fixed-base")
    assert not cached.is_stale()

    # "another process" (make sync) adds a source to the same index on disk
    other = IndexStore("fixed-base", FakeEmbeddings(), get_settings().var_dir / "index")
    other.add([Document(page_content="Fremdes Dokument",
                        metadata={"chunk_id": "file:other#0", "source_id": "file:other"})])
    other.save()
    assert cached.is_stale()

    svc.run_now()  # must reload instead of overwriting the other process's chunks on save()
    ids = {d.metadata["source_id"] for d in get_store("fixed-base").all_docs()}
    assert ids == {"file:a", "file:other"}
    on_disk = IndexStore("fixed-base", FakeEmbeddings(), get_settings().var_dir / "index")
    assert {d.metadata["source_id"] for d in on_disk.all_docs()} == {"file:a", "file:other"}
    assert not get_store("fixed-base").is_stale()
