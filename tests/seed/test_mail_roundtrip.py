import json
from pathlib import Path

from kmu_rag.access import AccessPolicy
from kmu_rag.connectors.imap import build_threads, parse_message, thread_item
from seed.mail import build_mime, message_id

FIX = Path(__file__).resolve().parents[2] / "seed" / "fixtures" / "mail"


def test_message_ids():
    assert message_id("m01-x", 0) == "<m01-x@electric-inc.local>"
    assert message_id("m01-x", 2) == "<m01-x.3@electric-inc.local>"


def test_seeded_mails_rebuild_into_fixture_threads():
    inbox = json.loads((FIX / "inbox.json").read_text(encoding="utf-8"))
    mails = []
    uid = 1
    for thread in inbox["threads"]:
        for i in range(len(thread["messages"])):
            raw = build_mime(thread, i).as_bytes()
            mails.append(parse_message(raw, str(uid), "INBOX"))
            uid += 1
    threads = build_threads(mails)
    items = [thread_item(t, AccessPolicy(), "http://rc") for t in threads]
    assert sorted(i.source_id for i in items) == [
        "mail:INBOX/m01-betriebsausflug", "mail:INBOX/m02-kueche", "mail:INBOX/m03-wartung"]
    first = next(i for i in items if i.source_id.endswith("m01-betriebsausflug"))
    assert first.title == "Betriebsausflug 2026" and first.metadata["messages"] == 3
    assert "12.06.2026" in first.text and "Parkplatz Nord" in first.text
