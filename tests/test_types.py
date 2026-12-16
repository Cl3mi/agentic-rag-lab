from kmu_rag.types import ROLES, AnswerResult, Source, SourceItem, Step


def test_roles():
    assert ROLES == ("manager", "user")


def test_hash_depends_on_text_and_roles():
    a = SourceItem("file:a.pdf", "pdf", "A", "Text", ["manager", "user"]).with_hash()
    b = SourceItem("file:a.pdf", "pdf", "A", "Text", ["user", "manager"]).with_hash()
    c = SourceItem("file:a.pdf", "pdf", "A", "Text", ["manager"]).with_hash()
    d = SourceItem("file:a.pdf", "pdf", "A", "Text 2", ["manager", "user"]).with_hash()
    assert a.content_hash == b.content_hash
    assert len({a.content_hash, c.content_hash, d.content_hash}) == 3
    assert len(a.content_hash) == 64


def test_answer_result_to_dict():
    r = AnswerResult(
        id="x", question="q", role="user", config_name="S0", answer="a",
        route="internal", route_reason="r",
        sources=[Source(1, "file:a.pdf", "pdf", "A", None, "snip", ["user"])],
        steps=[Step("retrieve", "3 Dokumente", {"n": 3}, 12)],
        runs=1, gave_up=False, latency_ms=100,
    )
    d = r.to_dict()
    assert d["sources"][0]["source_id"] == "file:a.pdf"
    assert d["steps"][0]["ms"] == 12
