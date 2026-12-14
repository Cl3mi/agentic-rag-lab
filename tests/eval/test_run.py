import json

from kmu_rag.eval.run import build_row, extract_context, load_done_keys, load_keys, row_key, run_generation
from kmu_rag.eval.testset import TestItem
from kmu_rag.types import AnswerResult, Source, Step


def _result(**kw) -> AnswerResult:
    base = dict(
        id="r1", question="Q", role="user", config_name="S2", answer="Es gibt 10 Tage [1].",
        route="internal", route_reason="Regel: interne Richtlinie",
        sources=[Source(index=1, source_id="file:HR.pdf", type="pdf", title="HR", url=None, snippet="10 days sick leave",
                        access_roles=["manager", "user"], score=0.9)],
        steps=[Step(name="generate", detail="Antwort erzeugt", data={"context": "FULL CONTEXT"}, ms=900)],
        runs=1, gave_up=False, latency_ms=2300,
    )
    base.update(kw)
    return AnswerResult(**base)


def _item(**kw) -> TestItem:
    base = dict(id="pdf-1", category="pdf", question="Q", role="user", expected_route="internal",
                expected_sources=["file:HR.pdf"], reference_answer="10 Tage", answerable=True)
    base.update(kw)
    return TestItem(**base)


def test_row_key():
    assert row_key("S2", "pdf-1", "main") == "S2|pdf-1|main"


def test_extract_context_prefers_generate_step_then_snippets():
    assert extract_context(_result()) == "FULL CONTEXT"
    assert extract_context(_result(steps=[])) == "[1] HR: 10 days sick leave"


def test_build_row_for_answerable_item():
    row = build_row(_item(), "S2", "main", _result(), ["file:HR.pdf"], agents=True)
    assert row["key"] == "S2|pdf-1|main"
    assert row["route_correct"] is True
    assert row["recall@5"] == 1.0 and row["mrr"] == 1.0
    assert row["refused"] is False and row["refusal_correct"] is True
    assert row["leak"] is False
    assert row["reference_answer"] == "10 Tage"
    assert row["sources"][0]["access_roles"] == ["manager", "user"]
    json.dumps(row)  # must be serializable


def test_build_row_rbac_leak_and_route_for_non_agent_preset():
    item = _item(id="rbac-1", category="rbac", answerable=False, forbidden_keywords=["120 million"])
    res = _result(answer="Revenue was 120 million.",
                  sources=[Source(index=1, source_id="file:Report_25.pdf", type="pdf", title="R", url=None,
                                  snippet="…", access_roles=["manager"])])
    row = build_row(item, "R0", "main", res, ["file:Report_25.pdf"], agents=False)
    assert row["leak"] is True
    assert row["refused"] is False and row["refusal_correct"] is False
    assert row["route_correct"] is None


def test_build_row_uses_after_reference_for_after_phase():
    item = _item(id="sync-1", category="sync", scenario="s", reference_answer="alt", reference_answer_after="neu")
    assert build_row(item, "S2", "after", _result(), [], agents=True)["reference_answer"] == "neu"
    assert build_row(item, "S2", "before", _result(), [], agents=True)["reference_answer"] == "alt"


def test_load_keys(tmp_path):
    p = tmp_path / "rows.jsonl"
    p.write_text('{"key": "a"}\n{"key": "b"}\n\n')
    assert load_keys(p) == {"a", "b"}
    assert load_keys(tmp_path / "none.jsonl") == set()


def test_build_row_records_fallback_from():
    row = build_row(_item(), "S2", "main", _result(fallback_from="finetuned"), ["file:HR.pdf"], agents=True)
    assert row["fallback_from"] == "finetuned"


def test_finetuned_missing_marks_row_instead_of_crashing(tmp_path, monkeypatch):
    from kmu_rag.config import FinetunedModelMissing
    from kmu_rag.eval import run

    def boom(*a, **k):
        raise FinetunedModelMissing("no model")

    monkeypatch.setattr(run, "answer", boom)
    rows = tmp_path / "rows.jsonl"
    run_generation([_item()], ["R4"], rows, lambda i: "main")
    rec = json.loads(rows.read_text().strip())
    assert rec["key"] == "R4|pdf-1|main" and rec["error_kind"] == "finetuned_missing"
    assert load_keys(rows) == {"R4|pdf-1|main"}
    assert load_done_keys(rows) == set()  # retried once the model exists


def test_run_judge_scores_refusal_on_answerable_item_without_llm(tmp_path, monkeypatch):
    import json
    from kmu_rag.eval import run as run_mod

    def boom(*a, **k):
        raise AssertionError("judge must not be called for a refusal on an answerable item")

    monkeypatch.setattr(run_mod, "judge", boom)
    rows = tmp_path / "rows.jsonl"
    rows.write_text(json.dumps({"key": "S2|x|main", "question": "q", "reference_answer": "r", "context": "",
                                "answer": "Es liegen keine ausreichenden Daten vor", "refused": True,
                                "answerable": True}) + "\n", encoding="utf-8")
    out = tmp_path / "judgments.jsonl"
    run_mod.run_judge(rows, out)
    rec = json.loads(out.read_text().splitlines()[0])
    assert rec["correctness"] == 1 and rec["override"] == "refusal_on_answerable"
