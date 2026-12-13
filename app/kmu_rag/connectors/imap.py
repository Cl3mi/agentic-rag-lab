"""IMAP mail connector (GreenMail locally, any IMAP server in a company)."""
from __future__ import annotations

import email
import email.policy
import imaplib
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from email.utils import parsedate_to_datetime

from kmu_rag.access import AccessPolicy
from kmu_rag.settings import Settings
from kmu_rag.types import SourceItem

log = logging.getLogger(__name__)
IMAP_TIMEOUT = 10
_LIST_RE = re.compile(r'\((?P<flags>[^)]*)\) "(?P<delim>[^"]*)" (?P<name>.+)')


@dataclass
class ParsedMail:
    uid: str
    folder: str
    message_id: str
    in_reply_to: str | None
    references: list[str] = field(default_factory=list)
    subject: str = ""
    sender: str = ""
    to: str = ""
    date: datetime | None = None
    body: str = ""


def _clean_body(text: str) -> str:
    lines = [ln for ln in text.replace("\r\n", "\n").split("\n") if not ln.lstrip().startswith(">")]
    return "\n".join(lines).strip()


def _strip_html(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def parse_message(raw: bytes, uid: str, folder: str) -> ParsedMail:
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    part = msg.get_body(preferencelist=("plain", "html"))
    content = part.get_content() if part is not None else ""
    if part is not None and part.get_content_type() == "text/html":
        content = _strip_html(content)
    try:
        date = parsedate_to_datetime(msg["Date"]) if msg["Date"] else None
    except (TypeError, ValueError):
        date = None
    return ParsedMail(
        uid=str(uid),
        folder=folder,
        message_id=str(msg["Message-ID"] or f"<uid-{uid}@{folder}>").strip(),
        in_reply_to=str(msg["In-Reply-To"]).strip() if msg["In-Reply-To"] else None,
        references=str(msg["References"]).split() if msg["References"] else [],
        subject=str(msg["Subject"] or "(ohne Betreff)"),
        sender=str(msg["From"] or ""),
        to=str(msg["To"] or ""),
        date=date,
        body=_clean_body(content),
    )


def build_threads(mails: list[ParsedMail]) -> list[list[ParsedMail]]:
    by_id = {m.message_id: m for m in mails}
    parent: dict[str, str] = {}
    for m in mails:
        candidates = ([m.in_reply_to] if m.in_reply_to else []) + list(reversed(m.references))
        for c in candidates:
            if c in by_id and c != m.message_id:
                parent[m.message_id] = c
                break

    def root(mid: str) -> str:
        seen = set()
        while mid in parent and mid not in seen:
            seen.add(mid)
            mid = parent[mid]
        return mid

    groups: dict[str, list[ParsedMail]] = {}
    for m in mails:
        groups.setdefault(root(m.message_id), []).append(m)
    key = lambda m: (m.date.timestamp() if m.date else 0.0, m.uid)  # noqa: E731
    threads = [sorted(g, key=key) for g in groups.values()]
    return sorted(threads, key=lambda t: key(t[0]))


def _thread_id(message_id: str) -> str:
    local = message_id.strip("<>").split("@")[0]
    return re.sub(r"[^A-Za-z0-9._-]", "_", local) or "thread"


def _fmt(d: datetime | None) -> str:
    return d.strftime("%d.%m.%Y %H:%M") if d else "unbekannt"


def thread_item(thread: list[ParsedMail], policy: AccessPolicy, roundcube_url: str) -> SourceItem:
    root = thread[0]
    source_id = f"mail:{root.folder}/{_thread_id(root.message_id)}"
    participants = sorted({m.sender for m in thread if m.sender})
    lines = [f"Betreff: {root.subject}", f"Ordner: {root.folder}", f"Teilnehmende: {', '.join(participants)}", ""]
    for i, m in enumerate(thread, 1):
        lines += [f"--- Nachricht {i} ---", f"Von: {m.sender}", f"Datum: {_fmt(m.date)}", m.body, ""]
    return SourceItem(
        source_id=source_id,
        type="mail",
        title=root.subject,
        text="\n".join(lines).strip(),
        access_roles=policy.roles_for(source_id),
        url=f"{roundcube_url}/?_task=mail&_mbox={root.folder}&_uid={root.uid}&_action=show",
        metadata={"folder": root.folder, "messages": len(thread), "participants": participants,
                  "date_first": _fmt(root.date), "date_last": _fmt(thread[-1].date), "uid": root.uid},
    ).with_hash()


def _folders(conn) -> list[str]:
    typ, data = conn.list()
    names = []
    for raw in data or []:
        line = raw.decode() if isinstance(raw, bytes) else str(raw)
        m = _LIST_RE.match(line)
        if not m or "\\Noselect" in m.group("flags"):
            continue
        names.append(m.group("name").strip().strip('"'))
    return names


class ImapConnector:
    name = "imap"
    prefix = "mail:"

    def __init__(self, settings: Settings, policy: AccessPolicy):
        self.settings = settings
        self.policy = policy
        self.last_ok = True

    def fetch(self) -> list[SourceItem]:
        s = self.settings
        conn = None
        try:
            conn = imaplib.IMAP4(s.imap_host, s.imap_port, timeout=IMAP_TIMEOUT)
            conn.login(s.imap_user, s.imap_password)
            items: list[SourceItem] = []
            for folder in _folders(conn):
                typ, _ = conn.select(f'"{folder}"', readonly=True)
                if typ != "OK":
                    raise imaplib.IMAP4.error(f"select {folder} failed: {typ}")
                typ, data = conn.uid("search", None, "ALL")
                if typ != "OK":
                    raise imaplib.IMAP4.error(f"search in {folder} failed: {typ}")
                uids = (data[0] or b"").split() if data else []
                mails = []
                for uid in uids:
                    uid = uid.decode() if isinstance(uid, bytes) else uid
                    typ, msg_data = conn.uid("fetch", uid, "(RFC822)")
                    if typ != "OK":
                        raise imaplib.IMAP4.error(f"fetch {folder}/{uid} failed: {typ}")
                    raw = next((part[1] for part in msg_data or [] if isinstance(part, tuple)), None)
                    if not raw:
                        raise imaplib.IMAP4.error(f"fetch {folder}/{uid} returned no message data")
                    mails.append(parse_message(raw, uid, folder))
                items += [thread_item(t, self.policy, s.roundcube_url) for t in build_threads(mails)]
            self.last_ok = True
            return items
        except Exception as exc:
            log.warning("IMAP not reachable/readable at %s:%s (%s) - keeping indexed mails", s.imap_host, s.imap_port, exc)
            self.last_ok = False
            return []
        finally:
            if conn is not None:
                try:
                    conn.logout()
                except Exception:  # noqa: BLE001 - closing must never mask the real result
                    pass
