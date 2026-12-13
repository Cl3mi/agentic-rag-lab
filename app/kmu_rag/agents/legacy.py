"""S0 only: the prototype's original hallucination + answered grader that loops back to generate."""
from __future__ import annotations

from kmu_rag.agents.prompts import LEGACY_ANSWERED_SYSTEM, LEGACY_HALLUCINATION_SYSTEM, block
from kmu_rag.agents.steps import StepTimer, add_step
from kmu_rag.llm import get_chat, invoke_json


def legacy_grade_node(state: dict) -> dict:
    timer = StepTimer()
    chat = get_chat(json_mode=True)
    run, max_runs = state.get("run", 1), state["config"].max_runs
    facts = "\n\n".join(d.page_content for d in state.get("documents", []))
    hall = invoke_json(chat, LEGACY_HALLUCINATION_SYSTEM,
                       f"FACTS:\n{block('KONTEXT', facts)}\nANSWER:\n{block('ANTWORT', state.get('generation', ''))}", {"binary_score": "no"})
    grounded = str(hall.get("binary_score", "no")).lower() == "yes"
    answered = False
    if not grounded and run < max_runs:
        decision = "retry"
    else:
        ans = invoke_json(chat, LEGACY_ANSWERED_SYSTEM,
                          f"QUESTION:\n{state['question']}\nANSWER:\n{block('ANTWORT', state.get('generation', ''))}",
                          {"answered": "no"})
        answered = str(ans.get("answered", "no")).lower() == "yes"
        decision = "end" if answered or run >= max_runs else "retry"
    detail = f"Legacy-Prüfung (Durchlauf {run}): belegt={grounded}, beantwortet={answered} → {decision}"
    return {"reflection": {"grounded": grounded, "answered": answered, "decision": decision},
            "steps": add_step(state, "legacy_grade", detail, timer, grounded=grounded,
                              answered=answered, decision=decision)}


def after_legacy(state: dict) -> str:
    """Edge after `legacy_grade` (S0 only): "end" or "retry" (back to generate, not to retrieval)."""
    return "retry" if state["reflection"]["decision"] == "retry" else "end"
