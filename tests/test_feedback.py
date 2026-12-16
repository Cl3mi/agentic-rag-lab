import pytest

from kmu_rag import feedback
from kmu_rag.settings import get_settings
from kmu_rag.types import AnswerResult, Source


@pytest.fixture(autouse=True)
def tmp_var(tmp_path, monkeypatch):
    monkeypatch.setenv("VAR_DIR", str(tmp_path / "var"))
    get_settings.cache_clear()
    yield tmp_path / "var"
    get_settings.cache_clear()


def make_result(route="internal", answer_id="a" * 32, role="user") -> AnswerResult:
    return AnswerResult(
        id=answer_id, question="Wie viele Krankentage?", role=role, config_name="S2",
        answer="10 Tage [1]", route=route, route_reason="Regel", runs=1, gave_up=False,
        latency_ms=1234, steps=[],
        sources=[Source(index=1, source_id="file:hr.pdf", type="pdf", title="hr.pdf", url=None,
                        snippet="...", access_roles=["manager", "user"])])


def test_record_and_load(tmp_var):
    feedback.record(make_result(), "up", "  sehr hilfreich ")
    rows = feedback.load()
    assert len(rows) == 1
    row = rows[0]
    assert row["rating"] == "up" and row["comment"] == "sehr hilfreich"
    assert row["answer_id"] == "a" * 32 and row["preset"] == "S2" and row["route"] == "internal"
    assert row["sources"] == ["file:hr.pdf"] and row["latency_ms"] == 1234
    assert (tmp_var / "feedback.jsonl").exists()


def test_invalid_rating():
    with pytest.raises(ValueError):
        feedback.record(make_result(), "meh")


def test_load_skips_corrupt_lines(tmp_var):
    tmp_var.mkdir(parents=True, exist_ok=True)
    (tmp_var / "feedback.jsonl").write_text('{"rating": "up", "role": "user", "route": "web"}\nnot json\n\n',
                                                 encoding="utf-8")
    assert feedback.load() == [{"rating": "up", "role": "user", "route": "web"}]


def test_load_missing_file():
    assert feedback.load() == []


def test_stats():
    feedback.record(make_result("internal"), "up")
    feedback.record(make_result("internal"), "down")
    feedback.record(make_result("data"), "up")
    s = feedback.stats(feedback.load())
    assert (s["total"], s["up"], s["down"]) == (3, 2, 1)
    assert s["up_share"] == pytest.approx(2 / 3)
    assert s["by_route"] == {"internal": {"up": 1, "down": 1}, "data": {"up": 1, "down": 0}}
    assert feedback.stats([])["up_share"] is None


# --- hardening beyond the plan ---------------------------------------------

def test_row_has_exact_keys_and_no_context_or_snippets(tmp_var):
    from kmu_rag.types import Step
    result = make_result()
    result.steps = [Step(name="generate", detail="s", data={"context": "GEHEIM-MANAGER-TEXT"})]
    result.sources[0].snippet = "GEHEIM-SNIPPET"
    feedback.record(result, "down", "schlecht")
    raw = (tmp_var / "feedback.jsonl").read_text(encoding="utf-8")
    assert "GEHEIM" not in raw
    assert set(feedback.load()[0]) == {
        "ts", "answer_id", "question", "role", "preset", "route", "runs", "gave_up",
        "latency_ms", "rating", "comment", "answer", "sources"}
    assert feedback.load()[0]["role"] == "user"


def test_role_is_recorded_for_manager(tmp_var):
    feedback.record(make_result(role="manager"), "up")
    assert feedback.load()[0]["role"] == "manager"


def test_comment_capped_and_control_chars_stripped():
    feedback.record(make_result(), "up", "a\x00b\x1b[31m\r\nc\td" + "x" * 5000)
    comment = feedback.load()[0]["comment"]
    assert len(comment) <= feedback.MAX_COMMENT_LENGTH
    assert not any(ord(c) < 32 or ord(c) == 127 for c in comment)
    assert comment.startswith("ab[31m c d")


def test_non_string_comment_rejected():
    with pytest.raises(ValueError):
        feedback.record(make_result(), "up", None)  # type: ignore[arg-type]


def test_load_skips_partial_and_non_object_lines_with_warning(tmp_var, caplog):
    tmp_var.mkdir(parents=True, exist_ok=True)
    (tmp_var / "feedback.jsonl").write_bytes(
        b'{"rating": "up", "role": "user"}\n[1, 2]\n{"rating": "do\n\xff\xfe broken\n{"rating": "down", "role": "user"}\n')
    with caplog.at_level("WARNING"):
        rows = feedback.load()
    assert rows == [{"rating": "up", "role": "user"}, {"rating": "down", "role": "user"}]
    assert "feedback" in caplog.text.lower()


def test_concurrent_appends_are_complete_lines(tmp_var):
    import threading
    n_threads, per_thread = 8, 25

    def work(i):
        for j in range(per_thread):
            feedback.record(make_result(answer_id=f"{i}-{j}"), "up", "k" * 3000)

    threads = [threading.Thread(target=work, args=(i,)) for i in range(n_threads)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    rows = feedback.load()
    assert len(rows) == n_threads * per_thread
    assert len({r["answer_id"] for r in rows}) == n_threads * per_thread
    assert (tmp_var / "feedback.jsonl").read_text(encoding="utf-8").count("\n") == len(rows)


def test_var_dir_honoured(tmp_path, monkeypatch):
    other = tmp_path / "elsewhere"
    monkeypatch.setenv("VAR_DIR", str(other))
    get_settings.cache_clear()
    feedback.record(make_result(), "up")
    assert (other / "feedback.jsonl").exists()


def test_record_after_missing_trailing_newline(tmp_var):
    path = tmp_var / "feedback.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b'{"rating": "up", "role": "user"}')  # crash left no newline
    feedback.record(make_result(), "down")
    rows = feedback.load()
    assert [r["rating"] for r in rows] == ["up", "down"]


def test_feedback_file_created_with_private_mode(tmp_var):
    import stat
    feedback.record(make_result(), "up")
    assert stat.S_IMODE((tmp_var / "feedback.jsonl").stat().st_mode) == 0o600


def test_load_drops_malformed_rows(tmp_var):
    path = tmp_var / "feedback.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ['{"rating": "up", "role": "user", "route": "internal"}',
             '{"rating": "meh", "role": "user"}',
             '{"rating": "up", "role": 5}',
             '{"rating": "down"}',
             '{"rating": ["up"], "role": "user"}']
    path.write_text("\n".join(lines) + "\n")
    assert len(feedback.load()) == 1


def test_stats_coerces_malformed_route():
    rows = [{"rating": "up", "role": "user", "route": ""}, {"rating": "down", "role": "user", "route": None},
            {"rating": "up", "role": "user"}]
    s = feedback.stats(rows)
    assert s["by_route"] == {"unbekannt": {"up": 2, "down": 1}}
