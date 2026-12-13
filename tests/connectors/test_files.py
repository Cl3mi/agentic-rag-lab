import fitz  # pymupdf
from docx import Document as Docx

from kmu_rag.access import AccessPolicy
from kmu_rag.connectors.files import FileConnector
from kmu_rag.settings import get_settings


def _make_pdf(path, lines):
    pdf = fitz.open()
    page = pdf.new_page()
    y = 72
    for line in lines:
        page.insert_text((72, y), line, fontsize=11)
        y += 18
    pdf.save(path)


def test_reads_pdf_txt_md_docx_and_uploads():
    s = get_settings()
    docs, uploads = s.data_dir / "documents", s.data_dir / "uploads"
    _make_pdf(docs / "Report_25.pdf", ["Annual Report", "Revenue 120 million"])
    (docs / "notes.txt").write_text("Plain notes", encoding="utf-8")
    (docs / "readme.md").write_text("# Titel\nInhalt", encoding="utf-8")
    d = Docx()
    d.add_paragraph("Word Inhalt")
    d.save(uploads / "upload.docx")
    (docs / "ignored.csv").write_text("a,b\n1,2", encoding="utf-8")

    policy = AccessPolicy(rules=[("file:Report_25.pdf", ["manager"])])
    conn = FileConnector(docs, uploads, policy)
    items = {i.source_id: i for i in conn.fetch()}

    assert set(items) == {"file:Report_25.pdf", "file:notes.txt", "file:readme.md", "file:upload.docx"}
    pdf = items["file:Report_25.pdf"]
    assert pdf.type == "pdf" and "Revenue 120 million" in pdf.text
    assert pdf.access_roles == ["manager"]
    assert pdf.title == "Report_25"
    assert len(pdf.content_hash) == 64
    assert items["file:upload.docx"].metadata["uploaded"] is True
    assert "Word Inhalt" in items["file:upload.docx"].text
    assert items["file:notes.txt"].type == "text"
    assert conn.prefix == "file:" and conn.last_ok


def test_upload_does_not_shadow_documents_file(caplog):
    import logging

    s = get_settings()
    docs, uploads = s.data_dir / "documents", s.data_dir / "uploads"
    (docs / "policy.txt").write_text("Original", encoding="utf-8")
    (uploads / "policy.txt").write_text("Ueberschrieben", encoding="utf-8")
    conn = FileConnector(docs, uploads, AccessPolicy())
    with caplog.at_level(logging.WARNING):
        items = conn.fetch()
    assert [i.text for i in items] == ["Original"]
    assert items[0].metadata["uploaded"] is False
    assert any("policy.txt" in r.message for r in caplog.records)


def test_missing_documents_dir_marks_connector_failed(tmp_path):
    conn = FileConnector(tmp_path / "nope", tmp_path / "also-nope", AccessPolicy())
    assert conn.fetch() == []
    assert conn.last_ok is False


def test_override_applies_only_to_upload_dir(tmp_path):
    docs, uploads = tmp_path / "docs", tmp_path / "up"
    docs.mkdir()
    uploads.mkdir()
    (docs / "a.txt").write_text("doc", encoding="utf-8")
    (uploads / "b.txt").write_text("upload", encoding="utf-8")
    policy = AccessPolicy(overrides={"file:a.txt": ["user"], "file:b.txt": ["user"]})
    items = {i.source_id: i for i in FileConnector(docs, uploads, policy).fetch()}
    assert items["file:a.txt"].access_roles == ["manager", "user"]  # stale override ignored
    assert items["file:b.txt"].access_roles == ["user"]
