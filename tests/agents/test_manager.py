import pytest

from kmu_rag.agents.manager import RULES, decide, route
from kmu_rag.config import PipelineConfig

WEB_ON = PipelineConfig(name="t-web-on", web_search=True)
WEB_OFF = PipelineConfig(name="t-web-off", web_search=False)


@pytest.mark.parametrize("question", [
    "Wie hoch ist der Gesamtumsatz pro Kategorie?",
    "What is the average total amount of sales transactions?",
    "Wie viele Kunden kommen aus Österreich laut Datenbank?",
    "Which supplier has the highest total spend?",
])
def test_data_rule(question, scripted):
    chat = scripted([])
    r, reason, method = decide(question, WEB_ON)
    assert (r, method) == ("data", "rule")
    assert reason
    assert chat.calls == []


@pytest.mark.parametrize("question", [
    "Wie ist das Wetter heute in Innsbruck?",
    "What is the current EUR/USD exchange rate?",
])
def test_web_rule(question, scripted):
    scripted([])
    assert decide(question, WEB_ON)[::2] == ("web", "rule")


def test_web_rule_skipped_for_internal_topics(scripted):
    chat = scripted([("ROUTER-AUFGABE", '{"route": "internal", "reason": "Interne Richtlinie"}')])
    assert decide("Was ist die aktuelle Urlaubsregelung bei Electric Inc?", WEB_ON) == (
        "internal", "Interne Richtlinie", "llm")
    assert chat.count("ROUTER-AUFGABE") == 1


def test_pdf_fact_question_goes_to_llm_not_data_rule(scripted):
    scripted([("ROUTER-AUFGABE", '{"route": "internal", "reason": "HR-Richtlinie"}')])
    assert decide("How many sick days do employees get per year?", WEB_ON)[0] == "internal"


def test_web_disabled_never_routes_web(scripted):
    scripted([("ROUTER-AUFGABE", '{"route": "web", "reason": "Weltwissen"}')])
    assert decide("Wie ist das Wetter heute?", WEB_OFF)[0] == "internal"
    assert decide("Wer erfand das Telefon?", WEB_OFF)[0] == "internal"


def test_invalid_llm_answer_defaults_to_internal(scripted):
    scripted([("ROUTER-AUFGABE", "kein json")])
    r, reason, method = decide("Erzähl mir etwas", WEB_ON)
    assert (r, method) == ("internal", "llm")
    assert reason


def test_route_node_records_step(scripted):
    scripted([])
    out = route({"question": "Summe der Ausgaben pro Lieferant?", "config": WEB_ON, "steps": []})
    assert out["route"] == "data"
    step = out["steps"][-1]
    assert step.name == "route" and step.data == {"route": "data", "method": "rule"}
    assert "Datenanalyse" in step.detail


def test_rules_table_shape():
    assert {r.route for r in RULES} == {"data", "web", "internal"}


@pytest.mark.parametrize("question", [
    "How many sick days do employees get per year?",
    "How many vacation days do I get?",
    "What is the annual leave policy?",
    "How many holidays do we have?",
    "Is working from home allowed?",
    "What is the remote work policy?",
    "How does parental leave work?",
    "What does the expense policy say?",
    "How does onboarding work for new employees?",
    "Wie viele Urlaubstage habe ich?",
])
def test_internal_hr_rule_beats_router_llm(question, scripted):
    chat = scripted([("ROUTER-AUFGABE", '{"route": "data", "reason": "falsch"}')])
    r, reason, method = decide(question, WEB_ON)
    assert (r, method) == ("internal", "rule") and reason
    assert chat.calls == []


@pytest.mark.parametrize("question", [
    "Wie hoch sind die gesamten Ausgaben pro Lieferant?",
    "Gesamtumsatz pro Produktkategorie in den Verkaufsdaten",
    "How many vacation requests are in the sales database table?",
])
def test_data_questions_stay_data(question, scripted):
    scripted([])
    assert decide(question, WEB_ON)[::2] == ("data", "rule")


def test_data_failed_flag_routes_internal_for_remaining_runs(scripted):
    chat = scripted([])
    out = route({"question": "Summe der Ausgaben pro Lieferant?", "config": WEB_ON, "steps": [],
                 "data_failed": True})
    assert out["route"] == "internal" and chat.calls == []
    step = out["steps"][-1]
    assert step.data == {"route": "internal", "method": "rule"}
    assert "Datenanalyse" in out["route_reason"] and "fehlgeschlagen" in out["route_reason"]


@pytest.mark.parametrize("garbled", [
    '{"route": "banana", "reason": "x"}',
    '{"route": ["data"], "reason": null}',
    '{"reason": "ohne route"}',
    '{"route": null}',
    '["data"]',
    "",
])
def test_garbled_llm_output_falls_back_to_internal(garbled, scripted):
    scripted([("ROUTER-AUFGABE", garbled)])
    r, reason, method = decide("Erzähl mir etwas", WEB_ON)
    assert (r, method) == ("internal", "llm")
    assert reason


def test_llm_failure_falls_back_to_internal(scripted):
    from kmu_rag import llm

    def boom(*args, **kwargs):
        raise RuntimeError("ollama down")

    llm.set_chat_factory(boom)
    r, reason, method = decide("Erzähl mir etwas", WEB_ON)
    assert (r, method) == ("internal", "llm") and reason


def test_route_uses_original_question_not_the_rewrite(scripted):
    from kmu_rag.agents.manager import route
    from kmu_rag.config import PipelineConfig

    scripted([])  # any LLM call would fail: the rule on the original question decides
    cfg = PipelineConfig(name="t-route", agents=True, web_search=True)
    state = {"question": "gesetzliche Krankenurlaubs Tage pro Jahr", "config": cfg, "steps": [],
             "original_question": "How many sick days do employees get per year?"}
    out = route(state)
    assert out["route"] == "internal"
    assert out["steps"][-1].data["method"] == "rule"
