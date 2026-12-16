import pytest

from kmu_rag.retrieval.fusion import rrf


def test_rrf_combines_ranks_with_k60():
    fused = rrf([["a", "b", "c"], ["b", "c", "a"]])
    assert [key for key, _ in fused] == ["b", "a", "c"]
    scores = dict(fused)
    assert scores["b"] == pytest.approx(1 / 61 + 1 / 62)
    assert scores["a"] == pytest.approx(1 / 61 + 1 / 63)
    assert scores["c"] == pytest.approx(1 / 62 + 1 / 63)


def test_rrf_item_in_one_list_only():
    fused = dict(rrf([["a"], ["b", "a"]]))
    assert fused["b"] == pytest.approx(1 / 61)
    assert fused["a"] == pytest.approx(1 / 61 + 1 / 62)


def test_rrf_ties_keep_first_appearance_order():
    assert [k for k, _ in rrf([["x"], ["y"]])] == ["x", "y"]


def test_rrf_custom_k_and_empty():
    assert rrf([]) == []
    assert dict(rrf([["a"]], k=0))["a"] == pytest.approx(1.0)
