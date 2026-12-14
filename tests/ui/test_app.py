import json
from pathlib import Path

import pytest
from langchain_core.documents import Document
from streamlit.testing.v1 import AppTest

from kmu_rag.config import FinetunedModelMissing
from kmu_rag.ingestion.sync import SyncReport
from kmu_rag.settings import get_settings
from kmu_rag.types import AnswerResult, Source, Step
from kmu_rag.ui import demo, state

APP = str(Path(__file__).resolve().parents[2] / "app" / "kmu_rag" / "ui" / "streamlit_app.py")
RID = "f" * 32


def fake_result(question, role, config, answer="Testantwort [1]") -> AnswerResult:
    return AnswerResult(
        id=RID, question=question, role=role, config_name=config.name,
        answer=answer, route="internal", route_reason="Regel: Test", runs=1, gave_up=False,
        latency_ms=42,
        sources=[Source(index=1, source_id="mail:HR/1", type="mail", title="Krankmeldung",
                        url="http://localhost:8081/?_task=mail", snippet="Attest ab Tag 3",
                        access_roles=["manager", "user"], entities={"DATE": ["3 Tage"]})],
        steps=[Step(name="route", detail="Manager-Agent (Regel): Interne Wissensbasis", ms=1),
               Step(name="reflect", detail="Reflektor-Agent (Durchlauf 1): Antwort akzeptiert", ms=5,
                    data={"grounded": True, "relevant": True, "complete": True, "ok": True})])


class FakeSync:
    def __init__(self):
        self.runs = 0

    def run_now(self):
        self.runs += 1
        return [SyncReport(index_key="fixed-base", added=["file:neu.txt"], chunks=3, ms=5)]


class FakeStore:
    def __init__(self, docs):
        self._docs = docs

    def all_docs(self):
        return self._docs


def doc(sid, title, roles, stype="pdf"):
    return Document(page_content="x", metadata={"source_id": sid, "source_type": stype, "title": title,
                                                "access_roles": roles})


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("VAR_DIR", str(tmp_path / "var"))
    monkeypatch.setenv("PHOENIX_COLLECTOR_ENDPOINT", "")
    get_settings.cache_clear()
    monkeypatch.setattr("kmu_rag.ui.state.ensure_background_sync", lambda: None)
    state.init_tracing.clear()
    calls = []

    def fake_answer(question, role="user", config=None):
        calls.append((question, role, config.name))
        return fake_result(question, role, config)

    monkeypatch.setattr("kmu_rag.ui.views.chat.answer", fake_answer)
    yield calls
    get_settings.cache_clear()


def app() -> AppTest:
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    assert not at.exception
    return at


def texts(at) -> str:
    parts = [m.value for m in at.markdown] + [c.value for c in at.caption] + [t.value for t in at.text]
    parts += [e.value for e in at.error] + [s.value for s in at.success]
    return "\n".join(parts)


def test_chat_renders_answer_and_records_feedback(isolated, tmp_path):
    at = app()
    at.chat_input[0].set_value("Wie viele Krankentage?").run()
    assert not at.exception
    assert isolated == [("Wie viele Krankentage?", "user", "S2")]
    assert any("Testantwort [1]" in m.value for m in at.markdown)
    at.button(key="fb_up_" + RID).click().run()
    assert (tmp_path / "var" / "feedback.jsonl").exists()


def test_role_switch_is_passed_to_answer(isolated):
    at = app()
    at.radio(key="role").set_value("manager").run()
    at.chat_input[0].set_value("Umsatz?").run()
    assert isolated[-1][1] == "manager"


def test_preset_select_only_in_expert_mode(isolated):
    at = app()
    assert "preset" not in [s.key for s in at.selectbox]
    at.toggle(key="expert_mode").set_value(True).run()
    at.selectbox(key="preset").set_value("R1").run()
    at.chat_input[0].set_value("Frage").run()
    assert isolated[-1][2] == "R1"


@pytest.mark.parametrize("exc", [FinetunedModelMissing("models/e5-electric-ft fehlt: /home/x/secret"),
                                 RuntimeError("Traceback /home/clemi/x boom")])
def test_answer_errors_become_friendly_message(isolated, monkeypatch, exc):
    def boom(*a, **k):
        raise exc

    monkeypatch.setattr("kmu_rag.ui.views.chat.answer", boom)
    at = app()
    at.chat_input[0].set_value("Frage").run()
    assert not at.exception
    assert len(at.error) == 1
    shown = at.error[0].value
    assert "/home" not in shown and "Traceback" not in shown and "secret" not in shown
    # survives the next rerun
    at.run()
    assert len(at.error) == 1


def test_role_switch_clears_chat(isolated):
    at = app()
    at.radio(key="role").set_value("manager").run()
    at.chat_input[0].set_value("Umsatz?").run()
    assert "Testantwort [1]" in texts(at)
    at.radio(key="role").set_value("user").run()
    assert not at.exception
    assert "Testantwort [1]" not in texts(at)
    assert "Umsatz?" not in texts(at)
    assert at.session_state["messages"] == []


def test_stale_messages_of_other_role_are_never_rendered(isolated):
    at = app()
    at.radio(key="role").set_value("manager").run()
    at.chat_input[0].set_value("Umsatz?").run()
    # simulate a switch that bypassed the callback: history stays, role changes
    at.session_state["role"] = "user"
    at.run()
    assert "Testantwort [1]" not in texts(at)


def test_tracing_initialised_once_and_never_raises(isolated, monkeypatch):
    n = []
    monkeypatch.setattr("kmu_rag.ui.state.setup_tracing", lambda: n.append(1) or True)
    at = app()
    at.run()
    at.chat_input[0].set_value("x").run()
    assert len(n) == 1
    state.init_tracing.clear()

    def boom():
        raise RuntimeError("phoenix down")

    monkeypatch.setattr("kmu_rag.ui.state.setup_tracing", boom)
    assert not app().exception


def test_strip_markdown_images():
    s = state.strip_markdown_images
    assert s("a ![x](http://evil/p.png) b") == "a  b"
    assert s("![](http://e/a(1).png)text") == "text"
    assert s("![alt][ref] t") == " t"
    assert s('x <img src="http://evil/a.png"> y') == "x  y"
    assert s("[Link](http://ok) bleibt") == "[Link](http://ok) bleibt"


def test_answer_images_are_not_rendered(isolated, monkeypatch):
    def img_answer(question, role="user", config=None):
        return fake_result(question, role, config, answer="Hallo ![t](http://evil.example/x.png) Welt")

    monkeypatch.setattr("kmu_rag.ui.views.chat.answer", img_answer)
    at = app()
    at.chat_input[0].set_value("Frage").run()
    assert not any("evil.example" in m.value for m in at.markdown)
    assert any("Hallo" in m.value for m in at.markdown)


# ---- Feedback page RBAC -------------------------------------------------------------------

def seed_feedback(tmp_path):
    rows = [
        {"ts": "2026-01-01T10:00:00+00:00", "answer_id": "a1", "question": "Frage User", "role": "user",
         "preset": "S2", "route": "internal", "rating": "up", "comment": "gut", "answer": "OEFFENTLICH"},
        {"ts": "2026-01-01T11:00:00+00:00", "answer_id": "a2", "question": "Frage Manager", "role": "manager",
         "preset": "S2", "route": "data", "rating": "down", "comment": "schlecht", "answer": "GEHEIM-UMSATZ"},
        {"ts": "2026-01-01T12:00:00+00:00", "answer_id": "a3", "question": "Frage ohne Rolle",
         "preset": "S2", "route": "data", "rating": "down", "comment": "?", "answer": "GEHEIM-OHNE-ROLLE"},
    ]
    path = tmp_path / "var" / "feedback.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


def test_feedback_page_manager_sees_full_rows(isolated, tmp_path):
    seed_feedback(tmp_path)
    at = AppTest.from_function(_feedback_script, default_timeout=30)
    at.session_state["role"] = "manager"
    at.run()
    assert not at.exception
    assert len(at.dataframe) == 1
    df = at.dataframe[0].value
    assert "GEHEIM-UMSATZ" in set(df["answer"])
    assert [m.value for m in at.metric] == ["2", "1", "1", "50%"]  # the role-less row is dropped by load()


def test_feedback_page_user_gets_aggregates_of_own_role_only(isolated, tmp_path):
    seed_feedback(tmp_path)
    at = AppTest.from_function(_feedback_script, default_timeout=30)
    at.session_state["role"] = "user"
    at.run()
    assert not at.exception
    assert len(at.dataframe) == 0
    assert [m.value for m in at.metric] == ["1", "1", "0", "100%"]
    everything = texts(at) + repr([m.value for m in at.metric])
    assert "GEHEIM" not in everything and "OEFFENTLICH" not in everything


def test_feedback_visible_rows_fail_closed():
    from kmu_rag.ui.views.feedback_view import visible_rows
    rows = [{"role": "user"}, {"role": "manager"}, {}]
    assert visible_rows(rows, "user") == [{"role": "user"}]
    assert visible_rows(rows, "bogus") == []
    assert visible_rows(rows, "manager") == rows


def _feedback_script():
    from kmu_rag.ui.views import feedback_view
    feedback_view.render()


# ---- Wissensbasis page ---------------------------------------------------------------------

def _knowledge_script():
    from kmu_rag.ui.views import knowledge
    knowledge.render()


@pytest.fixture
def kb(monkeypatch, tmp_path):
    sync = FakeSync()
    docs = [doc("file:Report_25.pdf", "Report 25", ["manager"]),
            doc("file:Handbuch.pdf", "Handbuch", ["manager", "user"]),
            doc("csv:spend.csv", "Spend", ["manager", "user"], "csv")]
    monkeypatch.setattr("kmu_rag.ui.views.knowledge.get_store", lambda key: FakeStore(docs))
    monkeypatch.setattr("kmu_rag.ui.views.knowledge.get_sync_service", lambda: sync)
    # live rule narrower than the (stale) index metadata
    (tmp_path / "sources.yaml").write_text(
        "default: [manager, user]\nrules:\n  - match: 'csv:spend*'\n    roles: [manager]\n", encoding="utf-8")
    return sync


def kb_app(role) -> AppTest:
    at = AppTest.from_function(_knowledge_script, default_timeout=30)
    at.session_state["role"] = role
    at.run()
    assert not at.exception
    return at


def table_sources(at):
    return set(at.dataframe[0].value["Quelle"])


def test_sources_table_hides_manager_only_for_user(kb):
    assert table_sources(kb_app("user")) == {"file:Handbuch.pdf"}
    assert table_sources(kb_app("manager")) == {"file:Report_25.pdf", "file:Handbuch.pdf", "csv:spend.csv"}


def test_user_upload_is_visible_to_both_roles_and_syncs(kb, tmp_path):
    at = kb_app("user")
    assert "upload_roles" not in [m.key for m in at.multiselect]
    at.file_uploader(key="upload").upload("notiz.txt", b"Hallo Welt, das ist ein Test.", "text/plain").run()
    at.button(key="upload_submit").click().run()
    assert not at.exception and not at.error
    assert kb.runs == 1
    overrides = json.loads((tmp_path / "var" / "uploads.json").read_text())
    assert overrides == {"file:notiz.txt": ["manager", "user"]}
    assert "Synchronisation abgeschlossen" in " ".join(m.value for m in at.markdown)  # generic report shown
    # user never sees the diff id lists of the sync (could name manager-only sources)
    assert "file:neu.txt" not in texts(at)
    # ... nor the counts over the whole index
    assert "Synchronisation abgeschlossen" in texts(at)


def test_manager_can_restrict_upload(kb, tmp_path):
    at = kb_app("manager")
    at.file_uploader(key="upload").upload("intern.txt", b"Nur fuer Manager.", "text/plain").run()
    at.multiselect(key="upload_roles").set_value(["manager"]).run()
    at.button(key="upload_submit").click().run()
    assert json.loads((tmp_path / "var" / "uploads.json").read_text()) == {"file:intern.txt": ["manager"]}
    # a user must not see (or delete) it
    assert "delete_submit" not in [b.key for b in kb_app("user").button]


def test_upload_value_error_shown_as_error(kb, tmp_path):
    (tmp_path / "data" / "documents" / "dup.txt").write_text("vorhanden")
    at = kb_app("manager")
    at.file_uploader(key="upload").upload("dup.txt", b"neu", "text/plain").run()
    at.button(key="upload_submit").click().run()
    assert not at.exception
    assert len(at.error) == 1 and "existiert bereits" in at.error[0].value
    assert kb.runs == 0


def test_delete_only_for_manager_and_only_uploads(kb, tmp_path):
    from kmu_rag.ingestion.uploads import save_upload
    save_upload("weg.txt", b"Loeschen bitte.", ["manager", "user"])
    assert "delete_submit" not in [b.key for b in kb_app("user").button]
    at = kb_app("manager")
    assert at.selectbox(key="delete_upload").options == ["weg.txt"]  # connector sources are not listed
    at.button(key="delete_submit").click().run()
    assert not at.exception
    assert not (tmp_path / "data" / "uploads" / "weg.txt").exists()
    assert kb.runs == 1


def test_sync_failure_shows_generic_error(kb, monkeypatch):
    class Boom:
        def run_now(self):
            raise RuntimeError("/home/clemi/secret path")

    monkeypatch.setattr("kmu_rag.ui.views.knowledge.get_sync_service", lambda: Boom())
    at = kb_app("user")
    at.button(key="sync_now").click().run()
    assert not at.exception
    assert len(at.error) == 1 and "/home" not in at.error[0].value


def test_mail_and_chat_sources_link_with_original_oeffnen_label(isolated):
    at = app()
    at.chat_input[0].set_value("Krankmeldung?").run()
    assert not at.exception
    links = [m.value for m in at.markdown if "localhost:8081" in m.value]
    assert links == ["[Original öffnen ↗](http://localhost:8081/?_task=mail)"]


def _report_text(at):
    return " ".join(m.value for m in at.markdown)


def test_sync_report_counts_hidden_from_user_shown_to_manager(kb):
    at = kb_app("user")
    at.button(key="sync_now").click().run()
    t = _report_text(at)
    assert "Synchronisation abgeschlossen" in t
    assert "neu" not in t.replace("Synchronisation", "") and "Abschnitte" not in t.split("Indexierte")[0]
    at = kb_app("manager")
    at.button(key="sync_now").click().run()
    assert "**1** neu" in _report_text(at) and "3 Abschnitte" in _report_text(at)


def _knowledge_with_role_sync_script():
    from kmu_rag.ui import state
    from kmu_rag.ui.views import knowledge
    state.sync_chat_role()
    knowledge.render()


def test_role_switch_clears_sync_report(kb):
    at = AppTest.from_function(_knowledge_with_role_sync_script, default_timeout=30)
    at.session_state["role"] = "manager"
    at.run()
    at.button(key="sync_now").click().run()
    assert "**1** neu" in _report_text(at)
    at.session_state["role"] = "user"
    at.run()
    assert "sync_reports" not in at.session_state and "sync_at" not in at.session_state
    assert "**1** neu" not in _report_text(at)


def test_user_cannot_overwrite_manager_upload_via_ui(kb, tmp_path):
    from kmu_rag.ingestion.uploads import save_upload
    save_upload("intern.txt", b"geheim", ["manager"], role="manager")
    at = kb_app("user")
    at.file_uploader(key="upload").upload("intern.txt", b"x", "text/plain").run()
    at.button(key="upload_submit").click().run()
    assert not at.exception and len(at.error) == 1 and "existiert bereits" in at.error[0].value
    assert (tmp_path / "data" / "uploads" / "intern.txt").read_bytes() == b"geheim"
    assert kb.runs == 0


def test_manager_sees_replaced_notice(kb, tmp_path):
    from kmu_rag.ingestion.uploads import save_upload
    save_upload("a.txt", b"eins", ["user"], role="manager")
    at = kb_app("manager")
    at.file_uploader(key="upload").upload("a.txt", b"zwei", "text/plain").run()
    at.button(key="upload_submit").click().run()
    assert not at.exception and not at.error
    assert "ersetzt" in " ".join(w.value for w in [*at.warning, *at.info, *at.success])


def test_sources_table_tolerates_missing_metadata(monkeypatch, kb):
    from kmu_rag.ui.views import knowledge
    bad = Document(page_content="x", metadata={"access_roles": ["manager", "user"]})
    monkeypatch.setattr(knowledge, "get_store", lambda key: FakeStore([bad]))
    assert len(knowledge._sources_table("fixed-base", "manager")) == 0


def _feedback_button_script():
    import streamlit as st
    from kmu_rag.ui.components import render_feedback
    from kmu_rag.config import get_preset
    from tests.ui.test_app import fake_result
    render_feedback(fake_result("Frage?", "user", get_preset("S2")))


def test_feedback_write_failure_shows_german_error(isolated, monkeypatch):
    def boom(*a, **k):
        raise OSError("disk full /secret")
    monkeypatch.setattr("kmu_rag.feedback.record", boom)
    at = AppTest.from_function(_feedback_button_script, default_timeout=30)
    at.run()
    assert not at.exception, at.exception
    at.button[0].click().run()
    assert not at.exception
    assert len(at.error) == 1 and "/secret" not in at.error[0].value and "Feedback" in at.error[0].value


def test_answer_shows_badges_flow_and_tech_panel(isolated):
    at = app()
    at.chat_input[0].set_value("Krankmeldung?").run()
    assert not at.exception
    markdown = " ".join(m.value for m in at.markdown)
    assert ":orange-badge[E-Mail · 1]" in markdown
    dots = [g.proto.spec for g in at.get("graphviz_chart")]
    assert any('"manager"' in d and "penwidth=2]" in d for d in dots)
    # tech facts are now one st.html definition grid (intentional): labels keep their "Modell:"/"Preset:" text
    html = " ".join(str(g.proto.body) for g in at.get("html"))
    assert "Preset:" in html and "Modell:" in html and ">S2<" in html and "kr-facts" in html


def test_demo_button_asks_question_once_with_its_role(isolated):
    web = next(d for d in demo.DEMO_QUESTIONS if d.key == "web")
    at = app()
    at.button(key="demo_web").click().run()
    assert not at.exception
    assert isolated == [(web.question, "user", "S2")]
    assert "queued_question" not in at.session_state
    at.run()  # a plain rerun must not ask the question again
    assert len(isolated) == 1
    assert web.question in texts(at)


def test_demo_button_switches_role_and_resets_chat(isolated):
    data = next(d for d in demo.DEMO_QUESTIONS if d.key == "manager-data")
    at = app()
    at.chat_input[0].set_value("Erste Frage").run()
    assert "Erste Frage" in texts(at)
    at.button(key="demo_manager-data").click().run()
    assert not at.exception
    assert at.radio(key="role").value == "manager"
    assert isolated[-1] == (data.question, "manager", "S2")
    assert "Erste Frage" not in texts(at)  # the previous chat was dropped by sync_chat_role()
    assert [m["content"] for m in at.session_state["messages"] if m["role"] == "user"] == [data.question]


def _architecture_script():
    from kmu_rag.ui.views import architecture
    architecture.render()


def test_architecture_page_renders():
    at = AppTest.from_function(_architecture_script, default_timeout=30).run()
    assert not at.exception
    specs = [g.proto.spec for g in at.get("graphviz_chart")]
    assert len(specs) == 1 and "Manager-Agent" in specs[0]
    assert any("Reflektor-Agent" in m.value for m in at.markdown)
