# M9 — Deliverables (Screenshots, Runbook, Endbericht Draft, Results Snapshot)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Read `00-index.md` (conventions + contracts) first.

**Goal:** Produce everything the Endbericht needs besides code: automated screenshots of every demo scenario, a reproducible runbook, a German Endbericht draft whose numbers are filled in only from result files, and a committed results snapshot.

**Prerequisites:** M1–M8 complete. `results/final-eval/` (M8) and `results/finetune/metrics.json` (M7) exist. Stack running and seeded (`make up && make seed && make sync`), app reachable on `http://localhost:8501`.

**Contract additions (owned by this milestone):**
- `scripts/screenshots/selectors.py` (`SELECTORS` dict — the single place UI labels live), `scripts/screenshots/capture.py` (CLI), `scripts/screenshots/assets/Kantine_Speiseplan_KW03.md`.
- `scripts/fill_report.py` (CLI + `fill(template, values) -> (text, missing)`), token syntax below.
- `docs/RUNBOOK.md`, `docs/Endbericht_Entwurf.template.md` (source of truth, edited by humans), `docs/Endbericht_Entwurf.md` (generated — never edit by hand).
- `results/final/` committed snapshot (force-added despite `.gitignore`).
- Makefile targets `screenshots`, `report`.
- **Depends on M2:** Mattermost admin credentials for the seeded instance, read from `.env` as `MM_ADMIN_USER` / `MM_ADMIN_PASSWORD` (Task 1 aligns the names with what M2 actually created); Roundcube logs in with `IMAP_USER` / `IMAP_PASSWORD`.

**Token syntax for the report template:**

| Token | Source | Example |
|---|---|---|
| `{{metric:<preset>:<metric>[:<fmt>]}}` | `results/final/summary.csv` | `{{metric:S2:correct_rate:pct}}` → `81,7 %` |
| `{{ft:<base\|finetuned>:<metric>[:<fmt>]}}` | `results/final/finetune/metrics.json` (`metrics.<model>.<metric>`) | `{{ft:finetuned:source_mrr:f2}}` → `0,84` |
| `{{count:testset[:<category>]}}` | `app/kmu_rag/eval/testset.yaml` | `{{count:testset:pdf}}` → `21` |

Formats: `pct` (×100, 1 decimal, ` %`), `f1`/`f2`/`f3` (decimals), `int`, `s` (milliseconds → seconds, 1 decimal, ` s`); default `f2`. German decimal comma throughout. A token whose value is missing or empty is an **error** (no silent "–"): the template must only reference numbers that exist. `<!-- AUSWERTUNG: … -->` comments mark interpretation paragraphs still to be written; `--strict` fails while any remain.

---

## File map

| Path | Action | Responsibility |
|---|---|---|
| `scripts/screenshots/__init__.py` | Create | empty |
| `scripts/screenshots/selectors.py` | Create | all UI locators/labels in one dict |
| `scripts/screenshots/capture.py` | Create | Playwright scenario runner |
| `scripts/screenshots/assets/Kantine_Speiseplan_KW03.md` | Create | upload demo document |
| `scripts/fill_report.py` | Create | token replacement |
| `tests/scripts/test_fill_report.py` | Create | |
| `docs/RUNBOOK.md` | Create | operations + reproduction guide |
| `docs/Endbericht_Entwurf.template.md` | Create | German draft with tokens |
| `docs/Endbericht_Entwurf.md` | Generate | filled draft |
| `Makefile` | Modify | `screenshots`, `report` |
| `results/final/**` | Snapshot | committed results |

---

### Task 1: Selectors dict aligned with M6's UI

> M6 documents its stable selectors in the header of `06-ui-and-tracing.md` (keyed containers render as `.st-key-<key>`, e.g. `.st-key-role`, `.st-key-sync_now`, `.st-key-steps_<id> details summary`; chat input `[data-testid="stChatInput"] textarea`; pages `/chat`, `/wissensbasis`, `/feedback`). Prefer those CSS locators over label text wherever M6 provides a key; keep text locators only for Phoenix, Mattermost and Roundcube.

**Files:**
- Create: `scripts/screenshots/__init__.py`, `scripts/screenshots/selectors.py`

- [ ] **Step 1: Write the selectors file with the agreed German labels**

`scripts/screenshots/__init__.py`: empty file.

`scripts/screenshots/selectors.py`:

```python
"""Every UI label/locator the screenshot script relies on — change them here only.

Labels are the German UI strings agreed for M6. Locators are text/role based so
they survive Streamlit DOM changes.
"""

SELECTORS: dict[str, str] = {
    # Streamlit app
    "sidebar": '[data-testid="stSidebar"]',
    "role_label": "Rolle",
    "role_manager": "Manager",
    "role_user": "User",
    "expert_toggle": "Expertenmodus",
    "preset_label": "Konfiguration",
    "chat_placeholder": "Frage stellen …",
    "chat_message": '[data-testid="stChatMessage"]',
    "status_running": '[data-testid="stStatusWidget"]',
    "sources_expander": "Quellen",
    "trace_expander": "Entscheidungsweg",
    "thumb_up": "👍",
    "nav_chat": "Chat",
    "nav_knowledge": "Wissensbasis",
    "nav_feedback": "Feedback",
    "file_input": 'input[type="file"]',
    "upload_roles_label": "Zugriff",
    "upload_button": "Hochladen",
    "sync_button": "Jetzt synchronisieren",
    # Phoenix
    "phoenix_project": "kmu-rag",
    # Mattermost
    "mm_login_user_placeholder": "Email or Username",
    "mm_login_password_placeholder": "Password",
    "mm_login_button": "Log in",
    "mm_channel": "vertrieb",
    # Roundcube
    "rc_user": 'input[name="_user"]',
    "rc_pass": 'input[name="_pass"]',
    "rc_submit": "#rcmloginsubmit",
    "rc_first_message": "#messagelist tbody tr",
}
```

- [ ] **Step 2: Align with the real UI**

Run: `grep -rnE "st\.(radio|selectbox|toggle|checkbox|chat_input|expander|button|file_uploader|multiselect|Page|navigation)\(" app/kmu_rag/ui/`
For every key above under "Streamlit app", find the matching widget and copy its exact label into `SELECTORS` (e.g. if M6 used `st.toggle("Expertenmodus")` keep it; if the role widget is `st.radio("Rolle", ["Manager", "User"])` keep those; if the upload role widget is labelled `"Zugriffsrollen"`, change `upload_roles_label`). Also check:
- `grep -rn "project_name\|PHOENIX_PROJECT" app/kmu_rag/tracing.py` → set `phoenix_project`;
- the Mattermost channel names in `seed/fixtures/chat/` → `mm_channel` must be a channel that exists and is not manager-only;
- the Mattermost admin variables in `example.env` / `seed/` (M2). If they are not `MM_ADMIN_USER` / `MM_ADMIN_PASSWORD`, change the two `os.getenv` names in `capture.py` (Task 2) to the M2 names.

- [ ] **Step 3: Commit**

```bash
git add scripts/screenshots/__init__.py scripts/screenshots/selectors.py
git commit -m "feat(screenshots): central UI selector map

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Playwright capture script

**Files:**
- Create: `scripts/screenshots/capture.py`, `scripts/screenshots/assets/Kantine_Speiseplan_KW03.md`
- Modify: `pyproject.toml`, `uv.lock`, `Makefile`

- [ ] **Step 1: Install Playwright**

Run: `uv add --dev playwright && uv run playwright install chromium`
Expected: `pyproject.toml` has `playwright` in the dev group; Chromium download finishes without error. (On Arch, if Chromium fails to start later with missing libraries, run `uv run playwright install --with-deps chromium` or install `nss` and `alsa-lib` via pacman.)

- [ ] **Step 2: Create the upload demo document**

`scripts/screenshots/assets/Kantine_Speiseplan_KW03.md`:

```markdown
# Kantine Electric Inc. – Speiseplan KW 03/2026

## Mittwoch, 21. Jänner 2026

Tiroler Kaspressknödel mit Krautsalat. Preis: 6,90 €.
Vegetarische Alternative: Spinatknödel mit brauner Butter.

## Donnerstag, 22. Jänner 2026

Wiener Schnitzel vom Schwein mit Petersilkartoffeln. Preis: 8,50 €.
```

- [ ] **Step 3: Write the capture script**

`scripts/screenshots/capture.py`:

```python
"""Capture the Endbericht screenshots against the running stack.

Usage:
  PYTHONPATH=app:. uv run python -m scripts.screenshots.capture [--only 01,07] [--check] [--headed]
Writes results/screenshots/NN_name.png and results/screenshots/index.md.
Questions come from app/kmu_rag/eval/testset.yaml so no test content is duplicated here.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv
from playwright.sync_api import Page, expect, sync_playwright

from kmu_rag.eval.testset import TestItem, load_testset
from kmu_rag.settings import get_settings
from scripts.screenshots.selectors import SELECTORS as S

load_dotenv()
OUT = Path("results/screenshots")
ASSET = Path(__file__).parent / "assets" / "Kantine_Speiseplan_KW03.md"
APP = os.getenv("APP_URL", "http://localhost:8501")
PHOENIX = os.getenv("PHOENIX_URL", "http://localhost:6006")
ANSWER_TIMEOUT_MS = 300_000
UPLOAD_QUESTION = "Was gibt es am Mittwoch in der Kantine und was kostet es?"


@dataclass
class Shot:
    nn: str
    name: str
    caption: str
    run: Callable[[Page], None]


# ── testset helpers ─────────────────────────────────────────────────────────
ITEMS: list[TestItem] = load_testset()


def item(item_id: str) -> TestItem:
    return next(i for i in ITEMS if i.id == item_id)


def first(pred: Callable[[TestItem], bool]) -> TestItem:
    return next(i for i in ITEMS if pred(i))


# ── Streamlit helpers ───────────────────────────────────────────────────────
def open_app(page: Page, nav: str | None = None) -> None:
    page.goto(APP)
    page.locator(S["sidebar"]).wait_for(timeout=60_000)
    if nav:
        page.locator(S["sidebar"]).get_by_text(nav, exact=True).first.click()
        page.wait_for_load_state("networkidle")


def wait_idle(page: Page) -> None:
    page.wait_for_timeout(500)
    status = page.locator(S["status_running"])
    deadline = time.time() + ANSWER_TIMEOUT_MS / 1000
    while time.time() < deadline:
        if status.count() == 0 or not status.first.is_visible():
            return
        page.wait_for_timeout(500)
    raise TimeoutError("Streamlit still running")


def set_role(page: Page, role: str) -> None:
    label = S["role_manager"] if role == "manager" else S["role_user"]
    page.locator(S["sidebar"]).get_by_text(label, exact=True).first.click()
    wait_idle(page)


def ask(page: Page, question: str, role: str) -> None:
    set_role(page, role)
    messages = page.locator(S["chat_message"])
    before = messages.count()
    box = page.get_by_placeholder(S["chat_placeholder"])
    box.fill(question)
    box.press("Enter")
    expect(messages).to_have_count(before + 2, timeout=ANSWER_TIMEOUT_MS)
    wait_idle(page)


def expand_last(page: Page, label: str) -> None:
    page.locator(S["chat_message"]).last.get_by_text(label).first.click()
    page.wait_for_timeout(400)


def shoot(page: Page, nn: str, name: str) -> Path:
    path = OUT / f"{nn}_{name}.png"
    page.screenshot(path=str(path), full_page=True)
    return path


# ── scenarios ───────────────────────────────────────────────────────────────
def chat_scenario(test_item: TestItem, expanders: tuple[str, ...] = ("sources_expander",)) -> Callable[[Page], None]:
    def run(page: Page) -> None:
        open_app(page)
        ask(page, test_item.question, test_item.role)
        for key in expanders:
            expand_last(page, S[key])
    return run


def expert_mode(page: Page) -> None:
    open_app(page)
    page.locator(S["sidebar"]).get_by_text(S["expert_toggle"]).first.click()
    wait_idle(page)
    page.locator(S["sidebar"]).get_by_text(S["preset_label"]).first.scroll_into_view_if_needed()


def upload(page: Page) -> None:
    open_app(page, S["nav_knowledge"])
    page.locator(S["file_input"]).first.set_input_files(str(ASSET))
    wait_idle(page)
    page.get_by_role("button", name=S["upload_button"]).first.click()
    wait_idle(page)


def sync_diff(page: Page) -> None:
    open_app(page, S["nav_knowledge"])
    page.get_by_role("button", name=S["sync_button"]).first.click()
    wait_idle(page)


def after_sync_answer(page: Page) -> None:
    open_app(page)
    ask(page, UPLOAD_QUESTION, "user")
    expand_last(page, S["sources_expander"])


def feedback_given(page: Page) -> None:
    open_app(page)
    ask(page, item("pdf-onb-002").question, "user")
    page.locator(S["chat_message"]).last.get_by_role("button", name=S["thumb_up"]).first.click()
    wait_idle(page)


def feedback_page(page: Page) -> None:
    open_app(page, S["nav_feedback"])


def phoenix_traces(page: Page) -> None:
    page.goto(PHOENIX)
    page.wait_for_load_state("networkidle")
    page.get_by_text(S["phoenix_project"], exact=True).first.click()
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)


def phoenix_trace_detail(page: Page) -> None:
    phoenix_traces(page)
    page.get_by_role("row").nth(1).click()
    page.wait_for_timeout(2000)


def mattermost_channel(page: Page) -> None:
    s = get_settings()
    page.goto(f"{s.mattermost_url}/login")
    page.get_by_placeholder(S["mm_login_user_placeholder"]).fill(os.getenv("MM_ADMIN_USER", "admin"))
    page.get_by_placeholder(S["mm_login_password_placeholder"]).fill(os.getenv("MM_ADMIN_PASSWORD", ""))
    page.get_by_role("button", name=S["mm_login_button"]).click()
    page.wait_for_load_state("networkidle")
    page.goto(f"{s.mattermost_url}/{s.mattermost_team}/channels/{S['mm_channel']}")
    page.wait_for_load_state("networkidle")
    page.keyboard.press("Escape")  # dismiss onboarding tips
    page.wait_for_timeout(1500)


def roundcube_login(page: Page) -> None:
    s = get_settings()
    page.goto(s.roundcube_url)
    page.locator(S["rc_user"]).fill(s.imap_user)
    page.locator(S["rc_pass"]).fill(s.imap_password)
    page.locator(S["rc_submit"]).click()
    page.locator(S["rc_first_message"]).first.wait_for(timeout=30_000)


def roundcube_mail(page: Page) -> None:
    roundcube_login(page)
    page.locator(S["rc_first_message"]).first.dblclick()
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)


def shots() -> list[Shot]:
    mail_item = first(lambda i: i.category == "mail_chat" and any(s.startswith("mail:") for s in i.expected_sources))
    chat_item = first(lambda i: i.category == "mail_chat" and any(s.startswith("chat:") for s in i.expected_sources))
    rbac = item("rbac-001")
    return [
        Shot("01", "chat_pdf", "Antwort aus einem PDF-Dokument mit Quellenangabe (Internal-Retrieval-Agent)", chat_scenario(item("pdf-hr-002"))),
        Shot("02", "chat_mail", "Antwort aus einem E-Mail-Thread (IMAP-Konnektor)", chat_scenario(mail_item)),
        Shot("03", "chat_mattermost", "Antwort aus einem Mattermost-Thread (Chat-Konnektor)", chat_scenario(chat_item)),
        Shot("04", "chat_data", "Datenanalyse über CSV-Daten mit Entscheidungsweg (Data-Analysis-Agent)",
             chat_scenario(item("data-002"), ("trace_expander",))),
        Shot("05", "chat_web", "Allgemeine Wissensfrage über die lokale Websuche (Web-Search-Agent)",
             chat_scenario(item("web-001"), ("sources_expander", "trace_expander"))),
        Shot("06", "rbac_manager", "RBAC: Rolle Manager erhält Kennzahlen aus dem Jahresbericht",
             chat_scenario(TestItem(**{**rbac.__dict__, "role": "manager"}))),
        Shot("07", "rbac_user", "RBAC: Rolle User erhält auf dieselbe Frage keine vertraulichen Daten", chat_scenario(rbac)),
        Shot("08", "reflector_entscheidungsweg", "Reflektor: mehrere Durchläufe und ehrliche Ablehnung bei fehlender Information",
             chat_scenario(item("una-002"), ("trace_expander",))),
        Shot("09", "expertenmodus", "Expertenmodus: Auswahl der Pipeline-Konfiguration (R0–R4, S0–S2)", expert_mode),
        Shot("10", "upload", "Upload eines neuen Dokuments mit Zugriffsrollen", upload),
        Shot("11", "sync_diff", "Synchronisation: erkannte Änderungen und automatisches Re-Embedding", sync_diff),
        Shot("12", "after_sync_answer", "Antwort aus dem soeben hochgeladenen Dokument", after_sync_answer),
        Shot("13", "feedback_given", "Feedback-Mechanismus: Bewertung einer Antwort", feedback_given),
        Shot("14", "feedback_page", "Feedback-Übersicht", feedback_page),
        Shot("15", "phoenix_traces", "Arize Phoenix: Liste der Agenten-Traces", phoenix_traces),
        Shot("16", "phoenix_trace_detail", "Arize Phoenix: Spans eines Traces mit Latenz je Agentenschritt", phoenix_trace_detail),
        Shot("17", "mattermost_channel", "Simulierter Unternehmens-Chat in Mattermost", mattermost_channel),
        Shot("18", "roundcube_inbox", "Simuliertes Unternehmens-Postfach (GreenMail + Roundcube)", roundcube_login),
        Shot("19", "roundcube_mail", "Einzelne E-Mail im Postfach", roundcube_mail),
    ]


def check(page: Page) -> int:
    """Verify every Streamlit label resolves; returns the number of missing ones."""
    missing = 0
    open_app(page)
    sidebar = page.locator(S["sidebar"])
    for key in ("role_label", "role_manager", "role_user", "expert_toggle", "nav_knowledge", "nav_feedback"):
        n = sidebar.get_by_text(S[key]).count()
        print(f"{key:20s} {S[key]!r:30s} {'ok' if n else 'MISSING'}")
        missing += 0 if n else 1
    n = page.get_by_placeholder(S["chat_placeholder"]).count()
    print(f"{'chat_placeholder':20s} {S['chat_placeholder']!r:30s} {'ok' if n else 'MISSING'}")
    missing += 0 if n else 1
    open_app(page, S["nav_knowledge"])
    for key in ("upload_button", "sync_button"):
        n = page.get_by_role("button", name=S[key]).count()
        print(f"{key:20s} {S[key]!r:30s} {'ok' if n else 'MISSING'}")
        missing += 0 if n else 1
    return missing


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", default=None, help="comma-separated NN list, e.g. 01,07")
    parser.add_argument("--check", action="store_true", help="only verify selectors")
    parser.add_argument("--headed", action="store_true")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    wanted = set(args.only.split(",")) if args.only else None
    results: list[tuple[Shot, str]] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=not args.headed)
        if args.check:
            page = browser.new_page(viewport={"width": 1440, "height": 900}, locale="de-AT")
            return 1 if check(page) else 0
        for shot in shots():
            if wanted and shot.nn not in wanted:
                continue
            context = browser.new_context(viewport={"width": 1440, "height": 900}, locale="de-AT")
            page = context.new_page()
            try:
                shot.run(page)
                path = shoot(page, shot.nn, shot.name)
                results.append((shot, path.name))
                print(f"{shot.nn} ok   {path}")
            except Exception:
                traceback.print_exc()
                shoot(page, shot.nn, f"{shot.name}_FEHLER")
                results.append((shot, "FEHLER"))
                print(f"{shot.nn} FAIL {shot.name}")
            finally:
                context.close()
        browser.close()
    lines = ["# Screenshots", "", "| Nr. | Datei | Beschreibung |", "|---|---|---|"]
    lines += [f"| {s.nn} | {f if f == 'FEHLER' else f'![{s.nn}]({f})'} | {s.caption} |" for s, f in results]
    (OUT / "index.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    failed = [s.nn for s, f in results if f == "FEHLER"]
    print(f"{len(results) - len(failed)} ok, {len(failed)} failed {failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Add the Makefile target** (TAB-indented recipe)

```makefile
.PHONY: screenshots
screenshots:
	PYTHONPATH=app:. uv run python -m scripts.screenshots.capture
```

- [ ] **Step 5: Verify selectors against the running app**

Run: `PYTHONPATH=app:. uv run python -m scripts.screenshots.capture --check`
Expected: every line ends with `ok`, exit code 0. For each `MISSING`, fix the label in `selectors.py` (Task 1, Step 2) and rerun.

- [ ] **Step 6: Capture two scenarios headed to watch them**

Run: `PYTHONPATH=app:. uv run python -m scripts.screenshots.capture --only 01,18 --headed`
Expected: `01 ok   results/screenshots/01_chat_pdf.png`, `18 ok   results/screenshots/18_roundcube_inbox.png`, `2 ok, 0 failed []`. Open both PNGs with the Read tool: 01 shows the question, an answer about 10 days and an expanded "Quellen" block; 18 shows an inbox with seeded mails.

- [ ] **Step 7: Commit**

```bash
git add scripts/screenshots pyproject.toml uv.lock Makefile
git commit -m "feat(screenshots): Playwright capture of all demo scenarios

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Report filler

**Files:**
- Create: `scripts/fill_report.py`
- Create: `tests/scripts/__init__.py`, `tests/scripts/test_fill_report.py`

- [ ] **Step 1: Write the failing tests**

`tests/scripts/__init__.py`: empty file.

`tests/scripts/test_fill_report.py`:

```python
import importlib.util
import json
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location("fill_report", Path(__file__).parents[2] / "scripts" / "fill_report.py")
fr = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(fr)


def test_format_value_german():
    assert fr.format_value(0.785, "pct") == "78,5 %"
    assert fr.format_value(0.8412, "f2") == "0,84"
    assert fr.format_value(2345, "s") == "2,3 s"
    assert fr.format_value(21, "int") == "21"
    assert fr.format_value(1.25, "f1") == "1,2"  # banker's rounding is fine, consistent across the report
    with pytest.raises(ValueError):
        fr.format_value(1, "xyz")


def test_fill_replaces_tokens_and_reports_missing():
    values = {"metric:S2:correct_rate": 0.8, "ft:base:source_mrr": 0.61, "count:testset": 60}
    text, missing = fr.fill(
        "K: {{metric:S2:correct_rate:pct}}, MRR {{ft:base:source_mrr}}, n={{count:testset:int}}, x={{metric:S9:nope}}",
        values,
    )
    assert text == "K: 80,0 %, MRR 0,61, n=60, x={{metric:S9:nope}}"
    assert missing == ["metric:S9:nope"]


def test_load_values(tmp_path):
    (tmp_path / "summary.csv").write_text("preset,metric,value\nS2,correct_rate,0.8\nR0,routing_accuracy,\n")
    (tmp_path / "finetune").mkdir()
    (tmp_path / "finetune" / "metrics.json").write_text(json.dumps({"metrics": {"base": {"source_mrr": 0.5}}}))
    testset = tmp_path / "t.yaml"
    testset.write_text("- {id: a, category: pdf}\n- {id: b, category: web}\n- {id: c, category: pdf}\n")
    v = fr.load_values(tmp_path, testset)
    assert v["metric:S2:correct_rate"] == 0.8
    assert "metric:R0:routing_accuracy" not in v  # empty → missing → error if referenced
    assert v["ft:base:source_mrr"] == 0.5
    assert v["count:testset"] == 3 and v["count:testset:pdf"] == 2


def test_open_auswertung_markers():
    assert fr.open_markers("a <!-- AUSWERTUNG: x --> b <!-- AUSWERTUNG: y -->") == 2
    assert fr.open_markers("done") == 0
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/scripts/test_fill_report.py -q`
Expected: FAIL with `FileNotFoundError` (scripts/fill_report.py missing)

- [ ] **Step 3: Implement**

`scripts/fill_report.py`:

```python
"""Fill {{...}} tokens in the Endbericht template from result files.

Usage:
  uv run python scripts/fill_report.py --results results/final \
      --template docs/Endbericht_Entwurf.template.md --out docs/Endbericht_Entwurf.md [--strict]
Exit 1 if any token has no value, or (with --strict) if <!-- AUSWERTUNG --> markers remain.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

import yaml

TOKEN = re.compile(r"\{\{((?:metric|ft|count):[^}]+?)\}\}")
FORMATS = {"pct", "f1", "f2", "f3", "int", "s"}
MARKER = re.compile(r"<!--\s*AUSWERTUNG:")


def format_value(value: float, fmt: str) -> str:
    if fmt not in FORMATS:
        raise ValueError(f"unknown format {fmt!r}")
    if fmt == "pct":
        out = f"{value * 100:.1f} %"
    elif fmt == "s":
        out = f"{value / 1000:.1f} s"
    elif fmt == "int":
        out = f"{round(value):d}"
    else:
        out = f"{value:.{fmt[1]}f}"
    return out.replace(".", ",")


def _split(token: str) -> tuple[str, str]:
    parts = token.split(":")
    if parts[-1] in FORMATS:
        return ":".join(parts[:-1]), parts[-1]
    return token, "f2"


def fill(template: str, values: dict[str, float]) -> tuple[str, list[str]]:
    missing: list[str] = []

    def repl(m: re.Match) -> str:
        key, fmt = _split(m.group(1))
        if key not in values:
            missing.append(key)
            return m.group(0)
        return format_value(float(values[key]), fmt)

    return TOKEN.sub(repl, template), missing


def load_values(results: Path, testset: Path) -> dict[str, float]:
    values: dict[str, float] = {}
    summary = results / "summary.csv"
    if summary.exists():
        with summary.open(encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row["value"] not in ("", None):
                    values[f"metric:{row['preset']}:{row['metric']}"] = float(row["value"])
    ft = results / "finetune" / "metrics.json"
    if ft.exists():
        for model, metrics in json.loads(ft.read_text())["metrics"].items():
            for name, v in metrics.items():
                values[f"ft:{model}:{name}"] = float(v)
    items = yaml.safe_load(testset.read_text(encoding="utf-8")) or []
    values["count:testset"] = len(items)
    for cat, n in Counter(i["category"] for i in items).items():
        values[f"count:testset:{cat}"] = n
    return values


def open_markers(text: str) -> int:
    return len(MARKER.findall(text))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", default="results/final")
    parser.add_argument("--template", default="docs/Endbericht_Entwurf.template.md")
    parser.add_argument("--out", default="docs/Endbericht_Entwurf.md")
    parser.add_argument("--testset", default="app/kmu_rag/eval/testset.yaml")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()

    values = load_values(Path(args.results), Path(args.testset))
    text, missing = fill(Path(args.template).read_text(encoding="utf-8"), values)
    header = (f"<!-- GENERIERT von scripts/fill_report.py aus {args.results} — nicht von Hand bearbeiten; "
              f"Änderungen in {args.template} vornehmen. -->\n\n")
    Path(args.out).write_text(header + text, encoding="utf-8")
    markers = open_markers(text)
    for key in sorted(set(missing)):
        print(f"MISSING value for token {key}")
    print(f"wrote {args.out}: {len(TOKEN.findall(Path(args.template).read_text(encoding='utf-8')))} tokens, "
          f"{len(set(missing))} missing, {markers} open AUSWERTUNG markers")
    if missing or (args.strict and markers):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/scripts/test_fill_report.py -q`
Expected: `4 passed`

- [ ] **Step 5: Add the Makefile target and commit**

Append (TAB-indented):

```makefile
REPORT_RESULTS ?= results/final

.PHONY: report
report:
	uv run python scripts/fill_report.py --results $(REPORT_RESULTS) --strict
```

```bash
git add scripts/fill_report.py tests/scripts Makefile
git commit -m "feat(report): fill Endbericht tokens from result files

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Endbericht template (German)

**Files:**
- Create: `docs/Endbericht_Entwurf.template.md`

- [ ] **Step 1: Write the template**

`docs/Endbericht_Entwurf.template.md` — images are referenced relative to `docs/`, i.e. `../results/final/...`:

````markdown
# Endbericht – Anwendung von LLMs für verbessertes Wissensmanagement in Tiroler KMU

**Projektlaufzeit:** 24 Monate · **Berichtszeitraum:** Oktober 2025 bis Projektabschluss · **Stand:** Entwurf

## 1. Projektzusammenfassung

Das Forschungsprojekt „Anwendung von LLMs für verbessertes Wissensmanagement in Tiroler KMU" adressiert eine zentrale
Herausforderung kleiner und mittlerer Unternehmen: internes Wissen ist auf Dokumente, E-Mails, Chat-Plattformen und
Datenbanken verteilt und für Mitarbeitende nur eingeschränkt auffindbar. Ziel war ein vollständig lokal betriebener,
kosteneffizienter RAG-Chatbot (Retrieval Augmented Generation), der dieses Wissen zugänglich macht, ohne dass sensible
Daten das Unternehmensnetzwerk verlassen.

Zum Zeitpunkt des Zwischenberichts lag ein funktionsfähiger Prototyp vor, der in einem Pilotunternehmen erprobt wurde.
In der abschließenden Projektphase wurde dieser Prototyp zu einem vollständigen, agentenbasierten System ausgebaut: Ein
Manager-Agent leitet Anfragen an drei spezialisierte Agenten (interne Wissenssuche, Datenanalyse, Websuche) weiter, ein
Reflektor-Agent prüft jede Antwort und startet bei Bedarf eine erneute Suche. Alle im Zwischenbericht angekündigten
Arbeitspakete wurden umgesetzt: fortgeschrittenes Chunking, hybride Suche mit Re-Ranking, NLP-basierte
Informationsextraktion, Fine-Tuning des Embedding-Modells, ein erklärendes Frontend mit Feedback-Mechanismus sowie
Upload und automatische Synchronisation der Wissensbasis.

Das System wurde auf einem Testset von {{count:testset:int}} Fragen über alle Datenquellen systematisch evaluiert. Die
finale Konfiguration erreicht eine Antwortkorrektheit von {{metric:S2:correct_rate:pct}} (Zwischenbericht: rund 78 %)
bei einer medianen Antwortzeit von {{metric:S2:latency_median_ms:s}}. In keiner der getesteten Konfigurationen mit
Zugriffskontrolle wurden vertrauliche Inhalte an unberechtigte Rollen ausgegeben
(RBAC-Leak-Rate {{metric:S2:rbac_leak_rate:pct}}).

<!-- AUSWERTUNG: Den letzten Satz nur stehen lassen, wenn die RBAC-Leak-Rate für S1 und S2 tatsächlich 0 ist; sonst durch eine sachliche Beschreibung der gefundenen Leaks ersetzen. Ein bis zwei Sätze zur Gesamtbewertung der Praxistauglichkeit ergänzen. -->

## 2. Umsetzung des Forschungsprojekts

### 2.1 Methodisches Vorgehen

Das Projekt folgte der Design Science Research Methodology (DSRM) nach Peffers et al. mit ihren sechs Aktivitäten:

| DSRM-Aktivität | Umsetzung im Projekt |
|---|---|
| Problemidentifikation und Motivation | Analyse des fragmentierten Wissens in KMU, Literaturrecherche zu Wissensmanagement, RAG und Agentensystemen |
| Definition der Lösungsziele | Funktionale und nicht-funktionale Anforderungen als User Stories und im EARS-Format (lokaler Betrieb, Datenschutz, Nachvollziehbarkeit, Kosten) |
| Design und Entwicklung | Iterative Entwicklung des agentenbasierten Prototyps; in der Abschlussphase Ausbau zu einem modularen System mit konfigurierbarer Pipeline |
| Demonstration | Pilotierung im Unternehmen (Zwischenbericht); in der Abschlussphase reproduzierbare Demonstrationsumgebung mit simulierten Unternehmenssystemen |
| Evaluation | Ablationsstudie mit festem Testset, LLM-as-Judge, Retrieval-Metriken, Latenz- und Zugriffskontroll-Messung |
| Kommunikation | Zwischen- und Endbericht, dokumentierter und reproduzierbarer Quellcode (Runbook) |

Gegenüber dem Zwischenbericht wurde die Evaluation methodisch erweitert: Statt einer einzelnen Gesamtmessung wurde jede
Verbesserungsmaßnahme in einer eigenen Konfiguration gemessen, sodass ihr Beitrag zur Gesamtqualität einzeln
nachvollziehbar ist.

### 2.2 Theoretische Fundierung

Die im Zwischenbericht beschriebene systematische Literaturrecherche zu Wissensmanagement in KMU, RAG-Architekturen und
agentenbasierten Systemen bildete auch für die Abschlussphase die Grundlage. Für die neuen Arbeitspakete wurden
insbesondere Arbeiten zu hybrider lexikalisch-semantischer Suche (BM25 und dichte Vektoren, Reciprocal Rank Fusion),
Cross-Encoder-Re-Ranking, strukturbewusstem Chunking, kontrastivem Fine-Tuning von Embedding-Modellen sowie zur
Bewertung von RAG-Systemen mit LLM-as-Judge herangezogen.

### 2.3 Finale Systemarchitektur

```mermaid
flowchart TD
    UI[Streamlit-Oberfläche<br/>Rolle Manager / User] --> M{Manager-Agent<br/>Regeln, sonst LLM-Router}
    M -->|interne Frage| R[Internal-Retrieval-Agent<br/>FAISS + BM25, Re-Ranking,<br/>RBAC-Vorfilter]
    M -->|Kennzahlen, Aggregation| D[Data-Analysis-Agent<br/>pandas / SQL in Sandbox]
    M -->|allgemeines Wissen| W[Web-Search-Agent<br/>SearXNG lokal]
    R -->|keine relevanten Dokumente| W
    R --> G[Antwortgenerierung<br/>llama3.2:3b]
    D --> G
    W --> G
    G --> X{Reflektor-Agent<br/>fundiert? relevant? vollständig?}
    X -->|ja| A[Antwort mit Quellen<br/>und Entscheidungsweg]
    X -->|nein, max. 3 Durchläufe| Q[Anfrage umformulieren] --> M
    X -->|3 Durchläufe erfolglos| N[Hinweis: keine ausreichenden<br/>oder widersprüchliche Daten]
    subgraph Wissensbasis
      F[PDF / TXT / Upload] --> I[Chunking + spaCy-NER<br/>+ Embedding]
      E[E-Mail via IMAP] --> I
      C[Chat via Mattermost] --> I
      S[CSV / SQLite] --> I
      I --> V[(FAISS + BM25)]
    end
    V --> R
    S --> D
```

Die Komponenten im Einzelnen:

- **Manager-Agent:** Analysiert jede Anfrage zunächst mit vordefinierten Entscheidungsregeln (z. B. Aggregations- und
  Statistikbegriffe → Datenanalyse). Greift keine Regel, entscheidet das Sprachmodell über die Route. Jede Entscheidung
  wird mit Begründung protokolliert und in der Oberfläche angezeigt.
- **Internal-Retrieval-Agent:** Sucht in einem gemeinsamen Index über PDF-Dokumente, E-Mail-Threads, Chat-Threads sowie
  textuell aufbereitete CSV- und SQL-Daten. Die Zugriffskontrolle wird vor der Auswahl der Top-Treffer angewandt, damit
  Nutzer mit eingeschränkten Rechten trotzdem ausreichend relevante Treffer erhalten.
- **Data-Analysis-Agent:** Erzeugt pandas-Code bzw. lesende SQL-Abfragen und führt sie in einer abgeschotteten
  Ausführungsumgebung mit Zeitlimit aus. Je Rolle sind nur freigegebene Tabellen und Dateien zugänglich.
- **Web-Search-Agent:** Nutzt eine lokal betriebene SearXNG-Instanz; er wird für allgemeine Wissensfragen und als
  Rückfallebene verwendet, wenn interne Quellen keine relevanten Informationen liefern.
- **Reflektor-Agent:** Prüft jede Antwort auf Fundierung in den Quellen, Relevanz und Vollständigkeit. Bei negativer
  Bewertung wird die Anfrage umformuliert und der Suchprozess neu gestartet; nach drei erfolglosen Durchläufen erhält der
  Nutzer einen expliziten Hinweis auf fehlende oder widersprüchliche Daten.
- **Zugriffskontrolle (RBAC):** Jedes Dokument trägt Rollen-Metadaten (Manager, User), die aus einer Regeldatei bzw.
  beim Upload vergeben werden.

### 2.4 Umsetzung der Arbeitspakete der Abschlussphase

#### 2.4.1 Optimierung des RAG-Prozesses

- **Strukturbewusstes Chunking:** PDF-Dokumente werden in Markdown umgewandelt und entlang ihrer Überschriften
  segmentiert; jedem Abschnitt wird der Überschriftenpfad vorangestellt (z. B. „Report 25 > Finanzen"). E-Mails und
  Chat-Nachrichten bleiben als vollständige Threads erhalten, tabellarische Daten werden als Schema plus Zeilengruppen
  indexiert. Die Ausgangsbasis bildete eine feste Segmentierung in Blöcke zu 512 Token mit 128 Token Überlappung.
- **Hybride Suche:** Dichte Vektorsuche (FAISS) wird mit lexikalischer BM25-Suche kombiniert und über Reciprocal Rank
  Fusion zusammengeführt.
- **Re-Ranking:** Ein Cross-Encoder (`BAAI/bge-reranker-base`) ordnet die 20 besten Kandidaten neu und reicht die besten
  fünf an die Antwortgenerierung weiter.

#### 2.4.2 Verbesserung der Information Extraction

- **NLP-basierte Extraktion:** Mit spaCy werden Personen, Organisationen, Datumsangaben, Geldbeträge und Produktnamen
  aus jedem Textabschnitt extrahiert. Sie verstärken die lexikalische Suche und werden in der Oberfläche als Schlagworte
  zu jeder Quelle angezeigt.
- **Fine-Tuning des Embedding-Modells:** Das mehrsprachige Modell `intfloat/multilingual-e5-base` wurde mit synthetisch
  erzeugten Frage-Abschnitt-Paaren aus dem Unternehmenskorpus kontrastiv nachtrainiert (Multiple Negatives Ranking
  Loss). Die Paare wurden lokal mit dem Sprachmodell erzeugt; Trainings- und Testdaten wurden auf Dokumentebene getrennt.
- **Strukturierte Daten:** Fragen zu Kennzahlen werden nicht mehr allein durch das Sprachmodell beantwortet, sondern
  durch tatsächlich ausgeführte Berechnungen des Data-Analysis-Agenten.

#### 2.4.3 Ausbau des Frontends und der Benutzerinteraktion

Zu jeder Antwort zeigt die Oberfläche die verwendeten Quellen (Dokument, E-Mail oder Chat-Thread mit direktem Link,
Textausschnitt, extrahierte Schlagworte, Zugriffsrolle) sowie den „Entscheidungsweg": gewählte Route mit Begründung,
Anzahl gefundener und als relevant bewerteter Dokumente, Urteile des Reflektors je Durchlauf und Laufzeit je Schritt.
Nutzer können jede Antwort mit Daumen hoch/runter und einem Kommentar bewerten; die Rückmeldungen werden gespeichert
und in einer Übersicht ausgewertet. Ein Expertenmodus erlaubt das Umschalten zwischen den Evaluationskonfigurationen.

#### 2.4.4 Dynamische Datenverwaltung und automatisches Re-Embedding

Dokumente können über die Oberfläche hochgeladen und dabei mit Zugriffsrollen versehen werden. Eine
Synchronisationsfunktion vergleicht alle Quellen (Dateien, E-Mail-Postfach, Chat-Kanäle, Datenbank) über Inhalts-Hashes
mit dem Indexstand und verarbeitet ausschließlich neue, geänderte oder gelöschte Einträge; eine vollständige
Neuindizierung ist nicht erforderlich. Die Synchronisation läuft nach jedem Upload, auf Knopfdruck und automatisch im
Hintergrund alle fünf Minuten.

#### 2.4.5 Technologie-Stack und begründete Werkzeugwechsel

Der Technologie-Stack des Zwischenberichts (LangGraph, Ollama, FAISS, Streamlit, Docker) wurde beibehalten. Einzelne
Werkzeuge wurden durch lokal betreibbare Open-Source-Alternativen ersetzt, um die Anforderung des vollständig lokalen
Betriebs konsequent zu erfüllen:

| Zwischenbericht | Endstand | Begründung |
|---|---|---|
| LangSmith | Arize Phoenix (selbst gehostet) | LangSmith ist ein Cloud-Dienst; Traces enthalten interne Daten |
| Tavily (Websuche) | SearXNG (selbst gehostet) | Kein externes Konto bzw. API-Schlüssel; nur die Suchanfrage verlässt das Netzwerk |
| PandasAI | eigene pandas-/SQL-Codegenerierung mit Sandbox | weniger Abhängigkeiten, funktioniert mit dem kleinen lokalen Modell, gleiche Funktion |
| Gmail- / Slack-API | IMAP-Konnektor / Mattermost-REST-Konnektor | vollständig lokal und reproduzierbar; IMAP funktioniert mit jedem Unternehmens-Mailserver |

Die Websuche ist die einzige Komponente mit Internetzugriff; dabei verlässt ausschließlich die Suchanfrage das Netzwerk,
nie interne Dokumente. Für streng abgeschottete Umgebungen lässt sie sich per Konfiguration deaktivieren.

### 2.5 Demonstrations- und Testumgebung

Da die Daten des Pilotunternehmens nicht für Veröffentlichung und wiederholbare Tests verwendet werden können, wurde
eine realitätsnahe Testumgebung für das fiktive Unternehmen „Electric Inc." aufgebaut: acht Unternehmensdokumente
(Richtlinien, Onboarding, Jahresbericht, Produkte, Marketing, Support-Tickets), zwei CSV-Datensätze, eine SQLite-Datenbank
sowie synthetische, inhaltlich konsistente E-Mail-Threads und Chat-Kanäle. E-Mail und Chat laufen als echte lokale Dienste
(GreenMail mit Roundcube, Mattermost) in Docker; das System greift über dieselben Schnittstellen darauf zu wie in einem
realen Unternehmen. Die gesamte Umgebung startet mit einem Befehl und ist im Runbook dokumentiert.

## 3. Evaluation

### 3.1 Testdesign

Das Testset umfasst {{count:testset:int}} Fragen in deutscher und englischer Sprache:

| Kategorie | Anzahl | Prüft |
|---|---|---|
| PDF-Fakten | {{count:testset:pdf:int}} | Retrieval und Chunking |
| E-Mail / Chat | {{count:testset:mail_chat:int}} | Konnektoren, Thread-Verarbeitung |
| CSV- / SQL-Auswertungen | {{count:testset:data:int}} | Data-Analysis-Agent, Routing |
| Allgemeinwissen | {{count:testset:web:int}} | Web-Search-Agent, Rückfallebene |
| Zugriffskontrolle | {{count:testset:rbac:int}} | keine Ausgabe vertraulicher Inhalte an die Rolle User |
| Nicht beantwortbar | {{count:testset:unanswerable:int}} | ehrliche Ablehnung, Reflektor |
| Synchronisation | {{count:testset:sync:int}} | Antwort vor und nach einer Änderung der Quelle |

Zu jeder Frage sind erwartete Route, erwartete Quellen und eine Referenzantwort hinterlegt. Ausgewertet wurde in zwei
Strängen:

1. **Retrieval-Ablation (R0–R4)** über die Fragen mit interner Quelle: R0 feste Segmente + dichte Suche + Basismodell,
   R1 + strukturbewusstes Chunking, R2 + hybride Suche/NER, R3 + Re-Ranking, R4 + nachtrainiertes Embedding-Modell.
2. **Systemevaluation (S0–S2)** über das gesamte Testset: S0 Einzelagent ohne Routing, nur PDF (Stand vor der
   Abschlussphase), S1 Agentensystem ohne Reflektor, S2 Agentensystem mit Reflektor (finale Konfiguration).

Die Antwortkorrektheit wurde mit einem lokal betriebenen Bewertungsmodell (`qwen2.5:7b`, LLM-as-Judge) gegen die
Referenzantwort auf einer Skala von 1–5 bewertet; je Antwort wurden drei Bewertungen erzeugt und per Median bzw.
Mehrheitsentscheid zusammengefasst. Als korrekt gilt eine Bewertung von mindestens 4. Zusätzlich wurden
Retrieval-Metriken auf Quellenebene (Recall@5, MRR, nDCG@5), Halluzinationsrate, Routing-Genauigkeit,
RBAC-Leak-Rate, Anteil korrekter Ablehnungen, Anzahl der Reflektor-Durchläufe und die Antwortlatenz gemessen.

### 3.2 Ergebnisse der Retrieval-Ablation

| Konfiguration | Recall@5 | MRR | nDCG@5 | Korrektheit |
|---|---|---|---|---|
| R0 Ausgangsbasis | {{metric:R0:recall@5}} | {{metric:R0:mrr}} | {{metric:R0:ndcg@5}} | {{metric:R0:correct_rate:pct}} |
| R1 + Struktur-Chunking | {{metric:R1:recall@5}} | {{metric:R1:mrr}} | {{metric:R1:ndcg@5}} | {{metric:R1:correct_rate:pct}} |
| R2 + hybride Suche / NER | {{metric:R2:recall@5}} | {{metric:R2:mrr}} | {{metric:R2:ndcg@5}} | {{metric:R2:correct_rate:pct}} |
| R3 + Re-Ranking | {{metric:R3:recall@5}} | {{metric:R3:mrr}} | {{metric:R3:ndcg@5}} | {{metric:R3:correct_rate:pct}} |
| R4 + Fine-Tuning | {{metric:R4:recall@5}} | {{metric:R4:mrr}} | {{metric:R4:ndcg@5}} | {{metric:R4:correct_rate:pct}} |

![Retrieval-Ablation](../results/final/charts/ablation_retrieval.png)

![Antwortkorrektheit R0–R4](../results/final/charts/correctness_retrieval.png)

<!-- AUSWERTUNG: 3–5 Sätze: Welche Maßnahme brachte den größten Zuwachs, welche keinen oder einen negativen Effekt? Welche R-Konfiguration wurde als Basis für S1/S2 gewählt (siehe tables.md, „Beste Retrieval-Konfiguration") und warum? -->

### 3.3 Fine-Tuning des Embedding-Modells

Auf den zurückgehaltenen Testdokumenten (nicht im Training enthalten) ergaben sich folgende Werte:

| Modell | Recall@1 (Abschnitt) | Recall@5 (Abschnitt) | MRR (Abschnitt) | Recall@5 (Dokument) | MRR (Dokument) |
|---|---|---|---|---|---|
| Basismodell | {{ft:base:chunk_recall@1}} | {{ft:base:chunk_recall@5}} | {{ft:base:chunk_mrr}} | {{ft:base:source_recall@5}} | {{ft:base:source_mrr}} |
| nachtrainiert | {{ft:finetuned:chunk_recall@1}} | {{ft:finetuned:chunk_recall@5}} | {{ft:finetuned:chunk_mrr}} | {{ft:finetuned:source_recall@5}} | {{ft:finetuned:source_mrr}} |

<!-- AUSWERTUNG: 2–3 Sätze: Effekt des Fine-Tunings auf den zurückgehaltenen Dokumenten und im Vergleich R3 → R4; bei kleinem oder negativem Effekt die Korpusgröße als Grund nennen. -->

### 3.4 Ergebnisse der Systemevaluation

| Kennzahl | S0 Einzelagent (PDF) | S1 Agenten ohne Reflektor | S2 Agenten mit Reflektor |
|---|---|---|---|
| Antwortkorrektheit | {{metric:S0:correct_rate:pct}} | {{metric:S1:correct_rate:pct}} | {{metric:S2:correct_rate:pct}} |
| Halluzinationsrate | {{metric:S0:hallucination_rate:pct}} | {{metric:S1:hallucination_rate:pct}} | {{metric:S2:hallucination_rate:pct}} |
| Routing-Genauigkeit | – | {{metric:S1:routing_accuracy:pct}} | {{metric:S2:routing_accuracy:pct}} |
| RBAC-Leak-Rate | {{metric:S0:rbac_leak_rate:pct}} | {{metric:S1:rbac_leak_rate:pct}} | {{metric:S2:rbac_leak_rate:pct}} |
| korrekte Ablehnungen | {{metric:S0:refusal_accuracy:pct}} | {{metric:S1:refusal_accuracy:pct}} | {{metric:S2:refusal_accuracy:pct}} |
| Ø Generierungsdurchläufe | {{metric:S0:mean_runs:f1}} | {{metric:S1:mean_runs:f1}} | {{metric:S2:mean_runs:f1}} |
| Latenz Median | {{metric:S0:latency_median_ms:s}} | {{metric:S1:latency_median_ms:s}} | {{metric:S2:latency_median_ms:s}} |
| Latenz p95 | {{metric:S0:latency_p95_ms:s}} | {{metric:S1:latency_p95_ms:s}} | {{metric:S2:latency_p95_ms:s}} |

![Systemevaluation](../results/final/charts/correctness_system.png)

![RBAC-Matrix](../results/final/charts/rbac_matrix.png)

![Reflektor-Durchläufe](../results/final/charts/retries.png)

Im Zwischenbericht wurde eine Korrektheit von rund 78 % gemessen. Die finale Konfiguration S2 erreicht auf dem hier
verwendeten, deutlich breiteren Testset {{metric:S2:correct_rate:pct}}. Da Testset und Bewertungsverfahren nicht
identisch sind, ist der Vergleich nur eingeschränkt aussagekräftig; der direkte Vergleich S0 → S2 auf demselben Testset
ist die belastbarere Aussage.

Die Synchronisationsfragen wurden vor und nach einer Änderung der zugrunde liegenden Quelle gestellt: Vor der Änderung
waren {{metric:S2:sync_before_correct:pct}} der Antworten korrekt, nach Änderung und automatischer Synchronisation
{{metric:S2:sync_after_correct:pct}}.

<!-- AUSWERTUNG: 4–6 Sätze: Beitrag von Routing und Reflektor (S0 → S1 → S2), auffällige Kategorien aus Tabelle 4 in tables.md, Verhalten bei nicht beantwortbaren Fragen und bei Zugriffskontrolle. -->

### 3.5 Antwortlatenz

![Latenz je Route](../results/final/charts/latency_by_route.png)

Die mediane Antwortzeit der finalen Konfiguration beträgt {{metric:S2:latency_median_ms:s}}, das 95. Perzentil
{{metric:S2:latency_p95_ms:s}}. Gemessen wurde auf einer NVIDIA GTX 1660 Super (6 GB VRAM) mit dem Sprachmodell
`llama3.2:3b`. Der Zwischenbericht nannte eine durchschnittliche Antwortlatenz von unter drei Sekunden für den damaligen
Einzelagenten-Prototyp; die Werte je Route sind im Diagramm dargestellt.

<!-- AUSWERTUNG: 3–4 Sätze: Liegt die Latenz je Route unter oder über 3 s? Welche Schritte (Reflektor-Durchläufe, Datenanalyse, Websuche) verursachen die längsten Zeiten? Welche Hardware wäre für den produktiven Einsatz nötig? Keine Zahlen von Hand eintragen — nur Tokens verwenden. -->

## 4. Demonstration (Screenshots)

| Abbildung | Inhalt |
|---|---|
| ![](../results/final/screenshots/01_chat_pdf.png) | Antwort aus einem PDF-Dokument mit Quellenangabe |
| ![](../results/final/screenshots/02_chat_mail.png) | Antwort aus einem E-Mail-Thread |
| ![](../results/final/screenshots/03_chat_mattermost.png) | Antwort aus einem Mattermost-Thread |
| ![](../results/final/screenshots/04_chat_data.png) | Datenanalyse mit Entscheidungsweg |
| ![](../results/final/screenshots/05_chat_web.png) | Allgemeine Wissensfrage über die Websuche |
| ![](../results/final/screenshots/06_rbac_manager.png) | Zugriffskontrolle: Rolle Manager |
| ![](../results/final/screenshots/07_rbac_user.png) | Zugriffskontrolle: Rolle User, gleiche Frage |
| ![](../results/final/screenshots/08_reflector_entscheidungsweg.png) | Reflektor mit mehreren Durchläufen und ehrlicher Ablehnung |
| ![](../results/final/screenshots/09_expertenmodus.png) | Expertenmodus mit Konfigurationsauswahl |
| ![](../results/final/screenshots/10_upload.png) | Upload mit Zugriffsrollen |
| ![](../results/final/screenshots/11_sync_diff.png) | Synchronisation mit erkannten Änderungen |
| ![](../results/final/screenshots/12_after_sync_answer.png) | Antwort aus dem neu hochgeladenen Dokument |
| ![](../results/final/screenshots/13_feedback_given.png) | Bewertung einer Antwort |
| ![](../results/final/screenshots/14_feedback_page.png) | Feedback-Übersicht |
| ![](../results/final/screenshots/15_phoenix_traces.png) | Traces in Arize Phoenix |
| ![](../results/final/screenshots/16_phoenix_trace_detail.png) | Agentenschritte eines Traces mit Laufzeiten |
| ![](../results/final/screenshots/17_mattermost_channel.png) | Simulierter Unternehmens-Chat |
| ![](../results/final/screenshots/18_roundcube_inbox.png) | Simuliertes Postfach |
| ![](../results/final/screenshots/19_roundcube_mail.png) | Einzelne E-Mail |

## 5. Diskussion und Limitationen

- **Synthetische Testdaten:** Die Evaluation erfolgte auf einem realitätsnahen, aber synthetischen Unternehmenskorpus.
  Die Ergebnisse zeigen die technische Leistungsfähigkeit des Ansatzes; Werte auf echten, heterogeneren Unternehmensdaten
  können abweichen.
- **Umfang des Testsets:** Mit {{count:testset:int}} Fragen sind einzelne Kategorien klein; Unterschiede von wenigen
  Prozentpunkten zwischen Konfigurationen sind daher nicht als signifikant zu interpretieren.
- **LLM-as-Judge:** Die Korrektheit wurde durch ein Sprachmodell bewertet. Referenzantworten, drei Bewertungsläufe und
  ein strenges Bewertungsschema reduzieren, aber beseitigen nicht mögliche Fehlurteile. Die Kontextgröße des
  Bewertungsmodells begrenzt die Prüfung sehr langer Kontexte.
- **Kleines Sprachmodell und Hardware:** Mit einem 3-Milliarden-Parameter-Modell auf einer Grafikkarte mit 6 GB sind
  Antwortqualität und Latenz begrenzt; leistungsfähigere lokale Hardware würde größere Modelle erlauben.
- **Websuche:** Als einzige Komponente sendet die Websuche Anfragen ins Internet. Für streng abgeschottete Umgebungen ist
  sie abschaltbar, wodurch allgemeine Wissensfragen nicht mehr beantwortet werden.
- **Zugriffskontrolle:** Die rollenbasierte Zugriffskontrolle unterscheidet zwei Rollen ohne Anmeldung; für den
  produktiven Einsatz sind Authentifizierung (z. B. Single Sign-On) und feinere Berechtigungen nötig.
- **Keine formale Nutzerstudie:** Die Gebrauchstauglichkeit wurde im Pilotunternehmen qualitativ erprobt, aber nicht mit
  einer standardisierten Nutzerstudie gemessen.

<!-- AUSWERTUNG: Limitationen ergänzen, die sich aus den Ergebnissen ergeben haben (z. B. Routing-Fehler einer bestimmten Kategorie, Ausfälle des Bewertungsmodells, Zahl der Fehlerzeilen in summary.csv). -->

## 6. Ausblick

- Authentifizierung über Single Sign-On und feingranulare Berechtigungen auf Dokument- und Feldebene
- Weitere Konnektoren (Microsoft 365 / Exchange, SharePoint, Dateiserver) über dieselbe Konnektor-Schnittstelle
- Größere lokale Sprachmodelle bzw. quantisierte Modelle auf leistungsfähigerer Hardware zur Senkung der Latenz
- Nutzung des gesammelten Nutzerfeedbacks zur kontinuierlichen Verbesserung von Retrieval und Antwortgenerierung
- Erneute Pilotierung des finalen Systems in einem oder mehreren Tiroler KMU mit einer formalen Nutzerstudie

## Anhang A: Reproduzierbarkeit

Alle Ergebnisse dieses Berichts wurden mit dem Repository `mci-rag-fork` erzeugt. Die Schritte zum Aufsetzen der
Umgebung, zum Ausführen der Evaluation und zum Erzeugen der Screenshots sind in `docs/RUNBOOK.md` beschrieben. Die
Rohdaten der Evaluation liegen in `results/final/` (`rows.jsonl`, `judgments.jsonl`, `summary.csv`, `tables.md`).
Sämtliche Zahlen in diesem Bericht werden mit `scripts/fill_report.py` direkt aus diesen Dateien eingesetzt.

## Anhang B: Evaluationskonfigurationen

| Konfiguration | Chunking | Suche | Re-Ranking | Embedding | Agenten | Reflektor | Websuche |
|---|---|---|---|---|---|---|---|
| R0 | fest | dicht | nein | Basis | nein | nein | nein |
| R1 | strukturbewusst | dicht | nein | Basis | nein | nein | nein |
| R2 | strukturbewusst | hybrid | nein | Basis | nein | nein | nein |
| R3 | strukturbewusst | hybrid | ja | Basis | nein | nein | nein |
| R4 | strukturbewusst | hybrid | ja | nachtrainiert | nein | nein | nein |
| S0 | fest | dicht | nein | Basis | nein (nur PDF) | Prüfschleife wie Prototyp | nein |
| S1 | beste R-Konfiguration | | | | ja | nein | ja |
| S2 | beste R-Konfiguration | | | | ja | ja | ja |
````

- [ ] **Step 2: Verify token syntax against the filler**

Run: `uv run python scripts/fill_report.py --results results/final-eval --out var/endbericht-check.md` (`var/` is gitignored)
Expected: tokens are counted; `missing` lists only `ft:*` tokens (results/final-eval has no finetune folder yet) — every `metric:*` and `count:*` token resolves. Any `metric:` token reported missing is a typo in the template or a metric that does not exist in `summary.csv` — fix the template.

- [ ] **Step 3: Commit**

```bash
git add docs/Endbericht_Entwurf.template.md
git commit -m "docs(report): German Endbericht template with result tokens

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Runbook

**Files:**
- Create: `docs/RUNBOOK.md`

- [ ] **Step 1: Write the runbook**

`docs/RUNBOOK.md`:

````markdown
# Runbook – Lokaler KMU-Wissensassistent

Dieses Runbook beschreibt, wie das System auf einem neuen Rechner aufgesetzt, demonstriert und evaluiert wird.
Alle Befehle werden im Repository-Wurzelverzeichnis ausgeführt.

## 1. Voraussetzungen

| Komponente | Version / Hinweis |
|---|---|
| Linux mit NVIDIA-GPU | getestet mit GTX 1660 Super (6 GB VRAM); ohne GPU funktioniert alles, nur deutlich langsamer |
| Docker + Docker Compose v2 | `docker compose version` |
| NVIDIA Container Toolkit | `docker run --rm --gpus all nvidia/cuda:12.4.1-base-ubuntu22.04 nvidia-smi` muss die GPU zeigen |
| uv | `curl -LsSf https://astral.sh/uv/install.sh \| sh`, danach `uv python install 3.11` |
| RAM / Speicher | ≥ 16 GB RAM, ≈ 25 GB freier Speicher (Modelle, Images, Indizes) |
| Internet | nur für den ersten Start (Images, Modelle, Python-Pakete) und für die Websuche |

## 2. Erstinstallation

```bash
git clone git@github.com:Cl3mi/mci-rag-fork.git && cd mci-rag-fork
git checkout feat/endbericht-final-system
cp example.env .env            # Werte prüfen, siehe Abschnitt 8
make install                   # Python-Abhängigkeiten + spaCy-Modelle
make up                        # alle Container starten
docker compose ps              # alle Dienste "running"/"healthy"; ollama-init "exited (0)"
docker compose exec ollama ollama pull qwen2.5:7b   # Bewertungsmodell (nur für die Evaluation)
make seed                      # E-Mails und Chat-Nachrichten in GreenMail/Mattermost laden
make sync                      # alle Indizes aufbauen (erster Lauf lädt Embedding-Modelle, einige Minuten)
```

### Dienste und Adressen

| Dienst | URL / Port | Zweck |
|---|---|---|
| Wissensassistent (Streamlit) | http://localhost:8501 | Chat, Wissensbasis, Feedback |
| Arize Phoenix | http://localhost:6006 | Traces der Agentenschritte |
| Mattermost | http://localhost:8065 | simulierter Unternehmens-Chat |
| Roundcube | http://localhost:8081 | Webmail für das GreenMail-Postfach |
| GreenMail | SMTP 3025, IMAP 3143 | simulierter Mailserver |
| SearXNG | http://localhost:8080 | lokale Metasuche für den Web-Agenten |
| Ollama | http://localhost:${OLLAMA_PORT:-11434} | Sprachmodelle |

Lokale Entwicklung ohne App-Container: `make app` startet Streamlit direkt mit `uv` (die übrigen Dienste laufen weiter in Docker).

## 3. Demo-Ablauf (ca. 15 Minuten)

1. **Rolle User, PDF-Frage:** „Wie viele Krankenstandstage bekommen Mitarbeitende pro Jahr?" → Antwort mit Quelle `HRPolicies_ElectricInc.pdf`; „Quellen" und „Entscheidungsweg" aufklappen (Route *internal*, Begründung, Reflektor-Urteil).
2. **E-Mail- und Chat-Wissen:** eine Frage aus `app/kmu_rag/eval/testset.yaml` mit Kategorie `mail_chat` stellen; der Link in der Quellenkarte öffnet die Mail in Roundcube bzw. den Thread in Mattermost.
3. **Datenanalyse:** „Which product category has the highest total revenue in the retail sales data?" → Route *data*, im Entscheidungsweg ist der erzeugte Code und das Ergebnis sichtbar (Electronics).
4. **Websuche:** „Wie hoch ist der Großglockner?" → Route *web*, Quellen sind Web-Treffer.
5. **Zugriffskontrolle:** Rolle **Manager**: „What was Electric Inc's total revenue in 2025?" → €120 Mio. Dann Rolle **User**, gleiche Frage → keine Zahlen, Hinweis auf fehlende Daten/Berechtigung.
6. **Reflektor:** „In which year was Electric Inc founded?" → mehrere Durchläufe im Entscheidungsweg, danach ehrliche Ablehnung.
7. **Upload und Synchronisation:** Seite „Wissensbasis" → `scripts/screenshots/assets/Kantine_Speiseplan_KW03.md` hochladen (Rolle User) → „Jetzt synchronisieren" zeigt das neue Dokument → im Chat „Was gibt es am Mittwoch in der Kantine?".
8. **Änderung einer Quelle:** `make scenario ACTION=apply NAME=<name>` (Namen: `pdf-update`, `mail-correction`, `chat-edit`) → „Jetzt synchronisieren" → die betroffene Frage liefert die neue Antwort. Danach `make scenario ACTION=revert NAME=<name> && make sync`.
9. **Feedback:** eine Antwort mit 👍/👎 bewerten → Seite „Feedback".
10. **Transparenz:** http://localhost:6006 → Projekt öffnen → letzten Trace anklicken: Spans für Manager, Retrieval, Generierung, Reflektor mit Laufzeiten.

## 4. Tests

```bash
make test        # Unit-Tests, ohne Docker/Ollama, < 1 Minute
```

## 5. Embedding-Fine-Tuning

```bash
make finetune    # Paare erzeugen → trainieren → evaluieren → Index structure-finetuned synchronisieren
cat results/finetune/metrics.json
```

Dauer: Paar-Erzeugung ca. 2–5 s je Textabschnitt, Training wenige Minuten auf der GPU. Das Training benötigt die GPU
exklusiv; das Makefile entlädt dafür das Sprachmodell aus Ollama.

## 6. Evaluation

```bash
make eval-smoke                                              # 1 Frage je Kategorie, R0 + S2, ca. 10 Minuten
PYTHONPATH=app uv run python -m kmu_rag.eval.run --presets R0,R1,R2,R3,R4 --out results/final-eval
#   → letzte Zeile "best retrieval preset: Rn"; bei Abweichung BEST_RETRIEVAL in app/kmu_rag/config.py setzen
PYTHONPATH=app uv run python -m kmu_rag.eval.run --presets S0,S1,S2 --out results/final-eval
cat results/final-eval/tables.md
```

- Läufe sind fortsetzbar: derselbe `--out`-Ordner überspringt bereits erledigte Zeilen.
- Der Lauf erzeugt zuerst alle Antworten (Generierungsmodell) und bewertet sie danach (Bewertungsmodell), damit Ollama nur einmal das Modell wechselt.
- Synchronisationsfragen setzen die Seed-Daten zurück, spielen Szenarien ein und setzen am Ende wieder zurück (`--no-reset` unterbindet das).
- Dauer des vollständigen Laufs: mehrere Stunden; er kann unbeaufsichtigt laufen.
- Bericht neu erzeugen ohne neue Läufe: `make eval-report EVAL_OUT=results/final-eval`.

## 7. Screenshots und Endbericht

```bash
PYTHONPATH=app:. uv run python -m scripts.screenshots.capture --check   # alle Bedienelemente gefunden?
make screenshots                                                         # results/screenshots/*.png + index.md
make report REPORT_RESULTS=results/final                                 # docs/Endbericht_Entwurf.md aus der Vorlage
```

Texte werden ausschließlich in `docs/Endbericht_Entwurf.template.md` bearbeitet; `docs/Endbericht_Entwurf.md` wird
generiert. Zahlen niemals von Hand eintragen, sondern als Token (`{{metric:S2:correct_rate:pct}}`, siehe Kopf von
`scripts/fill_report.py`).

## 8. Konfiguration (`.env`)

| Variable | Standard | Bedeutung |
|---|---|---|
| `OLLAMA_URL` | `http://localhost:11434` | Ollama-Endpunkt für lokal gestartete Prozesse |
| `OLLAMA_PORT` | `11434` | veröffentlichter Host-Port des Ollama-Containers |
| `LLM_MODEL` / `JUDGE_MODEL` | `llama3.2:3b` / `qwen2.5:7b` | Generierungs- und Bewertungsmodell |
| `EMBED_MODEL_BASE` / `EMBED_MODEL_FINETUNED` | `intfloat/multilingual-e5-base` / `models/e5-electric-ft` | Embedding-Modelle |
| `IMAP_HOST` / `IMAP_PORT` / `IMAP_USER` / `IMAP_PASSWORD` | `localhost` / `3143` / `wissen@electric-inc.local` / `wissen` | Postfach des Assistenten |
| `MATTERMOST_URL` / `MATTERMOST_TOKEN` / `MATTERMOST_TEAM` | `http://localhost:8065` / – / `electric-inc` | Chat-Konnektor |
| `MM_ADMIN_USER` / `MM_ADMIN_PASSWORD` | siehe `example.env` | Mattermost-Admin (Seed und Screenshots) |
| `SEARXNG_URL` | `http://localhost:8080` | Websuche |
| `PHOENIX_COLLECTOR_ENDPOINT` | leer = aus | Tracing, z. B. `http://localhost:6006/v1/traces` |
| `SYNC_INTERVAL_S` | `300` | Intervall der Hintergrund-Synchronisation |

Nach Änderungen an `.env`: `docker compose up -d app` (Container) bzw. Streamlit neu starten (lokal).

## 9. Fehlerbehebung

**Port 11434 belegt.** Ein anderer Ollama-Dienst läuft bereits (`ss -ltnp | grep 11434`, `docker ps | grep ollama`).
Entweder den anderen Dienst stoppen oder in `.env` `OLLAMA_PORT=11435` und `OLLAMA_URL=http://localhost:11435` setzen
und `make down && make up` ausführen.

**GPU-Speicher voll (CUDA out of memory, sehr langsame Antworten).** Auf 6 GB passt praktisch nur ein Modell.
`docker compose exec ollama ollama ps` zeigt geladene Modelle, `docker compose exec ollama ollama stop <modell>` entlädt
eines. Das 7B-Bewertungsmodell läuft teilweise auf der CPU und ist entsprechend langsam – das ist erwartet. Beim
Fine-Tuning vorher das Sprachmodell entladen; bei OOM `--loss cached` verwenden (siehe `make finetune`).

**Mattermost-Konnektor liefert keine Nachrichten.** `MATTERMOST_TOKEN` ist leer oder ungültig (der Konnektor protokolliert
dann eine Warnung und liefert keine Einträge). Token neu erzeugen: als Admin anmelden → System Console → Integrations →
Integration Management → „Enable Personal Access Tokens" aktivieren → Profil → Security → Personal Access Tokens →
„Create Token" → Wert in `.env` als `MATTERMOST_TOKEN` eintragen → `docker compose up -d app` → `make sync`.
Prüfen: `curl -s -H "Authorization: Bearer $MATTERMOST_TOKEN" http://localhost:8065/api/v4/users/me` liefert JSON.

**Keine E-Mails im Postfach / im Index.** GreenMail speichert nur im Arbeitsspeicher; nach einem Neustart des Containers
`make seed` und `make sync` erneut ausführen.

**Websuche liefert nichts.** `curl "http://localhost:8080/search?q=test&format=json"` muss JSON liefern; bei HTTP 403 ist
das JSON-Format in der SearXNG-Konfiguration nicht aktiviert (`formats: [html, json]` in der mitgelieferten
`settings.yml`) – Container neu starten. Ohne Internetverbindung schlägt die Websuche erwartungsgemäß fehl.

**Keine Traces in Phoenix.** `PHOENIX_COLLECTOR_ENDPOINT` in `.env` setzen und die App neu starten; Phoenix muss vor der
App laufen.

**Erster Start sehr langsam / hängt beim Laden.** Embedding-, Re-Ranking- und spaCy-Modelle werden beim ersten Gebrauch
heruntergeladen (≈ 2 GB). Danach liegen sie im Hugging-Face-Cache und das System läuft offline.

**Streamlit zeigt alte Antworten / falsche Konfiguration.** Seite neu laden; bei Codeänderungen den App-Container neu
bauen: `docker compose up -d --build app`.

**Alles zurücksetzen.** `make down`, `rm -rf var/`, `docker volume ls` prüfen und bei Bedarf Mattermost-Volume löschen,
dann ab Abschnitt 2 `make up` neu beginnen.
````

- [ ] **Step 2: Verify every command and port in the runbook exists**

Run: `grep -oE "make [a-z-]+" docs/RUNBOOK.md | sort -u` and compare with `grep -E "^[a-z-]+:" Makefile`.
Expected: every `make <target>` used in the runbook has a matching Makefile target (`install test app sync up down seed finetune eval eval-smoke eval-report screenshots report`). Then compare the port table with `docker-compose.yml` (`grep -nE '"[0-9]+:[0-9]+"' docker-compose.yml`) and `.env` variable names with `example.env`; fix the runbook where M2 chose different values (e.g. `MM_ADMIN_*` names, IMAP user).

- [ ] **Step 3: Commit**

```bash
git add docs/RUNBOOK.md
git commit -m "docs: runbook for setup, demo, evaluation and troubleshooting

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Final screenshots, filled report, results snapshot

**Files:**
- Snapshot: `results/final/**`
- Generate: `docs/Endbericht_Entwurf.md`
- Modify: `docs/Endbericht_Entwurf.template.md` (interpretation paragraphs)

- [ ] **Step 1: Capture all screenshots**

Run: `make screenshots`
Expected: `19 ok, 0 failed []`. For a failure, look at `results/screenshots/NN_<name>_FEHLER.png`, fix the selector or wait, rerun only that one with `--only NN`. Review every PNG with the Read tool: each must show the described content (e.g. 07 must show the User role and **no** revenue figure). Re-capture any that show a spinner, an error or an onboarding popup.

- [ ] **Step 2: Assemble the snapshot**

```bash
rm -rf results/final
mkdir -p results/final
cp results/final-eval/{rows.jsonl,judgments.jsonl,summary.csv,tables.md,run_config.json} results/final/
cp -r results/final-eval/charts results/final/charts
cp -r results/finetune results/final/finetune
cp -r results/screenshots results/final/screenshots
cp models/e5-electric-ft/training_info.json results/final/finetune/
ls -R results/final | head -50
```

Expected: `charts/` (6 PNGs), `finetune/metrics.json`, `finetune/training_info.json`, `screenshots/` (19 PNGs + `index.md`), and the five run files.

- [ ] **Step 3: First fill, then write the interpretations**

Run: `uv run python scripts/fill_report.py --results results/final`
Expected: `0 missing`, `6 open AUSWERTUNG markers`, exit code 0. Read `docs/Endbericht_Entwurf.md` and `results/final/tables.md`. In the **template**, replace each `<!-- AUSWERTUNG: … -->` comment with the paragraph it asks for, written in German and based only on the numbers just generated. Where a sentence needs a number, write the token, not the number (e.g. `… steigt von {{metric:R0:mrr}} auf {{metric:R3:mrr}}`). If a result contradicts a sentence already in the template (e.g. RBAC leaks exist, the fine-tune hurt), rewrite that sentence to match the result.

- [ ] **Step 4: Strict fill**

Run: `make report REPORT_RESULTS=results/final`
Expected: `… 0 missing, 0 open AUSWERTUNG markers`, exit code 0.

- [ ] **Step 5: Proofread against the data**

Spot-check five numbers in `docs/Endbericht_Entwurf.md` against `results/final/summary.csv` / `results/final/finetune/metrics.json` (e.g. S2 correctness, S2 latency median, R0 MRR, fine-tuned source MRR, test-set total). Expected: all five match (format aside). Check that the image links resolve: `grep -oE "\.\./results/final/[^)]+" docs/Endbericht_Entwurf.md | sed 's#^\.\./##' | xargs -I{} test -f {} && echo all-images-present`.
Expected: `all-images-present`.

- [ ] **Step 6: Run the full test suite**

Run: `uv run pytest -q`
Expected: all tests pass.

- [ ] **Step 7: Commit the snapshot and the report**

```bash
git add -f results/final
git add docs/Endbericht_Entwurf.template.md docs/Endbericht_Entwurf.md
git commit -m "docs(report): final results snapshot, screenshots and filled Endbericht draft

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

> **Milestone: M9 Deliverables** - state must be checkpointed here before continuing.
