import csv
import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from kmu_rag.settings import get_settings
from kmu_rag.ui.views import evaluation as ev
from tests.ui.test_app import APP, fake_result  # noqa: F401  (reuse the result factory)

REPO = Path(__file__).resolve().parents[2]


def make_results(d: Path, s0=0.41, s2=0.36) -> Path:
    d.mkdir(parents=True, exist_ok=True)
    rows = []
    for p, cr, mrr in [("R0", .5, .7), ("R1", .6, .8), ("R4", .65, .74), ("S0", s0, .3), ("S2", s2, .3)]:
        rows += [(p, "n", 65), (p, "correct_rate", cr), (p, "mrr", mrr), (p, "recall@5", .8), (p, "ndcg@5", .7),
                 (p, "rbac_leak_rate", 0.0), (p, "routing_accuracy", ""), (p, "mean_runs", 2.0 if p == "S2" else 1.0),
                 (p, "latency_median_ms", 1500), (p, "correct_rate@pdf", .5), (p, "correct_rate@web", .2)]
    with (d / "summary.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["preset", "metric", "value"])
        w.writerows(rows)
    (d / "rows.jsonl").write_text(json.dumps({"preset": "S2", "item_id": "rbac-001", "category": "rbac",
                                              "leak": False, "error": None}) + "\n")
    (d / "finetune").mkdir(exist_ok=True)
    (d / "finetune" / "metrics.json").write_text(json.dumps({
        "test_pairs": 5, "test_documents": ["a"], "corpus_chunks": 9, "models": {"base": "b", "finetuned": "f"},
        "metrics": {"base": {"n": 5, "source_mrr": 0.8, "chunk_recall@5": 0.8},
                    "finetuned": {"n": 5, "source_mrr": 0.9, "chunk_recall@5": 1.0}}}))
    return d


def test_load_summary_missing_and_values(tmp_path):
    assert ev.load_summary(tmp_path / "nope") is None
    s = ev.load_summary(make_results(tmp_path / "r"))
    assert s["S2"]["correct_rate"] == 0.36 and s["S2"]["routing_accuracy"] is None
    assert ev.best_retrieval_preset(s) == "R4"


def test_note_cites_numbers_from_summary(tmp_path):
    s = ev.load_summary(make_results(tmp_path / "r", s0=0.5, s2=0.25))
    note = ev.system_comparison_note(s)
    assert "50.0 %" in note and "25.0 %" in note and "nicht" in note
    s = ev.load_summary(make_results(tmp_path / "r2", s0=0.2, s2=0.7))
    assert "70.0 %" in ev.system_comparison_note(s) and "liegt S2 über S0" in ev.system_comparison_note(s)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("VAR_DIR", str(tmp_path / "var"))
    monkeypatch.setenv("PHOENIX_COLLECTOR_ENDPOINT", "")
    monkeypatch.setattr("kmu_rag.ui.state.ensure_background_sync", lambda: None)
    get_settings.cache_clear()
    calls = []

    def fake(question, role="user", config=None):
        calls.append((question, role))
        return fake_result(question, role, config)

    monkeypatch.setattr("kmu_rag.ui.views.evaluation.answer", fake)
    yield calls
    get_settings.cache_clear()


def render_view(monkeypatch, results, **state):
    """Render only the view (no navigation) under AppTest."""
    monkeypatch.setenv("RESULTS_DIR", str(results) if results else "/nonexistent/results")
    get_settings.cache_clear()
    script = ("import sys; sys.path.insert(0, 'app')\nfrom kmu_rag.ui import theme\n"
              "from kmu_rag.ui.views import evaluation\ntheme.inject_theme()\nevaluation.render()\n")
    at = AppTest.from_string(script, default_timeout=60)
    for k, v in state.items():
        at.session_state[k] = v
    at.run()
    return at


@pytest.mark.parametrize("tab", ev.TABS)
def test_every_tab_renders_with_real_results(env, monkeypatch, tab):
    real = REPO / "results" / "final"
    at = render_view(monkeypatch, real, eval_tab=tab)
    assert not at.exception, at.exception
    assert at.radio(key="eval_tab").value == tab


@pytest.mark.parametrize("tab", ev.TABS)
def test_every_tab_renders_without_results(env, monkeypatch, tab):
    at = render_view(monkeypatch, None, eval_tab=tab)
    assert not at.exception, at.exception
    assert any("Keine Offline-Ergebnisse" in i.value for i in at.info)


def test_every_tab_renders_with_temp_results(env, monkeypatch, tmp_path):
    for tab in ev.TABS:
        at = render_view(monkeypatch, make_results(tmp_path / "r"), eval_tab=tab)
        assert not at.exception, (tab, at.exception)


def test_invalid_tab_falls_back(env, monkeypatch):
    at = render_view(monkeypatch, None, eval_tab="gibt-es-nicht")
    assert not at.exception and at.radio(key="eval_tab").value == ev.TABS[0]


def test_live_run_via_button_uses_fake_answer(env, monkeypatch):
    at = render_view(monkeypatch, None, eval_tab="Live-Testlauf")
    at.multiselect(key="eval_live_categories").set_value(["pdf", "unanswerable"])
    at.button(key="eval_live_start").click().run()
    assert not at.exception, at.exception
    assert len(env) == 2 and {r for _, r in env} == {"user", "manager"}
    res = at.session_state["live_eval"]
    assert res["summary"]["n"] == 2 and all(r["phase"] == "live" for r in res["rows"])
    assert any("Offline-Evaluation" in c.value for c in at.caption)


def test_auto_live_runs_once_one_per_category_and_clears_flag(env, monkeypatch):
    at = render_view(monkeypatch, None, eval_tab="Live-Testlauf", eval_auto_live=True)
    assert not at.exception, at.exception
    assert len(env) == len(ev.LIVE_CATEGORIES)  # sync excluded
    assert "eval_auto_live" not in at.session_state
    at.run()
    assert len(env) == len(ev.LIVE_CATEGORIES)  # not repeated on rerun


def test_charts_and_tables_present_with_real_results(env, monkeypatch):
    at = render_view(monkeypatch, REPO / "results" / "final", eval_tab="Agentensystem")
    assert len(at.get("vega_lite_chart")) >= 3
    assert any("Ehrliche Einordnung" in c.value for c in at.caption)


def test_evaluation_page_is_in_navigation(env, monkeypatch):
    import streamlit as st

    seen = []
    real = st.navigation

    def spy(pages, *a, **kw):
        seen.extend(pages)
        return real(pages, *a, **kw)

    monkeypatch.setattr(st, "navigation", spy)
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception, at.exception
    page = next(p for p in seen if p.url_path == "evaluation")
    assert page.title == "Evaluation" and page.icon == "📊"


def test_live_table_missing_values_show_en_dash_not_none():
    rows = [{"category": "web", "item_id": "q1", "role": "user", "route_correct": True, "route": "web",
             "expected_route": "web", "recall@5": None, "refusal_correct": None, "leak": False, "latency_ms": 1500.0},
            {"category": "internal", "item_id": "q2", "role": "user", "route_correct": True, "route": "internal",
             "expected_route": "internal", "recall@5": 0.5, "refusal_correct": True, "leak": False, "latency_ms": 900.0}]
    df = ev._live_row_table(rows)
    assert str(df["Recall@5"].dtype).startswith("float")  # numbers stay numeric
    html = ev.live_table_style(df).to_html()
    assert "None" not in html and "nan" not in html.lower().replace("nan%", "")
    assert "–" in html and "0.50" in html


def test_live_display_table_shows_en_dash_not_none():
    import numpy as np
    import pandas as pd

    from kmu_rag.ui.views import evaluation as ev

    df = pd.DataFrame({"Kategorie": ["pdf", "web"], "Recall@5": [1.0, np.nan], "Latenz (s)": [2.5, np.nan]})
    out = ev.live_display_table(df)
    assert list(out["Recall@5"]) == ["1.00", "–"] and list(out["Latenz (s)"]) == ["2.5", "–"]
    assert "None" not in out.to_csv() and "nan" not in out.to_csv().lower()
    assert df["Recall@5"].isna().sum() == 1  # the input stays numeric
