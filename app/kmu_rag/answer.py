"""Headless entry point used by the UI, the eval harness and screenshots."""
from __future__ import annotations

import argparse
import json
import logging
import re
import time
import uuid

from langchain_core.documents import Document

from kmu_rag.agents.graph import build_graph, initial_state, recursion_limit
from kmu_rag.config import (DEFAULT_PRESET, FinetunedModelMissing, PipelineConfig,
                            ensure_embedding_available, get_preset)
from kmu_rag.tracing import _disable_external_tracing
from kmu_rag.types import ROLES, AnswerResult, Source, Step

_disable_external_tracing()  # before any LangChain/LangGraph call can run, regardless of entry point

log = logging.getLogger(__name__)
UNAVAILABLE_MESSAGE = "Der Assistent ist momentan nicht erreichbar. Bitte später erneut versuchen."

SNIPPET_CHARS = 400


def _resolve(config: PipelineConfig | str | None) -> PipelineConfig:
    if config is None:
        return get_preset(DEFAULT_PRESET)
    if isinstance(config, str):
        return get_preset(config)
    return config


# Absolute POSIX paths (not URL path segments): never show host file-system layout to users.
_HOST_PATH = re.compile(r"(?<![\w:/.~-])/(?:[\w.@+-]+/)+[\w.@+-]*")
_PATH_PLACEHOLDER = "<Pfad>"


def scrub_host_paths(text: str) -> str:
    return _HOST_PATH.sub(_PATH_PLACEHOLDER, text)


def _scrub_value(value):
    """Recursively strip host paths from every string inside dict/list/tuple values."""
    if isinstance(value, str):
        return scrub_host_paths(value)
    if isinstance(value, dict):
        return {k: _scrub_value(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_scrub_value(v) for v in value]
    if isinstance(value, tuple):
        return tuple(_scrub_value(v) for v in value)
    return value


def _clean_steps(steps: list[Step]) -> list[Step]:
    """Step detail/data may carry raw errors (sandbox, RuntimeError text): strip host paths everywhere."""
    for step in steps:
        step.detail = _scrub_value(step.detail)
        step.data = _scrub_value(step.data)
    return steps


def to_source(index: int, doc: Document) -> Source:
    m = doc.metadata
    snippet = doc.page_content[:SNIPPET_CHARS]
    if m.get("source_type") != "web":  # web snippets are public search results, keep verbatim
        snippet = scrub_host_paths(snippet)
    return Source(
        index=index,
        source_id=m.get("source_id", ""),
        type=m.get("source_type", "text"),
        title=m.get("title", ""),
        url=m.get("url"),
        snippet=snippet,
        access_roles=list(m.get("access_roles", [])),
        entities=dict(m.get("entities", {})),
        score=m.get("score"),
    )


def answer(question: str, role: str = "user", config: PipelineConfig | str | None = None) -> AnswerResult:
    if role not in ROLES:
        raise ValueError(f"Unknown role {role!r}; expected one of {ROLES}")
    cfg = _resolve(config)
    ensure_embedding_available(cfg)  # raises FinetunedModelMissing (config error, not an outage)
    graph = build_graph(cfg)
    start = time.perf_counter()
    try:
        state = graph.invoke(initial_state(question, role, cfg), {"recursion_limit": recursion_limit(cfg)})
    except FinetunedModelMissing:
        raise
    except Exception as exc:  # LLM/Ollama/network errors must not reach the user as tracebacks
        log.exception("answer() failed")
        name = type(exc).__name__
        return AnswerResult(
            id=uuid.uuid4().hex, question=question, role=role, config_name=cfg.name,
            answer=UNAVAILABLE_MESSAGE, route="none", route_reason=f"Fehler: {name}",
            sources=[], steps=[Step(name="error", detail="Die Anfrage konnte nicht verarbeitet werden.",
                                    data={"error": name})],
            runs=0, gave_up=True, latency_ms=int((time.perf_counter() - start) * 1000),
            fallback_from=cfg.fallback_from,
        )
    latency_ms = int((time.perf_counter() - start) * 1000)
    # state["documents"] only ever holds graded/kept docs, the data-analysis doc or web docs;
    # `[n]` equals the position used by format_context in the generate node.
    docs = state.get("documents", []) or []
    return AnswerResult(
        id=uuid.uuid4().hex,
        question=question,
        role=role,
        config_name=cfg.name,
        answer=state.get("generation", ""),
        route=state.get("route", "none"),
        route_reason=state.get("route_reason", ""),
        sources=[to_source(i, d) for i, d in enumerate(docs, 1)],
        steps=_clean_steps(list(state.get("steps", []))),
        runs=state.get("run", 0),
        gave_up=bool(state.get("gave_up", False)),
        latency_ms=latency_ms,
        fallback_from=cfg.fallback_from,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask the KMU-RAG system a question")
    parser.add_argument("question")
    parser.add_argument("--role", default="user", choices=ROLES)
    parser.add_argument("--preset", default=None)
    args = parser.parse_args()
    try:
        result = answer(args.question, args.role, args.preset)
    except (ValueError, FinetunedModelMissing) as exc:  # unknown preset / missing fine-tuned model
        parser.error(str(exc))
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
