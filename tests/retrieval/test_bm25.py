from kmu_rag.retrieval.bm25 import BM25Index, get_bm25, tokenize
from tests.retrieval.conftest import FakeStore, make_doc


def test_tokenize_lowercases_and_keeps_umlauts():
    assert tokenize("Urlaubsanspruch für Mitarbeiter: 25 Tage!") == [
        "urlaubsanspruch", "für", "mitarbeiter", "25", "tage"]


def test_bm25_ranks_keyword_match_first():
    docs = [
        make_doc("a#0", "General onboarding information for new staff."),
        make_doc("b#0", "Sick leave: employees get 10 sick days per year."),
        make_doc("c#0", "Marketing plan for the new product line."),
    ]
    hits = BM25Index(docs).search("sick days", k=2)
    assert hits[0][0].metadata["chunk_id"] == "b#0"
    assert all(score > 0 for _, score in hits)


def test_bm25_uses_entities_and_title():
    docs = [
        make_doc("a#0", "Quarterly numbers.", entities={"ORG": ["Siemens"]}),
        make_doc("b#0", "Unrelated text."),
    ]
    hits = BM25Index(docs).search("Siemens", k=5)
    assert [d.metadata["chunk_id"] for d, _ in hits] == ["a#0"]


def test_bm25_respects_allowed_filter_and_skips_non_matching():
    docs = [make_doc("a#0", "salary bands", roles=("manager",)),
            make_doc("b#0", "salary payment date")]
    hits = BM25Index(docs).search("salary", k=5,
                                  allowed=lambda d: "user" in d.metadata["access_roles"])
    assert [d.metadata["chunk_id"] for d, _ in hits] == ["b#0"]
    assert BM25Index(docs).search("zzz", k=5) == []


def test_bm25_empty_index():
    assert BM25Index([]).search("anything", k=3) == []


def test_get_bm25_caches_and_rebuilds_on_change():
    store = FakeStore([make_doc("a#0", "alpha")])
    first = get_bm25(store)
    assert get_bm25(store) is first
    store.add([make_doc("b#0", "beta")])
    second = get_bm25(store)
    assert second is not first
    assert [d.metadata["chunk_id"] for d, _ in second.search("beta", 3)] == ["b#0"]


def test_bm25_allowed_applied_before_truncation():
    docs = [make_doc(f"m{i}#0", "salary salary salary bands", roles=("manager",))
            for i in range(5)]
    docs += [make_doc("u1#0", "salary payment date"), make_doc("u2#0", "salary info")]
    hits = BM25Index(docs).search("salary", k=2,
                                  allowed=lambda d: "user" in d.metadata["access_roles"])
    assert sorted(d.metadata["chunk_id"] for d, _ in hits) == ["u1#0", "u2#0"]


def test_get_bm25_detects_content_change_and_keeps_one_entry_per_store():
    from kmu_rag.retrieval import bm25 as bm25_mod
    store = FakeStore([make_doc("a#0", "alpha")])
    first = get_bm25(store)
    store.replace_source("a", [make_doc("a#0", "gamma")])
    second = get_bm25(store)
    assert second is not first
    assert second.search("alpha", 3) == []
    assert len(second.search("gamma", 3)) == 1
    assert len(bm25_mod._cache) == 1


def test_get_bm25_cache_does_not_keep_dead_stores_alive():
    import gc
    from kmu_rag.retrieval import bm25 as bm25_mod
    before = len(bm25_mod._cache)
    store = FakeStore([make_doc("a#0", "alpha")])
    get_bm25(store)
    del store
    gc.collect()
    assert len(bm25_mod._cache) == before
