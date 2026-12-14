"""Self-hosted Arize Phoenix tracing (replaces the LangSmith cloud from the Zwischenbericht).

All LangChain/LangGraph calls are exported via OpenTelemetry to the local Phoenix container,
so traces (agent decisions, prompts, per-step latency) never leave the company network.

Privacy guarantees (traces contain prompts, retrieved context and answers, including
role-restricted content):

* Off by default: tracing only starts if ``PHOENIX_COLLECTOR_ENDPOINT`` is set. An empty value
  is the off switch, so unit tests never start an exporter.
* The endpoint host must be ``localhost``, ``127.0.0.1`` or the compose service ``phoenix``;
  anything else is refused (``setup_tracing()`` returns False and logs a warning).
* LangSmith / other external tracers are never enabled. ``LANGSMITH_*`` / ``LANGCHAIN_*``
  tracing variables from a developer ``.env`` are overridden: if truthy they are logged and set
  to ``"false"`` for this process (docker-compose already forces them off).
* ``setup_tracing()`` is idempotent and never raises.
"""
from __future__ import annotations

import logging
import os
import threading
from urllib.parse import urlsplit

from kmu_rag.settings import get_settings

log = logging.getLogger(__name__)
PROJECT_NAME = "kmu-rag"
ALLOWED_HOSTS = frozenset({"localhost", "127.0.0.1", "phoenix"})
_EXTERNAL_TRACING_VARS = ("LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2", "LANGCHAIN_TRACING")
_EXTERNAL_ENDPOINT_VARS = ("LANGSMITH_ENDPOINT", "LANGCHAIN_ENDPOINT")
_TRUTHY = {"1", "true", "yes", "on"}
_done = False
_lock = threading.Lock()


def trace_url(endpoint: str) -> str:
    url = endpoint.rstrip("/")
    return url if url.endswith("/v1/traces") else f"{url}/v1/traces"


def is_local_endpoint(endpoint: str) -> bool:
    """True only for http(s) endpoints whose real host is an allowed local one."""
    try:
        parts = urlsplit(endpoint)
        host = parts.hostname
        parts.port  # noqa: B018 - raises ValueError on a malformed port
    except ValueError:
        return False
    return parts.scheme in {"http", "https"} and host in ALLOWED_HOSTS and parts.username is None


def _disable_external_tracing() -> None:
    enabled = [v for v in _EXTERNAL_TRACING_VARS if os.environ.get(v, "").strip().lower() in _TRUTHY]
    if enabled:
        log.warning(
            "External tracing was enabled via %s; forcing it off (traces may contain "
            "role-restricted content and must stay local).",
            ", ".join(enabled),
        )
    if enabled or any(v in os.environ for v in _EXTERNAL_TRACING_VARS):
        for var in _EXTERNAL_TRACING_VARS:
            os.environ[var] = "false"
    for var in _EXTERNAL_ENDPOINT_VARS:  # never leave a cloud endpoint configured
        os.environ.pop(var, None)


def _instrument(endpoint: str) -> None:
    from openinference.instrumentation.langchain import LangChainInstrumentor
    from phoenix.otel import register

    tracer_provider = register(project_name=PROJECT_NAME, endpoint=trace_url(endpoint), batch=True)
    LangChainInstrumentor().instrument(tracer_provider=tracer_provider)


def setup_tracing() -> bool:
    global _done
    try:
        _disable_external_tracing()
        endpoint = get_settings().phoenix_endpoint
        if not endpoint:
            return False
        if not is_local_endpoint(endpoint):
            log.warning(
                "Phoenix tracing refused: endpoint host is not local (allowed: %s).",
                ", ".join(sorted(ALLOWED_HOSTS)),
            )
            return False
        with _lock:
            if _done:
                return True
            _instrument(endpoint)
            _done = True
            return True
    except Exception as exc:  # tracing must never break the app
        log.warning("Phoenix tracing disabled: %s", exc)
        return False
