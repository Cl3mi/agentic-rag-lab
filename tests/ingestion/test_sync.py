import json

from kmu_rag.ingestion import sync
from kmu_rag.ingestion.store import get_store
from kmu_rag.settings import get_settings
from kmu_rag.types import SourceItem


class StaticConnector:
    name = "static"
    prefix = "file:"

    def __init__(self, items, ok=True):
        self.items, self.ok, self.last_ok = items, ok, True

    def fetch(self):
        self.last_ok = self.ok
        if not self.ok:
            return []
        return [SourceItem(sid, "pdf", sid, text, ["manager", "user"]).with_hash() for sid, text in self.items]


def _ids(key):
    return sorted({d.metadata["source_id"] for d in get_store(key).all_docs()})


def test_sync_adds_updates_removes():
    c = StaticConnector([("file:a", "Urlaub zwanzig Tage"), ("file:b", "VPN Zugang")])
    r1 = sync.sync_index("fixed-base", [c])
    assert sorted(r1.added) == ["file:a", "file:b"] and r1.chunks == 2
    assert _ids("fixed-base") == ["file:a", "file:b"]

    c.items = [("file:a", "Urlaub fünfundzwanzig Tage"), ("file:c", "Neues Dokument")]
    r2 = sync.sync_index("fixed-base", [c])
    assert r2.added == ["file:c"] and r2.updated == ["file:a"] and r2.removed == ["file:b"]
    assert _ids("fixed-base") == ["file:a", "file:c"]
    texts = [d.page_content for d in get_store("fixed-base").all_docs()]
    assert "Urlaub fünfundzwanzig Tage" in texts and "Urlaub zwanzig Tage" not in texts

    r3 = sync.sync_index("fixed-base", [c])
    assert (r3.added, r3.updated, r3.removed) == ([], [], [])


def test_failed_connector_keeps_its_sources():
    c = StaticConnector([("file:a", "x")])
    sync.sync_index("fixed-base", [c])
    c.ok = False
    r = sync.sync_index("fixed-base", [c])
    assert r.removed == []
    assert _ids("fixed-base") == ["file:a"]


def test_available_index_keys_lists_preset_indexes():
    assert sync.available_index_keys() == ["fixed-base", "structure-base", "structure-finetuned"]


def test_sync_heals_lost_manifest():
    import os

    c = StaticConnector([("file:a", "Urlaub zwanzig Tage"), ("file:b", "VPN Zugang")])
    sync.sync_index("fixed-base", [c])
    store = get_store("fixed-base")
    os.remove(store.path / "manifest.json")
    sync.sync_index("fixed-base", [c])
    assert len(store.all_docs()) == 2
    assert store.dense_search("Urlaub", k=5)


def test_unreadable_file_keeps_indexed_version():
    from docx import Document as Docx

    from kmu_rag.access import AccessPolicy
    from kmu_rag.connectors.files import FileConnector
    from kmu_rag.settings import get_settings

    s = get_settings()
    path = s.data_dir / "documents" / "a.docx"

    def write(text):
        d = Docx()
        d.add_paragraph(text)
        d.save(path)

    conn = FileConnector(s.data_dir / "documents", s.data_dir / "uploads", AccessPolicy())
    write("Urlaub zwanzig Tage")
    sync.sync_index("fixed-base", [conn])
    store = get_store("fixed-base")
    manifest_path = store.path / "manifest.json"

    path.write_bytes(b"garbage, half-written")
    r = sync.sync_index("fixed-base", [conn])
    assert r.removed == [] and r.updated == []
    assert [d.page_content for d in store.all_docs()] == ["Urlaub zwanzig Tage"]
    assert "file:a.docx" in json.loads(manifest_path.read_text())

    write("Urlaub dreissig Tage")
    r = sync.sync_index("fixed-base", [conn])
    assert r.updated == ["file:a.docx"]
    assert [d.page_content for d in store.all_docs()] == ["Urlaub dreissig Tage"]


def test_concurrent_syncs_of_same_index_do_not_interleave():
    import threading

    c = StaticConnector([("file:a", "Urlaub zwanzig Tage"), ("file:b", "VPN Zugang")])
    errors: list[Exception] = []

    def run():
        try:
            sync.sync_index("fixed-base", [c])
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=run) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert not errors
    assert len(get_store("fixed-base").all_docs()) == 2


def test_failed_sync_drops_cached_store_and_retry_succeeds():
    import pytest

    from kmu_rag.ingestion import embeddings
    from tests.fakes import FakeEmbeddings

    c = StaticConnector([("file:a", "Urlaub zwanzig Tage")])
    sync.sync_index("fixed-base", [c])
    before = sorted(d.page_content for d in get_store("fixed-base").all_docs())

    class Boom(FakeEmbeddings):
        calls = 0

        def embed_documents(self, texts):
            Boom.calls += 1
            if Boom.calls >= 2:
                raise RuntimeError("embedder down")
            return super().embed_documents(texts)

    # a fresh store with a failing embedder, so the mutation phase blows up mid-way
    from kmu_rag.ingestion.store import clear_stores

    clear_stores()
    embeddings.set_embedder_factory(lambda kind: Boom())
    c.items = [("file:a", "Urlaub fünfundzwanzig Tage"), ("file:b", "VPN Zugang"), ("file:c", "Drucker")]
    with pytest.raises(RuntimeError):
        sync.sync_index("fixed-base", [c])

    embeddings.set_embedder_factory(lambda kind: FakeEmbeddings())
    reloaded = get_store("fixed-base")
    assert sorted(d.page_content for d in reloaded.all_docs()) == before
    r = sync.sync_index("fixed-base", [c])
    assert sorted(r.added) == ["file:b", "file:c"] and r.updated == ["file:a"]


def test_sync_enriches_entities():
    c = StaticConnector([("file:a", "Angebot über 45.408 € für EcoCharge Pro am 03.02.2026")])
    sync.sync_index("fixed-base", [c])
    doc = get_store("fixed-base").all_docs()[0]
    assert "EcoCharge Pro" in doc.metadata["entities"]["PRODUCT"]
    assert "03.02.2026" in doc.metadata["entities"]["DATE"]


def test_structure_index_sync():
    c = StaticConnector([("file:a", "# Titel\n\n## Abschnitt\n\nInhalt des Abschnitts.")])
    report = sync.sync_index("structure-base", [c])
    assert report.added == ["file:a"]
    doc = get_store("structure-base").all_docs()[0]
    assert doc.metadata["heading_path"] == "Titel > Abschnitt"


def test_sync_connectors_prune_orphan_overrides():
    import json

    s = get_settings()
    (s.var_dir / "uploads.json").write_text(json.dumps({"file:gone.txt": ["user"]}))
    sync._connectors()
    assert json.loads((s.var_dir / "uploads.json").read_text()) == {}


def test_same_pipeline_version_is_noop_then_bump_reindexes(monkeypatch):
    c = StaticConnector([("file:a", "Urlaub zwanzig Tage")])
    assert sync.sync_index("fixed-base", [c]).added == ["file:a"]
    r = sync.sync_index("fixed-base", [c])
    assert r.summary().startswith("fixed-base: +0 ~0 -0")

    monkeypatch.setattr(sync, "PIPELINE_VERSION", "m3-next")
    r = sync.sync_index("fixed-base", [c])
    assert r.updated == ["file:a"] and (r.added, r.removed) == ([], [])
    assert sync.sync_index("fixed-base", [c]).summary().startswith("fixed-base: +0 ~0 -0")


def test_model_availability_changes_pipeline_version():
    from kmu_rag.ingestion import ner

    c = StaticConnector([("file:a", "Urlaub zwanzig Tage")])
    sync.sync_index("fixed-base", [c])
    ner.set_nlp_loader(lambda name: object())  # spaCy "becomes available"
    assert sync.pipeline_version().endswith("+spacy")
    assert sync.sync_index("fixed-base", [c]).updated == ["file:a"]


def test_old_manifest_without_version_counts_as_changed_once():
    c = StaticConnector([("file:a", "Urlaub zwanzig Tage")])
    sync.sync_index("fixed-base", [c])
    path = get_store("fixed-base").path / "manifest.json"
    data = json.loads(path.read_text())
    for entry in data.values():
        entry.pop("pipeline_version")
    path.write_text(json.dumps(data))
    assert sync.sync_index("fixed-base", [c]).updated == ["file:a"]
    assert sync.sync_index("fixed-base", [c]).updated == []


def test_sync_holds_cross_process_file_lock_and_creates_it(monkeypatch):
    import fcntl

    s = get_settings()
    lock_path = s.var_dir / "index" / ".fixed-base.sync.lock"
    seen = {}
    orig = sync._apply

    def spy(*a, **k):
        probe = open(lock_path, "a+")
        try:
            fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
            seen["held"] = False
        except BlockingIOError:
            seen["held"] = True
        finally:
            probe.close()
        return orig(*a, **k)

    monkeypatch.setattr(sync, "_apply", spy)
    sync.sync_index("fixed-base", [StaticConnector([("file:a", "x")])])
    assert lock_path.exists() and seen["held"] is True
