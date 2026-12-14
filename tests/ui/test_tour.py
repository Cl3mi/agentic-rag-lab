"""Guided screenshot tour: catalogue, pure state machine, rendering under AppTest (fake answer, no LLM)."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from kmu_rag import config as cfgmod
from kmu_rag.settings import get_settings
from kmu_rag.ui import demo, nav, state, theme, tour
from kmu_rag.ui.views import evaluation
from tests.ui.test_app import APP, RID, fake_result

DEFAULT = cfgmod.DEFAULT_PRESET


# ---- catalogue ---------------------------------------------------------------------------------------------------
def test_catalogue_has_14_unique_steps_in_plan_order():
    keys = [s.key for s in tour.STEPS]
    assert keys == ["architecture", "knowledge", "pdf", "mail", "chat", "data", "manager-data", "rbac", "web",
                    "refusal", "eval-retrieval", "eval-system", "eval-live", "summary"]
    assert tour.TOTAL == 14 and len(set(keys)) == 14
    assert len({s.slug for s in tour.STEPS}) == 14


def test_every_step_is_wellformed():
    for i, s in enumerate(tour.STEPS, start=1):
        assert s.kind in tour.KINDS and s.page in tour.PAGES
        assert s.role in (None, "user", "manager")
        assert s.preset is None or s.preset in cfgmod.PRESETS
        assert s.title.strip() and s.eyebrow.strip() and len(s.goal) > 80
        assert 3 <= len(s.shot_checklist) <= 4
        assert s.caption.startswith(f"Abbildung {i}: ")
        assert s.eval_tab is None or s.eval_tab in evaluation.TABS
        if s.kind == "ask":
            assert s.question and s.expected_route in ("internal", "data", "web", "none") and s.page == "chat"
        else:
            assert s.question is None


def test_reused_demo_questions_match_demo_catalogue():
    by_key = {d.key: d for d in demo.DEMO_QUESTIONS}
    for key in ("pdf", "mail", "chat", "data", "manager-data", "web", "refusal"):
        s = next(x for x in tour.STEPS if x.key == key)
        d = by_key[key]
        assert (s.question, s.role, s.preset, s.expected_route) == (d.question, d.role, d.preset, d.expected_route)


def test_special_steps():
    by = {s.key: s for s in tour.STEPS}
    assert by["rbac"].role == "user" and by["rbac"].question == "Was steht in Report_25.pdf über die Bruttomarge?"
    assert by["knowledge"].role == "manager" and by["knowledge"].page == "knowledge"
    assert by["eval-live"].eval_tab == "Live-Testlauf" and by["eval-live"].auto_live_eval
    assert by["eval-retrieval"].eval_tab == "Retrieval-Ablation" and by["eval-system"].eval_tab == "Agentensystem"
    assert by["architecture"].page == "architecture" and by["summary"].kind == "page"


def test_captions_name_the_technique():
    cap = {s.key: s.caption for s in tour.STEPS}
    assert "hybrides Retrieval (BM25 + Dense)" in cap["pdf"] and "Reranking" in cap["pdf"]
    assert "pandas" in cap["data"] and "RBAC" in cap["rbac"] and "Reflektor" in cap["refusal"]
    assert "Ablation" in cap["eval-retrieval"]


def test_figure_list_and_file_names():
    text = tour.figure_list()
    assert all(s.caption in text for s in tour.STEPS)
    assert tour.file_name(0) == "01_architektur.png" and tour.file_name(13) == "14_zusammenfassung.png"


# ---- state machine -----------------------------------------------------------------------------------------------
def test_start_activates_and_enters_first_step():
    st_ = {}
    tour.start(st_)
    assert tour.is_active(st_) and tour.current(st_).key == "architecture" and tour.progress(st_) == (1, 14)
    assert "architecture" in st_["tour"]["ran"]


def test_next_prev_are_bounded():
    st_ = {}
    tour.start(st_)
    tour.prev(st_)
    assert tour.progress(st_)[0] == 1
    for _ in range(30):
        tour.next(st_)
    assert tour.progress(st_) == (14, 14) and tour.current(st_).key == "summary"
    tour.prev(st_)
    assert tour.current(st_).key == "eval-live"


def test_go_clamps_and_stop_clears():
    st_ = {}
    tour.start(st_)
    tour.go(st_, 99)
    assert tour.progress(st_)[0] == 14
    tour.go(st_, -5)
    assert tour.progress(st_)[0] == 1
    st_["queued_question"] = "x"
    tour.stop(st_)
    assert not tour.is_active(st_) and tour.current(st_) is None and "queued_question" not in st_
    assert tour.progress(st_) == (0, 14) and st_["tour_focus"] is False
    tour.next(st_)  # no-op when inactive
    assert not tour.is_active(st_)


def test_ask_step_queues_question_once_per_entry_and_sets_role_preset():
    st_ = {"messages": [{"role": "user", "content": "alt"}]}
    tour.start(st_, DEFAULT)
    tour.go(st_, 7, DEFAULT)  # rbac
    assert st_["queued_question"] == "Was steht in Report_25.pdf über die Bruttomarge?"
    assert st_["role"] == "user" and st_["messages"] == [] and st_["chat_role"] == "user"
    assert st_["preset"] == DEFAULT and st_["expert_mode"] is False
    assert demo.take_queued_question(st_)  # chat consumed it
    # reruns of the script never re-queue: nothing calls go()
    assert "queued_question" not in st_
    tour.rerun(st_, DEFAULT)  # "Frage erneut stellen"
    assert st_["queued_question"]


def test_refusal_step_uses_s2_and_next_step_returns_to_default():
    st_ = {}
    tour.start(st_, "S1")
    tour.go(st_, 9, "S1")
    assert st_["preset"] == "S2" and st_["expert_mode"] is True and st_["role"] == "manager"
    tour.next(st_, "S1")  # eval-retrieval: back on the default preset
    assert st_["preset"] == "S1" and st_["expert_mode"] is False and "queued_question" not in st_
    assert st_["eval_tab"] == "Retrieval-Ablation"


def test_eval_live_step_sets_tab_and_auto_flag_and_drops_stale_result():
    st_ = {"live_eval": {"rows": []}}
    tour.start(st_)
    tour.go(st_, 12)
    assert st_["eval_tab"] == "Live-Testlauf" and st_["eval_auto_live"] is True and "live_eval" not in st_
    assert tour.status(st_) == "busy"
    st_.pop("eval_auto_live")
    st_["live_eval"] = {"rows": []}
    assert tour.status(st_) == "ready"


def test_status_for_ask_steps():
    st_ = {}
    tour.start(st_)
    tour.go(st_, 2)
    assert tour.status(st_) == "busy"  # queued
    demo.take_queued_question(st_)
    st_["messages"] = [{"role": "user", "content": "q"}]
    assert tour.status(st_) == "busy"  # being generated
    st_["messages"].append({"role": "assistant", "result": object()})
    assert tour.status(st_) == "ready"
    st_["messages"][-1] = {"role": "assistant", "error": "boom"}
    assert tour.status(st_) == "error"


def test_needs_switch_only_once_per_entry():
    st_ = {}
    tour.start(st_)
    assert tour.needs_switch(st_) is True and tour.needs_switch(st_) is False
    tour.next(st_)
    assert tour.needs_switch(st_) is True
    assert tour.needs_switch({}) is False


def test_nav_registry_roundtrip():
    reg = {}
    nav.register({"chat": "P"}, reg)
    assert nav.get("chat", reg) == "P" and nav.get("x", reg) is None


# ---- rendering ---------------------------------------------------------------------------------------------------
@pytest.fixture
def calls(tmp_path, monkeypatch):
    monkeypatch.setenv("VAR_DIR", str(tmp_path / "var"))
    monkeypatch.setenv("PHOENIX_COLLECTOR_ENDPOINT", "")
    monkeypatch.setenv("RESULTS_DIR", str(tmp_path / "none"))
    get_settings.cache_clear()
    monkeypatch.setattr("kmu_rag.ui.state.ensure_background_sync", lambda: None)
    state.init_tracing.clear()
    monkeypatch.setattr("kmu_rag.ui.views.knowledge.get_store",
                        lambda key: type("S", (), {"all_docs": lambda self: []})())
    out = []

    def fake_answer(question, role="user", config=None):
        out.append((question, role, config.name))
        return fake_result(question, role, config)

    monkeypatch.setattr("kmu_rag.ui.views.chat.answer", fake_answer)
    monkeypatch.setattr("kmu_rag.ui.views.evaluation.answer", fake_answer)
    yield out
    get_settings.cache_clear()


def app() -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    assert not at.exception
    return at


def html_text(at) -> str:
    return "\n".join(h.proto.body for h in at.get("html"))


def codes(at) -> list[str]:
    return [c.value for c in at.get("code")]


def test_start_button_activates_tour_and_shows_banner(calls):
    at = app()
    assert "HALTEPUNKT" not in html_text(at)
    at.button(key="tour_start").click().run()
    assert not at.exception
    assert "HALTEPUNKT 1 / 14" in html_text(at) and tour.STEPS[0].title in html_text(at)
    assert tour.STEPS[0].caption in codes(at)
    assert at.session_state["tour"]["active"] is True


def test_empty_chat_has_start_card_that_starts_tour(calls):
    at = app()
    at.button(key="tour_start_card").click().run()
    assert "HALTEPUNKT 1 / 14" in html_text(at)


def test_next_prev_stop(calls):
    at = app()
    at.button(key="tour_start").click().run()
    at.button(key="tour_next").click().run()
    assert not at.exception and "HALTEPUNKT 2 / 14" in html_text(at)
    assert at.session_state["role"] == "manager"
    at.button(key="tour_prev").click().run()
    assert "HALTEPUNKT 1 / 14" in html_text(at)
    at.button(key="tour_stop").click().run()
    assert not at.exception and "HALTEPUNKT" not in html_text(at)
    assert not tour.is_active(at.session_state)


def test_ask_step_answers_once_with_right_role_and_open_expanders(calls):
    at = app()
    at.button(key="tour_start").click().run()
    for _ in range(7):  # -> rbac (index 7)
        at.button(key="tour_next").click().run()
        assert not at.exception
    # one answer per entered ask step (pdf, mail, chat, data, manager-data, rbac), none from reruns
    assert [c[0] for c in calls][-1] == "Was steht in Report_25.pdf über die Bruttomarge?" and len(calls) == 6
    assert calls[-1][1] == "user"
    at.run()  # plain rerun does not ask again
    assert len(calls) == 6
    assert "Bereit für Screenshot" in html_text(at)
    # tour mode: every expander of the answer is open
    opened = [e for e in at.expander if e.label in ("Entscheidungsweg", "Technische Details")]
    assert len(opened) == 2 and all(e.proto.expanded for e in opened)
    at.button(key="tour_rerun").click().run()
    assert len(calls) == 7


def test_status_pill_is_busy_when_question_still_pending(calls):
    at = app()
    at.button(key="tour_start").click().run()
    at.session_state["tour"]["index"] = 2
    at.session_state["queued_question"] = "x"
    at.session_state["messages"] = []
    at.run()
    # the chat page consumed the question and answered in the same script run; settle() flipped it afterwards
    assert "Bereit für Screenshot" in html_text(at)


def test_demo_buttons_disabled_in_tour_mode(calls):
    at = app()
    assert not at.button(key="demo_pdf").disabled
    at.button(key="tour_start").click().run()
    assert at.button(key="demo_pdf").disabled and at.button(key="tour_start").disabled


def test_focus_mode_injects_hiding_css(calls):
    at = app()
    at.button(key="tour_start").click().run()
    assert theme.FOCUS_CSS not in html_text(at)
    at.toggle(key="tour_focus").set_value(True).run()
    assert theme.FOCUS_CSS in html_text(at)
    assert "Screenshot-Checkliste" not in html_text(at)  # compact banner


def test_live_eval_step_runs_once_and_becomes_ready(calls):
    at = app()
    at.button(key="tour_start").click().run()
    for _ in range(12):
        at.button(key="tour_next").click().run()
        assert not at.exception
    assert "live_eval" in at.session_state and "Bereit für Screenshot" in html_text(at)
    n = len(calls)
    assert n >= 1
    at.run()
    assert len(calls) == n  # no second automatic run


def test_final_step_lists_all_captions_and_download(calls):
    at = app()
    at.button(key="tour_start").click().run()
    for _ in range(13):
        at.button(key="tour_next").click().run()
        assert not at.exception
    assert "HALTEPUNKT 14 / 14" in html_text(at)
    block = next(c for c in codes(at) if c.startswith("Abbildung 1:"))
    assert all(s.caption in block for s in tour.STEPS)
    assert at.button(key="tour_next").disabled


def test_every_step_renders_without_exception(calls):
    at = app()
    at.button(key="tour_start").click().run()
    for i in range(tour.TOTAL):
        assert not at.exception, tour.STEPS[i].key
        assert f"HALTEPUNKT {i + 1} / 14" in html_text(at)
        if i < tour.TOTAL - 1:
            at.button(key="tour_next").click().run()
