# M3 — Ingestion and Sync

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Read `00-index.md` and the "Contract additions" of `01-foundation.md` and `02-docker-and-data.md` first. Steps use checkbox (`- [ ]`) syntax.

**Milestone goal:** Structure-aware chunking for every source type (Markdown headings with heading path, whole mail/chat threads, CSV/SQL row groups), spaCy NER + regex entity extraction into chunk metadata, NER wired into the incremental sync, a thread-safe `SyncService` with a background loop, and upload functions the M6 UI will call. After M3, `make sync` builds both `fixed-base` and `structure-base` indexes from all sources.

**Prerequisites:** M2 complete (stack up and seeded for the final verification task; unit tests need nothing).

**Design decisions**
- **Token counting:** `approx_tokens(text) = int(len(text.split()) * 1.3) + 1`. Justification: the e5 (XLM-R) tokenizer yields roughly 1.2–1.4 tokens per word for German/English prose; an approximation keeps chunking deterministic and testable without downloading a tokenizer, and the ±15 % error is irrelevant because e5 truncates at 512 tokens anyway. Cap: `MAX_TOKENS = 480` content tokens, leaving room for the prepended heading path and the `passage: ` prefix (≈512 total, as in the spec).
- **Headings:** Markdown `#`-headings from pymupdf4llm, plus lines that consist only of bold text (`**…**`, < 100 chars), which pymupdf4llm emits for bold section titles in the Electric Inc PDFs. Bold-only lines count as level 4.
- **Language for NER:** a stop-word heuristic (`detect_language`) instead of `langdetect` — deterministic, no extra dependency, good enough to choose between two models.
- **NER on CSV/SQL chunks** is regex-only (dates, money, product names): running spaCy over tabular rows is slow and yields noise.
- **Product names:** spaCy's German model has no PRODUCT label, so a CamelCase heuristic (`EcoCharge Pro`, `GridSync Analytics`, `PowerVault Plus`) adds PRODUCT entities in both languages.
- **Concurrency:** `SyncService` serialises sync passes with one lock. Retrieval reads FAISS without that lock (CPython GIL; FAISS add/delete happen between queries in practice). Acceptable for the prototype; noted as a limitation for the Endbericht.

## Contract additions

- `kmu_rag.ingestion.chunking`: `MAX_TOKENS = 480`, `approx_tokens(text) -> int`, `chunk_structure(item) -> list[Document]` (used by `chunk_item(item, "structure")`). Structure chunks set `metadata["heading_path"]` (e.g. `"1. Holiday & Leave Policy > 1.1 Annual Leave Entitlement"`, `"Nachrichten 1–3"`, `"Zeilen 21–40"`, `"Schema"`); `page_content` starts with `"<title> > <heading_path>"` (or the mail/chat/table header block).
- `kmu_rag.ingestion.ner`: `detect_language(text) -> Literal["de","en"]`, `extract(text, use_model: bool = True) -> dict[str, list[str]]`, `set_nlp_loader(loader: Callable[[str], Any] | None)` (test hook). Entity label keys are normalized to `PER, ORG, LOC, DATE, MONEY, PRODUCT`.
- `kmu_rag.ingestion.sync._prepare(docs)` now calls `ner.enrich(docs)`.
- `SyncService` attributes: `last_run: datetime | None`, `last_reports: list[SyncReport]`, `last_error: str | None`, `running: bool` (property), `stop() -> None`. Constructor `SyncService(sync_fn: Callable[[], list[SyncReport]] = sync_all_indexes)`.
- `kmu_rag.ingestion.uploads`: `save_upload(name: str, data: bytes, roles: list[str]) -> SourceItem`, `list_uploads() -> list[dict]` (keys `name, source_id, roles, size, modified`), `delete_upload(name: str) -> bool`, `ALLOWED_SUFFIXES`, `MAX_UPLOAD_BYTES = 50 * 1024 * 1024`. Errors are `ValueError` with a German message (shown in the UI). Uploading does **not** sync; the caller runs `get_sync_service().run_now()`.
- The M1 Streamlit app starts the background sync once per process (`st.cache_resource`); M6 keeps this.
- Dependencies: `spacy>=3.8.3,<3.9`, `de_core_news_md` and `en_core_web_md` 3.8.0 wheels as direct-URL dependencies in `pyproject.toml`.

## File map

| File | Responsibility |
|---|---|
| `app/kmu_rag/ingestion/chunking.py` | + structure chunking |
| `app/kmu_rag/ingestion/ner.py` | entity extraction |
| `app/kmu_rag/ingestion/sync.py` | NER hook, `SyncService`, `get_sync_service` |
| `app/kmu_rag/ingestion/uploads.py` | upload save/list/delete |
| `app/kmu_rag/ui/streamlit_app.py` | start background sync |
| `pyproject.toml` | spaCy + models |
| `tests/ingestion/test_structure_chunking.py`, `test_ner.py`, `test_sync_service.py`, `test_uploads.py`, `test_ner_integration.py` | tests |

---

### Task 1: Structure chunking for documents (Markdown)

**Files:**
- Modify: `app/kmu_rag/ingestion/chunking.py`
- Create: `tests/ingestion/test_structure_chunking.py`

- [ ] **Step 1: Write the failing tests** `tests/ingestion/test_structure_chunking.py`

```python
from kmu_rag.ingestion.chunking import MAX_TOKENS, approx_tokens, chunk_item
from kmu_rag.types import SourceItem

MD = """# Human Resources Policies

Intro text about policies.

## 1. Holiday & Leave Policy

### 1.1 Annual Leave Entitlement

Full-time employees accrue 20 days of paid annual leave per calendar year.

### 1.2 Public Holidays

Electric Inc. observes all national statutory holidays.

## 2. Data Security

Use the VPN for remote access.
"""


def _pdf(text, title="HRPolicies"):
    return SourceItem("file:hr.pdf", "pdf", title, text, ["manager", "user"]).with_hash()


def test_approx_tokens():
    assert approx_tokens("eins zwei drei vier") == 6


def test_heading_paths_and_prefix():
    docs = chunk_item(_pdf(MD), "structure")
    paths = [d.metadata["heading_path"] for d in docs]
    assert paths == [
        "Human Resources Policies",
        "Human Resources Policies > 1. Holiday & Leave Policy > 1.1 Annual Leave Entitlement",
        "Human Resources Policies > 1. Holiday & Leave Policy > 1.2 Public Holidays",
        "Human Resources Policies > 2. Data Security",
    ]
    leave = docs[1]
    assert leave.page_content.startswith("HRPolicies > Human Resources Policies > 1. Holiday & Leave Policy > 1.1")
    assert "20 days of paid annual leave" in leave.page_content
    assert [d.metadata["chunk_id"] for d in docs] == [f"file:hr.pdf#{i}" for i in range(4)]
    assert all(d.metadata["entities"] == {} for d in docs)


def test_bold_only_lines_are_sibling_headings():
    text = "**1. Holiday**\n\nText A\n\n**2. Security**\n\nText B"
    docs = chunk_item(_pdf(text), "structure")
    assert [d.metadata["heading_path"] for d in docs] == ["1. Holiday", "2. Security"]


def test_long_section_is_split_under_cap():
    para = " ".join(["Urlaub"] * 200)
    text = "# Lang\n\n" + "\n\n".join([para] * 6)
    docs = chunk_item(_pdf(text), "structure")
    assert len(docs) >= 3
    for d in docs:
        assert approx_tokens(d.page_content) <= MAX_TOKENS + 30  # + heading prefix
        assert d.metadata["heading_path"] == "Lang"


def test_giant_paragraph_is_split_by_words():
    text = "# X\n\n" + " ".join(f"w{i}" for i in range(2000))
    docs = chunk_item(_pdf(text), "structure")
    assert len(docs) >= 5
    assert all(approx_tokens(d.page_content) <= MAX_TOKENS + 30 for d in docs)


def test_text_without_headings():
    docs = chunk_item(_pdf("Nur ein Absatz ohne Überschrift."), "structure")
    assert len(docs) == 1 and docs[0].metadata["heading_path"] == ""
    assert docs[0].page_content.startswith("HRPolicies\n\nNur ein Absatz")
```

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/ingestion/test_structure_chunking.py -q`
Expected: FAIL — `ImportError: cannot import name 'MAX_TOKENS'`.

- [ ] **Step 3: Implement** — replace `app/kmu_rag/ingestion/chunking.py` entirely

```python
"""Chunking strategies.

fixed:     HEAD baseline (512/128 characters).
structure: headings for documents, whole threads for mail/chat, row groups for tables.
"""
from __future__ import annotations

import re
from typing import Literal

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from kmu_rag.types import SourceItem

FIXED_CHUNK_SIZE = 512   # characters, identical to the Zwischenbericht prototype
FIXED_OVERLAP = 128
MAX_TOKENS = 480         # content tokens per structure chunk (~512 incl. heading + "passage: ")

_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_BOLD_LINE = re.compile(r"^\*\*(.+?)\*\*\s*$")


def approx_tokens(text: str) -> int:
    return int(len(text.split()) * 1.3) + 1


def make_doc(item: SourceItem, index: int, text: str, heading_path: str = "", page: int | None = None) -> Document:
    return Document(
        page_content=text,
        metadata={
            "source_id": item.source_id,
            "source_type": item.type,
            "title": item.title,
            "url": item.url,
            "access_roles": list(item.access_roles),
            "chunk_id": f"{item.source_id}#{index}",
            "heading_path": heading_path,
            "entities": {},
            "page": page,
        },
    )


# ---------------------------------------------------------------- fixed

def chunk_fixed(item: SourceItem) -> list[Document]:
    splitter = RecursiveCharacterTextSplitter(chunk_size=FIXED_CHUNK_SIZE, chunk_overlap=FIXED_OVERLAP)
    parts = [p for p in splitter.split_text(item.text) if p.strip()]
    return [make_doc(item, i, p) for i, p in enumerate(parts)]


# ---------------------------------------------------------------- helpers

def _split_words(text: str, max_tokens: int) -> list[str]:
    words = text.split()
    step = max(1, int(max_tokens / 1.3) - 1)
    return [" ".join(words[i:i + step]) for i in range(0, len(words), step)]


def _pack(units: list[str], max_tokens: int, sep: str = "\n\n") -> list[str]:
    """Greedily pack units into groups under max_tokens; oversized units are split by words."""
    groups: list[str] = []
    current: list[str] = []
    size = 0
    for unit in units:
        pieces = _split_words(unit, max_tokens) if approx_tokens(unit) > max_tokens else [unit]
        for piece in pieces:
            t = approx_tokens(piece)
            if current and size + t > max_tokens:
                groups.append(sep.join(current))
                current, size = [], 0
            current.append(piece)
            size += t
    if current:
        groups.append(sep.join(current))
    return groups


# ---------------------------------------------------------------- documents

def _sections(markdown: str) -> list[tuple[list[str], str]]:
    """[(heading stack, body)] in document order; body may be empty."""
    sections: list[tuple[list[str], str]] = []
    stack: list[tuple[int, str]] = []
    body: list[str] = []

    def flush():
        sections.append(([h for _, h in stack], "\n".join(body).strip()))

    for line in markdown.splitlines():
        m = _HEADING.match(line)
        level, title = (len(m.group(1)), m.group(2).strip("* ").strip()) if m else (None, None)
        if level is None:
            b = _BOLD_LINE.match(line.strip())
            if b and len(b.group(1)) < 100:
                level, title = 4, b.group(1).strip()
        if level is None:
            body.append(line)
            continue
        flush()
        body = []
        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, title))
    flush()
    return [(path, text) for path, text in sections if text]


def _chunk_document(item: SourceItem) -> list[Document]:
    docs: list[Document] = []
    for path, body in _sections(item.text):
        heading_path = " > ".join(path)
        prefix = f"{item.title} > {heading_path}" if heading_path else item.title
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
        for part in _pack(paragraphs, MAX_TOKENS):
            docs.append(make_doc(item, len(docs), f"{prefix}\n\n{part}", heading_path))
    return docs


# ---------------------------------------------------------------- mail / chat / tables

def _chunk_blocks(item: SourceItem, header: str, blocks: list[str], label) -> list[Document]:
    """Pack blocks (messages, posts) under the cap; every chunk repeats the header."""
    budget = max(50, MAX_TOKENS - approx_tokens(header))
    units: list[str] = []
    for block in blocks:  # an oversized single message/post is split by words
        units += _split_words(block, budget) if approx_tokens(block) > budget else [block]
    groups: list[list[str]] = []
    current: list[str] = []
    size = 0
    for unit in units:
        t = approx_tokens(unit)
        if current and size + t > budget:
            groups.append(current)
            current, size = [], 0
        current.append(unit)
        size += t
    if current:
        groups.append(current)
    docs: list[Document] = []
    start = 0
    for group in groups:
        end = start + len(group)
        heading = label(start + 1, end) if len(groups) > 1 else ""
        docs.append(make_doc(item, len(docs), header + "\n\n" + "\n\n".join(group), heading))
        start = end
    return docs


def _chunk_mail(item: SourceItem) -> list[Document]:
    parts = re.split(r"\n(?=--- Nachricht \d+ ---)", item.text)
    header, messages = parts[0].strip(), [p.strip() for p in parts[1:]]
    if not messages:
        return _chunk_document(item)
    return _chunk_blocks(item, header, messages, lambda a, b: f"Nachrichten {a}–{b}")


def _chunk_chat(item: SourceItem) -> list[Document]:
    header_lines: list[str] = []
    posts: list[str] = []
    for line in item.text.split("\n"):
        if line.startswith("["):
            posts.append(line)
        elif posts:
            posts[-1] += "\n" + line  # multi-line post continues
        else:
            header_lines.append(line)
    header = "\n".join(l for l in header_lines if l.strip())
    return _chunk_blocks(item, header, posts, lambda a, b: f"Beiträge {a}–{b}")


def _chunk_table(item: SourceItem) -> list[Document]:
    parts = re.split(r"\n(?=## Zeilen )", item.text)
    header, groups = parts[0].strip(), [p.strip() for p in parts[1:]]
    docs = [make_doc(item, 0, f"{item.title}\n\n{header}", "Schema")]
    for group in groups:
        first_line, _, rest = group.partition("\n")
        heading = first_line.removeprefix("## ").strip()
        docs.append(make_doc(item, len(docs), f"{header}\n\n{heading}\n{rest}", heading))
    return docs


def chunk_structure(item: SourceItem) -> list[Document]:
    if not item.text.strip():
        return []
    if item.type == "mail":
        return _chunk_mail(item)
    if item.type == "chat":
        return _chunk_chat(item)
    if item.type in ("csv", "sql"):
        return _chunk_table(item)
    return _chunk_document(item)


def chunk_item(item: SourceItem, mode: Literal["fixed", "structure"]) -> list[Document]:
    if mode == "fixed":
        return chunk_fixed(item)
    if mode == "structure":
        return chunk_structure(item)
    raise ValueError(f"Unknown chunking mode: {mode}")
```

- [ ] **Step 4: Run to verify they pass**

Run: `uv run pytest tests/ingestion/test_structure_chunking.py tests/ingestion/test_chunking.py -q`
Expected: all pass (`6 passed` + `3 passed`). Note: `test_unknown_mode` from M1 still raises for `"magic"`.

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/ingestion/chunking.py tests/ingestion/test_structure_chunking.py
git commit -m "feat: structure-aware chunking for documents (heading paths, token cap)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Structure chunking for mail, chat and tables

**Files:**
- Modify: `tests/ingestion/test_structure_chunking.py` (append)

The implementation already exists from Task 1 (`_chunk_mail`, `_chunk_chat`, `_chunk_table`); this task pins the behaviour with tests using connector-shaped text.

- [ ] **Step 1: Append the tests**

```python
from kmu_rag.access import AccessPolicy
from kmu_rag.connectors.csv import csv_item
from kmu_rag.connectors.imap import ParsedMail, thread_item
from kmu_rag.connectors.mattermost import threads_from_posts


def _mail_item(n_messages, body="Kurzer Text."):
    mails = [ParsedMail(uid=str(i), folder="INBOX", message_id=f"<t.{i}@x>" if i else "<t@x>",
                        in_reply_to=None if i == 0 else (f"<t.{i - 1}@x>" if i > 1 else "<t@x>"),
                        subject="Betriebsausflug", sender="Peggy <p@x>", body=body)
             for i in range(n_messages)]
    return thread_item(mails, AccessPolicy(), "http://rc")


def test_short_mail_thread_is_one_chunk():
    docs = chunk_item(_mail_item(3), "structure")
    assert len(docs) == 1
    assert docs[0].page_content.startswith("Betreff: Betriebsausflug\nOrdner: INBOX")
    assert docs[0].page_content.count("--- Nachricht") == 3
    assert docs[0].metadata["heading_path"] == ""


def test_long_mail_thread_splits_by_message_and_repeats_header():
    docs = chunk_item(_mail_item(6, body=" ".join(["Wort"] * 150)), "structure")
    assert len(docs) >= 2
    assert all(d.page_content.startswith("Betreff: Betriebsausflug") for d in docs)
    assert docs[0].metadata["heading_path"].startswith("Nachrichten 1–")
    total = sum(d.page_content.count("--- Nachricht") for d in docs)
    assert total == 6


def test_chat_thread_chunk():
    channel = {"id": "c", "name": "support", "display_name": "Support", "type": "O"}
    posts = {"order": ["a", "b"], "posts": {
        "a": {"id": "a", "root_id": "", "user_id": "u", "message": "Reset-Taste 10 Sekunden halten.", "type": "",
              "create_at": 1772000000000, "update_at": 1772000000000, "props": {"thread_key": "s4-reset"}},
        "b": {"id": "b", "root_id": "a", "user_id": "u", "message": "Danach neu koppeln.", "type": "",
              "create_at": 1772000100000, "update_at": 1772000100000, "props": {}}}}
    item = threads_from_posts(channel, posts, {"u": "Mallory Fischer"}, "t", "http://mm", AccessPolicy())[0]
    docs = chunk_item(item, "structure")
    assert len(docs) == 1
    assert docs[0].page_content.startswith("Kanal: #Support")
    assert "Mallory Fischer: Reset-Taste 10 Sekunden halten." in docs[0].page_content
    assert "Danach neu koppeln." in docs[0].page_content


def test_csv_schema_chunk_plus_row_groups(tmp_path):
    p = tmp_path / "sales.csv"
    p.write_text("ID,Produkt,Betrag\n" + "\n".join(f"{i},EcoCharge Pro,{i * 10}" for i in range(1, 46)), encoding="utf-8")
    docs = chunk_item(csv_item(p, AccessPolicy(), False), "structure")
    assert [d.metadata["heading_path"] for d in docs] == ["Schema", "Zeilen 1–20", "Zeilen 21–40", "Zeilen 41–45"]
    assert "Spalten: ID, Produkt, Betrag" in docs[0].page_content
    assert docs[3].page_content.startswith("Tabelle: sales.csv")
    assert "Zeilen 41–45\nID,Produkt,Betrag\n41,EcoCharge Pro,410" in docs[3].page_content
```

- [ ] **Step 2: Run**

Run: `uv run pytest tests/ingestion/test_structure_chunking.py -q`
Expected: `10 passed`. If a test fails, fix `chunking.py` (not the test) unless the test contradicts the connector text format from M2.

- [ ] **Step 3: Commit**

```bash
git add tests/ingestion/test_structure_chunking.py
git commit -m "test: structure chunking for mail threads, chat threads and tables

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: NER module

**Files:**
- Create: `app/kmu_rag/ingestion/ner.py`, `tests/ingestion/test_ner.py`

- [ ] **Step 1: Write the failing tests** `tests/ingestion/test_ner.py`

```python
from dataclasses import dataclass

import pytest
from langchain_core.documents import Document

from kmu_rag.ingestion import ner


@dataclass
class Ent:
    text: str
    label_: str


class FakeNlp:
    def __init__(self, ents):
        self.ents_ = ents

    def __call__(self, text):
        return type("Doc", (), {"ents": self.ents_})()


@pytest.fixture(autouse=True)
def reset_loader():
    yield
    ner.set_nlp_loader(None)


def test_detect_language():
    assert ner.detect_language("Bitte meldet euch bis Freitag für den Ausflug an, wir fahren mit dem Bus.") == "de"
    assert ner.detect_language("Full-time employees accrue 20 days of paid leave and the policy is clear.") == "en"


def test_regex_entities_without_model():
    ner.set_nlp_loader(lambda name: (_ for _ in ()).throw(OSError("model missing")))
    e = ner.extract("Angebot über 45.408 € am 03.02.2026 für 40 EcoCharge Pro, Umsatz 31,4 Mio. €.")
    assert "03.02.2026" in e["DATE"]
    assert "45.408 €" in e["MONEY"] and "31,4 Mio. €" in e["MONEY"]
    assert "EcoCharge Pro" in e["PRODUCT"]


def test_model_entities_are_normalized_and_deduped():
    loaded = []

    def loader(name):
        loaded.append(name)
        return FakeNlp([Ent("Peggy Brunner", "PER"), Ent("Electric Inc.", "ORG"), Ent("Peggy Brunner", "PER"),
                        Ent("Innsbruck", "LOC")])

    ner.set_nlp_loader(loader)
    e = ner.extract("Peggy Brunner von Electric Inc. lädt alle nach Innsbruck ein, bitte bis Freitag melden.")
    assert loaded == ["de_core_news_md"]
    assert e["PER"] == ["Peggy Brunner"] and e["ORG"] == ["Electric Inc."] and e["LOC"] == ["Innsbruck"]


def test_english_label_mapping():
    ner.set_nlp_loader(lambda name: FakeNlp([Ent("Walter", "PERSON"), Ent("Austria", "GPE"), Ent("April 2025", "DATE")]))
    e = ner.extract("The employees of the company are located in Austria and the launch was in April 2025.")
    assert e["PER"] == ["Walter"] and e["LOC"] == ["Austria"] and "April 2025" in e["DATE"]


def test_enrich_and_entity_text_skip_model_for_tables():
    calls = []
    ner.set_nlp_loader(lambda name: calls.append(name) or FakeNlp([Ent("X", "ORG")]))
    table = Document(page_content="Tabelle: product_sales\n2025-04 | EcoCharge Pro | 1290 €",
                     metadata={"source_type": "sql", "entities": {}})
    ner.enrich([table])
    assert calls == []
    assert "EcoCharge Pro" in table.metadata["entities"]["PRODUCT"]
    assert "EcoCharge Pro" in ner.entity_text(table)


def test_enrich_never_raises():
    ner.set_nlp_loader(lambda name: (_ for _ in ()).throw(ImportError("no spacy")))
    d = Document(page_content="Nur Text ohne Entitäten und ohne Zahlen hier.", metadata={"source_type": "pdf", "entities": {}})
    ner.enrich([d])
    assert d.metadata["entities"] == {}
```

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/ingestion/test_ner.py -q`
Expected: FAIL — `ImportError: cannot import name 'ner'`.

- [ ] **Step 3: Implement** `app/kmu_rag/ingestion/ner.py`

```python
"""NLP information extraction: spaCy NER + regexes for dates, amounts and product names."""
from __future__ import annotations

import logging
import re
from typing import Any, Callable, Literal

from langchain_core.documents import Document

log = logging.getLogger(__name__)

MODELS = {"de": "de_core_news_md", "en": "en_core_web_md"}
LABELS = {"PER": "PER", "PERSON": "PER", "ORG": "ORG", "LOC": "LOC", "GPE": "LOC",
          "DATE": "DATE", "MONEY": "MONEY", "PRODUCT": "PRODUCT"}
REGEX_ONLY_TYPES = {"csv", "sql"}
MAX_PER_LABEL = 20

_DE = {"der", "die", "das", "und", "ist", "nicht", "mit", "für", "wir", "bitte", "eine", "auf", "von", "den", "dem", "ich", "es"}
_EN = {"the", "and", "is", "of", "to", "for", "with", "are", "our", "will", "be", "in", "on", "this", "that"}
_MONTHS = ("Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember|"
           "January|February|March|May|June|July|October|December")
_DATE_RE = re.compile(rf"\b\d{{1,2}}\.\d{{1,2}}\.(?:\d{{4}})?|\b\d{{4}}-\d{{2}}-\d{{2}}\b|\b(?:{_MONTHS})\s+\d{{4}}\b")
_MONEY_RE = re.compile(
    r"€\s?\d[\d.,]*(?:\s?(?:Mio\.|Millionen|million))?"
    r"|\b\d[\d.,]*(?:\s?(?:Mio\.|Millionen|million))?\s?(?:€|Euro\b|EUR\b)"
)
_PRODUCT_RE = re.compile(r"\b[A-Z][a-z]+[A-Z][a-z]+(?:\s(?:Pro|Plus|Analytics|Max|\d+))?(?:™)?")

_loader: Callable[[str], Any] | None = None
_models: dict[str, Any] = {}


def set_nlp_loader(loader: Callable[[str], Any] | None) -> None:
    global _loader
    _loader = loader
    _models.clear()


def _load(name: str):
    if _loader is not None:
        return _loader(name)
    import spacy

    return spacy.load(name, disable=["parser", "lemmatizer"])


def _nlp(lang: str):
    if lang not in _models:
        try:
            _models[lang] = _load(MODELS[lang])
        except (ImportError, OSError) as exc:
            log.warning("spaCy model %s unavailable (%s) - regex entities only", MODELS[lang], exc)
            _models[lang] = None
    return _models[lang]


def detect_language(text: str) -> Literal["de", "en"]:
    words = re.findall(r"[a-zäöüß]+", text.lower())
    de = sum(w in _DE for w in words)
    en = sum(w in _EN for w in words)
    return "de" if de >= en else "en"


def _add(result: dict[str, list[str]], label: str, value: str) -> None:
    value = value.strip().rstrip(",;:")
    if not value:
        return
    bucket = result.setdefault(label, [])
    if value not in bucket and len(bucket) < MAX_PER_LABEL:
        bucket.append(value)


def extract(text: str, use_model: bool = True) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    for m in _DATE_RE.finditer(text):
        _add(result, "DATE", m.group(0))
    for m in _MONEY_RE.finditer(text):
        _add(result, "MONEY", m.group(0))
    for m in _PRODUCT_RE.finditer(text):
        _add(result, "PRODUCT", m.group(0).replace("™", ""))
    if use_model:
        nlp = _nlp(detect_language(text))
        if nlp is not None:
            for ent in nlp(text[:20000]).ents:
                label = LABELS.get(ent.label_)
                if label:
                    _add(result, label, ent.text)
    return result


def enrich(docs: list[Document]) -> None:
    for doc in docs:
        try:
            use_model = doc.metadata.get("source_type") not in REGEX_ONLY_TYPES
            doc.metadata["entities"] = extract(doc.page_content, use_model=use_model)
        except Exception as exc:  # NER must never break ingestion
            log.warning("NER failed for %s: %s", doc.metadata.get("chunk_id"), exc)
            doc.metadata.setdefault("entities", {})


def entity_text(doc: Document) -> str:
    return " ".join(v for values in doc.metadata.get("entities", {}).values() for v in values)
```

- [ ] **Step 4: Run to verify they pass**

Run: `uv run pytest tests/ingestion/test_ner.py -q`
Expected: `6 passed`.

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/ingestion/ner.py tests/ingestion/test_ner.py
git commit -m "feat: NER enrichment (spaCy de/en + regex dates, amounts, products)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: spaCy dependencies and NER in the sync pipeline

**Files:**
- Modify: `pyproject.toml`, `app/kmu_rag/ingestion/sync.py`, `tests/conftest.py`
- Create: `tests/ingestion/test_ner_integration.py`
- Modify: `tests/ingestion/test_sync.py` (append)

- [ ] **Step 1: Add dependencies**

Run:
```bash
uv add "spacy>=3.8.3,<3.9" \
  "de-core-news-md @ https://github.com/explosion/spacy-models/releases/download/de_core_news_md-3.8.0/de_core_news_md-3.8.0-py3-none-any.whl" \
  "en-core-web-md @ https://github.com/explosion/spacy-models/releases/download/en_core_web_md-3.8.0/en_core_web_md-3.8.0-py3-none-any.whl"
```
Expected: `pyproject.toml` lists the three dependencies, `uv.lock` updated, packages installed.

- [ ] **Step 2: Keep unit tests model-free** — in `tests/conftest.py`, inside `isolated_env` right after `embeddings.set_embedder_factory(...)`, add:

```python
    from kmu_rag.ingestion import ner

    ner.set_nlp_loader(lambda name: (_ for _ in ()).throw(OSError("spaCy disabled in unit tests")))
```
and in the teardown part (after `yield`) add `ner.set_nlp_loader(None)`.

- [ ] **Step 3: Append the failing test** to `tests/ingestion/test_sync.py`

```python
def test_sync_enriches_entities():
    c = StaticConnector([("file:a", "Angebot über 45.408 € für EcoCharge Pro am 03.02.2026")])
    sync.sync_index("fixed-base", [c])
    doc = get_store("fixed-base").all_docs()[0]
    assert "EcoCharge Pro" in doc.metadata["entities"]["PRODUCT"]
    assert "03.02.2026" in doc.metadata["entities"]["DATE"]


def test_structure_index_sync():
    c = StaticConnector([("file:a", "# Titel\n\n## Abschnitt\n\nInhalt des Abschnitts.")])
    report = sync.sync_index("structure-base", [c])
    assert report.added == ["file:a"]
    doc = get_store("structure-base").all_docs()[0]
    assert doc.metadata["heading_path"] == "Titel > Abschnitt"
```

- [ ] **Step 4: Run to verify it fails**

Run: `uv run pytest tests/ingestion/test_sync.py -q`
Expected: `test_sync_enriches_entities` FAILS with `KeyError: 'PRODUCT'` (entities still `{}`); `test_structure_index_sync` passes.

- [ ] **Step 5: Implement** — in `app/kmu_rag/ingestion/sync.py` replace `_prepare` and add the import

```python
from kmu_rag.ingestion.ner import enrich
```

```python
def _prepare(docs):
    """Chunk post-processing: NER entities into metadata (regex fallback if spaCy is missing)."""
    enrich(docs)
    return docs
```

- [ ] **Step 6: Write the real-model integration test** `tests/ingestion/test_ner_integration.py`

```python
"""Real spaCy models. Run: uv run pytest -m integration tests/ingestion/test_ner_integration.py -q"""
import pytest

from kmu_rag.ingestion import ner

pytestmark = pytest.mark.integration


def test_real_models():
    ner.set_nlp_loader(None)
    de = ner.extract("Peggy Brunner lädt alle Mitarbeitenden von Electric Inc. zum Ausflug an den Achensee ein.")
    assert "Peggy Brunner" in de.get("PER", [])
    en = ner.extract("Electric Inc. delivered €120 million in revenue in 2025, said the CEO in Vienna.")
    assert any("Electric" in o for o in en.get("ORG", []))
```

- [ ] **Step 7: Run unit + integration**

Run: `uv run pytest -q && uv run pytest -m integration tests/ingestion/test_ner_integration.py -q`
Expected: unit suite all green; integration `1 passed`.

- [ ] **Step 8: Commit**

```bash
git add pyproject.toml uv.lock app/kmu_rag/ingestion/sync.py tests/conftest.py tests/ingestion/test_sync.py tests/ingestion/test_ner_integration.py
git commit -m "feat: spaCy models and NER enrichment in the sync pipeline

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: SyncService (lock + background loop)

**Files:**
- Modify: `app/kmu_rag/ingestion/sync.py` (append)
- Create: `tests/ingestion/test_sync_service.py`

- [ ] **Step 1: Write the failing tests** `tests/ingestion/test_sync_service.py`

```python
import threading
import time

import pytest

from kmu_rag.ingestion.sync import SyncReport, SyncService, get_sync_service


def test_run_now_records_reports():
    svc = SyncService(lambda: [SyncReport("fixed-base", added=["file:a"], chunks=3)])
    reports = svc.run_now()
    assert reports[0].added == ["file:a"]
    assert svc.last_reports == reports and svc.last_run is not None and svc.last_error is None


def test_run_now_is_serialised():
    active = {"n": 0, "max": 0}

    def slow():
        active["n"] += 1
        active["max"] = max(active["max"], active["n"])
        time.sleep(0.05)
        active["n"] -= 1
        return []

    svc = SyncService(slow)
    threads = [threading.Thread(target=svc.run_now) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert active["max"] == 1


def test_error_is_recorded_and_reraised():
    def broken():
        raise RuntimeError("kaputt")

    svc = SyncService(broken)
    with pytest.raises(RuntimeError):
        svc.run_now()
    assert svc.last_error == "kaputt"


def test_background_loop_runs_and_stops():
    calls = []
    svc = SyncService(lambda: calls.append(1) or [])
    svc.start_background(0.02)
    svc.start_background(0.02)  # second call is a no-op
    time.sleep(0.15)
    svc.stop()
    assert not svc.running
    assert len(calls) >= 2


def test_singleton():
    assert get_sync_service() is get_sync_service()
```

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/ingestion/test_sync_service.py -q`
Expected: FAIL — `ImportError: cannot import name 'SyncService'`.

- [ ] **Step 3: Append to** `app/kmu_rag/ingestion/sync.py` (add `import threading` and `from datetime import datetime, timezone` and `from typing import Callable` to the imports at the top)

```python
class SyncService:
    """Serialises sync passes and optionally runs them periodically in a daemon thread."""

    def __init__(self, sync_fn: Callable[[], list[SyncReport]] = sync_all_indexes):
        self._sync_fn = sync_fn
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.last_run: datetime | None = None
        self.last_reports: list[SyncReport] = []
        self.last_error: str | None = None

    def run_now(self) -> list[SyncReport]:
        with self._lock:
            try:
                reports = self._sync_fn()
                self.last_reports = reports
                self.last_error = None
                return reports
            except Exception as exc:
                self.last_error = str(exc)
                log.exception("Sync failed")
                raise
            finally:
                self.last_run = datetime.now(timezone.utc)

    def start_background(self, interval_s: float) -> None:
        if self.running:
            return
        self._stop.clear()

        def loop():
            while not self._stop.wait(interval_s):
                try:
                    self.run_now()
                except Exception:
                    pass  # already logged and recorded in last_error

        self._thread = threading.Thread(target=loop, name="kmu-rag-sync", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()


_service: SyncService | None = None


def get_sync_service() -> SyncService:
    global _service
    if _service is None:
        _service = SyncService()
    return _service
```

- [ ] **Step 4: Run to verify they pass**

Run: `uv run pytest tests/ingestion/test_sync_service.py -q`
Expected: `5 passed`.

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/ingestion/sync.py tests/ingestion/test_sync_service.py
git commit -m "feat: SyncService with lock and background interval loop

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Uploads

**Files:**
- Create: `app/kmu_rag/ingestion/uploads.py`, `tests/ingestion/test_uploads.py`

- [ ] **Step 1: Write the failing tests** `tests/ingestion/test_uploads.py`

```python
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
```

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/ingestion/test_uploads.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'kmu_rag.ingestion.uploads'`.

Note: `test_upload_then_sync_indexes_it_with_roles` passes an explicit `FileConnector` so the unit test never talks to a running GreenMail/Mattermost (the defaults point at localhost).

- [ ] **Step 3: Implement** `app/kmu_rag/ingestion/uploads.py`

```python
"""User uploads: store file in data/uploads, remember chosen roles in var/uploads.json."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from kmu_rag.access import AccessPolicy
from kmu_rag.connectors.csv import csv_item
from kmu_rag.connectors.files import file_item
from kmu_rag.settings import get_settings
from kmu_rag.types import ROLES, SourceItem

ALLOWED_SUFFIXES = {".pdf", ".txt", ".md", ".docx", ".csv"}
MAX_UPLOAD_BYTES = 50 * 1024 * 1024


def _overrides_path() -> Path:
    return get_settings().var_dir / "uploads.json"


def _read_overrides() -> dict[str, list[str]]:
    path = _overrides_path()
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _write_overrides(data: dict[str, list[str]]) -> None:
    path = _overrides_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def _source_id(name: str) -> str:
    return f"csv:{name}" if name.lower().endswith(".csv") else f"file:{name}"


def save_upload(name: str, data: bytes, roles: list[str]) -> SourceItem:
    s = get_settings()
    clean = Path(name).name
    suffix = Path(clean).suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise ValueError(f"Dateityp {suffix or '(keiner)'} nicht unterstützt. Erlaubt: {', '.join(sorted(ALLOWED_SUFFIXES))}")
    if not roles or any(r not in ROLES for r in roles):
        raise ValueError(f"Bitte mindestens eine gültige Rolle wählen ({', '.join(ROLES)}).")
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("Datei ist größer als 50 MB.")
    for existing in (s.data_dir / "documents" / clean, s.data_dir / "structured" / clean):
        if existing.exists():
            raise ValueError(f"Eine Quelle mit dem Namen {clean} existiert bereits.")
    path = s.data_dir / "uploads" / clean
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    overrides = _read_overrides()
    overrides[_source_id(clean)] = sorted(set(roles), key=ROLES.index)
    _write_overrides(overrides)
    policy = AccessPolicy.load()
    return csv_item(path, policy, True) if suffix == ".csv" else file_item(path, policy, True)


def list_uploads() -> list[dict]:
    directory = get_settings().data_dir / "uploads"
    overrides = _read_overrides()
    result = []
    for path in sorted(directory.iterdir()) if directory.exists() else []:
        if not path.is_file() or path.suffix.lower() not in ALLOWED_SUFFIXES:
            continue
        sid = _source_id(path.name)
        result.append({"name": path.name, "source_id": sid, "roles": overrides.get(sid, list(ROLES)),
                       "size": path.stat().st_size,
                       "modified": datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds")})
    return result


def delete_upload(name: str) -> bool:
    clean = Path(name).name
    path = get_settings().data_dir / "uploads" / clean
    overrides = _read_overrides()
    removed_override = overrides.pop(_source_id(clean), None) is not None
    _write_overrides(overrides)
    if path.exists():
        path.unlink()
        return True
    return removed_override
```

- [ ] **Step 4: Run to verify they pass**

Run: `uv run pytest tests/ingestion/test_uploads.py -q`
Expected: `5 passed`.

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/ingestion/uploads.py tests/ingestion/test_uploads.py
git commit -m "feat: upload save/list/delete with per-file role override

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: Start background sync in the app

**Files:**
- Modify: `app/kmu_rag/ui/streamlit_app.py`

- [ ] **Step 1: Add the background start** — in `app/kmu_rag/ui/streamlit_app.py`, add these imports below the existing `from kmu_rag...` imports:

```python
from kmu_rag.ingestion.sync import get_sync_service
from kmu_rag.settings import get_settings
```

and directly after `st.title("KMU-Wissensassistent")` add:

```python
@st.cache_resource
def _start_background_sync():
    service = get_sync_service()
    service.start_background(get_settings().sync_interval_s)
    return service


sync_service = _start_background_sync()
```

and inside the `with st.sidebar:` block, after the `st.caption(...)` line, add:

```python
    if sync_service.last_run:
        st.caption(f"Letzte Synchronisation: {sync_service.last_run:%d.%m.%Y %H:%M} UTC")
    if st.button("Jetzt synchronisieren"):
        with st.spinner("Synchronisiere Quellen …"):
            for report in sync_service.run_now():
                st.caption(report.summary())
```

- [ ] **Step 2: Verify it boots headless**

Run:
```bash
PYTHONPATH=app timeout 30 uv run streamlit run app/kmu_rag/ui/streamlit_app.py --server.headless true --server.port 8599 >/tmp/st.log 2>&1 &
sleep 15; curl -s http://localhost:8599/_stcore/health; echo; kill %1 2>/dev/null; grep -i "traceback" /tmp/st.log || echo "no traceback"
```
Expected: `ok` and `no traceback`.

- [ ] **Step 3: Commit**

```bash
git add app/kmu_rag/ui/streamlit_app.py
git commit -m "feat: background sync and manual sync button in the app

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: Full index build and inspection (manual gate)

**Files:** none (verification; record in STATE.md)

- [ ] **Step 1: Stack up and seeded**

Run: `docker compose ps --format '{{.Service}} {{.State}}' && make seed`
Expected: services running; seed reports `0` new messages/posts if already seeded (re-seeds GreenMail after a restart).

- [ ] **Step 2: Build all available indexes**

Run: `rm -rf var/index && make sync`
Expected: two lines (the fine-tuned index is skipped until M7):
```
fixed-base: +49 ~0 -0 (<n1> chunks, … ms)
structure-base: +49 ~0 -0 (<n2> chunks, … ms)
```

- [ ] **Step 3: Inspect structure chunks**

```bash
PYTHONPATH=app:. uv run python - <<'EOF'
from collections import Counter
from kmu_rag.ingestion.store import get_store
docs = get_store("structure-base").all_docs()
print(Counter(d.metadata["source_type"] for d in docs))
hr = [d for d in docs if d.metadata["source_id"] == "file:HRPolicies_ElectricInc.pdf"]
for d in hr[:5]:
    print(repr(d.metadata["heading_path"]), d.metadata["entities"].get("DATE", [])[:3])
mail = next(d for d in docs if d.metadata["source_id"] == "mail:Vertrieb/m04-stadtwerke")
print(mail.page_content[:300]); print(mail.metadata["entities"])
EOF
```
Expected: counter contains all five source types; HR chunks show non-empty heading paths like `'1. Holiday & Leave Policy > 1.1 Annual Leave Entitlement'` (exact strings depend on pymupdf4llm's heading detection — if all heading paths are empty, inspect `pymupdf4llm.to_markdown("data/documents/HRPolicies_ElectricInc.pdf")[:1500]` and adjust `_HEADING`/`_BOLD_LINE` in `chunking.py` to match the emitted heading syntax, add a test with that real snippet, and record the change in STATE.md); the mail chunk starts with `Betreff: Angebot Stadtwerke Innsbruck` and its entities include `MONEY` (`45.408 €`) and `PRODUCT` (`EcoCharge Pro`).

- [ ] **Step 4: Answer with structure chunks**

Run: `PYTHONPATH=app:. uv run python -m kmu_rag.answer "Bis wann muss ich mich für den Betriebsausflug anmelden?" --role user --preset R1`
Expected: JSON answer mentioning `15.05.2026`, with `mail:INBOX/m01-betriebsausflug` among the sources. (R1 uses dense retrieval only; hybrid arrives in M4.)

- [ ] **Step 5: Upload + sync round trip**

```bash
PYTHONPATH=app:. uv run python - <<'EOF'
from kmu_rag.ingestion.uploads import save_upload, delete_upload
from kmu_rag.ingestion.sync import get_sync_service
save_upload("Testnotiz.txt", "Die Kantine ist am 24.12.2026 geschlossen.".encode(), ["user", "manager"])
print([r.summary() for r in get_sync_service().run_now()])
delete_upload("Testnotiz.txt")
print([r.summary() for r in get_sync_service().run_now()])
EOF
```
Expected: first line shows `+1 ~0 -0` for both indexes; second line `+0 ~0 -1` for both.

- [ ] **Step 6: Record and commit state**

Record chunk counts per index/type, heading-detection observations and any regex adjustments in `docs/superpowers/plans/2026-12-13-endbericht/STATE.md` and commit.

> **Milestone: M3 Ingestion and Sync** - state must be checkpointed here before continuing.
