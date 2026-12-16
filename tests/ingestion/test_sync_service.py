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


def test_interval_zero_does_not_start():
    svc = SyncService(lambda: [])
    svc.start_background(0)
    svc.start_background(-5)
    assert not svc.running


def test_run_immediately_syncs_before_first_wait():
    calls = []
    svc = SyncService(lambda: calls.append(1) or [])
    svc.start_background(3600, run_immediately=True)
    deadline = time.time() + 2
    while not calls and time.time() < deadline:
        time.sleep(0.01)
    svc.stop()
    assert calls == [1]


def test_default_does_not_run_immediately():
    calls = []
    svc = SyncService(lambda: calls.append(1) or [])
    svc.start_background(3600)
    time.sleep(0.1)
    svc.stop()
    assert calls == []


def test_concurrent_start_creates_one_thread():
    svc = SyncService(lambda: [])
    starters = [threading.Thread(target=svc.start_background, args=(3600,)) for _ in range(8)]
    for t in starters:
        t.start()
    for t in starters:
        t.join()
    assert sum(t.name == "kmu-rag-sync" for t in threading.enumerate()) == 1
    svc.stop()


def test_get_sync_service_is_one_instance_across_threads(monkeypatch):
    monkeypatch.setattr(sync, "_service", None)
    got = []
    ts = [threading.Thread(target=lambda: got.append(get_sync_service())) for _ in range(8)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert len({id(x) for x in got}) == 1
