"""Runtime settings from environment variables (.env supported)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv


def _env(name: str, default: str) -> str:
    value = os.environ.get(name)
    return default if value is None or value == "" else value


@dataclass(frozen=True)
class Settings:
    ollama_url: str
    llm_model: str
    judge_model: str
    embed_model_base: str
    embed_model_finetuned: str
    reranker_model: str
    data_dir: Path
    var_dir: Path
    sources_yaml: Path
    imap_host: str
    imap_port: int
    imap_user: str
    imap_password: str
    mattermost_url: str
    mattermost_public_url: str
    mattermost_token: str
    mattermost_team: str
    searxng_url: str
    phoenix_endpoint: str
    roundcube_url: str
    sync_interval_s: int
    results_dir: Path


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    load_dotenv(override=False)
    return Settings(
        ollama_url=_env("OLLAMA_URL", "http://localhost:11434"),
        llm_model=_env("LLM_MODEL", "llama3.2:3b"),
        judge_model=_env("JUDGE_MODEL", "qwen2.5:7b"),
        embed_model_base=_env("EMBED_MODEL_BASE", "intfloat/multilingual-e5-base"),
        embed_model_finetuned=_env("EMBED_MODEL_FINETUNED", "models/e5-electric-ft"),
        reranker_model=_env("RERANKER_MODEL", "BAAI/bge-reranker-base"),
        data_dir=Path(_env("DATA_DIR", "data")),
        var_dir=Path(_env("VAR_DIR", "var")),
        sources_yaml=Path(_env("SOURCES_YAML", "sources.yaml")),
        imap_host=_env("IMAP_HOST", "localhost"),
        imap_port=int(_env("IMAP_PORT", "3143")),
        imap_user=_env("IMAP_USER", "wissen@electric-inc.local"),
        imap_password=_env("IMAP_PASSWORD", "wissen"),
        mattermost_url=_env("MATTERMOST_URL", "http://localhost:8065"),
        mattermost_public_url=_env("MATTERMOST_PUBLIC_URL", "http://localhost:8065"),
        mattermost_token=_env("MATTERMOST_TOKEN", ""),
        mattermost_team=_env("MATTERMOST_TEAM", "electric-inc"),
        searxng_url=_env("SEARXNG_URL", "http://localhost:8080"),
        phoenix_endpoint=_env("PHOENIX_COLLECTOR_ENDPOINT", ""),
        roundcube_url=_env("ROUNDCUBE_URL", "http://localhost:8082"),
        sync_interval_s=int(_env("SYNC_INTERVAL_S", "300")),
        results_dir=Path(_env("RESULTS_DIR", "results/final")),
    )
