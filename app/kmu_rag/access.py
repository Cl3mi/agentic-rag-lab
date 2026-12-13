"""Metadata-based RBAC: which roles may see which source."""
from __future__ import annotations

import fnmatch
import json
import logging
import os
import tempfile
import threading
from pathlib import Path

import yaml

from kmu_rag.settings import get_settings
from kmu_rag.types import ROLES

log = logging.getLogger(__name__)


def _as_list(value) -> list[str]:
    return [value] if isinstance(value, str) else list(value)


# Serialises every read-modify-write of var/uploads.json (and upload file changes) in this process.
UPLOADS_LOCK = threading.RLock()


def overrides_path() -> Path:
    return get_settings().var_dir / "uploads.json"


def read_overrides() -> tuple[dict[str, list[str]], bool]:
    """Returns (overrides, corrupt). A torn/garbled file yields ({}, True) so callers can fail closed."""
    path = overrides_path()
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}, False
    except OSError as exc:
        log.warning("uploads.json unreadable (%s) - uploads are treated as manager-only", exc)
        return {}, True
    try:
        data = json.loads(raw)
        if not isinstance(data, dict) or not all(
            isinstance(k, str) and isinstance(v, list) and all(isinstance(r, str) for r in v)
            for k, v in data.items()
        ):
            raise ValueError("unexpected structure")
    except ValueError as exc:
        log.warning("uploads.json is corrupt (%s) - uploads are treated as manager-only", exc)
        return {}, True
    return data, False


def write_overrides(data: dict[str, list[str]]) -> None:
    """Atomic write: temp file in the same directory, then os.replace."""
    path = overrides_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".uploads.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


class AccessPolicy:
    def __init__(
        self,
        default: list[str] | None = None,
        rules: list[tuple[str, list[str]]] | None = None,
        overrides: dict[str, list[str]] | None = None,
        overrides_corrupt: bool = False,
    ):
        self.default = list(ROLES if default is None else default)
        self.rules = list(rules or [])
        self.overrides = dict(overrides or {})
        self.overrides_corrupt = overrides_corrupt

    @classmethod
    def load(cls, path: Path | None = None) -> "AccessPolicy":
        s = get_settings()
        path = Path(path or s.sources_yaml)
        if path.exists():
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        else:
            log.warning("sources.yaml not found at %s - every role may see every source", path)
            data = {}
        data = data or {}
        rules = [(r["match"], _as_list(r["roles"])) for r in data.get("rules", [])]
        overrides, corrupt = read_overrides()
        default = data.get("default")
        return cls(None if default is None else _as_list(default), rules, overrides, corrupt)

    def _rule_roles(self, source_id: str) -> list[str]:
        for pattern, roles in self.rules:
            if fnmatch.fnmatchcase(source_id, pattern):
                return list(roles)
        return list(self.default)

    def roles_for(self, source_id: str, uploaded: bool = False) -> list[str]:
        """Roles allowed to see `source_id`.

        The sources.yaml rule (or default) is the ceiling. A per-upload override only applies to
        real uploads (`uploaded=True`) and can only narrow that ceiling (intersection); if
        var/uploads.json is corrupt, uploads fall back to manager-only (fail closed).
        """
        allowed = self._rule_roles(source_id)
        if not uploaded:
            return allowed
        if self.overrides_corrupt:
            chosen = ["manager"]
        elif source_id in self.overrides:
            chosen = self.overrides[source_id]
        else:
            return allowed
        return [r for r in ROLES if r in allowed and r in chosen]

    def allows(self, role: str, source_id: str, uploaded: bool = False) -> bool:
        return role in self.roles_for(source_id, uploaded)
