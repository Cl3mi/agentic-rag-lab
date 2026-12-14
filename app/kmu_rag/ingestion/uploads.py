"""User uploads: store file in data/uploads, remember chosen roles in var/uploads.json."""
from __future__ import annotations

import logging
import os
import shutil
import tempfile
from datetime import datetime
from pathlib import Path

from kmu_rag.access import UPLOADS_LOCK, AccessPolicy, read_overrides, write_overrides
from kmu_rag.connectors.csv import csv_item
from kmu_rag.connectors.files import file_item
from kmu_rag.settings import get_settings
from kmu_rag.types import ROLES, SourceItem

ALLOWED_SUFFIXES = {".pdf", ".txt", ".md", ".docx", ".csv"}
MAX_UPLOAD_BYTES = 50 * 1024 * 1024
log = logging.getLogger(__name__)


def _source_id(name: str) -> str:
    return f"csv:{name}" if name.lower().endswith(".csv") else f"file:{name}"


def _clean_name(name: str) -> str:
    if "\0" in name:
        raise ValueError("Ungültiger Dateiname.")
    clean = Path(name.replace("\\", "/")).name
    if clean in ("", ".", ".."):
        raise ValueError("Ungültiger Dateiname.")
    return clean


def _file_for_source_id(source_id: str) -> str:
    return source_id.split(":", 1)[1]


def save_upload(name: str, data: bytes, roles: list[str], role: str = "user") -> SourceItem:
    """Validate, parse and store an upload; returns the SourceItem with its *effective* roles.

    The chosen roles can only narrow what sources.yaml allows (see AccessPolicy.roles_for), so
    `item.access_roles` may be narrower than `roles`. Re-uploading an existing upload name
    overwrites it, but only for ``role == "manager"`` (anything else, including the default, is
    treated as a non-manager and gets a ValueError); `item.metadata["replaced"]` tells the UI.
    Nothing is persisted if the file cannot be parsed. The override is written before the file
    becomes visible, so a concurrent sync never sees a file without its roles.
    """
    s = get_settings()
    clean = _clean_name(name)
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
    chosen = sorted(set(roles), key=ROLES.index)
    source_id = _source_id(clean)
    policy = AccessPolicy.load()
    if policy.overrides_corrupt:
        raise ValueError("Die Upload-Berechtigungen (var/uploads.json) sind beschädigt. Bitte Administrator informieren.")
    policy.overrides[source_id] = chosen

    uploads = s.data_dir / "uploads"
    uploads.mkdir(parents=True, exist_ok=True)
    target = uploads / clean
    staging = Path(tempfile.mkdtemp(dir=uploads, prefix=".incoming-"))  # never matches a connector glob/suffix
    try:
        tmp = staging / clean
        tmp.write_bytes(data)
        try:
            item = csv_item(tmp, policy, True) if suffix == ".csv" else file_item(tmp, policy, True)
        except Exception as exc:
            log.warning("Upload %s could not be parsed: %s", clean, exc)
            raise ValueError(f"Die Datei {clean} konnte nicht gelesen werden ({type(exc).__name__}). "
                             "Ist sie beschädigt oder im falschen Format?") from exc
        with UPLOADS_LOCK:
            if target.is_symlink():
                raise ValueError(f"{clean} ist eine Verknüpfung (Symlink) und wird nicht überschrieben.")
            if target.is_dir():
                raise ValueError(f"{clean} ist ein Verzeichnis und kann nicht überschrieben werden.")
            replaced = target.exists()
            if replaced and role != "manager":
                raise ValueError(f"Eine Quelle mit dem Namen {clean} existiert bereits.")
            overrides, _ = read_overrides()
            previous = overrides.get(source_id)
            overrides[source_id] = chosen
            write_overrides(overrides)  # roles first ...
            try:
                os.replace(tmp, target)  # ... then the file appears atomically
            except BaseException:
                if previous is None:
                    overrides.pop(source_id, None)
                else:
                    overrides[source_id] = previous
                write_overrides(overrides)
                raise
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    item.metadata["path"] = str(target)
    item.metadata["replaced"] = replaced
    return item


def prune_overrides() -> int:
    """Drop override entries whose upload file no longer exists. Returns how many were removed."""
    directory = get_settings().data_dir / "uploads"
    with UPLOADS_LOCK:
        overrides, corrupt = read_overrides()
        if corrupt:
            return 0
        orphans = [sid for sid in overrides if not (directory / _file_for_source_id(sid)).is_file()]
        if orphans:
            for sid in orphans:
                del overrides[sid]
            write_overrides(overrides)
        return len(orphans)


def list_uploads() -> list[dict]:
    directory = get_settings().data_dir / "uploads"
    prune_overrides()
    overrides, corrupt = read_overrides()
    result = []
    for path in sorted(directory.iterdir()) if directory.exists() else []:
        if not path.is_file() or path.suffix.lower() not in ALLOWED_SUFFIXES:
            continue
        sid = _source_id(path.name)
        roles = ["manager"] if corrupt else overrides.get(sid, list(ROLES))
        result.append({"name": path.name, "source_id": sid, "roles": roles,
                       "size": path.stat().st_size,
                       "modified": datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds")})
    return result


def delete_upload(name: str, role: str = "user") -> bool:
    """Remove an upload and its override. Returns False if there was nothing to delete.

    Only ``role == "manager"`` may delete; any other value (default included) raises PermissionError.
    """
    if role != "manager":
        raise PermissionError("Nur Manager:innen dürfen Uploads löschen.")
    clean = _clean_name(name)
    path = get_settings().data_dir / "uploads" / clean
    with UPLOADS_LOCK:
        removed_file = False
        if path.is_symlink() or path.is_file():  # directories are never touched
            path.unlink()  # file first: an override without a file is harmless, the reverse is not
            removed_file = True
        overrides, corrupt = read_overrides()
        removed_override = False
        if not corrupt:
            removed_override = overrides.pop(_source_id(clean), None) is not None
            if removed_override:
                write_overrides(overrides)
        return removed_file or removed_override
