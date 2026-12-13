from kmu_rag.ingestion.manifest import Manifest
from kmu_rag.types import SourceItem


def _item(sid, text):
    return SourceItem(sid, "pdf", sid, text, ["user"]).with_hash()


def test_diff_new_changed_removed_and_persist(tmp_path):
    path = tmp_path / "manifest.json"
    m = Manifest(path)
    a, b = _item("file:a", "A"), _item("file:b", "B")
    d = m.diff([a, b])
    assert [i.source_id for i in d.new] == ["file:a", "file:b"] and not d.changed and not d.removed
    m.record(a, ["file:a#0"])
    m.record(b, ["file:b#0"])
    m.save()

    m2 = Manifest(path)
    d2 = m2.diff([_item("file:a", "A changed"), _item("file:c", "C")])
    assert [i.source_id for i in d2.new] == ["file:c"]
    assert [i.source_id for i in d2.changed] == ["file:a"]
    assert d2.removed == ["file:b"]
    m2.forget("file:b")
    assert "file:b" not in m2.entries


def test_keep_prefixes_protects_unreachable_sources(tmp_path):
    m = Manifest(tmp_path / "m.json")
    m.record(_item("mail:INBOX/t1", "x"), ["mail:INBOX/t1#0"])
    m.record(_item("file:a", "y"), ["file:a#0"])
    d = m.diff([], keep_prefixes=["mail:"])
    assert d.removed == ["file:a"]


def test_pipeline_version_mismatch_reports_changed(tmp_path):
    item = SourceItem("file:a", "pdf", "a", "text", ["user"]).with_hash()
    m = Manifest(tmp_path / "m.json", pipeline_version="v1")
    m.record(item, ["c"])
    m.save()
    assert Manifest(tmp_path / "m.json", pipeline_version="v1").diff([item]).changed == []
    assert [i.source_id for i in Manifest(tmp_path / "m.json", pipeline_version="v2").diff([item]).changed] == ["file:a"]
    assert Manifest(tmp_path / "m.json").diff([item]).changed == []  # no version given: not compared


def test_manifest_save_is_atomic(tmp_path):
    d = tmp_path / "mdir"
    m = Manifest(d / "m.json")
    m.record(SourceItem("file:a", "pdf", "a", "t", ["user"]).with_hash(), ["c"])
    m.save()
    assert [p.name for p in d.iterdir()] == ["m.json"]
