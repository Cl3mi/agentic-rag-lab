import pytest

from kmu_rag.ingestion.chunking import chunk_item
from kmu_rag.types import SourceItem

META_KEYS = {"source_id", "source_type", "title", "url", "access_roles", "chunk_id",
             "heading_path", "entities", "page"}


def _item(text):
    return SourceItem("file:hr.pdf", "pdf", "HR", text, ["manager"], url=None).with_hash()


def test_fixed_chunks_have_metadata_contract():
    text = " ".join(f"Satz{i} über Urlaub und Krankenstand." for i in range(200))
    docs = chunk_item(_item(text), "fixed")
    assert len(docs) > 1
    assert all(len(d.page_content) <= 512 for d in docs)
    assert [d.metadata["chunk_id"] for d in docs[:2]] == ["file:hr.pdf#0", "file:hr.pdf#1"]
    for d in docs:
        assert set(d.metadata) == META_KEYS
        assert d.metadata["access_roles"] == ["manager"]
        assert d.metadata["source_type"] == "pdf"
        assert d.metadata["heading_path"] == ""
        assert d.metadata["entities"] == {}


def test_empty_text_gives_no_chunks():
    assert chunk_item(_item("   "), "fixed") == []


def test_unknown_mode():
    with pytest.raises(ValueError):
        chunk_item(_item("x"), "magic")
