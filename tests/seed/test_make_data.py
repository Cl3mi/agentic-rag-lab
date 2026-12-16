import sqlite3

import fitz

from seed.make_data import HOMEOFFICE, ensure_product_sales, make_homeoffice_pdf, product_sales_rows


def test_homeoffice_versions(tmp_path):
    p = tmp_path / "h.pdf"
    make_homeoffice_pdf(p, version=1)
    t1 = " ".join("".join(page.get_text() for page in fitz.open(p)).split())  # textbox wraps lines
    assert "bis zu 2 Homeoffice-Tage pro Woche" in t1 and "Version 1.0" in t1
    make_homeoffice_pdf(p, version=2)
    t2 = " ".join("".join(page.get_text() for page in fitz.open(p)).split())
    assert "bis zu 3 Homeoffice-Tage pro Woche" in t2 and "01.03.2026" in t2
    assert set(HOMEOFFICE) == {1, 2}


def test_product_sales_deterministic(tmp_path):
    rows = product_sales_rows()
    assert len(rows) == 99
    assert rows == product_sales_rows()
    assert not [r for r in rows if r[2] == "EcoCharge Pro" and r[1] < "2025-04"]
    db = tmp_path / "x.db"
    sqlite3.connect(db).close()
    ensure_product_sales(db)
    ensure_product_sales(db)  # idempotent
    con = sqlite3.connect(db)
    assert con.execute("select count(*) from product_sales").fetchone()[0] == 99
