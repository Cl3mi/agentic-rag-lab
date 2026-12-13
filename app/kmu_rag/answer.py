"""Headless entry point used by the UI, the eval harness and screenshots."""
from __future__ import annotations

import argparse
import json
import logging
import time
import uuid

from langchain_core.documents import Document

from kmu_rag.agents.graph import build_graph
from kmu_rag.config import (DEFAULT_PRESET, FinetunedModelMissing, PipelineConfig,
                            ensure_embedding_available, get_preset)
from kmu_rag.types import ROLES, AnswerResult, Source, Step

log = logging.getLogger(__name__)
UNAVAILABLE_MESSAGE = "Der Assistent ist momentan nicht erreichbar. Bitte später erneut versuchen."

SNIPPET_CHARS = 400


def _resolve(config: PipelineConfig | str | None) -> PipelineConfig:
    if config is None:
        return get_preset(DEFAULT_PRESET)
    if isinstance(config, str):
        return get_preset(config)
    return config


def to_source(index: int, doc: Document) -> Source:
    m = doc.metadata
    return Source(
        index=index,
        source_id=m.get("source_id", ""),
        type=m.get("source_type", "text"),
        title=m.get("title", ""),
        url=m.get("url"),
        snippet=doc.page_content[:SNIPPET_CHARS],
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
        state = graph.invoke(
            {"question": question, "original_question": question, "role": role, "config": cfg,
             "run": 0, "steps": [], "gave_up": False},
            {"recursion_limit": 60},
        )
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
        )
    latency_ms = int((time.perf_counter() - start) * 1000)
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
        steps=list(state.get("steps", [])),
        runs=state.get("run", 0),
        gave_up=bool(state.get("gave_up", False)),
        latency_ms=latency_ms,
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
