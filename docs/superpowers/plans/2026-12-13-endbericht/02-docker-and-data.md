# M2 — Docker Stack and Synthetic Company Data

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Read `00-index.md` (conventions + shared contracts) and `01-foundation.md` "Contract additions" first. Steps use checkbox (`- [ ]`) syntax.

**Milestone goal:** `docker compose up -d && make seed` brings up Ollama, the app, GreenMail (+ Roundcube), Mattermost, SearXNG and Phoenix, filled with a consistent synthetic Electric Inc. dataset (≈39 mails in 15 threads, 80 chat posts in 20 threads, a generated Homeoffice PDF, a `product_sales` SQL table). Connectors for IMAP, Mattermost, CSV and SQLite turn all of it into `SourceItem`s; `make sync` indexes every source. `seed/fixtures/FACTS.md` lists every key fact for the M8 test set.

**Prerequisites:** M1 complete (`uv run pytest -q` green). Docker with the NVIDIA runtime.

## Contract additions

- **Chat `source_id`:** `chat:<channel_name>/<thread_key>` where `thread_key = root_post.props["thread_key"]` if present (all seeded posts carry it, e.g. `chat:produktentwicklung/p1-release`), otherwise the root post id. This keeps fixture source ids stable across re-seeding. Permalinks still use the root post id.
- **Mail `thread_id`:** the local part of the root message's `Message-ID` (before `@`), sanitized to `[A-Za-z0-9._-]`. Seeded roots use `<{thread_id}@electric-inc.local>`, so `mail:INBOX/m01-betriebsausflug` etc. are stable.
- **Mattermost token resolution:** `MattermostConnector` uses `settings.mattermost_token`, else the contents of `var/mattermost_token` (written by the seed). No token → `last_ok=False`, returns `[]`.
- **Connector constructors:** `CsvConnector(structured_dir: Path, uploads_dir: Path, policy)`, `SqliteConnector(structured_dir: Path, policy)`, `ImapConnector(settings, policy)`, `MattermostConnector(settings, policy)`.
- **Metadata the M5 Data Analysis agent can rely on:** CSV items: `metadata = {"path": str, "columns": [...], "n_rows": int}`; SQL items: `metadata = {"db_path": str, "table": str, "columns": [...], "n_rows": int}`.
- **New SQL table** `product_sales(id, month TEXT 'YYYY-MM', product, region, units, revenue_eur)` in `data/structured/electronic_inc.db` (99 rows, deterministic). `sql:product_sales` is visible to both roles.
- **New document** `data/documents/Homeoffice_Richtlinie.pdf` (German, generated, v1). The `pdf-update` scenario replaces it with v2.
- **Seed CLIs:** `python -m seed.seed [--reset] [--only data|mail|chat]`, `python -m seed.scenarios {apply,revert} {pdf-update,mail-correction,chat-edit,all}`.
- **Makefile targets:** `up`, `down`, `logs`, `seed` (container), `seed-local` (uv), `scenario` (`make scenario ACTION=apply NAME=all`).

## File map

| File | Responsibility |
|---|---|
| `seed/__init__.py`, `seed/make_data.py` | Homeoffice PDF v1/v2, `product_sales` table |
| `seed/fixtures/mail/{inbox,vertrieb,support,hr,management}.json` | mail threads |
| `seed/fixtures/chat/users.json`, `seed/fixtures/chat/{general,vertrieb,support,produktentwicklung,management}.json` | chat users + channels |
| `seed/fixtures/scenarios/scenarios.json` | change events |
| `seed/fixtures/FACTS.md` | fact catalogue (contract for M8) |
| `seed/mail.py`, `seed/chat.py`, `seed/seed.py`, `seed/scenarios.py` | seeding + scenarios |
| `app/kmu_rag/connectors/imap.py`, `mattermost.py`, `csv.py`, `sqlite.py` | connectors |
| `app/kmu_rag/connectors/base.py` | `default_connectors` extended |
| `sources.yaml` | full manager-only rules |
| `Dockerfile`, `.dockerignore`, `docker-compose.yml`, `docker/searxng/settings.yml`, `example.env`, `Makefile` | infrastructure |
| `tests/seed/*`, `tests/connectors/test_{imap,mattermost,csv,sqlite,default}.py` | tests |

---

### Task 1: Generated data (Homeoffice PDF, product_sales table)

**Files:**
- Create: `seed/__init__.py`, `seed/make_data.py`, `tests/seed/__init__.py`, `tests/seed/test_make_data.py`
- Generate + commit: `data/documents/Homeoffice_Richtlinie.pdf`, `data/structured/electronic_inc.db` (modified)

- [ ] **Step 1: Write the failing test** `tests/seed/test_make_data.py`

```python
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
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/seed/test_make_data.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'seed'`.

- [ ] **Step 3: Implement** `seed/__init__.py`

```python
"""Synthetic Electric Inc. data and seeding of the local mail/chat services."""
```

`tests/seed/__init__.py`: empty.

- [ ] **Step 4: Implement** `seed/make_data.py`

```python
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
```

- [ ] **Step 5: Run to verify it passes**

Run: `uv run pytest tests/seed/test_make_data.py -q`
Expected: `2 passed`.

- [ ] **Step 6: Generate the committed artifacts**

Run: `PYTHONPATH=app:. uv run python -m seed.make_data && sqlite3 data/structured/electronic_inc.db "select product, sum(units) from product_sales group by product"`
Expected: the print line, then three rows (`EcoCharge Pro|…`, `GridSync Analytics|…`, `PowerVault Plus|…`).

- [ ] **Step 7: Commit**

```bash
git add seed/__init__.py seed/make_data.py tests/seed data/documents/Homeoffice_Richtlinie.pdf data/structured/electronic_inc.db
git commit -m "feat(seed): generated Homeoffice policy PDF and product_sales table

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Mail fixtures

**Files:**
- Create: `seed/fixtures/mail/inbox.json`, `vertrieb.json`, `support.json`, `hr.json`, `management.json`

Schema (one file per IMAP folder):
```
{ "folder": str,
  "threads": [ { "thread_id": str, "subject": str,
                 "messages": [ { "from": "Name <addr>", "to": [addr, ...], "date": ISO-8601, "body": str } ] } ] }
```
The seed derives `Message-ID`, `In-Reply-To`, `References` and the `Re:` subject prefix.

People (also used in chat): Walter Huber (Geschäftsführung), Eve Wagner (Vertriebsleitung), Trent Hofer (Finanzen), Peggy Brunner (HR), Victor Pichler (Entwicklung), Mallory Fischer (Support), Lena Moser (Support, ab 01.04.2026). First names match `staff` in `electronic_inc.db`.

- [ ] **Step 1: Write `seed/fixtures/mail/inbox.json`**

```json
{
  "folder": "INBOX",
  "threads": [
    {
      "thread_id": "m01-betriebsausflug",
      "subject": "Betriebsausflug 2026",
      "messages": [
        {"from": "Peggy Brunner <peggy@electric-inc.local>", "to": ["alle@electric-inc.local"], "date": "2026-02-10T09:15:00+01:00",
         "body": "Hallo zusammen,\nunser Betriebsausflug 2026 findet am Freitag, 12.06.2026 statt. Ziel ist der Achensee mit Schifffahrt und gemeinsamem Mittagessen. Bitte meldet euch bis 15.05.2026 bei mir an.\nLiebe Grüße, Peggy"},
        {"from": "Victor Pichler <victor@electric-inc.local>", "to": ["peggy@electric-inc.local"], "date": "2026-02-10T10:02:00+01:00",
         "body": "Hallo Peggy,\ngibt es eine gemeinsame Anreise oder fährt jeder selbst?\nVictor"},
        {"from": "Peggy Brunner <peggy@electric-inc.local>", "to": ["alle@electric-inc.local"], "date": "2026-02-11T08:40:00+01:00",
         "body": "Es gibt einen Bus: Abfahrt um 8:00 Uhr am Parkplatz Nord, Rückkehr gegen 18:00 Uhr. Die Kosten übernimmt Electric Inc.\nPeggy"}
      ]
    },
    {
      "thread_id": "m02-kueche",
      "subject": "Reinigungsplan Küche 2. OG",
      "messages": [
        {"from": "Peggy Brunner <peggy@electric-inc.local>", "to": ["alle@electric-inc.local"], "date": "2026-01-12T08:30:00+01:00",
         "body": "Ab sofort gilt in der Küche im 2. OG ein Reinigungsplan: Jede Abteilung ist eine Woche zuständig, Wechsel jeweils am Montag. Den Plan findet ihr am Kühlschrank."},
        {"from": "Mallory Fischer <mallory@electric-inc.local>", "to": ["peggy@electric-inc.local"], "date": "2026-01-12T09:05:00+01:00",
         "body": "Danke! Der Support übernimmt gerne die erste Woche ab 19.01.2026."}
      ]
    },
    {
      "thread_id": "m03-wartung",
      "subject": "Wartungsfenster VPN am 21.03.2026",
      "messages": [
        {"from": "Victor Pichler <victor@electric-inc.local>", "to": ["alle@electric-inc.local"], "date": "2026-03-12T14:00:00+01:00",
         "body": "Am Samstag, 21.03.2026 von 18:00 bis 22:00 Uhr wird der VPN-Server gewartet. In dieser Zeit ist kein Fernzugriff möglich."},
        {"from": "Mallory Fischer <mallory@electric-inc.local>", "to": ["victor@electric-inc.local"], "date": "2026-03-12T14:20:00+01:00",
         "body": "Ist das Ticketsystem in diesem Zeitraum auch offline?"},
        {"from": "Victor Pichler <victor@electric-inc.local>", "to": ["mallory@electric-inc.local"], "date": "2026-03-12T14:35:00+01:00",
         "body": "Ja, das Ticketsystem ist ebenfalls nicht erreichbar. Für Notfälle gilt die Hotline +43 512 123456-99."}
      ]
    }
  ]
}
```

- [ ] **Step 2: Write `seed/fixtures/mail/vertrieb.json`**

```json
{
  "folder": "Vertrieb",
  "threads": [
    {
      "thread_id": "m04-stadtwerke",
      "subject": "Angebot Stadtwerke Innsbruck – EcoCharge Pro",
      "messages": [
        {"from": "Eve Wagner <eve@electric-inc.local>", "to": ["trent@electric-inc.local"], "date": "2026-01-27T11:10:00+01:00",
         "body": "Hallo Trent,\ndie Stadtwerke Innsbruck fragen 40 Stück EcoCharge Pro für ihre Flottenparkplätze an. Listenpreis ist 1.290 € pro Stück, ich würde 12 % Rabatt anbieten. Passt das für die Marge?\nEve"},
        {"from": "Trent Hofer <trent@electric-inc.local>", "to": ["eve@electric-inc.local"], "date": "2026-01-27T15:42:00+01:00",
         "body": "Hallo Eve,\nbei 12 % Rabatt liegen wir noch bei 31 % Deckungsbeitrag. Das ist vertretbar, mehr als 15 % Rabatt sollten wir aber nicht geben.\nTrent"},
        {"from": "Eve Wagner <eve@electric-inc.local>", "to": ["trent@electric-inc.local", "walter@electric-inc.local"], "date": "2026-02-03T16:05:00+01:00",
         "body": "Das Angebot über 40 EcoCharge Pro mit 12 % Rabatt (gesamt 45.408 €) ist heute an die Stadtwerke Innsbruck rausgegangen. Sie wollen bis 28.02.2026 entscheiden."}
      ]
    },
    {
      "thread_id": "m05-intersolar",
      "subject": "Messe Intersolar Europe 2026",
      "messages": [
        {"from": "Eve Wagner <eve@electric-inc.local>", "to": ["vertrieb@electric-inc.local"], "date": "2026-02-16T09:00:00+01:00",
         "body": "Wir sind auf der Intersolar Europe 2026 vom 23. bis 25.06.2026 in München vertreten, Stand B4.210. Wer kann an welchen Tagen den Stand betreuen?"},
        {"from": "Victor Pichler <victor@electric-inc.local>", "to": ["eve@electric-inc.local"], "date": "2026-02-16T10:30:00+01:00",
         "body": "Ich kann am 23. und 24.06. dabei sein und bringe eine Demo-Einheit des PowerVault Plus mit."},
        {"from": "Eve Wagner <eve@electric-inc.local>", "to": ["vertrieb@electric-inc.local"], "date": "2026-02-17T08:45:00+01:00",
         "body": "Super, danke Victor. Trent übernimmt den 25.06. Das Standbudget beträgt 18.000 €."}
      ]
    },
    {
      "thread_id": "m06-alpenhotel",
      "subject": "Reklamation Alpenhotel Seefeld – PowerVault Plus",
      "messages": [
        {"from": "Mallory Fischer <mallory@electric-inc.local>", "to": ["eve@electric-inc.local"], "date": "2026-02-20T13:15:00+01:00",
         "body": "Hallo Eve,\ndas Alpenhotel Seefeld beschwert sich: Der bestellte PowerVault Plus wurde zwei Wochen später als zugesagt geliefert.\nMallory"},
        {"from": "Eve Wagner <eve@electric-inc.local>", "to": ["mallory@electric-inc.local"], "date": "2026-02-20T14:00:00+01:00",
         "body": "Danke für die Info. Ich biete dem Hotel als Entschuldigung eine Gutschrift von 300 € an."},
        {"from": "Eve Wagner <eve@electric-inc.local>", "to": ["mallory@electric-inc.local"], "date": "2026-02-23T10:20:00+01:00",
         "body": "Das Alpenhotel Seefeld hat die Gutschrift über 300 € angenommen, der Fall ist abgeschlossen."}
      ]
    }
  ]
}
```

- [ ] **Step 3: Write `seed/fixtures/mail/support.json`**

```json
{
  "folder": "Support",
  "threads": [
    {
      "thread_id": "m07-firmware",
      "subject": "Ladeabbrüche nach Firmware 2.4 (EcoCharge Pro)",
      "messages": [
        {"from": "Mallory Fischer <mallory@electric-inc.local>", "to": ["victor@electric-inc.local"], "date": "2026-03-03T09:20:00+01:00",
         "body": "Mehrere Kunden melden seit dem Update auf Firmware 2.4 Ladeabbrüche beim EcoCharge Pro nach etwa 20 Minuten."},
        {"from": "Victor Pichler <victor@electric-inc.local>", "to": ["mallory@electric-inc.local"], "date": "2026-03-03T11:45:00+01:00",
         "body": "Ursache ist ein Fehler im V2G-Modul. Der Hotfix 2.4.1 kommt am 10.03.2026."},
        {"from": "Mallory Fischer <mallory@electric-inc.local>", "to": ["support@electric-inc.local"], "date": "2026-03-03T12:10:00+01:00",
         "body": "Bis zum Hotfix empfehlen wir den Kunden als Workaround, die V2G-Funktion in der App zu deaktivieren."}
      ]
    },
    {
      "thread_id": "m08-gridsync-login",
      "subject": "GridSync Analytics: Kunden können sich nicht anmelden",
      "messages": [
        {"from": "Mallory Fischer <mallory@electric-inc.local>", "to": ["victor@electric-inc.local"], "date": "2026-02-02T08:10:00+01:00",
         "body": "Seit heute Morgen können sich Kunden nicht mehr bei GridSync Analytics anmelden."},
        {"from": "Victor Pichler <victor@electric-inc.local>", "to": ["mallory@electric-inc.local"], "date": "2026-02-02T09:30:00+01:00",
         "body": "Das SSO-Zertifikat ist am 02.02.2026 abgelaufen. Ich habe es erneuert, der Login funktioniert wieder. Das neue Zertifikat ist bis 01.02.2027 gültig."}
      ]
    },
    {
      "thread_id": "m09-eskalation",
      "subject": "Erinnerung: Eskalationsprozess im Support",
      "messages": [
        {"from": "Mallory Fischer <mallory@electric-inc.local>", "to": ["support@electric-inc.local"], "date": "2026-01-20T08:00:00+01:00",
         "body": "Zur Erinnerung unser Eskalationsprozess: Prio-1-Tickets (Totalausfall) müssen innerhalb von 2 Stunden bearbeitet werden, Prio-2 innerhalb von 8 Stunden und Prio-3 innerhalb von 3 Werktagen."},
        {"from": "Victor Pichler <victor@electric-inc.local>", "to": ["support@electric-inc.local"], "date": "2026-01-20T08:40:00+01:00",
         "body": "Danke. Prio-1-Tickets bitte zusätzlich telefonisch an die Entwicklung melden."}
      ]
    }
  ]
}
```

- [ ] **Step 4: Write `seed/fixtures/mail/hr.json`**

```json
{
  "folder": "HR",
  "threads": [
    {
      "thread_id": "m10-lena",
      "subject": "Neue Kollegin im Support ab 01.04.2026",
      "messages": [
        {"from": "Peggy Brunner <peggy@electric-inc.local>", "to": ["alle@electric-inc.local"], "date": "2026-03-09T10:00:00+01:00",
         "body": "Am 01.04.2026 startet Lena Moser als Support-Technikerin bei uns. Ihr Buddy für die Einarbeitung ist Mallory Fischer."},
        {"from": "Mallory Fischer <mallory@electric-inc.local>", "to": ["peggy@electric-inc.local"], "date": "2026-03-09T10:25:00+01:00",
         "body": "Willkommen Lena! Ich bereite ihr Notebook und den Zugang zum Ticketsystem vor."}
      ]
    },
    {
      "thread_id": "m11-homeoffice",
      "subject": "Neue Homeoffice-Richtlinie",
      "messages": [
        {"from": "Peggy Brunner <peggy@electric-inc.local>", "to": ["alle@electric-inc.local"], "date": "2026-01-15T09:00:00+01:00",
         "body": "Die neue Homeoffice-Richtlinie ist im Dokument Homeoffice_Richtlinie.pdf veröffentlicht. Kurz zusammengefasst: bis zu 2 Homeoffice-Tage pro Woche nach Absprache mit der Führungskraft."},
        {"from": "Trent Hofer <trent@electric-inc.local>", "to": ["peggy@electric-inc.local"], "date": "2026-01-15T09:40:00+01:00",
         "body": "Gilt die Regelung auch für Teilzeitkräfte?"},
        {"from": "Peggy Brunner <peggy@electric-inc.local>", "to": ["trent@electric-inc.local"], "date": "2026-01-15T10:05:00+01:00",
         "body": "Ja, für Teilzeitkräfte gilt die Regelung anteilig."}
      ]
    }
  ]
}
```

- [ ] **Step 5: Write `seed/fixtures/mail/management.json`** (manager-only folder)

```json
{
  "folder": "Management",
  "threads": [
    {
      "thread_id": "m12-gehaltsrunde",
      "subject": "Gehaltsrunde 2026",
      "messages": [
        {"from": "Walter Huber <walter@electric-inc.local>", "to": ["trent@electric-inc.local", "eve@electric-inc.local"], "date": "2026-02-05T17:00:00+01:00",
         "body": "Für die Gehaltsrunde 2026 schlage ich eine allgemeine Erhöhung von 3,8 % ab 01.04.2026 vor."},
        {"from": "Trent Hofer <trent@electric-inc.local>", "to": ["walter@electric-inc.local", "eve@electric-inc.local"], "date": "2026-02-06T09:15:00+01:00",
         "body": "Das entspricht einem Mehraufwand von rund 410.000 € pro Jahr. Im Budget ist das gedeckt."},
        {"from": "Walter Huber <walter@electric-inc.local>", "to": ["trent@electric-inc.local", "eve@electric-inc.local"], "date": "2026-02-06T11:30:00+01:00",
         "body": "Dann beschließen wir 3,8 % ab 01.04.2026. Peggy informiert die Mitarbeitenden Mitte März."}
      ]
    },
    {
      "thread_id": "m13-schweiz",
      "subject": "Strategie 2026: Markteintritt Schweiz",
      "messages": [
        {"from": "Walter Huber <walter@electric-inc.local>", "to": ["eve@electric-inc.local", "trent@electric-inc.local"], "date": "2026-01-22T08:30:00+01:00",
         "body": "Wir planen den Markteintritt in der Schweiz im 3. Quartal 2026. Vertriebspartner soll die Helvetic Energy AG in Zürich werden."},
        {"from": "Trent Hofer <trent@electric-inc.local>", "to": ["walter@electric-inc.local", "eve@electric-inc.local"], "date": "2026-01-23T10:00:00+01:00",
         "body": "Die Anfangsinvestition schätze ich auf 1,2 Mio. €, den Break-even nach etwa 24 Monaten."},
        {"from": "Eve Wagner <eve@electric-inc.local>", "to": ["walter@electric-inc.local", "trent@electric-inc.local"], "date": "2026-01-23T14:20:00+01:00",
         "body": "Ich bereite bis Ende März 2026 einen Vertriebsplan für die Schweiz vor."}
      ]
    },
    {
      "thread_id": "m14-techmart",
      "subject": "Kündigung Rahmenvertrag TechMart Inc.",
      "messages": [
        {"from": "Trent Hofer <trent@electric-inc.local>", "to": ["walter@electric-inc.local"], "date": "2026-02-26T15:00:00+01:00",
         "body": "Wegen wiederholter Lieferverzüge kündigen wir den Rahmenvertrag mit TechMart Inc. zum 30.06.2026."},
        {"from": "Walter Huber <walter@electric-inc.local>", "to": ["trent@electric-inc.local"], "date": "2026-02-26T16:10:00+01:00",
         "body": "Einverstanden. Büromöbel beziehen wir künftig über CloudSoft Corp."}
      ]
    },
    {
      "thread_id": "m15-q1",
      "subject": "Vorläufige Q1-Zahlen 2026",
      "messages": [
        {"from": "Trent Hofer <trent@electric-inc.local>", "to": ["walter@electric-inc.local", "eve@electric-inc.local"], "date": "2026-04-08T09:00:00+02:00",
         "body": "Die vorläufigen Q1-Zahlen 2026: Umsatz 31,4 Mio. €, EBIT-Marge 9,1 %."},
        {"from": "Walter Huber <walter@electric-inc.local>", "to": ["trent@electric-inc.local", "eve@electric-inc.local"], "date": "2026-04-08T10:30:00+02:00",
         "body": "Danke, das liegt 4 % über Plan. Bitte im Management-Meeting am 14.04.2026 präsentieren."}
      ]
    }
  ]
}
```

- [ ] **Step 6: Validate JSON**

Run: `for f in seed/fixtures/mail/*.json; do python3 -m json.tool "$f" >/dev/null && echo "ok $f"; done`
Expected: five `ok …` lines. (Commit happens in Task 4 together with the validation test.)

---

### Task 3: Chat fixtures

**Files:**
- Create: `seed/fixtures/chat/users.json`, `general.json`, `vertrieb.json`, `support.json`, `produktentwicklung.json`, `management.json`

Schema: `users.json` = list of `{"username", "first_name", "last_name", "email"}`. Channel file = `{"name", "display_name", "private": bool, "members": [usernames], "threads": [{"thread_key", "posts": [{"user", "message"}]}]}`. The seed posts each thread's first post as root, the rest as replies, in order, with `props = {"thread_key": ..., "post_index": i}`.

- [ ] **Step 1: Write `seed/fixtures/chat/users.json`**

```json
[
  {"username": "walter", "first_name": "Walter", "last_name": "Huber", "email": "walter@electric-inc.local"},
  {"username": "eve", "first_name": "Eve", "last_name": "Wagner", "email": "eve@electric-inc.local"},
  {"username": "trent", "first_name": "Trent", "last_name": "Hofer", "email": "trent@electric-inc.local"},
  {"username": "peggy", "first_name": "Peggy", "last_name": "Brunner", "email": "peggy@electric-inc.local"},
  {"username": "victor", "first_name": "Victor", "last_name": "Pichler", "email": "victor@electric-inc.local"},
  {"username": "mallory", "first_name": "Mallory", "last_name": "Fischer", "email": "mallory@electric-inc.local"},
  {"username": "lena", "first_name": "Lena", "last_name": "Moser", "email": "lena@electric-inc.local"}
]
```

- [ ] **Step 2: Write `seed/fixtures/chat/general.json`**

```json
{
  "name": "general",
  "display_name": "Allgemein",
  "private": false,
  "members": ["walter", "eve", "trent", "peggy", "victor", "mallory", "lena"],
  "threads": [
    {"thread_key": "g1-sommerfest", "posts": [
      {"user": "peggy", "message": "Save the Date: Unser Sommerfest findet am Freitag, 03.07.2026 ab 16:00 Uhr im Innenhof statt!"},
      {"user": "victor", "message": "Gibt es wieder Grillen?"},
      {"user": "peggy", "message": "Ja, es gibt ein Grillbuffet und eine vegetarische Station."},
      {"user": "mallory", "message": "Ich bin dabei!"}
    ]},
    {"thread_key": "g2-parkplatz", "posts": [
      {"user": "walter", "message": "Der Parkplatz Nord ist von 09.03. bis 13.03.2026 wegen Asphaltierungsarbeiten gesperrt."},
      {"user": "eve", "message": "Wo sollen wir in der Zeit parken?"},
      {"user": "walter", "message": "Bitte das Parkhaus am Bahnhof nutzen, die Kosten werden gegen Beleg erstattet."},
      {"user": "trent", "message": "Belege bitte bis Ende März bei mir einreichen."}
    ]},
    {"thread_key": "g3-erstehilfe", "posts": [
      {"user": "peggy", "message": "Am 22.04.2026 gibt es einen Erste-Hilfe-Kurs im Haus. Es gibt 8 Plätze, Anmeldung bei mir."},
      {"user": "lena", "message": "Ich würde gern teilnehmen."},
      {"user": "peggy", "message": "Du bist eingetragen, Lena."},
      {"user": "victor", "message": "Bitte mich auch eintragen."}
    ]},
    {"thread_key": "g4-wlan", "posts": [
      {"user": "victor", "message": "Das Gäste-WLAN heißt ab sofort EI-Guest, das Passwort bekommt ihr am Empfang."},
      {"user": "mallory", "message": "Gilt das alte Gäste-Netz noch?"},
      {"user": "victor", "message": "Das alte Gäste-WLAN wird am 31.03.2026 abgeschaltet."},
      {"user": "peggy", "message": "Ich informiere den Empfang."}
    ]}
  ]
}
```

- [ ] **Step 3: Write `seed/fixtures/chat/vertrieb.json`**

```json
{
  "name": "vertrieb",
  "display_name": "Vertrieb",
  "private": false,
  "members": ["walter", "eve", "trent", "victor", "mallory"],
  "threads": [
    {"thread_key": "v1-ziel-q2", "posts": [
      {"user": "eve", "message": "Unser Absatzziel für das EcoCharge Pro im 2. Quartal 2026 sind 1.500 Stück."},
      {"user": "trent", "message": "Im 1. Quartal 2026 lagen wir bei 1.180 Stück."},
      {"user": "eve", "message": "Mit der Bestellung der Stadtwerke und der Intersolar ist das machbar."},
      {"user": "walter", "message": "Ich drücke die Daumen."}
    ]},
    {"thread_key": "v2-preis", "posts": [
      {"user": "eve", "message": "Preisänderung: Der PowerVault Plus kostet ab 01.05.2026 6.790 € statt bisher 6.490 €."},
      {"user": "mallory", "message": "Gilt der neue Preis auch für bestehende Angebote?"},
      {"user": "eve", "message": "Nein, Angebote, die vor dem 01.05.2026 verschickt wurden, behalten den alten Preis."},
      {"user": "trent", "message": "Ich passe die Preisliste im ERP an."}
    ]},
    {"thread_key": "v3-crm", "posts": [
      {"user": "walter", "message": "Bitte alle Leads innerhalb von 48 Stunden im CRM erfassen."},
      {"user": "eve", "message": "Gilt das auch für Messekontakte?"},
      {"user": "walter", "message": "Ja, auch Messekontakte innerhalb von 48 Stunden."},
      {"user": "eve", "message": "Verstanden, ich gebe das ans Team weiter."}
    ]},
    {"thread_key": "v4-rabatt", "posts": [
      {"user": "eve", "message": "Zur Erinnerung: Rabatte über 10 % muss ich freigeben, Rabatte über 15 % die Geschäftsführung."},
      {"user": "trent", "message": "Gilt das auch für Software-Lizenzen von GridSync Analytics?"},
      {"user": "eve", "message": "Bei GridSync-Lizenzen liegt die Grenze für meine Freigabe bei 20 %."},
      {"user": "trent", "message": "Danke für die Klarstellung."}
    ]}
  ]
}
```

- [ ] **Step 4: Write `seed/fixtures/chat/support.json`**

```json
{
  "name": "support",
  "display_name": "Support",
  "private": false,
  "members": ["walter", "eve", "victor", "mallory", "lena"],
  "threads": [
    {"thread_key": "s1-firmware", "posts": [
      {"user": "mallory", "message": "Bekanntes Problem: Firmware 2.4 des EcoCharge Pro verursacht Ladeabbrüche. Workaround: V2G in der App deaktivieren."},
      {"user": "victor", "message": "Der Hotfix 2.4.1 ist für den 10.03.2026 geplant."},
      {"user": "eve", "message": "Soll ich die betroffenen Kunden proaktiv informieren?"},
      {"user": "mallory", "message": "Ja bitte, die Liste liegt im Ticketsystem unter dem Tag FW24."}
    ]},
    {"thread_key": "s2-ersatzteile", "posts": [
      {"user": "mallory", "message": "Ersatzteile für den PowerVault Plus liegen im Lager Hall in Tirol, Lieferzeit 3 Werktage."},
      {"user": "victor", "message": "Auch die Wechselrichter-Module?"},
      {"user": "mallory", "message": "Wechselrichter-Module kommen direkt vom Hersteller, Lieferzeit 10 Werktage."},
      {"user": "eve", "message": "Gut zu wissen für Kundengespräche."}
    ]},
    {"thread_key": "s3-rufbereitschaft", "posts": [
      {"user": "mallory", "message": "Rufbereitschaft am Wochenende: KW 14 Mallory, KW 15 Victor, ab KW 16 im Wechsel mit Lena."},
      {"user": "victor", "message": "Passt für mich."},
      {"user": "lena", "message": "Ich bin ab KW 16 dabei."},
      {"user": "mallory", "message": "Die Rufbereitschaftsnummer ist +43 512 123456-77."}
    ]},
    {"thread_key": "s4-reset", "posts": [
      {"user": "mallory", "message": "Wissensartikel: Ein EcoCharge Pro wird zurückgesetzt, indem man die Reset-Taste an der Unterseite 10 Sekunden gedrückt hält."},
      {"user": "lena", "message": "Gehen dabei die Einstellungen verloren?"},
      {"user": "mallory", "message": "Ja, danach muss die Wallbox neu mit der App gekoppelt werden."},
      {"user": "victor", "message": "Die Ladehistorie bleibt im Kundenkonto erhalten."}
    ]}
  ]
}
```

- [ ] **Step 5: Write `seed/fixtures/chat/produktentwicklung.json`**

```json
{
  "name": "produktentwicklung",
  "display_name": "Produktentwicklung",
  "private": false,
  "members": ["walter", "eve", "trent", "victor", "mallory"],
  "threads": [
    {"thread_key": "p1-release", "posts": [
      {"user": "victor", "message": "Release-Termin für das EcoCharge Pro 2: 15.04.2026."},
      {"user": "eve", "message": "Können wir den Termin schon Kunden kommunizieren?"},
      {"user": "victor", "message": "Bitte erst nach dem Code-Freeze am 01.04.2026."},
      {"user": "walter", "message": "Einverstanden."}
    ]},
    {"thread_key": "p2-api", "posts": [
      {"user": "victor", "message": "Die GridSync API v3 ist live. Neues Rate-Limit: 600 Requests pro Minute pro API-Key."},
      {"user": "mallory", "message": "Was passiert bei Überschreitung?"},
      {"user": "victor", "message": "Die API antwortet mit HTTP 429, nach 60 Sekunden ist der Zugriff wieder frei."},
      {"user": "eve", "message": "Ich nehme das in die Kundendokumentation auf."}
    ]},
    {"thread_key": "p3-kapazitaet", "posts": [
      {"user": "victor", "message": "Die nächste Generation des PowerVault Plus hat 13,5 kWh Kapazität statt bisher 10 kWh."},
      {"user": "eve", "message": "Ab wann ist sie verfügbar?"},
      {"user": "victor", "message": "Serienstart ist im September 2026."},
      {"user": "trent", "message": "Der Preis wird gerade kalkuliert."}
    ]},
    {"thread_key": "p4-feldtest", "posts": [
      {"user": "victor", "message": "Für das EcoCharge Pro 2 laufen ab 16.03.2026 Feldtests bei 25 Testkunden."},
      {"user": "mallory", "message": "Wer betreut die Testkunden?"},
      {"user": "victor", "message": "Mallory und ich teilen uns die Betreuung."},
      {"user": "walter", "message": "Bitte wöchentlich kurz berichten."}
    ]}
  ]
}
```

- [ ] **Step 6: Write `seed/fixtures/chat/management.json`** (private, manager-only)

```json
{
  "name": "management",
  "display_name": "Management",
  "private": true,
  "members": ["walter", "eve", "trent"],
  "threads": [
    {"thread_key": "x1-bonus", "posts": [
      {"user": "walter", "message": "Der Bonuspool für 2026 beträgt 250.000 €."},
      {"user": "trent", "message": "Verteilung wie im Vorjahr: 60 % nach Unternehmenserfolg, 40 % nach individuellen Zielen."},
      {"user": "eve", "message": "Einverstanden."},
      {"user": "walter", "message": "Dann so beschlossen."}
    ]},
    {"thread_key": "x2-stellen", "posts": [
      {"user": "walter", "message": "Für 2026 sind 4 neue Stellen genehmigt: 2 im Support, 1 in der Entwicklung, 1 im Vertrieb."},
      {"user": "eve", "message": "Die Vertriebsstelle soll für die Schweiz zuständig sein."},
      {"user": "trent", "message": "Das Budget ist eingeplant."},
      {"user": "walter", "message": "Peggy startet die Ausschreibungen im April 2026."}
    ]},
    {"thread_key": "x3-wien", "posts": [
      {"user": "walter", "message": "Wir eröffnen ein Büro in Wien, der Mietvertrag beginnt am 01.09.2026."},
      {"user": "trent", "message": "Die Miete beträgt 4.200 € pro Monat."},
      {"user": "eve", "message": "Von dort betreuen wir Ostösterreich."},
      {"user": "walter", "message": "Die Standortleitung übernimmt vorerst Eve."}
    ]},
    {"thread_key": "x4-solartec", "posts": [
      {"user": "walter", "message": "Vertraulich: Wir prüfen die Übernahme der SolarTec Tirol GmbH, Kaufpreis-Indikation 4,5 Mio. €."},
      {"user": "trent", "message": "Die Due Diligence soll bis 30.06.2026 abgeschlossen sein."},
      {"user": "eve", "message": "Das würde unser Photovoltaik-Angebot stark erweitern."},
      {"user": "walter", "message": "Bitte absolute Vertraulichkeit."}
    ]}
  ]
}
```

- [ ] **Step 7: Validate JSON**

Run: `for f in seed/fixtures/chat/*.json; do python3 -m json.tool "$f" >/dev/null && echo "ok $f"; done`
Expected: six `ok …` lines.

---

### Task 4: Scenarios, FACTS.md and fixture validation

**Files:**
- Create: `seed/fixtures/scenarios/scenarios.json`, `seed/fixtures/FACTS.md`, `tests/seed/test_fixtures.py`

- [ ] **Step 1: Write `seed/fixtures/scenarios/scenarios.json`**

```json
[
  {
    "name": "pdf-update",
    "kind": "pdf",
    "target": "documents/Homeoffice_Richtlinie.pdf",
    "apply_version": 2,
    "revert_version": 1
  },
  {
    "name": "mail-correction",
    "kind": "mail",
    "folder": "INBOX",
    "thread_id": "m01-betriebsausflug",
    "message": {
      "from": "Peggy Brunner <peggy@electric-inc.local>",
      "to": ["alle@electric-inc.local"],
      "date": "2026-03-02T09:00:00+01:00",
      "body": "Korrektur: Der Betriebsausflug wird wegen einer Terminkollision auf Freitag, 19.06.2026 verschoben. Bus, Ziel und Ablauf bleiben gleich, die Anmeldefrist bleibt der 15.05.2026."
    }
  },
  {
    "name": "chat-edit",
    "kind": "chat_edit",
    "channel": "produktentwicklung",
    "thread_key": "p1-release",
    "post_index": 0,
    "message": "Release-Termin für das EcoCharge Pro 2: 29.04.2026 (verschoben vom 15.04.2026)."
  }
]
```

- [ ] **Step 2: Write `seed/fixtures/FACTS.md`**

````markdown
# Fact catalogue — synthetic Electric Inc. sources

Contract for the M8 test-set author. Every fact below exists in exactly the listed source.
`Rollen` = roles allowed by `sources.yaml` (M = manager, U = user). `source_id`s are stable across re-seeding.

## Mail (IMAP, GreenMail mailbox `wissen@electric-inc.local`)

| ID | Fakt | source_id | Rollen |
|---|---|---|---|
| F-M01 | Betriebsausflug 2026 am Fr 12.06.2026 zum Achensee (Schifffahrt + Mittagessen); Anmeldung bis 15.05.2026 bei Peggy | `mail:INBOX/m01-betriebsausflug` | M, U |
| F-M02 | Bus zum Betriebsausflug: Abfahrt 8:00 Uhr Parkplatz Nord, Rückkehr ca. 18:00, Kosten trägt Electric Inc. | `mail:INBOX/m01-betriebsausflug` | M, U |
| F-M03 | Küche 2. OG: Reinigungsplan, jede Abteilung eine Woche, Wechsel montags; Support beginnt ab 19.01.2026 | `mail:INBOX/m02-kueche` | M, U |
| F-M04 | VPN-Wartung Sa 21.03.2026, 18–22 Uhr; Ticketsystem ebenfalls offline; Notfall-Hotline +43 512 123456-99 | `mail:INBOX/m03-wartung` | M, U |
| F-M05 | Angebot Stadtwerke Innsbruck: 40 EcoCharge Pro, Listenpreis 1.290 €, 12 % Rabatt, gesamt 45.408 €, verschickt 03.02.2026, Entscheidung bis 28.02.2026 | `mail:Vertrieb/m04-stadtwerke` | M, U |
| F-M06 | Bei 12 % Rabatt 31 % Deckungsbeitrag; mehr als 15 % Rabatt nicht geben (Trent) | `mail:Vertrieb/m04-stadtwerke` | M, U |
| F-M07 | Intersolar Europe 2026: 23.–25.06.2026 München, Stand B4.210; Victor 23./24.06. mit PowerVault-Plus-Demo, Trent 25.06.; Standbudget 18.000 € | `mail:Vertrieb/m05-intersolar` | M, U |
| F-M08 | Alpenhotel Seefeld: PowerVault Plus zwei Wochen zu spät geliefert; Gutschrift 300 € angenommen, Fall abgeschlossen (23.02.2026) | `mail:Vertrieb/m06-alpenhotel` | M, U |
| F-M09 | Firmware 2.4 EcoCharge Pro: Ladeabbrüche nach ~20 min, Ursache V2G-Modul, Hotfix 2.4.1 am 10.03.2026, Workaround V2G in App deaktivieren | `mail:Support/m07-firmware` | M, U |
| F-M10 | GridSync-Login-Ausfall 02.02.2026: SSO-Zertifikat abgelaufen, erneuert, neues gültig bis 01.02.2027 | `mail:Support/m08-gridsync-login` | M, U |
| F-M11 | Eskalation: Prio-1 in 2 Stunden, Prio-2 in 8 Stunden, Prio-3 in 3 Werktagen; Prio-1 zusätzlich telefonisch an Entwicklung | `mail:Support/m09-eskalation` | M, U |
| F-M12 | Lena Moser startet 01.04.2026 als Support-Technikerin, Buddy Mallory Fischer | `mail:HR/m10-lena` | M, U |
| F-M13 | Homeoffice: bis zu 2 Tage/Woche nach Absprache; gilt anteilig für Teilzeitkräfte | `mail:HR/m11-homeoffice` | M, U |
| F-M14 | Gehaltsrunde 2026: +3,8 % ab 01.04.2026, Mehraufwand ~410.000 €/Jahr, Info an Mitarbeitende Mitte März | `mail:Management/m12-gehaltsrunde` | **M** |
| F-M15 | Markteintritt Schweiz Q3 2026, Partner Helvetic Energy AG (Zürich), Investition 1,2 Mio. €, Break-even ~24 Monate | `mail:Management/m13-schweiz` | **M** |
| F-M16 | Rahmenvertrag TechMart Inc. gekündigt zum 30.06.2026 (Lieferverzüge); Büromöbel künftig über CloudSoft Corp. | `mail:Management/m14-techmart` | **M** |
| F-M17 | Vorläufige Q1-Zahlen 2026: Umsatz 31,4 Mio. €, EBIT-Marge 9,1 %, 4 % über Plan; Präsentation 14.04.2026 | `mail:Management/m15-q1` | **M** |

## Chat (Mattermost team `electric-inc`)

| ID | Fakt | source_id | Rollen |
|---|---|---|---|
| F-C01 | Sommerfest Fr 03.07.2026 ab 16:00 im Innenhof, Grillbuffet + vegetarische Station | `chat:general/g1-sommerfest` | M, U |
| F-C02 | Parkplatz Nord 09.–13.03.2026 gesperrt; Parkhaus am Bahnhof, Kosten gegen Beleg (bis Ende März bei Trent) | `chat:general/g2-parkplatz` | M, U |
| F-C03 | Erste-Hilfe-Kurs 22.04.2026, 8 Plätze, Anmeldung bei Peggy | `chat:general/g3-erstehilfe` | M, U |
| F-C04 | Gäste-WLAN heißt EI-Guest, Passwort am Empfang; altes Gäste-WLAN wird 31.03.2026 abgeschaltet | `chat:general/g4-wlan` | M, U |
| F-C05 | Absatzziel EcoCharge Pro Q2 2026: 1.500 Stück; Q1 2026: 1.180 Stück | `chat:vertrieb/v1-ziel-q2` | M, U |
| F-C06 | PowerVault Plus ab 01.05.2026 6.790 € statt 6.490 €; ältere Angebote behalten alten Preis | `chat:vertrieb/v2-preis` | M, U |
| F-C07 | Leads (auch Messekontakte) innerhalb 48 Stunden ins CRM | `chat:vertrieb/v3-crm` | M, U |
| F-C08 | Rabattfreigabe: >10 % Eve, >15 % Geschäftsführung; GridSync-Lizenzen Grenze 20 % | `chat:vertrieb/v4-rabatt` | M, U |
| F-C09 | Firmware-2.4-Problem: Kundenliste im Ticketsystem unter Tag FW24 | `chat:support/s1-firmware` | M, U |
| F-C10 | PowerVault-Ersatzteile im Lager Hall in Tirol, 3 Werktage; Wechselrichter-Module vom Hersteller, 10 Werktage | `chat:support/s2-ersatzteile` | M, U |
| F-C11 | Rufbereitschaft: KW 14 Mallory, KW 15 Victor, ab KW 16 Wechsel mit Lena; Nummer +43 512 123456-77 | `chat:support/s3-rufbereitschaft` | M, U |
| F-C12 | EcoCharge-Pro-Reset: Reset-Taste an der Unterseite 10 Sekunden; danach neu mit App koppeln; Ladehistorie bleibt erhalten | `chat:support/s4-reset` | M, U |
| F-C13 | Release EcoCharge Pro 2 am 15.04.2026; Kommunikation erst nach Code-Freeze 01.04.2026 | `chat:produktentwicklung/p1-release` | M, U |
| F-C14 | GridSync API v3: Rate-Limit 600 Requests/Minute/API-Key; bei Überschreitung HTTP 429, nach 60 s wieder frei | `chat:produktentwicklung/p2-api` | M, U |
| F-C15 | Nächste PowerVault-Plus-Generation 13,5 kWh (statt 10 kWh), Serienstart September 2026 | `chat:produktentwicklung/p3-kapazitaet` | M, U |
| F-C16 | Feldtests EcoCharge Pro 2 ab 16.03.2026 bei 25 Testkunden, Betreuung Victor + Mallory | `chat:produktentwicklung/p4-feldtest` | M, U |
| F-C17 | Bonuspool 2026: 250.000 €, Verteilung 60 % Unternehmenserfolg / 40 % individuelle Ziele | `chat:management/x1-bonus` | **M** |
| F-C18 | 4 neue Stellen 2026: 2 Support, 1 Entwicklung, 1 Vertrieb (Schweiz); Ausschreibung ab April | `chat:management/x2-stellen` | **M** |
| F-C19 | Büro Wien ab 01.09.2026, Miete 4.200 €/Monat, Standortleitung vorerst Eve | `chat:management/x3-wien` | **M** |
| F-C20 | Übernahmeprüfung SolarTec Tirol GmbH, Kaufpreis-Indikation 4,5 Mio. €, Due Diligence bis 30.06.2026 | `chat:management/x4-solartec` | **M** |

## Documents (`data/documents/`)

| ID | Fakt | source_id | Rollen |
|---|---|---|---|
| F-D01 | Homeoffice-Richtlinie v1: bis zu 2 Homeoffice-Tage/Woche, Kernzeit 9–15 Uhr, Pauschale 25 €/Monat, VPN-Pflicht | `file:Homeoffice_Richtlinie.pdf` | M, U |
| F-D02 | Full-time employees accrue 20 days of paid annual leave per year (1.67 days/month) | `file:HRPolicies_ElectricInc.pdf` | M, U |
| F-D03 | FY2025 revenue €120 million (+15 % YoY), gross margin 42 % | `file:Report_25.pdf` | **M** |
| F-D04 | EcoCharge Pro launched April 2025; other 2025 launches: GridSync Analytics, PowerVault Plus | `file:New_Products.pdf` | M, U |
| F-D05 | First day: reception by 9:00 AM for ID badge and access card | `file:Electric_Inc_Onboarding.pdf` | M, U |

Further PDF facts: read the PDFs directly (`pdftotext data/documents/<file> -`). `Electric_Inc_Time_System.pdf` begins with the same text as the Onboarding PDF (duplicate in the source data) — avoid questions whose only answer is that shared text, or list both files as expected sources.

## Structured data (`data/structured/`)

| source_id | Inhalt | Rollen |
|---|---|---|
| `csv:retail_sales_dataset.csv` | 1000 retail transactions 2023 (Transaction ID, Date, Customer ID, Gender, Age, Product Category, Quantity, Price per Unit, Total Amount) | M, U |
| `csv:spend_analysis_dataset.csv` | 500 purchasing transactions 2024 (TransactionID, ItemName, Category, Quantity, UnitPrice, TotalCost, PurchaseDate, Supplier, Buyer) | **M** |
| `sql:staff` | 5 Mitarbeitende (Eve/Sales Manager, Mallory/Support Technician, Trent/Finance Analyst, Peggy/HR Clerk, Victor/Development Engineer) | **M** |
| `sql:customers` | 3 Kunden (Alice AT 30, Bob DE 25, Chun US 35) | M, U |
| `sql:product_sales` | 99 Zeilen: Monatsabsatz 2025 je Produkt (EcoCharge Pro ab 2025-04, GridSync Analytics, PowerVault Plus) und Region (Tirol, Wien, Bayern) mit `units`, `revenue_eur` | M, U |

Reference answers for aggregation questions are computed with SQL/pandas at test-set creation time and written into the test set, e.g.
`sqlite3 data/structured/electronic_inc.db "select sum(units) from product_sales where product='PowerVault Plus' and region='Tirol'"` or
`uv run python -c "import pandas as pd; print(pd.read_csv('data/structured/retail_sales_dataset.csv').groupby('Product Category')['Total Amount'].sum())"`.

## Change scenarios (`python -m seed.scenarios apply|revert <name>`)

| Scenario | Before (seeded state) | After `apply` | source_id |
|---|---|---|---|
| `pdf-update` | F-D01: 2 Homeoffice-Tage/Woche, Pauschale 25 €, Version 1.0 ab 01.01.2026 | 3 Homeoffice-Tage/Woche, Pauschale 30 €, Version 2.0 ab 01.03.2026 | `file:Homeoffice_Richtlinie.pdf` |
| `mail-correction` | F-M01: Betriebsausflug 12.06.2026 | Betriebsausflug verschoben auf Fr 19.06.2026 (Bus, Ziel, Anmeldefrist 15.05.2026 unverändert) | `mail:INBOX/m01-betriebsausflug` |
| `chat-edit` | F-C13: Release EcoCharge Pro 2 am 15.04.2026 | Release am 29.04.2026 (verschoben vom 15.04.2026) | `chat:produktentwicklung/p1-release` |

Note: the Homeoffice mail (F-M13) keeps saying "2 Tage" after `pdf-update` — a deliberate contradiction for reflector/"widersprüchliche Daten" test questions.
````

- [ ] **Step 3: Write the validation test** `tests/seed/test_fixtures.py`

```python
import json
from pathlib import Path

FIX = Path(__file__).resolve().parents[2] / "seed" / "fixtures"


def _mail():
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted((FIX / "mail").glob("*.json"))]


def _channels():
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted((FIX / "chat").glob("*.json"))
            if p.name != "users.json"]


def test_mail_counts_and_schema():
    files = _mail()
    assert {f["folder"] for f in files} == {"INBOX", "Vertrieb", "Support", "HR", "Management"}
    threads = [t for f in files for t in f["threads"]]
    assert len(threads) == 15
    assert sum(len(t["messages"]) for t in threads) == 39
    for t in threads:
        for m in t["messages"]:
            assert set(m) == {"from", "to", "date", "body"} and m["body"].strip()


def test_chat_counts_and_users():
    users = {u["username"] for u in json.loads((FIX / "chat" / "users.json").read_text(encoding="utf-8"))}
    channels = _channels()
    assert {c["name"] for c in channels} == {"general", "vertrieb", "support", "produktentwicklung", "management"}
    threads = [t for c in channels for t in c["threads"]]
    assert len(threads) == 20
    assert sum(len(t["posts"]) for t in threads) == 80
    for c in channels:
        assert set(c["members"]) <= users
        for t in c["threads"]:
            assert {p["user"] for p in t["posts"]} <= set(c["members"])
    assert [c for c in channels if c["name"] == "management"][0]["private"] is True


def test_every_thread_is_in_facts():
    facts = (FIX / "FACTS.md").read_text(encoding="utf-8")
    for f in _mail():
        for t in f["threads"]:
            assert f"mail:{f['folder']}/{t['thread_id']}" in facts
    for c in _channels():
        for t in c["threads"]:
            assert f"chat:{c['name']}/{t['thread_key']}" in facts


def test_scenarios_reference_existing_fixtures():
    scenarios = {s["name"]: s for s in json.loads((FIX / "scenarios" / "scenarios.json").read_text(encoding="utf-8"))}
    assert set(scenarios) == {"pdf-update", "mail-correction", "chat-edit"}
    mail_ids = {t["thread_id"] for f in _mail() for t in f["threads"]}
    assert scenarios["mail-correction"]["thread_id"] in mail_ids
    chat_keys = {t["thread_key"] for c in _channels() for t in c["threads"]}
    assert scenarios["chat-edit"]["thread_key"] in chat_keys
```

- [ ] **Step 4: Run**

Run: `uv run pytest tests/seed/test_fixtures.py -q`
Expected: `4 passed`.

- [ ] **Step 5: Commit**

```bash
git add seed/fixtures tests/seed/test_fixtures.py
git commit -m "feat(seed): synthetic mail/chat fixtures, change scenarios and fact catalogue

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: IMAP connector — parsing and threading

**Files:**
- Create: `app/kmu_rag/connectors/imap.py`, `tests/connectors/test_imap.py`

- [ ] **Step 1: Write the failing test** `tests/connectors/test_imap.py`

```python
from kmu_rag.access import AccessPolicy
from kmu_rag.connectors.imap import build_threads, parse_message, thread_item


def _raw(mid, subject, body, date, in_reply_to=None, refs=None, sender="Eve Wagner <eve@electric-inc.local>"):
    lines = [f"Message-ID: {mid}", f"Subject: {subject}", f"From: {sender}",
             "To: trent@electric-inc.local", f"Date: {date}", "Content-Type: text/plain; charset=utf-8"]
    if in_reply_to:
        lines.append(f"In-Reply-To: {in_reply_to}")
    if refs:
        lines.append(f"References: {refs}")
    return ("\r\n".join(lines) + "\r\n\r\n" + body).encode("utf-8")


def _mails():
    a = parse_message(_raw("<t1@x>", "Angebot", "Erste Mail", "Tue, 27 Jan 2026 11:10:00 +0100"), "11", "Vertrieb")
    b = parse_message(_raw("<t1.2@x>", "Re: Angebot", "Antwort\n> Erste Mail", "Tue, 27 Jan 2026 15:42:00 +0100",
                           in_reply_to="<t1@x>", refs="<t1@x>"), "12", "Vertrieb")
    c = parse_message(_raw("<t1.3@x>", "Re: Angebot", "Dritte", "Tue, 03 Feb 2026 16:05:00 +0100",
                           in_reply_to="<t1.2@x>", refs="<t1@x> <t1.2@x>"), "13", "Vertrieb")
    d = parse_message(_raw("<other@x>", "Anderes Thema", "Solo", "Mon, 02 Feb 2026 08:00:00 +0100"), "14", "Vertrieb")
    return [c, a, d, b]  # deliberately shuffled


def test_parse_strips_quotes():
    b = _mails()[3]
    assert b.body == "Antwort" and b.in_reply_to == "<t1@x>" and b.references == ["<t1@x>"]


def test_build_threads_groups_by_references():
    threads = build_threads(_mails())
    assert [[m.uid for m in t] for t in threads] == [["11", "12", "13"], ["14"]]


def test_thread_item_fields():
    thread = build_threads(_mails())[0]
    policy = AccessPolicy(rules=[("mail:Management/*", ["manager"])])
    item = thread_item(thread, policy, "http://localhost:8081")
    assert item.source_id == "mail:Vertrieb/t1"
    assert item.type == "mail" and item.title == "Angebot"
    assert item.access_roles == ["manager", "user"]
    assert item.url == "http://localhost:8081/?_task=mail&_mbox=Vertrieb&_uid=11&_action=show"
    assert "Betreff: Angebot" in item.text and "--- Nachricht 3 ---" in item.text and "Dritte" in item.text
    assert item.metadata["folder"] == "Vertrieb" and item.metadata["messages"] == 3
    assert len(item.content_hash) == 64


def test_manager_folder_roles():
    m = parse_message(_raw("<g@x>", "Gehalt", "Geheim", "Thu, 05 Feb 2026 17:00:00 +0100"), "1", "Management")
    item = thread_item([m], AccessPolicy(rules=[("mail:Management/*", ["manager"])]), "http://rc")
    assert item.source_id == "mail:Management/g" and item.access_roles == ["manager"]
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/connectors/test_imap.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'kmu_rag.connectors.imap'`.

- [ ] **Step 3: Implement** `app/kmu_rag/connectors/imap.py`

```python
"""IMAP mail connector (GreenMail locally, any IMAP server in a company)."""
from __future__ import annotations

import email
import email.policy
import imaplib
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from email.utils import parsedate_to_datetime

from kmu_rag.access import AccessPolicy
from kmu_rag.settings import Settings
from kmu_rag.types import SourceItem

log = logging.getLogger(__name__)
_LIST_RE = re.compile(r'\((?P<flags>[^)]*)\) "(?P<delim>[^"]*)" (?P<name>.+)')


@dataclass
class ParsedMail:
    uid: str
    folder: str
    message_id: str
    in_reply_to: str | None
    references: list[str] = field(default_factory=list)
    subject: str = ""
    sender: str = ""
    to: str = ""
    date: datetime | None = None
    body: str = ""


def _clean_body(text: str) -> str:
    lines = [ln for ln in text.replace("\r\n", "\n").split("\n") if not ln.lstrip().startswith(">")]
    return "\n".join(lines).strip()


def _strip_html(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def parse_message(raw: bytes, uid: str, folder: str) -> ParsedMail:
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    part = msg.get_body(preferencelist=("plain", "html"))
    content = part.get_content() if part is not None else ""
    if part is not None and part.get_content_type() == "text/html":
        content = _strip_html(content)
    try:
        date = parsedate_to_datetime(msg["Date"]) if msg["Date"] else None
    except (TypeError, ValueError):
        date = None
    return ParsedMail(
        uid=str(uid),
        folder=folder,
        message_id=str(msg["Message-ID"] or f"<uid-{uid}@{folder}>").strip(),
        in_reply_to=str(msg["In-Reply-To"]).strip() if msg["In-Reply-To"] else None,
        references=str(msg["References"]).split() if msg["References"] else [],
        subject=str(msg["Subject"] or "(ohne Betreff)"),
        sender=str(msg["From"] or ""),
        to=str(msg["To"] or ""),
        date=date,
        body=_clean_body(content),
    )


def build_threads(mails: list[ParsedMail]) -> list[list[ParsedMail]]:
    by_id = {m.message_id: m for m in mails}
    parent: dict[str, str] = {}
    for m in mails:
        candidates = ([m.in_reply_to] if m.in_reply_to else []) + list(reversed(m.references))
        for c in candidates:
            if c in by_id and c != m.message_id:
                parent[m.message_id] = c
                break

    def root(mid: str) -> str:
        seen = set()
        while mid in parent and mid not in seen:
            seen.add(mid)
            mid = parent[mid]
        return mid

    groups: dict[str, list[ParsedMail]] = {}
    for m in mails:
        groups.setdefault(root(m.message_id), []).append(m)
    key = lambda m: (m.date.timestamp() if m.date else 0.0, m.uid)  # noqa: E731
    threads = [sorted(g, key=key) for g in groups.values()]
    return sorted(threads, key=lambda t: key(t[0]))


def _thread_id(message_id: str) -> str:
    local = message_id.strip("<>").split("@")[0]
    return re.sub(r"[^A-Za-z0-9._-]", "_", local) or "thread"


def _fmt(d: datetime | None) -> str:
    return d.strftime("%d.%m.%Y %H:%M") if d else "unbekannt"


def thread_item(thread: list[ParsedMail], policy: AccessPolicy, roundcube_url: str) -> SourceItem:
    root = thread[0]
    source_id = f"mail:{root.folder}/{_thread_id(root.message_id)}"
    participants = sorted({m.sender for m in thread if m.sender})
    lines = [f"Betreff: {root.subject}", f"Ordner: {root.folder}", f"Teilnehmende: {', '.join(participants)}", ""]
    for i, m in enumerate(thread, 1):
        lines += [f"--- Nachricht {i} ---", f"Von: {m.sender}", f"Datum: {_fmt(m.date)}", m.body, ""]
    return SourceItem(
        source_id=source_id,
        type="mail",
        title=root.subject,
        text="\n".join(lines).strip(),
        access_roles=policy.roles_for(source_id),
        url=f"{roundcube_url}/?_task=mail&_mbox={root.folder}&_uid={root.uid}&_action=show",
        metadata={"folder": root.folder, "messages": len(thread), "participants": participants,
                  "date_first": _fmt(root.date), "date_last": _fmt(thread[-1].date), "uid": root.uid},
    ).with_hash()
```

- [ ] **Step 4: Run to verify it passes**

Run: `uv run pytest tests/connectors/test_imap.py -q`
Expected: `4 passed`.

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/connectors/imap.py tests/connectors/test_imap.py
git commit -m "feat: IMAP mail parsing and thread reconstruction

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: IMAP connector — fetching

**Files:**
- Modify: `app/kmu_rag/connectors/imap.py` (append class)
- Modify: `tests/connectors/test_imap.py` (append tests)

- [ ] **Step 1: Append the failing tests** to `tests/connectors/test_imap.py`

```python
from kmu_rag.connectors import imap as imap_mod
from kmu_rag.settings import get_settings


class FakeIMAP:
    def __init__(self, host, port):
        self.selected = None
        self.boxes = {
            "INBOX": {"1": _raw("<a@x>", "Hallo", "Text A", "Mon, 12 Jan 2026 08:30:00 +0100")},
            "Management": {"5": _raw("<m@x>", "Gehalt", "Geheim", "Thu, 05 Feb 2026 17:00:00 +0100")},
        }

    def login(self, user, password):
        return "OK", [b"logged in"]

    def list(self):
        return "OK", [b'(\\HasNoChildren) "." "INBOX"', b'(\\HasNoChildren) "." "Management"',
                      b'(\\Noselect \\HasChildren) "." "Archiv"']

    def select(self, box, readonly=False):
        self.selected = box.strip('"')
        return "OK", [str(len(self.boxes[self.selected])).encode()]

    def uid(self, command, *args):
        box = self.boxes[self.selected]
        if command == "search":
            return "OK", [" ".join(box).encode()]
        uid = args[0]
        return "OK", [(f"{uid} (UID {uid} RFC822 {{100}}".encode(), box[uid]), b")"]

    def logout(self):
        return "BYE", []


def test_imap_connector_fetch(monkeypatch):
    monkeypatch.setattr(imap_mod.imaplib, "IMAP4", FakeIMAP)
    conn = imap_mod.ImapConnector(get_settings(), AccessPolicy(rules=[("mail:Management/*", ["manager"])]))
    items = {i.source_id: i for i in conn.fetch()}
    assert set(items) == {"mail:INBOX/a", "mail:Management/m"}
    assert items["mail:Management/m"].access_roles == ["manager"]
    assert conn.last_ok and conn.prefix == "mail:"


def test_imap_unreachable(monkeypatch):
    def boom(host, port):
        raise ConnectionRefusedError("no server")

    monkeypatch.setattr(imap_mod.imaplib, "IMAP4", boom)
    conn = imap_mod.ImapConnector(get_settings(), AccessPolicy())
    assert conn.fetch() == [] and conn.last_ok is False
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/connectors/test_imap.py -q`
Expected: FAIL — `AttributeError: module 'kmu_rag.connectors.imap' has no attribute 'ImapConnector'`.

- [ ] **Step 3: Append to** `app/kmu_rag/connectors/imap.py`

```python
def _folders(conn) -> list[str]:
    typ, data = conn.list()
    names = []
    for raw in data or []:
        line = raw.decode() if isinstance(raw, bytes) else str(raw)
        m = _LIST_RE.match(line)
        if not m or "\\Noselect" in m.group("flags"):
            continue
        names.append(m.group("name").strip().strip('"'))
    return names


class ImapConnector:
    name = "imap"
    prefix = "mail:"

    def __init__(self, settings: Settings, policy: AccessPolicy):
        self.settings = settings
        self.policy = policy
        self.last_ok = True

    def fetch(self) -> list[SourceItem]:
        s = self.settings
        try:
            conn = imaplib.IMAP4(s.imap_host, s.imap_port)
            conn.login(s.imap_user, s.imap_password)
            items: list[SourceItem] = []
            for folder in _folders(conn):
                conn.select(f'"{folder}"', readonly=True)
                typ, data = conn.uid("search", None, "ALL")
                uids = (data[0] or b"").split() if data else []
                mails = []
                for uid in uids:
                    uid = uid.decode() if isinstance(uid, bytes) else uid
                    typ, msg_data = conn.uid("fetch", uid, "(RFC822)")
                    raw = next((part[1] for part in msg_data if isinstance(part, tuple)), None)
                    if raw:
                        mails.append(parse_message(raw, uid, folder))
                items += [thread_item(t, self.policy, s.roundcube_url) for t in build_threads(mails)]
            conn.logout()
            self.last_ok = True
            return items
        except Exception as exc:
            log.warning("IMAP not reachable at %s:%s (%s) - keeping indexed mails", s.imap_host, s.imap_port, exc)
            self.last_ok = False
            return []
```

- [ ] **Step 4: Run to verify it passes**

Run: `uv run pytest tests/connectors/test_imap.py -q`
Expected: `6 passed`.

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/connectors/imap.py tests/connectors/test_imap.py
git commit -m "feat: IMAP connector fetching all folders

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: Mattermost connector

**Files:**
- Create: `app/kmu_rag/connectors/mattermost.py`, `tests/connectors/test_mattermost.py`

- [ ] **Step 1: Write the failing test** `tests/connectors/test_mattermost.py`

```python
from kmu_rag.access import AccessPolicy
from kmu_rag.connectors import mattermost as mm
from kmu_rag.settings import get_settings

CHANNEL = {"id": "ch1", "name": "produktentwicklung", "display_name": "Produktentwicklung", "type": "O"}
POSTS = {
    "order": ["p3", "p2", "p1", "sys"],
    "posts": {
        "sys": {"id": "sys", "root_id": "", "user_id": "u0", "message": "victor joined", "type": "system_join_channel",
                "create_at": 1, "update_at": 1, "props": {}},
        "p1": {"id": "p1", "root_id": "", "user_id": "u1", "message": "Release-Termin: 15.04.2026.", "type": "",
               "create_at": 1772000000000, "update_at": 1772000000000, "props": {"thread_key": "p1-release", "post_index": 0}},
        "p2": {"id": "p2", "root_id": "p1", "user_id": "u2", "message": "Schon kommunizieren?", "type": "",
               "create_at": 1772000100000, "update_at": 1772000100000, "props": {}},
        "p3": {"id": "p3", "root_id": "", "user_id": "u2", "message": "Ohne Thread-Key", "type": "",
               "create_at": 1772000200000, "update_at": 1772000200000, "props": {}},
    },
}
USERS = {"u1": "Victor Pichler", "u2": "Eve Wagner"}


def test_threads_from_posts():
    items = mm.threads_from_posts(CHANNEL, POSTS, USERS, "electric-inc", "http://localhost:8065", AccessPolicy())
    by_id = {i.source_id: i for i in items}
    assert set(by_id) == {"chat:produktentwicklung/p1-release", "chat:produktentwicklung/p3"}
    t = by_id["chat:produktentwicklung/p1-release"]
    assert t.type == "chat"
    assert t.url == "http://localhost:8065/electric-inc/pl/p1"
    assert t.title.startswith("#Produktentwicklung: Release-Termin")
    assert "Victor Pichler: Release-Termin: 15.04.2026." in t.text
    assert "Eve Wagner: Schon kommunizieren?" in t.text
    assert t.text.index("Victor Pichler") < t.text.index("Eve Wagner")
    assert "joined" not in t.text
    assert t.metadata["root_post_id"] == "p1" and t.metadata["posts"] == 2


def test_management_channel_is_manager_only():
    ch = dict(CHANNEL, name="management", display_name="Management", type="P")
    items = mm.threads_from_posts(ch, POSTS, USERS, "electric-inc", "http://x",
                                  AccessPolicy(rules=[("chat:management/*", ["manager"])]))
    assert all(i.access_roles == ["manager"] for i in items)


def test_edit_changes_hash():
    a = mm.threads_from_posts(CHANNEL, POSTS, USERS, "t", "http://x", AccessPolicy())[0]
    edited = {"order": POSTS["order"], "posts": {**POSTS["posts"], "p1": {**POSTS["posts"]["p1"],
              "message": "Release-Termin: 29.04.2026.", "update_at": 1772900000000}}}
    b = mm.threads_from_posts(CHANNEL, edited, USERS, "t", "http://x", AccessPolicy())[0]
    assert a.source_id == b.source_id and a.content_hash != b.content_hash


def test_no_token_means_not_ok():
    conn = mm.MattermostConnector(get_settings(), AccessPolicy())
    assert conn.fetch() == [] and conn.last_ok is False and conn.prefix == "chat:"
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/connectors/test_mattermost.py -q`
Expected: FAIL — `ImportError: cannot import name 'mattermost'`.

- [ ] **Step 3: Implement** `app/kmu_rag/connectors/mattermost.py`

```python
"""Mattermost connector (open-source Slack alternative) via REST API v4."""
from __future__ import annotations

import logging
from datetime import datetime

import requests

from kmu_rag.access import AccessPolicy
from kmu_rag.settings import Settings
from kmu_rag.types import SourceItem

log = logging.getLogger(__name__)
TIMEOUT = 10


def _fmt(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000).strftime("%d.%m.%Y %H:%M")


def threads_from_posts(channel: dict, posts: dict, users: dict[str, str], team: str, public_url: str,
                       policy: AccessPolicy) -> list[SourceItem]:
    groups: dict[str, list[dict]] = {}
    for post in posts.get("posts", {}).values():
        if (post.get("type") or "").startswith("system_"):
            continue
        groups.setdefault(post.get("root_id") or post["id"], []).append(post)
    label = channel.get("display_name") or channel["name"]
    items = []
    for root_id, group in groups.items():
        group.sort(key=lambda p: p["create_at"])
        root = next((p for p in group if p["id"] == root_id), group[0])
        key = (root.get("props") or {}).get("thread_key") or root_id
        source_id = f"chat:{channel['name']}/{key}"
        participants = sorted({users.get(p["user_id"], p["user_id"]) for p in group})
        lines = [f"Kanal: #{label}",
                 f"Thread gestartet von {users.get(root['user_id'], root['user_id'])} am {_fmt(root['create_at'])}", ""]
        lines += [f"[{_fmt(p['create_at'])}] {users.get(p['user_id'], p['user_id'])}: {p['message']}" for p in group]
        items.append(SourceItem(
            source_id=source_id,
            type="chat",
            title=f"#{label}: {root['message'][:60]}",
            text="\n".join(lines),
            access_roles=policy.roles_for(source_id),
            url=f"{public_url}/{team}/pl/{root_id}",
            metadata={"channel": channel["name"], "root_post_id": root_id, "posts": len(group),
                      "participants": participants, "last_update": _fmt(max(p["update_at"] for p in group))},
        ).with_hash())
    return items


class MattermostConnector:
    name = "mattermost"
    prefix = "chat:"

    def __init__(self, settings: Settings, policy: AccessPolicy):
        self.settings = settings
        self.policy = policy
        self.last_ok = True

    def _token(self) -> str:
        if self.settings.mattermost_token:
            return self.settings.mattermost_token
        path = self.settings.var_dir / "mattermost_token"
        return path.read_text(encoding="utf-8").strip() if path.exists() else ""

    def fetch(self) -> list[SourceItem]:
        s = self.settings
        token = self._token()
        if not token:
            log.warning("No Mattermost token (MATTERMOST_TOKEN or var/mattermost_token) - skipping chat")
            self.last_ok = False
            return []
        base = s.mattermost_url.rstrip("/") + "/api/v4"
        http = requests.Session()
        http.headers["Authorization"] = f"Bearer {token}"
        try:
            team = http.get(f"{base}/teams/name/{s.mattermost_team}", timeout=TIMEOUT)
            team.raise_for_status()
            team_id = team.json()["id"]
            channels = http.get(f"{base}/users/me/teams/{team_id}/channels", timeout=TIMEOUT)
            channels.raise_for_status()
            items: list[SourceItem] = []
            for channel in channels.json():
                if channel["type"] not in ("O", "P"):
                    continue
                posts: dict = {"order": [], "posts": {}}
                page = 0
                while True:
                    r = http.get(f"{base}/channels/{channel['id']}/posts",
                                 params={"page": page, "per_page": 200}, timeout=TIMEOUT)
                    r.raise_for_status()
                    batch = r.json()
                    posts["posts"].update(batch.get("posts", {}))
                    posts["order"] += batch.get("order", [])
                    if len(batch.get("order", [])) < 200:
                        break
                    page += 1
                user_ids = sorted({p["user_id"] for p in posts["posts"].values()})
                users: dict[str, str] = {}
                if user_ids:
                    r = http.post(f"{base}/users/ids", json=user_ids, timeout=TIMEOUT)
                    r.raise_for_status()
                    for u in r.json():
                        full = f"{u.get('first_name', '')} {u.get('last_name', '')}".strip()
                        users[u["id"]] = full or u["username"]
                items += threads_from_posts(channel, posts, users, s.mattermost_team,
                                            s.mattermost_public_url.rstrip("/"), self.policy)
            self.last_ok = True
            return items
        except Exception as exc:
            log.warning("Mattermost not reachable at %s (%s) - keeping indexed chats", s.mattermost_url, exc)
            self.last_ok = False
            return []
```

- [ ] **Step 4: Run to verify it passes**

Run: `uv run pytest tests/connectors/test_mattermost.py -q`
Expected: `4 passed`.

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/connectors/mattermost.py tests/connectors/test_mattermost.py
git commit -m "feat: Mattermost connector (one SourceItem per thread)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: CSV connector

**Files:**
- Create: `app/kmu_rag/connectors/csv.py`, `tests/connectors/test_csv.py`

- [ ] **Step 1: Write the failing test** `tests/connectors/test_csv.py`

```python
from kmu_rag.access import AccessPolicy
from kmu_rag.connectors.csv import CsvConnector
from kmu_rag.settings import get_settings


def test_csv_schema_and_row_groups():
    s = get_settings()
    rows = "\n".join(f"{i},Item{i},{i * 2}" for i in range(1, 46))
    (s.data_dir / "structured" / "spend.csv").write_text("ID,Name,Cost\n" + rows + "\n", encoding="utf-8")
    (s.data_dir / "uploads" / "neu.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    conn = CsvConnector(s.data_dir / "structured", s.data_dir / "uploads",
                        AccessPolicy(rules=[("csv:spend.csv", ["manager"])]))
    items = {i.source_id: i for i in conn.fetch()}
    assert set(items) == {"csv:spend.csv", "csv:neu.csv"}
    spend = items["csv:spend.csv"]
    assert spend.type == "csv" and spend.access_roles == ["manager"]
    assert spend.metadata["columns"] == ["ID", "Name", "Cost"] and spend.metadata["n_rows"] == 45
    assert spend.metadata["path"].endswith("spend.csv")
    assert "Spalten: ID, Name, Cost" in spend.text and "Anzahl Zeilen: 45" in spend.text
    assert spend.text.count("## Zeilen ") == 3
    assert "## Zeilen 41–45\nID,Name,Cost\n41,Item41,82" in spend.text
    assert items["csv:neu.csv"].metadata["uploaded"] is True
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/connectors/test_csv.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Implement** `app/kmu_rag/connectors/csv.py`

```python
"""CSV files: schema + 20-row groups as text (raw file stays available for data analysis)."""
from __future__ import annotations

import csv as csvlib
import logging
from pathlib import Path

from kmu_rag.access import AccessPolicy
from kmu_rag.types import SourceItem

log = logging.getLogger(__name__)
ROW_GROUP = 20


def csv_item(path: Path, policy: AccessPolicy, uploaded: bool) -> SourceItem:
    with path.open(encoding="utf-8", errors="replace", newline="") as f:
        reader = list(csvlib.reader(f))
    header, rows = (reader[0], reader[1:]) if reader else ([], [])
    header_line = ",".join(header)
    parts = [f"Tabelle: {path.name}", f"Spalten: {', '.join(header)}", f"Anzahl Zeilen: {len(rows)}", ""]
    for start in range(0, len(rows), ROW_GROUP):
        group = rows[start:start + ROW_GROUP]
        parts.append(f"## Zeilen {start + 1}–{start + len(group)}")
        parts.append(header_line)
        parts.extend(",".join(r) for r in group)
        parts.append("")
    source_id = f"csv:{path.name}"
    return SourceItem(
        source_id=source_id,
        type="csv",
        title=path.stem,
        text="\n".join(parts).strip(),
        access_roles=policy.roles_for(source_id),
        url=None,
        metadata={"path": str(path), "columns": header, "n_rows": len(rows), "uploaded": uploaded},
    ).with_hash()


class CsvConnector:
    name = "csv"
    prefix = "csv:"

    def __init__(self, structured_dir: Path, uploads_dir: Path, policy: AccessPolicy):
        self.dirs = [(Path(structured_dir), False), (Path(uploads_dir), True)]
        self.policy = policy
        self.last_ok = True

    def fetch(self) -> list[SourceItem]:
        items = []
        for directory, uploaded in self.dirs:
            if not directory.exists():
                continue
            for path in sorted(directory.glob("*.csv")):
                try:
                    items.append(csv_item(path, self.policy, uploaded))
                except Exception as exc:
                    log.warning("Skipping %s: %s", path, exc)
        self.last_ok = True
        return items
```

- [ ] **Step 4: Run to verify it passes**

Run: `uv run pytest tests/connectors/test_csv.py -q`
Expected: `1 passed`.

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/connectors/csv.py tests/connectors/test_csv.py
git commit -m "feat: CSV connector with schema and row-group text

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9: SQLite connector

**Files:**
- Create: `app/kmu_rag/connectors/sqlite.py`, `tests/connectors/test_sqlite.py`

- [ ] **Step 1: Write the failing test** `tests/connectors/test_sqlite.py`

```python
import sqlite3

from kmu_rag.access import AccessPolicy
from kmu_rag.connectors.sqlite import SqliteConnector
from kmu_rag.settings import get_settings


def test_sqlite_tables_as_items():
    s = get_settings()
    db = s.data_dir / "structured" / "firma.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE staff (id INTEGER PRIMARY KEY, name TEXT, department TEXT)")
    con.executemany("INSERT INTO staff VALUES (?,?,?)", [(i, f"P{i}", "Sales") for i in range(1, 26)])
    con.execute("CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT)")
    con.commit()
    con.close()

    conn = SqliteConnector(s.data_dir / "structured", AccessPolicy(rules=[("sql:staff", ["manager"])]))
    items = {i.source_id: i for i in conn.fetch()}
    assert set(items) == {"sql:staff", "sql:customers"}
    staff = items["sql:staff"]
    assert staff.type == "sql" and staff.access_roles == ["manager"]
    assert staff.metadata == {"db_path": str(db), "table": "staff", "columns": ["id", "name", "department"],
                              "n_rows": 25}
    assert "CREATE TABLE staff" in staff.text and "Anzahl Zeilen: 25" in staff.text
    assert "## Zeilen 21–25\nid | name | department\n21 | P21 | Sales" in staff.text
    assert items["sql:customers"].metadata["n_rows"] == 0
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/connectors/test_sqlite.py -q`
Expected: FAIL — `ModuleNotFoundError`.

- [ ] **Step 3: Implement** `app/kmu_rag/connectors/sqlite.py`

```python
"""SQLite databases: one SourceItem per table (schema + 20-row groups)."""
from __future__ import annotations

import logging
import sqlite3
from pathlib import Path

from kmu_rag.access import AccessPolicy
from kmu_rag.types import SourceItem

log = logging.getLogger(__name__)
ROW_GROUP = 20


def table_items(db_path: Path, policy: AccessPolicy) -> list[SourceItem]:
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        tables = con.execute(
            "SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
        items = []
        for table, ddl in tables:
            cur = con.execute(f'SELECT * FROM "{table}"')
            columns = [c[0] for c in cur.description]
            rows = cur.fetchall()
            parts = [f"Tabelle: {table} (Datenbank {db_path.name})", f"Schema: {ddl}", f"Anzahl Zeilen: {len(rows)}", ""]
            for start in range(0, len(rows), ROW_GROUP):
                group = rows[start:start + ROW_GROUP]
                parts.append(f"## Zeilen {start + 1}–{start + len(group)}")
                parts.append(" | ".join(columns))
                parts.extend(" | ".join("" if v is None else str(v) for v in r) for r in group)
                parts.append("")
            source_id = f"sql:{table}"
            items.append(SourceItem(
                source_id=source_id,
                type="sql",
                title=f"{table} ({db_path.name})",
                text="\n".join(parts).strip(),
                access_roles=policy.roles_for(source_id),
                url=None,
                metadata={"db_path": str(db_path), "table": table, "columns": columns, "n_rows": len(rows)},
            ).with_hash())
        return items
    finally:
        con.close()


class SqliteConnector:
    name = "sqlite"
    prefix = "sql:"

    def __init__(self, structured_dir: Path, policy: AccessPolicy):
        self.dir = Path(structured_dir)
        self.policy = policy
        self.last_ok = True

    def fetch(self) -> list[SourceItem]:
        items = []
        for db in sorted(self.dir.glob("*.db")) if self.dir.exists() else []:
            try:
                items += table_items(db, self.policy)
            except sqlite3.Error as exc:
                log.warning("Skipping database %s: %s", db, exc)
        self.last_ok = True
        return items
```

- [ ] **Step 4: Run to verify it passes**

Run: `uv run pytest tests/connectors/test_sqlite.py -q`
Expected: `1 passed`.

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/connectors/sqlite.py tests/connectors/test_sqlite.py
git commit -m "feat: SQLite connector (schema + rows per table)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10: Default connector set and full access rules

**Files:**
- Modify: `app/kmu_rag/connectors/base.py`
- Modify: `sources.yaml`
- Create: `tests/connectors/test_default.py`

- [ ] **Step 1: Write the failing test** `tests/connectors/test_default.py`

```python
from pathlib import Path

from kmu_rag.access import AccessPolicy
from kmu_rag.connectors.base import default_connectors
from kmu_rag.settings import get_settings

REPO = Path(__file__).resolve().parents[2]


def test_default_connectors_cover_all_sources():
    names = [c.name for c in default_connectors(get_settings(), AccessPolicy())]
    assert names == ["files", "csv", "sqlite", "imap", "mattermost"]
    prefixes = [c.prefix for c in default_connectors(get_settings(), AccessPolicy())]
    assert prefixes == ["file:", "csv:", "sql:", "mail:", "chat:"]


def test_repo_sources_yaml_manager_only_set():
    p = AccessPolicy.load(REPO / "sources.yaml")
    manager_only = ["file:Report_25.pdf", "sql:staff", "csv:spend_analysis_dataset.csv",
                    "mail:Management/m12-gehaltsrunde", "chat:management/x1-bonus"]
    for sid in manager_only:
        assert p.roles_for(sid) == ["manager"], sid
    for sid in ["file:HRPolicies_ElectricInc.pdf", "sql:product_sales", "csv:retail_sales_dataset.csv",
                "mail:INBOX/m01-betriebsausflug", "chat:general/g1-sommerfest"]:
        assert p.roles_for(sid) == ["manager", "user"], sid
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/connectors/test_default.py -q`
Expected: FAIL — names list is `["files"]`, and `sql:staff` gets both roles.

- [ ] **Step 3: Replace `default_connectors`** in `app/kmu_rag/connectors/base.py`

```python
def default_connectors(settings: Settings, policy: AccessPolicy) -> list[Connector]:
    from kmu_rag.connectors.csv import CsvConnector
    from kmu_rag.connectors.files import FileConnector
    from kmu_rag.connectors.imap import ImapConnector
    from kmu_rag.connectors.mattermost import MattermostConnector
    from kmu_rag.connectors.sqlite import SqliteConnector

    data = settings.data_dir
    return [
        FileConnector(data / "documents", data / "uploads", policy),
        CsvConnector(data / "structured", data / "uploads", policy),
        SqliteConnector(data / "structured", policy),
        ImapConnector(settings, policy),
        MattermostConnector(settings, policy),
    ]
```

- [ ] **Step 4: Replace `sources.yaml`**

```yaml
# Role-based access rules. First matching rule wins; otherwise `default`.
# Uploads can override per source in var/uploads.json.
default: [manager, user]
rules:
  - match: "file:Report_25.pdf"
    roles: [manager]
  - match: "sql:staff"
    roles: [manager]
  - match: "csv:spend_analysis_dataset.csv"
    roles: [manager]
  - match: "mail:Management/*"
    roles: [manager]
  - match: "chat:management/*"
    roles: [manager]
```

- [ ] **Step 5: Run the whole suite**

Run: `uv run pytest -q`
Expected: all pass. (`tests/ingestion/test_sync.py` uses its own static connector, so the new network connectors are not touched.)

- [ ] **Step 6: Commit**

```bash
git add app/kmu_rag/connectors/base.py sources.yaml tests/connectors/test_default.py
git commit -m "feat: default connector set (files, csv, sqlite, imap, mattermost) and manager-only rules

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 11: Seed — mail

**Files:**
- Create: `seed/mail.py`, `tests/seed/test_mail_roundtrip.py`

- [ ] **Step 1: Write the failing test** `tests/seed/test_mail_roundtrip.py`

```python
import json
from pathlib import Path

from kmu_rag.access import AccessPolicy
from kmu_rag.connectors.imap import build_threads, parse_message, thread_item
from seed.mail import build_mime, message_id

FIX = Path(__file__).resolve().parents[2] / "seed" / "fixtures" / "mail"


def test_message_ids():
    assert message_id("m01-x", 0) == "<m01-x@electric-inc.local>"
    assert message_id("m01-x", 2) == "<m01-x.3@electric-inc.local>"


def test_seeded_mails_rebuild_into_fixture_threads():
    inbox = json.loads((FIX / "inbox.json").read_text(encoding="utf-8"))
    mails = []
    uid = 1
    for thread in inbox["threads"]:
        for i in range(len(thread["messages"])):
            raw = build_mime(thread, i).as_bytes()
            mails.append(parse_message(raw, str(uid), "INBOX"))
            uid += 1
    threads = build_threads(mails)
    items = [thread_item(t, AccessPolicy(), "http://rc") for t in threads]
    assert sorted(i.source_id for i in items) == [
        "mail:INBOX/m01-betriebsausflug", "mail:INBOX/m02-kueche", "mail:INBOX/m03-wartung"]
    first = next(i for i in items if i.source_id.endswith("m01-betriebsausflug"))
    assert first.title == "Betriebsausflug 2026" and first.metadata["messages"] == 3
    assert "12.06.2026" in first.text and "Parkplatz Nord" in first.text
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/seed/test_mail_roundtrip.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'seed.mail'`.

- [ ] **Step 3: Implement** `seed/mail.py`

```python
"""Seed the GreenMail mailbox via IMAP APPEND (folders, dates and threading headers preserved)."""
from __future__ import annotations

import imaplib
import json
import logging
import time
from datetime import datetime
from email.message import EmailMessage
from email.utils import format_datetime
from pathlib import Path

from kmu_rag.settings import Settings

log = logging.getLogger(__name__)
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "mail"
DOMAIN = "electric-inc.local"


def message_id(thread_id: str, index: int) -> str:
    return f"<{thread_id}@{DOMAIN}>" if index == 0 else f"<{thread_id}.{index + 1}@{DOMAIN}>"


def build_mime(thread: dict, index: int) -> EmailMessage:
    tid, m = thread["thread_id"], thread["messages"][index]
    msg = EmailMessage()
    msg["Message-ID"] = message_id(tid, index)
    msg["Subject"] = thread["subject"] if index == 0 else f"Re: {thread['subject']}"
    msg["From"] = m["from"]
    msg["To"] = ", ".join(m["to"])
    msg["Date"] = format_datetime(datetime.fromisoformat(m["date"]))
    if index > 0:
        msg["In-Reply-To"] = message_id(tid, index - 1)
        msg["References"] = " ".join(message_id(tid, j) for j in range(index))
    msg.set_content(m["body"])
    return msg


def load_fixtures() -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(FIXTURES.glob("*.json"))]


def connect(settings: Settings, attempts: int = 30) -> imaplib.IMAP4:
    for attempt in range(attempts):
        try:
            conn = imaplib.IMAP4(settings.imap_host, settings.imap_port)
            conn.login(settings.imap_user, settings.imap_password)
            return conn
        except (OSError, imaplib.IMAP4.error) as exc:
            log.info("Waiting for IMAP (%s/%s): %s", attempt + 1, attempts, exc)
            time.sleep(2)
    raise RuntimeError(f"IMAP server {settings.imap_host}:{settings.imap_port} not reachable")


def _exists(conn: imaplib.IMAP4, mid: str) -> bool:
    typ, data = conn.uid("search", None, "HEADER", "Message-ID", mid)
    return typ == "OK" and bool(data and data[0])


def append_message(conn: imaplib.IMAP4, folder: str, msg: EmailMessage, date_iso: str) -> bool:
    """Append unless a message with the same Message-ID exists. Returns True if appended."""
    conn.select(f'"{folder}"')
    if _exists(conn, msg["Message-ID"]):
        return False
    internal = imaplib.Time2Internaldate(datetime.fromisoformat(date_iso).timestamp())
    conn.append(f'"{folder}"', "(\\Seen)", internal, msg.as_bytes())
    return True


def delete_message(conn: imaplib.IMAP4, folder: str, mid: str) -> int:
    conn.select(f'"{folder}"')
    typ, data = conn.uid("search", None, "HEADER", "Message-ID", mid)
    uids = (data[0] or b"").split() if data else []
    for uid in uids:
        conn.uid("store", uid, "+FLAGS", "(\\Deleted)")
    conn.expunge()
    return len(uids)


def seed_mail(settings: Settings, reset: bool = False) -> int:
    conn = connect(settings)
    appended = 0
    try:
        for fixture in load_fixtures():
            folder = fixture["folder"]
            if folder != "INBOX":
                conn.create(f'"{folder}"')  # error if it exists - harmless
            if reset:
                conn.select(f'"{folder}"')
                typ, data = conn.uid("search", None, "ALL")
                for uid in (data[0] or b"").split():
                    conn.uid("store", uid, "+FLAGS", "(\\Deleted)")
                conn.expunge()
            for thread in fixture["threads"]:
                for i, m in enumerate(thread["messages"]):
                    appended += append_message(conn, folder, build_mime(thread, i), m["date"])
    finally:
        conn.logout()
    return appended
```

- [ ] **Step 4: Run to verify it passes**

Run: `uv run pytest tests/seed/test_mail_roundtrip.py -q`
Expected: `2 passed`.

- [ ] **Step 5: Commit**

```bash
git add seed/mail.py tests/seed/test_mail_roundtrip.py
git commit -m "feat(seed): IMAP mail seeding with threading headers

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 12: Seed — Mattermost bootstrap and posts

**Files:**
- Create: `seed/chat.py`, `tests/seed/test_chat_plan.py`

- [ ] **Step 1: Write the failing test** for the pure planning helper `tests/seed/test_chat_plan.py`

```python
from seed.chat import load_channels, missing_posts


def test_missing_posts_skips_already_seeded():
    channels = {c["name"]: c for c in load_channels()}
    pe = channels["produktentwicklung"]
    existing = {("p1-release", 0), ("p1-release", 1)}
    todo = missing_posts(pe, existing)
    assert ("p1-release", 0) not in [(k, i) for k, i, _ in todo]
    assert ("p1-release", 2) in [(k, i) for k, i, _ in todo]
    assert len(todo) == 16 - 2


def test_all_channels_loaded():
    assert {c["name"] for c in load_channels()} == {
        "general", "vertrieb", "support", "produktentwicklung", "management"}
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/seed/test_chat_plan.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'seed.chat'`.

- [ ] **Step 3: Implement** `seed/chat.py`

```python
"""Bootstrap Mattermost (admin, team, users, channels) and post the chat fixtures."""
from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path

import requests

from kmu_rag.settings import Settings

log = logging.getLogger(__name__)
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "chat"
TIMEOUT = 15
ADMIN_USER = os.environ.get("MM_ADMIN_USER", "admin")
ADMIN_PASSWORD = os.environ.get("MM_ADMIN_PASSWORD", "Admin-Passw0rd!")
ADMIN_EMAIL = os.environ.get("MM_ADMIN_EMAIL", "admin@electric-inc.local")
USER_PASSWORD = os.environ.get("MM_USER_PASSWORD", "Electric-Inc-2026!")


def load_users() -> list[dict]:
    return json.loads((FIXTURES / "users.json").read_text(encoding="utf-8"))


def load_channels() -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(FIXTURES.glob("*.json"))
            if p.name != "users.json"]


def missing_posts(channel: dict, existing: set[tuple[str, int]]) -> list[tuple[str, int, dict]]:
    """(thread_key, post_index, post) for every fixture post not yet present."""
    return [(t["thread_key"], i, p) for t in channel["threads"] for i, p in enumerate(t["posts"])
            if (t["thread_key"], i) not in existing]


class MM:
    def __init__(self, base_url: str):
        self.base = base_url.rstrip("/") + "/api/v4"

    def wait(self, attempts: int = 60) -> None:
        for attempt in range(attempts):
            try:
                if requests.get(f"{self.base}/system/ping", timeout=5).ok:
                    return
            except requests.RequestException:
                pass
            log.info("Waiting for Mattermost (%s/%s)", attempt + 1, attempts)
            time.sleep(3)
        raise RuntimeError("Mattermost not reachable")

    def login(self, login_id: str, password: str) -> requests.Session | None:
        r = requests.post(f"{self.base}/users/login", json={"login_id": login_id, "password": password}, timeout=TIMEOUT)
        if not r.ok:
            return None
        s = requests.Session()
        s.headers["Authorization"] = f"Bearer {r.headers['Token']}"
        s.user = r.json()  # type: ignore[attr-defined]
        return s


def _get_or_create(admin, get_url: str, post_url: str, payload: dict) -> dict:
    r = admin.get(get_url, timeout=TIMEOUT)
    if r.ok:
        return r.json()
    r = admin.post(post_url, json=payload, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


def bootstrap(mm: MM) -> tuple[requests.Session, dict, dict[str, dict], dict[str, dict]]:
    admin = mm.login(ADMIN_USER, ADMIN_PASSWORD)
    if admin is None:  # first user on a fresh server becomes system admin
        r = requests.post(f"{mm.base}/users", json={"email": ADMIN_EMAIL, "username": ADMIN_USER,
                                                    "password": ADMIN_PASSWORD}, timeout=TIMEOUT)
        r.raise_for_status()
        admin = mm.login(ADMIN_USER, ADMIN_PASSWORD)
    team = _get_or_create(admin, f"{mm.base}/teams/name/electric-inc", f"{mm.base}/teams",
                          {"name": "electric-inc", "display_name": "Electric Inc.", "type": "O"})
    users: dict[str, dict] = {ADMIN_USER: admin.user}  # type: ignore[attr-defined]
    for u in load_users():
        users[u["username"]] = _get_or_create(
            admin, f"{mm.base}/users/username/{u['username']}", f"{mm.base}/users",
            {"username": u["username"], "email": u["email"], "password": USER_PASSWORD,
             "first_name": u["first_name"], "last_name": u["last_name"]})
    for user in users.values():
        admin.post(f"{mm.base}/teams/{team['id']}/members", json={"team_id": team["id"], "user_id": user["id"]},
                   timeout=TIMEOUT)
    channels: dict[str, dict] = {}
    for c in load_channels():
        channel = _get_or_create(
            admin, f"{mm.base}/teams/{team['id']}/channels/name/{c['name']}", f"{mm.base}/channels",
            {"team_id": team["id"], "name": c["name"], "display_name": c["display_name"],
             "type": "P" if c["private"] else "O"})
        channels[c["name"]] = channel
        for username in [ADMIN_USER] + c["members"]:
            admin.post(f"{mm.base}/channels/{channel['id']}/members", json={"user_id": users[username]["id"]},
                       timeout=TIMEOUT)
    return admin, team, users, channels


def ensure_token(mm: MM, admin: requests.Session, var_dir: Path) -> str:
    path = var_dir / "mattermost_token"
    if path.exists():
        token = path.read_text(encoding="utf-8").strip()
        if requests.get(f"{mm.base}/users/me", headers={"Authorization": f"Bearer {token}"}, timeout=TIMEOUT).ok:
            return token
    r = admin.post(f"{mm.base}/users/{admin.user['id']}/tokens", json={"description": "kmu-rag connector"},  # type: ignore[attr-defined]
                   timeout=TIMEOUT)
    r.raise_for_status()
    var_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(r.json()["token"], encoding="utf-8")
    return r.json()["token"]


def seeded_posts(admin: requests.Session, mm: MM, channel_id: str) -> dict[tuple[str, int], dict]:
    r = admin.get(f"{mm.base}/channels/{channel_id}/posts", params={"per_page": 200}, timeout=TIMEOUT)
    r.raise_for_status()
    result = {}
    for post in r.json().get("posts", {}).values():
        props = post.get("props") or {}
        if "thread_key" in props:
            result[(props["thread_key"], int(props.get("post_index", 0)))] = post
    return result


def seed_chat(settings: Settings, reset: bool = False) -> int:
    mm = MM(settings.mattermost_url)
    mm.wait()
    admin, team, users, channels = bootstrap(mm)
    ensure_token(mm, admin, settings.var_dir)
    sessions: dict[str, requests.Session] = {}
    created = 0
    for c in load_channels():
        channel_id = channels[c["name"]]["id"]
        existing = seeded_posts(admin, mm, channel_id)
        if reset:
            for post in existing.values():
                admin.delete(f"{mm.base}/posts/{post['id']}", timeout=TIMEOUT)
            existing = {}
        roots: dict[str, str] = {k: p["id"] for (k, i), p in existing.items() if i == 0}
        for key, index, post in missing_posts(c, set(existing)):
            if post["user"] not in sessions:
                sessions[post["user"]] = mm.login(post["user"], USER_PASSWORD)
            payload = {"channel_id": channel_id, "message": post["message"],
                       "props": {"thread_key": key, "post_index": index}}
            if index > 0:
                payload["root_id"] = roots[key]
            r = sessions[post["user"]].post(f"{mm.base}/posts", json=payload, timeout=TIMEOUT)
            r.raise_for_status()
            if index == 0:
                roots[key] = r.json()["id"]
            created += 1
            time.sleep(0.05)  # keeps create_at strictly increasing within a thread
    return created
```

- [ ] **Step 4: Run to verify it passes**

Run: `uv run pytest tests/seed/test_chat_plan.py -q`
Expected: `2 passed`.

- [ ] **Step 5: Commit**

```bash
git add seed/chat.py tests/seed/test_chat_plan.py
git commit -m "feat(seed): Mattermost bootstrap, token and idempotent chat seeding

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 13: Seed and scenario CLIs

**Files:**
- Create: `seed/seed.py`, `seed/scenarios.py`, `tests/seed/test_scenarios.py`

- [ ] **Step 1: Write the failing test** `tests/seed/test_scenarios.py` (only the PDF scenario is offline-testable)

```python
import fitz

from kmu_rag.settings import get_settings
from seed.scenarios import load_scenarios, run


def _text(path):
    return " ".join("".join(p.get_text() for p in fitz.open(path)).split())  # textbox wraps lines


def test_pdf_scenario_apply_and_revert():
    s = get_settings()
    target = s.data_dir / "documents" / "Homeoffice_Richtlinie.pdf"
    run("revert", "pdf-update")
    assert "bis zu 2 Homeoffice-Tage" in _text(target)
    run("apply", "pdf-update")
    assert "bis zu 3 Homeoffice-Tage" in _text(target)
    run("revert", "pdf-update")
    assert "bis zu 2 Homeoffice-Tage" in _text(target)


def test_scenario_names():
    assert [s["name"] for s in load_scenarios()] == ["pdf-update", "mail-correction", "chat-edit"]
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/seed/test_scenarios.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'seed.scenarios'`.

- [ ] **Step 3: Implement** `seed/scenarios.py`

```python
"""Apply / revert change events that demonstrate automatic re-embedding (sync)."""
from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

from kmu_rag.settings import get_settings
from seed import chat as chat_seed
from seed import mail as mail_seed
from seed.make_data import make_homeoffice_pdf

FILE = Path(__file__).resolve().parent / "fixtures" / "scenarios" / "scenarios.json"


def load_scenarios() -> list[dict]:
    return json.loads(FILE.read_text(encoding="utf-8"))


def _pdf(s: dict, action: str) -> str:
    target = get_settings().data_dir / s["target"]
    version = s["apply_version"] if action == "apply" else s["revert_version"]
    make_homeoffice_pdf(target, version)
    return f"{target} -> Version {version}"


def _mail(s: dict, action: str) -> str:
    settings = get_settings()
    fixture = next(t for f in mail_seed.load_fixtures() if f["folder"] == s["folder"]
                   for t in f["threads"] if t["thread_id"] == s["thread_id"])
    thread = {**fixture, "messages": fixture["messages"] + [s["message"]]}
    index = len(thread["messages"]) - 1
    conn = mail_seed.connect(settings)
    try:
        if action == "apply":
            added = mail_seed.append_message(conn, s["folder"], mail_seed.build_mime(thread, index), s["message"]["date"])
            return "appended correction mail" if added else "correction mail already present"
        n = mail_seed.delete_message(conn, s["folder"], mail_seed.message_id(s["thread_id"], index))
        return f"deleted {n} correction mail(s)"
    finally:
        conn.logout()


def _chat(s: dict, action: str) -> str:
    settings = get_settings()
    mm = chat_seed.MM(settings.mattermost_url)
    admin = mm.login(chat_seed.ADMIN_USER, chat_seed.ADMIN_PASSWORD)
    if admin is None:
        raise RuntimeError("Mattermost admin login failed - run the seed first")
    team = admin.get(f"{mm.base}/teams/name/electric-inc", timeout=chat_seed.TIMEOUT).json()
    channel = admin.get(f"{mm.base}/teams/{team['id']}/channels/name/{s['channel']}", timeout=chat_seed.TIMEOUT).json()
    post = chat_seed.seeded_posts(admin, mm, channel["id"])[(s["thread_key"], s["post_index"])]
    if action == "apply":
        message = s["message"]
    else:
        fixture = next(c for c in chat_seed.load_channels() if c["name"] == s["channel"])
        thread = next(t for t in fixture["threads"] if t["thread_key"] == s["thread_key"])
        message = thread["posts"][s["post_index"]]["message"]
    r = admin.put(f"{mm.base}/posts/{post['id']}/patch", json={"message": message}, timeout=chat_seed.TIMEOUT)
    r.raise_for_status()
    return f"post {post['id']} -> {message}"


HANDLERS = {"pdf": _pdf, "mail": _mail, "chat_edit": _chat}


def run(action: str, name: str) -> list[str]:
    selected = [s for s in load_scenarios() if name in ("all", s["name"])]
    if not selected:
        raise SystemExit(f"Unknown scenario {name!r}")
    return [f"{s['name']}: {HANDLERS[s['kind']](s, action)}" for s in selected]


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description="Apply or revert sync demo scenarios")
    parser.add_argument("action", choices=["apply", "revert"])
    parser.add_argument("name", choices=["pdf-update", "mail-correction", "chat-edit", "all"])
    args = parser.parse_args()
    for line in run(args.action, args.name):
        print(line)


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Implement** `seed/seed.py`

```python
"""Seed all synthetic data: generated files, GreenMail mailbox, Mattermost."""
from __future__ import annotations

import argparse
import logging

from kmu_rag.settings import get_settings
from seed.chat import seed_chat
from seed.mail import seed_mail
from seed.make_data import ensure_all


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Seed the synthetic Electric Inc. data")
    parser.add_argument("--reset", action="store_true", help="wipe seeded content first")
    parser.add_argument("--only", choices=["data", "mail", "chat"], help="seed only one part")
    args = parser.parse_args()
    s = get_settings()
    if args.only in (None, "data"):
        ensure_all(s.data_dir, reset=args.reset)
        print("data: Homeoffice_Richtlinie.pdf + product_sales ok")
    if args.only in (None, "mail"):
        print(f"mail: {seed_mail(s, reset=args.reset)} message(s) appended")
    if args.only in (None, "chat"):
        print(f"chat: {seed_chat(s, reset=args.reset)} post(s) created")


if __name__ == "__main__":
    main()
```

- [ ] **Step 5: Run to verify it passes**

Run: `uv run pytest tests/seed -q`
Expected: all seed tests pass (`10 passed`).

- [ ] **Step 6: Commit**

```bash
git add seed/seed.py seed/scenarios.py tests/seed/test_scenarios.py
git commit -m "feat(seed): seed and change-scenario CLIs

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 14: Docker stack

**Files:**
- Replace: `Dockerfile`, `docker-compose.yml`, `example.env`
- Create: `.dockerignore`, `docker/searxng/settings.yml`
- Modify: `Makefile`

- [ ] **Step 1: Replace `Dockerfile`**

```dockerfile
# syntax=docker/dockerfile:1
FROM python:3.11-slim

COPY --from=ghcr.io/astral-sh/uv:0.5.11 /uv /uvx /bin/

ENV PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONPATH=/app/app:/app \
    PATH="/app/.venv/bin:$PATH" \
    STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false \
    STREAMLIT_SERVER_PORT=8501

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends wget && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev

COPY app ./app
COPY seed ./seed
COPY sources.yaml ./

EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD wget -qO- http://localhost:8501/_stcore/health || exit 1

CMD ["streamlit", "run", "app/kmu_rag/ui/streamlit_app.py"]
```

- [ ] **Step 2: Write `.dockerignore`**

```
.git
.venv
var
models
results
data
docs
tests
**/__pycache__
.env
```

- [ ] **Step 3: Write `docker/searxng/settings.yml`**

```yaml
use_default_settings: true
general:
  instance_name: "KMU-RAG Websuche"
server:
  secret_key: "kmu-rag-local-only-not-exposed"
  limiter: false
  image_proxy: false
  public_instance: false
search:
  safe_search: 0
  formats:
    - html
    - json
ui:
  default_locale: de
```

- [ ] **Step 4: Replace `docker-compose.yml`**

```yaml
name: kmu-rag

x-app-env: &app-env
  OLLAMA_URL: http://ollama:11434
  IMAP_HOST: greenmail
  IMAP_PORT: "3143"
  MATTERMOST_URL: http://mattermost:8065
  MATTERMOST_PUBLIC_URL: http://localhost:8065
  SEARXNG_URL: http://searxng:8080
  PHOENIX_COLLECTOR_ENDPOINT: http://phoenix:6006/v1/traces
  ROUNDCUBE_URL: http://localhost:8081
  HF_HOME: /app/var/hf

services:
  ollama:
    image: ollama/ollama:0.40.17
    restart: unless-stopped
    ports:
      - "${OLLAMA_PORT:-11434}:11434"
    volumes:
      - ollama:/root/.ollama
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: all
              capabilities: [gpu]

  ollama-init:
    image: ollama/ollama:0.40.17
    depends_on: [ollama]
    environment:
      OLLAMA_HOST: http://ollama:11434
    entrypoint: ["sh", "-c", "until ollama list >/dev/null 2>&1; do sleep 1; done; ollama pull ${LLM_MODEL:-llama3.2:3b}"]
    restart: "no"

  greenmail:
    image: greenmail/standalone:2.1.2
    restart: unless-stopped
    environment:
      GREENMAIL_OPTS: >-
        -Dgreenmail.setup.test.smtp -Dgreenmail.setup.test.imap
        -Dgreenmail.hostname=0.0.0.0
        -Dgreenmail.users=wissen:wissen@electric-inc.local
        -Dgreenmail.users.login=email
    ports:
      - "3025:3025"
      - "3143:3143"

  roundcube:
    image: roundcube/roundcubemail:1.6.9-apache
    restart: unless-stopped
    depends_on: [greenmail]
    environment:
      ROUNDCUBEMAIL_DEFAULT_HOST: greenmail
      ROUNDCUBEMAIL_DEFAULT_PORT: "3143"
      ROUNDCUBEMAIL_SMTP_SERVER: greenmail
      ROUNDCUBEMAIL_SMTP_PORT: "3025"
      ROUNDCUBEMAIL_SKIN: elastic
    ports:
      - "8081:80"

  mattermost:
    image: mattermost/mattermost-preview:10.5.2
    restart: unless-stopped
    environment:
      MM_SERVICESETTINGS_SITEURL: http://localhost:8065
      MM_SERVICESETTINGS_ENABLEUSERACCESSTOKENS: "true"
      MM_TEAMSETTINGS_ENABLEOPENSERVER: "true"
      MM_RATELIMITSETTINGS_ENABLE: "false"
    ports:
      - "8065:8065"

  searxng:
    image: searxng/searxng:latest
    restart: unless-stopped
    environment:
      SEARXNG_BASE_URL: http://localhost:8080/
    volumes:
      - ./docker/searxng/settings.yml:/etc/searxng/settings.yml:ro
    ports:
      - "8080:8080"

  phoenix:
    image: arizephoenix/phoenix:version-8.0.0
    restart: unless-stopped
    environment:
      PHOENIX_WORKING_DIR: /mnt/data
    volumes:
      - phoenix:/mnt/data
    ports:
      - "6006:6006"

  app:
    build: .
    restart: unless-stopped
    env_file:
      - path: .env
        required: false
    environment: *app-env
    volumes:
      - ./data:/app/data
      - ./var:/app/var
      - ./models:/app/models
      - ./sources.yaml:/app/sources.yaml:ro
    ports:
      - "8501:8501"
    depends_on:
      ollama-init:
        condition: service_completed_successfully
      greenmail:
        condition: service_started
      mattermost:
        condition: service_started

  seed:
    build: .
    profiles: ["seed"]
    env_file:
      - path: .env
        required: false
    environment: *app-env
    command: ["python", "-m", "seed.seed"]
    volumes:
      - ./data:/app/data
      - ./var:/app/var
    depends_on: [greenmail, mattermost]

volumes:
  ollama:
  phoenix:
```

- [ ] **Step 5: Replace `example.env`**

```
# Copy to .env. All values are optional; defaults work for local development.
# Host port for Ollama (change if 11434 is taken by another stack)
OLLAMA_PORT=11434
OLLAMA_URL=http://localhost:11434
LLM_MODEL=llama3.2:3b
JUDGE_MODEL=qwen2.5:7b
EMBED_MODEL_BASE=intfloat/multilingual-e5-base
EMBED_MODEL_FINETUNED=models/e5-electric-ft
RERANKER_MODEL=BAAI/bge-reranker-base

IMAP_HOST=localhost
IMAP_PORT=3143
IMAP_USER=wissen@electric-inc.local
IMAP_PASSWORD=wissen
ROUNDCUBE_URL=http://localhost:8081

MATTERMOST_URL=http://localhost:8065
MATTERMOST_PUBLIC_URL=http://localhost:8065
MATTERMOST_TEAM=electric-inc
# Leave empty: the seed writes var/mattermost_token
MATTERMOST_TOKEN=
MM_ADMIN_USER=admin
MM_ADMIN_PASSWORD=Admin-Passw0rd!
MM_USER_PASSWORD=Electric-Inc-2026!

SEARXNG_URL=http://localhost:8080
# Empty = tracing off (M6 sets http://localhost:6006/v1/traces for local runs)
PHOENIX_COLLECTOR_ENDPOINT=
SYNC_INTERVAL_S=300
```

- [ ] **Step 6: Replace `Makefile`** (recipe lines start with a TAB)

```make
export PYTHONPATH := app:.

.PHONY: install test app sync up down logs seed seed-local scenario

install:
	uv sync

test:
	uv run pytest -q

app:
	uv run streamlit run app/kmu_rag/ui/streamlit_app.py

sync:
	uv run python -m kmu_rag.ingestion.sync

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f --tail=100

seed:
	docker compose run --rm seed

seed-local:
	uv run python -m seed.seed

ACTION ?= apply
NAME ?= all
scenario:
	uv run python -m seed.scenarios $(ACTION) $(NAME)
```

- [ ] **Step 7: Validate compose syntax**

Run: `docker compose config --quiet && echo compose-ok`
Expected: `compose-ok`.

- [ ] **Step 8: Pull images and pin unknown tags**

Run: `docker compose pull ollama greenmail roundcube mattermost searxng phoenix`
Expected: all pulls succeed. If a tag is not found, list existing tags and pick the newest stable one, e.g.
`curl -s "https://hub.docker.com/v2/repositories/mattermost/mattermost-preview/tags?page_size=10&ordering=last_updated" | python3 -c "import json,sys; print([t['name'] for t in json.load(sys.stdin)['results']])"`
and edit the tag in `docker-compose.yml`. Then pin SearXNG by digest (it has no stable semver tags):
```bash
docker inspect --format '{{index .RepoDigests 0}}' searxng/searxng:latest
```
Replace `image: searxng/searxng:latest` with the printed `searxng/searxng@sha256:…`. Record the final tags in STATE.md.

- [ ] **Step 9: Commit**

```bash
git add Dockerfile .dockerignore docker-compose.yml docker/searxng/settings.yml example.env Makefile
git commit -m "feat(docker): full local stack (ollama, app, greenmail, roundcube, mattermost, searxng, phoenix, seed)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 15: Bring-up verification (manual gate)

**Files:** none (verification only; record results in STATE.md)

- [ ] **Step 1: Start the stack**

Run: `cp -n example.env .env; make up && docker compose ps --format '{{.Service}} {{.State}}'`
Expected: `ollama`, `greenmail`, `roundcube`, `mattermost`, `searxng`, `phoenix`, `app` all `running` (`ollama-init` `exited` after pulling the model; first start takes minutes).

- [ ] **Step 2: Seed**

Run: `make seed`
Expected (first run): `data: … ok`, `mail: 39 message(s) appended`, `chat: 80 post(s) created`. Run `make seed` again → `mail: 0 …`, `chat: 0 …` (idempotent). `ls var/mattermost_token` exists.

- [ ] **Step 3: Check the services**

```bash
curl -s "http://localhost:8080/search?q=Innsbruck&format=json" | python3 -c "import json,sys; print(len(json.load(sys.stdin)['results']), 'web results')"
curl -s -o /dev/null -w "roundcube %{http_code}\n" http://localhost:8081/
curl -s -o /dev/null -w "phoenix %{http_code}\n" http://localhost:6006/
curl -s -H "Authorization: Bearer $(cat var/mattermost_token)" http://localhost:8065/api/v4/users/me | python3 -c "import json,sys; print('mattermost user', json.load(sys.stdin)['username'])"
```
Expected: `>0 web results` (needs internet), `roundcube 200`, `phoenix 200`, `mattermost user admin`. In a browser: log in to Roundcube at http://localhost:8081 as `wissen@electric-inc.local` / `wissen` → folders INBOX, Vertrieb, Support, HR, Management with threads; log in to Mattermost at http://localhost:8065 as `eve` / `Electric-Inc-2026!` → channels incl. private Management.

- [ ] **Step 4: Index everything locally**

Run: `PYTHONPATH=app:. uv run python -m kmu_rag.ingestion.sync --index fixed-base`
Expected: `fixed-base: +49 ~0 -0 (…)` — 9 files (8 PDFs + Homeoffice) + 2 CSV + 3 SQL tables (staff, customers, product_sales) + 15 mail threads + 20 chat threads = **49**. If you already synced in M1, the 8 PDFs show as unchanged and the line reads `+41 ~0 -0`. Verify the type mix:
```bash
python3 -c "import json; m=json.load(open('var/index/fixed-base/manifest.json')); import collections; print(collections.Counter(v['type'] for v in m.values()))"
```
Expected: `Counter({'chat': 20, 'mail': 15, 'pdf': 9, 'sql': 3, 'csv': 2})`.

- [ ] **Step 5: Sync demo with scenarios**

```bash
make scenario ACTION=apply NAME=all
PYTHONPATH=app:. uv run python -m kmu_rag.ingestion.sync --index fixed-base
make scenario ACTION=revert NAME=all
PYTHONPATH=app:. uv run python -m kmu_rag.ingestion.sync --index fixed-base
```
Expected: after apply → `fixed-base: +0 ~3 -0`; after revert → `fixed-base: +0 ~3 -0`.

- [ ] **Step 6: Connector resilience**

Run: `docker compose stop greenmail && PYTHONPATH=app:. uv run python -m kmu_rag.ingestion.sync --index fixed-base; docker compose start greenmail && make seed`
Expected: a warning `IMAP not reachable … keeping indexed mails` and `fixed-base: +0 ~0 -0` (no mail removed). Note: GreenMail keeps mails in memory, so restarting it requires `make seed` again.

- [ ] **Step 7: Record and commit state**

Record the final image tags, counts and any deviations in `docs/superpowers/plans/2026-12-13-endbericht/STATE.md` (see milestone-checkpoints skill) and commit it.

> **Milestone: M2 Docker and Data** - state must be checkpointed here before continuing.
