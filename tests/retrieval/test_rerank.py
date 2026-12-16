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


class CapturingReranker:
    def __init__(self, scores=None):
        self.texts: list[str] = []
        self.scores = scores

    def score(self, query, texts):
        self.texts = list(texts)
        return self.scores if self.scores is not None else [0.0] * len(texts)


def test_rerank_scores_heading_path_plus_content():
    with_heading = make_doc("a#0", "body text")
    with_heading.metadata["heading_path"] = "HR > Urlaub"
    plain = make_doc("b#0", "other body")
    cap = CapturingReranker()
    rerank("q", [with_heading, plain], top_k=2, reranker=cap)
    assert cap.texts == ["HR > Urlaub\nbody text", "other body"]


def test_rerank_score_count_mismatch_raises():
    with pytest.raises(ValueError, match="scores"):
        rerank("q", [make_doc("a#0", "x"), make_doc("b#0", "y")], top_k=2,
               reranker=CapturingReranker(scores=[1.0]))


def test_rerank_metadata_is_deep_copied():
    doc = make_doc("a#0", "vpn", entities={"ORG": ["X"]})
    out = rerank("q", [doc], top_k=1, reranker=FakeReranker("vpn"))
    out[0].metadata["access_roles"].append("intruder")
    out[0].metadata["entities"]["ORG"].append("Y")
    assert doc.metadata["access_roles"] == ["manager", "user"]
    assert doc.metadata["entities"] == {"ORG": ["X"]}


def _failing_encoder(monkeypatch, counter):
    import sys
    import types

    def boom(*a, **k):
        counter.append(1)
        raise OSError("offline")

    fake_mod = types.ModuleType("sentence_transformers")
    fake_mod.CrossEncoder = boom
    monkeypatch.setitem(sys.modules, "sentence_transformers", fake_mod)


def test_cross_encoder_failure_is_negative_cached_with_backoff(monkeypatch):
    attempts: list[int] = []
    _failing_encoder(monkeypatch, attempts)
    now = [1000.0]
    monkeypatch.setattr(rerank_mod, "_monotonic", lambda: now[0])
    r = rerank_mod.CrossEncoderReranker("org/some-model")
    with pytest.raises(RuntimeError, match="org/some-model") as first:
        r.score("q", ["t"])
    now[0] += 30  # inside the backoff window: fail fast, no new load attempt
    with pytest.raises(RuntimeError, match="org/some-model") as second:
        r.score("q", ["t"])
    assert len(attempts) == 1
    assert str(second.value) == str(first.value)
    now[0] += 31  # window over: retry once
    with pytest.raises(RuntimeError):
        r.score("q", ["t"])
    assert len(attempts) == 2
