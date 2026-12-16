import json

import pytest
from langchain_core.documents import Document

from kmu_rag import config as cfgmod
from kmu_rag.agents.data_analysis import AnalysisOutcome
from kmu_rag.config import FinetunedModelMissing, PipelineConfig
from kmu_rag.types import AnswerResult
from tests.agents.conftest import doc, scripted  # noqa: F401  (scripted = fixture reuse)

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


# ---- M5 Task 8: final answer() -------------------------------------------------------------

CFG = PipelineConfig(name="t-answer", retrieval="dense", rerank=False, embedding="base",
                     agents=True, reflector=True, web_search=False)
ACCEPT = '{"grounded": true, "relevant": true, "complete": true, "reason": "ok"}'
INTERNAL = ("ROUTER-AUFGABE", '{"route": "internal", "reason": "HR-Thema"}')


@pytest.fixture
def two_docs(monkeypatch):
    docs = [doc("file:hr.pdf#0", "Sick leave: 10 days."),
            doc("mail:HR/t1#0", "Reminder: sick note after 3 days.", source_type="mail")]
    docs[0].metadata["score"] = 0.9
    docs[0].metadata["entities"] = {"DATE": ["10 days"]}
    monkeypatch.setattr("kmu_rag.agents.retrieval_agent.retrieve", lambda q, r, c, store=None: docs)


def test_default_preset_is_s2():
    assert cfgmod.DEFAULT_PRESET == "S2"
    assert cfgmod.get_preset(cfgmod.DEFAULT_PRESET).reflector is True


def test_answer_result_shape(scripted, two_docs):
    scripted([INTERNAL, ("RELEVANZ-PRÜFUNG", '{"relevant": "yes"}'),
              ("ANTWORT-AUFGABE", "10 Tage [1], Attest ab Tag 3 [2]."), ("REFLEKTOR-PRÜFUNG", ACCEPT)])
    result = answer("Wie viele Krankentage?", role="user", config=CFG)
    assert isinstance(result, AnswerResult)
    assert result.config_name == "t-answer" and result.route == "internal"
    assert result.route_reason == "HR-Thema"
    assert [s.index for s in result.sources] == [1, 2]
    assert result.sources[0].source_id == "file:hr.pdf" and result.sources[0].score == 0.9
    assert result.sources[0].entities == {"DATE": ["10 days"]}
    assert result.sources[1].type == "mail"
    assert result.runs == 1 and result.gave_up is False and result.fallback_from is None
    assert [s.name for s in result.steps] == ["route", "retrieve", "grade", "generate", "reflect"]
    json.dumps(result.to_dict(), ensure_ascii=False)


def test_default_s2_without_finetuned_model_falls_back_and_marks_it(scripted, two_docs, monkeypatch,
                                                                    tmp_path):
    from kmu_rag.settings import get_settings
    monkeypatch.setenv("EMBED_MODEL_FINETUNED", str(tmp_path / "nope"))
    get_settings.cache_clear()
    scripted([INTERNAL, ("RELEVANZ-PRÜFUNG", '{"relevant": "yes"}'), ("ANTWORT-AUFGABE", "ok [1]"),
              ("REFLEKTOR-PRÜFUNG", ACCEPT)])
    result = answer("Wie viele Krankentage?")  # default preset
    assert result.config_name == "S2"
    assert result.fallback_from == "finetuned"
    assert result.to_dict()["fallback_from"] == "finetuned"
    assert not result.gave_up and result.sources


def test_answer_result_fallback_from_defaults_to_none():
    r = AnswerResult(id="x", question="q", role="user", config_name="c", answer="a", route="none",
                     route_reason="", sources=[], steps=[], runs=0, gave_up=False, latency_ms=0)
    assert r.fallback_from is None


def test_answer_accepts_preset_name(scripted, two_docs, monkeypatch):
    seen = []
    real = cfgmod.get_preset
    monkeypatch.setattr("kmu_rag.answer.get_preset", lambda name: seen.append(name) or real(name))
    scripted([("RELEVANZ-PRÜFUNG", '{"relevant": "yes"}'), ("ANTWORT-AUFGABE", "x"),
              ("HALLUZINATIONS-PRÜFUNG", '{"binary_score": "yes"}'),
              ("ANTWORT-PRÜFUNG", '{"answered": "yes"}')])
    result = answer("Wie viele Krankentage?", config="S0")
    assert seen == ["S0"] and result.config_name == "S0" and result.route == "internal"


def test_graph_error_becomes_german_error_result(monkeypatch):
    def boom(*a, **k):
        raise ConnectionError("ollama down at /home/clemi/secret")

    monkeypatch.setattr("kmu_rag.agents.retrieval_agent.retrieve", boom)
    from kmu_rag import llm
    llm.set_chat_factory(lambda **kw: type("C", (), {"invoke": lambda self, *a, **k: boom()})())
    r = answer("Frage?", "user", CFG)
    assert r.route == "none" and r.gave_up and r.sources == [] and r.runs == 0
    assert r.answer.startswith("Der Assistent ist momentan nicht erreichbar")
    assert [s.name for s in r.steps] == ["error"]
    assert "/home/clemi" not in json.dumps(r.to_dict(), ensure_ascii=False)


def test_finetuned_missing_inside_graph_propagates(scripted, monkeypatch):
    def missing(*a, **k):
        raise FinetunedModelMissing("weg")

    monkeypatch.setattr("kmu_rag.agents.retrieval_agent.retrieve", missing)
    scripted([INTERNAL])
    with pytest.raises(FinetunedModelMissing):
        answer("Frage?", "user", CFG)


def test_sources_only_from_graded_documents(scripted, two_docs):
    scripted([INTERNAL, ("Reminder: sick note", '{"relevant": "no"}'),
              ("RELEVANZ-PRÜFUNG", '{"relevant": "yes"}'), ("ANTWORT-AUFGABE", "10 Tage [1]."),
              ("REFLEKTOR-PRÜFUNG", ACCEPT)])
    r = answer("Wie viele Krankentage?", "user", CFG)
    assert [s.source_id for s in r.sources] == ["file:hr.pdf"]
    assert next(s for s in r.steps if s.name == "grade").data == {"kept": 1, "total": 2}


def test_user_role_never_sees_manager_only_document(scripted):
    store = __import__("kmu_rag.ingestion.store", fromlist=["get_store"]).get_store(CFG.index_key())
    md = {"source_type": "pdf", "url": None, "heading_path": "", "entities": {}, "page": None}
    store.add([
        Document(page_content="Urlaub: 25 Tage pro Jahr fuer alle.",
                 metadata={**md, "source_id": "file:pub.pdf", "title": "pub", "chunk_id": "file:pub.pdf#0",
                           "access_roles": ["manager", "user"]}),
        Document(page_content="Urlaub Geheimgehalt Vorstand: 999999 Euro.",
                 metadata={**md, "source_id": "file:Report_25.pdf", "title": "Report_25",
                           "chunk_id": "file:Report_25.pdf#0", "access_roles": ["manager"]})])
    chat = scripted([INTERNAL, ("RELEVANZ-PRÜFUNG", '{"relevant": "yes"}'),
                     ("ANTWORT-AUFGABE", "25 Tage [1]."), ("REFLEKTOR-PRÜFUNG", ACCEPT)])
    r = answer("Urlaub Tage", "user", CFG)
    blob = json.dumps(r.to_dict(), ensure_ascii=False)
    assert "Report_25" not in blob and "999999" not in blob and "Geheimgehalt" not in blob
    assert all("Geheimgehalt" not in c for c in chat.calls)
    assert [s.source_id for s in r.sources] == ["file:pub.pdf"]
    # the manager does see it (control)
    r2 = answer("Urlaub Tage", "manager", CFG)
    assert "file:Report_25.pdf" in json.dumps(r2.to_dict())


DATA_ROUTE = ("ROUTER-AUFGABE", '{"route": "data", "reason": "Zahlen"}')


def _patch_analysis(monkeypatch, outcome):
    monkeypatch.setattr("kmu_rag.agents.data_analysis.run_analysis", lambda q, role: outcome)


def test_data_route_source_hides_host_paths(scripted, monkeypatch):
    d = doc("csv:sales.csv#analysis", "Auswertung von sales.csv (pandas)\nCode:\n"
            "df = pd.read_csv('/home/clemi/mci/data/structured/sales.csv')\n\nErgebnis:\n42", "csv")
    d.metadata["title"] = "sales.csv"
    _patch_analysis(monkeypatch, AnalysisOutcome(True, d, "csv:sales.csv", "pandas", "x", "42", None, 1))
    scripted([DATA_ROUTE, ("ANTWORT-AUFGABE", "Umsatz 42 [1]."), ("REFLEKTOR-PRÜFUNG", ACCEPT)])
    r = answer("Umsatz?", "manager", CFG)
    assert [s.source_id for s in r.sources] == ["csv:sales.csv"] and r.sources[0].type == "csv"
    assert "/home/clemi" not in r.sources[0].snippet
    assert "/home/clemi" not in json.dumps([s.__dict__ for s in r.sources])


def test_failed_data_route_exposes_neither_source_nor_technical_error(scripted, monkeypatch, two_docs):
    err = "FileNotFoundError: /home/clemi/mci/data/structured/x.csv"
    _patch_analysis(monkeypatch, AnalysisOutcome(False, None, "csv:x.csv", "pandas", "c", "", "Fehler", 3,
                                                 technical_error=err))
    scripted([DATA_ROUTE, ("RELEVANZ-PRÜFUNG", '{"relevant": "yes"}'), ("ANTWORT-AUFGABE", "ok [1]"),
              ("REFLEKTOR-PRÜFUNG", ACCEPT)])
    r = answer("Umsatz?", "manager", CFG)
    assert all(not s.source_id.startswith("csv:") for s in r.sources)
    assert "/home/clemi" not in json.dumps(r.to_dict(), ensure_ascii=False)


def test_generate_step_keeps_context_and_cli_prints_valid_json(scripted, two_docs, monkeypatch, capsys):
    scripted([INTERNAL, ("RELEVANZ-PRÜFUNG", '{"relevant": "yes"}'), ("ANTWORT-AUFGABE", "10 Tage [1]."),
              ("REFLEKTOR-PRÜFUNG", ACCEPT)])
    monkeypatch.setattr("sys.argv", ["answer", "Wie viele Krankentage?", "--preset", "S2"])
    from kmu_rag import answer as answer_mod
    answer_mod.main()
    out = json.loads(capsys.readouterr().out)
    gen = next(s for s in out["steps"] if s["name"] == "generate")
    assert gen["data"]["context"].startswith("[1] ") and "Sick leave: 10 days." in gen["data"]["context"]
    assert out["config_name"] == "S2" and "fallback_from" in out


# --- M5 review: host paths are scrubbed from EVERY step string ---------------------------------

def test_clean_steps_scrubs_nested_detail_and_data():
    from kmu_rag.answer import _clean_steps
    from kmu_rag.types import Step
    step = Step(name="x", detail="Fehler in /home/clemi/secret/models/x",
                data={"a": "/home/clemi/secret/a.csv", "n": 3, "ok": True, "none": None,
                      "nested": {"p": ["/var/lib/x/y", {"q": "ok /opt/app/z"}], "t": ("/etc/passwd", 1)}})
    [out] = _clean_steps([step])
    blob = json.dumps(out.__dict__, default=str)
    assert "/home" not in blob and "/var/lib" not in blob and "/opt/app" not in blob and "/etc/" not in blob
    assert out.data["n"] == 3 and out.data["ok"] is True and out.data["none"] is None
    assert "<Pfad>" in out.detail and out.data["nested"]["p"][1]["q"] == "ok <Pfad>"


def test_retrieve_runtime_error_path_is_scrubbed(scripted, monkeypatch):
    def boom(q, r, c, store=None):
        raise RuntimeError("Reranker nicht ladbar: /home/clemi/secret/models/x")
    monkeypatch.setattr("kmu_rag.agents.retrieval_agent.retrieve", boom)
    scripted([INTERNAL])
    r = answer("Wie viele Krankentage?", "user", CFG)
    blob = json.dumps(r.to_dict(), ensure_ascii=False)
    assert "/home/clemi" not in blob
    step = next(s for s in r.steps if s.name == "retrieve")
    assert "Reranker nicht ladbar" in step.detail and "<Pfad>" in step.data["error"]


def test_data_agent_error_path_is_scrubbed(scripted, monkeypatch, two_docs):
    _patch_analysis(monkeypatch, AnalysisOutcome(False, None, "csv:x.csv", "pandas", "c", "",
                                                 "Datei /home/clemi/secret/x.csv fehlt", 2))
    scripted([DATA_ROUTE, ("RELEVANZ-PRÜFUNG", '{"relevant": "yes"}'), ("ANTWORT-AUFGABE", "ok [1]"),
              ("REFLEKTOR-PRÜFUNG", ACCEPT)])
    r = answer("Umsatz?", "manager", CFG)
    assert "/home/clemi" not in json.dumps(r.to_dict(), ensure_ascii=False)
    assert any(s.name == "data_analysis" for s in r.steps)
