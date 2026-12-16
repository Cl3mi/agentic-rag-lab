import logging
import os

import pytest

from kmu_rag import tracing
from kmu_rag.settings import get_settings


@pytest.fixture(autouse=True)
def reset(monkeypatch):
    monkeypatch.setattr(tracing, "_done", False)
    monkeypatch.setenv("LANGSMITH_TRACING", "false")
    monkeypatch.setenv("LANGCHAIN_TRACING_V2", "false")
    yield
    get_settings.cache_clear()


def set_endpoint(monkeypatch, value):
    monkeypatch.setenv("PHOENIX_COLLECTOR_ENDPOINT", value)
    get_settings.cache_clear()


def record_calls(monkeypatch):
    calls = []
    monkeypatch.setattr(tracing, "_instrument", lambda endpoint: calls.append(endpoint))
    return calls


def test_disabled_without_endpoint(monkeypatch):
    set_endpoint(monkeypatch, "")
    calls = record_calls(monkeypatch)
    assert tracing.setup_tracing() is False
    assert calls == []


def test_idempotent(monkeypatch):
    set_endpoint(monkeypatch, "http://phoenix:6006")
    calls = record_calls(monkeypatch)
    assert tracing.setup_tracing() is True
    assert tracing.setup_tracing() is True
    assert calls == ["http://phoenix:6006"]


def test_failure_is_swallowed(monkeypatch, caplog):
    set_endpoint(monkeypatch, "http://phoenix:6006")

    def boom(endpoint):
        raise RuntimeError("no collector")

    monkeypatch.setattr(tracing, "_instrument", boom)
    with caplog.at_level(logging.WARNING):
        assert tracing.setup_tracing() is False
    assert "no collector" in caplog.text
    assert tracing._done is False


def test_trace_url():
    assert tracing.trace_url("http://phoenix:6006") == "http://phoenix:6006/v1/traces"
    assert tracing.trace_url("http://phoenix:6006/v1/traces") == "http://phoenix:6006/v1/traces"


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://localhost:6006/v1/traces",
        "http://127.0.0.1:6006",
        "http://phoenix:6006/v1/traces",
        "http://LOCALHOST:6006",
    ],
)
def test_local_endpoints_allowed(monkeypatch, endpoint):
    set_endpoint(monkeypatch, endpoint)
    calls = record_calls(monkeypatch)
    assert tracing.setup_tracing() is True
    assert calls == [endpoint]


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://example.com/v1/traces",
        "http://localhost.evil.com:6006",
        "http://phoenix.example.com:6006",
        "http://evil.com/@localhost",
        "http://localhost@evil.com:6006",
        "not-a-url",
        "ftp://localhost:6006",
    ],
)
def test_external_endpoint_refused(monkeypatch, caplog, endpoint):
    set_endpoint(monkeypatch, endpoint)
    calls = record_calls(monkeypatch)
    with caplog.at_level(logging.WARNING):
        assert tracing.setup_tracing() is False
    assert calls == []
    assert tracing._done is False
    assert "refus" in caplog.text.lower()


@pytest.mark.parametrize("var", ["LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2"])
def test_external_tracing_env_is_forced_off(monkeypatch, caplog, var):
    set_endpoint(monkeypatch, "http://phoenix:6006")
    monkeypatch.setenv(var, "true")
    calls = record_calls(monkeypatch)
    with caplog.at_level(logging.WARNING):
        assert tracing.setup_tracing() is True
    assert os.environ["LANGSMITH_TRACING"] == "false"
    assert os.environ["LANGCHAIN_TRACING_V2"] == "false"
    assert "external tracing" in caplog.text.lower()
    assert calls == ["http://phoenix:6006"]


def test_external_tracing_forced_off_even_without_endpoint(monkeypatch):
    set_endpoint(monkeypatch, "")
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    assert tracing.setup_tracing() is False
    assert os.environ["LANGSMITH_TRACING"] == "false"


def test_no_warning_when_external_tracing_already_off(monkeypatch, caplog):
    set_endpoint(monkeypatch, "http://phoenix:6006")
    record_calls(monkeypatch)
    with caplog.at_level(logging.WARNING):
        tracing.setup_tracing()
    assert "external tracing" not in caplog.text.lower()


def test_import_has_no_side_effects(monkeypatch):
    # Unit tests run with no endpoint configured: nothing is instrumented.
    monkeypatch.delenv("PHOENIX_COLLECTOR_ENDPOINT", raising=False)
    get_settings.cache_clear()
    assert tracing.setup_tracing() is False


def test_disable_covers_all_external_vars(monkeypatch):
    for var in ("LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2", "LANGCHAIN_TRACING"):
        monkeypatch.setenv(var, "true")
    monkeypatch.setenv("LANGSMITH_ENDPOINT", "https://api.smith.langchain.com")
    tracing._disable_external_tracing()
    assert os.environ["LANGSMITH_TRACING"] == "false"
    assert os.environ["LANGCHAIN_TRACING_V2"] == "false"
    assert os.environ["LANGCHAIN_TRACING"] == "false"
    assert "LANGSMITH_ENDPOINT" not in os.environ


def test_answer_import_disables_external_tracing(monkeypatch):
    import importlib

    import kmu_rag.answer as answer
    monkeypatch.setenv("LANGCHAIN_TRACING", "true")
    importlib.reload(answer)
    assert os.environ["LANGCHAIN_TRACING"] == "false"
