"""CSV files: schema + 20-row groups as text (raw file stays available for data analysis)."""
from __future__ import annotations

import csv as csvlib
import logging
from pathlib import Path

from kmu_rag.access import AccessPolicy
from kmu_rag.types import SourceItem

log = logging.getLogger(__name__)
ROW_GROUP = 20


def csv_item(path: Path, policy: AccessPolicy, uploaded: bool) -> SourceItem:
    with path.open(encoding="utf-8", errors="replace", newline="") as f:
        reader = list(csvlib.reader(f))
    header, rows = (reader[0], reader[1:]) if reader else ([], [])
    header_line = ",".join(header)
    parts = [f"Tabelle: {path.name}", f"Spalten: {', '.join(header)}", f"Anzahl Zeilen: {len(rows)}", ""]
    for start in range(0, len(rows), ROW_GROUP):
        group = rows[start:start + ROW_GROUP]
        parts.append(f"## Zeilen {start + 1}–{start + len(group)}")
        parts.append(header_line)
        parts.extend(",".join(r) for r in group)
        parts.append("")
    source_id = f"csv:{path.name}"
    return SourceItem(
        source_id=source_id,
        type="csv",
        title=path.stem,
        text="\n".join(parts).strip(),
        access_roles=policy.roles_for(source_id, uploaded),
        url=None,
        metadata={"path": str(path), "columns": header, "n_rows": len(rows), "uploaded": uploaded},
    ).with_hash()


class CsvConnector:
    name = "csv"
    prefix = "csv:"

    def __init__(self, structured_dir: Path, uploads_dir: Path, policy: AccessPolicy):
        self.dirs = [(Path(structured_dir), False), (Path(uploads_dir), True)]
        self.policy = policy
        self.last_ok = True
        self.failed_ids: list[str] = []  # present but unreadable this run -> sync keeps their old chunks

    def fetch(self) -> list[SourceItem]:
        items = []
        self.failed_ids = []
        seen: set[str] = set()
        ok = True
        for directory, uploaded in self.dirs:
            if not directory.exists():
                if not uploaded:  # a missing structured mount must not wipe the "csv:" prefix
                    ok = False
                continue
            for path in sorted(directory.glob("*.csv")):
                if path.name in seen:
                    log.warning("Upload %s has the same name as a structured CSV - ignoring the upload", path)
                    continue
                seen.add(path.name)
                try:
                    items.append(csv_item(path, self.policy, uploaded))
                except Exception as exc:
                    log.warning("Skipping %s: %s", path, exc)
                    self.failed_ids.append(f"csv:{path.name}")
        self.last_ok = ok
        return items
