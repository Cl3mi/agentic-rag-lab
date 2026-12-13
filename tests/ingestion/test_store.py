from langchain_core.documents import Document

from kmu_rag.ingestion.store import IndexStore, get_store
from tests.fakes import FakeEmbeddings


def _doc(sid, i, text, roles=("manager", "user")):
    return Document(page_content=text, metadata={
        "source_id": sid, "source_type": "pdf", "title": sid, "url": None,
        "access_roles": list(roles), "chunk_id": f"{sid}#{i}", "heading_path": "",
        "entities": {}, "page": None,
    })


def test_add_search_delete_persist(tmp_path):
    store = IndexStore("fixed-base", FakeEmbeddings(), tmp_path / "index")
    assert store.is_empty()
    ids = store.add([
        _doc("file:hr.pdf", 0, "Urlaub zwanzig Tage pro Jahr"),
        _doc("file:hr.pdf", 1, "Krankenstand zehn Tage"),
        _doc("file:it.pdf", 0, "VPN Zugang beantragen"),
    ])
    assert ids == ["file:hr.pdf#0", "file:hr.pdf#1", "file:it.pdf#0"]
    top_doc, score = store.dense_search("Urlaub Tage", k=1)[0]
    assert top_doc.metadata["chunk_id"] == "file:hr.pdf#0"
    assert isinstance(score, float)
    assert store.delete_source("file:hr.pdf") == 2
    assert [d.metadata["chunk_id"] for d in store.all_docs()] == ["file:it.pdf#0"]
    store.save()

    reloaded = IndexStore("fixed-base", FakeEmbeddings(), tmp_path / "index")
    assert [d.metadata["chunk_id"] for d in reloaded.all_docs()] == ["file:it.pdf#0"]


def test_delete_everything_leaves_empty_store(tmp_path):
    store = IndexStore("fixed-base", FakeEmbeddings(), tmp_path / "index")
    store.add([_doc("file:a.pdf", 0, "eins")])
    store.delete_source("file:a.pdf")
    assert store.is_empty()
    assert store.dense_search("eins", 3) == []


def test_get_store_is_cached():
    assert get_store("fixed-base") is get_store("fixed-base")
    assert get_store("fixed-base").path.name == "fixed-base"


def test_duplicate_id_add_has_no_side_effects(tmp_path):
    import pytest

    store = IndexStore("fixed-base", FakeEmbeddings(), tmp_path / "index")
    store.add([_doc("file:a.pdf", 0, "Urlaub Tage")])
    with pytest.raises(ValueError):
        store.add([_doc("file:b.pdf", 0, "neu"), _doc("file:a.pdf", 0, "doppelt")])
    assert store._faiss.index.ntotal == 1
    assert [d.metadata["chunk_id"] for d, _ in store.dense_search("Urlaub", k=3)] == ["file:a.pdf#0"]


def test_concurrent_search_and_mutation(tmp_path):
    import threading

    store = IndexStore("fixed-base", FakeEmbeddings(), tmp_path / "index")
    store.add([_doc("file:base.pdf", 0, "Urlaub Tage Basis")])
    errors: list[Exception] = []
    stop = threading.Event()

    def searcher():
        try:
            while not stop.is_set():
                store.dense_search("Urlaub", k=3)
                store.all_docs()
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    def mutator():
        try:
            for i in range(100):
                store.add([_doc("file:tmp.pdf", i, f"Text {i}")])
                store.delete_source("file:tmp.pdf")
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
        finally:
            stop.set()

    threads = [threading.Thread(target=searcher) for _ in range(4)] + [threading.Thread(target=mutator)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert not errors
