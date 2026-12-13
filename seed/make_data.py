"""Deterministic generated data: Homeoffice policy PDF (v1/v2) and product_sales table."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import fitz  # pymupdf

HOMEOFFICE: dict[int, list[tuple[str, str]]] = {
    1: [
        ("Homeoffice-Richtlinie Electric Inc.", "Version 1.0 – gültig ab 01.01.2026. Verantwortlich: Peggy Brunner (HR)."),
        ("1. Geltungsbereich", "Die Richtlinie gilt für alle Mitarbeitenden von Electric Inc. Für Teilzeitkräfte gilt sie anteilig."),
        ("2. Umfang", "Mitarbeitende können nach Absprache mit der Führungskraft bis zu 2 Homeoffice-Tage pro Woche "
                      "in Anspruch nehmen. Kernarbeitszeit ist von 9:00 bis 15:00 Uhr."),
        ("3. Ausstattung", "Electric Inc. stellt Notebook und Headset. Für Strom und Internet gibt es eine "
                           "Homeoffice-Pauschale von 25 Euro pro Monat."),
        ("4. Datenschutz", "Der Zugriff auf interne Systeme erfolgt ausschließlich über das Firmen-VPN. "
                           "Vertrauliche Unterlagen dürfen nicht ausgedruckt werden."),
    ],
    2: [
        ("Homeoffice-Richtlinie Electric Inc.", "Version 2.0 – gültig ab 01.03.2026. Verantwortlich: Peggy Brunner (HR)."),
        ("1. Geltungsbereich", "Die Richtlinie gilt für alle Mitarbeitenden von Electric Inc. Für Teilzeitkräfte gilt sie anteilig."),
        ("2. Umfang", "Mitarbeitende können nach Absprache mit der Führungskraft bis zu 3 Homeoffice-Tage pro Woche "
                      "in Anspruch nehmen (bisher 2 Tage). Kernarbeitszeit ist von 9:00 bis 15:00 Uhr."),
        ("3. Ausstattung", "Electric Inc. stellt Notebook und Headset. Für Strom und Internet gibt es eine "
                           "Homeoffice-Pauschale von 30 Euro pro Monat."),
        ("4. Datenschutz", "Der Zugriff auf interne Systeme erfolgt ausschließlich über das Firmen-VPN. "
                           "Vertrauliche Unterlagen dürfen nicht ausgedruckt werden."),
    ],
}


def make_homeoffice_pdf(path: Path, version: int) -> None:
    """Headings at 16pt, body at 11pt so pymupdf4llm emits Markdown headings."""
    pdf = fitz.open()
    page = pdf.new_page()
    y = 72
    for i, (heading, body) in enumerate(HOMEOFFICE[version]):
        size = 18 if i == 0 else 15
        page.insert_text((72, y), heading, fontsize=size, fontname="hebo")
        y += size + 10
        rect = fitz.Rect(72, y, 523, y + 90)
        page.insert_textbox(rect, body, fontsize=11, fontname="helv")
        y += 80
    path.parent.mkdir(parents=True, exist_ok=True)
    pdf.save(str(path))


_PRODUCTS = {
    # product: (launch month, base units, monthly growth, unit price EUR)
    "EcoCharge Pro": (4, 120, 15, 1290),
    "GridSync Analytics": (1, 300, 10, 49),
    "PowerVault Plus": (1, 40, 3, 6490),
}
_REGIONS = {"Tirol": 1.0, "Wien": 0.8, "Bayern": 0.6}


def product_sales_rows() -> list[tuple]:
    rows, next_id = [], 1
    for month in range(1, 13):
        for product, (launch, base, growth, price) in _PRODUCTS.items():
            if month < launch:
                continue
            for region, factor in _REGIONS.items():
                units = round((base + growth * (month - launch)) * factor)
                rows.append((next_id, f"2025-{month:02d}", product, region, units, units * price))
                next_id += 1
    return rows


def ensure_product_sales(db_path: Path) -> None:
    con = sqlite3.connect(db_path)
    try:
        con.execute(
            "CREATE TABLE IF NOT EXISTS product_sales (id INTEGER PRIMARY KEY, month TEXT NOT NULL, "
            "product TEXT NOT NULL, region TEXT NOT NULL, units INTEGER NOT NULL, revenue_eur INTEGER NOT NULL)"
        )
        if con.execute("SELECT count(*) FROM product_sales").fetchone()[0] == 0:
            con.executemany("INSERT INTO product_sales VALUES (?,?,?,?,?,?)", product_sales_rows())
        con.commit()
    finally:
        con.close()


def ensure_all(data_dir: Path, reset: bool = False) -> None:
    pdf = data_dir / "documents" / "Homeoffice_Richtlinie.pdf"
    if reset or not pdf.exists():
        make_homeoffice_pdf(pdf, version=1)
    ensure_product_sales(data_dir / "structured" / "electronic_inc.db")


if __name__ == "__main__":
    ensure_all(Path("data"))
    print("Generated data/documents/Homeoffice_Richtlinie.pdf and product_sales table")
