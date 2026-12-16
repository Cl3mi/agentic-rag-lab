"""Connector protocol and the default connector set."""
from __future__ import annotations

from typing import Protocol

from kmu_rag.access import AccessPolicy
from kmu_rag.settings import Settings
from kmu_rag.types import SourceItem


class Connector(Protocol):
    name: str
    prefix: str          # source_id prefix this connector owns, e.g. "mail:"
    last_ok: bool        # False after a failed fetch (sync then keeps old chunks)
    # optional: failed_ids: list[str] - sources seen but unreadable (sync keeps their old chunks)

    def fetch(self) -> list[SourceItem]: ...


def default_connectors(settings: Settings, policy: AccessPolicy) -> list[Connector]:
    from kmu_rag.connectors.csv import CsvConnector
    from kmu_rag.connectors.files import FileConnector
    from kmu_rag.connectors.imap import ImapConnector
    from kmu_rag.connectors.mattermost import MattermostConnector
    from kmu_rag.connectors.sqlite import SqliteConnector

    data = settings.data_dir
    return [
        FileConnector(data / "documents", data / "uploads", policy),
        CsvConnector(data / "structured", data / "uploads", policy),
        SqliteConnector(data / "structured", policy),
        ImapConnector(settings, policy),
        MattermostConnector(settings, policy),
    ]
