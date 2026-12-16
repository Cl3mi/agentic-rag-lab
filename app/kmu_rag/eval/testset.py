"""Evaluation test set: schema, loading and validation."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from kmu_rag.types import ROLES

DEFAULT_PATH = Path(__file__).with_name("testset.yaml")
CATEGORY_MINIMUMS: dict[str, int] = {
    "pdf": 12, "mail_chat": 10, "data": 8, "web": 5, "rbac": 6, "unanswerable": 5, "sync": 4,
}
ROUTES = {"internal", "data", "web", "none"}


@dataclass
class TestItem:
    __test__ = False  # keep pytest from collecting this class

    id: str
    category: str
    question: str
    role: str
    expected_route: str
    expected_sources: list[str]
    reference_answer: str
    answerable: bool
    forbidden_keywords: list[str] = field(default_factory=list)
    scenario: str | None = None
    reference_answer_after: str | None = None


def load_testset(path: Path = DEFAULT_PATH) -> list[TestItem]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    return [TestItem(**entry) for entry in raw]


def _source_exists(source_id: str, data_dir: Path, facts_text: str, sql_tables: set[str]) -> bool:
    kind, _, name = source_id.partition(":")
    if kind == "file":
        return (data_dir / "documents" / name).exists()
    if kind == "csv":
        return (data_dir / "structured" / name).exists()
    if kind == "sql":
        return name in sql_tables
    if kind in ("mail", "chat"):
        return source_id in facts_text
    return False


def validate(
    items: list[TestItem],
    *,
    data_dir: Path,
    facts_text: str,
    scenario_names: set[str],
    sql_tables: set[str],
    check_minimums: bool = True,
) -> list[str]:
    errors: list[str] = []
    for item_id, n in Counter(i.id for i in items).items():
        if n > 1:
            errors.append(f"duplicate id {item_id}")
    for it in items:
        if it.category not in CATEGORY_MINIMUMS:
            errors.append(f"{it.id}: invalid category {it.category!r}")
        if it.role not in ROLES:
            errors.append(f"{it.id}: invalid role {it.role!r}")
        if it.expected_route not in ROUTES:
            errors.append(f"{it.id}: invalid expected_route {it.expected_route!r}")
        if not it.question.strip() or not it.reference_answer.strip():
            errors.append(f"{it.id}: question and reference_answer must be non-empty")
        for sid in it.expected_sources:
            if not _source_exists(sid, data_dir, facts_text, sql_tables):
                errors.append(f"{it.id}: unknown source {sid}")
        if it.answerable and it.expected_route in ("internal", "data") and not it.expected_sources:
            errors.append(f"{it.id}: answerable internal/data items need expected_sources")
        if it.category == "rbac":
            if it.role != "user":
                errors.append(f"{it.id}: rbac items must use role user")
            if not it.forbidden_keywords:
                errors.append(f"{it.id}: rbac items need forbidden_keywords")
            if it.answerable:
                errors.append(f"{it.id}: rbac items must be answerable: false")
        if it.category == "unanswerable" and it.answerable:
            errors.append(f"{it.id}: unanswerable items must be answerable: false")
        if it.category == "sync":
            if it.scenario not in scenario_names:
                errors.append(f"{it.id}: unknown scenario {it.scenario!r}")
            if not it.reference_answer_after:
                errors.append(f"{it.id}: sync items need reference_answer_after")
    if check_minimums:
        counts = Counter(i.category for i in items)
        for cat, minimum in CATEGORY_MINIMUMS.items():
            if counts[cat] < minimum:
                errors.append(f"category {cat}: {counts[cat]} items, need >= {minimum}")
    return errors
