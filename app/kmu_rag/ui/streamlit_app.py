"""Minimal chat UI (M1). M6 replaces it with the full UI."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # make `kmu_rag` importable under streamlit

import streamlit as st

from kmu_rag.answer import answer
from kmu_rag.config import DEFAULT_PRESET
from kmu_rag.types import ROLES

st.set_page_config(page_title="KMU-Wissensassistent", page_icon="📚", layout="wide")
st.title("KMU-Wissensassistent")

with st.sidebar:
    role = st.selectbox("Rolle", ROLES, format_func=lambda r: {"manager": "Manager", "user": "User"}[r])
    st.caption(f"Konfiguration: {DEFAULT_PRESET}")
    if st.button("Chat leeren"):
        st.session_state.messages = []

if "messages" not in st.session_state:
    st.session_state.messages = []

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        for source in message.get("sources", []):
            st.caption(f"[{source['index']}] {source['title']} ({source['type']})")

if question := st.chat_input("Ihre Frage …"):
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        with st.spinner("Suche und Antwortgenerierung …"):
            result = answer(question, role=role)
        st.markdown(result.answer)
        sources = [s.__dict__ for s in result.sources]
        for source in sources:
            st.caption(f"[{source['index']}] {source['title']} ({source['type']})")
        st.caption(f"{result.latency_ms} ms · {result.runs} Durchlauf/Durchläufe")
    st.session_state.messages.append({"role": "assistant", "content": result.answer, "sources": sources})
