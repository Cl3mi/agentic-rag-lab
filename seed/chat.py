"""Bootstrap Mattermost (admin, team, users, channels) and post the chat fixtures."""
from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path

import requests

from kmu_rag.settings import Settings

log = logging.getLogger(__name__)
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "chat"
TIMEOUT = 15
ADMIN_USER = os.environ.get("MM_ADMIN_USER", "admin")
ADMIN_PASSWORD = os.environ.get("MM_ADMIN_PASSWORD", "Admin-Passw0rd!")
ADMIN_EMAIL = os.environ.get("MM_ADMIN_EMAIL", "admin@electric-inc.local")
USER_PASSWORD = os.environ.get("MM_USER_PASSWORD", "Electric-Inc-2026!")


def load_users() -> list[dict]:
    return json.loads((FIXTURES / "users.json").read_text(encoding="utf-8"))


def load_channels() -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(FIXTURES.glob("*.json"))
            if p.name != "users.json"]


def missing_posts(channel: dict, existing: set[tuple[str, int]]) -> list[tuple[str, int, dict]]:
    """(thread_key, post_index, post) for every fixture post not yet present."""
    return [(t["thread_key"], i, p) for t in channel["threads"] for i, p in enumerate(t["posts"])
            if (t["thread_key"], i) not in existing]


class MM:
    def __init__(self, base_url: str):
        self.base = base_url.rstrip("/") + "/api/v4"

    def wait(self, attempts: int = 60) -> None:
        for attempt in range(attempts):
            try:
                if requests.get(f"{self.base}/system/ping", timeout=5).ok:
                    return
            except requests.RequestException:
                pass
            log.info("Waiting for Mattermost (%s/%s)", attempt + 1, attempts)
            time.sleep(3)
        raise RuntimeError("Mattermost not reachable")

    def login(self, login_id: str, password: str) -> requests.Session | None:
        r = requests.post(f"{self.base}/users/login", json={"login_id": login_id, "password": password}, timeout=TIMEOUT)
        if not r.ok:
            return None
        s = requests.Session()
        s.headers["Authorization"] = f"Bearer {r.headers['Token']}"
        s.user = r.json()  # type: ignore[attr-defined]
        return s


def _get_or_create(admin, get_url: str, post_url: str, payload: dict) -> dict:
    r = admin.get(get_url, timeout=TIMEOUT)
    if r.ok:
        return r.json()
    r = admin.post(post_url, json=payload, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


def bootstrap(mm: MM) -> tuple[requests.Session, dict, dict[str, dict], dict[str, dict]]:
    admin = mm.login(ADMIN_USER, ADMIN_PASSWORD)
    if admin is None:  # first user on a fresh server becomes system admin
        r = requests.post(f"{mm.base}/users", json={"email": ADMIN_EMAIL, "username": ADMIN_USER,
                                                    "password": ADMIN_PASSWORD}, timeout=TIMEOUT)
        r.raise_for_status()
        admin = mm.login(ADMIN_USER, ADMIN_PASSWORD)
    team = _get_or_create(admin, f"{mm.base}/teams/name/electric-inc", f"{mm.base}/teams",
                          {"name": "electric-inc", "display_name": "Electric Inc.", "type": "O"})
    users: dict[str, dict] = {ADMIN_USER: admin.user}  # type: ignore[attr-defined]
    for u in load_users():
        users[u["username"]] = _get_or_create(
            admin, f"{mm.base}/users/username/{u['username']}", f"{mm.base}/users",
            {"username": u["username"], "email": u["email"], "password": USER_PASSWORD,
             "first_name": u["first_name"], "last_name": u["last_name"]})
    for user in users.values():
        admin.post(f"{mm.base}/teams/{team['id']}/members", json={"team_id": team["id"], "user_id": user["id"]},
                   timeout=TIMEOUT)
    channels: dict[str, dict] = {}
    for c in load_channels():
        channel = _get_or_create(
            admin, f"{mm.base}/teams/{team['id']}/channels/name/{c['name']}", f"{mm.base}/channels",
            {"team_id": team["id"], "name": c["name"], "display_name": c["display_name"],
             "type": "P" if c["private"] else "O"})
        channels[c["name"]] = channel
        for username in [ADMIN_USER] + c["members"]:
            admin.post(f"{mm.base}/channels/{channel['id']}/members", json={"user_id": users[username]["id"]},
                       timeout=TIMEOUT)
    return admin, team, users, channels


def ensure_token(mm: MM, admin: requests.Session, var_dir: Path) -> str:
    path = var_dir / "mattermost_token"
    if path.exists():
        token = path.read_text(encoding="utf-8").strip()
        if requests.get(f"{mm.base}/users/me", headers={"Authorization": f"Bearer {token}"}, timeout=TIMEOUT).ok:
            return token
    r = admin.post(f"{mm.base}/users/{admin.user['id']}/tokens", json={"description": "kmu-rag connector"},  # type: ignore[attr-defined]
                   timeout=TIMEOUT)
    r.raise_for_status()
    var_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(r.json()["token"], encoding="utf-8")
    os.chmod(path, 0o600)  # the token grants admin API access
    return r.json()["token"]


def seeded_posts(admin: requests.Session, mm: MM, channel_id: str) -> dict[tuple[str, int], dict]:
    r = admin.get(f"{mm.base}/channels/{channel_id}/posts", params={"per_page": 200}, timeout=TIMEOUT)
    r.raise_for_status()
    result = {}
    for post in r.json().get("posts", {}).values():
        props = post.get("props") or {}
        if "thread_key" in props:
            result[(props["thread_key"], int(props.get("post_index", 0)))] = post
    return result


def seed_chat(settings: Settings, reset: bool = False) -> int:
    mm = MM(settings.mattermost_url)
    mm.wait()
    admin, team, users, channels = bootstrap(mm)
    ensure_token(mm, admin, settings.var_dir)
    sessions: dict[str, requests.Session] = {}
    created = 0
    for c in load_channels():
        channel_id = channels[c["name"]]["id"]
        existing = seeded_posts(admin, mm, channel_id)
        if reset:
            for post in existing.values():
                admin.delete(f"{mm.base}/posts/{post['id']}", timeout=TIMEOUT)
            existing = {}
        roots: dict[str, str] = {k: p["id"] for (k, i), p in existing.items() if i == 0}
        for key, index, post in missing_posts(c, set(existing)):
            if post["user"] not in sessions:
                session = mm.login(post["user"], USER_PASSWORD)
                if session is None:
                    raise RuntimeError(f"Mattermost login failed for user {post['user']!r} - "
                                       "check that MM_USER_PASSWORD matches the password the users were created with")
                sessions[post["user"]] = session
            payload = {"channel_id": channel_id, "message": post["message"],
                       "props": {"thread_key": key, "post_index": index}}
            if index > 0:
                if key not in roots:
                    raise RuntimeError(f"Reply {key}#{index} in channel {c['name']!r} refers to a thread root "
                                       "that does not exist (post_index 0 missing or not created)")
                payload["root_id"] = roots[key]
            r = sessions[post["user"]].post(f"{mm.base}/posts", json=payload, timeout=TIMEOUT)
            r.raise_for_status()
            if index == 0:
                roots[key] = r.json()["id"]
            created += 1
            time.sleep(0.05)  # keeps create_at strictly increasing within a thread
    return created
