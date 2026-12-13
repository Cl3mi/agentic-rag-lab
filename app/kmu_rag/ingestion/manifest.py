"""Manifest: which source version is indexed with which chunk ids."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from kmu_rag.types import SourceItem


@dataclass
class SyncDiff:
    new: list[SourceItem] = field(default_factory=list)
    changed: list[SourceItem] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)


class Manifest:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.entries: dict[str, dict] = (
            json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}
        )

    def diff(self, items: list[SourceItem], keep_prefixes: Iterable[str] = ()) -> SyncDiff:
        keep = tuple(keep_prefixes)
        result = SyncDiff()
        seen = set()
        for item in items:
            seen.add(item.source_id)
            entry = self.entries.get(item.source_id)
            if entry is None:
                result.new.append(item)
            elif entry["content_hash"] != item.content_hash:
                result.changed.append(item)
        result.removed = sorted(
            sid for sid in self.entries if sid not in seen and not (keep and sid.startswith(keep))
        )
        return result

    def record(self, item: SourceItem, chunk_ids: list[str]) -> None:
        self.entries[item.source_id] = {
            "content_hash": item.content_hash,
            "chunk_ids": list(chunk_ids),
            "access_roles": list(item.access_roles),
            "title": item.title,
            "type": item.type,
            "indexed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }

    def forget(self, source_id: str) -> None:
        self.entries.pop(source_id, None)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.entries, indent=2, ensure_ascii=False), encoding="utf-8")
