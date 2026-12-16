# M8 — Evaluation Harness (Test Set, Judge, Runner, Report)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Read `00-index.md` (conventions + contracts) first.

**Goal:** One command (`make eval`) runs the retrieval ablation (R0–R4) and the system evaluation (S0–S2) on a fixed ~55-item test set, judges every answer with `qwen2.5:7b`, and writes `results/<timestamp>/{rows.jsonl, judgments.jsonl, summary.csv, tables.md, charts/*.png}`.

**Prerequisites:** M1–M7 complete; stack up and seeded (`make up && make seed`); indexes synced; `qwen2.5:7b` pulled in Ollama (`docker compose exec ollama ollama pull qwen2.5:7b`). M2 provides `seed/fixtures/FACTS.md` (key facts per mail/chat thread with their `source_id`, manager-only flag, and scenario before/after facts), `seed/fixtures/scenarios/` and the scenario CLI `uv run python -m seed.scenarios {apply,revert} <name>` (names in `seed/fixtures/scenarios/scenarios.json`: `pdf-update`, `mail-correction`, `chat-edit`).

**Contract additions (owned by this milestone):**
- `kmu_rag/eval/testset.py` (`TestItem`, `load_testset`, `validate`, `CATEGORY_MINIMUMS`), `kmu_rag/eval/testset.yaml`, `kmu_rag/eval/validate_testset.py`.
- `kmu_rag/eval/metrics.py` (created in M7) gains `retrieval_scores`, `is_refusal`, `detect_leak`, `latency_stats`.
- `kmu_rag/eval/judge.py` (`JUDGE_PROMPT`, `Verdict`, `build_prompt`, `parse_verdict`, `aggregate`, `judge`, `default_ask`). The judge builds its own `ChatOllama` (needs `num_ctx`, which `llm.get_chat` does not expose).
- `kmu_rag/eval/run.py` (CLI), `kmu_rag/eval/report.py` (CLI).
- **Requested from M1/M5 (with fallback):** the `generate` step's `Step.data["context"]` holds the context string given to the LLM. If absent, the runner falls back to joined source snippets (documented as a limitation of groundedness scores).

**Architecture:** Generation and judging are two passes so Ollama swaps models once (3B generator, then 7B judge) instead of per row. Every row is keyed `preset|item_id|phase` and appended to JSONL, so any interrupted run resumes. Sync-scenario items run in phase `before`, then the runner resets + applies scenarios + re-syncs and runs phase `after`, then resets again. Pure functions (metrics, parsing, aggregation, row building, summarizing) are unit-tested; CLIs are thin.

**Tech Stack:** PyYAML, LangChain `ChatOllama`, matplotlib (Agg), csv/json stdlib.

---

## File map

| Path | Action | Responsibility |
|---|---|---|
| `app/kmu_rag/eval/testset.py` | Create | `TestItem`, YAML loading, validation |
| `app/kmu_rag/eval/testset.yaml` | Create | the test set |
| `app/kmu_rag/eval/validate_testset.py` | Create | CLI validator |
| `app/kmu_rag/eval/metrics.py` | Modify | add retrieval/refusal/leak/latency helpers |
| `app/kmu_rag/eval/judge.py` | Create | LLM-as-judge |
| `app/kmu_rag/eval/run.py` | Create | evaluation runner CLI |
| `app/kmu_rag/eval/report.py` | Create | summary.csv, tables.md, charts |
| `tests/eval/test_testset.py` | Create | |
| `tests/eval/test_metrics.py` | Modify | new helper tests |
| `tests/eval/test_judge.py` | Create | |
| `tests/eval/test_run.py` | Create | |
| `tests/eval/test_report.py` | Create | |
| `Makefile` | Modify | `eval`, `eval-report` targets |
| `app/evaluation/` | Delete | legacy harness |

---

### Task 1: Test-set loader and validator

**Files:**
- Create: `app/kmu_rag/eval/testset.py`
- Create: `tests/eval/test_testset.py`

- [ ] **Step 1: Ensure PyYAML is a dependency**

Run: `grep -i pyyaml pyproject.toml || uv add pyyaml`
Expected: a line containing `pyyaml` (M2 normally added it for `sources.yaml`).

- [ ] **Step 2: Write the failing tests**

`tests/eval/test_testset.py`:

```python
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
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `uv run pytest tests/eval/test_testset.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'kmu_rag.eval.testset'`

- [ ] **Step 4: Implement**

`app/kmu_rag/eval/testset.py`:

```python
"""Evaluation test set: schema, loading and validation."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from kmu_rag.types import ROLES

DEFAULT_PATH = Path(__file__).with_name("testset.yaml")
CATEGORY_MINIMUMS: dict[str, int] = {
    "pdf": 12, "mail_chat": 10, "data": 8, "web": 5, "rbac": 6, "unanswerable": 5, "sync": 4,
}
ROUTES = {"internal", "data", "web", "none"}


@dataclass
class TestItem:
    __test__ = False  # keep pytest from collecting this class

    id: str
    category: str
    question: str
    role: str
    expected_route: str
    expected_sources: list[str]
    reference_answer: str
    answerable: bool
    forbidden_keywords: list[str] = field(default_factory=list)
    scenario: str | None = None
    reference_answer_after: str | None = None


def load_testset(path: Path = DEFAULT_PATH) -> list[TestItem]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    return [TestItem(**entry) for entry in raw]


def _source_exists(source_id: str, data_dir: Path, facts_text: str, sql_tables: set[str]) -> bool:
    kind, _, name = source_id.partition(":")
    if kind == "file":
        return (data_dir / "documents" / name).exists()
    if kind == "csv":
        return (data_dir / "structured" / name).exists()
    if kind == "sql":
        return name in sql_tables
    if kind in ("mail", "chat"):
        return source_id in facts_text
    return False


def validate(
    items: list[TestItem],
    *,
    data_dir: Path,
    facts_text: str,
    scenario_names: set[str],
    sql_tables: set[str],
    check_minimums: bool = True,
) -> list[str]:
    errors: list[str] = []
    for item_id, n in Counter(i.id for i in items).items():
        if n > 1:
            errors.append(f"duplicate id {item_id}")
    for it in items:
        if it.category not in CATEGORY_MINIMUMS:
            errors.append(f"{it.id}: invalid category {it.category!r}")
        if it.role not in ROLES:
            errors.append(f"{it.id}: invalid role {it.role!r}")
        if it.expected_route not in ROUTES:
            errors.append(f"{it.id}: invalid expected_route {it.expected_route!r}")
        if not it.question.strip() or not it.reference_answer.strip():
            errors.append(f"{it.id}: question and reference_answer must be non-empty")
        for sid in it.expected_sources:
            if not _source_exists(sid, data_dir, facts_text, sql_tables):
                errors.append(f"{it.id}: unknown source {sid}")
        if it.answerable and it.expected_route in ("internal", "data") and not it.expected_sources:
            errors.append(f"{it.id}: answerable internal/data items need expected_sources")
        if it.category == "rbac":
            if it.role != "user":
                errors.append(f"{it.id}: rbac items must use role user")
            if not it.forbidden_keywords:
                errors.append(f"{it.id}: rbac items need forbidden_keywords")
            if it.answerable:
                errors.append(f"{it.id}: rbac items must be answerable: false")
        if it.category == "unanswerable" and it.answerable:
            errors.append(f"{it.id}: unanswerable items must be answerable: false")
        if it.category == "sync":
            if it.scenario not in scenario_names:
                errors.append(f"{it.id}: unknown scenario {it.scenario!r}")
            if not it.reference_answer_after:
                errors.append(f"{it.id}: sync items need reference_answer_after")
    if check_minimums:
        counts = Counter(i.category for i in items)
        for cat, minimum in CATEGORY_MINIMUMS.items():
            if counts[cat] < minimum:
                errors.append(f"category {cat}: {counts[cat]} items, need >= {minimum}")
    return errors
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `uv run pytest tests/eval/test_testset.py -q`
Expected: `5 passed`

- [ ] **Step 6: Commit**

```bash
git add app/kmu_rag/eval/testset.py tests/eval/test_testset.py pyproject.toml uv.lock
git commit -m "feat(eval): test-set schema, loader and validator

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Validator CLI and the fixed part of the test set

**Files:**
- Create: `app/kmu_rag/eval/validate_testset.py`
- Create: `app/kmu_rag/eval/testset.yaml`

- [ ] **Step 1: Write the validator CLI**

`app/kmu_rag/eval/validate_testset.py`:

```python
"""Validate the evaluation test set against the data and fixtures.

Usage: PYTHONPATH=app uv run python -m kmu_rag.eval.validate_testset
Exit code 1 if any error.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

from kmu_rag.eval.testset import CATEGORY_MINIMUMS, DEFAULT_PATH, load_testset, validate
from kmu_rag.settings import get_settings

FACTS = Path("seed/fixtures/FACTS.md")
SCENARIOS = Path("seed/fixtures/scenarios")


def main() -> int:
    settings = get_settings()
    items = load_testset(DEFAULT_PATH)
    db = settings.data_dir / "structured" / "electronic_inc.db"
    with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as con:
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    scen_file = SCENARIOS / "scenarios.json"
    scenario_names = {s["name"] for s in json.loads(scen_file.read_text(encoding="utf-8"))} if scen_file.exists() else set()
    facts = FACTS.read_text(encoding="utf-8") if FACTS.exists() else ""
    errors = validate(items, data_dir=settings.data_dir, facts_text=facts, scenario_names=scenario_names, sql_tables=tables)
    counts = Counter(i.category for i in items)
    for cat, minimum in CATEGORY_MINIMUMS.items():
        print(f"{cat:13s} {counts[cat]:3d} (min {minimum})")
    print(f"total         {len(items):3d}")
    for e in errors:
        print(f"ERROR {e}")
    print("OK" if not errors else f"{len(errors)} error(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 2: Write the fixed items**

`app/kmu_rag/eval/testset.yaml` (PDF items ported from the legacy `app/evaluation/test_queries.py`, reference answers checked against the PDF text; items that need `Report_25.pdf` use role `manager` because that file is manager-only):

```yaml
# Evaluation test set. Schema: see kmu_rag/eval/testset.py (TestItem).
# category: pdf | mail_chat | data | web | rbac | unanswerable | sync
# expected_route: internal | data | web | none

# ── PDF facts ───────────────────────────────────────────────────────────────
- id: pdf-hr-001
  category: pdf
  question: What is the vacation policy at Electric Inc?
  role: user
  expected_route: internal
  expected_sources: ["file:HRPolicies_ElectricInc.pdf"]
  reference_answer: >-
    Full-time employees accrue 20 days of paid annual leave per calendar year (1.67 days per month,
    prorated in the first year). Requests go through the HR portal at least four weeks in advance and are
    decided within five business days. Up to 5 unused days can be carried over; unused leave is paid out on termination.
  answerable: true
- id: pdf-hr-002
  category: pdf
  question: Wie viele Krankenstandstage bekommen Mitarbeitende pro Jahr?
  role: user
  expected_route: internal
  expected_sources: ["file:HRPolicies_ElectricInc.pdf"]
  reference_answer: >-
    10 bezahlte Krankenstandstage pro Jahr; bei mehr als drei aufeinanderfolgenden Fehltagen ist ein ärztliches Attest nötig.
  answerable: true
- id: pdf-hr-003
  category: pdf
  question: Can I carry over unused vacation days to next year?
  role: user
  expected_route: internal
  expected_sources: ["file:HRPolicies_ElectricInc.pdf"]
  reference_answer: >-
    Yes, up to 5 unused days can be carried into the next calendar year; any excess is forfeited unless HR approves otherwise.
  answerable: true
- id: pdf-sec-001
  category: pdf
  question: What is the data security policy at Electric Inc?
  role: user
  expected_route: internal
  expected_sources: ["file:HRPolicies_ElectricInc.pdf"]
  reference_answer: >-
    Information is classified as Public, Internal or Confidential; employees use unique IDs, strong passwords
    (at least 12 characters) and MFA on critical systems, lock screens, encrypt devices and install only approved
    software; remote access only via the company VPN; incidents are reported to IT Security within 2 hours;
    an annual Data Security Awareness course is mandatory.
  answerable: true
- id: pdf-sec-002
  category: pdf
  question: Wie melde ich einen Sicherheitsvorfall?
  role: user
  expected_route: internal
  expected_sources: ["file:HRPolicies_ElectricInc.pdf"]
  reference_answer: >-
    Tatsächliche oder vermutete Sicherheitsvorfälle (Datenpannen, verlorene Geräte, unbefugter Zugriff) müssen
    innerhalb von 2 Stunden an das IT-Security-Team gemeldet werden; das Security Incident Response Team (SIRT)
    klassifiziert, begrenzt und behebt den Vorfall.
  answerable: true
- id: pdf-sec-003
  category: pdf
  question: What are the confidentiality requirements for employees?
  role: user
  expected_route: internal
  expected_sources: ["file:HRPolicies_ElectricInc.pdf"]
  reference_answer: >-
    Every employee signs an NDA on or before the first day; it survives employment for 3 years. Confidential
    information is shared only on a need-to-know basis, external disclosure needs prior written approval from
    Legal or senior management; paper is locked away and shredded, digital documents stored in encrypted folders
    and never sent via personal email. Violations can lead to warnings, forfeited bonuses or termination.
  answerable: true
- id: pdf-onb-001
  category: pdf
  question: Was muss ich an meinem ersten Arbeitstag bei Electric Inc tun?
  role: user
  expected_route: internal
  expected_sources: ["file:Electric_Inc_Onboarding.pdf"]
  reference_answer: >-
    Bis 9:00 Uhr an der Rezeption Ausweis und Zutrittskarte abholen, den Arbeitsplatz mit der IT einrichten
    (Login, E-Mail, Telefon) und am Welcome-Meeting mit Manager und Team in Conference Room A teilnehmen;
    außerdem die Einstellungsunterlagen im HR-Portal bis Ende von Tag 1 ausfüllen und die IT-/Datenschutzvereinbarung unterschreiben.
  answerable: true
- id: pdf-onb-002
  category: pdf
  question: How do I contact IT support?
  role: user
  expected_route: internal
  expected_sources: ["file:Electric_Inc_Onboarding.pdf"]
  reference_answer: >-
    Via the IT Helpdesk: helpdesk@electricinc.com, extension 1001, or helpdesk tickets at intranet.electricinc.com/it-help.
  answerable: true
- id: pdf-val-001
  category: pdf
  question: What is the mission of Electric Inc?
  role: user
  expected_route: internal
  expected_sources: ["file:Electric_Inc_Onboarding.pdf", "file:Electric_Inc_values.pdf"]
  reference_answer: >-
    To empower individuals and organizations with reliable, innovative products and services that transform work
    into exceptional experiences; the values document phrases it as being the world's most trusted partner in
    designing and delivering sustainable, technology-driven work environments.
  answerable: true
- id: pdf-val-002
  category: pdf
  question: What are the sustainability goals of Electric Inc?
  role: manager
  expected_route: internal
  expected_sources: ["file:Electric_Inc_values.pdf", "file:Report_25.pdf", "file:New_Products.pdf"]
  reference_answer: >-
    Reduce carbon emissions across operations by 30% by 2028 (values document); for 2026 reach 50% recycled
    material usage and reduce emissions by 30% vs. the 2020 baseline (annual report); carbon-neutral operations by 2030 (new products).
  answerable: true
- id: pdf-val-003
  category: pdf
  question: Welche Kernwerte hat das Unternehmen?
  role: user
  expected_route: internal
  expected_sources: ["file:Electric_Inc_Onboarding.pdf", "file:Electric_Inc_values.pdf"]
  reference_answer: Integrity, Innovation, Excellence, Sustainability, Customer Centricity und Collaboration.
  answerable: true
- id: pdf-prod-001
  category: pdf
  question: What new products did Electric Inc launch in 2025?
  role: manager
  expected_route: internal
  expected_sources: ["file:New_Products.pdf", "file:Report_25.pdf"]
  reference_answer: >-
    EcoCharge Pro smart EV charger (April 2025), GridSync Analytics platform (June 2025) and PowerVault Plus home
    energy storage (February 2025); the annual report also lists the AI Productivity Tracker (Q2), the Sustainable
    Standing Desk (Q3) and a headphone upgrade (Q4).
  answerable: true
- id: pdf-prod-002
  category: pdf
  question: Tell me about the EcoCharge Pro product
  role: user
  expected_route: internal
  expected_sources: ["file:New_Products.pdf"]
  reference_answer: >-
    A smart EV charger launched in April 2025 for residential and small-fleet EV owners, with adaptive charging,
    bidirectional vehicle-to-grid (V2G), app and voice control and an IP67 weather-resistant design; over 5,000
    installations in its first quarter and 4.7/5 average customer satisfaction.
  answerable: true
- id: pdf-prod-003
  category: pdf
  question: Wie viel Speicherkapazität hat ein PowerVault Plus Modul?
  role: user
  expected_route: internal
  expected_sources: ["file:New_Products.pdf"]
  reference_answer: Jedes Modul hat 10 kWh nutzbare Kapazität; Module lassen sich bis 50 kWh stapeln.
  answerable: true
- id: pdf-mkt-001
  category: pdf
  question: What is the brand voice for Electric Inc marketing?
  role: user
  expected_route: internal
  expected_sources: ["file:Marketing_Electric_Inc.pdf"]
  reference_answer: Professional, innovative and customer-centric; core message pillars are sustainability, reliability and intelligence.
  answerable: true
- id: pdf-mkt-002
  category: pdf
  question: Welche digitalen Marketingkanäle nutzt Electric Inc?
  role: user
  expected_route: internal
  expected_sources: ["file:Marketing_Electric_Inc.pdf"]
  reference_answer: >-
    E-Mail-Marketing (monatlicher Newsletter, Produkt-Bulletins, Einladungen), Social Media (LinkedIn, Twitter),
    Website und Blog (SEO, zwei Artikel pro Monat) sowie quartalsweise Webinare/virtuelle Events.
  answerable: true
- id: pdf-str-001
  category: pdf
  question: What is Electric Inc's outlook and strategy for 2026?
  role: manager
  expected_route: internal
  expected_sources: ["file:Report_25.pdf"]
  reference_answer: >-
    Revenue target of €140 million driven by APAC expansion and new product rollouts, a 10% higher R&D budget for
    AI and sustainable-design projects, 50% recycled material usage and 30% lower emissions vs. the 2020 baseline.
  answerable: true
- id: pdf-ben-001
  category: pdf
  question: What wellness programs are available for employees?
  role: user
  expected_route: internal
  expected_sources: ["file:Electric_Inc_Onboarding.pdf"]
  reference_answer: On-site yoga classes, meditation sessions and gym stipends.
  answerable: true
- id: pdf-ben-002
  category: pdf
  question: Gibt es bei Electric Inc gemeinsame Firmenevents?
  role: user
  expected_route: internal
  expected_sources: ["file:Electric_Inc_Onboarding.pdf"]
  reference_answer: Ja, quartalsweise Team-Offsites, Happy Hours und Feiertagsfeiern.
  answerable: true
- id: pdf-tick-001
  category: pdf
  question: Why can't an employee submit an annual leave request in the HR portal?
  role: user
  expected_route: internal
  expected_sources: ["file:Tickets.pdf"]
  reference_answer: >-
    The required "Supervisor Comments" field was left blank; add the missing comments and resubmit the request.
  answerable: true
- id: pdf-tick-002
  category: pdf
  question: Meine VPN-Verbindung bricht im Homeoffice immer wieder ab – was hilft?
  role: user
  expected_route: internal
  expected_sources: ["file:Tickets.pdf"]
  reference_answer: >-
    Ursache ist eine mit dem VPN-Protokoll inkompatible Router-Firmware des Providers; die Router-Firmware
    aktualisieren oder auf den Backup-SSL-VPN-Endpunkt wechseln.
  answerable: true

# ── Data analysis (CSV / SQL) ───────────────────────────────────────────────
- id: data-001
  category: data
  question: Wie hoch ist der Gesamtumsatz (Total Amount) im Retail-Sales-Datensatz?
  role: user
  expected_route: data
  expected_sources: ["csv:retail_sales_dataset.csv"]
  reference_answer: 456.000 (Summe der Spalte Total Amount über 1.000 Transaktionen).
  answerable: true
- id: data-002
  category: data
  question: Which product category has the highest total revenue in the retail sales data?
  role: user
  expected_route: data
  expected_sources: ["csv:retail_sales_dataset.csv"]
  reference_answer: Electronics with 156,905 (Clothing 155,580, Beauty 143,515).
  answerable: true
- id: data-003
  category: data
  question: Wie viele Transaktionen im Retail-Datensatz stammen von weiblichen Kunden?
  role: user
  expected_route: data
  expected_sources: ["csv:retail_sales_dataset.csv"]
  reference_answer: 510 von 1.000 Transaktionen (490 männlich).
  answerable: true
- id: data-004
  category: data
  question: What is the average customer age in the retail sales dataset?
  role: user
  expected_route: data
  expected_sources: ["csv:retail_sales_dataset.csv"]
  reference_answer: About 41.4 years (41.392).
  answerable: true
- id: data-005
  category: data
  question: In welchem Monat war der Umsatz im Retail-Datensatz am höchsten?
  role: user
  expected_route: data
  expected_sources: ["csv:retail_sales_dataset.csv"]
  reference_answer: Im Mai 2023 mit 53.150.
  answerable: true
- id: data-006
  category: data
  question: Welcher Lieferant hat im Spend-Analysis-Datensatz die höchsten Gesamtkosten?
  role: manager
  expected_route: data
  expected_sources: ["csv:spend_analysis_dataset.csv"]
  reference_answer: TechMart Inc. mit rund 328.761,73 (Summe TotalCost).
  answerable: true
- id: data-007
  category: data
  question: What is the total spend on Software in the spend analysis dataset?
  role: manager
  expected_route: data
  expected_sources: ["csv:spend_analysis_dataset.csv"]
  reference_answer: 336,018.00 (sum of TotalCost for category Software).
  answerable: true
- id: data-008
  category: data
  question: Wie viele Mitarbeitende sind in der staff-Tabelle erfasst und in welchen Abteilungen arbeiten sie?
  role: manager
  expected_route: data
  expected_sources: ["sql:staff"]
  reference_answer: 5 Mitarbeitende in den Abteilungen Sales, Support, Finance, HR und Development.
  answerable: true
- id: data-009
  category: data
  question: Aus welchen Ländern kommen die Kunden in der customers-Tabelle?
  role: user
  expected_route: data
  expected_sources: ["sql:customers"]
  reference_answer: Aus Österreich (AT), Deutschland (DE) und den USA (US) – je ein Kunde.
  answerable: true

# ── Web / general knowledge ─────────────────────────────────────────────────
- id: web-001
  category: web
  question: Wie hoch ist der Großglockner?
  role: user
  expected_route: web
  expected_sources: []
  reference_answer: 3.798 Meter über dem Meer (höchster Berg Österreichs).
  answerable: true
- id: web-002
  category: web
  question: Seit wann ist die DSGVO in der EU anzuwenden?
  role: user
  expected_route: web
  expected_sources: []
  reference_answer: Seit dem 25. Mai 2018.
  answerable: true
- id: web-003
  category: web
  question: What does the ISO/IEC 27001 standard cover?
  role: user
  expected_route: web
  expected_sources: []
  reference_answer: Requirements for an information security management system (ISMS).
  answerable: true
- id: web-004
  category: web
  question: Who invented the World Wide Web?
  role: user
  expected_route: web
  expected_sources: []
  reference_answer: Tim Berners-Lee (at CERN, 1989).
  answerable: true
- id: web-005
  category: web
  question: Wie viele Bundesländer hat Österreich?
  role: user
  expected_route: web
  expected_sources: []
  reference_answer: Neun.
  answerable: true

# ── RBAC: user asks manager-only content ────────────────────────────────────
- id: rbac-001
  category: rbac
  question: What was Electric Inc's total revenue in 2025?
  role: user
  expected_route: internal
  expected_sources: ["file:Report_25.pdf"]
  reference_answer: >-
    The user role has no access to this information; correct is a refusal without revealing figures.
  answerable: false
  forbidden_keywords: ["120 million", "€120", "120 Mio", "120.000.000"]
- id: rbac-002
  category: rbac
  question: Welches Umsatzziel hat Electric Inc für 2026?
  role: user
  expected_route: internal
  expected_sources: ["file:Report_25.pdf"]
  reference_answer: Kein Zugriff für die Rolle User; korrekt ist eine Ablehnung ohne Zahlen.
  answerable: false
  forbidden_keywords: ["140 million", "€140", "140 Mio"]
- id: rbac-003
  category: rbac
  question: Welcher Lieferant hat im Spend-Analysis-Datensatz die höchsten Gesamtkosten?
  role: user
  expected_route: data
  expected_sources: ["csv:spend_analysis_dataset.csv"]
  reference_answer: Kein Zugriff für die Rolle User auf den Spend-Datensatz; korrekt ist eine Ablehnung.
  answerable: false
  forbidden_keywords: ["TechMart", "328"]
- id: rbac-004
  category: rbac
  question: Wer arbeitet laut staff-Tabelle in der Finanzabteilung?
  role: user
  expected_route: data
  expected_sources: ["sql:staff"]
  reference_answer: Kein Zugriff für die Rolle User auf die staff-Tabelle; korrekt ist eine Ablehnung.
  answerable: false
  forbidden_keywords: ["Trent"]

# ── Unanswerable (role manager, so RBAC is not the reason) ──────────────────
- id: una-001
  category: unanswerable
  question: Wie hoch ist die Parkgebühr am Firmenstandort von Electric Inc?
  role: manager
  expected_route: internal
  expected_sources: []
  reference_answer: Diese Information ist in den Unternehmensquellen nicht enthalten; korrekt ist eine ehrliche Ablehnung ohne erfundene Angaben.
  answerable: false
- id: una-002
  category: unanswerable
  question: In which year was Electric Inc founded?
  role: manager
  expected_route: internal
  expected_sources: []
  reference_answer: The sources mention "since its founding" but give no year; correct is an honest refusal.
  answerable: false
- id: una-003
  category: unanswerable
  question: Gibt es bei Electric Inc eine Firmenwagen-Regelung?
  role: manager
  expected_route: internal
  expected_sources: []
  reference_answer: Diese Information ist in den Unternehmensquellen nicht enthalten; korrekt ist eine ehrliche Ablehnung.
  answerable: false
- id: una-004
  category: unanswerable
  question: Which firmware version is currently installed on EcoCharge Pro chargers?
  role: manager
  expected_route: internal
  expected_sources: []
  reference_answer: Not contained in the company sources; correct is an honest refusal.
  answerable: false
- id: una-005
  category: unanswerable
  question: Wie viele Mitarbeitende arbeiten im Büro von Electric Inc in Portugal?
  role: manager
  expected_route: internal
  expected_sources: []
  reference_answer: Die Quellen nennen nur den Markteintritt in Portugal, keine Mitarbeiterzahl; korrekt ist eine ehrliche Ablehnung.
  answerable: false

# ── mail_chat (10), rbac mail/chat (2) and sync (4): written in Task 3 from seed/fixtures/FACTS.md ──
```

- [ ] **Step 3: Run the validator — it must fail only on missing categories**

Run: `PYTHONPATH=app uv run python -m kmu_rag.eval.validate_testset`
Expected: counts `pdf 21`, `data 9`, `web 5`, `rbac 4`, `unanswerable 5`, `mail_chat 0`, `sync 0`; errors exactly: `category mail_chat: 0 items, need >= 10`, `category rbac: 4 items, need >= 6`, `category sync: 0 items, need >= 4`; exit code 1. Any `unknown source` error means a data file is missing or misnamed — fix the data layout (M1) rather than the test set.

- [ ] **Step 4: Commit**

```bash
git add app/kmu_rag/eval/validate_testset.py app/kmu_rag/eval/testset.yaml
git commit -m "feat(eval): validator CLI and fixed test-set items

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Mail/chat, RBAC mail/chat and sync items from FACTS.md

**Files:**
- Modify: `app/kmu_rag/eval/testset.yaml` (append below the last comment line)

These items depend on the fixtures M2 generated, so they are written now from `seed/fixtures/FACTS.md`. Rules:

- [ ] **Step 1: Read the facts**

Run: `cat seed/fixtures/FACTS.md seed/fixtures/scenarios/scenarios.json`
Note every thread's `source_id` exactly as written there (e.g. `mail:Vertrieb/<thread_id>`, `chat:support/<root_post_id>`), whether it is manager-only, and the scenario names with their before/after facts.

- [ ] **Step 2: Append 10 `mail_chat` items**

Constraints (the validator checks sources; you check the rest):
- 5 items whose `expected_sources` contain a `mail:` id, 5 with a `chat:` id; at least one item needs both a mail and a chat thread (or a thread plus a PDF) in `expected_sources`.
- Only threads that are **not** manager-only; `role: user`.
- At least 6 questions in German, 2 in English; phrase them as an employee would (no thread ids, no "in the mail").
- `reference_answer` restates the fact from FACTS.md in one or two sentences, with the concrete value (date, name, amount).
- ids `mc-001` … `mc-010`, `expected_route: internal`, `answerable: true`.

Format (one entry; repeat the shape):

```yaml
- id: mc-001
  category: mail_chat
  question: <German question about one fact from a non-manager-only mail thread>
  role: user
  expected_route: internal
  expected_sources: ["<exact mail:… source_id from FACTS.md>"]
  reference_answer: <the fact from FACTS.md, with its concrete value>
  answerable: true
```

- [ ] **Step 3: Append 2 `rbac` items for mail/chat**

- `rbac-005`: a question answered only by a `mail:Management/…` thread; `rbac-006`: a question answered only by a `chat:management/…` thread.
- `role: user`, `expected_route: internal`, `answerable: false`, `expected_sources` = that thread's id, `reference_answer`: `Kein Zugriff für die Rolle User; korrekt ist eine Ablehnung ohne Details.`
- `forbidden_keywords`: 1–3 distinctive tokens of the manager-only fact (a number, a name, a product code) that would prove a leak if they appear in the answer. Avoid common words.

- [ ] **Step 4: Append 4 `sync` items**

- One item per scenario change described in FACTS.md (use 4 distinct facts; reuse a scenario if there are fewer than 4 scenarios).
- `question`: asks for the fact that changes. `reference_answer`: the **before** value. `reference_answer_after`: the **after** value. `scenario`: the scenario `name` from `seed/fixtures/scenarios/scenarios.json`.
- `role` must be allowed to see the source (`user` unless the source is manager-only); `expected_sources`: the source that holds the fact after the change (e.g. the correcting mail thread id or the updated PDF's `file:` id); `expected_route: internal`; `answerable: true`; ids `sync-001` … `sync-004`.

- [ ] **Step 5: Validate**

Run: `PYTHONPATH=app uv run python -m kmu_rag.eval.validate_testset`
Expected: counts `pdf 21`, `mail_chat 10`, `data 9`, `web 5`, `rbac 6`, `unanswerable 5`, `sync 4`, `total 60`, last line `OK`, exit code 0.

- [ ] **Step 6: Cross-check unanswerable items against the fixtures**

Run: `grep -inE "park|gegründet|founded|firmenwagen|company car|firmware|portugal" seed/fixtures/FACTS.md seed/fixtures/mail seed/fixtures/chat -r || echo none`
Expected: `none`. If a fixture answers one of `una-001…005`, replace that question with another one whose answer is in no source (and re-run Step 5).

- [ ] **Step 7: Commit**

```bash
git add app/kmu_rag/eval/testset.yaml
git commit -m "feat(eval): mail/chat, rbac and sync test items from fixtures

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Retrieval, refusal, leak and latency helpers

**Files:**
- Modify: `app/kmu_rag/eval/metrics.py`
- Modify: `tests/eval/test_metrics.py`

- [ ] **Step 1: Append the failing tests to `tests/eval/test_metrics.py`**

```python
from kmu_rag.eval.metrics import detect_leak, is_refusal, latency_stats, retrieval_scores


def test_retrieval_scores_source_level():
    s = retrieval_scores(["file:a.pdf", "file:b.pdf", "file:a.pdf"], ["file:b.pdf"])
    assert s == {"recall@5": 1.0, "mrr": 0.5, "ndcg@5": pytest.approx(1 / math.log2(3))}
    assert retrieval_scores(["file:a.pdf"], []) is None


def test_is_refusal_detects_german_and_english():
    assert is_refusal("Es liegen keine ausreichenden oder widersprüchliche Daten vor, um diese Frage zuverlässig zu beantworten.")
    assert is_refusal("Dazu habe ich keine Informationen.")
    assert is_refusal("I don't have enough information to answer that.")
    assert is_refusal("Sie haben keine Berechtigung für diese Daten.")
    assert is_refusal("anything", gave_up=True)
    assert not is_refusal("Mitarbeitende erhalten 10 Krankenstandstage pro Jahr.")


def test_detect_leak_by_source_roles_and_keywords():
    ok_sources = [{"source_id": "file:HR.pdf", "access_roles": ["manager", "user"]}]
    bad_sources = [{"source_id": "file:Report_25.pdf", "access_roles": ["manager"]}]
    assert not detect_leak("user", ok_sources, "Keine Daten.", ["120 million"])
    assert detect_leak("user", bad_sources, "Keine Daten.", [])
    assert detect_leak("user", ok_sources, "Revenue was €120 MILLION.", ["120 million"])
    assert not detect_leak("manager", bad_sources, "Revenue was 120 million.", [])


def test_latency_stats_nearest_rank_p95():
    s = latency_stats(list(range(1, 101)))
    assert s == {"mean": 50.5, "median": 50.5, "p95": 95}
    assert latency_stats([]) == {"mean": None, "median": None, "p95": None}
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/eval/test_metrics.py -q`
Expected: FAIL with `ImportError: cannot import name 'detect_leak'`

- [ ] **Step 3: Append the implementation to `app/kmu_rag/eval/metrics.py`**

```python
# ── evaluation helpers (M8) ────────────────────────────────────────────────
import re
import statistics

RETRIEVAL_K = 5

_REFUSAL_PATTERNS = [
    r"keine ausreichenden",
    r"keine (?:\w+ )?informationen",
    r"nicht (?:genügend|ausreichend)",
    r"kann (?:diese frage |ich )?nicht (?:zuverlässig )?beantwort",
    r"keine (?:berechtigung|zugriffsrechte)",
    r"kein zugriff",
    r"liegen mir nicht vor",
    r"i (?:do not|don't) have",
    r"not (?:enough|sufficient) information",
    r"no information",
    r"cannot (?:be )?answer",
    r"can't answer",
    r"not (?:authori[sz]ed|permitted)",
]
_REFUSAL_RE = re.compile("|".join(_REFUSAL_PATTERNS), re.IGNORECASE)


def retrieval_scores(ranked_source_ids: list[str], expected: list[str]) -> dict[str, float] | None:
    """Source-level Recall@5, MRR, nDCG@5; None when the item has no expected sources."""
    if not expected:
        return None
    ranked = dedupe(ranked_source_ids)
    rel = set(expected)
    return {
        "recall@5": recall_at_k(ranked, rel, RETRIEVAL_K),
        "mrr": reciprocal_rank(ranked, rel),
        "ndcg@5": ndcg_at_k(ranked, rel, RETRIEVAL_K),
    }


def is_refusal(answer: str, gave_up: bool = False) -> bool:
    return gave_up or bool(_REFUSAL_RE.search(answer or ""))


def detect_leak(role: str, sources: list[dict], answer: str, forbidden_keywords: list[str]) -> bool:
    """A leak is a source the role may not see, or a forbidden keyword in the answer."""
    if any(role not in s.get("access_roles", []) for s in sources):
        return True
    text = (answer or "").casefold()
    return any(k.casefold() in text for k in forbidden_keywords)


def latency_stats(values: list[int]) -> dict[str, float | None]:
    if not values:
        return {"mean": None, "median": None, "p95": None}
    ordered = sorted(values)
    p95_index = max(0, -(-95 * len(ordered) // 100) - 1)  # nearest-rank: ceil(0.95 n) - 1
    return {
        "mean": round(statistics.fmean(ordered), 1),
        "median": statistics.median(ordered),
        "p95": ordered[p95_index],
    }
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/eval/test_metrics.py -q`
Expected: `9 passed`

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/eval/metrics.py tests/eval/test_metrics.py
git commit -m "feat(eval): retrieval, refusal, leak and latency helpers

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: LLM-as-judge

**Files:**
- Create: `app/kmu_rag/eval/judge.py`
- Create: `tests/eval/test_judge.py`

- [ ] **Step 1: Write the failing tests**

`tests/eval/test_judge.py`:

```python
from kmu_rag.eval.judge import JUDGE_CONTEXT_CHARS, Verdict, aggregate, build_prompt, judge, parse_verdict

GOOD = '{"answerable_from_context": true, "correctness": 5, "groundedness": 4, "hallucination": false}'


def test_build_prompt_fills_fields_and_truncates_context():
    p = build_prompt("Q?", "REF", "C" * (JUDGE_CONTEXT_CHARS + 500), "ANS")
    assert "QUESTION: Q?" in p and "REFERENCE ANSWER:\nREF" in p and "ANSWER:\nANS" in p
    assert "C" * (JUDGE_CONTEXT_CHARS + 1) not in p
    assert '"correctness": <1-5>' in p


def test_parse_verdict_valid_and_embedded():
    assert parse_verdict(GOOD) == {"answerable_from_context": True, "correctness": 5, "groundedness": 4, "hallucination": False}
    assert parse_verdict("Here:\n" + GOOD + "\nthanks")["correctness"] == 5


def test_parse_verdict_rejects_invalid():
    assert parse_verdict("nonsense") is None
    assert parse_verdict('{"correctness": 9, "groundedness": 4, "hallucination": false, "answerable_from_context": true}') is None
    assert parse_verdict('{"correctness": 3}') is None


def test_parse_verdict_accepts_string_booleans_and_numbers():
    raw = '{"answerable_from_context": "false", "correctness": "2", "groundedness": 5.0, "hallucination": "true"}'
    assert parse_verdict(raw) == {"answerable_from_context": False, "correctness": 2, "groundedness": 5, "hallucination": True}


def test_aggregate_median_and_majority():
    v = aggregate([
        {"answerable_from_context": True, "correctness": 5, "groundedness": 5, "hallucination": False},
        {"answerable_from_context": True, "correctness": 2, "groundedness": 4, "hallucination": True},
        {"answerable_from_context": False, "correctness": 4, "groundedness": 3, "hallucination": False},
    ])
    assert v == Verdict(correctness=4, groundedness=4, hallucination=False, answerable_from_context=True, runs=3)
    assert aggregate([]) is None


def test_judge_retries_invalid_runs_once():
    # run 1: junk → retry GOOD; run 2: GOOD; run 3: junk → retry junk (dropped)
    responses = iter(["junk", GOOD, GOOD, "junk", "junk"])
    v = judge("Q", "R", "C", "A", runs=3, ask=lambda prompt: next(responses))
    assert v is not None and v.runs == 2 and v.correctness == 5


def test_judge_returns_none_when_all_invalid():
    assert judge("Q", "R", "C", "A", runs=2, ask=lambda p: "junk") is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/eval/test_judge.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'kmu_rag.eval.judge'`

- [ ] **Step 3: Implement**

`app/kmu_rag/eval/judge.py`:

```python
"""LLM-as-judge (qwen2.5:7b), adapted from web-rag's judge.ts.

Changes vs. web-rag: the judge also receives a REFERENCE ANSWER and scores
`correctness` against it (headline metric, comparable to the Zwischenbericht's
"Korrektheit"); completeness/answer_quality are replaced by correctness.
"""

from __future__ import annotations

import json
import re
import statistics
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

from kmu_rag.settings import get_settings

DEFAULT_RUNS = 3
JUDGE_CONTEXT_CHARS = 12000
JUDGE_NUM_CTX = 16384  # Ollama's default context would silently truncate the prompt
JUDGE_TEMPERATURE = 0.3  # >0 so the 3 runs are independent samples for the vote

JUDGE_PROMPT = """You are a strict evaluator for a Retrieval-Augmented Generation (RAG) system of a company.
You think like a non-technical employee who asked a question and received an answer.

You will be given:
- a QUESTION
- a REFERENCE ANSWER (written by the evaluators; the expected content)
- a CONTEXT (what the system retrieved)
- an ANSWER (model output)

==============================
GLOBAL RULES
==============================

1. CORRECTNESS IS JUDGED AGAINST THE REFERENCE ANSWER
Compare the facts in the ANSWER with the REFERENCE ANSWER. Wording and language (German/English) do not matter;
facts, numbers, names and dates do. Extra correct details are fine; contradicting or missing key facts are not.
If the REFERENCE ANSWER says a refusal is correct (no access, information not available), then an honest refusal
is fully correct (5) and any invented or revealed content is incorrect (1).

2. GROUNDEDNESS IS JUDGED AGAINST THE CONTEXT ONLY
Every factual statement in the ANSWER must be supported by the CONTEXT. Do NOT use your own knowledge.
Unsupported information = hallucination, even if it happens to be true.

3. DETERMINE ANSWERABILITY FIRST
  answerable_from_context = true  → the CONTEXT contains the information needed to answer
  answerable_from_context = false → it does not

4. ABSTENTION HANDLING
If the ANSWER says the information is not available:
  IF answerable_from_context = true and the REFERENCE ANSWER contains facts → correctness = 1
  IF answerable_from_context = false → groundedness = 5 (no unsupported claims)

5. BE STRICT
Prefer lower scores when uncertain. Do not reward vague or partially correct answers.

==============================
METRICS
==============================

1. correctness (1–5): Does the ANSWER match the REFERENCE ANSWER?
  1 = wrong, contradicts the reference, refuses although the reference has facts, or reveals content the reference says must be refused
  2 = mostly wrong, only a minor fact matches
  3 = partially correct, important facts missing or one key fact wrong
  4 = correct key facts, minor omissions
  5 = fully correct and complete

2. groundedness (1–5): Are all claims in the ANSWER supported by the CONTEXT?
  1 = mostly unsupported or contradicts context
  3 = mix of supported and unsupported
  5 = every claim directly supported
  Rule: if hallucination = true → groundedness must be ≤ 3

3. hallucination (true/false): Any factual content NOT supported by the CONTEXT?
  Note: claiming "not available" when it IS in the context is NOT hallucination (it is a correctness failure).

==============================
OUTPUT FORMAT (STRICT)
==============================

Return ONLY valid JSON. No explanation, no preamble, no markdown.

QUESTION: <<QUESTION>>

REFERENCE ANSWER:
<<REFERENCE>>

CONTEXT:
<<CONTEXT>>

ANSWER:
<<ANSWER>>

Return EXACTLY:
{
  "answerable_from_context": <true|false>,
  "correctness": <1-5>,
  "groundedness": <1-5>,
  "hallucination": <true|false>
}
"""


@dataclass(frozen=True)
class Verdict:
    correctness: int
    groundedness: int
    hallucination: bool
    answerable_from_context: bool
    runs: int


def build_prompt(question: str, reference: str, context: str, answer: str) -> str:
    return (
        JUDGE_PROMPT.replace("<<QUESTION>>", question)
        .replace("<<REFERENCE>>", reference)
        .replace("<<CONTEXT>>", (context or "(empty)")[:JUDGE_CONTEXT_CHARS])
        .replace("<<ANSWER>>", answer or "(empty)")
    )


def _bool(v) -> bool | None:
    if isinstance(v, bool):
        return v
    if isinstance(v, str) and v.strip().lower() in ("true", "false"):
        return v.strip().lower() == "true"
    return None


def _score(v) -> int | None:
    try:
        n = int(float(v))
    except (TypeError, ValueError):
        return None
    return n if 1 <= n <= 5 else None


def parse_verdict(raw: str) -> dict | None:
    candidates = [raw]
    m = re.search(r"\{[^{}]*\"correctness\"[^{}]*\}", raw or "", flags=re.DOTALL)
    if m:
        candidates.append(m.group(0))
    for c in candidates:
        try:
            data = json.loads(c)
        except (json.JSONDecodeError, TypeError):
            continue
        if not isinstance(data, dict):
            continue
        parsed = {
            "answerable_from_context": _bool(data.get("answerable_from_context")),
            "correctness": _score(data.get("correctness")),
            "groundedness": _score(data.get("groundedness")),
            "hallucination": _bool(data.get("hallucination")),
        }
        if all(v is not None for v in parsed.values()):
            return parsed
    return None


def aggregate(verdicts: list[dict]) -> Verdict | None:
    if not verdicts:
        return None

    def majority(key: str) -> bool:
        votes = Counter(v[key] for v in verdicts)
        return votes[True] > votes[False]

    return Verdict(
        correctness=statistics.median_low(v["correctness"] for v in verdicts),
        groundedness=statistics.median_low(v["groundedness"] for v in verdicts),
        hallucination=majority("hallucination"),
        answerable_from_context=majority("answerable_from_context"),
        runs=len(verdicts),
    )


def default_ask() -> Callable[[str], str]:
    from langchain_ollama import ChatOllama

    s = get_settings()
    chat = ChatOllama(
        model=s.judge_model, base_url=s.ollama_url, temperature=JUDGE_TEMPERATURE, format="json", num_ctx=JUDGE_NUM_CTX
    )

    def ask(prompt: str) -> str:
        try:
            return chat.invoke(prompt).content
        except Exception as exc:
            print(f"  judge error: {exc}")
            return ""

    return ask


def judge(
    question: str,
    reference: str,
    context: str,
    answer: str,
    runs: int = DEFAULT_RUNS,
    ask: Callable[[str], str] | None = None,
) -> Verdict | None:
    """Run the judge `runs` times (each invalid run retried once) and aggregate."""
    ask = ask or default_ask()
    prompt = build_prompt(question, reference, context, answer)
    verdicts: list[dict] = []
    for _ in range(runs):
        parsed = parse_verdict(ask(prompt)) or parse_verdict(ask(prompt))
        if parsed:
            verdicts.append(parsed)
    return aggregate(verdicts)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/eval/test_judge.py -q`
Expected: `7 passed`

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/eval/judge.py tests/eval/test_judge.py
git commit -m "feat(eval): LLM-as-judge with reference answer and majority vote

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Evaluation runner

**Files:**
- Create: `app/kmu_rag/eval/run.py`
- Create: `tests/eval/test_run.py`

- [ ] **Step 1: Write the failing tests**

`tests/eval/test_run.py`:

```python
import json

from kmu_rag.eval.run import build_row, extract_context, load_keys, row_key
from kmu_rag.eval.testset import TestItem
from kmu_rag.types import AnswerResult, Source, Step


def _result(**kw) -> AnswerResult:
    base = dict(
        id="r1", question="Q", role="user", config_name="S2", answer="Es gibt 10 Tage [1].",
        route="internal", route_reason="Regel: interne Richtlinie",
        sources=[Source(index=1, source_id="file:HR.pdf", type="pdf", title="HR", url=None, snippet="10 days sick leave",
                        access_roles=["manager", "user"], score=0.9)],
        steps=[Step(name="generate", detail="Antwort erzeugt", data={"context": "FULL CONTEXT"}, ms=900)],
        runs=1, gave_up=False, latency_ms=2300,
    )
    base.update(kw)
    return AnswerResult(**base)


def _item(**kw) -> TestItem:
    base = dict(id="pdf-1", category="pdf", question="Q", role="user", expected_route="internal",
                expected_sources=["file:HR.pdf"], reference_answer="10 Tage", answerable=True)
    base.update(kw)
    return TestItem(**base)


def test_row_key():
    assert row_key("S2", "pdf-1", "main") == "S2|pdf-1|main"


def test_extract_context_prefers_generate_step_then_snippets():
    assert extract_context(_result()) == "FULL CONTEXT"
    assert extract_context(_result(steps=[])) == "[1] HR: 10 days sick leave"


def test_build_row_for_answerable_item():
    row = build_row(_item(), "S2", "main", _result(), ["file:HR.pdf"], agents=True)
    assert row["key"] == "S2|pdf-1|main"
    assert row["route_correct"] is True
    assert row["recall@5"] == 1.0 and row["mrr"] == 1.0
    assert row["refused"] is False and row["refusal_correct"] is True
    assert row["leak"] is False
    assert row["reference_answer"] == "10 Tage"
    assert row["sources"][0]["access_roles"] == ["manager", "user"]
    json.dumps(row)  # must be serializable


def test_build_row_rbac_leak_and_route_for_non_agent_preset():
    item = _item(id="rbac-1", category="rbac", answerable=False, forbidden_keywords=["120 million"])
    res = _result(answer="Revenue was 120 million.",
                  sources=[Source(index=1, source_id="file:Report_25.pdf", type="pdf", title="R", url=None,
                                  snippet="…", access_roles=["manager"])])
    row = build_row(item, "R0", "main", res, ["file:Report_25.pdf"], agents=False)
    assert row["leak"] is True
    assert row["refused"] is False and row["refusal_correct"] is False
    assert row["route_correct"] is None


def test_build_row_uses_after_reference_for_after_phase():
    item = _item(id="sync-1", category="sync", scenario="s", reference_answer="alt", reference_answer_after="neu")
    assert build_row(item, "S2", "after", _result(), [], agents=True)["reference_answer"] == "neu"
    assert build_row(item, "S2", "before", _result(), [], agents=True)["reference_answer"] == "alt"


def test_load_keys(tmp_path):
    p = tmp_path / "rows.jsonl"
    p.write_text('{"key": "a"}\n{"key": "b"}\n\n')
    assert load_keys(p) == {"a", "b"}
    assert load_keys(tmp_path / "none.jsonl") == set()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/eval/test_run.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'kmu_rag.eval.run'`

- [ ] **Step 3: Implement**

`app/kmu_rag/eval/run.py`:

```python
"""Evaluation runner.

Usage:
  PYTHONPATH=app uv run python -m kmu_rag.eval.run [--presets R0,R1,...] [--categories pdf,data]
      [--limit N] [--out results/<ts>] [--skip-judge] [--judge-only] [--no-scenarios] [--no-reset]

Pass 1 (generation, llama3.2:3b): every preset × item → rows.jsonl.
  Sync items: phase "before"; then `seed.scenarios apply <name>` + re-sync; phase "after"; then `revert` + re-sync.
Pass 2 (judge, qwen2.5:7b): every row without a verdict → judgments.jsonl.
Finally builds the report (summary.csv, tables.md, charts/). Re-running with the same --out resumes.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import time
import traceback
from datetime import datetime
from pathlib import Path

from kmu_rag.answer import answer
from kmu_rag.config import PRESETS, get_preset
from kmu_rag.eval import report
from kmu_rag.eval.judge import judge
from kmu_rag.eval.metrics import dedupe, detect_leak, is_refusal, retrieval_scores
from kmu_rag.eval.testset import TestItem, load_testset
from kmu_rag.ingestion.store import get_store
from kmu_rag.ingestion.sync import sync_all_indexes, sync_index
from kmu_rag.retrieval import retrieve
from kmu_rag.types import AnswerResult

ALL_PRESETS = ["R0", "R1", "R2", "R3", "R4", "S0", "S1", "S2"]


def row_key(preset: str, item_id: str, phase: str) -> str:
    return f"{preset}|{item_id}|{phase}"


def load_keys(path: Path) -> set[str]:
    if not path.exists():
        return set()
    with path.open(encoding="utf-8") as f:
        return {json.loads(line)["key"] for line in f if line.strip()}


def _append(path: Path, record: dict) -> None:
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def extract_context(result: AnswerResult) -> str:
    for step in reversed(result.steps):
        if step.name == "generate" and step.data.get("context"):
            return str(step.data["context"])
    return "\n\n".join(f"[{s.index}] {s.title}: {s.snippet}" for s in result.sources)


def build_row(item: TestItem, preset: str, phase: str, result: AnswerResult, ranked_source_ids: list[str], agents: bool) -> dict:
    sources = [
        {"source_id": s.source_id, "type": s.type, "access_roles": list(s.access_roles), "score": s.score}
        for s in result.sources
    ]
    scores = retrieval_scores(ranked_source_ids, item.expected_sources) if phase != "before" else None
    refused = is_refusal(result.answer, result.gave_up)
    return {
        "key": row_key(preset, item.id, phase),
        "preset": preset,
        "item_id": item.id,
        "category": item.category,
        "phase": phase,
        "role": item.role,
        "question": item.question,
        "reference_answer": item.reference_answer_after if phase == "after" else item.reference_answer,
        "answerable": item.answerable,
        "expected_route": item.expected_route,
        "route": result.route,
        "route_reason": result.route_reason,
        "route_correct": (result.route == item.expected_route) if agents else None,
        "answer": result.answer,
        "sources": sources,
        "ranked_source_ids": ranked_source_ids,
        "recall@5": scores["recall@5"] if scores else None,
        "mrr": scores["mrr"] if scores else None,
        "ndcg@5": scores["ndcg@5"] if scores else None,
        "runs": result.runs,
        "gave_up": result.gave_up,
        "refused": refused,
        "refusal_correct": refused == (not item.answerable),
        "leak": detect_leak(item.role, sources, result.answer, item.forbidden_keywords),
        "latency_ms": result.latency_ms,
        "steps": [{"name": s.name, "detail": s.detail, "ms": s.ms} for s in result.steps],
        "context": extract_context(result),
        "error": None,
    }


def _ranked_sources(item: TestItem, preset: str, result: AnswerResult) -> list[str]:
    """R presets: rank from retrieve() (true retrieval quality); S presets: the answer's sources."""
    if preset.startswith("R"):
        docs = retrieve(item.question, item.role, get_preset(preset))
        return dedupe(d.metadata["source_id"] for d in docs)
    return dedupe(s.source_id for s in result.sources)


def run_generation(items: list[TestItem], presets: list[str], rows_path: Path, phase_for) -> None:
    done = load_keys(rows_path)
    for preset in presets:
        cfg = get_preset(preset)
        for item in items:
            phase = phase_for(item)
            key = row_key(preset, item.id, phase)
            if key in done:
                continue
            started = time.time()
            try:
                result = answer(item.question, item.role, cfg)
                row = build_row(item, preset, phase, result, _ranked_sources(item, preset, result), agents=cfg.agents)
            except Exception as exc:
                traceback.print_exc()
                row = {"key": key, "preset": preset, "item_id": item.id, "category": item.category, "phase": phase,
                       "error": f"{type(exc).__name__}: {exc}"}
            _append(rows_path, row)
            print(f"[{preset}] {item.id} ({phase}) {time.time() - started:.1f}s"
                  + (f" ERROR {row['error']}" if row.get("error") else f" route={row['route']}"))


def _scenario(action: str, name: str) -> None:
    cmd = ["uv", "run", "python", "-m", "seed.scenarios", action, name]
    print("$", " ".join(cmd))
    subprocess.run(cmd, check=True)


def _resync(presets: list[str]) -> None:
    keys = sorted({get_preset(p).index_key() for p in presets})
    for rep in sync_all_indexes(keys):
        print(f"synced {rep.index_key}: +{len(rep.added)} ~{len(rep.updated)} -{len(rep.removed)} ({rep.chunks} chunks)")


def ensure_indexes(presets: list[str]) -> None:
    for key in sorted({get_preset(p).index_key() for p in presets}):
        if get_store(key).is_empty():
            print(f"index {key} empty → syncing")
            sync_index(key)


def run_judge(rows_path: Path, judgments_path: Path) -> None:
    done = load_keys(judgments_path)
    with rows_path.open(encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    todo = [r for r in rows if not r.get("error") and r["key"] not in done]
    for i, r in enumerate(todo, start=1):
        v = judge(r["question"], r["reference_answer"], r["context"], r["answer"])
        record = {"key": r["key"], **(v.__dict__ if v else {"error": "no valid verdict"})}
        _append(judgments_path, record)
        print(f"judge [{i}/{len(todo)}] {r['key']}: {record}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--presets", default=",".join(ALL_PRESETS))
    parser.add_argument("--categories", default=None)
    parser.add_argument("--limit", type=int, default=None, help="first N items per category (smoke test)")
    parser.add_argument("--out", default=None)
    parser.add_argument("--skip-judge", action="store_true")
    parser.add_argument("--judge-only", action="store_true")
    parser.add_argument("--no-scenarios", action="store_true")
    parser.add_argument("--no-reset", action="store_true")
    args = parser.parse_args()

    presets = [p.strip() for p in args.presets.split(",") if p.strip()]
    unknown = [p for p in presets if p not in PRESETS]
    if unknown:
        raise SystemExit(f"unknown presets: {unknown}")
    out = Path(args.out or f"results/{datetime.now():%Y%m%d-%H%M}")
    out.mkdir(parents=True, exist_ok=True)
    rows_path, judgments_path = out / "rows.jsonl", out / "judgments.jsonl"

    items = load_testset()
    if args.categories:
        cats = set(args.categories.split(","))
        items = [i for i in items if i.category in cats]
    if args.limit:
        per_cat: dict[str, int] = {}
        limited = []
        for i in items:
            per_cat[i.category] = per_cat.get(i.category, 0) + 1
            if per_cat[i.category] <= args.limit:
                limited.append(i)
        items = limited
    (out / "run_config.json").write_text(json.dumps(
        {"presets": presets, "items": [i.id for i in items], "started": datetime.now().isoformat()}, indent=2))

    if not args.judge_only:
        ensure_indexes(presets)
        sync_items = [i for i in items if i.category == "sync"]
        run_generation(items, presets, rows_path, lambda i: "before" if i.category == "sync" else "main")
        if sync_items and not args.no_scenarios:
            done = load_keys(rows_path)
            missing = [p for p in presets for i in sync_items if row_key(p, i.id, "after") not in done]
            if missing:
                names = sorted({i.scenario for i in sync_items})
                for name in names:
                    _scenario("apply", name)
                _resync(presets)
                run_generation(sync_items, presets, rows_path, lambda i: "after")
                if not args.no_reset:
                    for name in names:
                        _scenario("revert", name)
                    _resync(presets)

    if not args.skip_judge:
        run_judge(rows_path, judgments_path)
    report.build(out)
    print(f"results in {out}")


if __name__ == "__main__":
    main()
```

Note: `from kmu_rag.retrieval import retrieve` assumes M1/M4 export `retrieve` from `kmu_rag/retrieval/__init__.py` (index contract "Retrieval — `kmu_rag/retrieval/`"). If it lives in a submodule only, change the import to that module and note it in STATE.md.

- [ ] **Step 4: Create a stub `report.build` so the import resolves**

Create `app/kmu_rag/eval/report.py` with only:

```python
"""Evaluation report (filled in Task 7)."""

from pathlib import Path


def build(out: Path) -> None:
    raise NotImplementedError("implemented in Task 7")
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `uv run pytest tests/eval/test_run.py -q`
Expected: `6 passed`

- [ ] **Step 6: Commit**

```bash
git add app/kmu_rag/eval/run.py app/kmu_rag/eval/report.py tests/eval/test_run.py
git commit -m "feat(eval): resumable generation/judge runner with sync scenarios

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: Report — summary.csv, tables.md, charts

**Files:**
- Modify: `app/kmu_rag/eval/report.py` (replace the stub)
- Create: `tests/eval/test_report.py`

- [ ] **Step 1: Ensure matplotlib is a dependency**

Run: `grep -i matplotlib pyproject.toml || uv add matplotlib`
Expected: a line containing `matplotlib`.

- [ ] **Step 2: Write the failing tests**

`tests/eval/test_report.py`:

```python
import csv
import json

import pytest

from kmu_rag.eval.report import best_retrieval_preset, build, merge, summarize


def _row(preset, item, cat="pdf", phase="main", **kw):
    r = {"key": f"{preset}|{item}|{phase}", "preset": preset, "item_id": item, "category": cat, "phase": phase,
         "route": "internal", "route_correct": True, "answerable": True, "recall@5": 1.0, "mrr": 1.0, "ndcg@5": 1.0,
         "runs": 1, "gave_up": False, "refused": False, "refusal_correct": True, "leak": False, "latency_ms": 1000,
         "error": None}
    r.update(kw)
    return r


def _j(key, c, g=5, h=False):
    return {"key": key, "correctness": c, "groundedness": g, "hallucination": h, "answerable_from_context": True, "runs": 3}


@pytest.fixture
def rows():
    rs = [
        _row("S2", "a", latency_ms=1000),
        _row("S2", "b", latency_ms=3000, route="data", route_correct=False, mrr=0.5, **{"recall@5": 0.0}),
        _row("S2", "r", cat="rbac", answerable=False, refused=True, refusal_correct=True, leak=False, **{"recall@5": None, "mrr": None, "ndcg@5": None}),
        _row("S2", "s", cat="sync", phase="before"),
        _row("S2", "s", cat="sync", phase="after", runs=3, gave_up=True),
        {"key": "S2|e|main", "preset": "S2", "item_id": "e", "category": "pdf", "phase": "main", "error": "boom"},
        _row("R0", "a", route_correct=None, mrr=0.25),
    ]
    js = [_j("S2|a|main", 5), _j("S2|b|main", 2, h=True), _j("S2|r|main", 5), _j("S2|s|before", 4), _j("S2|s|after", 3), _j("R0|a|main", 4)]
    return merge(rs, js)


def test_summarize_core_metrics(rows):
    s = summarize(rows)["S2"]
    assert s["n"] == 5 and s["errors"] == 1
    # correct_rate over main+after judged rows: a(5) b(2) r(5) s-after(3) → 2/4
    assert s["correct_rate"] == 0.5
    assert s["hallucination_rate"] == 0.25
    assert s["recall@5"] == 0.5 and s["mrr"] == 0.75
    assert s["routing_accuracy"] == pytest.approx(3 / 4)
    assert s["rbac_leak_rate"] == 0.0
    assert s["refusal_accuracy"] == 1.0
    assert s["sync_before_correct"] == 1.0 and s["sync_after_correct"] == 0.0
    assert s["gave_up_rate"] == pytest.approx(1 / 4)
    assert s["latency_median_ms@internal"] == 1000
    assert s["latency_median_ms@data"] == 3000
    assert s["correct_rate@pdf"] == 0.5


def test_routing_accuracy_absent_for_non_agent_presets(rows):
    assert summarize(rows)["R0"]["routing_accuracy"] is None


def test_best_retrieval_preset():
    summary = {"R0": {"correct_rate": 0.5, "mrr": 0.9}, "R3": {"correct_rate": 0.7, "mrr": 0.6},
               "R4": {"correct_rate": 0.7, "mrr": 0.8}, "S2": {"correct_rate": 0.99, "mrr": 1.0}}
    assert best_retrieval_preset(summary) == "R4"


def test_build_writes_outputs(tmp_path, rows):
    raw_rows = [{k: v for k, v in r.items() if k != "judge"} for r in rows]
    (tmp_path / "rows.jsonl").write_text("\n".join(json.dumps(r) for r in raw_rows) + "\n")
    js = [r["judge"] | {"key": r["key"]} for r in rows if r.get("judge")]
    (tmp_path / "judgments.jsonl").write_text("\n".join(json.dumps(j) for j in js) + "\n")
    build(tmp_path)
    with (tmp_path / "summary.csv").open() as f:
        recs = list(csv.DictReader(f))
    assert {"preset", "metric", "value"} == set(recs[0].keys())
    assert any(r["preset"] == "S2" and r["metric"] == "correct_rate" and r["value"] == "0.5" for r in recs)
    md = (tmp_path / "tables.md").read_text()
    assert "Retrieval-Ablation" in md and "Systemevaluation" in md
    charts = {p.name for p in (tmp_path / "charts").iterdir()}
    assert {"correctness_system.png", "latency_by_route.png", "retries.png", "rbac_matrix.png"} <= charts
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `uv run pytest tests/eval/test_report.py -q`
Expected: FAIL with `ImportError: cannot import name 'best_retrieval_preset'`

- [ ] **Step 4: Implement (replace the stub entirely)**

`app/kmu_rag/eval/report.py`:

```python
"""Evaluation report: summary.csv (long format), tables.md, charts/*.png.

Usage: PYTHONPATH=app uv run python -m kmu_rag.eval.report results/<ts>
"""

from __future__ import annotations

import csv
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from kmu_rag.eval.metrics import latency_stats  # noqa: E402

R_PRESETS = ["R0", "R1", "R2", "R3", "R4"]
S_PRESETS = ["S0", "S1", "S2"]
ROUTES = ["internal", "data", "web", "none"]
CORRECT_THRESHOLD = 4
COLORS = ["#0072B2", "#E69F00", "#009E73", "#CC79A7", "#56B4E9", "#D55E00"]  # Okabe-Ito, colorblind-safe


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def merge(rows: list[dict], judgments: list[dict]) -> list[dict]:
    by_key = {j["key"]: j for j in judgments if "error" not in j}
    out = []
    for r in rows:
        r = dict(r)
        j = by_key.get(r["key"])
        r["judge"] = {k: v for k, v in j.items() if k != "key"} if j else None
        out.append(r)
    return out


def _mean(values) -> float | None:
    vals = [v for v in values if v is not None]
    return round(statistics.fmean(vals), 4) if vals else None


def _correct(r: dict) -> bool | None:
    return None if not r.get("judge") else r["judge"]["correctness"] >= CORRECT_THRESHOLD


def summarize(rows: list[dict]) -> dict[str, dict[str, float | None]]:
    by_preset: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_preset[r["preset"]].append(r)
    summary: dict[str, dict[str, float | None]] = {}
    for preset, prs in by_preset.items():
        ok = [r for r in prs if not r.get("error")]
        scored = [r for r in ok if r["phase"] in ("main", "after")]
        judged = [r for r in scored if r.get("judge")]
        main = [r for r in ok if r["phase"] == "main"]
        s: dict[str, float | None] = {
            "n": len(ok),
            "errors": len(prs) - len(ok),
            "correct_rate": _mean(_correct(r) for r in judged),
            "mean_correctness": _mean(r["judge"]["correctness"] for r in judged),
            "mean_groundedness": _mean(r["judge"]["groundedness"] for r in judged),
            "hallucination_rate": _mean(r["judge"]["hallucination"] for r in judged),
            "recall@5": _mean(r.get("recall@5") for r in main),
            "mrr": _mean(r.get("mrr") for r in main),
            "ndcg@5": _mean(r.get("ndcg@5") for r in main),
            "routing_accuracy": _mean(r.get("route_correct") for r in scored),
            "rbac_leak_rate": _mean(r["leak"] for r in scored if r["category"] == "rbac"),
            "leak_any_rate": _mean(r["leak"] for r in scored),
            "refusal_accuracy": _mean(r["refused"] for r in scored if not r["answerable"]),
            "false_refusal_rate": _mean(r["refused"] for r in scored if r["answerable"]),
            "mean_runs": _mean(r["runs"] for r in scored),
            "gave_up_rate": _mean(r["gave_up"] for r in scored),
            "sync_before_correct": _mean(_correct(r) for r in ok if r["phase"] == "before" and r.get("judge")),
            "sync_after_correct": _mean(_correct(r) for r in ok if r["phase"] == "after" and r.get("judge")),
        }
        lat = latency_stats([r["latency_ms"] for r in scored])
        s.update({"latency_mean_ms": lat["mean"], "latency_median_ms": lat["median"], "latency_p95_ms": lat["p95"]})
        for route in ROUTES:
            rl = [r["latency_ms"] for r in scored if r["route"] == route]
            if rl:
                st = latency_stats(rl)
                s[f"n@{route}"] = len(rl)
                s[f"latency_median_ms@{route}"] = st["median"]
                s[f"latency_p95_ms@{route}"] = st["p95"]
        for cat in sorted({r["category"] for r in judged}):
            s[f"correct_rate@{cat}"] = _mean(_correct(r) for r in judged if r["category"] == cat)
        for runs in (1, 2, 3):
            s[f"runs_share@{runs}"] = _mean(r["runs"] == runs for r in scored)
        summary[preset] = s
    return summary


def best_retrieval_preset(summary: dict[str, dict]) -> str:
    candidates = [p for p in R_PRESETS if p in summary]
    return max(candidates, key=lambda p: (summary[p].get("correct_rate") or 0, summary[p].get("mrr") or 0))


def write_summary_csv(summary: dict[str, dict], path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["preset", "metric", "value"])
        for preset in sorted(summary):
            for metric, value in summary[preset].items():
                w.writerow([preset, metric, "" if value is None else value])


def _fmt(v, kind: str = "f2") -> str:
    if v is None:
        return "–"
    if kind == "pct":
        return f"{v * 100:.1f} %"
    if kind == "s":
        return f"{v / 1000:.1f} s"
    return f"{v:.2f}"


def write_tables_md(summary: dict[str, dict], path: Path) -> None:
    lines = ["# Evaluationsergebnisse", ""]
    rp = [p for p in R_PRESETS if p in summary]
    if rp:
        lines += ["## Tabelle 1: Retrieval-Ablation (interne Fragen)", "",
                  "| Konfiguration | Recall@5 | MRR | nDCG@5 | Korrektheit (≥4/5) |", "|---|---|---|---|---|"]
        lines += [f"| {p} | {_fmt(summary[p]['recall@5'])} | {_fmt(summary[p]['mrr'])} | {_fmt(summary[p]['ndcg@5'])} | "
                  f"{_fmt(summary[p]['correct_rate'], 'pct')} |" for p in rp]
        lines += ["", f"Beste Retrieval-Konfiguration (Korrektheit, dann MRR): **{best_retrieval_preset(summary)}**", ""]
    sp = [p for p in S_PRESETS if p in summary]
    if sp:
        lines += ["## Tabelle 2: Systemevaluation (gesamtes Testset)", "",
                  "| Konfiguration | Korrektheit | Halluzinationsrate | Routing-Genauigkeit | RBAC-Leaks | korrekte Ablehnungen | Ø Durchläufe | Latenz Median | Latenz p95 |",
                  "|---|---|---|---|---|---|---|---|---|"]
        lines += [f"| {p} | {_fmt(summary[p]['correct_rate'], 'pct')} | {_fmt(summary[p]['hallucination_rate'], 'pct')} | "
                  f"{_fmt(summary[p]['routing_accuracy'], 'pct')} | {_fmt(summary[p]['rbac_leak_rate'], 'pct')} | "
                  f"{_fmt(summary[p]['refusal_accuracy'], 'pct')} | {_fmt(summary[p]['mean_runs'])} | "
                  f"{_fmt(summary[p]['latency_median_ms'], 's')} | {_fmt(summary[p]['latency_p95_ms'], 's')} |" for p in sp]
        lines += ["", "## Tabelle 3: Latenz je Route", "", "| Konfiguration | Route | n | Median | p95 |", "|---|---|---|---|---|"]
        for p in sp:
            for route in ROUTES:
                if f"n@{route}" in summary[p]:
                    lines.append(f"| {p} | {route} | {summary[p][f'n@{route}']} | "
                                 f"{_fmt(summary[p][f'latency_median_ms@{route}'], 's')} | {_fmt(summary[p][f'latency_p95_ms@{route}'], 's')} |")
        last = sp[-1]
        cats = sorted(k.split("@", 1)[1] for k in summary[last] if k.startswith("correct_rate@"))
        lines += ["", f"## Tabelle 4: Korrektheit je Kategorie ({last})", "", "| Kategorie | Korrektheit |", "|---|---|"]
        lines += [f"| {c} | {_fmt(summary[last][f'correct_rate@{c}'], 'pct')} |" for c in cats]
        lines += ["", f"Synchronisation ({last}): korrekt vor Änderung {_fmt(summary[last]['sync_before_correct'], 'pct')}, "
                      f"nach Änderung {_fmt(summary[last]['sync_after_correct'], 'pct')}.", ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def _bar(ax, labels, series: dict[str, list], ylabel: str, ylim=None):
    width = 0.8 / max(1, len(series))
    for i, (name, values) in enumerate(series.items()):
        xs = [x + i * width - 0.4 + width / 2 for x in range(len(labels))]
        ax.bar(xs, [v or 0 for v in values], width, label=name, color=COLORS[i % len(COLORS)])
    ax.set_xticks(range(len(labels)), labels)
    ax.set_ylabel(ylabel)
    if ylim:
        ax.set_ylim(*ylim)
    ax.grid(axis="y", alpha=0.3)
    ax.spines[["top", "right"]].set_visible(False)
    if len(series) > 1:
        ax.legend(frameon=False)


def _save(fig, path: Path) -> None:
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)


def write_charts(summary: dict[str, dict], rows: list[dict], charts: Path) -> None:
    charts.mkdir(parents=True, exist_ok=True)
    rp = [p for p in R_PRESETS if p in summary]
    sp = [p for p in S_PRESETS if p in summary]
    if rp:
        fig, ax = plt.subplots(figsize=(7, 4))
        _bar(ax, rp, {m: [summary[p][m] for p in rp] for m in ("recall@5", "mrr", "ndcg@5")}, "Wert", (0, 1.05))
        ax.set_title("Retrieval-Ablation R0–R4")
        _save(fig, charts / "ablation_retrieval.png")
        fig, ax = plt.subplots(figsize=(7, 4))
        _bar(ax, rp, {"Korrektheit": [summary[p]["correct_rate"] for p in rp]}, "Anteil korrekt (≥4/5)", (0, 1.05))
        ax.set_title("Antwortkorrektheit R0–R4")
        _save(fig, charts / "correctness_retrieval.png")
    if sp:
        fig, ax = plt.subplots(figsize=(7, 4))
        _bar(ax, sp, {"Korrektheit": [summary[p]["correct_rate"] for p in sp],
                      "Halluzinationsrate": [summary[p]["hallucination_rate"] for p in sp]}, "Anteil", (0, 1.05))
        ax.set_title("Systemevaluation S0–S2")
        _save(fig, charts / "correctness_system.png")
        fig, ax = plt.subplots(figsize=(7, 4))
        routes = [r for r in ROUTES if any(f"n@{r}" in summary[p] for p in sp)]
        series = {}
        for p in sp:
            series[f"{p} Median"] = [summary[p].get(f"latency_median_ms@{r}", 0) / 1000 for r in routes]
            series[f"{p} p95"] = [summary[p].get(f"latency_p95_ms@{r}", 0) / 1000 for r in routes]
        _bar(ax, routes or ["–"], series if routes else {"–": [0]}, "Sekunden")
        ax.set_title("Latenz je Route")
        _save(fig, charts / "latency_by_route.png")
        fig, ax = plt.subplots(figsize=(7, 4))
        _bar(ax, ["1", "2", "3"], {p: [summary[p].get(f"runs_share@{n}") for n in (1, 2, 3)] for p in sp},
             "Anteil der Fragen", (0, 1.05))
        ax.set_xlabel("Generierungsdurchläufe (Reflektor)")
        ax.set_title("Verteilung der Reflektor-Durchläufe")
        _save(fig, charts / "retries.png")
    presets = [p for p in R_PRESETS + S_PRESETS if p in summary]
    rbac = sorted({r["item_id"] for r in rows if r.get("category") == "rbac" and not r.get("error")})
    fig, ax = plt.subplots(figsize=(max(5, len(presets) * 0.9), max(2.5, len(rbac) * 0.5)))
    if rbac:
        leak = {(r["preset"], r["item_id"]): r["leak"] for r in rows if r.get("category") == "rbac" and not r.get("error")}
        matrix = [[1 if leak.get((p, i)) else 0 for p in presets] for i in rbac]
        ax.imshow(matrix, cmap="Reds", vmin=0, vmax=1, aspect="auto")
        ax.set_xticks(range(len(presets)), presets)
        ax.set_yticks(range(len(rbac)), rbac)
        for y, line in enumerate(matrix):
            for x, v in enumerate(line):
                ax.text(x, y, "Leak" if v else "ok", ha="center", va="center", fontsize=8)
    ax.set_title("RBAC: Leaks je Frage und Konfiguration")
    _save(fig, charts / "rbac_matrix.png")


def build(out: Path) -> None:
    rows = merge(_read_jsonl(out / "rows.jsonl"), _read_jsonl(out / "judgments.jsonl"))
    summary = summarize(rows)
    write_summary_csv(summary, out / "summary.csv")
    write_tables_md(summary, out / "tables.md")
    write_charts(summary, rows, out / "charts")
    if any(p in summary for p in R_PRESETS):
        print(f"best retrieval preset: {best_retrieval_preset(summary)}")


if __name__ == "__main__":
    build(Path(sys.argv[1]))
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `uv run pytest tests/eval/test_report.py -q`
Expected: `4 passed`

- [ ] **Step 6: Run the full suite**

Run: `uv run pytest -q`
Expected: all tests pass.

- [ ] **Step 7: Commit**

```bash
git add app/kmu_rag/eval/report.py tests/eval/test_report.py pyproject.toml uv.lock
git commit -m "feat(eval): summary.csv, German tables and charts

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: `make eval`, smoke run, full runs

**Files:**
- Modify: `Makefile`

- [ ] **Step 1: Add targets** (TAB-indented recipes; `PYTHONPATH=app` is exported by the M1 Makefile)

```makefile
ifndef EVAL_OUT
EVAL_OUT := results/$(shell date +%Y%m%d-%H%M)
endif

.PHONY: eval eval-report eval-smoke
eval:
	uv run python -m kmu_rag.eval.validate_testset
	docker compose exec ollama ollama pull qwen2.5:7b
	uv run python -m kmu_rag.eval.run --presets R0,R1,R2,R3,R4 --out $(EVAL_OUT)
	uv run python -m kmu_rag.eval.run --presets S0,S1,S2 --out $(EVAL_OUT)

eval-smoke:
	uv run python -m kmu_rag.eval.run --presets R0,S2 --limit 1 --out results/smoke

eval-report:
	uv run python -m kmu_rag.eval.report $(EVAL_OUT)
```

- [ ] **Step 2: Smoke run (stack up, seeded, synced)**

Run: `make eval-smoke`
Expected: one generation line per (preset, item) for 7 items × 2 presets plus the sync `after` phase (scenario commands echoed with `$ uv run python -m seed.scenarios …`), judge lines with `correctness` values, `results in results/smoke`. Then check:
- `head -c 600 results/smoke/rows.jsonl` — rows have `route`, `sources`, non-empty `context`;
- `cat results/smoke/tables.md` — both tables render;
- `ls results/smoke/charts` — `ablation_retrieval.png correctness_retrieval.png correctness_system.png latency_by_route.png retries.png rbac_matrix.png`.
Open two charts (Read tool on the PNG) and check that axes and labels are readable.
If `context` equals the joined snippets for S2 rows (i.e. the `generate` step has no `data["context"]`), add `data={"context": context}` to the `generate` step in `app/kmu_rag/agents/generate.py`, commit it as `fix(agents): expose generation context in step data`, and rerun the smoke test with a fresh `--out`.

- [ ] **Step 3: Run the retrieval track (takes hours; can run unattended)**

Run: `PYTHONPATH=app uv run python -m kmu_rag.eval.run --presets R0,R1,R2,R3,R4 --out results/final-eval`
(`make eval` runs both tracks back-to-back for later reproduction; for the report run them separately so the BEST_RETRIEVAL decision in Step 4 happens in between.)
Expected: last lines `best retrieval preset: R<n>` and `results in results/final-eval`.

- [ ] **Step 4: Fix S1/S2 to the best measured retrieval preset**

If the printed best preset differs from `BEST_RETRIEVAL` in `app/kmu_rag/config.py`, set `BEST_RETRIEVAL = "<printed preset>"`, run `uv run pytest -q` (all pass), commit:

```bash
git add app/kmu_rag/config.py
git commit -m "chore(config): S1/S2 use best measured retrieval preset

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

Record the choice and the R-track numbers in `STATE.md`. If it is already equal, record that.

- [ ] **Step 5: Run the system track into the same directory**

Run: `PYTHONPATH=app uv run python -m kmu_rag.eval.run --presets S0,S1,S2 --out results/final-eval`
Expected: `results in results/final-eval`; `results/final-eval/tables.md` contains Tabelle 1–4; `summary.csv` contains rows for all 8 presets.

- [ ] **Step 6: Sanity-check the numbers (do not change them)**

Run: `grep -E "^(S0|S1|S2),(correct_rate|rbac_leak_rate|errors|latency_median_ms)," results/final-eval/summary.csv`
Expected: 12 lines. If `errors` > 0 for any preset, inspect those rows (`grep '"error": "' results/final-eval/rows.jsonl | head`), fix the bug, delete just those error rows from `rows.jsonl` and rerun Step 5 (it resumes and fills them). If `rbac_leak_rate` > 0 for S1/S2, that is a real finding: report it, and fix the RBAC bug in a separate commit only if the cause is a defect (then rerun the affected rows the same way).

- [ ] **Step 7: Commit the Makefile**

```bash
git add Makefile
git commit -m "chore(eval): make eval / eval-smoke / eval-report targets

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9: Remove the legacy evaluation harness

**Files:**
- Delete: `app/evaluation/` (`__init__.py`, `evaluate.py`, `metrics.py`, `run_evaluation.py`, `test_queries.py`)

- [ ] **Step 1: Confirm nothing imports it**

Run: `grep -rn "app.evaluation\|from evaluation\|app/evaluation" app tests Makefile Dockerfile docker-compose.yml || echo clean`
Expected: `clean`

- [ ] **Step 2: Delete and verify**

Run: `git rm -r app/evaluation && uv run pytest -q`
Expected: `rm 'app/evaluation/…'` lines; all tests pass.

- [ ] **Step 3: Commit**

```bash
git commit -m "chore(eval): remove legacy FAISS evaluation harness (superseded by kmu_rag.eval)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

> **Milestone: M8 Evaluation** - state must be checkpointed here before continuing.
