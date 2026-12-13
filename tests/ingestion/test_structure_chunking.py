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
