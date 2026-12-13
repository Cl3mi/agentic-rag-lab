"""Apply / revert change events that demonstrate automatic re-embedding (sync)."""
from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

from kmu_rag.settings import get_settings
from seed import chat as chat_seed
from seed import mail as mail_seed
from seed.make_data import make_homeoffice_pdf

FILE = Path(__file__).resolve().parent / "fixtures" / "scenarios" / "scenarios.json"


def load_scenarios() -> list[dict]:
    return json.loads(FILE.read_text(encoding="utf-8"))


def _pdf(s: dict, action: str) -> str:
    target = get_settings().data_dir / s["target"]
    version = s["apply_version"] if action == "apply" else s["revert_version"]
    make_homeoffice_pdf(target, version)
    return f"{target} -> Version {version}"


def _mail(s: dict, action: str) -> str:
    settings = get_settings()
    fixture = next(t for f in mail_seed.load_fixtures() if f["folder"] == s["folder"]
                   for t in f["threads"] if t["thread_id"] == s["thread_id"])
    thread = {**fixture, "messages": fixture["messages"] + [s["message"]]}
    index = len(thread["messages"]) - 1
    conn = mail_seed.connect(settings)
    try:
        if action == "apply":
            added = mail_seed.append_message(conn, s["folder"], mail_seed.build_mime(thread, index), s["message"]["date"])
            return "appended correction mail" if added else "correction mail already present"
        n = mail_seed.delete_message(conn, s["folder"], mail_seed.message_id(s["thread_id"], index))
        return f"deleted {n} correction mail(s)"
    finally:
        conn.logout()


def _chat(s: dict, action: str) -> str:
    settings = get_settings()
    mm = chat_seed.MM(settings.mattermost_url)
    admin = mm.login(chat_seed.ADMIN_USER, chat_seed.ADMIN_PASSWORD)
    if admin is None:
        raise RuntimeError("Mattermost admin login failed - run the seed first")
    team = admin.get(f"{mm.base}/teams/name/electric-inc", timeout=chat_seed.TIMEOUT).json()
    channel = admin.get(f"{mm.base}/teams/{team['id']}/channels/name/{s['channel']}", timeout=chat_seed.TIMEOUT).json()
    post = chat_seed.seeded_posts(admin, mm, channel["id"])[(s["thread_key"], s["post_index"])]
    if action == "apply":
        message = s["message"]
    else:
        fixture = next(c for c in chat_seed.load_channels() if c["name"] == s["channel"])
        thread = next(t for t in fixture["threads"] if t["thread_key"] == s["thread_key"])
        message = thread["posts"][s["post_index"]]["message"]
    r = admin.put(f"{mm.base}/posts/{post['id']}/patch", json={"message": message}, timeout=chat_seed.TIMEOUT)
    r.raise_for_status()
    return f"post {post['id']} -> {message}"


HANDLERS = {"pdf": _pdf, "mail": _mail, "chat_edit": _chat}


def run(action: str, name: str) -> list[str]:
    selected = [s for s in load_scenarios() if name in ("all", s["name"])]
    if not selected:
        raise SystemExit(f"Unknown scenario {name!r}")
    return [f"{s['name']}: {HANDLERS[s['kind']](s, action)}" for s in selected]


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description="Apply or revert sync demo scenarios")
    parser.add_argument("action", choices=["apply", "revert"])
    parser.add_argument("name", choices=["pdf-update", "mail-correction", "chat-edit", "all"])
    args = parser.parse_args()
    for line in run(args.action, args.name):
        print(line)


if __name__ == "__main__":
    main()
