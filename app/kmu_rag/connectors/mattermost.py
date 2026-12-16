"""Mattermost connector (open-source Slack alternative) via REST API v4."""
from __future__ import annotations

import logging
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

from kmu_rag.access import AccessPolicy
from kmu_rag.settings import Settings
from kmu_rag.types import SourceItem

log = logging.getLogger(__name__)
TIMEOUT = 10
CHAT_TZ = ZoneInfo("Europe/Vienna")  # fixed zone: host and container must render identical text/hashes


def _fmt(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=CHAT_TZ).strftime("%d.%m.%Y %H:%M")


def threads_from_posts(channel: dict, posts: dict, users: dict[str, str], team: str, public_url: str,
                       policy: AccessPolicy) -> list[SourceItem]:
    groups: dict[str, list[dict]] = {}
    for post in posts.get("posts", {}).values():
        if (post.get("type") or "").startswith("system_"):
            continue
        groups.setdefault(post.get("root_id") or post["id"], []).append(post)
    private = channel.get("type") == "P"  # private channels are manager-only, whatever sources.yaml says
    label = channel.get("display_name") or channel["name"]
    items = []
    for root_id, group in groups.items():
        group.sort(key=lambda p: p["create_at"])
        root = next((p for p in group if p["id"] == root_id), group[0])
        key = (root.get("props") or {}).get("thread_key") or root_id
        source_id = f"chat:{channel['name']}/{key}"
        participants = sorted({users.get(p["user_id"], p["user_id"]) for p in group})
        lines = [f"Kanal: #{label}",
                 f"Thread gestartet von {users.get(root['user_id'], root['user_id'])} am {_fmt(root['create_at'])}", ""]
        lines += [f"[{_fmt(p['create_at'])}] {users.get(p['user_id'], p['user_id'])}: {p['message']}" for p in group]
        items.append(SourceItem(
            source_id=source_id,
            type="chat",
            title=f"#{label}: {root['message'][:60]}",
            text="\n".join(lines),
            access_roles=["manager"] if private else policy.roles_for(source_id),
            url=f"{public_url}/{team}/pl/{root_id}",
            metadata={"channel": channel["name"], "root_post_id": root_id, "posts": len(group),
                      "participants": participants, "last_update": _fmt(max(p["update_at"] for p in group))},
        ).with_hash())
    return items


class MattermostConnector:
    name = "mattermost"
    prefix = "chat:"

    def __init__(self, settings: Settings, policy: AccessPolicy):
        self.settings = settings
        self.policy = policy
        self.last_ok = True

    def _token(self) -> str:
        if self.settings.mattermost_token:
            return self.settings.mattermost_token
        path = self.settings.var_dir / "mattermost_token"
        return path.read_text(encoding="utf-8").strip() if path.exists() else ""

    def fetch(self) -> list[SourceItem]:
        s = self.settings
        token = self._token()
        if not token:
            log.warning("No Mattermost token (MATTERMOST_TOKEN or var/mattermost_token) - skipping chat")
            self.last_ok = False
            return []
        base = s.mattermost_url.rstrip("/") + "/api/v4"
        http = requests.Session()
        http.headers["Authorization"] = f"Bearer {token}"
        try:
            team = http.get(f"{base}/teams/name/{s.mattermost_team}", timeout=TIMEOUT)
            team.raise_for_status()
            team_id = team.json()["id"]
            channels = http.get(f"{base}/users/me/teams/{team_id}/channels", timeout=TIMEOUT)
            channels.raise_for_status()
            items: list[SourceItem] = []
            for channel in channels.json():
                if channel["type"] not in ("O", "P"):
                    continue
                posts: dict = {"order": [], "posts": {}}
                page = 0
                while True:
                    r = http.get(f"{base}/channels/{channel['id']}/posts",
                                 params={"page": page, "per_page": 200}, timeout=TIMEOUT)
                    r.raise_for_status()
                    batch = r.json()
                    posts["posts"].update(batch.get("posts", {}))
                    posts["order"] += batch.get("order", [])
                    if len(batch.get("order", [])) < 200:
                        break
                    page += 1
                user_ids = sorted({p["user_id"] for p in posts["posts"].values()})
                users: dict[str, str] = {}
                if user_ids:
                    r = http.post(f"{base}/users/ids", json=user_ids, timeout=TIMEOUT)
                    r.raise_for_status()
                    for u in r.json():
                        full = f"{u.get('first_name', '')} {u.get('last_name', '')}".strip()
                        users[u["id"]] = full or u["username"]
                items += threads_from_posts(channel, posts, users, s.mattermost_team,
                                            s.mattermost_public_url.rstrip("/"), self.policy)
            self.last_ok = True
            return items
        except Exception as exc:
            log.warning("Mattermost not reachable at %s (%s) - keeping indexed chats", s.mattermost_url, exc)
            self.last_ok = False
            return []
