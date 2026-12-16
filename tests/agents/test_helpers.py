from kmu_rag.agents.context import format_context
from kmu_rag.agents.steps import StepTimer, add_step
from kmu_rag.agents import prompts
from tests.agents.conftest import doc


def test_add_step_returns_new_list():
    state = {"steps": []}
    steps = add_step(state, "route", "Route intern", StepTimer(), route="internal")
    assert state["steps"] == []
    assert steps[0].name == "route" and steps[0].data == {"route": "internal"} and steps[0].ms >= 0


def test_format_context_numbers_docs():
    ctx = format_context([doc("file:a.pdf#0", "Alpha"), doc("mail:x#0", "Beta")])
    assert ctx.startswith("[1] file:a.pdf\nAlpha")
    assert "[2] mail:x\nBeta" in ctx
    assert format_context([]) == ""


def test_prompt_markers_are_unique():
    markers = ["ROUTER-AUFGABE", "RELEVANZ-PRÜFUNG", "ANTWORT-AUFGABE", "REFLEKTOR-PRÜFUNG",
               "UMFORMULIERUNG", "DATENANALYSE-AUFGABE", "HALLUZINATIONS-PRÜFUNG", "ANTWORT-PRÜFUNG"]
    texts = [prompts.ROUTER_SYSTEM, prompts.GRADER_SYSTEM, prompts.ANSWER_PROMPT,
             prompts.REFLECTOR_SYSTEM, prompts.REWRITE_SYSTEM, prompts.ANALYST_SYSTEM,
             prompts.LEGACY_HALLUCINATION_SYSTEM, prompts.LEGACY_ANSWERED_SYSTEM]
    for marker, text in zip(markers, texts):
        assert marker in text
        assert sum(marker in t for t in texts) == 1


def test_analyst_prompt_states_sandbox_limits():
    text = prompts.ANALYST_SYSTEM
    for fragment in (".query", "pd.eval", "open", "getattr", "__", "result", "SELECT", "groupby"):
        assert fragment in text
