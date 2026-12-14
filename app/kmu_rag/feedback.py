"""User feedback (thumbs up/down + comment) per answer, stored as JSON lines in var/.

Privacy: a row never contains the generate context or source snippets. It does contain
the answer text and the ``role`` it was given to, so readers (e.g. the Feedback page) can
hide manager-session answers from users.
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from kmu_rag.settings import get_settings
from kmu_rag.types import AnswerResult

log = logging.getLogger(__name__)

MAX_COMMENT_LENGTH = 2000
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f-\x9f]+")
_lock = threading.Lock()


def _path() -> Path:
    return get_settings().var_dir / "feedback.jsonl"


def _clean_comment(comment: str) -> str:
    if not isinstance(comment, str):
        raise ValueError("comment must be a string")
    # Newlines/tabs become a space; other control characters (incl. ESC) are dropped.
    comment = re.sub(r"[\r\n\t]+", " ", comment)
    return _CONTROL_CHARS.sub("", comment).strip()[:MAX_COMMENT_LENGTH]


def record(result: AnswerResult, rating: Literal["up", "down"], comment: str = "") -> None:
    if rating not in ("up", "down"):
        raise ValueError(f"rating must be 'up' or 'down', got {rating!r}")
    row = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "answer_id": result.id,
        "question": result.question,
        "role": result.role,
        "preset": result.config_name,
        "route": result.route,
        "runs": result.runs,
        "gave_up": result.gave_up,
        "latency_ms": result.latency_ms,
        "rating": rating,
        "comment": _clean_comment(comment),
        "answer": result.answer,
        "sources": [s.source_id for s in result.sources],
    }
    data = (json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8")
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    # One O_APPEND write per line: atomic across processes for local files; the lock
    # additionally serialises threads (and handles short writes).
    with _lock:
        fd = os.open(path, os.O_RDWR | os.O_APPEND | os.O_CREAT, 0o600)
        try:
            size = os.fstat(fd).st_size
            if size and os.pread(fd, 1, size - 1) != b"\n":  # a crashed write left a partial line
                data = b"\n" + data
            view = memoryview(data)
            while view:
                view = view[os.write(fd, view):]
        finally:
            os.close(fd)


def load() -> list[dict]:
    path = _path()
    if not path.exists():
        return []
    rows: list[dict] = []
    skipped = 0
    text = path.read_text(encoding="utf-8", errors="replace")
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            skipped += 1
            continue
        if (isinstance(row, dict) and row.get("rating") in ("up", "down")
                and isinstance(row.get("role"), str)):
            rows.append(row)
        else:
            skipped += 1
    if skipped:
        log.warning("feedback: skipped %d corrupt line(s) in %s", skipped, path)
    return rows


def stats(rows: list[dict]) -> dict:
    up = sum(r.get("rating") == "up" for r in rows)
    down = sum(r.get("rating") == "down" for r in rows)
    by_route: dict[str, dict[str, int]] = {}
    for r in rows:
        bucket = by_route.setdefault(str(r.get("route") or "unbekannt"), {"up": 0, "down": 0})
        if r.get("rating") in bucket:
            bucket[r["rating"]] += 1
    total = len(rows)
    return {"total": total, "up": up, "down": down,
            "up_share": (up / total) if total else None, "by_route": by_route}
