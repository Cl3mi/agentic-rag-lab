from kmu_rag.ui.demo import DEMO_QUESTIONS

from scripts.verify_demo import (QuestionResult, attempt_ok, badges_match, expected_badge,
                                 expected_route_label, parse_latency, parse_route, role_matches,
                                 summarize, verdict_of)

Q = {q.key: q for q in DEMO_QUESTIONS}


def test_expected_badge_per_key():
    assert [expected_badge(k) for k in ("pdf", "mail", "chat", "data", "manager-data", "web", "refusal")] == \
        ["Dokumente", "E-Mail", "Chat", "Daten", "Daten", "Web", None]
    assert {q.key for q in DEMO_QUESTIONS} == {"pdf", "mail", "chat", "data", "manager-data", "web", "refusal"}


def test_route_label_mapping_and_parse():
    assert expected_route_label("internal") == "Interne Wissensbasis"
    assert expected_route_label("none") is None
    assert parse_route("Route: Websuche · Durchläufe: 1 · Antwortzeit: 4.2 s") == "Websuche"
    assert parse_latency("Route: Websuche · Antwortzeit: 4.2 s · Preset: S2") == 4.2
    assert parse_latency("no caption") is None


def test_badges_and_role_matching():
    assert badges_match("Dokumente · 3", "Dokumente") and not badges_match("Daten · 1", "Dokumente")
    assert badges_match("  ", None) and not badges_match("Web · 1", None)
    assert role_matches("Manager:in", "manager") and role_matches("Mitarbeiter:in (User)", "user")
    assert not role_matches("Manager:in", "user")


def test_attempt_ok_and_summary():
    assert attempt_ok(Q["web"], route="Websuche", badge_text="Web · 2", refusal=False)
    assert not attempt_ok(Q["web"], route="Interne Wissensbasis", badge_text="Web · 2", refusal=False)
    assert attempt_ok(Q["refusal"], route="Interne Wissensbasis", badge_text="", refusal=True)
    assert not attempt_ok(Q["refusal"], route="x", badge_text="Daten · 1", refusal=False)
    assert verdict_of({"a": True, "b": False}) == "FAIL" and verdict_of({"a": True}) == "PASS"
    rep = summarize([QuestionResult("pdf", verdict="PASS", latency_s=2.0), QuestionResult("web", verdict="FAIL")],
                    {"architecture_graph": True})
    assert rep["passed"] == 1 and rep["failed"] == ["web"] and not rep["ok"] and rep["mean_latency_s"] == 2.0
