import importlib.util
import json
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location("fill_report", Path(__file__).parents[2] / "scripts" / "fill_report.py")
fr = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(fr)


def test_format_value_german():
    assert fr.format_value(0.785, "pct") == "78,5 %"
    assert fr.format_value(0.8412, "f2") == "0,84"
    assert fr.format_value(2345, "s") == "2,3 s"
    assert fr.format_value(21, "int") == "21"
    assert fr.format_value(1.25, "f1") == "1,2"  # banker's rounding is fine, consistent across the report
    with pytest.raises(ValueError):
        fr.format_value(1, "xyz")


def test_fill_replaces_tokens_and_reports_missing():
    values = {"metric:S2:correct_rate": 0.8, "ft:base:source_mrr": 0.61, "count:testset": 60}
    text, missing = fr.fill(
        "K: {{metric:S2:correct_rate:pct}}, MRR {{ft:base:source_mrr}}, n={{count:testset:int}}, x={{metric:S9:nope}}",
        values,
    )
    assert text == "K: 80,0 %, MRR 0,61, n=60, x={{metric:S9:nope}}"
    assert missing == ["metric:S9:nope"]


def test_load_values(tmp_path):
    (tmp_path / "summary.csv").write_text("preset,metric,value\nS2,correct_rate,0.8\nR0,routing_accuracy,\n")
    (tmp_path / "finetune").mkdir()
    (tmp_path / "finetune" / "metrics.json").write_text(json.dumps({"test_pairs": 51, "test_documents": ["a", "b"], "metrics": {"base": {"source_mrr": 0.5}}}))
    testset = tmp_path / "t.yaml"
    testset.write_text("- {id: a, category: pdf}\n- {id: b, category: web}\n- {id: c, category: pdf}\n")
    v = fr.load_values(tmp_path, testset)
    assert v["metric:S2:correct_rate"] == 0.8
    assert "metric:R0:routing_accuracy" not in v  # empty → missing → error if referenced
    assert v["ft:base:source_mrr"] == 0.5
    assert v["ft:test_pairs"] == 51 and v["ft:test_documents"] == 2
    assert v["count:testset"] == 3 and v["count:testset:pdf"] == 2


def test_open_auswertung_markers():
    assert fr.open_markers("a <!-- AUSWERTUNG: x --> b <!-- AUSWERTUNG: y -->") == 2
    assert fr.open_markers("done") == 0
