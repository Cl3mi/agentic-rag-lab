from kmu_rag.access import AccessPolicy
from kmu_rag.connectors import mattermost as mm
from kmu_rag.settings import get_settings

CHANNEL = {"id": "ch1", "name": "produktentwicklung", "display_name": "Produktentwicklung", "type": "O"}
POSTS = {
    "order": ["p3", "p2", "p1", "sys"],
    "posts": {
        "sys": {"id": "sys", "root_id": "", "user_id": "u0", "message": "victor joined", "type": "system_join_channel",
                "create_at": 1, "update_at": 1, "props": {}},
        "p1": {"id": "p1", "root_id": "", "user_id": "u1", "message": "Release-Termin: 15.04.2026.", "type": "",
               "create_at": 1772000000000, "update_at": 1772000000000, "props": {"thread_key": "p1-release", "post_index": 0}},
        "p2": {"id": "p2", "root_id": "p1", "user_id": "u2", "message": "Schon kommunizieren?", "type": "",
               "create_at": 1772000100000, "update_at": 1772000100000, "props": {}},
        "p3": {"id": "p3", "root_id": "", "user_id": "u2", "message": "Ohne Thread-Key", "type": "",
               "create_at": 1772000200000, "update_at": 1772000200000, "props": {}},
    },
}
USERS = {"u1": "Victor Pichler", "u2": "Eve Wagner"}


def test_threads_from_posts():
    items = mm.threads_from_posts(CHANNEL, POSTS, USERS, "electric-inc", "http://localhost:8065", AccessPolicy())
    by_id = {i.source_id: i for i in items}
    assert set(by_id) == {"chat:produktentwicklung/p1-release", "chat:produktentwicklung/p3"}
    t = by_id["chat:produktentwicklung/p1-release"]
    assert t.type == "chat"
    assert t.url == "http://localhost:8065/electric-inc/pl/p1"
    assert t.title.startswith("#Produktentwicklung: Release-Termin")
    assert "Victor Pichler: Release-Termin: 15.04.2026." in t.text
    assert "Eve Wagner: Schon kommunizieren?" in t.text
    assert t.text.index("Victor Pichler") < t.text.index("Eve Wagner")
    assert "joined" not in t.text
    assert t.metadata["root_post_id"] == "p1" and t.metadata["posts"] == 2


def test_management_channel_is_manager_only():
    ch = dict(CHANNEL, name="management", display_name="Management", type="P")
    items = mm.threads_from_posts(ch, POSTS, USERS, "electric-inc", "http://x",
                                  AccessPolicy(rules=[("chat:management/*", ["manager"])]))
    assert all(i.access_roles == ["manager"] for i in items)


def test_edit_changes_hash():
    a = mm.threads_from_posts(CHANNEL, POSTS, USERS, "t", "http://x", AccessPolicy())[0]
    edited = {"order": POSTS["order"], "posts": {**POSTS["posts"], "p1": {**POSTS["posts"]["p1"],
              "message": "Release-Termin: 29.04.2026.", "update_at": 1772900000000}}}
    b = mm.threads_from_posts(CHANNEL, edited, USERS, "t", "http://x", AccessPolicy())[0]
    assert a.source_id == b.source_id and a.content_hash != b.content_hash


def test_no_token_means_not_ok(monkeypatch):
    monkeypatch.delenv("MATTERMOST_TOKEN", raising=False)
    get_settings.cache_clear()
    assert not (get_settings().var_dir / "mattermost_token").exists()
    conn = mm.MattermostConnector(get_settings(), AccessPolicy())
    assert conn.fetch() == [] and conn.last_ok is False and conn.prefix == "chat:"


def test_private_channel_is_manager_only_even_with_open_policy():
    ch = dict(CHANNEL, name="geheim", display_name="Geheim", type="P")
    items = mm.threads_from_posts(ch, POSTS, USERS, "t", "http://x", AccessPolicy())  # no rules: default would be both roles
    assert items and all(i.access_roles == ["manager"] for i in items)
    public = mm.threads_from_posts(CHANNEL, POSTS, USERS, "t", "http://x", AccessPolicy())
    assert all(i.access_roles == ["manager", "user"] for i in public)


def test_timestamps_independent_of_process_timezone(monkeypatch):
    import time

    ms = 1772000000000  # 2026-02-25 06:13:20 UTC -> 07:13 in Vienna (CET)
    results = set()
    for tz in ("UTC", "America/Los_Angeles", "Asia/Tokyo"):
        monkeypatch.setenv("TZ", tz)
        time.tzset()
        results.add(mm._fmt(ms))
    monkeypatch.delenv("TZ")
    time.tzset()
    assert results == {"25.02.2026 07:13"}
