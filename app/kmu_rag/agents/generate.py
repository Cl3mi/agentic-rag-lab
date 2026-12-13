"""Answer generation with numbered source citations.

Hardening:
- Empty context: the LLM is never called; the German refusal is returned with `no_context=True`
  and `gave_up=True`, and `after_generate` ends the run (no reflector/legacy loop on a refusal).
- Context is untrusted data: delimited by <KONTEXT>...</KONTEXT> (ANSWER_PROMPT says so) and any
  delimiter occurring inside document text is neutralised.
- `[n]` citations pointing beyond the provided sources are removed from the answer.
"""
from __future__ import annotations

import re

from langchain_core.messages import HumanMessage

from kmu_rag.agents.context import format_context
from kmu_rag.agents.prompts import ANSWER_PROMPT
from kmu_rag.agents.reflector import REFUSAL_DE
from kmu_rag.agents.steps import StepTimer, add_step
from kmu_rag.llm import get_chat

_CITATION = re.compile(r"\[(\d+)\]")
_DELIMITER = re.compile(r"</?KONTEXT>", re.IGNORECASE)


def strip_invalid_citations(text: str, n_sources: int) -> tuple[str, list[int]]:
    """Remove `[n]` with n not in 1..n_sources. Returns (cleaned text, removed numbers in order)."""
    removed: list[int] = []

    def repl(m: re.Match) -> str:
        n = int(m.group(1))
        if 1 <= n <= n_sources:
            return m.group(0)
        removed.append(n)
        return ""

    cleaned = _CITATION.sub(repl, text)
    if removed:
        cleaned = re.sub(r"[ \t]+([.,;:!?])", r"\1", cleaned)
        cleaned = re.sub(r"[ \t]{2,}", " ", cleaned).strip()
    return cleaned, removed


def generate_node(state: dict) -> dict:
    timer = StepTimer()
    docs = state.get("documents", [])
    run = state.get("run", 0) + 1
    if not docs:
        return {"generation": REFUSAL_DE, "context": "", "run": run, "no_context": True, "gave_up": True,
                "steps": add_step(state, "generate",
                                  "Kein Kontext vorhanden – Ablehnung ohne Modellaufruf", timer,
                                  run=run, context="", invalid_citations=[])}
    context = format_context(docs)
    safe_context = _DELIMITER.sub("[Trennzeichen entfernt]", context)
    question = state.get("original_question") or state["question"]
    prompt = ANSWER_PROMPT.format(context=safe_context, question=question)
    raw = str(get_chat().invoke([HumanMessage(content=prompt)]).content).strip()
    generation, invalid = strip_invalid_citations(raw, len(docs))
    return {"generation": generation, "context": context, "run": run, "no_context": False,
            "steps": add_step(state, "generate", f"Antwort generiert (Durchlauf {run})", timer, run=run,
                              context=context, invalid_citations=invalid)}


def after_generate(state: dict) -> str:
    """Edge after generation: "end" | "reflect" | "legacy_grade".

    - refusal without context -> "end"
    - only S0 (`config.legacy_grader`) uses the legacy hallucination/answer loop -> "legacy_grade"
    - agent presets with a reflector (S1/S2) -> "reflect"
    - R0-R4 (retrieval -> grade -> generate) stop here -> "end"
    """
    config = state["config"]
    if state.get("no_context"):
        return "end"
    if config.legacy_grader:
        return "legacy_grade"
    if config.reflector:
        return "reflect"
    return "end"
