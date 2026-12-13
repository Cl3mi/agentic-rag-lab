"""Reflector Agent: checks grounded/relevant/complete; on failure rewrites the query and
restarts at the Manager; after max_runs answers with the German refusal."""
from __future__ import annotations

from kmu_rag.agents.prompts import REFLECTOR_SYSTEM, REWRITE_SYSTEM, block
from kmu_rag.agents.steps import StepTimer, add_step
from kmu_rag.llm import get_chat, invoke_json

REFUSAL_DE = ("Es liegen keine ausreichenden oder widersprüchliche Daten vor, "
              "um diese Frage zuverlässig zu beantworten.")
_CRITERIA = ("grounded", "relevant", "complete")


def _truthy(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("true", "yes", "ja", "1")


def reflect(state: dict) -> dict:
    timer = StepTimer()
    run = state.get("run", 1)
    result = invoke_json(
        get_chat(json_mode=True), REFLECTOR_SYSTEM,
        f"FRAGE: {state['original_question']}\n\nKONTEXT:\n{block('KONTEXT', state.get('context') or '(leer)')}\n\n"
        f"ANTWORT:\n{block('ANTWORT', state.get('generation', ''))}",
        {"grounded": False, "relevant": False, "complete": False, "reason": "Keine gültige Bewertung"})
    verdict = {c: _truthy(result.get(c)) for c in _CRITERIA}
    verdict["reason"] = str(result.get("reason") or "")
    verdict["ok"] = all(verdict[c] for c in _CRITERIA)
    detail = (f"Reflektor-Agent (Durchlauf {run}): Antwort akzeptiert" if verdict["ok"]
              else f"Reflektor-Agent (Durchlauf {run}): abgelehnt – {verdict['reason']}")
    return {"reflection": verdict, "steps": add_step(state, "reflect", detail, timer, run=run, **verdict)}


def after_reflect(state: dict) -> str:
    if state["reflection"]["ok"]:
        return "accept"
    if state.get("run", 0) < state["config"].max_runs:
        return "retry"
    return "give_up"


_CRITIQUE = {"grounded": "nicht belegt", "relevant": "nicht relevant", "complete": "unvollständig"}


def _critique(reflection: dict) -> str:
    """Fixed-vocabulary critique built from the structured booleans ONLY. The reflector's free-text
    ``reason`` is model output that saw internal context and is never forwarded into the rewrite."""
    failed = [text for key, text in _CRITIQUE.items() if not reflection.get(key, False)]
    return ", ".join(failed) or "keine konkrete Kritik"


def rewrite_node(state: dict) -> dict:
    """Rewrite the retrieval query for the INTERNAL index. The result is never sent to the web."""
    timer = StepTimer()
    original = state["original_question"]
    result = invoke_json(
        get_chat(json_mode=True), REWRITE_SYSTEM,
        f"URSPRÜNGLICHE FRAGE: {original}\nBISHERIGE SUCHANFRAGE: {state['question']}\n"
        f"KRITIK: {_critique(state.get('reflection', {}))}",
        {"query": original})
    query = str(result.get("query") or original).strip() or original
    return {"question": query,
            "steps": add_step(state, "rewrite", f"Neue Suchanfrage: „{query}“ – Retrieval wird neu gestartet",
                              timer, query=query)}


def give_up_node(state: dict) -> dict:
    timer = StepTimer()
    runs = state.get("run", 0)
    return {"generation": REFUSAL_DE, "gave_up": True,
            "steps": add_step(state, "give_up",
                              f"Nach {runs} Durchläufen keine ausreichend belegte Antwort – Nutzer wird informiert",
                              timer, runs=runs)}
