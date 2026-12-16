from pathlib import Path

from kmu_rag.eval.testset import CATEGORY_MINIMUMS, TestItem, load_testset, validate


def _item(**kw) -> TestItem:
    base = dict(
        id="x-1", category="pdf", question="Wie viele Krankenstandstage gibt es?", role="user",
        expected_route="internal", expected_sources=["file:HR.pdf"], reference_answer="10 Tage.", answerable=True,
    )
    base.update(kw)
    return TestItem(**base)


def _ctx(tmp_path: Path) -> dict:
    (tmp_path / "documents").mkdir()
    (tmp_path / "documents" / "HR.pdf").write_bytes(b"%PDF")
    (tmp_path / "structured").mkdir()
    (tmp_path / "structured" / "r.csv").write_text("a,b\n1,2\n")
    return dict(
        data_dir=tmp_path,
        facts_text="mail:Vertrieb/abc123 ... chat:support/p1",
        scenario_names={"pdf-update"},
        sql_tables={"staff", "customers"},
        check_minimums=False,
    )


def test_load_testset_parses_yaml(tmp_path):
    p = tmp_path / "t.yaml"
    p.write_text(
        "- id: a\n  category: web\n  question: Wie hoch ist der Großglockner?\n  role: user\n"
        "  expected_route: web\n  expected_sources: []\n  reference_answer: 3798 m\n  answerable: true\n"
    )
    items = load_testset(p)
    assert items[0].id == "a" and items[0].forbidden_keywords == [] and items[0].scenario is None


def test_valid_item_has_no_errors(tmp_path):
    assert validate([_item()], **_ctx(tmp_path)) == []


def test_unknown_sources_are_reported(tmp_path):
    items = [
        _item(id="a", expected_sources=["file:Missing.pdf"]),
        _item(id="b", expected_sources=["csv:r.csv", "sql:nope"]),
        _item(id="c", expected_sources=["mail:Vertrieb/abc123", "chat:general/zzz"]),
    ]
    errors = validate(items, **_ctx(tmp_path))
    assert any("a" in e and "file:Missing.pdf" in e for e in errors)
    assert any("b" in e and "sql:nope" in e for e in errors)
    assert any("c" in e and "chat:general/zzz" in e for e in errors)
    assert len(errors) == 3


def test_structural_rules(tmp_path):
    items = [
        _item(id="dup"), _item(id="dup"),
        _item(id="r", role="admin"),
        _item(id="cat", category="misc"),
        _item(id="rb", category="rbac", role="manager", answerable=False, forbidden_keywords=[]),
        _item(id="sy", category="sync", scenario="unknown", reference_answer_after=None),
        _item(id="ans", answerable=True, expected_sources=[], expected_route="internal"),
    ]
    errors = "\n".join(validate(items, **_ctx(tmp_path)))
    assert "duplicate id dup" in errors
    assert "r: invalid role" in errors
    assert "cat: invalid category" in errors
    assert "rb: rbac items must use role user" in errors
    assert "rb: rbac items need forbidden_keywords" in errors
    assert "sy: unknown scenario" in errors
    assert "sy: sync items need reference_answer_after" in errors
    assert "ans: answerable internal/data items need expected_sources" in errors


def test_minimums_checked(tmp_path):
    ctx = _ctx(tmp_path) | {"check_minimums": True}
    errors = validate([_item()], **ctx)
    assert any("category pdf" in e for e in errors)
    assert len([e for e in errors if e.startswith("category ")]) == len(CATEGORY_MINIMUMS)
