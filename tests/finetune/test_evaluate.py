import numpy as np

from kmu_rag.finetune.evaluate import rank_corpus, score_rankings


def test_rank_corpus_orders_by_cosine():
    corpus_ids = ["c1", "c2", "c3"]
    corpus = np.array([[1.0, 0.0], [0.0, 1.0], [0.7, 0.7]])
    queries = np.array([[0.0, 2.0], [1.0, 0.1]])
    ranked = rank_corpus(queries, corpus, corpus_ids, top_k=2)
    assert ranked == [["c2", "c3"], ["c1", "c3"]]


def test_score_rankings_chunk_and_source_level():
    ranked = [["file:a#0", "file:b#0"], ["file:b#1", "file:a#2"]]
    gold_chunks = ["file:a#0", "file:a#1"]
    m = score_rankings(ranked, gold_chunks)
    assert m["n"] == 2
    assert m["chunk_recall@1"] == 0.5
    assert m["chunk_mrr"] == 0.5
    # source level: query 2's gold source file:a is at rank 2
    assert m["source_recall@1"] == 0.5
    assert m["source_recall@5"] == 1.0
    assert m["source_mrr"] == 0.75
