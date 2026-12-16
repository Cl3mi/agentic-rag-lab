"""SQLite databases: one SourceItem per table (schema + 20-row groups)."""
from __future__ import annotations

import logging
import sqlite3
from pathlib import Path

from kmu_rag.access import AccessPolicy
from kmu_rag.types import SourceItem

log = logging.getLogger(__name__)
ROW_GROUP = 20


def table_items(db_path: Path, policy: AccessPolicy) -> list[SourceItem]:
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        tables = con.execute(
            "SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
        items = []
        for table, ddl in tables:
            cur = con.execute(f'SELECT * FROM "{table}"')
            columns = [c[0] for c in cur.description]
            rows = cur.fetchall()
            parts = [f"Tabelle: {table} (Datenbank {db_path.name})", f"Schema: {ddl}", f"Anzahl Zeilen: {len(rows)}", ""]
            for start in range(0, len(rows), ROW_GROUP):
                group = rows[start:start + ROW_GROUP]
                parts.append(f"## Zeilen {start + 1}–{start + len(group)}")
                parts.append(" | ".join(columns))
                parts.extend(" | ".join("" if v is None else str(v) for v in r) for r in group)
                parts.append("")
            source_id = f"sql:{table}"
            items.append(SourceItem(
                source_id=source_id,
                type="sql",
                title=f"{table} ({db_path.name})",
                text="\n".join(parts).strip(),
                access_roles=policy.roles_for(source_id),
                url=None,
                metadata={"db_path": str(db_path), "table": table, "columns": columns, "n_rows": len(rows)},
            ).with_hash())
        return items
    finally:
        con.close()


class SqliteConnector:
    name = "sqlite"
    prefix = "sql:"

    def __init__(self, structured_dir: Path, policy: AccessPolicy):
        self.dir = Path(structured_dir)
        self.policy = policy
        self.last_ok = True

    def fetch(self) -> list[SourceItem]:
        items = []
        self.last_ok = True
        if not self.dir.exists():  # a missing structured mount must not wipe the "sql:" prefix
            log.warning("Structured dir %s missing - keeping indexed tables", self.dir)
            self.last_ok = False
            return items
        for db in sorted(self.dir.glob("*.db")):
            try:
                items += table_items(db, self.policy)
            except sqlite3.Error as exc:
                # An unreadable db's table ids are unknown, so flag the whole prefix as failed:
                # sync then keeps previously indexed sql: chunks instead of deleting them.
                log.warning("Skipping database %s: %s", db, exc)
                self.last_ok = False
        return items
