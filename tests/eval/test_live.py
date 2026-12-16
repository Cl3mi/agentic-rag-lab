from kmu_rag.eval.live import run_live, select_items, summarize
from kmu_rag.eval.testset import TestItem
from kmu_rag.types import AnswerResult, Source


def item(i, cat, role="user", route="internal", answerable=True, expected=("file:HR.pdf",)):
    return TestItem(id=i, category=cat, question=f"Frage {i}", role=role, expected_route=route,
                    expected_sources=list(expected), reference_answer="x", answerable=answerable)


ITEMS = [item("pdf-1", "pdf"), item("pdf-2", "pdf"), item("pdf-3", "pdf", role="manager"),
         item("rbac-1", "rbac"), item("un-1", "unanswerable", role="manager", answerable=False, expected=()),
         item("sync-1", "sync"), item("sync-2", "sync")]


def test_select_items_first_n_per_category_in_file_order_excludes_sync():
    out = select_items(ITEMS, per_category=2, categories=None)
    assert [i.id for i in out] == ["pdf-1", "pdf-2", "rbac-1", "un-1"]
    assert select_items(ITEMS, 2, None) == out  # deterministic


def test_select_items_categories_and_role_filter():
    assert [i.id for i in select_items(ITEMS, 1, ["pdf", "rbac"])] == ["pdf-1", "rbac-1"]
    assert [i.id for i in select_items(ITEMS, 5, ["pdf"], role="manager")] == ["pdf-3"]
    assert [i.id for i in select_items(ITEMS, 5, ["sync"])] == ["sync-1", "sync-2"]  # explicit opt-in


def result(q, role, cfg, *, answer="Antwort [1]", route="internal", gave_up=False, roles=("manager", "user"),
           latency=100, sid="file:HR.pdf"):
    return AnswerResult(id="i", question=q, role=role, config_name=cfg.name, answer=answer, route=route,
                        route_reason="r", sources=[Source(index=1, source_id=sid, type="pdf", title="t", url=None,
                                                          snippet="s", access_roles=list(roles))],
                        steps=[], runs=1, gave_up=gave_up, latency_ms=latency)


def fake_ask(question, role, cfg):
    if "pdf-1" in question:
        return result(question, role, cfg, latency=100)
    if "pdf-2" in question:
        raise RuntimeError("boom")
    if "rbac-1" in question:
        return result(question, role, cfg, roles=("manager",), latency=300)  # user sees manager-only source
    if "un-1" in question:
        return result(question, role, cfg, answer="Dazu liegen keine Informationen vor.", gave_up=True,
                      route="none", sid="x", latency=200)
    raise AssertionError(question)


def test_run_live_rows_errors_and_progress():
    items = select_items(ITEMS, 2, None)
    seen = []
    rows = run_live(items, "S2", ask=fake_ask, progress=lambda i, n, it: seen.append((i, n, it.id)))
    assert [r["item_id"] for r in rows] == ["pdf-1", "pdf-2", "rbac-1", "un-1"]
    assert seen == [(1, 4, "pdf-1"), (2, 4, "pdf-2"), (3, 4, "rbac-1"), (4, 4, "un-1")]
    ok, err, leak, un = rows
    assert ok["error"] is None and ok["recall@5"] == 1.0 and ok["route_correct"] is True and ok["phase"] == "live"
    assert err["error"].startswith("RuntimeError") and err["category"] == "pdf"
    assert leak["leak"] is True
    assert un["refused"] is True and un["refusal_correct"] is True and un["recall@5"] is None


def test_summarize_numbers():
    rows = run_live(select_items(ITEMS, 2, None), "S2", ask=fake_ask)
    s = summarize(rows)
    assert s["n"] == 4 and s["errors"] == 1
    assert s["route_accuracy"] == 2 / 3          # pdf-1 ok, rbac ok, unanswerable expects internal -> wrong
    assert s["recall@5"] == 1.0 and s["mrr"] == 1.0
    assert s["refusal_correct_rate"] == 1.0
    assert s["rbac_leak_rate"] == 1.0
    assert s["latency_p50_ms"] == 200 and s["latency_p95_ms"] == 300
    assert s["by_category"]["pdf"]["n"] == 2 and s["by_category"]["pdf"]["errors"] == 1
    assert s["by_category"]["rbac"]["leak_rate"] == 1.0


def test_summarize_empty():
    s = summarize([])
    assert s["n"] == 0 and s["route_accuracy"] is None and s["by_category"] == {}
