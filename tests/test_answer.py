import pytest
from langchain_core.documents import Document

from kmu_rag.answer import answer
from kmu_rag.ingestion.store import get_store


def _fill():
    get_store("fixed-base").add([Document(page_content="Reception opens at 9:00 AM for badge pickup.", metadata={
        "source_id": "file:Electric_Inc_Onboarding.pdf", "source_type": "pdf", "title": "Electric_Inc_Onboarding",
        "url": None, "access_roles": ["manager", "user"], "chunk_id": "file:Electric_Inc_Onboarding.pdf#0",
        "heading_path": "", "entities": {}, "page": None})])


def test_answer_returns_result_with_sources(fake_chat):
    _fill()
    fake_chat([{"relevant": "yes"}, "Badge pickup is at 9:00 AM [1].",
               {"binary_score": "yes"}, {"answered": "yes"}])
    r = answer("When do I pick up my badge?", role="user", config="S0")
    assert r.answer == "Badge pickup is at 9:00 AM [1]."
    assert r.config_name == "S0" and r.route == "internal" and r.runs == 1 and not r.gave_up
    assert r.sources[0].index == 1
    assert r.sources[0].source_id == "file:Electric_Inc_Onboarding.pdf"
    assert r.sources[0].snippet.startswith("Reception opens")
    assert r.latency_ms >= 0 and len(r.id) == 32
    assert r.to_dict()["steps"][0]["name"] == "retrieve"


def test_invalid_role():
    with pytest.raises(ValueError):
        answer("x", role="employee", config="S0")
