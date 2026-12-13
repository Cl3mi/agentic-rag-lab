import json
from pathlib import Path

FIX = Path(__file__).resolve().parents[2] / "seed" / "fixtures"


def _mail():
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted((FIX / "mail").glob("*.json"))]


def _channels():
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted((FIX / "chat").glob("*.json"))
            if p.name != "users.json"]


def test_mail_counts_and_schema():
    files = _mail()
    assert {f["folder"] for f in files} == {"INBOX", "Vertrieb", "Support", "HR", "Management"}
    threads = [t for f in files for t in f["threads"]]
    assert len(threads) == 15
    assert sum(len(t["messages"]) for t in threads) == 39
    for t in threads:
        for m in t["messages"]:
            assert set(m) == {"from", "to", "date", "body"} and m["body"].strip()


def test_chat_counts_and_users():
    users = {u["username"] for u in json.loads((FIX / "chat" / "users.json").read_text(encoding="utf-8"))}
    channels = _channels()
    assert {c["name"] for c in channels} == {"general", "vertrieb", "support", "produktentwicklung", "management"}
    threads = [t for c in channels for t in c["threads"]]
    assert len(threads) == 20
    assert sum(len(t["posts"]) for t in threads) == 80
    for c in channels:
        assert set(c["members"]) <= users
        for t in c["threads"]:
            assert {p["user"] for p in t["posts"]} <= set(c["members"])
    assert [c for c in channels if c["name"] == "management"][0]["private"] is True


def test_every_thread_is_in_facts():
    facts = (FIX / "FACTS.md").read_text(encoding="utf-8")
    for f in _mail():
        for t in f["threads"]:
            assert f"mail:{f['folder']}/{t['thread_id']}" in facts
    for c in _channels():
        for t in c["threads"]:
            assert f"chat:{c['name']}/{t['thread_key']}" in facts


def test_scenarios_reference_existing_fixtures():
    scenarios = {s["name"]: s for s in json.loads((FIX / "scenarios" / "scenarios.json").read_text(encoding="utf-8"))}
    assert set(scenarios) == {"pdf-update", "mail-correction", "chat-edit"}
    mail_ids = {t["thread_id"] for f in _mail() for t in f["threads"]}
    assert scenarios["mail-correction"]["thread_id"] in mail_ids
    chat_keys = {t["thread_key"] for c in _channels() for t in c["threads"]}
    assert scenarios["chat-edit"]["thread_key"] in chat_keys
