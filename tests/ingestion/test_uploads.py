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
    assert delete_upload("notiz.txt") is True
    assert not (s.data_dir / "uploads" / "notiz.txt").exists()
    assert json.loads((s.var_dir / "uploads.json").read_text()) == {}
    assert delete_upload("notiz.txt") is False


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
