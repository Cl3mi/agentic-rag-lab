"""Pure view-models for the showcase UI: agent-flow graph, source badges, timeline, technical facts.

No Streamlit import. Free text from documents/LLM/web (details, titles, snippets, route_reason) never enters
anything built here: labels come from constants, numbers are ints/floats.
"""
from __future__ import annotations

from dataclasses import dataclass

from kmu_rag.types import AnswerResult

STEP_LABELS = {"route": "Manager-Agent", "retrieve": "Internal-Retrieval-Agent", "grade": "Relevanzprüfung",
               "data_analysis": "Data-Analysis-Agent", "web_search": "Web-Search-Agent",
               "generate": "Antwortgenerierung", "reflect": "Reflektor-Agent", "rewrite": "Umformulierung",
               "give_up": "Abbruch", "legacy_grade": "Prüfung (Prototyp)"}

# step name -> flow node id
_STEP_NODE = {"route": "manager", "retrieve": "retrieval", "grade": "grader", "legacy_grade": "grader",
              "data_analysis": "data", "web_search": "web", "generate": "generator", "reflect": "reflector",
              "rewrite": "reflector", "give_up": "giveup"}

# (id, label, fill colour of a visited node)
_NODES = [("manager", "Manager-Agent\\n(Router)", "#cfe2ff"),
          ("retrieval", "Internal-Retrieval\\n(Hybrid + Rerank)", "#d1e7dd"),
          ("grader", "Relevanz-\\nprüfung", "#d1e7dd"),
          ("data", "Data-Analysis\\n(pandas, Sandbox)", "#e2d9f3"),
          ("web", "Web-Search\\n(SearXNG)", "#ffe5d0"),
          ("generator", "Generator\\n(LLM)", "#cfe2ff"),
          ("reflector", "Reflektor\\n(max. 3 Läufe)", "#fff3cd"),
          ("answer", "Antwort", "#d1e7dd"),
          ("giveup", "Abbruch\\n(Refusal)", "#f8d7da")]
_EDGES = [("manager", "retrieval"), ("manager", "data"), ("manager", "web"), ("retrieval", "grader"),
          ("grader", "generator"), ("data", "generator"), ("web", "generator"), ("generator", "reflector"),
          ("generator", "answer"), ("reflector", "answer"), ("reflector", "retrieval"), ("reflector", "giveup")]

BADGE_GROUPS = {"pdf": ("Dokumente", "blue"), "text": ("Dokumente", "blue"), "csv": ("Daten", "green"),
                "sql": ("Daten", "green"), "mail": ("E-Mail", "orange"), "chat": ("Chat", "violet"),
                "web": ("Web", "red")}


@dataclass(frozen=True)
class FlowNode:
    id: str
    label: str
    fill: str
    visited: bool
    ms: int


@dataclass(frozen=True)
class Badge:
    label: str
    count: int
    color: str


def _sequence(result: AnswerResult) -> list[str]:
    seq: list[str] = []
    for step in result.steps:
        node = _STEP_NODE.get(step.name)
        if node and (not seq or seq[-1] != node):
            seq.append(node)
    if "giveup" not in seq and seq and not result.gave_up and result.steps and result.steps[-1].name != "error":
        seq.append("answer")
    return seq


def _ms_by_node(result: AnswerResult) -> dict[str, int]:
    ms: dict[str, int] = {}
    for step in result.steps:
        node = _STEP_NODE.get(step.name)
        if node:
            ms[node] = ms.get(node, 0) + int(step.ms)
    return ms


def flow_nodes(result: AnswerResult) -> list[FlowNode]:
    seq, ms = set(_sequence(result)), _ms_by_node(result)
    return [FlowNode(i, label, fill, i in seq, ms.get(i, 0)) for i, label, fill in _NODES]


def to_dot(result: AnswerResult) -> str:
    seq = _sequence(result)
    taken = set(zip(seq, seq[1:]))
    lines = ["digraph agents {", '  rankdir=LR; bgcolor="transparent";',
             '  node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=11];',
             '  edge [fontname="Helvetica", fontsize=9];']
    for node in flow_nodes(result):
        if node.visited:
            suffix = f"\\n{node.ms} ms" if node.ms else ""
            lines.append(f'  "{node.id}" [label="{node.label}{suffix}", fillcolor="{node.fill}", color="#212529", penwidth=2];')
        else:
            lines.append(f'  "{node.id}" [label="{node.label}", fillcolor="#f8f9fa", color="#adb5bd", '
                         'fontcolor="#868e96", style="rounded,filled,dashed"];')
    for a, b in _EDGES:
        label = ' label="Umformulierung"' if (a, b) == ("reflector", "retrieval") else ""
        if (a, b) in taken:
            lines.append(f'  "{a}" -> "{b}" [color="#0d6efd", penwidth=2.5{label}];')
        else:
            lines.append(f'  "{a}" -> "{b}" [color="#ced4da", penwidth=1, style=dashed{label}];')
    lines.append("}")
    return "\n".join(lines)


def source_badges(result: AnswerResult) -> list[Badge]:
    if result.gave_up:
        return []
    counts: dict[str, int] = {}
    colors: dict[str, str] = {}
    for s in result.sources:
        label, color = BADGE_GROUPS.get(s.type, ("Sonstige", "gray"))
        counts[label] = counts.get(label, 0) + 1
        colors[label] = color
    return [Badge(label, n, colors[label]) for label, n in counts.items()]


def timeline_rows(result: AnswerResult) -> list[dict]:
    return [{"Schritt": f"{i}. {STEP_LABELS.get(s.name, s.name)}", "ms": int(s.ms)}
            for i, s in enumerate(result.steps, start=1)]


def tech_facts(result: AnswerResult, llm_model: str) -> list[tuple[str, str]]:
    route_step = next((s for s in result.steps if s.name == "route"), None)
    method = route_step.data.get("method") if route_step else None
    manager_only = sum(1 for s in result.sources if set(s.access_roles) == {"manager"})
    embedding = "Basis-Embedding (multilingual-e5-base)" if result.fallback_from else "siehe Preset"
    role = "Manager" if result.role == "manager" else "User"
    scores = [s.score for s in result.sources if s.score is not None]
    facts = [("Modell", llm_model), ("Preset", result.config_name), ("Embedding", embedding),
             ("Routing-Methode", {"rules": "Regeln", "llm": "LLM-Router"}.get(str(method), "–")),
             ("Zugriff (RBAC)", f"{role}; {len(result.sources)} Quellen, {manager_only} nur Manager"),
             ("Reflektor-Durchläufe", str(result.runs)), ("Gesamtlatenz", f"{result.latency_ms / 1000:.1f} s")]
    if scores:
        facts.append(("Retrieval-Score (min/max)", f"{min(scores):.3f} / {max(scores):.3f}"))
    return facts
