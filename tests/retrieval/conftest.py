from langchain_core.documents import Document
import pytest

from kmu_rag.retrieval import rerank as rerank_mod


def make_doc(chunk_id: str, text: str, roles=("manager", "user"), source_type: str = "pdf",
             entities: dict | None = None) -> Document:
    source_id = chunk_id.split("#")[0]
    return Document(page_content=text, metadata={
        "source_id": source_id,
        "source_type": source_type,
        "title": source_id,
        "url": None,
        "access_roles": list(roles),
        "chunk_id": chunk_id,
        "heading_path": "",
        "entities": entities or {},
        "page": None,
    })


class FakeStore:
    """Duck-typed IndexStore: dense_search returns docs in a fixed order."""

    def __init__(self, docs: list[Document], dense_order: list[str] | None = None):
        self.docs = docs
        self.dense_order = dense_order or [d.metadata["chunk_id"] for d in docs]
        self.dense_calls: list[int] = []

    def all_docs(self) -> list[Document]:
        return list(self.docs)

    def is_empty(self) -> bool:
        return not self.docs

    def dense_search(self, query: str, k: int):
        self.dense_calls.append(k)
        by_id = {d.metadata["chunk_id"]: d for d in self.docs}
        return [(by_id[c], 1.0 / (i + 1)) for i, c in enumerate(self.dense_order[:k])]


class FakeReranker:
    """Scores a text by how often `keyword` occurs in it."""

    def __init__(self, keyword: str):
        self.keyword = keyword
        self.calls = 0

    def score(self, query: str, texts: list[str]) -> list[float]:
        self.calls += 1
        return [float(t.lower().count(self.keyword)) for t in texts]


@pytest.fixture(autouse=True)
def reset_reranker():
    yield
    rerank_mod.set_reranker(None)
