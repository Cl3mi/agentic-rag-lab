"""User uploads: store file in data/uploads, remember chosen roles in var/uploads.json."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from kmu_rag.access import AccessPolicy
from kmu_rag.connectors.csv import csv_item
from kmu_rag.connectors.files import file_item
from kmu_rag.settings import get_settings
from kmu_rag.types import ROLES, SourceItem

ALLOWED_SUFFIXES = {".pdf", ".txt", ".md", ".docx", ".csv"}
MAX_UPLOAD_BYTES = 50 * 1024 * 1024


def _overrides_path() -> Path:
    return get_settings().var_dir / "uploads.json"


def _read_overrides() -> dict[str, list[str]]:
    path = _overrides_path()
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _write_overrides(data: dict[str, list[str]]) -> None:
    path = _overrides_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def _source_id(name: str) -> str:
    return f"csv:{name}" if name.lower().endswith(".csv") else f"file:{name}"


def save_upload(name: str, data: bytes, roles: list[str]) -> SourceItem:
    s = get_settings()
    clean = Path(name.replace("\\", "/")).name
    suffix = Path(clean).suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise ValueError(f"Dateityp {suffix or '(keiner)'} nicht unterstützt. Erlaubt: {', '.join(sorted(ALLOWED_SUFFIXES))}")
    if not roles or any(r not in ROLES for r in roles):
        raise ValueError(f"Bitte mindestens eine gültige Rolle wählen ({', '.join(ROLES)}).")
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("Datei ist größer als 50 MB.")
    for existing in (s.data_dir / "documents" / clean, s.data_dir / "structured" / clean):
        if existing.exists():
            raise ValueError(f"Eine Quelle mit dem Namen {clean} existiert bereits.")
    path = s.data_dir / "uploads" / clean
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    overrides = _read_overrides()
    overrides[_source_id(clean)] = sorted(set(roles), key=ROLES.index)
    _write_overrides(overrides)
    policy = AccessPolicy.load()
    return csv_item(path, policy, True) if suffix == ".csv" else file_item(path, policy, True)


def list_uploads() -> list[dict]:
    directory = get_settings().data_dir / "uploads"
    overrides = _read_overrides()
    result = []
    for path in sorted(directory.iterdir()) if directory.exists() else []:
        if not path.is_file() or path.suffix.lower() not in ALLOWED_SUFFIXES:
            continue
        sid = _source_id(path.name)
        result.append({"name": path.name, "source_id": sid, "roles": overrides.get(sid, list(ROLES)),
                       "size": path.stat().st_size,
                       "modified": datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds")})
    return result


def delete_upload(name: str) -> bool:
    clean = Path(name.replace("\\", "/")).name
    path = get_settings().data_dir / "uploads" / clean
    overrides = _read_overrides()
    removed_override = overrides.pop(_source_id(clean), None) is not None
    _write_overrides(overrides)
    if path.exists():
        path.unlink()
        return True
    return removed_override
