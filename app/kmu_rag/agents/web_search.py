"""Web Search Agent: queries the local SearXNG instance.

Only the user's ORIGINAL question (``state["original_question"]``) leaves the process. The
reflector's rewritten ``state["question"]`` is derived by an LLM that processed internal context
(a poisoned mail/chat chunk could steer it), so it only serves internal retrieval and is never
sent to SearXNG. Retrieved internal text, the reflector's free-text reason and role-restricted
content are never part of the query either.
"""
from __future__ import annotations

import logging
import re
from contextvars import ContextVar
from urllib.parse import urlparse

import httpx
from langchain_core.documents import Document

from kmu_rag.agents.steps import StepTimer, add_step
from kmu_rag.settings import get_settings
from kmu_rag.types import ROLES

log = logging.getLogger(__name__)

MAX_RESULTS = 10
MAX_SNIPPET_CHARS = 1000
MAX_TITLE_CHARS = 200
MAX_QUERY_CHARS = 500
TIMEOUT_SECONDS = 10.0

_CONTROL_CHARS = re.compile(r"\x1b\[[0-9;]*[A-Za-z]|[\x00-\x08\x0b-\x1f\x7f-\x9f]")
# Failure reason of the most recent search() in this context (read by the node).
_last_error: ContextVar[str | None] = ContextVar("web_search_last_error", default=None)


def _clean(value: object, limit: int) -> str:
    text = _CONTROL_CHARS.sub("", value if isinstance(value, str) else "")
    return text.strip()[:limit]


def _is_http_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def search(query: str, n: int = 5, *, transport: httpx.BaseTransport | None = None) -> list[Document]:
    """Return public web results as Documents; never raises (failures give [])."""
    _last_error.set(None)
    query = _clean(query, MAX_QUERY_CHARS)
    if not query:
        return []
    n = max(0, min(n, MAX_RESULTS))
    base = get_settings().searxng_url.rstrip("/")
    try:
        with httpx.Client(timeout=TIMEOUT_SECONDS, follow_redirects=False, transport=transport) as client:
            response = client.get(f"{base}/search", params={"q": query, "format": "json"})
        response.raise_for_status()
        results = response.json().get("results", [])
        if not isinstance(results, list):
            raise ValueError("'results' is not a list")
    except (httpx.HTTPError, ValueError, AttributeError) as exc:
        log.warning("SearXNG unreachable or invalid response: %s", exc)
        _last_error.set(type(exc).__name__)
        return []
    docs: list[Document] = []
    for res in results:
        if len(docs) >= n:
            break
        if not isinstance(res, dict):
            continue
        url = res.get("url")
        if not isinstance(url, str) or not _is_http_url(url.strip()):
            continue
        url = url.strip()
        title = _clean(res.get("title"), MAX_TITLE_CHARS) or url
        snippet = _clean(res.get("content"), MAX_SNIPPET_CHARS)
        docs.append(Document(
            page_content=f"{title}\n{snippet}".strip(),
            metadata={"source_id": f"web:{url}", "source_type": "web", "title": title, "url": url,
                      "access_roles": list(ROLES), "chunk_id": f"web:{url}#0", "heading_path": "",
                      "entities": {}, "page": None}))
    return docs


def web_search_node(state: dict) -> dict:
    timer = StepTimer()
    _last_error.set(None)
    # original_question only; the rewrite may be influenced by internal text. The fallback to
    # "question" exists for states built without an original (initial_state always sets both).
    docs = search(state.get("original_question") or state["question"])
    error = _last_error.get()
    if docs:
        detail = f"Web-Search-Agent: {len(docs)} Ergebnisse über SearXNG"
    elif error:
        detail = f"Web-Search-Agent: SearXNG-Anfrage fehlgeschlagen ({error})"
    else:
        detail = "Web-Search-Agent: keine Ergebnisse (SearXNG nicht erreichbar oder keine Treffer)"
    data: dict = {"results": len(docs)}
    if error:
        data["error"] = error
    return {"documents": docs, "steps": add_step(state, "web_search", detail, timer, **data)}
