"""Synthetic training pairs: parsing LLM output, document-level split, JSONL io."""

from __future__ import annotations

import json
import random
import re
from dataclasses import asdict, dataclass
from pathlib import Path

MAX_QUESTIONS = 3
_MIN_LEN, _MAX_LEN = 8, 300
_QUESTION_LINE = re.compile(r"^\s*(?:[-*•]|\d+[.)])?\s*(.+\?)\s*$")


@dataclass(frozen=True)
class Pair:
    question: str
    passage: str
    chunk_id: str
    source_id: str


def _clean(candidates: list) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for c in candidates:
        if not isinstance(c, str):
            continue
        q = c.strip()
        if not (_MIN_LEN <= len(q) <= _MAX_LEN):
            continue
        key = q.casefold()
        if key in seen:
            continue
        seen.add(key)
        out.append(q)
    return out[:MAX_QUESTIONS]


def _from_json(value) -> list | None:
    if isinstance(value, dict):
        value = value.get("questions")
    return value if isinstance(value, list) else None


def parse_questions(raw: str) -> list[str]:
    """Extract up to 3 questions from an LLM response; never raises."""
    if not raw or not raw.strip():
        return []
    try:
        found = _from_json(json.loads(raw))
        if found is not None:
            return _clean(found)
    except json.JSONDecodeError:
        pass
    for pattern in (r"\{.*\}", r"\[.*\]"):
        m = re.search(pattern, raw, flags=re.DOTALL)
        if m:
            try:
                found = _from_json(json.loads(m.group(0)))
                if found is not None:
                    return _clean(found)
            except json.JSONDecodeError:
                continue
    lines = [m.group(1) for line in raw.splitlines() if (m := _QUESTION_LINE.match(line))]
    return _clean(lines)


def split_by_document(pairs: list[Pair], test_ratio: float = 0.2, seed: int = 42) -> tuple[list[Pair], list[Pair]]:
    """Split so that all pairs of one source document land on the same side."""
    docs = sorted({p.source_id for p in pairs})
    rng = random.Random(seed)
    rng.shuffle(docs)
    n_test = max(1, round(len(docs) * test_ratio)) if len(docs) > 1 else 0
    test_docs = set(docs[:n_test])
    train = [p for p in pairs if p.source_id not in test_docs]
    test = [p for p in pairs if p.source_id in test_docs]
    return train, test


def write_jsonl(path: Path, pairs: list[Pair]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for p in pairs:
            f.write(json.dumps(asdict(p), ensure_ascii=False) + "\n")


def append_jsonl(path: Path, pairs: list[Pair]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        for p in pairs:
            f.write(json.dumps(asdict(p), ensure_ascii=False) + "\n")


def read_jsonl(path: Path) -> list[Pair]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return [Pair(**json.loads(line)) for line in f if line.strip()]
