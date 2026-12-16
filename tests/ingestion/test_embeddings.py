from langchain_core.embeddings import Embeddings

from kmu_rag.ingestion.embeddings import E5Embeddings


class Recorder(Embeddings):
    def __init__(self):
        self.seen = []

    def embed_documents(self, texts):
        self.seen.extend(texts)
        return [[0.0] for _ in texts]

    def embed_query(self, text):
        self.seen.append(text)
        return [0.0]


def test_e5_prefixes():
    r = Recorder()
    e = E5Embeddings(r)
    e.embed_documents(["Urlaub"])
    e.embed_query("Wie viele Urlaubstage?")
    assert r.seen == ["passage: Urlaub", "query: Wie viele Urlaubstage?"]
