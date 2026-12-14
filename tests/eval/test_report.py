import csv
import json

import pytest

from kmu_rag.eval.report import best_retrieval_preset, build, merge, summarize


def _row(preset, item, cat="pdf", phase="main", **kw):
    r = {"key": f"{preset}|{item}|{phase}", "preset": preset, "item_id": item, "category": cat, "phase": phase,
         "route": "internal", "route_correct": True, "answerable": True, "recall@5": 1.0, "mrr": 1.0, "ndcg@5": 1.0,
         "runs": 1, "gave_up": False, "refused": False, "refusal_correct": True, "leak": False, "latency_ms": 1000,
         "error": None}
    r.update(kw)
    return r


def _j(key, c, g=5, h=False):
    return {"key": key, "correctness": c, "groundedness": g, "hallucination": h, "answerable_from_context": True, "runs": 3}


@pytest.fixture
def rows():
    rs = [
        _row("S2", "a", latency_ms=1000),
        _row("S2", "b", latency_ms=3000, route="data", route_correct=False, mrr=0.5, **{"recall@5": 0.0}),
        _row("S2", "r", cat="rbac", answerable=False, refused=True, refusal_correct=True, leak=False, **{"recall@5": None, "mrr": None, "ndcg@5": None}),
        _row("S2", "s", cat="sync", phase="before"),
        _row("S2", "s", cat="sync", phase="after", runs=3, gave_up=True),
        {"key": "S2|e|main", "preset": "S2", "item_id": "e", "category": "pdf", "phase": "main", "error": "boom"},
        _row("R0", "a", route_correct=None, mrr=0.25),
    ]
    js = [_j("S2|a|main", 5), _j("S2|b|main", 2, h=True), _j("S2|r|main", 5), _j("S2|s|before", 4), _j("S2|s|after", 3), _j("R0|a|main", 4)]
    return merge(rs, js)


def test_summarize_core_metrics(rows):
    s = summarize(rows)["S2"]
    assert s["n"] == 5 and s["errors"] == 1
    # correct_rate over main+after judged rows: a(5) b(2) r(5) s-after(3) → 2/4
    assert s["correct_rate"] == 0.5
    assert s["hallucination_rate"] == 0.25
    assert s["recall@5"] == 0.5 and s["mrr"] == 0.75
    assert s["routing_accuracy"] == pytest.approx(3 / 4)
    assert s["rbac_leak_rate"] == 0.0
    assert s["refusal_accuracy"] == 1.0
    assert s["sync_before_correct"] == 1.0 and s["sync_after_correct"] == 0.0
    assert s["gave_up_rate"] == pytest.approx(1 / 4)
    assert s["latency_median_ms@internal"] == 1000
    assert s["latency_median_ms@data"] == 3000
    assert s["correct_rate@pdf"] == 0.5


def test_routing_accuracy_absent_for_non_agent_presets(rows):
    assert summarize(rows)["R0"]["routing_accuracy"] is None


def test_best_retrieval_preset():
    summary = {"R0": {"correct_rate": 0.5, "mrr": 0.9}, "R3": {"correct_rate": 0.7, "mrr": 0.6},
               "R4": {"correct_rate": 0.7, "mrr": 0.8}, "S2": {"correct_rate": 0.99, "mrr": 1.0}}
    assert best_retrieval_preset(summary) == "R4"


def test_build_writes_outputs(tmp_path, rows):
    raw_rows = [{k: v for k, v in r.items() if k != "judge"} for r in rows]
    (tmp_path / "rows.jsonl").write_text("\n".join(json.dumps(r) for r in raw_rows) + "\n")
    js = [r["judge"] | {"key": r["key"]} for r in rows if r.get("judge")]
    (tmp_path / "judgments.jsonl").write_text("\n".join(json.dumps(j) for j in js) + "\n")
    build(tmp_path)
    with (tmp_path / "summary.csv").open() as f:
        recs = list(csv.DictReader(f))
    assert {"preset", "metric", "value"} == set(recs[0].keys())
    assert any(r["preset"] == "S2" and r["metric"] == "correct_rate" and r["value"] == "0.5" for r in recs)
    md = (tmp_path / "tables.md").read_text()
    assert "Retrieval-Ablation" in md and "Systemevaluation" in md
    charts = {p.name for p in (tmp_path / "charts").iterdir()}
    assert {"correctness_system.png", "latency_by_route.png", "retries.png", "rbac_matrix.png"} <= charts
