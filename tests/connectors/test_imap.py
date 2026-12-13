from kmu_rag.access import AccessPolicy
from kmu_rag.connectors.imap import build_threads, parse_message, thread_item


def _raw(mid, subject, body, date, in_reply_to=None, refs=None, sender="Eve Wagner <eve@electric-inc.local>"):
    lines = [f"Message-ID: {mid}", f"Subject: {subject}", f"From: {sender}",
             "To: trent@electric-inc.local", f"Date: {date}", "Content-Type: text/plain; charset=utf-8"]
    if in_reply_to:
        lines.append(f"In-Reply-To: {in_reply_to}")
    if refs:
        lines.append(f"References: {refs}")
    return ("\r\n".join(lines) + "\r\n\r\n" + body).encode("utf-8")


def _mails():
    a = parse_message(_raw("<t1@x>", "Angebot", "Erste Mail", "Tue, 27 Jan 2026 11:10:00 +0100"), "11", "Vertrieb")
    b = parse_message(_raw("<t1.2@x>", "Re: Angebot", "Antwort\n> Erste Mail", "Tue, 27 Jan 2026 15:42:00 +0100",
                           in_reply_to="<t1@x>", refs="<t1@x>"), "12", "Vertrieb")
    c = parse_message(_raw("<t1.3@x>", "Re: Angebot", "Dritte", "Tue, 03 Feb 2026 16:05:00 +0100",
                           in_reply_to="<t1.2@x>", refs="<t1@x> <t1.2@x>"), "13", "Vertrieb")
    d = parse_message(_raw("<other@x>", "Anderes Thema", "Solo", "Mon, 02 Feb 2026 08:00:00 +0100"), "14", "Vertrieb")
    return [c, a, d, b]  # deliberately shuffled


def test_parse_strips_quotes():
    b = _mails()[3]
    assert b.body == "Antwort" and b.in_reply_to == "<t1@x>" and b.references == ["<t1@x>"]


def test_build_threads_groups_by_references():
    threads = build_threads(_mails())
    assert [[m.uid for m in t] for t in threads] == [["11", "12", "13"], ["14"]]


def test_thread_item_fields():
    thread = build_threads(_mails())[0]
    policy = AccessPolicy(rules=[("mail:Management/*", ["manager"])])
    item = thread_item(thread, policy, "http://localhost:8081")
    assert item.source_id == "mail:Vertrieb/t1"
    assert item.type == "mail" and item.title == "Angebot"
    assert item.access_roles == ["manager", "user"]
    assert item.url == "http://localhost:8081/?_task=mail&_mbox=Vertrieb&_uid=11&_action=show"
    assert "Betreff: Angebot" in item.text and "--- Nachricht 3 ---" in item.text and "Dritte" in item.text
    assert item.metadata["folder"] == "Vertrieb" and item.metadata["messages"] == 3
    assert len(item.content_hash) == 64


def test_manager_folder_roles():
    m = parse_message(_raw("<g@x>", "Gehalt", "Geheim", "Thu, 05 Feb 2026 17:00:00 +0100"), "1", "Management")
    item = thread_item([m], AccessPolicy(rules=[("mail:Management/*", ["manager"])]), "http://rc")
    assert item.source_id == "mail:Management/g" and item.access_roles == ["manager"]


from kmu_rag.connectors import imap as imap_mod  # noqa: E402
from kmu_rag.settings import get_settings  # noqa: E402


class FakeIMAP:
    def __init__(self, host, port):
        self.selected = None
        self.boxes = {
            "INBOX": {"1": _raw("<a@x>", "Hallo", "Text A", "Mon, 12 Jan 2026 08:30:00 +0100")},
            "Management": {"5": _raw("<m@x>", "Gehalt", "Geheim", "Thu, 05 Feb 2026 17:00:00 +0100")},
        }

    def login(self, user, password):
        return "OK", [b"logged in"]

    def list(self):
        return "OK", [b'(\\HasNoChildren) "." "INBOX"', b'(\\HasNoChildren) "." "Management"',
                      b'(\\Noselect \\HasChildren) "." "Archiv"']

    def select(self, box, readonly=False):
        self.selected = box.strip('"')
        return "OK", [str(len(self.boxes[self.selected])).encode()]

    def uid(self, command, *args):
        box = self.boxes[self.selected]
        if command == "search":
            return "OK", [" ".join(box).encode()]
        uid = args[0]
        return "OK", [(f"{uid} (UID {uid} RFC822 {{100}}".encode(), box[uid]), b")"]

    def logout(self):
        return "BYE", []


def test_imap_connector_fetch(monkeypatch):
    monkeypatch.setattr(imap_mod.imaplib, "IMAP4", FakeIMAP)
    conn = imap_mod.ImapConnector(get_settings(), AccessPolicy(rules=[("mail:Management/*", ["manager"])]))
    items = {i.source_id: i for i in conn.fetch()}
    assert set(items) == {"mail:INBOX/a", "mail:Management/m"}
    assert items["mail:Management/m"].access_roles == ["manager"]
    assert conn.last_ok and conn.prefix == "mail:"


def test_imap_unreachable(monkeypatch):
    def boom(host, port):
        raise ConnectionRefusedError("no server")

    monkeypatch.setattr(imap_mod.imaplib, "IMAP4", boom)
    conn = imap_mod.ImapConnector(get_settings(), AccessPolicy())
    assert conn.fetch() == [] and conn.last_ok is False
