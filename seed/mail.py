"""Seed the GreenMail mailbox via IMAP APPEND (folders, dates and threading headers preserved)."""
from __future__ import annotations

import imaplib
import json
import logging
import time
from datetime import datetime
from email.message import EmailMessage
from email.utils import format_datetime
from pathlib import Path

from kmu_rag.settings import Settings

log = logging.getLogger(__name__)
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "mail"
DOMAIN = "electric-inc.local"


def message_id(thread_id: str, index: int) -> str:
    return f"<{thread_id}@{DOMAIN}>" if index == 0 else f"<{thread_id}.{index + 1}@{DOMAIN}>"


def build_mime(thread: dict, index: int) -> EmailMessage:
    tid, m = thread["thread_id"], thread["messages"][index]
    msg = EmailMessage()
    msg["Message-ID"] = message_id(tid, index)
    msg["Subject"] = thread["subject"] if index == 0 else f"Re: {thread['subject']}"
    msg["From"] = m["from"]
    msg["To"] = ", ".join(m["to"])
    msg["Date"] = format_datetime(datetime.fromisoformat(m["date"]))
    if index > 0:
        msg["In-Reply-To"] = message_id(tid, index - 1)
        msg["References"] = " ".join(message_id(tid, j) for j in range(index))
    msg.set_content(m["body"])
    return msg


def load_fixtures() -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(FIXTURES.glob("*.json"))]


def connect(settings: Settings, attempts: int = 30) -> imaplib.IMAP4:
    for attempt in range(attempts):
        try:
            conn = imaplib.IMAP4(settings.imap_host, settings.imap_port)
            conn.login(settings.imap_user, settings.imap_password)
            return conn
        except (OSError, imaplib.IMAP4.error) as exc:
            log.info("Waiting for IMAP (%s/%s): %s", attempt + 1, attempts, exc)
            time.sleep(2)
    raise RuntimeError(f"IMAP server {settings.imap_host}:{settings.imap_port} not reachable")


def _exists(conn: imaplib.IMAP4, mid: str) -> bool:
    typ, data = conn.uid("search", None, "HEADER", "Message-ID", mid)
    return typ == "OK" and bool(data and data[0])


def append_message(conn: imaplib.IMAP4, folder: str, msg: EmailMessage, date_iso: str) -> bool:
    """Append unless a message with the same Message-ID exists. Returns True if appended."""
    conn.select(f'"{folder}"')
    if _exists(conn, msg["Message-ID"]):
        return False
    internal = imaplib.Time2Internaldate(datetime.fromisoformat(date_iso).timestamp())
    conn.append(f'"{folder}"', "(\\Seen)", internal, msg.as_bytes())
    return True


def delete_message(conn: imaplib.IMAP4, folder: str, mid: str) -> int:
    conn.select(f'"{folder}"')
    typ, data = conn.uid("search", None, "HEADER", "Message-ID", mid)
    uids = (data[0] or b"").split() if data else []
    for uid in uids:
        conn.uid("store", uid, "+FLAGS", "(\\Deleted)")
    conn.expunge()
    return len(uids)


def seed_mail(settings: Settings, reset: bool = False) -> int:
    conn = connect(settings)
    appended = 0
    try:
        for fixture in load_fixtures():
            folder = fixture["folder"]
            if folder != "INBOX":
                conn.create(f'"{folder}"')  # error if it exists - harmless
            if reset:
                conn.select(f'"{folder}"')
                typ, data = conn.uid("search", None, "ALL")
                for uid in (data[0] or b"").split():
                    conn.uid("store", uid, "+FLAGS", "(\\Deleted)")
                conn.expunge()
            for thread in fixture["threads"]:
                for i, m in enumerate(thread["messages"]):
                    appended += append_message(conn, folder, build_mime(thread, i), m["date"])
    finally:
        conn.logout()
    return appended
