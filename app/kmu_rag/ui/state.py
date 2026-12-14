"""Shared UI state: background sync (started once per server), preset/role helpers, safe rendering helpers.

Everything that is derived from documents, LLM output, web results or feedback is untrusted: it is
never rendered with ``unsafe_allow_html`` and markdown metacharacters are escaped (``md_escape``).
"""
from __future__ import annotations

import logging
import re
from pathlib import Path
from urllib.parse import urlsplit

import streamlit as st

from kmu_rag import config as cfgmod
from kmu_rag.config import FinetunedModelMissing, PipelineConfig, get_preset
from kmu_rag.ingestion.sync import get_sync_service
from kmu_rag.settings import get_settings
from kmu_rag.tracing import setup_tracing
from kmu_rag.types import ROLES, AnswerResult, Source

log = logging.getLogger(__name__)

ROLE_LABELS = {"user": "Mitarbeiter:in (User)", "manager": "Manager:in"}


def role_badge(access_roles: list[str]) -> str:
    return "🔒 nur Manager" if set(access_roles) == {"manager"} else "👥 alle Rollen"


@st.cache_resource(show_spinner="Wissensbasis wird vorbereitet …")
def ensure_background_sync():
    """Start the background sync once per server process (first pass runs immediately)."""
    service = get_sync_service()
    service.start_background(get_settings().sync_interval_s, run_immediately=True)
    return service


@st.cache_resource
def init_tracing() -> bool:
    """Set up Phoenix tracing once per server process; a missing/unreachable Phoenix never raises."""
    try:
        return setup_tracing()
    except Exception as exc:  # setup_tracing already swallows errors; belt and braces
        log.warning("Tracing setup failed: %s", exc)
        return False


def current_role() -> str:
    """The sidebar's role; anything unknown falls back to the least privileged role."""
    role = st.session_state.get("role", "user")
    return role if role in ROLES else "user"


def reset_chat() -> None:
    st.session_state["messages"] = []
    st.session_state["feedback_given"] = {}
    st.session_state["chat_role"] = current_role()
    for key in ("sync_reports", "sync_at"):  # the sync report may describe manager-only sources
        st.session_state.pop(key, None)


def sync_chat_role() -> str:
    """Return the current role and drop the chat if it was produced under another role.

    A manager's answers may contain manager-only content and must never stay visible after the
    role is switched (also covers switches that happen while another page is shown).
    """
    role = current_role()
    if st.session_state.get("chat_role") != role:
        reset_chat()
    return role


_MD_IMAGE = re.compile(r"!\[[^\]]*\]\((?:[^()]|\([^)]*\))*\)|!\[[^\]]*\]\[[^\]]*\]|<img\b[^>]*>?",
                       re.IGNORECASE)


def strip_markdown_images(text: str) -> str:
    """Remove markdown/HTML images from LLM output so rendering never fetches remote URLs."""
    return _MD_IMAGE.sub("", str(text))


def available_presets() -> list[str]:
    """Preset names usable on this machine: retrieval-only presets that need the fine-tuned model are
    hidden when it is not installed (agent presets S1/S2 fall back to base embeddings by design)."""
    have = Path(get_settings().embed_model_finetuned).exists()
    return [name for name, cfg in cfgmod.PRESETS.items()
            if have or cfg.embedding != "finetuned" or cfg.agents]


def indexed_source_count(index_key: str, role: str) -> int | None:
    """Distinct sources of the already-loaded index that ``role`` may see; None while the index is not
    loaded yet (a hero chip must never trigger an embedding-model load)."""
    from kmu_rag.ingestion import store as store_mod
    store = store_mod._STORES.get(index_key)
    if store is None:
        return None
    try:
        return len({d.metadata.get("source_id") for d in store.all_docs()
                    if d.metadata.get("source_id") and role in d.metadata.get("access_roles", [])})
    except Exception:  # a half-written index must not break the page header
        log.warning("could not count indexed sources", exc_info=True)
        return None


def current_preset() -> PipelineConfig:
    """Selected preset in expert mode, else the default; unknown names fall back to the default."""
    if st.session_state.get("expert_mode"):
        try:
            return get_preset(st.session_state.get("preset", cfgmod.DEFAULT_PRESET))
        except ValueError:
            log.warning("Unknown preset in session state, using default")
    return get_preset(cfgmod.DEFAULT_PRESET)


def resolve_file(source_id: str) -> Path | None:
    """Map ``file:<name>`` to a regular file inside data/documents or data/uploads, else None.

    Only call this for sources of the current role's AnswerResult, never for user-typed ids.
    """
    if not isinstance(source_id, str) or not source_id.startswith("file:"):
        return None
    name = source_id.removeprefix("file:")
    if (not name or name in (".", "..") or "\x00" in name or "/" in name or "\\" in name
            or Path(name).name != name):
        return None
    data_dir = get_settings().data_dir
    for folder in ("documents", "uploads"):
        root = (data_dir / folder).resolve()
        try:
            candidate = (root / name).resolve()
            if candidate.is_relative_to(root) and candidate.is_file():
                return candidate
        except (OSError, ValueError):
            continue
    return None


_MD_SPECIAL = re.compile(r"([\\`*_{}\[\]()<>#+!|~$&])")


def md_escape(text: object) -> str:
    """Escape markdown/HTML metacharacters so untrusted text renders literally."""
    return _MD_SPECIAL.sub(r"\\\1", str(text))


def safe_web_url(url: str | None) -> str | None:
    """Return `url` only if it is a plain http(s) URL that cannot break out of markdown link syntax."""
    if not url or not isinstance(url, str):
        return None
    if re.search(r"[\s()<>\[\]\\`\"']", url):
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return None
    return url


def visible_sources(result: AnswerResult) -> list[Source]:
    """Sources to show: none when the answer is a refusal (last documents are no grounded basis)."""
    return [] if result.gave_up else list(result.sources)


def friendly_error(exc: BaseException) -> str:
    """German user message without paths, tracebacks or exception text."""
    if isinstance(exc, FinetunedModelMissing):
        return ("Für dieses Preset fehlt das feinabgestimmte Embedding-Modell. "
                "Bitte zuerst `make finetune` ausführen oder ein anderes Preset wählen.")
    return "Die Anfrage konnte nicht beantwortet werden. Bitte versuchen Sie es erneut."
