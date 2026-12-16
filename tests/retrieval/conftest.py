import itertools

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


_GEN = itertools.count(1)


class FakeStore:
    """Duck-typed IndexStore with the same generation semantics as the real one.

    Mutate only through add/delete_source/replace_source (they bump `generation`).
    """

    def __init__(self, docs: list[Document], dense_order: list[str] | None = None):
        self.docs = list(docs)
        self._dense_order = dense_order
        self.dense_calls: list[int] = []
        self.embed_calls = 0
        self.generation = next(_GEN)

    def _bump(self) -> None:
        self.generation = next(_GEN)

    def add(self, docs: list[Document]) -> None:
        self.docs.extend(docs)
        self._bump()

    def delete_source(self, source_id: str) -> int:
        before = len(self.docs)
        self.docs = [d for d in self.docs if d.metadata["source_id"] != source_id]
        self._bump()
        return before - len(self.docs)

    def replace_source(self, source_id: str, docs: list[Document]) -> None:
        """What sync does on a changed source: delete + re-add."""
        self.delete_source(source_id)
        self.add(docs)

    def all_docs(self) -> list[Document]:
        return list(self.docs)

    def get_doc(self, chunk_id: str) -> Document | None:
        return next((d for d in self.docs if d.metadata["chunk_id"] == chunk_id), None)

    def ntotal(self) -> int:
        return len(self.docs)

    def is_empty(self) -> bool:
        return not self.docs

    def _order(self) -> list[str]:
        present = {d.metadata["chunk_id"] for d in self.docs}
        base = self._dense_order or [d.metadata["chunk_id"] for d in self.docs]
        return [c for c in base if c in present]

    def embed_query(self, text: str) -> str:
        self.embed_calls += 1
        return text  # opaque "vector"

    def dense_search_by_vector(self, vector, k: int):
        self.dense_calls.append(k)
        by_id = {d.metadata["chunk_id"]: d for d in self.docs}
        return [(by_id[c], 1.0 / (i + 1)) for i, c in enumerate(self._order()[:k])]

    def dense_search(self, query: str, k: int):
        return self.dense_search_by_vector(self.embed_query(query), k)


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
