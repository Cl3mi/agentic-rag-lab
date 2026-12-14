"""Streamlit rendering of the showcase visuals. Only constants and numbers reach the page (see flow.py)."""
from __future__ import annotations

import streamlit as st

from kmu_rag.settings import get_settings
from kmu_rag.types import AnswerResult
from kmu_rag.ui import flow
from kmu_rag.ui.state import md_escape


def render_badges(result: AnswerResult) -> None:
    badges = flow.source_badges(result)
    with st.container(key=f"badges_{result.id}"):
        if not badges:
            return
        st.markdown(" ".join(f":{b.color}-badge[{b.label} · {b.count}]" for b in badges))


def render_flow(result: AnswerResult) -> None:
    with st.container(key=f"flow_{result.id}"):
        with st.expander("Agenten-Ablauf", expanded=True):
            st.graphviz_chart(flow.to_dot(result), width="stretch")
            rows = flow.timeline_rows(result)
            if rows:
                st.caption("Dauer je Schritt (ms)")
                st.bar_chart(rows, x="Schritt", y="ms", horizontal=True, height=40 + 32 * len(rows))


def render_tech(result: AnswerResult, expanded: bool = False) -> None:
    with st.container(key=f"tech_{result.id}"):
        with st.expander("Technische Details", expanded=expanded):
            for label, value in flow.tech_facts(result, get_settings().llm_model):
                st.markdown(f"**{label}:** {md_escape(value)}")
