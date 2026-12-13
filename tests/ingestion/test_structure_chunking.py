from kmu_rag.ingestion.chunking import MAX_TOKENS, approx_tokens, chunk_item
from kmu_rag.types import SourceItem

MD = """# Human Resources Policies

Intro text about policies.

## 1. Holiday & Leave Policy

### 1.1 Annual Leave Entitlement

Full-time employees accrue 20 days of paid annual leave per calendar year.

### 1.2 Public Holidays

Electric Inc. observes all national statutory holidays.

## 2. Data Security

Use the VPN for remote access.
"""


def _pdf(text, title="HRPolicies"):
    return SourceItem("file:hr.pdf", "pdf", title, text, ["manager", "user"]).with_hash()


def test_approx_tokens():
    assert approx_tokens("eins zwei drei vier") == 6


def test_heading_paths_and_prefix():
    docs = chunk_item(_pdf(MD), "structure")
    paths = [d.metadata["heading_path"] for d in docs]
    assert paths == [
        "Human Resources Policies",
        "Human Resources Policies > 1. Holiday & Leave Policy > 1.1 Annual Leave Entitlement",
        "Human Resources Policies > 1. Holiday & Leave Policy > 1.2 Public Holidays",
        "Human Resources Policies > 2. Data Security",
    ]
    leave = docs[1]
    assert leave.page_content.startswith("HRPolicies > Human Resources Policies > 1. Holiday & Leave Policy > 1.1")
    assert "20 days of paid annual leave" in leave.page_content
    assert [d.metadata["chunk_id"] for d in docs] == [f"file:hr.pdf#{i}" for i in range(4)]
    assert all(d.metadata["entities"] == {} for d in docs)


def test_bold_only_lines_are_sibling_headings():
    text = "**1. Holiday**\n\nText A\n\n**2. Security**\n\nText B"
    docs = chunk_item(_pdf(text), "structure")
    assert [d.metadata["heading_path"] for d in docs] == ["1. Holiday", "2. Security"]


def test_long_section_is_split_under_cap():
    para = " ".join(["Urlaub"] * 200)
    text = "# Lang\n\n" + "\n\n".join([para] * 6)
    docs = chunk_item(_pdf(text), "structure")
    assert len(docs) >= 3
    for d in docs:
        assert approx_tokens(d.page_content) <= MAX_TOKENS + 30  # + heading prefix
        assert d.metadata["heading_path"] == "Lang"


def test_giant_paragraph_is_split_by_words():
    text = "# X\n\n" + " ".join(f"w{i}" for i in range(2000))
    docs = chunk_item(_pdf(text), "structure")
    assert len(docs) >= 5
    assert all(approx_tokens(d.page_content) <= MAX_TOKENS + 30 for d in docs)


def test_text_without_headings():
    docs = chunk_item(_pdf("Nur ein Absatz ohne Überschrift."), "structure")
    assert len(docs) == 1 and docs[0].metadata["heading_path"] == ""
    assert docs[0].page_content.startswith("HRPolicies\n\nNur ein Absatz")


from kmu_rag.access import AccessPolicy
from kmu_rag.connectors.csv import csv_item
from kmu_rag.connectors.imap import ParsedMail, thread_item
from kmu_rag.connectors.mattermost import threads_from_posts


def _mail_item(n_messages, body="Kurzer Text."):
    mails = [ParsedMail(uid=str(i), folder="INBOX", message_id=f"<t.{i}@x>" if i else "<t@x>",
                        in_reply_to=None if i == 0 else (f"<t.{i - 1}@x>" if i > 1 else "<t@x>"),
                        subject="Betriebsausflug", sender="Peggy <p@x>", body=body)
             for i in range(n_messages)]
    return thread_item(mails, AccessPolicy(), "http://rc")


def test_short_mail_thread_is_one_chunk():
    docs = chunk_item(_mail_item(3), "structure")
    assert len(docs) == 1
    assert docs[0].page_content.startswith("Betreff: Betriebsausflug\nOrdner: INBOX")
    assert docs[0].page_content.count("--- Nachricht") == 3
    assert docs[0].metadata["heading_path"] == ""


def test_long_mail_thread_splits_by_message_and_repeats_header():
    docs = chunk_item(_mail_item(6, body=" ".join(["Wort"] * 150)), "structure")
    assert len(docs) >= 2
    assert all(d.page_content.startswith("Betreff: Betriebsausflug") for d in docs)
    assert docs[0].metadata["heading_path"].startswith("Nachrichten 1–")
    total = sum(d.page_content.count("--- Nachricht") for d in docs)
    assert total == 6


def test_chat_thread_chunk():
    channel = {"id": "c", "name": "support", "display_name": "Support", "type": "O"}
    posts = {"order": ["a", "b"], "posts": {
        "a": {"id": "a", "root_id": "", "user_id": "u", "message": "Reset-Taste 10 Sekunden halten.", "type": "",
              "create_at": 1772000000000, "update_at": 1772000000000, "props": {"thread_key": "s4-reset"}},
        "b": {"id": "b", "root_id": "a", "user_id": "u", "message": "Danach neu koppeln.", "type": "",
              "create_at": 1772000100000, "update_at": 1772000100000, "props": {}}}}
    item = threads_from_posts(channel, posts, {"u": "Mallory Fischer"}, "t", "http://mm", AccessPolicy())[0]
    docs = chunk_item(item, "structure")
    assert len(docs) == 1
    assert docs[0].page_content.startswith("Kanal: #Support")
    assert "Mallory Fischer: Reset-Taste 10 Sekunden halten." in docs[0].page_content
    assert "Danach neu koppeln." in docs[0].page_content


def test_csv_schema_chunk_plus_row_groups(tmp_path):
    p = tmp_path / "sales.csv"
    p.write_text("ID,Produkt,Betrag\n" + "\n".join(f"{i},EcoCharge Pro,{i * 10}" for i in range(1, 46)), encoding="utf-8")
    docs = chunk_item(csv_item(p, AccessPolicy(), False), "structure")
    assert [d.metadata["heading_path"] for d in docs] == ["Schema", "Zeilen 1–20", "Zeilen 21–40", "Zeilen 41–45"]
    assert "Spalten: ID, Produkt, Betrag" in docs[0].page_content
    assert docs[3].page_content.startswith("Tabelle: sales.csv")
    assert "Zeilen 41–45\nID,Produkt,Betrag\n41,EcoCharge Pro,410" in docs[3].page_content
