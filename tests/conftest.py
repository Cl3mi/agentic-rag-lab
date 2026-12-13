from __future__ import annotations

import importlib

import pytest

from tests.fakes import FakeChat, FakeEmbeddings


def _optional(name: str):
    """Import a kmu_rag module if it exists yet (milestone 1 builds them task by task).

    Only a missing module itself is tolerated; a broken import inside an existing module still raises.
    """
    try:
        return importlib.import_module(name)
    except ModuleNotFoundError as exc:
        if exc.name and (name == exc.name or name.startswith(exc.name + ".")):
            return None
        raise


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    """Every test gets its own data/var dirs, a fake embedder and fresh caches."""
    data = tmp_path / "data"
    (data / "documents").mkdir(parents=True)
    (data / "structured").mkdir()
    (data / "uploads").mkdir()
    var = tmp_path / "var"
    var.mkdir()
    monkeypatch.setenv("DATA_DIR", str(data))
    monkeypatch.setenv("VAR_DIR", str(var))
    monkeypatch.setenv("SOURCES_YAML", str(tmp_path / "sources.yaml"))
    monkeypatch.setenv("PHOENIX_COLLECTOR_ENDPOINT", "")

    settings = _optional("kmu_rag.settings")
    embeddings = _optional("kmu_rag.ingestion.embeddings")
    store = _optional("kmu_rag.ingestion.store")
    llm = _optional("kmu_rag.llm")

    if settings:
        settings.get_settings.cache_clear()
    if embeddings:
        embeddings.set_embedder_factory(lambda kind: FakeEmbeddings())
    ner = _optional("kmu_rag.ingestion.ner")
    if ner:
        ner.set_nlp_loader(lambda name: (_ for _ in ()).throw(OSError("spaCy disabled in unit tests")))
    if store:
        store.clear_stores()
    graph = _optional("kmu_rag.agents.graph")
    if graph:
        graph.build_graph.cache_clear()
    yield tmp_path
    if embeddings:
        embeddings.set_embedder_factory(None)
    if ner:
        ner.set_nlp_loader(None)
    if llm:
        llm.set_chat_factory(None)
    if store:
        store.clear_stores()
    if settings:
        settings.get_settings.cache_clear()


@pytest.fixture
def fake_chat():
    """Usage: chat = fake_chat(["answer", {"relevant": "yes"}])"""
    from kmu_rag import llm

    def install(responses: list | None = None) -> FakeChat:
        chat = FakeChat(responses)
        llm.set_chat_factory(lambda **kwargs: chat)
        return chat

    return install
