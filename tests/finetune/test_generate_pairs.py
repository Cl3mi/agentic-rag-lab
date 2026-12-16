from langchain_core.documents import Document

from kmu_rag.finetune.generate_pairs import eligible_docs, generate_for_docs
from kmu_rag.finetune.pairs import read_jsonl


def _doc(cid: str, text: str, stype: str = "pdf") -> Document:
    return Document(page_content=text, metadata={"chunk_id": cid, "source_id": cid.split("#")[0], "source_type": stype})


def test_eligible_docs_skips_short_and_tabular():
    docs = [
        _doc("file:a.pdf#0", "x" * 200),
        _doc("file:a.pdf#1", "too short"),
        _doc("csv:r.csv#0", "y" * 200, stype="csv"),
        _doc("sql:staff#0", "z" * 200, stype="sql"),
    ]
    assert [d.metadata["chunk_id"] for d in eligible_docs(docs)] == ["file:a.pdf#0"]


def test_generate_is_resumable_and_skips_failures(tmp_path):
    out = tmp_path / "pairs.jsonl"
    docs = [_doc(f"file:a.pdf#{i}", f"Passage number {i} " * 20) for i in range(3)]
    calls: list[str] = []

    def ask(prompt: str) -> str:
        calls.append(prompt)
        if "Passage number 1" in prompt:
            return "garbage"
        return '{"questions": ["Was steht in dieser Passage?", "What does this passage say?"]}'

    n = generate_for_docs(docs, ask, out)
    assert n == 4  # chunk 1 produced nothing
    assert len(calls) == 3

    calls.clear()
    n2 = generate_for_docs(docs, ask, out)
    assert len(calls) == 1  # only the failed chunk is retried
    assert n2 == 0
    assert len(read_jsonl(out)) == 4
