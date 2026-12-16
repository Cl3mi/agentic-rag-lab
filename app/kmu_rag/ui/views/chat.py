"""Chat page: questions go through answer(); every answer shows sources, Entscheidungsweg, feedback."""
from __future__ import annotations

import logging

import streamlit as st

from kmu_rag.answer import answer
from kmu_rag.settings import get_settings
from kmu_rag.ui import demo, theme, tour, tour_view
from kmu_rag.ui.components import render_answer
from kmu_rag.ui.state import (ROLE_LABELS, current_preset, friendly_error, indexed_source_count, md_escape,
                              sync_chat_role)

log = logging.getLogger(__name__)


def render() -> None:
    role = sync_chat_role()  # drops history produced under another role
    preset = current_preset()
    sources = indexed_source_count(preset.index_key(), role)
    theme.hero("Agentenbasiertes RAG · KMU-Wissensassistent", "Fragen an die Wissensbasis",
               "Mehrere Agenten wählen Quelle, prüfen Belege und begründen jede Antwort.",
               chips=[("Modell", get_settings().llm_model), ("Preset", preset.name),
                      ("Rolle", ROLE_LABELS[role]), ("Index", "–" if sources is None else f"{sources} Quellen")])
    st.caption(f"Angemeldet als **{ROLE_LABELS[role]}** · Preset **{md_escape(preset.name)}** · "
               "alle Daten bleiben im lokalen Netzwerk")
    messages = st.session_state.setdefault("messages", [])
    in_tour = tour.is_active(st.session_state)
    if not messages and not in_tour and not st.session_state.get("queued_question"):
        tour_view.render_start_card()
    for message in messages:
        with st.chat_message(message["role"]):
            if message["role"] == "user":
                st.text(message["content"])
            elif "error" in message:
                st.error(message["error"])
            elif message["result"].role == role:  # defence in depth: never show another role's answer
                render_answer(message["result"], expanded=in_tour)

    # st.chat_input is None on every run that is not a submit; a demo button queues its question
    # (and role) in session state, taken exactly once here after sync_chat_role() reset the chat.
    question = st.chat_input("Frage an die Wissensbasis …", key="chat_input") or demo.take_queued_question(
        st.session_state)
    if not question:
        return
    messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.text(question)
    with st.chat_message("assistant"):
        with st.spinner("Die Agenten arbeiten …"):
            try:
                result = answer(question, role=role, config=preset)
            except Exception as exc:  # FinetunedModelMissing, LLM outage, ...: message only, no traceback
                log.exception("answer() failed")
                messages.append({"role": "assistant", "error": friendly_error(exc)})
                st.rerun()
                return
    messages.append({"role": "assistant", "result": result})
    st.rerun()
