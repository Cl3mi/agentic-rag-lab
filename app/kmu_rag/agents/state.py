"""Graph state shared by all graphs."""
from __future__ import annotations

import operator
import time
from contextlib import contextmanager
from typing import Annotated, TypedDict

from langchain_core.documents import Document

from kmu_rag.config import PipelineConfig
from kmu_rag.types import Step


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
    steps: Annotated[list[Step], operator.add]


@contextmanager
def timer():
    """Usage: with timer() as t: ...; t["ms"] holds elapsed milliseconds afterwards."""
    box = {"ms": 0}
    start = time.perf_counter()
    try:
        yield box
    finally:
        box["ms"] = int((time.perf_counter() - start) * 1000)


def format_context(docs: list[Document]) -> str:
    parts = []
    for i, d in enumerate(docs, 1):
        heading = d.metadata.get("heading_path") or ""
        title = d.metadata.get("title", "")
        label = f"{title} > {heading}" if heading else title
        parts.append(f"[{i}] {label}\n{d.page_content}")
    return "\n\n".join(parts)
