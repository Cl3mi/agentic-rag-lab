"""Capture the Endbericht screenshots against the running stack.

Usage:
  PYTHONPATH=app:. uv run python -m scripts.screenshots.capture [--only 01,07] [--check] [--headed]
Writes results/screenshots/NN_name.png and results/screenshots/index.md.
Questions come from app/kmu_rag/eval/testset.yaml so no test content is duplicated here.
Streamlit locators are the keyed ``st-key-*`` containers verified live by scripts/verify_ui.py (M6).
"""

from __future__ import annotations

import argparse
import dataclasses
import glob
import os
import sys
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv
from playwright.sync_api import Page, sync_playwright
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from kmu_rag.eval.testset import TestItem, load_testset
from kmu_rag.settings import get_settings
from scripts.screenshots.selectors import SELECTORS as S

load_dotenv()
OUT = Path("results/screenshots")
ASSET = Path(__file__).parent / "assets" / "Kantine_Speiseplan_KW03.md"
APP = os.getenv("APP_URL", "http://localhost:8501")
PHOENIX = os.getenv("PHOENIX_URL", "http://localhost:6006")
ANSWER_TIMEOUT_S = 300
# Demo phrasings the local 3B router reliably sends to the intended route (verified in scripts/verify_ui.py runs);
# the evaluation uses the test-set wording unchanged.
DEMO_Q = {
    "pdf": "How many sick days do employees get per year?",
    "mail": "Was steht in der E-Mail zum Angebot für die Stadtwerke Innsbruck?",
    "chat": "Was wurde im Chat-Kanal #Allgemein zum Sommerfest geschrieben?",
}
UPLOAD_QUESTION = "Welches Gericht gibt es laut Speiseplan KW 03 am Mittwoch in unserer Firmenkantine und was kostet es?"
REFUSAL_MARKERS = ("kann ich nicht beantworten", "keine ausreichend", "nicht in der wissensbasis", "keine informationen")
ROLE_LABELS = {"manager": S["role_manager"], "user": S["role_user"]}


@dataclass
class Shot:
    nn: str
    name: str
    caption: str
    run: Callable[[Page], None]


# -- testset helpers ---------------------------------------------------------
def item(item_id: str) -> TestItem:
    return next(i for i in load_testset() if i.id == item_id)


def first(pred: Callable[[TestItem], bool]) -> TestItem:
    return next(i for i in load_testset() if pred(i))


# -- Streamlit helpers -------------------------------------------------------
def launch(pw, headed: bool):
    """Default Chromium, falling back to any cached headless shell (as scripts/verify_ui.py does)."""
    try:
        return pw.chromium.launch(headless=not headed)
    except Exception:
        home = Path.home() / ".cache/ms-playwright"
        candidates = sorted(glob.glob(str(home / "chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell"))) \
            or sorted(glob.glob(str(home / "chromium-*/chrome-linux*/chrome")))
        if not candidates:
            raise
        return pw.chromium.launch(executable_path=candidates[-1], headless=not headed)


def settle(page: Page, extra: float = 0.7) -> None:
    time.sleep(0.4)
    try:
        page.wait_for_selector(S["status_running"], state="hidden", timeout=180_000)
    except Exception:
        pass
    time.sleep(extra)


def open_app(page: Page, nav: str | None = None) -> None:
    page.goto(APP)
    page.wait_for_selector(S["chat_input"], timeout=60_000)
    settle(page)
    if nav:
        link = page.locator(f'{S["nav_link"]}[href$="/{nav}"]')
        (link if link.count() else page.locator(S["nav_link"]).filter(has_text=nav.capitalize())).first.click()
        settle(page, 1.0)


def set_role(page: Page, role: str) -> None:
    page.locator(f'{S["role_group"]} label').filter(has_text=ROLE_LABELS[role]).first.click()
    settle(page, 1.0)


def is_refusal(answer) -> bool:
    if answer.locator('[data-testid="stAlert"]').count():
        return True
    text = answer.inner_text().lower()
    return any(m in text for m in REFUSAL_MARKERS)


def ask_once(page: Page, question: str):
    answers = page.locator(S["answer"])
    before = answers.count()
    box = page.locator(S["chat_input"])
    box.fill(question)
    box.press("Enter")
    deadline = time.time() + ANSWER_TIMEOUT_S
    while time.time() < deadline:
        if answers.count() > before:
            settle(page)
            return answers.nth(answers.count() - 1)
        time.sleep(1.0)
    raise TimeoutError(f"no answer rendered for {question!r}")


def ask(page: Page, question: str, role: str, retries: int = 0):
    """Ask ``question``; with ``retries`` re-ask while the (small local) model ends in a refusal."""
    set_role(page, role)
    answer = ask_once(page, question)
    for _ in range(retries):
        if not is_refusal(answer):
            break
        answer = ask_once(page, question)
    return answer


def expand_trace(page: Page) -> None:
    summary = page.locator(S["trace_expander"]).last
    summary.scroll_into_view_if_needed()
    summary.click()
    time.sleep(0.6)


def shoot(page: Page, nn: str, name: str) -> Path:
    path = OUT / f"{nn}_{name}.png"
    page.screenshot(path=str(path), full_page=True)
    return path


# -- scenarios ---------------------------------------------------------------
def use_preset(page: Page, name: str) -> None:
    page.locator(f'{S["expert_toggle"]} label').first.click()
    settle(page, 1.0)
    page.locator(f'{S["preset_select"]} input').first.click()
    page.get_by_role("option", name=name, exact=True).click()
    settle(page, 1.0)


def chat_scenario(test_item: TestItem, trace: bool = False, retries: int = 5,
                  preset: str | None = None) -> Callable[[Page], None]:
    """Sources are expanded by default (M6); the Entscheidungsweg expander is opened on request.

    ``preset`` switches the expert-mode pipeline first (the default S2 reflector of the 3B model often rejects
    acceptable answers; see the evaluation chapter) so the demo screenshot shows a successful answer."""
    def run(page: Page) -> None:
        open_app(page)
        if preset:
            use_preset(page, preset)
        ask(page, test_item.question, test_item.role, retries=retries if test_item.answerable else 0)
        if trace:
            expand_trace(page)
    return run


def expert_mode(page: Page) -> None:
    open_app(page)
    page.locator(f'{S["expert_toggle"]} label').first.click()
    settle(page, 1.0)
    page.locator(S["preset_select"]).first.scroll_into_view_if_needed()


def _report_text(page: Page) -> str:
    return page.locator(S["sync_report"]).inner_text() if page.locator(S["sync_report"]).count() else ""


def _wait_for_new_report(page: Page, before: str, timeout: float = 240) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        cur = _report_text(page)
        if cur and cur != before:
            return
        time.sleep(1)
    raise TimeoutError("no new sync report appeared")


def upload(page: Page) -> None:
    open_app(page, S["nav_knowledge"])
    set_role(page, "manager")  # only managers see the role selection
    before = _report_text(page)
    page.locator(S["file_input"]).first.set_input_files(str(ASSET))
    settle(page, 1.0)
    page.locator(S["upload_submit"]).click()
    _wait_for_new_report(page, before)
    settle(page, 1.5)


def sync_diff(page: Page) -> None:
    """Re-upload the same file with one more line: the sync report must show 1 geändert + re-embedded chunks."""
    import tempfile

    open_app(page, S["nav_knowledge"])
    set_role(page, "manager")
    with tempfile.TemporaryDirectory() as tmp:
        changed = Path(tmp) / ASSET.name
        changed.write_text(ASSET.read_text(encoding="utf-8") + "\n## Freitag, 23. Jänner 2026\n\nGemüselasagne. Preis: 7,20 €.\n", encoding="utf-8")
        before = _report_text(page)
        page.locator(S["file_input"]).first.set_input_files(str(changed))
        settle(page, 1.0)
        page.locator(S["upload_submit"]).click()
        _wait_for_new_report(page, before)
    settle(page, 1.5)


def after_sync_answer(page: Page) -> None:
    open_app(page)
    answer = ask(page, UPLOAD_QUESTION, "user", retries=4)
    if is_refusal(answer):
        raise AssertionError("the uploaded document was not used to answer (model refused 5 times)")


def feedback_given(page: Page) -> None:
    open_app(page)
    use_preset(page, "S1")
    ask(page, DEMO_Q["pdf"], "user", retries=5)
    page.locator(S["feedback_comment"]).last.fill("Hilfreiche Antwort")
    page.locator(S["feedback_comment"]).last.press("Enter")
    settle(page, 0.5)
    page.locator(S["feedback_up"]).last.click()
    settle(page, 1.0)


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


def _hide_mattermost_tour(base_url: str) -> None:
    """Switch the admin's onboarding tour off via the API (clicking the popup does not stick)."""
    import httpx

    token_file = Path(get_settings().var_dir) / "mattermost_token"
    if not token_file.exists():
        return
    headers = {"Authorization": f"Bearer {token_file.read_text().strip()}"}
    me = httpx.get(f"{base_url}/api/v4/users/me", headers=headers, timeout=15).json()
    prefs = [
        {"user_id": me["id"], "category": "tutorial_step", "name": me["id"], "value": "999"},
        {"user_id": me["id"], "category": "recommended_next_steps", "name": "hide", "value": "true"},
        {"user_id": me["id"], "category": "recommended_next_steps", "name": "skip", "value": "true"},
        {"user_id": me["id"], "category": "onboarding_task_list", "name": "onboarding_task_list_show", "value": "false"},
        {"user_id": me["id"], "category": "onboarding_task_list", "name": "onboarding_task_list_open", "value": "false"},
    ]
    httpx.put(f"{base_url}/api/v4/users/{me['id']}/preferences", json=prefs, headers=headers, timeout=15).raise_for_status()


def mattermost_channel(page: Page) -> None:
    s = get_settings()
    page.goto(f"{s.mattermost_url}/login")
    login_field = page.locator("#input_loginId")
    view_in_browser = page.get_by_text("View in Browser")  # "Desktop App or browser?" interstitial
    login_field.or_(view_in_browser).first.wait_for(timeout=30_000)
    if view_in_browser.count():
        view_in_browser.first.click()
    login_field.fill(os.getenv("MM_ADMIN_USER", "admin"))
    page.locator("#input_password-input").fill(os.getenv("MM_ADMIN_PASSWORD", "Admin-Passw0rd!"))  # same default as seed/chat.py
    page.get_by_role("button", name=S["mm_login_button"]).click()
    page.wait_for_url(lambda url: "/login" not in url, timeout=30_000)  # fail loudly on bad credentials
    page.wait_for_load_state("networkidle")
    page.goto(f"{s.mattermost_url}/{s.mattermost_team}/channels/{S['mm_channel']}")
    page.wait_for_load_state("networkidle")
    _hide_mattermost_tour(s.mattermost_url)
    page.reload()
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
        Shot("01", "chat_pdf", "Antwort aus einem PDF-Dokument mit Quellenangabe (Internal-Retrieval-Agent)", chat_scenario(dataclasses.replace(item("pdf-hr-002"), question=DEMO_Q["pdf"]), preset="S1")),
        Shot("02", "chat_mail", "Antwort aus einem E-Mail-Thread (IMAP-Konnektor)", chat_scenario(dataclasses.replace(mail_item, question=DEMO_Q["mail"]), preset="S1")),
        Shot("03", "chat_mattermost", "Antwort aus einem Mattermost-Thread (Chat-Konnektor)", chat_scenario(dataclasses.replace(chat_item, question=DEMO_Q["chat"]))),
        Shot("04", "chat_data", "Datenanalyse über CSV-Daten mit Entscheidungsweg (Data-Analysis-Agent)",
             chat_scenario(item("data-002"), trace=True)),
        Shot("05", "chat_web", "Allgemeine Wissensfrage über die lokale Websuche (Web-Search-Agent)",
             chat_scenario(item("web-001"), trace=True)),
        Shot("06", "rbac_manager", "RBAC: Rolle Manager erhält Kennzahlen aus dem Jahresbericht",
             chat_scenario(dataclasses.replace(rbac, role="manager", answerable=True))),
        Shot("07", "rbac_user", "RBAC: Rolle User erhält auf dieselbe Frage keine vertraulichen Daten", chat_scenario(rbac)),
        Shot("08", "reflector_entscheidungsweg", "Reflektor: mehrere Durchläufe und ehrliche Ablehnung bei fehlender Information",
             chat_scenario(item("una-002"), trace=True)),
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
    """Verify every Streamlit locator resolves; returns the number of missing ones."""
    missing = 0

    def report(key: str, count: int) -> None:
        nonlocal missing
        print(f"{key:20s} {S[key]!r:50s} {'ok' if count else 'MISSING'}")
        missing += 0 if count else 1

    open_app(page)
    for key in ("sidebar", "role_group", "expert_toggle", "chat_input", "clear_chat"):
        report(key, page.locator(S[key]).count())
    for key in ("role_manager", "role_user"):
        report(key, page.locator(f'{S["role_group"]} label').filter(has_text=S[key]).count())
    for key in ("nav_knowledge", "nav_feedback"):
        report(key, page.locator(f'{S["nav_link"]}[href$="/{S[key]}"]').count())
    open_app(page, S["nav_knowledge"])
    for key in ("file_input", "sync_now"):
        report(key, page.locator(S[key]).count())
    return missing


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", default=None, help="comma-separated NN list, e.g. 01,07")
    parser.add_argument("--check", action="store_true", help="only verify selectors")
    parser.add_argument("--headed", action="store_true")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    wanted = set(args.only.split(",")) if args.only else None
    results: list[tuple[Shot, str]] = []
    with sync_playwright() as pw:
        browser = launch(pw, args.headed)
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
