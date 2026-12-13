"""Single-agent RAG loop: retrieve -> grade -> generate -> check (HEAD grader)."""
from __future__ import annotations

from langchain_core.messages import HumanMessage
from langgraph.graph import END, StateGraph

from kmu_rag.agents import prompts
from kmu_rag.agents.state import GraphState, format_context, timer
from kmu_rag.config import PipelineConfig
from kmu_rag.llm import get_chat, invoke_json
from kmu_rag.retrieval import retrieve
from kmu_rag.types import Step


def node_retrieve(state: GraphState) -> dict:
    with timer() as t:
        docs = retrieve(state["question"], state["role"], state["config"])
    return {
        "documents": docs,
        "route": "internal",
        "route_reason": "Single-Agent-Modus: immer interne Suche",
        "steps": [Step("retrieve", f"{len(docs)} Textabschnitte gefunden",
                       {"chunk_ids": [d.metadata["chunk_id"] for d in docs]}, t["ms"])],
    }


def node_grade(state: GraphState) -> dict:
    chat = get_chat(json_mode=True)
    docs = state.get("documents", [])
    with timer() as t:
        relevant = []
        for d in docs:
            verdict = invoke_json(chat, prompts.DOC_GRADER,
                                  f"Document: {d.page_content}\nQuestion: {state['question']}", {"relevant": "no"})
            if str(verdict.get("relevant", "no")).lower() == "yes":
                relevant.append(d)
        fallback = not relevant
        kept = relevant or docs
    detail = (f"{len(relevant)} von {len(docs)} relevant" if not fallback
              else f"Keiner von {len(docs)} als relevant bewertet – alle behalten")
    return {"documents": kept, "steps": [Step("grade", detail, {"relevant": len(relevant), "fallback": fallback}, t["ms"])]}


def node_generate(state: GraphState) -> dict:
    context = format_context(state.get("documents", []))
    run = state.get("run", 0) + 1
    with timer() as t:
        message = get_chat().invoke([HumanMessage(content=prompts.RAG.format(context=context, question=state["question"]))])
    return {"generation": message.content, "context": context, "run": run,
            "steps": [Step("generate", f"Antwort erzeugt (Durchlauf {run})", {"run": run}, t["ms"])]}


def node_check(state: GraphState) -> dict:
    """HEAD's grade_generation as a node, so the decision is recorded as a step."""
    chat = get_chat(json_mode=True)
    cfg: PipelineConfig = state["config"]
    run = state.get("run", 1)
    with timer() as t:
        hall = invoke_json(chat, prompts.HALLUCINATION,
                           f"FACTS:\n{state.get('context', '')}\nANSWER:{state['generation']}",
                           {"binary_score": "no", "explanation": "No explanation provided."})
        grounded = str(hall.get("binary_score", "no")).lower() == "yes"
        if not grounded and run < cfg.max_runs:
            decision, answered = "retry", None
        else:
            ans = invoke_json(chat, prompts.ANSWER_CHECK,
                              f"QUESTION:\n{state['question']}\nANSWER:{state['generation']}",
                              {"answered": "no", "explanation": "No explanation provided."})
            answered = str(ans.get("answered", "no")).lower() == "yes"
            decision = "useful" if answered else ("retry" if run < cfg.max_runs else "max_runs")
    reflection = {"grounded": grounded, "answered": answered, "decision": decision}
    detail = {"useful": "Antwort geprüft: belegt und passend",
              "retry": "Antwort nicht ausreichend – neuer Versuch",
              "max_runs": "Maximale Anzahl an Durchläufen erreicht"}[decision]
    return {"reflection": reflection, "gave_up": decision == "max_runs",
            "steps": [Step("check", detail, reflection, t["ms"])]}


def _after_check(state: GraphState) -> str:
    return "generate" if state["reflection"]["decision"] == "retry" else END


def build_single_graph(config: PipelineConfig):
    g = StateGraph(GraphState)
    g.add_node("retrieve", node_retrieve)
    g.add_node("grade", node_grade)
    g.add_node("generate", node_generate)
    g.add_node("check", node_check)
    g.set_entry_point("retrieve")
    g.add_edge("retrieve", "grade")
    g.add_edge("grade", "generate")
    g.add_edge("generate", "check")
    g.add_conditional_edges("check", _after_check, {"generate": "generate", END: END})
    return g.compile()
