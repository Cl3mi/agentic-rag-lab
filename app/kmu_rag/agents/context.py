"""Numbered context blocks; [n] in answers refers to these numbers."""
from __future__ import annotations

from langchain_core.documents import Document


def format_context(docs: list[Document]) -> str:
    blocks = []
    for i, doc in enumerate(docs, start=1):
        title = doc.metadata.get("title") or doc.metadata.get("source_id", "Quelle")
        heading = doc.metadata.get("heading_path")
        header = f"[{i}] {title}" + (f" > {heading}" if heading else "")
        blocks.append(f"{header}\n{doc.page_content}")
    return "\n\n".join(blocks)
