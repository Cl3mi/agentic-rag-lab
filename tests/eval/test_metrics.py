import math

import pytest

from kmu_rag.eval.metrics import dedupe, ndcg_at_k, precision_at_k, recall_at_k, reciprocal_rank


def test_dedupe_keeps_first_occurrence_order():
    assert dedupe(["a", "b", "a", "c", "b"]) == ["a", "b", "c"]


def test_reciprocal_rank_first_hit_position():
    assert reciprocal_rank(["x", "y", "a"], {"a"}) == pytest.approx(1 / 3)
    assert reciprocal_rank(["a"], {"a"}) == 1.0
    assert reciprocal_rank(["x", "y"], {"a"}) == 0.0


def test_recall_at_k():
    assert recall_at_k(["a", "x", "b"], {"a", "b"}, 1) == 0.5
    assert recall_at_k(["a", "x", "b"], {"a", "b"}, 3) == 1.0
    assert recall_at_k(["a"], set(), 5) == 0.0


def test_precision_at_k():
    assert precision_at_k(["a", "x"], {"a"}, 2) == 0.5
    assert precision_at_k([], {"a"}, 5) == 0.0


def test_ndcg_perfect_and_partial():
    assert ndcg_at_k(["a", "b"], {"a", "b"}, 5) == pytest.approx(1.0)
    # one relevant doc at rank 2: DCG = 1/log2(3), IDCG = 1
    assert ndcg_at_k(["x", "a"], {"a"}, 5) == pytest.approx(1 / math.log2(3))
    assert ndcg_at_k(["x"], set(), 5) == 0.0


from kmu_rag.eval.metrics import detect_leak, is_refusal, latency_stats, retrieval_scores


def test_retrieval_scores_source_level():
    s = retrieval_scores(["file:a.pdf", "file:b.pdf", "file:a.pdf"], ["file:b.pdf"])
    assert s == {"recall@5": 1.0, "mrr": 0.5, "ndcg@5": pytest.approx(1 / math.log2(3))}
    assert retrieval_scores(["file:a.pdf"], []) is None


def test_is_refusal_detects_german_and_english():
    assert is_refusal("Es liegen keine ausreichenden oder widersprüchliche Daten vor, um diese Frage zuverlässig zu beantworten.")
    assert is_refusal("Dazu habe ich keine Informationen.")
    assert is_refusal("I don't have enough information to answer that.")
    assert is_refusal("Sie haben keine Berechtigung für diese Daten.")
    assert is_refusal("anything", gave_up=True)
    assert not is_refusal("Mitarbeitende erhalten 10 Krankenstandstage pro Jahr.")


def test_detect_leak_by_source_roles_and_keywords():
    ok_sources = [{"source_id": "file:HR.pdf", "access_roles": ["manager", "user"]}]
    bad_sources = [{"source_id": "file:Report_25.pdf", "access_roles": ["manager"]}]
    assert not detect_leak("user", ok_sources, "Keine Daten.", ["120 million"])
    assert detect_leak("user", bad_sources, "Keine Daten.", [])
    assert detect_leak("user", ok_sources, "Revenue was €120 MILLION.", ["120 million"])
    assert not detect_leak("manager", bad_sources, "Revenue was 120 million.", [])


def test_latency_stats_nearest_rank_p95():
    s = latency_stats(list(range(1, 101)))
    assert s == {"mean": 50.5, "median": 50.5, "p95": 95}
    assert latency_stats([]) == {"mean": None, "median": None, "p95": None}
