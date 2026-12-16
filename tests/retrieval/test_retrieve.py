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


# ---- M4 final retrieve(): FakeStore-based tests -------------------------------------------
import pytest

from kmu_rag.config import PipelineConfig
from kmu_rag.retrieval import rerank as rerank_mod
from tests.retrieval.conftest import FakeReranker, FakeStore, make_doc

DENSE = PipelineConfig(name="t-dense", retrieval="dense", rerank=False, k=3)
HYBRID = PipelineConfig(name="t-hybrid", retrieval="hybrid", rerank=False, k=3)
RERANK = PipelineConfig(name="t-rr", retrieval="dense", rerank=True, k=2)


def ids(docs):
    return [d.metadata["chunk_id"] for d in docs]


def test_import_styles_resolve_to_the_function():
    import kmu_rag.retrieval as pkg
    from kmu_rag.retrieval import retrieve as fn
    assert callable(fn) and pkg.retrieve is fn and fn.__module__ == "kmu_rag.retrieval.retrieve"


def test_rbac_expands_candidate_pool_until_k_user_hits():
    manager_docs = [make_doc(f"m{i}#0", f"secret {i}", roles=("manager",)) for i in range(60)]
    user_docs = [make_doc(f"u{i}#0", f"public {i}") for i in range(3)]
    store = FakeStore(manager_docs + user_docs)  # dense order: all manager docs first
    out = retrieve("secret", "user", DENSE, store=store)
    assert ids(out) == ["u0#0", "u1#0", "u2#0"]
    assert all("user" in d.metadata["access_roles"] for d in out)
    assert len(store.dense_calls) >= 2
    assert store.dense_calls == sorted(store.dense_calls)  # monotonically widening


def test_expansion_terminates_when_index_exhausted():
    store = FakeStore([make_doc(f"m{i}#0", "s", roles=("manager",)) for i in range(50)]
                      + [make_doc("u#0", "p")])
    out = retrieve("q", "user", DENSE, store=store)  # only 1 allowed hit exists, k=3
    assert ids(out) == ["u#0"]
    assert max(store.dense_calls) <= 51

    only_forbidden = FakeStore([make_doc(f"m{i}#0", "s", roles=("manager",)) for i in range(10)])
    assert retrieve("q", "user", DENSE, store=only_forbidden) == []


def test_manager_sees_manager_docs():
    store = FakeStore([make_doc("m#0", "secret", roles=("manager",)), make_doc("u#0", "x")])
    assert ids(retrieve("secret", "manager", DENSE, store=store)) == ["m#0", "u#0"]


def test_source_types_filter():
    store = FakeStore([make_doc("mail:a#0", "x", source_type="mail"),
                       make_doc("file:b.pdf#0", "y", source_type="pdf")])
    cfg = PipelineConfig(name="t-pdf", retrieval="dense", rerank=False, source_types=("pdf",))
    assert ids(retrieve("q", "user", cfg, store=store)) == ["file:b.pdf#0"]


def test_hybrid_surfaces_keyword_doc_missing_from_dense_top():
    docs = [make_doc(f"d{i}#0", f"filler text {i}") for i in range(30)]
    docs.append(make_doc("kw#0", "The VPN token must be renewed every 90 days."))
    store = FakeStore(docs, dense_order=[f"d{i}#0" for i in range(30)] + ["kw#0"])
    # dense with a tiny pool never reaches kw#0 (k=3 -> found 3 allowed immediately)
    assert "kw#0" not in ids(retrieve("VPN token", "user", DENSE, store=store))
    assert "kw#0" in ids(retrieve("VPN token", "user", HYBRID, store=store))


@pytest.mark.parametrize("cfg", [DENSE, HYBRID, RERANK], ids=["dense", "hybrid", "rerank"])
def test_chunk_excluding_user_never_returned_for_user(cfg):
    """Carry-over (permissive default): access_roles without `user` is never leaked."""
    rerank_mod.set_reranker(FakeReranker("vpn"))
    docs = [make_doc("secret#0", "vpn vpn vpn vpn vpn", roles=("manager",)),
            make_doc("odd#0", "vpn vpn vpn", roles=()),
            make_doc("missing#0", "vpn vpn"),
            make_doc("pub#0", "vpn")]
    del docs[2].metadata["access_roles"]  # no roles at all: must be denied, not allowed
    store = FakeStore(docs)
    out = retrieve("vpn", "user", cfg, store=store)
    assert ids(out) == ["pub#0"]
    assert "secret#0" in ids(retrieve("vpn", "manager", cfg, store=store))


def test_rerank_path_reorders_pool_and_sets_score():
    docs = [make_doc("a#0", "nothing"), make_doc("b#0", "vpn"), make_doc("c#0", "vpn vpn vpn")]
    rerank_mod.set_reranker(FakeReranker("vpn"))
    out = retrieve("vpn", "user", RERANK, store=FakeStore(docs))
    assert ids(out) == ["c#0", "b#0"]
    assert out[0].metadata["score"] == pytest.approx(3.0)


@pytest.mark.parametrize("cfg", [DENSE, HYBRID, RERANK], ids=["dense", "hybrid", "rerank"])
def test_results_are_copies_with_score(cfg):
    rerank_mod.set_reranker(FakeReranker("x"))
    doc = make_doc("a#0", "x")
    out = retrieve("x", "user", cfg, store=FakeStore([doc]))
    assert out[0] is not doc
    assert "score" in out[0].metadata and "score" not in doc.metadata


def test_empty_store_and_invalid_role():
    assert retrieve("q", "user", DENSE, store=FakeStore([])) == []
    with pytest.raises(ValueError):
        retrieve("q", "admin", DENSE, store=FakeStore([make_doc("a#0", "x")]))


# ---- RBAC regression: policy change on unchanged text must not leak via the BM25 cache ----
HYBRID_RR = PipelineConfig(name="t-hybrid-rr", retrieval="hybrid", rerank=True, k=3)


@pytest.mark.parametrize("cfg", [HYBRID, HYBRID_RR], ids=["hybrid", "hybrid+rerank"])
def test_narrowed_roles_with_unchanged_text_do_not_leak_via_bm25_cache(cfg):
    rerank_mod.set_reranker(FakeReranker("vpn"))
    # a is the LAST doc so delete+re-add keeps the order (old signature stayed identical)
    store = FakeStore([make_doc("b#0", "unrelated filler"),
                       make_doc("a#0", "vpn token renewal", roles=("manager", "user"))])
    assert "a#0" in ids(retrieve("vpn token", "user", cfg, store=store))  # warms BM25 cache
    # sync: policy changed, text identical -> delete + re-add with SAME chunk id, narrower roles
    store.replace_source("a", [make_doc("a#0", "vpn token renewal", roles=("manager",))])
    assert "a#0" not in ids(retrieve("vpn token", "user", cfg, store=store))
    assert "a#0" in ids(retrieve("vpn token", "manager", cfg, store=store))


def test_stale_bm25_index_is_filtered_against_live_docs(monkeypatch):
    """Defence in depth: even if the BM25 cache were stale, live metadata decides."""
    import importlib
    from kmu_rag.retrieval import bm25 as bm25_mod
    retrieve_mod = importlib.import_module("kmu_rag.retrieval.retrieve")
    old = make_doc("a#0", "vpn token", roles=("manager", "user"))
    store = FakeStore([old, make_doc("b#0", "filler")])
    stale = bm25_mod.BM25Index([old])
    store.replace_source("a", [make_doc("a#0", "vpn token", roles=("manager",))])
    monkeypatch.setattr(retrieve_mod, "get_bm25", lambda s: stale)
    assert "a#0" not in ids(retrieve("vpn token", "user", HYBRID, store=store))


def test_stale_bm25_hit_for_deleted_chunk_is_dropped(monkeypatch):
    import importlib
    from kmu_rag.retrieval import bm25 as bm25_mod
    retrieve_mod = importlib.import_module("kmu_rag.retrieval.retrieve")
    gone = make_doc("gone#0", "vpn token")
    store = FakeStore([make_doc("b#0", "filler")])
    monkeypatch.setattr(retrieve_mod, "get_bm25", lambda s: bm25_mod.BM25Index([gone]))
    assert "gone#0" not in ids(retrieve("vpn token", "user", HYBRID, store=store))


def test_real_store_policy_change_and_store_replacement(tmp_path):
    from kmu_rag.ingestion.store import IndexStore
    from tests.fakes import FakeEmbeddings
    root = tmp_path / "index"
    store = IndexStore("fixed-base", FakeEmbeddings(), root)
    store.add([make_doc("a#0", "vpn token renewal")])
    g0 = store.generation
    assert ids(retrieve("vpn token", "user", HYBRID, store=store)) == ["a#0"]
    store.delete_source("a")
    store.add([make_doc("a#0", "vpn token renewal", roles=("manager",))])
    assert store.generation > g0
    assert retrieve("vpn token", "user", HYBRID, store=store) == []
    store.save()
    reloaded = IndexStore("fixed-base", FakeEmbeddings(), root)
    assert reloaded.generation > store.generation
    assert retrieve("vpn token", "user", HYBRID, store=reloaded) == []
    assert ids(retrieve("vpn token", "manager", HYBRID, store=reloaded)) == ["a#0"]


# ---- perf: embed once, no docstore copies ----------------------------------------------------
def test_query_embedded_once_across_expansion_and_no_docstore_copy(monkeypatch):
    manager_docs = [make_doc(f"m{i}#0", f"secret {i}", roles=("manager",)) for i in range(60)]
    store = FakeStore(manager_docs + [make_doc(f"u{i}#0", f"public {i}") for i in range(3)])
    monkeypatch.setattr(store, "all_docs", lambda: pytest.fail("all_docs() copied the docstore"))
    out = retrieve("secret", "user", DENSE, store=store)
    assert len(out) == 3 and len(store.dense_calls) >= 2
    assert store.embed_calls == 1


# ---- metadata isolation + RBAC normalisation -------------------------------------------------
@pytest.mark.parametrize("cfg", [DENSE, HYBRID, RERANK], ids=["dense", "hybrid", "rerank"])
def test_returned_metadata_is_deep_copied(cfg):
    rerank_mod.set_reranker(FakeReranker("x"))
    doc = make_doc("a#0", "x", entities={"ORG": ["Siemens"]})
    out = retrieve("x", "user", cfg, store=FakeStore([doc]))
    out[0].metadata["access_roles"].append("intruder")
    out[0].metadata["entities"]["ORG"].append("Evil")
    assert doc.metadata["access_roles"] == ["manager", "user"]
    assert doc.metadata["entities"] == {"ORG": ["Siemens"]}


@pytest.mark.parametrize("bad", ["user", "manager", None, 5, {"user": True}])
@pytest.mark.parametrize("cfg", [DENSE, HYBRID], ids=["dense", "hybrid"])
def test_non_collection_access_roles_are_denied(cfg, bad):
    d = make_doc("bad#0", "vpn")
    d.metadata["access_roles"] = bad
    store = FakeStore([d, make_doc("ok#0", "vpn")])
    assert ids(retrieve("vpn", "user", cfg, store=store)) == ["ok#0"]
    assert "bad#0" not in ids(retrieve("vpn", "manager", cfg, store=store))


@pytest.mark.parametrize("container", [tuple, set, list])
def test_tuple_set_list_access_roles_are_accepted(container):
    d = make_doc("a#0", "vpn")
    d.metadata["access_roles"] = container(["user"])
    assert ids(retrieve("vpn", "user", DENSE, store=FakeStore([d]))) == ["a#0"]


# ---- R4 without fine-tuned model: clear error, never a silent R3 ----------------------------
def test_finetuned_config_without_model_raises_before_touching_store(monkeypatch, tmp_path):
    from kmu_rag.config import FinetunedModelMissing, get_preset
    from kmu_rag.ingestion import embeddings
    from kmu_rag.ingestion import store as store_mod
    from kmu_rag.settings import get_settings
    monkeypatch.setenv("EMBED_MODEL_FINETUNED", str(tmp_path / "nope"))
    get_settings.cache_clear()
    embeddings.set_embedder_factory(None)
    monkeypatch.setattr(store_mod, "get_store", lambda key: pytest.fail("store touched"))
    import importlib
    monkeypatch.setattr(importlib.import_module("kmu_rag.retrieval.retrieve"), "get_store",
                        lambda key: pytest.fail("store touched"))
    with pytest.raises(FinetunedModelMissing, match="make finetune"):
        retrieve("q", "user", get_preset("R4"))
