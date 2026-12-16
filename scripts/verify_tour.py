"""Playwright run of the guided screenshot tour (one full-page screenshot per halt point).

Runs against a live stack (default http://localhost:18501): clicks "Screenshot-Tour starten", then for every
step waits until the status pill inside ``.st-key-tour_status`` says "Bereit für Screenshot" (or the timeout),
asserts the banner counter (and for ask steps route/answer like verify_demo.py), saves ``NN_<slug>.png`` with
Fokus-Modus off, and clicks "Weiter".

    uv run python scripts/verify_tour.py --base-url http://localhost:18501 --out results/tour-screenshots \
        [--timeout 300] [--retries 2] [--only pdf,web] [--headed]

Writes ``<out>/report.json``; exit code 1 if any step fails. Pure helpers are unit-tested in
tests/scripts/test_verify_tour.py. Banner contract (see ui/tour_view.py): ``.st-key-tour_banner``,
``.st-key-tour_status`` (text), ``.st-key-tour_next``/``tour_prev``/``tour_rerun``/``tour_stop`` buttons,
``.st-key-tour_start`` (sidebar), counter text "HALTEPUNKT n / 14".
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from kmu_rag.ui import tour  # noqa: E402
from scripts.verify_demo import (ANSWER, expected_route_label, looks_like_refusal, parse_route,  # noqa: E402
                                 selected_role_label, role_matches, line)

BANNER = ".st-key-tour_banner"
STATUS = ".st-key-tour_status"
READY, BUSY, ERROR = "Bereit für Screenshot", "Antwort wird erzeugt", "Fehler bei der Antwort"
COUNTER = re.compile(r"HALTEPUNKT\s+(\d+)\s*/\s*(\d+)")


# --------------------------------------------------------------------------- pure helpers
def parse_counter(text: str) -> tuple[int, int] | None:
    m = COUNTER.search(text or "")
    return (int(m.group(1)), int(m.group(2))) if m else None


def counter_ok(text: str, index: int, total: int = tour.TOTAL) -> bool:
    return parse_counter(text) == (index + 1, total)


def status_kind(text: str) -> str:
    """'ready' | 'busy' | 'error' | 'unknown' from the status pill text."""
    t = text or ""
    if READY in t:
        return "ready"
    if BUSY in t:
        return "busy"
    if ERROR in t:
        return "error"
    return "unknown"


def screenshot_name(index: int) -> str:
    return tour.file_name(index)


def steps_to_run(only: str = "") -> list[int]:
    wanted = {k.strip() for k in only.split(",") if k.strip()}
    unknown = wanted - {s.key for s in tour.STEPS}
    if unknown:
        raise ValueError(f"unknown step keys: {sorted(unknown)}")
    return [i for i, s in enumerate(tour.STEPS) if not wanted or s.key in wanted]


def ask_checks(step: tour.TourStep, *, route: str, refusal: bool, role_label: str, source_text: str) -> dict[str, bool]:
    """Per-step verdicts for ask steps (same non-relaxed rules as verify_demo; rbac: no manager-only leak)."""
    checks = {"role": role_matches(role_label, step.role or "user")}
    if step.key == "rbac":
        checks["no_manager_source"] = "nur Manager" not in source_text
        return checks
    exp = expected_route_label(step.expected_route or "none")
    checks["refusal"] = refusal == (step.expected_route == "none")
    if exp is not None:
        checks["route"] = route == exp
    if step.role == "user":
        checks["no_manager_source"] = "nur Manager" not in source_text
    return checks


def verdict_of(checks: dict[str, bool]) -> str:
    return "PASS" if checks and all(checks.values()) else "FAIL"


@dataclass
class StepResult:
    key: str
    index: int
    attempts: int = 0
    verdict: str = "FAIL"
    status: str = "unknown"
    screenshot: str = ""
    checks: dict[str, bool] = field(default_factory=dict)
    evidence: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"key": self.key, "index": self.index + 1, "attempts": self.attempts, "verdict": self.verdict,
                "status": self.status, "screenshot": self.screenshot, "checks": self.checks,
                "evidence": self.evidence}


def summarize(results: list[StepResult], base_url: str = "") -> dict:
    failed = [r.key for r in results if r.verdict != "PASS"]
    return {"base_url": base_url, "steps": [r.to_dict() for r in results], "total": len(results),
            "passed": len(results) - len(failed), "failed": failed, "ok": not failed and bool(results)}


# --------------------------------------------------------------------------- browser
def _pw():
    from playwright.sync_api import sync_playwright  # noqa: F401
    from scripts.verify_ui import launch, settle
    return sync_playwright, launch, settle


def wait_status(page, timeout_s: int, want: tuple[str, ...] = ("ready", "error")) -> str:
    deadline = time.time() + timeout_s
    kind = "unknown"
    while time.time() < deadline:
        loc = page.locator(STATUS)
        kind = status_kind(loc.first.text_content() or "") if loc.count() else "unknown"
        if kind in want:
            return kind
        time.sleep(1.0)
    return kind


def banner_text(page) -> str:
    loc = page.locator(BANNER)
    return (loc.first.text_content() or "") if loc.count() else ""


def focus_off(page) -> None:
    """The screenshots are taken with the sidebar visible; make sure Fokus-Modus is off."""
    if page.locator('[data-testid="stSidebar"]').count() == 0:
        page.locator(".st-key-tour_focus label").first.click()
        time.sleep(1.0)


def check_step(page, step: tour.TourStep, index: int) -> tuple[dict[str, bool], dict[str, str]]:
    text = banner_text(page)
    checks = {"counter": counter_ok(text, index), "title": step.title in text,
              "no_exception": page.locator('[data-testid="stException"]').count() == 0}
    evidence = {"banner": " ".join(text.split())[:160]}
    if step.kind == "ask":
        ans = page.locator(ANSWER)
        if ans.count() == 0:
            checks["answer_rendered"] = False
            return checks, evidence
        loc = ans.nth(ans.count() - 1)
        atext = loc.text_content() or ""
        src = page.locator('[class*="st-key-sources_"]')
        source_text = (src.last.text_content() or "") if src.count() else ""
        refusal = looks_like_refusal(atext, loc.locator('[data-testid="stAlert"]').count() > 0)
        checks.update(ask_checks(step, route=parse_route(atext), refusal=refusal, role_label=selected_role_label(page),
                                 source_text=source_text))
        evidence.update(route=parse_route(atext), answer=atext[:160])
    elif step.auto_live_eval:
        checks["live_table"] = page.locator('[data-testid="stDataFrame"], [data-testid="stTable"]').count() > 0
    return checks, evidence


MAX_SHOT_HEIGHT = 5200
BASE_VIEWPORT = {"width": 1500, "height": 1000}


def shot_height(content_height: int, minimum: int = 1000, maximum: int = MAX_SHOT_HEIGHT) -> int:
    """Viewport height that shows the whole scrollable main area (Streamlit scrolls inside a container, so
    Playwright's full_page only captures the viewport)."""
    return max(minimum, min(int(content_height) + 48, maximum))


_SCROLL_PROBE = """() => {
  // Streamlit scrolls inside one of its containers, which differs per page (chat vs. static pages): take the
  // tallest element that scrolls vertically, reset every scroller to the top and report that height.
  let best = document.documentElement.scrollHeight;
  for (const el of document.querySelectorAll('*')) {
    const oy = getComputedStyle(el).overflowY;
    if ((oy === 'auto' || oy === 'scroll') && el.scrollHeight > el.clientHeight + 4) {
      best = Math.max(best, el.scrollHeight);
      el.scrollTop = 0;
    }
  }
  window.scrollTo(0, 0);
  return best;
}"""


def capture(page, path: Path) -> None:
    """Full-content screenshot: grow the viewport to the tallest scroll container, scroll to top, shoot, restore."""
    try:
        height = page.evaluate(_SCROLL_PROBE)
        page.set_viewport_size({"width": BASE_VIEWPORT["width"], "height": shot_height(height)})
        page.wait_for_timeout(900)
        page.evaluate(_SCROLL_PROBE)  # the resize can re-scroll chat pages to the bottom
        page.wait_for_timeout(300)
        page.screenshot(path=str(path))
    finally:
        page.set_viewport_size(BASE_VIEWPORT)
        page.wait_for_timeout(300)


def run_step(page, index: int, args, settle) -> StepResult:
    step = tour.STEPS[index]
    res = StepResult(step.key, index)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for attempt in range(1, args.retries + 1):
        res.attempts = attempt
        res.status = wait_status(page, args.timeout)
        settle(page, 1.0)
        res.checks, res.evidence = check_step(page, step, index)
        res.checks["ready"] = res.status == "ready"
        if verdict_of(res.checks) == "PASS" or attempt == args.retries:
            break
        if page.locator(".st-key-tour_rerun button").count():  # nondeterministic LLM: ask again, never relax
            page.locator(".st-key-tour_rerun button").first.click()
            settle(page, 1.0)
    focus_off(page)
    path = out / screenshot_name(index)
    capture(page, path)
    res.screenshot = path.name
    res.verdict = verdict_of(res.checks)
    for name, ok in res.checks.items():
        line(ok, f"{step.key} | {name}", res.evidence.get(name, "") or res.evidence.get("banner", ""))
    line(res.verdict == "PASS", f"{step.key} | VERDICT", f"attempts={res.attempts} status={res.status}")
    return res


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base-url", default="http://localhost:18501")
    ap.add_argument("--out", default="results/tour-screenshots")
    ap.add_argument("--timeout", type=int, default=300, help="seconds to wait for each step's content")
    ap.add_argument("--retries", type=int, default=2)
    ap.add_argument("--only", default="", help="comma-separated step keys (the tour still walks all steps)")
    ap.add_argument("--headed", action="store_true")
    args = ap.parse_args()
    try:
        selected = set(steps_to_run(args.only))
    except ValueError as exc:
        ap.error(str(exc))
    sync_playwright, launch, settle = _pw()
    results: list[StepResult] = []
    with sync_playwright() as pw:
        browser = launch(pw, args.headed)
        page = browser.new_context(viewport={"width": 1500, "height": 1000}).new_page()
        page.set_default_timeout(60_000)
        page.goto(args.base_url)
        page.wait_for_selector('[data-testid="stChatInput"]', timeout=60_000)
        settle(page)
        page.locator(".st-key-tour_start button").first.click()
        page.wait_for_selector(BANNER, timeout=60_000)
        settle(page, 1.0)
        for index in range(tour.TOTAL):
            if index in selected:
                try:
                    results.append(run_step(page, index, args, settle))
                except Exception as exc:  # keep walking; the step is a FAIL
                    r = StepResult(tour.STEPS[index].key, index, evidence={"error": f"{type(exc).__name__}: {exc}"})
                    line(False, f"{r.key} | exception", r.evidence["error"])
                    results.append(r)
            if index < tour.TOTAL - 1:
                page.locator(".st-key-tour_next button").first.click()
                settle(page, 1.0)
        browser.close()
    report = summarize(results, args.base_url)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n{report['passed']}/{report['total']} steps PASS; failed: {report['failed']}; report: {out / 'report.json'}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
