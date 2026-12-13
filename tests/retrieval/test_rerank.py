import pytest

from kmu_rag.retrieval import rerank as rerank_mod
from kmu_rag.retrieval.rerank import rerank
from tests.retrieval.conftest import FakeReranker, make_doc


def test_rerank_orders_by_score_and_truncates():
    docs = [make_doc("a#0", "x"), make_doc("b#0", "vpn vpn"), make_doc("c#0", "vpn")]
    out = rerank("vpn?", docs, top_k=2, reranker=FakeReranker("vpn"))
    assert [d.metadata["chunk_id"] for d in out] == ["b#0", "c#0"]
    assert out[0].metadata["score"] == pytest.approx(2.0)


def test_rerank_returns_copies():
    doc = make_doc("a#0", "vpn")
    out = rerank("q", [doc], top_k=1, reranker=FakeReranker("vpn"))
    assert out[0] is not doc
    assert "score" not in doc.metadata


def test_rerank_uses_global_reranker_hook():
    fake = FakeReranker("b")
    rerank_mod.set_reranker(fake)
    out = rerank("q", [make_doc("a#0", "a"), make_doc("b#0", "b")], top_k=1)
    assert out[0].metadata["chunk_id"] == "b#0"
    assert fake.calls == 1


def test_rerank_empty():
    assert rerank("q", [], top_k=3, reranker=FakeReranker("x")) == []


def test_cross_encoder_load_failure_names_model(monkeypatch):
    import sys
    import types

    def boom(*a, **k):
        raise OSError("offline")

    fake_mod = types.ModuleType("sentence_transformers")
    fake_mod.CrossEncoder = boom
    monkeypatch.setitem(sys.modules, "sentence_transformers", fake_mod)
    r = rerank_mod.CrossEncoderReranker("org/some-model")  # constructing must be cheap
    with pytest.raises(RuntimeError, match="org/some-model"):
        r.score("q", ["t"])
    assert r.score("q", []) == []
