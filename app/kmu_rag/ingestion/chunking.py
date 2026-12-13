"""Chunking strategies.

fixed:     HEAD baseline (512/128 characters).
structure: headings for documents, whole threads for mail/chat, row groups for tables.
"""
from __future__ import annotations

import re
from typing import Literal

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from kmu_rag.types import SourceItem

FIXED_CHUNK_SIZE = 512   # characters, identical to the Zwischenbericht prototype
FIXED_OVERLAP = 128
MAX_TOKENS = 480         # content tokens per structure chunk (~512 incl. heading + "passage: ")

_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_BOLD_LINE = re.compile(r"^\*\*(.+?)\*\*\s*$")


def approx_tokens(text: str) -> int:
    return int(len(text.split()) * 1.3) + 1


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


# ---------------------------------------------------------------- fixed

def chunk_fixed(item: SourceItem) -> list[Document]:
    splitter = RecursiveCharacterTextSplitter(chunk_size=FIXED_CHUNK_SIZE, chunk_overlap=FIXED_OVERLAP)
    parts = [p for p in splitter.split_text(item.text) if p.strip()]
    return [make_doc(item, i, p) for i, p in enumerate(parts)]


# ---------------------------------------------------------------- helpers

def _split_words(text: str, max_tokens: int) -> list[str]:
    words = text.split()
    step = max(1, int(max_tokens / 1.3) - 1)
    return [" ".join(words[i:i + step]) for i in range(0, len(words), step)]


def _pack(units: list[str], max_tokens: int, sep: str = "\n\n") -> list[str]:
    """Greedily pack units into groups under max_tokens; oversized units are split by words."""
    groups: list[str] = []
    current: list[str] = []
    size = 0
    for unit in units:
        pieces = _split_words(unit, max_tokens) if approx_tokens(unit) > max_tokens else [unit]
        for piece in pieces:
            t = approx_tokens(piece)
            if current and size + t > max_tokens:
                groups.append(sep.join(current))
                current, size = [], 0
            current.append(piece)
            size += t
    if current:
        groups.append(sep.join(current))
    return groups


# ---------------------------------------------------------------- documents

def _sections(markdown: str) -> list[tuple[list[str], str]]:
    """[(heading stack, body)] in document order; body may be empty."""
    sections: list[tuple[list[str], str]] = []
    stack: list[tuple[int, str]] = []
    body: list[str] = []

    def flush():
        sections.append(([h for _, h in stack], "\n".join(body).strip()))

    for line in markdown.splitlines():
        m = _HEADING.match(line)
        level, title = (len(m.group(1)), m.group(2).strip("* ").strip()) if m else (None, None)
        if level is None:
            b = _BOLD_LINE.match(line.strip())
            if b and len(b.group(1)) < 100:
                level, title = 4, b.group(1).strip()
        if level is None:
            body.append(line)
            continue
        flush()
        body = []
        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, title))
    flush()
    return [(path, text) for path, text in sections if text]


def _chunk_document(item: SourceItem) -> list[Document]:
    docs: list[Document] = []
    for path, body in _sections(item.text):
        heading_path = " > ".join(path)
        prefix = f"{item.title} > {heading_path}" if heading_path else item.title
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
        for part in _pack(paragraphs, MAX_TOKENS):
            docs.append(make_doc(item, len(docs), f"{prefix}\n\n{part}", heading_path))
    return docs


# ---------------------------------------------------------------- mail / chat / tables

def _chunk_blocks(item: SourceItem, header: str, blocks: list[str], label) -> list[Document]:
    """Pack blocks (messages, posts) under the cap; every chunk repeats the header."""
    budget = max(50, MAX_TOKENS - approx_tokens(header))
    units: list[str] = []
    for block in blocks:  # an oversized single message/post is split by words
        units += _split_words(block, budget) if approx_tokens(block) > budget else [block]
    groups: list[list[str]] = []
    current: list[str] = []
    size = 0
    for unit in units:
        t = approx_tokens(unit)
        if current and size + t > budget:
            groups.append(current)
            current, size = [], 0
        current.append(unit)
        size += t
    if current:
        groups.append(current)
    docs: list[Document] = []
    start = 0
    for group in groups:
        end = start + len(group)
        heading = label(start + 1, end) if len(groups) > 1 else ""
        docs.append(make_doc(item, len(docs), header + "\n\n" + "\n\n".join(group), heading))
        start = end
    return docs


def _chunk_mail(item: SourceItem) -> list[Document]:
    parts = re.split(r"\n(?=--- Nachricht \d+ ---)", item.text)
    header, messages = parts[0].strip(), [p.strip() for p in parts[1:]]
    if not messages:
        return _chunk_document(item)
    return _chunk_blocks(item, header, messages, lambda a, b: f"Nachrichten {a}–{b}")


def _chunk_chat(item: SourceItem) -> list[Document]:
    header_lines: list[str] = []
    posts: list[str] = []
    for line in item.text.split("\n"):
        if line.startswith("["):
            posts.append(line)
        elif posts:
            posts[-1] += "\n" + line  # multi-line post continues
        else:
            header_lines.append(line)
    header = "\n".join(l for l in header_lines if l.strip())
    return _chunk_blocks(item, header, posts, lambda a, b: f"Beiträge {a}–{b}")


def _chunk_table(item: SourceItem) -> list[Document]:
    parts = re.split(r"\n(?=## Zeilen )", item.text)
    header, groups = parts[0].strip(), [p.strip() for p in parts[1:]]
    docs = [make_doc(item, 0, f"{item.title}\n\n{header}", "Schema")]
    for group in groups:
        first_line, _, rest = group.partition("\n")
        heading = first_line.removeprefix("## ").strip()
        docs.append(make_doc(item, len(docs), f"{header}\n\n{heading}\n{rest}", heading))
    return docs


def chunk_structure(item: SourceItem) -> list[Document]:
    if not item.text.strip():
        return []
    if item.type == "mail":
        return _chunk_mail(item)
    if item.type == "chat":
        return _chunk_chat(item)
    if item.type in ("csv", "sql"):
        return _chunk_table(item)
    return _chunk_document(item)


def chunk_item(item: SourceItem, mode: Literal["fixed", "structure"]) -> list[Document]:
    if mode == "fixed":
        return chunk_fixed(item)
    if mode == "structure":
        return chunk_structure(item)
    raise ValueError(f"Unknown chunking mode: {mode}")
