from dataclasses import replace

from langchain_core.documents import Document

from kmu_rag.config import get_preset
from kmu_rag.ingestion.store import get_store
from kmu_rag.retrieval import retrieve


def _doc(sid, i, text, roles, stype="pdf"):
    return Document(page_content=text, metadata={
        "source_id": sid, "source_type": stype, "title": sid, "url": None, "access_roles": roles,
        "chunk_id": f"{sid}#{i}", "heading_path": "", "entities": {}, "page": None})


def _fill():
    get_store("fixed-base").add([
        _doc("file:report.pdf", 0, "Umsatz 2025 betrug 120 Millionen", ["manager"]),
        _doc("file:report.pdf", 1, "Umsatz Prognose 2026", ["manager"]),
        _doc("file:public.pdf", 0, "Umsatz Ziele allgemein", ["manager", "user"]),
        _doc("mail:INBOX/t1", 0, "Umsatz Mail an alle", ["manager", "user"], "mail"),
    ])


def test_user_never_sees_manager_only_chunks():
    _fill()
    cfg = replace(get_preset("R0"), k=5)
    docs = retrieve("Umsatz 2025", "user", cfg)
    assert docs and all("user" in d.metadata["access_roles"] for d in docs)
    assert all("score" in d.metadata for d in docs)


def test_manager_gets_top_hit():
    _fill()
    docs = retrieve("Umsatz 2025 120 Millionen", "manager", get_preset("R0"))
    assert docs[0].metadata["chunk_id"] == "file:report.pdf#0"


def test_source_type_filter_s0_pdf_only():
    _fill()
    docs = retrieve("Umsatz Mail", "user", get_preset("S0"))
    assert docs and all(d.metadata["source_type"] == "pdf" for d in docs)


def test_empty_store_returns_empty():
    assert retrieve("x", "user", get_preset("R0")) == []
