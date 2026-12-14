import json

import fitz
import pytest

from kmu_rag.ingestion import sync
from kmu_rag.ingestion.store import get_store
from kmu_rag.ingestion.uploads import delete_upload, list_uploads, save_upload
from kmu_rag.settings import get_settings


def _pdf_bytes(text):
    pdf = fitz.open()
    pdf.new_page().insert_text((72, 72), text)
    return pdf.tobytes()


def test_save_pdf_upload_with_role_override():
    s = get_settings()
    item = save_upload("../../Strategie 2026.pdf", _pdf_bytes("Strategie Schweiz 2026"), ["manager"])
    assert item.source_id == "file:Strategie 2026.pdf"
    assert item.access_roles == ["manager"] and item.metadata["uploaded"] is True
    assert (s.data_dir / "uploads" / "Strategie 2026.pdf").exists()
    overrides = json.loads((s.var_dir / "uploads.json").read_text())
    assert overrides == {"file:Strategie 2026.pdf": ["manager"]}
    assert [u["source_id"] for u in list_uploads()] == ["file:Strategie 2026.pdf"]


def test_csv_upload_gets_csv_source_id():
    item = save_upload("budget.csv", b"Posten,Betrag\nMiete,4200\n", ["manager", "user"])
    assert item.source_id == "csv:budget.csv" and item.type == "csv"


def test_rejects_bad_input():
    s = get_settings()
    with pytest.raises(ValueError, match="Dateityp"):
        save_upload("virus.exe", b"x", ["user"])
    with pytest.raises(ValueError, match="Rolle"):
        save_upload("a.txt", b"x", [])
    with pytest.raises(ValueError, match="Rolle"):
        save_upload("a.txt", b"x", ["admin"])
    (s.data_dir / "documents" / "Report_25.pdf").write_bytes(b"%PDF")
    with pytest.raises(ValueError, match="existiert bereits"):
        save_upload("Report_25.pdf", b"x", ["user"])


def test_delete_upload_removes_file_and_override():
    s = get_settings()
    save_upload("notiz.txt", b"Hallo", ["user"])
    assert delete_upload("notiz.txt", role="manager") is True
    assert not (s.data_dir / "uploads" / "notiz.txt").exists()
    assert json.loads((s.var_dir / "uploads.json").read_text()) == {}
    assert delete_upload("notiz.txt", role="manager") is False


def test_upload_then_sync_indexes_it_with_roles():
    from kmu_rag.access import AccessPolicy
    from kmu_rag.connectors.files import FileConnector

    s = get_settings()
    save_upload("geheim.txt", b"Geheime Strategie Schweiz", ["manager"])
    files = FileConnector(s.data_dir / "documents", s.data_dir / "uploads", AccessPolicy.load())
    report = sync.sync_index("fixed-base", [files])
    assert "file:geheim.txt" in report.added
    doc = next(d for d in get_store("fixed-base").all_docs() if d.metadata["source_id"] == "file:geheim.txt")
    assert doc.metadata["access_roles"] == ["manager"]


def test_rejects_name_colliding_with_structured_csv():
    s = get_settings()
    (s.data_dir / "structured" / "kunden.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="existiert bereits"):
        save_upload("kunden.csv", b"a,b\n3,4\n", ["user"])
    assert not (s.data_dir / "uploads" / "kunden.csv").exists()
    save_upload("Kunden.csv", b"a,b\n3,4\n", ["user"])  # case-sensitive, as the connectors compare


@pytest.mark.parametrize("name", ["../../evil.txt", "..\\..\\evil.txt", "/etc/evil.txt", "sub/dir/evil.txt"])
def test_name_is_sanitised(name):
    s = get_settings()
    item = save_upload(name, b"x", ["user"])
    assert item.source_id == "file:evil.txt"
    assert (s.data_dir / "uploads" / "evil.txt").exists()
    assert not (s.data_dir.parent / "evil.txt").exists()


@pytest.mark.parametrize("name", ["", "..", "."])
def test_rejects_empty_or_dot_names(name):
    with pytest.raises(ValueError):
        save_upload(name, b"x", ["user"])


# ---- review fixes: RBAC (I1) ----

def test_user_upload_named_like_manager_rule_is_not_user_visible():
    s = get_settings()
    s.sources_yaml.write_text('rules:\n  - match: "csv:payroll*.csv"\n    roles: [manager]\n', encoding="utf-8")
    item = save_upload("payroll_2026.csv", b"a,b\n1,2\n", ["user"])
    assert item.access_roles == []  # user chosen, manager-only rule: intersection is empty
    item = save_upload("payroll_x.csv", b"a,b\n1,2\n", ["manager", "user"])
    assert item.access_roles == ["manager"]


def test_stale_override_ignored_for_admin_document():
    from kmu_rag.access import AccessPolicy
    from kmu_rag.connectors.files import FileConnector

    s = get_settings()
    save_upload("foo.txt", b"hello", ["user"])
    (s.data_dir / "uploads" / "foo.txt").unlink()  # upload removed behind our back
    (s.data_dir / "documents" / "foo.txt").write_text("admin version", encoding="utf-8")
    s.sources_yaml.write_text('rules:\n  - match: "file:foo.txt"\n    roles: [manager]\n', encoding="utf-8")
    items = FileConnector(s.data_dir / "documents", s.data_dir / "uploads", AccessPolicy.load()).fetch()
    assert items[0].access_roles == ["manager"]


def test_list_uploads_garbage_collects_orphan_overrides():
    s = get_settings()
    save_upload("a.txt", b"x", ["user"])
    save_upload("b.txt", b"y", ["manager"])
    (s.data_dir / "uploads" / "a.txt").unlink()
    assert [u["name"] for u in list_uploads()] == ["b.txt"]
    assert json.loads((s.var_dir / "uploads.json").read_text()) == {"file:b.txt": ["manager"]}


def test_list_uploads_with_corrupt_overrides_shows_manager_only_and_keeps_file():
    s = get_settings()
    save_upload("a.txt", b"x", ["user"])
    (s.var_dir / "uploads.json").write_text("{broken")
    assert list_uploads()[0]["roles"] == ["manager"]
    assert (s.var_dir / "uploads.json").read_text() == "{broken"


def test_corrupt_overrides_do_not_break_sync_and_fail_closed():
    from kmu_rag.access import AccessPolicy
    from kmu_rag.connectors.files import FileConnector

    s = get_settings()
    (s.data_dir / "uploads" / "a.txt").write_text("secret", encoding="utf-8")
    (s.var_dir / "uploads.json").write_text('{"file:a.txt": ["us')
    files = FileConnector(s.data_dir / "documents", s.data_dir / "uploads", AccessPolicy.load())
    assert sync.sync_index("fixed-base", [files]).added == ["file:a.txt"]
    doc = get_store("fixed-base").all_docs()[0]
    assert doc.metadata["access_roles"] == ["manager"]


def test_save_upload_refuses_while_overrides_corrupt():
    s = get_settings()
    (s.var_dir / "uploads.json").write_text("{broken")
    with pytest.raises(ValueError, match="beschädigt"):
        save_upload("a.txt", b"x", ["user"])
    assert not (s.data_dir / "uploads" / "a.txt").exists()


# ---- review fixes: ordering / atomicity (I2) ----

def test_override_is_written_before_file_becomes_visible(monkeypatch):
    import os

    s = get_settings()
    seen = {}
    real_replace = os.replace

    def spy(src, dst):
        if str(dst).endswith("a.txt"):
            seen["override_present"] = "file:a.txt" in json.loads((s.var_dir / "uploads.json").read_text())
        return real_replace(src, dst)

    monkeypatch.setattr(os, "replace", spy)
    save_upload("a.txt", b"x", ["user"])
    assert seen["override_present"] is True


def test_no_temp_files_left_in_uploads_dir():
    s = get_settings()
    save_upload("a.txt", b"x", ["user"])
    assert [p.name for p in (s.data_dir / "uploads").iterdir()] == ["a.txt"]


def test_concurrent_uploads_do_not_lose_overrides():
    import threading

    s = get_settings()
    threads = [threading.Thread(target=save_upload, args=(f"f{i}.txt", b"x", ["user"])) for i in range(12)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(json.loads((s.var_dir / "uploads.json").read_text())) == 12


# ---- review fixes: validation / rollback (I3) ----

def test_unparseable_pdf_leaves_nothing_behind():
    s = get_settings()
    with pytest.raises(ValueError, match="gelesen"):
        save_upload("kaputt.pdf", b"this is not a pdf", ["user"])
    assert list((s.data_dir / "uploads").iterdir()) == []
    assert not (s.var_dir / "uploads.json").exists() or json.loads((s.var_dir / "uploads.json").read_text()) == {}


def test_unparseable_docx_is_value_error():
    with pytest.raises(ValueError, match="gelesen"):
        save_upload("kaputt.docx", b"not a zip", ["user"])


@pytest.mark.parametrize("name", ["..", "", ".", "a\0b.txt", "dir/..", "x/"])
def test_delete_upload_bad_names_do_not_raise_raw_errors(name):
    try:
        assert delete_upload(name, role="manager") is False
    except ValueError as exc:
        assert "Dateiname" in str(exc)


def test_delete_upload_directory_is_not_removed():
    s = get_settings()
    (s.data_dir / "uploads" / "x.pdf").mkdir()
    assert delete_upload("x.pdf", role="manager") is False
    assert (s.data_dir / "uploads" / "x.pdf").is_dir()


def test_save_upload_onto_directory_or_symlink_is_refused(tmp_path):
    s = get_settings()
    (s.data_dir / "uploads" / "x.txt").mkdir()
    with pytest.raises(ValueError):
        save_upload("x.txt", b"x", ["user"])
    outside = tmp_path / "outside.txt"
    outside.write_text("keep", encoding="utf-8")
    (s.data_dir / "uploads" / "y.txt").symlink_to(outside)
    with pytest.raises(ValueError, match="Verknüpfung"):
        save_upload("y.txt", b"overwritten", ["user"])
    assert outside.read_text() == "keep"


def test_reupload_overwrites_and_reports_replaced():
    first = save_upload("a.txt", b"one", ["user"], role="manager")
    second = save_upload("a.txt", b"two", ["manager"], role="manager")
    assert first.metadata["replaced"] is False and second.metadata["replaced"] is True
    assert second.text == "two" and second.access_roles == ["manager"]


# ---- M6 review: overwrite / delete authorisation ----

@pytest.mark.parametrize("actor", ["user", None, "admin", "Manager"])
def test_non_manager_cannot_overwrite_existing_upload(actor):
    s = get_settings()
    save_upload("intern.txt", b"geheim", ["manager"], role="manager")
    kwargs = {} if actor is None else {"role": actor}
    with pytest.raises(ValueError, match="intern.txt existiert bereits"):
        save_upload("intern.txt", b"ueberschrieben", ["user"], **kwargs)
    assert (s.data_dir / "uploads" / "intern.txt").read_bytes() == b"geheim"
    assert json.loads((s.var_dir / "uploads.json").read_text()) == {"file:intern.txt": ["manager"]}


def test_manager_may_overwrite_existing_upload():
    save_upload("a.txt", b"one", ["manager"], role="manager")
    item = save_upload("a.txt", b"two", ["user"], role="manager")
    assert item.metadata["replaced"] is True and item.access_roles == ["user"]


def test_new_upload_by_user_is_allowed():
    assert save_upload("neu.txt", b"x", ["user"], role="user").metadata["replaced"] is False


@pytest.mark.parametrize("actor", ["user", None, "admin"])
def test_delete_requires_manager(actor):
    s = get_settings()
    save_upload("weg.txt", b"x", ["user"])
    kwargs = {} if actor is None else {"role": actor}
    with pytest.raises(PermissionError):
        delete_upload("weg.txt", **kwargs)
    assert (s.data_dir / "uploads" / "weg.txt").exists()
