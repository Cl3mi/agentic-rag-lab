"""Automated end-to-end verification of the Streamlit UI (M6 Task 7, steps 1-8) with Playwright.

Runs against the live compose stack (``make up``; UI on :8501, Phoenix on :6006) with the documented
``st-key-*`` selectors, saves a full-page screenshot per step into ``results/m6-e2e/`` and prints
PASS/FAIL with evidence per check. Exit code 1 if any check fails.

    uv run python scripts/verify_ui.py                 # all steps
    uv run python scripts/verify_ui.py --steps 1,3     # subset
    uv run python scripts/verify_ui.py --headed

Notes:
* The LLM is slow (10-60 s per answer) and a small model sometimes ends in the German refusal after
  three runs. ``ask_until`` therefore retries a question with rephrasings (max ``--retries``) and
  reports how many attempts were needed; assertions are never relaxed.
* Step 6 uploads a throw-away .txt (manager-only), asserts, and deletes it again through the UI. The
  state of ``var/uploads.json`` and ``data/uploads`` is compared before/after.
* Chromium: the default Playwright build is used if installed, otherwise any cached
  ``chromium_headless_shell`` / ``chromium`` build under ``~/.cache/ms-playwright``.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "m6-e2e"
FEEDBACK = ROOT / "var" / "feedback.jsonl"
UPLOADS_JSON = ROOT / "var" / "uploads.json"
UPLOADS_DIR = ROOT / "data" / "uploads"

ANSWER = '[class*="st-key-answer_"]'
REFUSAL_MARKERS = ("kann ich nicht beantworten", "keine ausreichend", "nicht in der wissensbasis",
                    "keine informationen")


@dataclass
class Report:
    rows: list[tuple[str, str, bool, str]] = field(default_factory=list)
    step: str = ""

    def check(self, name: str, ok: bool, evidence: str) -> bool:
        evidence = " ".join(str(evidence).split())[:400]
        self.rows.append((self.step, name, bool(ok), evidence))
        print(f"[{'PASS' if ok else 'FAIL'}] {self.step} | {name} | {evidence}", flush=True)
        return bool(ok)


R = Report()


# --------------------------------------------------------------------------- browser helpers
def launch(p, headed: bool):
    try:
        return p.chromium.launch(headless=not headed)
    except Exception:
        pattern = str(Path.home() / ".cache/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-linux64/"
                      "chrome-headless-shell")
        candidates = sorted(glob.glob(pattern)) or sorted(
            glob.glob(str(Path.home() / ".cache/ms-playwright/chromium-*/chrome-linux*/chrome")))
        if not candidates:
            raise
        return p.chromium.launch(executable_path=candidates[-1], headless=not headed)


def shot(page: Page, name: str) -> str:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{name}.png"
    page.screenshot(path=str(path), full_page=True)
    return str(path)


def settle(page: Page, extra: float = 0.7) -> None:
    time.sleep(0.4)
    try:
        page.wait_for_selector('[data-testid="stStatusWidget"]', state="hidden", timeout=180_000)
    except Exception:
        pass
    time.sleep(extra)


def sync_report_text(page: Page) -> str:
    loc = page.locator(".st-key-sync_report")
    return loc.inner_text() if loc.count() else ""


def wait_new_sync(page: Page, previous: str, timeout: int = 180_000) -> str:
    """Wait until the sync report differs from ``previous`` (it carries a HH:MM:SS heading) and return it."""
    deadline = time.time() + timeout / 1000
    while time.time() < deadline:
        cur = sync_report_text(page)
        if cur and cur != previous:
            settle(page, 1.0)
            return sync_report_text(page)
        time.sleep(1)
    raise TimeoutError("sync report did not change")


def goto_chat(page: Page) -> None:
    page.goto("http://localhost:8501")
    page.wait_for_selector('[data-testid="stChatInput"] textarea', timeout=60_000)
    settle(page)


def nav(page: Page, target: str) -> None:
    # the default page (chat) is served at "/" in some Streamlit versions, so fall back to the link text
    link = page.locator(f'[data-testid="stSidebarNav"] a[href$="/{target}"]')
    (link if link.count() else page.locator('[data-testid="stSidebarNav"] a').filter(has_text=target.capitalize())).first.click()
    settle(page, 1.0)


def set_role(page: Page, role: str) -> None:
    label = {"user": "Mitarbeiter:in", "manager": "Manager:in"}[role]
    page.locator(".st-key-role label").filter(has_text=label).first.click()
    settle(page, 1.0)


def answers(page: Page):
    return page.locator(ANSWER)


def answer_id(loc) -> str:
    cls = loc.get_attribute("class") or ""
    return re.search(r"st-key-answer_(\w+)", cls).group(1)


def ask(page: Page, question: str, timeout_s: int = 180):
    """Send a question and return the new answer locator (or None if the app rendered an error)."""
    before = answers(page).count()
    err_sel = ('[data-testid="stChatMessage"]:not(:has([class*="st-key-answer_"])) [data-testid="stAlert"]')
    errors_before = page.locator(err_sel).count()
    box = page.locator('[data-testid="stChatInput"] textarea')
    box.fill(question)
    box.press("Enter")
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if answers(page).count() > before:
            settle(page)
            return answers(page).nth(answers(page).count() - 1)
        if page.locator(err_sel).count() > errors_before:  # st.error from friendly_error(): no answer container
            settle(page)
            return None
        time.sleep(1.0)
    return None


def is_refusal(loc) -> bool:
    if loc.locator('[data-testid="stAlert"]').count():  # gave-up warning
        return True
    text = loc.inner_text().lower()
    return any(m in text for m in REFUSAL_MARKERS)


def ask_until(page: Page, variants: list[str], ok, retries: int = 2):
    """Ask variants in turn (max retries+1 attempts) until ``ok(answer_locator)`` is truthy.
    Returns (locator|None, attempts, last_answer_text)."""
    last = ""
    for attempt, question in enumerate(variants[: retries + 1], start=1):
        loc = ask(page, question)
        if loc is None:
            last = "<no answer rendered / error>"
            continue
        last = loc.inner_text()[:300]
        if ok(loc):
            return loc, attempt, last
    return None, min(len(variants), retries + 1), last


def route_of(loc) -> str:
    m = re.search(r"Route:\s*([^·\n]+)", loc.inner_text())
    return m.group(1).strip() if m else ""


def expand_steps(page: Page, loc) -> str:
    aid = answer_id(loc)
    summ = page.locator(f".st-key-steps_{aid} details summary")
    if summ.count():
        details = page.locator(f".st-key-steps_{aid} details")
        if details.first.get_attribute("open") is None:
            summ.first.click()
            time.sleep(0.6)
    return page.locator(f".st-key-steps_{aid}").inner_text()


def sources_of(page: Page, loc):
    return page.locator(f".st-key-sources_{answer_id(loc)}")


def hrefs(page: Page, loc) -> list[str]:
    return [h for h in sources_of(page, loc).locator("a").evaluate_all("els => els.map(e => e.href)") if h]


def feedback_rows() -> list[dict]:
    if not FEEDBACK.exists():
        return []
    return [json.loads(line) for line in FEEDBACK.read_text().splitlines() if line.strip()]


def uploads_state() -> tuple[str, list[str]]:
    """(uploads.json content, data/uploads file names). The app container runs as root and writes
    var/uploads.json with mode 0600, so fall back to ``docker compose exec`` when the host cannot read it."""
    try:
        txt = UPLOADS_JSON.read_text() if UPLOADS_JSON.exists() else ""
    except PermissionError:
        txt = subprocess.run(["docker", "compose", "exec", "-T", "app", "cat", "/app/var/uploads.json"], cwd=ROOT,
                             capture_output=True, text=True, timeout=60).stdout
    return " ".join(txt.split()), sorted(p.name for p in UPLOADS_DIR.iterdir())


def phoenix_graphql(query: str) -> dict:
    req = urllib.request.Request("http://localhost:6006/graphql", data=json.dumps({"query": query}).encode(),
                                 headers={"content-type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=30))["data"]


def phoenix_trace_count() -> int:
    data = phoenix_graphql("{ projects { edges { node { name traceCount } } } }")
    return sum(e["node"]["traceCount"] for e in data["projects"]["edges"] if e["node"]["name"] == "kmu-rag")


# --------------------------------------------------------------------------- steps
SICK_Q = ["How many sick days do employees get per year?",
          "How many days of paid sick leave do employees receive per year?",
          "What is the sick leave policy at Electric Inc?"]


def step1(page: Page, ctx: dict) -> None:
    R.step = "1 chat as user"
    goto_chat(page)
    set_role(page, "user")
    loc, n, last = ask_until(page, SICK_Q, lambda a: not is_refusal(a) and sources_of(page, a).count() > 0)
    shot(page, "step1-sick-days")
    if not R.check("answer produced (non-refusal, sources shown)", loc is not None, f"attempts={n}; {last}"):
        return
    text = loc.inner_text()
    R.check("answer contains [n] citation", re.search(r"\[\d+\]", text) is not None, text[:160])
    src = sources_of(page, loc)
    R.check("Quellen card titled HRPolicies_ElectricInc (document title = file stem)",
            "HRPolicies_ElectricInc" in src.inner_text(), src.inner_text()[:200])
    btn = src.get_by_text("Datei herunterladen")
    R.check("'Datei herunterladen' button present", btn.count() > 0, f"download buttons={btn.count()}")
    if btn.count():
        with page.expect_download(timeout=30_000) as dl:
            btn.first.click()
        R.check("download delivers HRPolicies_ElectricInc.pdf", dl.value.suggested_filename == "HRPolicies_ElectricInc.pdf",
                f"filename={dl.value.suggested_filename}")
        settle(page)
    R.check("badge 'alle Rollen'", "alle Rollen" in src.inner_text(), "badge text in sources")
    steps = expand_steps(page, loc)
    shot(page, "step1-entscheidungsweg")
    for label in ("Manager-Agent", "Internal-Retrieval-Agent", "Relevanzprüfung", "Antwortgenerierung",
                  "Reflektor-Agent"):
        R.check(f"Entscheidungsweg step '{label}'", label in steps, "present" if label in steps else steps[:200])
    R.check("Entscheidungsweg has ms values and ✅/❌ criteria",
            re.search(r"\(\d+ ms\)", steps) is not None and ("✅" in steps or "❌" in steps), steps[:250])
    ctx["traces_expected"] += n


def step2(page: Page, ctx: dict) -> None:
    R.step = "2 RBAC"
    goto_chat(page)
    set_role(page, "user")
    page.locator(".st-key-clear_chat button").click()
    settle(page)
    # --- as user: manager-only report figure + #management chat topic
    leak_pat = re.compile(r"120\s*(million|mio)|€\s?120|42\s?%|250\.000", re.I)
    user_texts = []
    for q in ("Was steht in Report_25.pdf über die Bruttomarge?",
              "Wie hoch ist der Bonuspool 2026 laut Management-Chat?"):
        loc = ask(page, q)
        ctx["traces_expected"] += 1
        if loc is None:
            R.check(f"user asked: {q}", False, "no answer rendered")
            continue
        body = loc.inner_text()
        user_texts.append(body)
        cards = sources_of(page, loc)
        card_txt = cards.inner_text() if cards.count() else ""
        R.check(f"user: no 'nur Manager' source card [{q[:30]}]", "nur Manager" not in card_txt,
                f"sources={card_txt[:150]!r}")
        m = leak_pat.search(body)
        R.check(f"user: no manager-only text in answer [{q[:30]}]", m is None,
                f"leak={m.group(0) if m else None}; answer={body[:200]}")
    shot(page, "step2-user-denied")
    page_text = page.locator(".stMain, [data-testid='stMain']").first.inner_text()
    R.check("user page contains no manager-only strings (nur Manager / 250.000 / 120 Mio / 42 %)",
            not re.search(r"nur Manager|250\.000|€\s?120|42\s?%", page_text), "scanned whole chat page")
    # --- switch role: history must be cleared
    set_role(page, "manager")
    R.check("chat history cleared on role switch", answers(page).count() == 0 and
            page.locator('[data-testid="stChatMessage"]').count() == 0,
            f"answers={answers(page).count()} chat_messages={page.locator('[data-testid=stChatMessage]').count()}")
    # --- as manager
    loc, n, last = ask_until(
        page, ["Was steht in Report_25.pdf über die Bruttomarge?",
               "What does the Executive Summary of Report_25 say about revenue and the target?",
               "Welche Kennzahlen nennt der Annual Report 2025 zur Bruttomarge und zum EBITDA?"],
        lambda a: sources_of(page, a).count() > 0 and "nur Manager" in sources_of(page, a).inner_text())
    ctx["traces_expected"] += n
    shot(page, "step2-manager-report")
    R.check("manager: 'nur Manager' source card (Report 2025)", loc is not None,
            f"attempts={n}; {sources_of(page, loc).inner_text()[:160] if loc else last}")
    if loc is not None:
        R.check("manager answer states report figure (42 % gross margin / 120 Mio)", re.search(r"42\s?%|120", loc.inner_text()) is not None,
                loc.inner_text()[:200])
    loc, n, last = ask_until(
        page, ["Wie hoch ist der Bonuspool 2026 laut Management-Chat?", "Wie groß ist der Bonuspool 2026?",
               "Wie wird der Bonuspool 2026 verteilt?"],
        lambda a: sources_of(page, a).count() > 0 and "nur Manager" in sources_of(page, a).inner_text())
    ctx["traces_expected"] += n
    shot(page, "step2-manager-bonus")
    R.check("manager: 'nur Manager' source card (#management chat)", loc is not None,
            f"attempts={n}; {sources_of(page, loc).inner_text()[:160] if loc else last}")
    if loc is not None:
        R.check("manager answer states bonus pool (250.000)", "250.000" in loc.inner_text(), loc.inner_text()[:200])


def step3(page: Page, ctx: dict) -> None:
    R.step = "3 data + web routes"
    goto_chat(page)
    set_role(page, "user")
    page.locator(".st-key-clear_chat button").click()
    settle(page)
    loc, n, last = ask_until(
        page, ["Wie hoch ist der Gesamtumsatz pro Produktkategorie in den Verkaufsdaten?",
               "Berechne den Gesamtumsatz (Total Amount) je Product Category im Retail-Sales-Datensatz.",
               "Summiere den Total Amount nach Product Category in den Verkaufsdaten."],
        lambda a: route_of(a) == "Datenanalyse" and not is_refusal(a))
    ctx["traces_expected"] += n
    shot(page, "step3-data")
    if R.check("route 'Datenanalyse'", loc is not None, f"attempts={n}; route={route_of(loc) if loc else last}"):
        steps = expand_steps(page, loc)
        shot(page, "step3-data-entscheidungsweg")
        code = page.locator(f".st-key-steps_{answer_id(loc)} pre, .st-key-steps_{answer_id(loc)} code").all_inner_texts()
        joined = "\n".join(code)
        R.check("pandas code shown in Entscheidungsweg", re.search(r"groupby|df\b|pd\.|pandas", joined) is not None,
                joined[:200] or steps[:200])
        src = sources_of(page, loc)
        R.check("CSV source card (📊 CSV-Daten)", "CSV-Daten" in src.inner_text(), src.inner_text()[:150])
        body = loc.inner_text()
        R.check("answer lists category totals", all(c in body for c in ("Beauty", "Clothing", "Electronics")),
                body[:250])
    loc, n, last = ask_until(
        page, ["Wie ist das Wetter heute in Innsbruck?", "Wie wird das Wetter heute in Innsbruck?",
               "Aktuelles Wetter Innsbruck heute"],
        lambda a: route_of(a) == "Websuche" and sources_of(page, a).count() > 0)
    ctx["traces_expected"] += n
    shot(page, "step3-web")
    if R.check("route 'Websuche' with sources", loc is not None, f"attempts={n}; route={route_of(loc) if loc else last}"):
        links = [h for h in hrefs(page, loc) if h.startswith("http")]
        R.check("web sources link out (http links)", len(links) > 0 and all("localhost" not in h for h in links),
                f"{len(links)} links, e.g. {links[:2]}")
        R.check("🌐 icon on web source cards", "🌐" in sources_of(page, loc).inner_text(), "icon check")


def step4(page: Page, ctx: dict) -> None:
    R.step = "4 mail/chat links"
    goto_chat(page)
    set_role(page, "user")
    page.locator(".st-key-clear_chat button").click()
    settle(page)
    for name, variants, needle, svc in (
        ("mail", ["Was steht in der E-Mail zum Betriebsausflug 2026 über die Busabfahrt?",
                  "Wohin geht der Betriebsausflug 2026 laut E-Mail?",
                  "Was steht in der E-Mail zum Angebot für die Stadtwerke Innsbruck?",
                  "Was steht in der E-Mail zur VPN-Wartung am 21.03.2026?"], "localhost:8082", "Roundcube"),
        ("chat", ["Was wurde im Chat-Kanal #Allgemein zum Sommerfest geschrieben?",
                  "Was wurde im Chat-Kanal #Allgemein zum Gäste-WLAN geschrieben?",
                  "Was wurde im Chat-Kanal #Vertrieb zum Absatzziel für das 2. Quartal geschrieben?",
                  "Was wurde im Chat-Kanal #Support zum Reset des EcoCharge Pro geschrieben?"], "localhost:8065", "Mattermost"),
    ):
        loc, n, last = ask_until(page, variants,
                                 lambda a, nd=needle: any(nd in h for h in hrefs(page, a)) and not is_refusal(a), retries=3)
        ctx["traces_expected"] += n
        shot(page, f"step4-{name}")
        ctx[f"q_{name}"] = loc
        links = hrefs(page, loc) if loc else []
        R.check(f"{name}: source card link points at {svc} ({needle})", loc is not None,
                f"attempts={n}; hrefs={links[:3]}" if loc else last)
        if loc is not None:
            txt = sources_of(page, loc).inner_text()
            R.check(f"{name}: source card labelled 'Original öffnen'", "Original öffnen" in txt,
                    f"card text: {txt[:200]}")
            R.check(f"{name}: source card shows {'✉️' if name == 'mail' else '💬'} icon",
                    ("✉️" if name == "mail" else "💬") in txt, txt[:120])


def step5(page: Page, ctx: dict) -> None:
    R.step = "5 feedback"
    goto_chat(page)
    set_role(page, "user")
    page.locator(".st-key-clear_chat button").click()
    settle(page)
    before = len(feedback_rows())
    a1, n1, _ = ask_until(page, ["Was wurde im Chat-Kanal #Allgemein zum Sommerfest geschrieben?", "Was wurde im Chat-Kanal #Allgemein zum Gäste-WLAN geschrieben?"],
                          lambda a: not is_refusal(a))
    a2, n2, _ = ask_until(page, ["Was wurde im Chat-Kanal #Vertrieb zum Absatzziel für das 2. Quartal geschrieben?", "Was wurde im Chat-Kanal #Support zum Reset des EcoCharge Pro geschrieben?"],
                          lambda a: not is_refusal(a))
    ctx["traces_expected"] += n1 + n2
    if not R.check("two answers available for rating", a1 is not None and a2 is not None, f"{n1=} {n2=}"):
        return
    id1, id2 = answer_id(a1), answer_id(a2)
    comment = "Sehr hilfreich - e2e-Test"
    page.locator(f".st-key-fb_comment_{id1} input").fill(comment)
    page.locator(f".st-key-fb_comment_{id1} input").press("Enter")
    settle(page, 0.5)
    page.locator(f".st-key-fb_up_{id1} button").click()
    settle(page, 1.0)
    thanks1 = page.locator(f".st-key-feedback_{id1} [data-testid='stAlert']")
    R.check("👍: thanks message replaces buttons", thanks1.count() > 0 and "Danke" in thanks1.inner_text()
            and page.locator(f".st-key-fb_up_{id1} button").count() == 0, thanks1.inner_text() if thanks1.count() else "none")
    page.locator(f".st-key-fb_down_{id2} button").click()
    settle(page, 1.0)
    thanks2 = page.locator(f".st-key-feedback_{id2} [data-testid='stAlert']")
    R.check("👎: thanks message", thanks2.count() > 0 and "Danke" in thanks2.inner_text(),
            thanks2.inner_text() if thanks2.count() else "none")
    shot(page, "step5-feedback-given")
    rows = feedback_rows()
    new = rows[before:]
    R.check("2 new rows in var/feedback.jsonl (up with comment, down)",
            [r["rating"] for r in new] == ["up", "down"] and new[0]["comment"] == comment,
            json.dumps([{k: r[k] for k in ("rating", "comment", "role", "route", "preset", "answer_id")} for r in new],
                       ensure_ascii=False))
    required = {"ts", "answer_id", "question", "role", "preset", "route", "runs", "gave_up", "latency_ms", "rating",
                "comment", "answer", "sources"}
    R.check("feedback row has the contract keys", all(required <= set(r) for r in new), f"keys={sorted(new[0]) if new else None}")
    # Feedback page as user: aggregates only
    nav(page, "feedback")
    stats = page.locator(".st-key-feedback_stats").inner_text()
    user_rows = [r for r in rows if r["role"] == "user"]
    ups = sum(r["rating"] == "up" for r in user_rows)
    shot(page, "step5-feedback-page-user")
    R.check("Feedback page (user): stats match file", str(len(user_rows)) in stats and f"{ups / len(user_rows):.0%}" in stats,
            f"file: {len(user_rows)} user rows, {ups} up; page: {stats[:160]}")
    R.check("Feedback page (user): bar chart rendered", page.locator(".st-key-feedback_stats canvas, "
            ".st-key-feedback_stats [data-testid='stVegaLiteChart']").count() > 0, "chart element present")
    R.check("Feedback page (user): NO row table", page.locator(".st-key-feedback_table").count() == 0, "table absent")
    set_role(page, "manager")
    shot(page, "step5-feedback-page-manager")
    R.check("Feedback page (manager): row table visible", page.locator(".st-key-feedback_table").count() == 1,
            "table present")


def _table_caption(page: Page) -> str:
    return page.locator(".st-key-sources_table [data-testid='stCaptionContainer']").first.inner_text()


def _find_row(page: Page, title_part: str) -> list[str] | None:
    """Scroll the (virtualised glide-data-grid) sources table and return the 5 cells of the first row whose
    title contains ``title_part`` (Typ, Titel, Zugriff, Abschnitte, Quelle), or None."""
    grid = page.locator(".st-key-sources_table [data-testid='stDataFrame']").first
    grid.scroll_into_view_if_needed()
    box = grid.bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.wheel(0, -100000)  # to the top
    time.sleep(0.5)
    for _ in range(40):
        cells = page.locator(".st-key-sources_table [role=gridcell]").all_inner_texts()
        for i, c in enumerate(cells):
            if title_part in c and i % 5 == 1 and i + 3 < len(cells):
                return cells[i - 1: i + 4]
        page.mouse.wheel(0, 250)
        time.sleep(0.25)
    return None


def step6(page: Page, ctx: dict) -> None:
    R.step = "6 upload + sync"
    token = f"{int(time.time()) % 100000}"
    fname = f"e2e_test_{token}.txt"
    fact = (f"Das interne Projekt Zebra-Nordlicht-{token} wird von Frau Quasimodo Wellensittich geleitet. "
            f"Der Projekt-Zebra-Code lautet ZNL-{token}-ALPHA.")
    tmp = Path(tempfile.mkdtemp()) / fname
    tmp.write_text(fact, encoding="utf-8")
    snapshot = uploads_state()
    goto_chat(page)
    set_role(page, "manager")
    nav(page, "wissensbasis")
    try:
        page.locator('.st-key-upload input[type="file"]').set_input_files(str(tmp))
        time.sleep(1.5)
        # restrict to manager only: remove the "User" tag from the multiselect
        page.locator(".st-key-upload_roles button[aria-label^='Remove Mitarbeiter']").first.click()
        settle(page)
        remaining = page.locator(".st-key-upload_roles [data-testid='stMultiSelectTagsContainer'] [data-tag]").all_inner_texts()
        R.check("upload roles restricted to Manager only", len(remaining) == 1 and "User" not in remaining[0],
                f"selected={remaining}")
        prev = sync_report_text(page)
        page.locator(".st-key-upload_submit button").click()
        report = wait_new_sync(page, prev)
        shot(page, "step6-upload-synced")
        success = page.locator('[data-testid="stAlert"]').all_inner_texts()
        R.check("success message after upload", any("indexiert" in s for s in success), str(success)[:200])
        R.check("sync report shows '1 neu'", re.search(r"\b1\s+neu", report) is not None, report[:300])
        row = _find_row(page, fname.removesuffix(".txt"))
        R.check("sources table lists the upload with 'nur Manager'", row is not None and "nur Manager" in row[2],
                f"row={row}; {_table_caption(page)}")
        # manager asks
        nav(page, "chat")
        mq = [f"Wer leitet das Projekt Zebra-Nordlicht-{token}?", f"Wie lautet der Projekt-Zebra-Code ZNL-{token}?",
              f"Was ist das Projekt Zebra-Nordlicht-{token}?"]
        loc, n, last = ask_until(page, mq, lambda a: "Wellensittich" in a.inner_text() or f"ZNL-{token}" in a.inner_text())
        ctx["traces_expected"] += n
        shot(page, "step6-manager-answer")
        stem = fname.removesuffix(".txt")
        ok = loc is not None and stem in sources_of(page, loc).inner_text() and "nur Manager" in sources_of(page, loc).inner_text()
        R.check("manager: answer cites the upload", ok,
                f"attempts={n}; sources={sources_of(page, loc).inner_text()[:150] if loc else last}")
        # user must not get it
        set_role(page, "user")
        loc, n, last = ask_until(page, mq[:2], lambda a: True, retries=1)
        ctx["traces_expected"] += 1
        shot(page, "step6-user-answer")
        leaked = False
        if loc is not None:
            body = loc.inner_text()
            src = sources_of(page, loc).inner_text() if sources_of(page, loc).count() else ""
            leaked = "Wellensittich" in body or f"ZNL-{token}" in body or stem in src or stem in body
        R.check("user: upload not cited / content not leaked", not leaked, f"user answer: {last[:200]}")
        nav(page, "wissensbasis")
        R.check("user: upload not in sources table", _find_row(page, fname.removesuffix(".txt")) is None,
                f"table scrolled to the end; {_table_caption(page)}")
        shot(page, "step6-user-table")
        # re-sync: no changes (managers see the counts; users only get a generic line since the M6 review fix)
        set_role(page, "manager")
        prev = sync_report_text(page)
        page.locator(".st-key-sync_now button").click()
        rep = wait_new_sync(page, prev)
        R.check("second sync: 0 neu / 0 geändert / 0 entfernt",
                re.search(r"\*?\b0\s+neu\s*·\s*0\s+geändert\s*·\s*0\s+entfernt", rep) is not None, rep[:300])
    finally:
        _cleanup_upload(page, fname, snapshot)


def _cleanup_upload(page: Page, fname: str, snapshot) -> None:
    try:
        set_role(page, "manager")
        nav(page, "wissensbasis")
        exp = page.get_by_text("Hochgeladene Dokumente löschen")
        if exp.count():
            exp.first.click()
            time.sleep(0.8)
            sel = page.locator(".st-key-delete_upload input").first
            if sel.input_value() != fname:
                sel.click()
                page.get_by_role("option", name=fname).click()
                time.sleep(0.5)
            R.check("delete selectbox points at the test upload", sel.input_value() == fname, sel.input_value())
            prev = sync_report_text(page)
            page.locator(".st-key-delete_submit button").click()
            rep = wait_new_sync(page, prev)
            shot(page, "step6-deleted")
            R.check("delete via UI: sync report shows '1 entfernt' (-1)", re.search(r"\b1\s+entfernt", rep) is not None,
                    rep[:300])
            R.check("deleted upload no longer in sources table", _find_row(page, fname.removesuffix(".txt")) is None,
                    _table_caption(page))
    except Exception as exc:  # pragma: no cover - reported, not hidden
        R.check("cleanup via UI", False, f"{type(exc).__name__}: {exc}")
    after = uploads_state()
    R.check("var/uploads.json and data/uploads restored to previous state", after == snapshot,
            f"before={snapshot[1]} json={snapshot[0]!r}; after={after[1]} json={after[0][:80]!r}")


def step7(page: Page, ctx: dict) -> None:
    R.step = "7 Phoenix"
    after = phoenix_trace_count()
    gained = after - ctx["phoenix_before"]
    R.check("project kmu-rag has traces", after > 0, f"kmu-rag traceCount={after}")
    if ctx["traces_expected"]:
        R.check("one trace per answer() call (delta >= calls made this run)", gained >= ctx["traces_expected"],
                f"traces gained this run={gained}; answer() calls this run={ctx['traces_expected']} "
                f"(before={ctx['phoenix_before']}, after={after})")
    else:
        print("[INFO] 7 Phoenix | trace delta not checked (no questions asked in this invocation)")
    data = phoenix_graphql('{ projects { edges { node { name spans(first:500, rootSpansOnly:false) '
                           '{ edges { node { name spanKind } } } } } } }')
    names = {e["node"]["name"] for p in data["projects"]["edges"] if p["node"]["name"] == "kmu-rag"
             for e in p["node"]["spans"]["edges"]}
    wanted = {"route", "retrieve", "grade", "generate", "reflect"}
    R.check("span names include LangGraph nodes", len(names & wanted) >= 3,
            f"graph nodes found={sorted(names & wanted)}; all={sorted(names)[:25]}")
    R.check("LLM spans (ChatOllama) present", any("Chat" in n or "LLM" in n for n in names),
            f"{[n for n in names if 'Chat' in n or 'LLM' in n][:5]}")
    page.goto("http://localhost:6006")
    time.sleep(3)
    page.goto("http://localhost:6006/projects")
    time.sleep(4)
    R.check("Phoenix UI lists project kmu-rag", page.get_by_text("kmu-rag").count() > 0, "projects page text")
    shot(page, "step7-phoenix-projects")
    link = page.get_by_text("kmu-rag").first
    if link.count():
        link.click()
        time.sleep(5)
        shot(page, "step7-phoenix-traces")


def step8(page: Page, ctx: dict) -> None:
    R.step = "8 expert mode"
    goto_chat(page)
    set_role(page, "user")
    page.locator(".st-key-clear_chat button").click()
    settle(page)
    R.check("preset select hidden before toggle", page.locator(".st-key-preset").count() == 0, "absent")
    page.locator(".st-key-expert_mode label").first.click()
    settle(page)
    R.check("preset select visible in expert mode", page.locator(".st-key-preset").count() == 1, "present")
    page.locator(".st-key-preset input").first.click()
    page.get_by_role("option", name="S0", exact=True).click()
    settle(page)
    cap = page.get_by_text("Angemeldet als").first.inner_text()
    R.check("page caption shows Preset S0", "S0" in cap, cap)
    loc, n, last = ask_until(page, SICK_Q, lambda a: not is_refusal(a), retries=2)
    ctx["traces_expected"] += n
    shot(page, "step8-s0-answer")
    if not R.check("S0 answer rendered", loc is not None, f"attempts={n}; {last}"):
        return
    R.check("answer caption 'Preset: S0'", "Preset: S0" in loc.inner_text(), loc.inner_text()[-200:])
    steps = expand_steps(page, loc)
    shot(page, "step8-s0-entscheidungsweg")
    R.check("no Manager-Agent step", "Manager-Agent" not in steps, steps[:300])
    R.check("legacy check step 'Prüfung (Prototyp)' instead of Reflektor",
            "Prüfung (Prototyp)" in steps and "Reflektor-Agent" not in steps, steps[:400])


STEPS = {1: step1, 2: step2, 3: step3, 4: step4, 5: step5, 6: step6, 7: step7, 8: step8}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--steps", default="1,2,3,4,5,6,7,8")
    ap.add_argument("--headed", action="store_true")
    args = ap.parse_args()
    wanted = [int(s) for s in args.steps.split(",")]
    OUT.mkdir(parents=True, exist_ok=True)
    ctx = {"traces_expected": 0, "phoenix_before": 0}
    try:
        ctx["phoenix_before"] = phoenix_trace_count()
    except Exception:
        pass
    with sync_playwright() as p:
        browser = launch(p, args.headed)
        page = browser.new_page(viewport={"width": 1400, "height": 2400})
        page.set_default_timeout(30_000)
        for n in wanted:
            R.step = str(n)
            try:
                STEPS[n](page, ctx)
            except Exception as exc:
                R.check("step ran without exception", False, f"{type(exc).__name__}: {exc}")
                try:
                    shot(page, f"step{n}-exception")
                except Exception:
                    pass
        browser.close()
    print("\n=== SUMMARY ===")
    fails = [r for r in R.rows if not r[2]]
    for step, name, ok, ev in R.rows:
        print(f"{'PASS' if ok else 'FAIL'} | {step} | {name}")
    print(f"\n{len(R.rows) - len(fails)} passed, {len(fails)} failed; screenshots in {OUT}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
