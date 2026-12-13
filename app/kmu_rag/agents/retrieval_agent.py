"""Internal Retrieval Agent: retrieve (RBAC-filtered) + LLM relevance grading + fallback decision.

Error policy of `retrieve_node`:
- `FinetunedModelMissing` (a configuration error, not an outage) always propagates.
- Any other `RuntimeError` (e.g. the reranker failing to load) is recorded as a `retrieve` step with
  `error=...` and `state["retrieval_error"]`; documents stay empty. `after_grade` then routes to
  `generate` (which refuses without calling the LLM) and deliberately NOT to the web search: the
  internal index is broken, and silently sending an internal question to the web would hide that.

Grading never falls back to "keep all documents": ungraded documents are never presented as sources.
"""
from __future__ import annotations

from kmu_rag.agents.prompts import GRADER_SYSTEM, block
from kmu_rag.agents.steps import StepTimer, add_step
from kmu_rag.config import FinetunedModelMissing
from kmu_rag.llm import get_chat, invoke_json
from kmu_rag.retrieval import retrieve


def retrieve_node(state: dict) -> dict:
    timer = StepTimer()
    try:
        docs = retrieve(state["question"], state["role"], state["config"])
    except FinetunedModelMissing:
        raise
    except RuntimeError as exc:
        error = str(exc)
        detail = f"Internal-Retrieval-Agent: Abruf fehlgeschlagen ({error})"
        return {"documents": [], "retrieval_error": error,
                "steps": add_step(state, "retrieve", detail, timer, sources=[], error=error)}
    detail = f"Internal-Retrieval-Agent: {len(docs)} Abschnitte abgerufen (Suchanfrage: „{state['question']}“)"
    return {"documents": docs, "retrieval_error": None,
            "steps": add_step(state, "retrieve", detail, timer,
                              sources=[d.metadata.get("source_id") for d in docs])}


def grade_node(state: dict) -> dict:
    timer = StepTimer()
    docs = state.get("documents", [])
    kept = []
    if docs:
        chat = get_chat(json_mode=True)
        for d in docs:
            result = invoke_json(chat, GRADER_SYSTEM,
                                 f"DOKUMENT:\n{block('DOKUMENT', d.page_content)}\n\nFRAGE: {state['question']}",
                                 {"relevant": "no"})
            if str(result.get("relevant", "no")).strip().lower() in ("yes", "ja", "true"):
                kept.append(d)
    detail = f"Relevanzprüfung: {len(kept)} von {len(docs)} Abschnitten relevant"
    if not kept:
        detail += " – Fallback auf Websuche" if _web_fallback(state) else " – keine Quelle, Ablehnung"
    return {"documents": kept,
            "steps": add_step(state, "grade", detail, timer, kept=len(kept), total=len(docs))}


def _web_fallback(state: dict) -> bool:
    config = state["config"]
    return bool(config.agents and config.web_search and not state.get("retrieval_error"))


def after_grade(state: dict) -> str:
    """"web_search" when nothing relevant survived and a web fallback is allowed, else "generate"
    (which refuses without an LLM call when the document list is empty)."""
    if not state.get("documents") and _web_fallback(state):
        return "web_search"
    return "generate"
