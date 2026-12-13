"""Metadata-based RBAC: which roles may see which source."""
from __future__ import annotations

import fnmatch
import json
from pathlib import Path

import yaml

from kmu_rag.settings import get_settings
from kmu_rag.types import ROLES


class AccessPolicy:
    def __init__(
        self,
        default: list[str] | None = None,
        rules: list[tuple[str, list[str]]] | None = None,
        overrides: dict[str, list[str]] | None = None,
    ):
        self.default = list(default or ROLES)
        self.rules = list(rules or [])
        self.overrides = dict(overrides or {})

    @classmethod
    def load(cls, path: Path | None = None) -> "AccessPolicy":
        s = get_settings()
        path = Path(path or s.sources_yaml)
        data = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}
        data = data or {}
        rules = [(r["match"], list(r["roles"])) for r in data.get("rules", [])]
        overrides_path = s.var_dir / "uploads.json"
        overrides = json.loads(overrides_path.read_text(encoding="utf-8")) if overrides_path.exists() else {}
        return cls(data.get("default"), rules, overrides)

    def roles_for(self, source_id: str) -> list[str]:
        if source_id in self.overrides:
            return list(self.overrides[source_id])
        for pattern, roles in self.rules:
            if fnmatch.fnmatchcase(source_id, pattern):
                return list(roles)
        return list(self.default)

    def allows(self, role: str, source_id: str) -> bool:
        return role in self.roles_for(source_id)
