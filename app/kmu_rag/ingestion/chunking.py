"""Chunking strategies. `fixed` = HEAD baseline; `structure` arrives in M3."""
from __future__ import annotations

from typing import Literal

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from kmu_rag.types import SourceItem

FIXED_CHUNK_SIZE = 512   # characters, identical to the Zwischenbericht prototype
FIXED_OVERLAP = 128


def make_doc(item: SourceItem, index: int, text: str, heading_path: str = "", page: int | None = None) -> Document:
    return Document(
        page_content=text,
        metadata={
            "source_id": item.source_id,
            "source_type": item.type,
            "title": item.title,
            "url": item.url,
            "access_roles": list(item.access_roles),
            "chunk_id": f"{item.source_id}#{index}",
            "heading_path": heading_path,
            "entities": {},
            "page": page,
        },
    )


def chunk_fixed(item: SourceItem) -> list[Document]:
    splitter = RecursiveCharacterTextSplitter(chunk_size=FIXED_CHUNK_SIZE, chunk_overlap=FIXED_OVERLAP)
    parts = [p for p in splitter.split_text(item.text) if p.strip()]
    return [make_doc(item, i, p) for i, p in enumerate(parts)]


def chunk_item(item: SourceItem, mode: Literal["fixed", "structure"]) -> list[Document]:
    if mode == "fixed":
        return chunk_fixed(item)
    raise ValueError(f"Unknown chunking mode: {mode}")
