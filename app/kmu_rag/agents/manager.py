"""Manager Agent: predefined decision rules first, LLM router as fallback."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from kmu_rag.agents.prompts import ROUTER_SYSTEM
from kmu_rag.agents.steps import StepTimer, add_step
from kmu_rag.config import PipelineConfig
from kmu_rag.llm import get_chat, invoke_json

ROUTE_LABELS = {"internal": "Interne Wissensbasis", "data": "Datenanalyse", "web": "Websuche"}

_AGGREGATION = (r"\b(summe|gesamt\w*|insgesamt|durchschnitt\w*|mittelwert|median|anzahl|wie ?viele|"
                r"h(ö|oe)chste\w*|niedrigste\w*|maximal\w*|minimal\w*|top ?\d+|"
                r"pro (monat|jahr|kategorie|lieferant|abteilung|land)|"
                r"sum|total|average|mean|how many|count|highest|lowest|maximum|minimum|"
                r"per (month|year|category|supplier|department|country))\b")
_DATA_NOUN = (r"(\b\w*(umsatz|kategorie|verkauf|verk(ä|ae)uf|eink(ä|ae)uf|lieferant)\w*|"
              r"\b(transaktion\w*|kund\w*|ausgaben|kosten|bestellung\w*|abteilung\w*|datenbank|"
              r"tabelle|csv|sales|transactions?|customers?|spend\w*|purchases?|revenue|suppliers?|"
              r"categor(y|ies)|staff|departments?|database|table))\b")
# Clearly tabular-data vocabulary: an HR/leave term next to one of these keeps the data route.
_DATA_STRONG = (r"(\b\w*(umsatz|verkauf|verk(ä|ae)uf|eink(ä|ae)uf|lieferant)\w*|"
                r"\b(transaktion\w*|ausgaben|bestellung\w*|datenbank|tabelle|csv|sales|"
                r"transactions?|spend\w*|purchases?|revenue|suppliers?|database|table))\b")
# HR / policy topics (English + a few unambiguous German compounds). Kept narrow on purpose:
# German "urlaubsregelung" etc. are left to the LLM router, whose prompt also covers them.
_HR_POLICY = (r"\b(sick (days?|leave)|vacation( days?)?|annual leave|holidays?|parental leave|"
              r"maternity leave|paternity leave|overtime( policy)?|remote work(ing)?|home ?office|"
              r"working from home|onboarding|expense (policy|report|claims?)|dress code|"
              r"urlaubstage|elternzeit|\w*homeoffice)\b")
_WEB = (r"\b(aktuell\w*|heute|neueste\w*|nachrichten|news|wetter|b(ö|oe)rse|aktienkurs|"
        r"wechselkurs|wikipedia|current|latest|today|weather|stock price|exchange rate)\b")
_INTERNAL = (r"\b(electric inc|unser\w*|intern\w*|firma|unternehmen|kolleg\w*|richtlinie\w*|"
             r"our|company|internal|policy|policies)\b")


@dataclass(frozen=True)
class Rule:
    route: str
    reason: str
    all_of: tuple[str, ...]
    none_of: tuple[str, ...] = field(default=())

    def matches(self, question: str) -> bool:
        return (all(re.search(p, question, re.IGNORECASE) for p in self.all_of)
                and not any(re.search(p, question, re.IGNORECASE) for p in self.none_of))


RULES: tuple[Rule, ...] = (
    Rule("internal", "Regel: HR-/Richtlinienthema erkannt (Wissensbasis statt Datenanalyse)",
         all_of=(_HR_POLICY,), none_of=(_DATA_STRONG,)),
    Rule("data", "Regel: Kennzahl/Aggregation über strukturierte Daten erkannt",
         all_of=(_AGGREGATION, _DATA_NOUN)),
    Rule("web", "Regel: Frage nach aktuellem bzw. allgemeinem Weltwissen ohne Firmenbezug",
         all_of=(_WEB,), none_of=(_INTERNAL,)),
)

_DEFAULT = {"route": "internal", "reason": "Standard: interne Wissensbasis"}


def decide(question: str, config: PipelineConfig) -> tuple[str, str, str]:
    for rule in RULES:
        if rule.route == "web" and not config.web_search:
            continue
        if rule.matches(question):
            return rule.route, rule.reason, "rule"
    try:
        result = invoke_json(get_chat(json_mode=True), ROUTER_SYSTEM, f"FRAGE: {question}", dict(_DEFAULT))
    except Exception:  # LLM down/timeout: routing must never raise, use the safe default
        result = dict(_DEFAULT)
    chosen = str(result.get("route", "internal")).strip().lower()
    reason = str(result.get("reason") or "LLM-Entscheidung")
    if chosen not in ROUTE_LABELS:
        chosen, reason = "internal", _DEFAULT["reason"]
    if chosen == "web" and not config.web_search:
        chosen, reason = "internal", "Websuche deaktiviert – interne Wissensbasis"
    return chosen, reason, "llm"


def route(state: dict) -> dict:
    timer = StepTimer()
    # Route on the user's original question: a reflector rewrite only serves retrieval and may drift
    # (e.g. translated), which would otherwise move the question to a different route on each run.
    chosen, reason, method = decide(state.get("original_question") or state["question"], state["config"])
    if chosen == "data" and state.get("data_failed"):
        # The data agent already failed for this question: don't re-run it on every rewrite.
        chosen, reason, method = ("internal", "Datenanalyse ist für diese Frage bereits fehlgeschlagen "
                                  "– interne Wissensbasis", "rule")
    how = "Regel" if method == "rule" else "LLM"
    detail = f"Manager-Agent ({how}): {ROUTE_LABELS[chosen]} – {reason}"
    return {"route": chosen, "route_reason": reason,
            "steps": add_step(state, "route", detail, timer, route=chosen, method=method)}
