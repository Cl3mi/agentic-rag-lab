"""Documents from data/documents and data/uploads (PDF, TXT, MD, DOCX)."""
from __future__ import annotations

import logging
from pathlib import Path

from kmu_rag.access import AccessPolicy
from kmu_rag.types import SourceItem

log = logging.getLogger(__name__)
SUFFIXES = {".pdf": "pdf", ".txt": "text", ".md": "text", ".docx": "text"}


def read_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        import pymupdf4llm

        return pymupdf4llm.to_markdown(str(path), show_progress=False)
    if suffix == ".docx":
        from docx import Document

        return "\n\n".join(p.text for p in Document(str(path)).paragraphs if p.text.strip())
    return path.read_text(encoding="utf-8", errors="replace")


def file_item(path: Path, policy: AccessPolicy, uploaded: bool) -> SourceItem:
    source_id = f"file:{path.name}"
    return SourceItem(
        source_id=source_id,
        type=SUFFIXES[path.suffix.lower()],
        title=path.stem,
        text=read_text(path),
        access_roles=policy.roles_for(source_id, uploaded),
        url=None,
        metadata={"path": str(path), "uploaded": uploaded},
    ).with_hash()


class FileConnector:
    name = "files"
    prefix = "file:"

    def __init__(self, documents_dir: Path, uploads_dir: Path, policy: AccessPolicy):
        self.dirs = [(Path(documents_dir), False), (Path(uploads_dir), True)]
        self.policy = policy
        self.last_ok = True
        self.failed_ids: list[str] = []  # present but unreadable this run -> sync keeps their old chunks

    def fetch(self) -> list[SourceItem]:
        items: list[SourceItem] = []
        seen: set[str] = set()
        self.failed_ids = []
        ok = True
        for directory, uploaded in self.dirs:
            if not directory.exists():
                if not uploaded:  # a missing documents mount must not wipe the "file:" prefix
                    ok = False
                continue
            for path in sorted(directory.iterdir()):
                if not path.is_file() or path.suffix.lower() not in SUFFIXES:
                    continue
                if path.name in seen:
                    log.warning("Upload %s has the same name as a document - ignoring the upload", path)
                    continue
                seen.add(path.name)
                try:
                    items.append(file_item(path, self.policy, uploaded))
                except Exception as exc:  # one broken file must not stop the sync
                    log.warning("Skipping %s: %s", path, exc)
                    self.failed_ids.append(f"file:{path.name}")
        self.last_ok = ok
        return items
