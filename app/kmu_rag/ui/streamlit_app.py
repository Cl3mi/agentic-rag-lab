"""Streamlit entry point: uv run streamlit run app/kmu_rag/ui/streamlit_app.py"""
from __future__ import annotations

import sys
from pathlib import Path

_APP_DIR = Path(__file__).resolve().parents[2]  # .../app
if str(_APP_DIR) not in sys.path:
    sys.path.insert(0, str(_APP_DIR))

import streamlit as st  # noqa: E402

from kmu_rag import config as cfgmod  # noqa: E402
from kmu_rag.types import ROLES  # noqa: E402
from kmu_rag.settings import get_settings  # noqa: E402
from kmu_rag.ui import demo, nav, state, theme, tour, tour_view  # noqa: E402
from kmu_rag.ui.views import architecture, chat, evaluation, feedback_view, knowledge  # noqa: E402

st.set_page_config(page_title="KMU-Wissensassistent", page_icon="💡", layout="wide")
theme.inject_theme()
state.init_tracing()
state.ensure_background_sync()

with st.sidebar:
    theme.brand("KMU-Wissensassistent", [
        ("Modus", "Experte" if st.session_state.get("expert_mode") else "Standard"),
        ("Modell", get_settings().llm_model), ("Daten", "lokal")])
    st.radio("Rolle", list(ROLES)[::-1], format_func=lambda r: state.ROLE_LABELS[r], key="role",
             on_change=state.reset_chat, help="Bestimmt, auf welche Dokumente die Agenten zugreifen dürfen.")
    st.toggle("Expertenmodus", key="expert_mode", help="Erlaubt die Auswahl einer Pipeline-Konfiguration.")
    if st.session_state.get("expert_mode"):
        names = state.available_presets()
        st.selectbox("Pipeline-Preset", names, index=names.index(cfgmod.DEFAULT_PRESET), key="preset",
                     help="R0–R4: Retrieval-Ablation · S0: Prototyp (Zwischenbericht) · "
                          "S1: Agenten ohne Reflektor · S2: vollständiges System")
    st.button("Chat leeren", key="clear_chat", on_click=state.reset_chat)
    tour_view.render_sidebar_entry()
    demo.render_sidebar(disabled=tour.is_active(st.session_state))

chat_page = st.Page(chat.render, title="Chat", icon="💬", url_path="chat", default=True)
pages = {
    "chat": chat_page,
    "knowledge": st.Page(knowledge.render, title="Wissensbasis", icon="📚", url_path="wissensbasis"),
    "architecture": st.Page(architecture.render, title="Architektur", icon="🧭", url_path="architektur"),
    "evaluation": st.Page(evaluation.render, title="Evaluation", icon="📊", url_path="evaluation"),
    "feedback": st.Page(feedback_view.render, title="Feedback", icon="👍", url_path="feedback"),
}
nav.register(pages)
page = st.navigation(list(pages.values()))
step = tour.current(st.session_state)
if step is not None and page is not pages[step.page] and tour.needs_switch(st.session_state):
    st.switch_page(pages[step.page])  # once per step entry: no switch loop if the user navigates away
if st.session_state.get("queued_question") and page is not chat_page:
    st.switch_page(chat_page)  # a demo button clicked on another page must ask its question in the chat
banner_status = tour_view.render_banner()
page.run()
tour_view.settle(banner_status)
