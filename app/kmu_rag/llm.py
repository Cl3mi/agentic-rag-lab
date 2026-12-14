"""Local LLM access (Ollama only - no cloud models)."""
from __future__ import annotations

import json
import os
import re
from typing import Callable

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from kmu_rag.settings import get_settings



def _timeout_from_env(value: str | None, default: float = 120) -> float:
    """Request timeout in seconds; ``LLM_TIMEOUT_S`` raises it for slow CPU-only setups (the demo uses 600)."""
    try:
        seconds = float(value) if value else default
    except ValueError:
        return default
    return seconds if seconds > 0 else default


LLM_TIMEOUT_S = _timeout_from_env(os.environ.get("LLM_TIMEOUT_S"))  # so a hung Ollama cannot block the UI forever
# httpx's timeout is per read, not a total deadline: a small model that runs away in JSON mode (endless
# whitespace/tokens) never trips it (seen live: one 605 s rewrite call). Cap the generated tokens instead.
NUM_PREDICT_JSON = 768
NUM_PREDICT_TEXT = 1536

_factory: Callable[..., BaseChatModel] | None = None


def set_chat_factory(factory: Callable[..., BaseChatModel] | None) -> None:
    global _factory
    _factory = factory


def get_chat(json_mode: bool = False, model: str | None = None, temperature: float = 0.0) -> BaseChatModel:
    if _factory is not None:
        return _factory(json_mode=json_mode, model=model, temperature=temperature)
    from langchain_ollama import ChatOllama

    s = get_settings()
    kwargs = {"format": "json"} if json_mode else {}
    return ChatOllama(model=model or s.llm_model, base_url=s.ollama_url, temperature=temperature,
                      num_predict=NUM_PREDICT_JSON if json_mode else NUM_PREDICT_TEXT,
                      client_kwargs={"timeout": LLM_TIMEOUT_S}, **kwargs)


def _parse(content: str) -> dict | None:
    try:
        value = json.loads(content)
        return value if isinstance(value, dict) else None
    except (json.JSONDecodeError, TypeError):
        pass
    match = re.search(r"\{.*\}", content or "", re.DOTALL)
    if match:
        try:
            value = json.loads(match.group(0))
            return value if isinstance(value, dict) else None
        except json.JSONDecodeError:
            return None
    return None


def invoke_json(chat: BaseChatModel, system: str, user: str, default: dict) -> dict:
    message = chat.invoke([SystemMessage(content=system), HumanMessage(content=user)])
    parsed = _parse(getattr(message, "content", ""))
    return parsed if parsed is not None else dict(default)
