"""Page registry: streamlit_app.py registers its ``st.Page`` objects every run so other modules (the tour)
can ``st.switch_page`` to them by key without importing the app script.

The registry lives in the session state (``st.Page`` objects belong to one script run of one session) and the
functions take an explicit mapping so they are testable with a plain dict.
"""
from __future__ import annotations

from typing import Any, MutableMapping

_KEY = "_nav_pages"


def _store(state: MutableMapping | None) -> MutableMapping:
    if state is None:
        import streamlit as st
        state = st.session_state
    return state


def register(pages: dict[str, Any], state: MutableMapping | None = None) -> None:
    _store(state)[_KEY] = dict(pages)


def get(key: str, state: MutableMapping | None = None) -> Any | None:
    return (_store(state).get(_KEY) or {}).get(key)
