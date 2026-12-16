"""Playwright verification of the public demo UI (demo buttons, flow graph, badges, tech details, RBAC).

Runs against a live stack (default http://localhost:18501), clicks every sidebar demo button defined in
``kmu_rag.ui.demo.DEMO_QUESTIONS`` and asserts per question: flow graph (graphviz svg), source badges,
model + preset in "Technische Details", the "Route:" caption, the role radio. Because the local model is
nondeterministic a question is retried (fresh page load, button re-clicked) up to ``--retries`` times
until the route + badge checks pass; assertions are never relaxed.

    uv run python scripts/verify_demo.py --base-url http://localhost:18501 --out results/demo-e2e \
        [--only pdf,web] [--retries 3] [--timeout 300] [--model qwen2.5:7b] [--headed]

Writes ``<out>/NN_key.png`` per question and ``<out>/report.json``; exit code 1 if any check fails.
The pure helpers (expected_badge, expected_route_label, parse_*, summarize, ...) are unit-tested in
tests/scripts/test_verify_demo.py.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _p in (str(ROOT), str(ROOT / "app")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from kmu_rag.ui.components import ROUTE_LABELS  # noqa: E402
from kmu_rag.ui.demo import DEMO_QUESTIONS, DemoQuestion  # noqa: E402

ANSWER = '[class*="st-key-answer_"]'
GRAPH_SVG = "svg:has(g.graph)"
REFUSAL_MARKERS = ("kann ich nicht beantworten", "keine ausreichend", "nicht in der wissensbasis",
                   "keine informationen", "widersprüchliche daten")

# demo question key -> expected badge group text; None = no badge expected (refusal)
BADGE_BY_KEY = {"pdf": "Dokumente", "mail": "E-Mail", "chat": "Chat", "data": "Daten",
                "manager-data": "Daten", "web": "Web", "refusal": None}
ROLE_TEXT = {"user": "User", "manager": "Manager"}


# --------------------------------------------------------------------------- pure helpers
def expected_badge(key: str) -> str | None:
    return BADGE_BY_KEY.get(key)


def expected_route_label(expected_route: str) -> str | None:
    """Label shown in the 'Route:' caption; None for 'none' (refusal -> route not asserted)."""
    if expected_route == "none":
        return None
    return ROUTE_LABELS.get(expected_route, expected_route)


def parse_route(text: str) -> str:
    m = re.search(r"Route:\s*([^·\n]+)", text or "")
    return m.group(1).strip() if m else ""


def parse_latency(text: str) -> float | None:
    m = re.search(r"Antwortzeit:\s*([\d.,]+)\s*s", text or "")
    return float(m.group(1).replace(",", ".")) if m else None


def looks_like_refusal(text: str, has_warning: bool = False) -> bool:
    low = (text or "").lower()
    return has_warning or any(m in low for m in REFUSAL_MARKERS)


def badges_match(badge_text: str, expected: str | None) -> bool:
    """Rendered badge text looks like 'Dokumente · 2'. No expectation -> no badge text at all."""
    if expected is None:
        return not badge_text.strip()
    return re.search(rf"(^|\s){re.escape(expected)}\s*·\s*\d+", badge_text) is not None


def role_matches(selected_label: str, role: str) -> bool:
    low = selected_label.lower()
    if role == "manager":
        return "manager" in low
    return "user" in low and "manager" not in low


def attempt_ok(q: DemoQuestion, *, route: str, badge_text: str, refusal: bool) -> bool:
    """The route + badge verdict that drives the retry loop."""
    expected = expected_badge(q.key)
    if q.expected_route == "none":
        return refusal and badges_match(badge_text, None)
    return (not refusal) and route == expected_route_label(q.expected_route) \
        and badges_match(badge_text, expected)


@dataclass
class QuestionResult:
    key: str
    attempts: int = 0
    verdict: str = "FAIL"
    route: str = ""
    badges: str = ""
    latency_s: float | None = None
    refusal: bool = False
    checks: dict[str, bool] = field(default_factory=dict)
    evidence: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"key": self.key, "attempts": self.attempts, "verdict": self.verdict, "route": self.route,
                "badges": self.badges, "latency_s": self.latency_s, "refusal": self.refusal,
                "checks": self.checks, "evidence": self.evidence}


def verdict_of(checks: dict[str, bool]) -> str:
    return "PASS" if checks and all(checks.values()) else "FAIL"


def summarize(results: list[QuestionResult], extra_checks: dict[str, bool], model: str = "") -> dict:
    failed = [r.key for r in results if r.verdict != "PASS"] + [k for k, ok in extra_checks.items() if not ok]
    lat = [r.latency_s for r in results if r.latency_s is not None]
    return {"model": model, "questions": [r.to_dict() for r in results], "extra_checks": extra_checks,
            "passed": len(results) - sum(1 for r in results if r.verdict != "PASS"), "total": len(results),
            "failed": failed, "mean_latency_s": round(sum(lat) / len(lat), 1) if lat else None,
            "ok": not failed}


# --------------------------------------------------------------------------- browser helpers
def _pw():
    from playwright.sync_api import sync_playwright  # noqa: F401
    from scripts.verify_ui import launch, settle
    return sync_playwright, launch, settle


def line(ok: bool, name: str, evidence: str) -> bool:
    print(f"[{'PASS' if ok else 'FAIL'}] {name} | {' '.join(str(evidence).split())[:300]}", flush=True)
    return ok


def answer_id(loc) -> str:
    return re.search(r"st-key-answer_(\w+)", loc.get_attribute("class") or "").group(1)


def open_app(page, base: str, settle) -> None:
    page.goto(base)
    page.wait_for_selector('[data-testid="stChatInput"]', timeout=60_000)
    settle(page)


def wait_answer(page, before: int, timeout_s: int, settle):
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if page.locator(ANSWER).count() > before:
            settle(page)
            loc = page.locator(ANSWER)
            return loc.nth(loc.count() - 1)
        time.sleep(1.0)
    return None


def expand(page, container_sel: str) -> None:
    det = page.locator(f"{container_sel} details")
    for i in range(det.count()):
        if det.nth(i).get_attribute("open") is None:
            det.nth(i).locator("summary").click()
            time.sleep(0.5)


def selected_role_label(page) -> str:
    return page.locator(".st-key-role").evaluate("""el => {
        const inp = el.querySelector('input[type=radio]:checked');
        if (inp) { const l = inp.closest('label'); return l ? l.innerText : ''; }
        const a = el.querySelector('[aria-checked=true]');
        return a ? a.innerText : '';
    }""")


def nav_to(page, text: str, settle) -> None:
    page.locator('[data-testid="stSidebarNav"] a').filter(has_text=text).first.click()
    settle(page, 1.0)


def check_attempt(page, q: DemoQuestion, loc, model: str, settle) -> tuple[dict[str, bool], dict[str, str], dict]:
    aid = answer_id(loc)
    expand(page, f".st-key-flow_{aid}")
    expand(page, f".st-key-tech_{aid}")
    text = loc.text_content() or ""
    refusal = looks_like_refusal(text, loc.locator('[data-testid="stAlert"]').count() > 0)
    route = parse_route(text)
    badge_loc = page.locator(f".st-key-badges_{aid}")
    badge_text = (badge_loc.text_content() or "") if badge_loc.count() else ""
    tech = (page.locator(f".st-key-tech_{aid}").text_content() or "") if page.locator(f".st-key-tech_{aid}").count() else ""
    flow_svg = page.locator(f".st-key-flow_{aid} {GRAPH_SVG}").count()
    src = page.locator(f".st-key-sources_{aid}")
    role_label = selected_role_label(page)
    expected_role = "manager" if q.key in ("manager-data", "refusal") else "user"
    exp_badge, exp_route = expected_badge(q.key), expected_route_label(q.expected_route)
    checks = {
        "flow_graph": flow_svg > 0,
        "badges": badges_match(badge_text, exp_badge),
        "tech_model_preset": model in tech and "Preset" in tech and bool(parse_preset(text, tech)),
        "route": True if exp_route is None else route == exp_route,
        "refusal": refusal == (q.expected_route == "none"),
        "role": role_matches(role_label, expected_role),
    }
    if expected_role == "user":
        checks["rbac_no_manager_cards"] = not (src.count() and "nur Manager" in (src.text_content() or ""))
    evidence = {"flow_svgs": str(flow_svg), "badges": badge_text.strip(), "route": route,
                "expected_route": str(exp_route), "role_label": role_label, "tech": tech[:200],
                "answer": text[:160]}
    return checks, evidence, {"route": route, "badges": badge_text.strip(), "refusal": refusal,
                              "latency": parse_latency(text), "badge_text": badge_text}


def parse_preset(caption_text: str, tech_text: str) -> str:
    m = re.search(r"Preset:\s*([^\n·]+)", tech_text)
    return m.group(1).strip() if m else ""


def run_question(page, base: str, q: DemoQuestion, idx: int, args, settle) -> QuestionResult:
    res = QuestionResult(q.key)
    out = Path(args.out)
    for attempt in range(1, args.retries + 1):
        res.attempts = attempt
        open_app(page, base, settle)
        before = page.locator(ANSWER).count()
        page.locator(f".st-key-demo_{q.key} button").first.click()
        loc = wait_answer(page, before, args.timeout, settle)
        if loc is None:
            res.checks, res.evidence = {"answer_rendered": False}, {"error": "no answer within timeout"}
            continue
        checks, evidence, info = check_attempt(page, q, loc, args.model, settle)
        res.checks, res.evidence = checks, evidence
        res.route, res.badges, res.latency_s, res.refusal = info["route"], info["badges"], info["latency"], info["refusal"]
        if attempt_ok(q, route=info["route"], badge_text=info["badge_text"], refusal=info["refusal"]):
            break
    out.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(out / f"{idx:02d}_{q.key}.png"), full_page=True)
    res.verdict = verdict_of(res.checks)
    for name, ok in res.checks.items():
        line(ok, f"{q.key} | {name}", res.evidence.get(name, "") or res.evidence.get("route", ""))
    line(res.verdict == "PASS", f"{q.key} | VERDICT", f"attempts={res.attempts} route={res.route!r} "
         f"badges={res.badges!r} latency={res.latency_s} s")
    return res


def extra_demo_from_knowledge(page, base: str, args, settle) -> dict[str, bool]:
    out: dict[str, bool] = {}
    open_app(page, base, settle)
    nav_to(page, "Wissensbasis", settle)
    on_kb = page.locator('[data-testid="stChatInput"]').count() == 0
    before = page.locator(ANSWER).count()
    page.locator(".st-key-demo_web button").first.click()
    loc = wait_answer(page, before, args.timeout, settle)
    chat_visible = page.locator('[data-testid="stChatInput"]').count() > 0
    out["demo_button_from_wissensbasis"] = line(
        loc is not None and chat_visible, "demo button on Wissensbasis switches to chat and answers",
        f"started_on_kb={on_kb} answered={loc is not None} chat_input={chat_visible}")
    return out


def extra_architecture(page, base: str, settle) -> dict[str, bool]:
    open_app(page, base, settle)
    nav_to(page, "Architektur", settle)
    try:
        page.wait_for_selector(GRAPH_SVG, timeout=30_000)
    except Exception:
        pass
    svg = page.locator(GRAPH_SVG).count()
    exc = page.locator('[data-testid="stException"]').count()
    return {"architecture_graph": line(svg > 0, "Architektur renders graphviz svg", f"svgs={svg}"),
            "architecture_no_exception": line(exc == 0, "Architektur shows no exception", f"exceptions={exc}")}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base-url", default="http://localhost:18501")
    ap.add_argument("--out", default="results/demo-e2e")
    ap.add_argument("--only", default="", help="comma-separated demo keys")
    ap.add_argument("--retries", type=int, default=3)
    ap.add_argument("--timeout", type=int, default=300, help="seconds to wait for each answer")
    ap.add_argument("--model", default=os.environ.get("LLM_MODEL", "qwen2.5:7b"))
    ap.add_argument("--headed", action="store_true")
    args = ap.parse_args()
    only = {k.strip() for k in args.only.split(",") if k.strip()}
    unknown = only - {q.key for q in DEMO_QUESTIONS}
    if unknown:
        ap.error(f"unknown demo keys: {sorted(unknown)}")
    sync_playwright, launch, settle = _pw()
    results: list[QuestionResult] = []
    extra: dict[str, bool] = {}
    with sync_playwright() as pw:
        browser = launch(pw, args.headed)
        page = browser.new_context(viewport={"width": 1400, "height": 1000}).new_page()
        page.set_default_timeout(60_000)
        for idx, q in enumerate(DEMO_QUESTIONS, start=1):
            if only and q.key not in only:
                continue
            try:
                results.append(run_question(page, args.base_url, q, idx, args, settle))
            except Exception as exc:  # keep going; the question is a FAIL
                r = QuestionResult(q.key, evidence={"error": f"{type(exc).__name__}: {exc}"})
                line(False, f"{q.key} | exception", r.evidence["error"])
                results.append(r)
        if not only or "web" in only:
            for fn in (lambda: extra_demo_from_knowledge(page, args.base_url, args, settle),):
                try:
                    extra.update(fn())
                except Exception as exc:
                    extra["demo_button_from_wissensbasis"] = line(False, "Wissensbasis demo click", repr(exc))
        try:
            extra.update(extra_architecture(page, args.base_url, settle))
        except Exception as exc:
            extra["architecture_graph"] = line(False, "Architektur page", repr(exc))
        browser.close()
    report = summarize(results, extra, args.model)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n{report['passed']}/{report['total']} questions PASS; extra checks failed: "
          f"{[k for k, v in extra.items() if not v]}; report: {out / 'report.json'}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
