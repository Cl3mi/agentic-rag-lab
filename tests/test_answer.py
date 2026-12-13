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


def test_llm_failure_becomes_graceful_answer():
    from kmu_rag import llm

    class Broken:
        def invoke(self, *a, **k):
            raise ConnectionError("ollama down")

    llm.set_chat_factory(lambda **kw: Broken())
    _fill()
    r = answer("When do I pick up my badge?", role="user", config="S0")
    assert r.answer.startswith("Der Assistent ist momentan nicht erreichbar")
    assert r.route == "none" and r.gave_up and r.sources == []
    assert "ConnectionError" in r.route_reason
    assert [s.name for s in r.steps] == ["error"] and r.steps[0].data == {"error": "ConnectionError"}


def test_unknown_preset_still_raises():
    with pytest.raises(Exception):
        answer("x", role="user", config="NOPE")


@pytest.fixture
def no_finetuned(monkeypatch, tmp_path):
    from kmu_rag.ingestion import embeddings
    from kmu_rag.settings import get_settings
    monkeypatch.setenv("EMBED_MODEL_FINETUNED", str(tmp_path / "nope"))
    get_settings.cache_clear()
    embeddings.set_embedder_factory(None)


def test_answer_propagates_finetuned_missing(no_finetuned):
    from kmu_rag.config import FinetunedModelMissing
    with pytest.raises(FinetunedModelMissing):
        answer("q", "user", "R4")


def test_answer_main_reports_finetuned_missing_without_traceback(no_finetuned, monkeypatch, capsys):
    from kmu_rag import answer as answer_mod
    monkeypatch.setattr("sys.argv", ["answer", "frage", "--preset", "R4"])
    with pytest.raises(SystemExit) as exc:
        answer_mod.main()
    assert exc.value.code == 2
    assert "make finetune" in capsys.readouterr().err


def test_retrieval_cli_reports_finetuned_missing_and_unknown_preset(no_finetuned, monkeypatch, capsys):
    from kmu_rag.retrieval import __main__ as cli
    for preset, needle in (("R4", "make finetune"), ("nope", "Unknown preset")):
        monkeypatch.setattr("sys.argv", ["retrieval", "frage", "--preset", preset])
        with pytest.raises(SystemExit) as exc:
            cli.main()
        assert exc.value.code == 2
        assert needle in capsys.readouterr().err
