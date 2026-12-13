from langchain_core.documents import Document

from kmu_rag.agents.graph import build_graph
from kmu_rag.config import get_preset
from kmu_rag.ingestion.store import get_store


def _fill():
    get_store("fixed-base").add([
        Document(page_content="Full-time employees accrue 20 days of paid annual leave.", metadata={
            "source_id": "file:HRPolicies_ElectricInc.pdf", "source_type": "pdf", "title": "HRPolicies",
            "url": None, "access_roles": ["manager", "user"], "chunk_id": "file:HRPolicies_ElectricInc.pdf#0",
            "heading_path": "", "entities": {}, "page": None}),
    ])


def _run(question="How many vacation days?"):
    graph = build_graph(get_preset("S0"))
    return graph.invoke({"question": question, "original_question": question, "role": "user",
                         "config": get_preset("S0"), "run": 0, "steps": [], "gave_up": False})


def test_happy_path_one_run(fake_chat):
    _fill()
    chat = fake_chat([
        {"relevant": "yes"},                       # grade doc
        "Employees get 20 days of paid leave [1].",  # generate
        {"binary_score": "yes", "explanation": "ok"},  # hallucination check
        {"answered": "yes", "explanation": "ok"},      # answer check
    ])
    state = _run()
    assert state["generation"].startswith("Employees get 20 days")
    assert state["run"] == 1 and state["gave_up"] is False
    assert [s.name for s in state["steps"]] == ["retrieve", "grade", "generate", "check"]
    assert "[1] HRPolicies" in chat.calls[1][0].content


def test_not_grounded_retries_then_gives_up(fake_chat):
    _fill()
    responses = [{"relevant": "no"}]  # no doc relevant -> HEAD falls back to all docs
    for _ in range(3):
        responses += ["Made up answer", {"binary_score": "no", "explanation": "unsupported"}]
    # third run: not grounded but no retries left -> answer check decides
    responses += [{"answered": "no", "explanation": "vague"}]
    fake_chat(responses)
    state = _run()
    assert state["run"] == 3
    assert state["gave_up"] is True
    assert len(state["documents"]) == 1


def test_agents_true_not_available_yet():
    import pytest

    with pytest.raises(NotImplementedError):
        build_graph(get_preset("S2"))
