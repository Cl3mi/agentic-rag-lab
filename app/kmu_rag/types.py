"""Shared data types (see 00-index.md 'Shared contracts')."""
from __future__ import annotations

import dataclasses
import hashlib
from dataclasses import dataclass, field
from typing import Literal

ROLES: tuple[str, ...] = ("manager", "user")
SourceType = Literal["pdf", "text", "csv", "sql", "mail", "chat", "web"]


@dataclass
class SourceItem:
    source_id: str
    type: SourceType
    title: str
    text: str
    access_roles: list[str]
    url: str | None = None
    metadata: dict = field(default_factory=dict)
    content_hash: str = ""

    def with_hash(self) -> "SourceItem":
        payload = self.text + "|" + ",".join(sorted(self.access_roles))
        self.content_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        return self


@dataclass
class Step:
    name: str
    detail: str
    data: dict = field(default_factory=dict)
    ms: int = 0


@dataclass
class Source:
    index: int
    source_id: str
    type: SourceType
    title: str
    url: str | None
    snippet: str
    access_roles: list[str]
    entities: dict[str, list[str]] = field(default_factory=dict)
    score: float | None = None


@dataclass
class AnswerResult:
    id: str
    question: str
    role: str
    config_name: str
    answer: str
    route: Literal["internal", "data", "web", "none"]
    route_reason: str
    sources: list[Source]
    steps: list[Step]
    runs: int
    gave_up: bool
    latency_ms: int
    fallback_from: str | None = None  # "finetuned" when S1/S2 ran on base embeddings (M4)

    def to_dict(self) -> dict:
        return dataclasses.asdict(self)
