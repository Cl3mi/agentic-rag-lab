import pytest

from kmu_rag.config import DEFAULT_PRESET, FinetunedModelMissing
from kmu_rag.settings import get_settings
from kmu_rag.types import AnswerResult, Source
from kmu_rag.ui import state


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    (tmp_path / "documents").mkdir()
    (tmp_path / "uploads").mkdir()
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()


def test_resolve_file_finds_documents_and_uploads(data_dir):
    (data_dir / "documents" / "a.pdf").write_bytes(b"%PDF")
    (data_dir / "uploads" / "b.txt").write_text("x")
    assert state.resolve_file("file:a.pdf") == data_dir / "documents" / "a.pdf"
    assert state.resolve_file("file:b.txt") == data_dir / "uploads" / "b.txt"
    assert state.resolve_file("file:missing.pdf") is None
    assert state.resolve_file("mail:INBOX/1") is None
    assert state.resolve_file("file:../secret") is None


@pytest.mark.parametrize("sid", [
    "file:../secret", "file:..", "file:.", "file:", "file:a/b.pdf", "file:sub\\a.pdf",
    "file:/etc/passwd", "file:a\x00.pdf", "file:documents/../../x", "FILE:a.pdf", "a.pdf",
])
def test_resolve_file_rejects_bad_ids(data_dir, sid):
    (data_dir / "documents" / "a.pdf").write_bytes(b"%PDF")
    assert state.resolve_file(sid) is None


def test_resolve_file_rejects_symlink_escape_and_directories(data_dir, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside") / "secret.txt"
    outside.write_text("secret")
    (data_dir / "documents" / "link.txt").symlink_to(outside)
    (data_dir / "uploads" / "dir.txt").mkdir()
    assert state.resolve_file("file:link.txt") is None
    assert state.resolve_file("file:dir.txt") is None


def test_resolve_file_allows_symlink_inside_root(data_dir):
    real = data_dir / "documents" / "real.txt"
    real.write_text("x")
    (data_dir / "documents" / "alias.txt").symlink_to(real)
    assert state.resolve_file("file:alias.txt") == real.resolve()


def test_role_label_and_badge():
    assert state.ROLE_LABELS == {"user": "Mitarbeiter:in (User)", "manager": "Manager:in"}
    assert state.role_badge(["manager"]) == "🔒 nur Manager"
    assert state.role_badge(["manager", "user"]) == "👥 alle Rollen"


@pytest.mark.parametrize("url,ok", [
    ("https://example.org/a?b=1", True), ("http://example.org", True),
    ("javascript:alert(1)", False), ("data:text/html,x", False), ("file:///etc/passwd", False),
    ("//evil.org", False), ("", False), (None, False), ("https://", False),
    ("https://a b.org", False), ("https://a.org/)[x](javascript:1)", False),
])
def test_safe_web_url(url, ok):
    out = state.safe_web_url(url)
    assert (out is not None) is ok
    if out:
        assert "(" not in out and ")" not in out and " " not in out  # cannot break markdown link syntax


def test_md_escape_neutralises_markdown():
    out = state.md_escape("[x](http://e.org) ![i](http://e.org/p.png) <b>`*_#")
    for ch in "[]()<>`*_!#":
        assert ch not in out.replace("\\" + ch, "")


def test_friendly_error_hides_paths_and_tracebacks():
    msg = state.friendly_error(FinetunedModelMissing("model missing: /home/x/models/e5-electric-ft"))
    assert "make finetune" in msg and "/home" not in msg
    generic = state.friendly_error(RuntimeError("boom /etc/passwd Traceback (most recent call last)"))
    assert "/etc" not in generic and "Traceback" not in generic and "boom" not in generic
    assert generic and state.friendly_error(ValueError("x")) == generic


def _result(gave_up, n=2):
    sources = [Source(i, f"file:{i}.pdf", "pdf", "t", None, "s", ["user"]) for i in range(1, n + 1)]
    return AnswerResult("id", "q", "user", "S2", "a", "internal", "", sources, [], 1, gave_up, 1)


def test_visible_sources_hidden_on_gave_up():
    assert state.visible_sources(_result(True)) == []
    assert len(state.visible_sources(_result(False))) == 2


def test_current_preset_falls_back_on_unknown(monkeypatch):
    fake = {"expert_mode": True, "preset": "NOPE"}
    monkeypatch.setattr(state.st, "session_state", fake)
    assert state.current_preset().name == DEFAULT_PRESET
    fake["preset"] = "R0"
    assert state.current_preset().name == "R0"
    fake["expert_mode"] = False
    assert state.current_preset().name == DEFAULT_PRESET


def test_render_answer_apptest():
    """Rendering: gave_up shows alert and no source cards; no raw HTML; bad URL not linked; no hidden data."""
    from streamlit.testing.v1 import AppTest

    def app():
        from kmu_rag.types import AnswerResult, Source, Step
        from kmu_rag.ui import components
        src = [Source(1, "web:1", "web", "<script>x</script>", "javascript:alert(1)", "[a](http://e.org)",
                      ["user"]),
               Source(2, "web:2", "web", "ok", "https://example.org/p", "snip", ["user"])]
        steps = [Step("generate", "d", {"context": "SECRETCTX"}, 5),
                 Step("data_analysis", "d", {"code": "result = 1", "technical_error": "TECHERR"}, 5)]
        for rid, gave_up in (("a1", True), ("a2", False)):
            components.render_answer(AnswerResult(rid, "q", "user", "S2", "ans", "web", "", src, steps, 1,
                                                  gave_up, 10))

    at = AppTest.from_function(app).run()
    assert not at.exception
    assert len(at.warning) == 1  # only the gave_up answer
    texts = [m.value for m in at.markdown] + [c.value for c in at.code] + [t.value for t in at.text]
    dump = "\n".join(texts)
    assert "SECRETCTX" not in dump and "TECHERR" not in dump
    assert "javascript:alert" not in dump
    assert "](https://example.org/p)" in dump
    assert dump.count("**[1]") == 1 and dump.count("**[2]") == 1  # cards only for the non-gave-up answer
    assert [c.value for c in at.code] == ["result = 1", "result = 1"]
    assert "<script>" not in dump.replace("\\<script\\>", "")
    assert "<script>x</script>" not in dump


def test_available_presets_hides_finetuned_retrieval_presets_without_model(monkeypatch, tmp_path):
    monkeypatch.setenv("EMBED_MODEL_FINETUNED", str(tmp_path / "missing"))
    get_settings.cache_clear()
    names = state.available_presets()
    assert "R4" not in names and "R3" in names and "S2" in names and "S0" in names
    assert DEFAULT_PRESET in names
    get_settings.cache_clear()


def test_available_presets_keeps_all_when_model_exists(monkeypatch, tmp_path):
    (tmp_path / "ft").mkdir()
    monkeypatch.setenv("EMBED_MODEL_FINETUNED", str(tmp_path / "ft"))
    get_settings.cache_clear()
    assert "R4" in state.available_presets()
    get_settings.cache_clear()
