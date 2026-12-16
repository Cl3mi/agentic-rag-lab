from pathlib import Path

from kmu_rag.settings import get_settings


def test_defaults_and_env_override(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "llama3.2:1b")
    monkeypatch.setenv("IMAP_PORT", "1143")
    get_settings.cache_clear()
    s = get_settings()
    assert s.llm_model == "llama3.2:1b"
    assert s.imap_port == 1143
    assert s.judge_model == "qwen2.5:7b"
    assert s.embed_model_base == "intfloat/multilingual-e5-base"
    assert isinstance(s.data_dir, Path)
    assert s.mattermost_public_url == "http://localhost:8065"
    assert s.sync_interval_s == 300


def test_empty_env_values_mean_default(monkeypatch):
    monkeypatch.setenv("IMAP_PORT", "")
    monkeypatch.setenv("SYNC_INTERVAL_S", "")
    monkeypatch.setenv("LLM_MODEL", "")
    get_settings.cache_clear()
    s = get_settings()
    assert s.imap_port == 3143
    assert s.sync_interval_s == 300
    assert s.llm_model == "llama3.2:3b"
