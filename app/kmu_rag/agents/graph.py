"""LangGraph assembly for all presets.

agents=True:  manager -> {retrieve->grade(->web_search) | data_analysis(->retrieve) | web_search} -> generate
agents=False: retrieve -> grade -> generate
then: legacy_grade loop (S0) | reflect -> rewrite -> manager/retrieve (max_runs) -> give_up | END

The compiled graph is cached on the (frozen) config and is role-agnostic: the role lives only in the
state, is validated once at the entry node and handed to retrieval and data analysis from there.
`state["question"]` carries the (possibly rewritten) query; `original_question` stays untouched.
"""
from __future__ import annotations

from functools import lru_cache
from typing import TypedDict

from langchain_core.documents import Document
from langgraph.graph import END, StateGraph

from kmu_rag.agents.data_analysis import data_analysis_node
from kmu_rag.agents.generate import after_generate, generate_node
from kmu_rag.agents.legacy import after_legacy, legacy_grade_node
from kmu_rag.agents.manager import route
from kmu_rag.agents.reflector import after_reflect, give_up_node, reflect, rewrite_node
from kmu_rag.agents.retrieval_agent import after_grade, grade_node, retrieve_node
from kmu_rag.agents.web_search import web_search_node
from kmu_rag.config import PipelineConfig
from kmu_rag.types import ROLES, Step

# Upper bound of graph nodes visited per run (route, data_analysis, retrieve, grade, web_search,
# generate, reflect, rewrite) plus headroom for the entry node and give_up.
_NODES_PER_RUN = 10


class GraphState(TypedDict, total=False):
    question: str
    original_question: str
    role: str
    config: PipelineConfig
    route: str
    route_reason: str
    documents: list[Document]
    context: str
    generation: str
    run: int
    gave_up: bool
    reflection: dict
    steps: list[Step]
    no_context: bool
    retrieval_error: str | None
    invalid_citations: list[int]
    data_failed: bool  # sticky: data_analysis failed once, manager stops routing there


def _check_role(role: str) -> None:
    if role not in ROLES:
        raise ValueError(f"Unknown role {role!r}; expected one of {ROLES}")


def recursion_limit(config: PipelineConfig) -> int:
    """LangGraph recursion limit sized for `config.max_runs` full loops (never unbounded)."""
    return _NODES_PER_RUN * config.max_runs + 10


def initial_state(question: str, role: str, config: PipelineConfig) -> GraphState:
    _check_role(role)
    # Non-agent presets (S0, R0-R4) have no manager: they always use the internal knowledge base.
    return GraphState(question=question, original_question=question, role=role, config=config,
                      route="" if config.agents else "internal", route_reason="", documents=[], context="", generation="", run=0,
                      gave_up=False, reflection={}, steps=[])


def _validate(state: dict) -> dict:
    """Entry node: the single place where the role is validated (raises ValueError)."""
    _check_role(state.get("role", ""))
    return {}


def _after_data(state: dict) -> str:
    return "generate" if state.get("documents") else "retrieve"


@lru_cache(maxsize=32)
def build_graph(config: PipelineConfig):
    g = StateGraph(GraphState)
    g.add_node("validate", _validate)
    g.add_node("retrieve", retrieve_node)
    g.add_node("grade", grade_node)
    g.add_node("generate", generate_node)
    g.set_entry_point("validate")
    g.add_edge("retrieve", "grade")

    if config.agents:
        g.add_node("manager", route)
        g.add_node("data_analysis", data_analysis_node)
        g.add_node("web_search", web_search_node)
        g.add_edge("validate", "manager")
        g.add_conditional_edges("manager", lambda s: s["route"],
                                {"internal": "retrieve", "data": "data_analysis", "web": "web_search"})
        g.add_conditional_edges("grade", after_grade, {"generate": "generate", "web_search": "web_search"})
        g.add_conditional_edges("data_analysis", _after_data, {"generate": "generate", "retrieve": "retrieve"})
        g.add_edge("web_search", "generate")
    else:
        g.add_edge("validate", "retrieve")
        g.add_edge("grade", "generate")

    after: dict[str, str] = {"end": END}
    if config.legacy_grader:
        g.add_node("legacy_grade", legacy_grade_node)
        after["legacy_grade"] = "legacy_grade"
        g.add_conditional_edges("legacy_grade", after_legacy, {"retry": "generate", "end": END})
    elif config.reflector:
        g.add_node("reflect", reflect)
        g.add_node("rewrite", rewrite_node)
        g.add_node("give_up", give_up_node)
        after["reflect"] = "reflect"
        g.add_conditional_edges("reflect", after_reflect,
                                {"accept": END, "retry": "rewrite", "give_up": "give_up"})
        g.add_edge("rewrite", "manager" if config.agents else "retrieve")
        g.add_edge("give_up", END)
    g.add_conditional_edges("generate", after_generate, after)
    return g.compile()
