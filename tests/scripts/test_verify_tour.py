import pytest

from kmu_rag.ui import tour
from scripts import verify_tour as vt


def step(key):
    return next(s for s in tour.STEPS if s.key == key)


def test_parse_counter_and_counter_ok():
    assert vt.parse_counter("x HALTEPUNKT 3 / 14 y") == (3, 14)
    assert vt.parse_counter("HALTEPUNKT 12/14") == (12, 14)
    assert vt.parse_counter("nichts") is None
    assert vt.counter_ok("HALTEPUNKT 1 / 14", 0) and not vt.counter_ok("HALTEPUNKT 2 / 14", 0)


def test_status_kind():
    assert vt.status_kind("Bereit für Screenshot") == "ready"
    assert vt.status_kind("Antwort wird erzeugt …") == "busy"
    assert vt.status_kind("Fehler bei der Antwort") == "error"
    assert vt.status_kind("") == "unknown"


def test_status_texts_match_the_ui():
    from kmu_rag.ui import tour_view
    texts = {k: v[0] for k, v in tour_view.STATUS_TEXT.items()}
    assert all(vt.status_kind(t) == k for k, t in texts.items())


def test_screenshot_names_and_step_selection():
    assert vt.screenshot_name(2) == "03_pdf-dokument.png"
    assert vt.steps_to_run("") == list(range(14))
    assert vt.steps_to_run("pdf,web") == [2, 8]
    with pytest.raises(ValueError):
        vt.steps_to_run("nope")


def test_ask_checks_internal_route():
    ok = vt.ask_checks(step("pdf"), route="Interne Wissensbasis", refusal=False, role_label="Mitarbeiter:in (User)",
                       source_text="alle Rollen")
    assert vt.verdict_of(ok) == "PASS"
    bad = vt.ask_checks(step("pdf"), route="Websuche", refusal=False, role_label="Mitarbeiter:in (User)", source_text="")
    assert not bad["route"]


def test_ask_checks_refusal_and_manager_role():
    ok = vt.ask_checks(step("refusal"), route="keine", refusal=True, role_label="Manager:in", source_text="")
    assert vt.verdict_of(ok) == "PASS" and "route" not in ok
    assert not vt.ask_checks(step("manager-data"), route="Datenanalyse", refusal=False, role_label="Mitarbeiter:in (User)",
                             source_text="")["role"]


def test_rbac_check_flags_manager_source_leak():
    leak = vt.ask_checks(step("rbac"), route="Interne Wissensbasis", refusal=False, role_label="Mitarbeiter:in (User)",
                         source_text="🔒 nur Manager")
    assert vt.verdict_of(leak) == "FAIL"
    clean = vt.ask_checks(step("rbac"), route="keine", refusal=True, role_label="Mitarbeiter:in (User)", source_text="")
    assert vt.verdict_of(clean) == "PASS"


def test_summarize():
    a = vt.StepResult("pdf", 2, verdict="PASS")
    b = vt.StepResult("web", 8, verdict="FAIL")
    rep = vt.summarize([a, b], "http://x")
    assert rep["passed"] == 1 and rep["failed"] == ["web"] and rep["ok"] is False
    assert vt.summarize([a])["ok"] is True and vt.summarize([])["ok"] is False


def test_shot_height_clamps_and_pads():
    from scripts.verify_tour import MAX_SHOT_HEIGHT, shot_height

    assert shot_height(300) == 1000            # never smaller than the base viewport
    assert shot_height(2000) == 2048           # content height + padding
    assert shot_height(99999) == MAX_SHOT_HEIGHT
