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


_WORD_FACTOR = 1.6   # tokens per whitespace word
_CHARS_PER_TOKEN = 3.5
_TABLE_CHARS_PER_TOKEN = 2.0  # measured 2.1-2.6 chars/token on numeric CSV/SQL rows (e5 tokenizer)


def approx_tokens(text: str, chars_per_token: float = _CHARS_PER_TOKEN) -> int:
    """Deterministic, deliberately conservative token estimate (no tokenizer download).

    Measured with the multilingual-e5 tokenizer: German prose is ~1.4-1.5 real tokens per
    whitespace word, so 1.6 over-counts on purpose; comma/pipe-separated numeric rows are one
    "word" but many tokens, hence the character-based lower bound (len/3.5).
    """
    return max(int(len(text.split()) * _WORD_FACTOR) + 1, int(len(text) / chars_per_token) + 1)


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

def _split_words(text: str, max_tokens: int, cpt: float = _CHARS_PER_TOKEN) -> list[str]:
    """Split text into pieces of <= max_tokens (approx), keeping the original whitespace/newlines.

    A single token longer than the budget is hard-split by characters.
    """
    max_chars = max(1, int(max_tokens * cpt) - 1)
    pieces: list[str] = []
    current: list[str] = []
    words = chars = 0

    def cost(w: int, c: int) -> int:
        return max(int(w * _WORD_FACTOR) + 1, int(c / cpt) + 1)

    def flush():
        nonlocal current, words, chars
        if current:
            piece = "".join(current).strip()
            if piece:
                pieces.append(piece)
        current, words, chars = [], 0, 0

    for tok in re.findall(r"\S+\s*", text):
        if len(tok.rstrip()) > max_chars:  # unavoidable hard split of one giant token
            flush()
            body = tok.rstrip()
            pieces.extend(body[i:i + max_chars] for i in range(0, len(body), max_chars))
            continue
        if current and cost(words + 1, chars + len(tok)) > max_tokens:
            flush()
        current.append(tok)
        words += 1
        chars += len(tok)
    flush()
    return pieces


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

_NUMBERED = re.compile(r"^(\d+(?:\.\d+)*)\.?\s")


def _number_depth(title: str) -> int | None:
    """'1.' -> 1, '1.1 x' -> 2, '1.1.2 x' -> 3; None when the title is not numbered."""
    m = _NUMBERED.match(title)
    return m.group(1).count(".") + 1 if m else None


def _sections(markdown: str) -> list[tuple[list[str], str]]:
    """[(heading stack, body)] in document order; body may be empty.

    pymupdf4llm emits every heading as H1, so numbered titles ('1.', '1.1') get their depth from
    the numbering; a parent with an empty body still stays on the stack for its children.
    """
    sections: list[tuple[list[str], str]] = []
    stack: list[tuple[int, int | None, str]] = []  # (markdown level, number depth, title)
    body: list[str] = []

    def flush():
        sections.append(([h for _, _, h in stack], "\n".join(body).strip()))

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
        depth = _number_depth(title)
        while stack:
            top_level, top_depth, _ = stack[-1]
            if depth is not None and top_depth is not None:
                pop = top_depth >= depth
            else:
                pop = top_level >= level
            if not pop:
                break
            stack.pop()
        stack.append((level, depth, title))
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

MAX_HEADER_TOKENS = 120        # mail/chat header repeated in every chunk
MAX_TABLE_HEADER_TOKENS = MAX_TOKENS // 3


def _cap_header(header: str, max_tokens: int, cpt: float = _CHARS_PER_TOKEN) -> str:
    """Truncate a repeated header to the budget, keeping whole leading lines (Betreff, first participants)."""
    if approx_tokens(header, cpt) <= max_tokens:
        return header
    kept: list[str] = []
    for line in header.splitlines():
        if approx_tokens("\n".join(kept + [line]), cpt) > max_tokens:
            if not kept:  # first line alone is too long: cut it by words
                kept = _split_words(line, max_tokens - 1, cpt)[:1]
            break
        kept.append(line)
    return "\n".join(kept) + " …"


def _chunk_blocks(item: SourceItem, header: str, blocks: list[str], label) -> list[Document]:
    """Pack blocks (messages, posts) under the cap; every chunk repeats the (capped) header."""
    header = _cap_header(header, MAX_HEADER_TOKENS)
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
    if not posts:
        return _chunk_document(item)
    return _chunk_blocks(item, header, posts, lambda a, b: f"Beiträge {a}–{b}")


_ROWS_LABEL = re.compile(r"Zeilen (\d+)–(\d+)")


def _chunk_table(item: SourceItem) -> list[Document]:
    _T = _TABLE_CHARS_PER_TOKEN
    parts = re.split(r"\n(?=## Zeilen )", item.text)
    header = _cap_header(parts[0].strip(), MAX_TABLE_HEADER_TOKENS, _T)
    groups = [p.strip() for p in parts[1:]]
    docs = [make_doc(item, 0, f"{item.title}\n\n{header}", "Schema")]
    for group in groups:
        first_line, _, rest = group.partition("\n")
        heading = first_line.removeprefix("## ").strip()
        colheader, _, rows_text = rest.partition("\n")
        colheader = _cap_header(colheader, MAX_TABLE_HEADER_TOKENS, _T)
        rows = rows_text.splitlines() if rows_text else []
        m = _ROWS_LABEL.fullmatch(heading)
        first_row = int(m.group(1)) if m else 1
        fixed = approx_tokens(f"{header}\n\n{heading}\n{colheader}", _T) + 4
        budget = max(40, MAX_TOKENS - fixed)
        if not m or approx_tokens(rows_text, _T) <= budget or not rows:
            docs.append(make_doc(item, len(docs), f"{header}\n\n{heading}\n{colheader}\n{rows_text}".rstrip(), heading))
            continue
        # over budget: split into row subgroups, one label per subgroup, a huge row is hard-split
        subgroups: list[tuple[int, int, list[str]]] = []
        cur: list[str] = []
        cur_start = first_row
        for i, row in enumerate(rows):
            n = first_row + i
            pieces = _split_words(row, budget, _T) if approx_tokens(row, _T) > budget else [row]
            for piece in pieces:
                if cur and approx_tokens("\n".join(cur + [piece]), _T) > budget:
                    subgroups.append((cur_start, cur_last, cur))
                    cur, cur_start = [], n
                cur.append(piece)
                cur_last = n
        if cur:
            subgroups.append((cur_start, cur_last, cur))
        for a, b, lines in subgroups:
            label = f"Zeilen {a}–{b}" if a != b else f"Zeile {a}"
            docs.append(make_doc(item, len(docs), f"{header}\n\n{label}\n{colheader}\n" + "\n".join(lines), label))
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
