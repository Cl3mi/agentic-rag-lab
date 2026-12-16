"""Streamlit rendering of the showcase visuals. Only constants and numbers reach the page (see flow.py)."""
from __future__ import annotations

import altair as alt
import streamlit as st

from kmu_rag.settings import get_settings
from kmu_rag.types import AnswerResult
from kmu_rag.ui import flow, theme
from kmu_rag.ui.palette import HAIRLINE, INK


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
            rows = flow.timeline_chart_rows(result)
            if rows:
                st.caption("Dauer je Schritt (ms)")
                st.altair_chart(timeline_chart(rows), width="stretch")


def timeline_chart(rows: list[dict]) -> alt.Chart:
    """Horizontal bars in execution order, coloured per agent, full step names, ms label at the bar end."""
    names = [r["Schritt"] for r in rows]
    bars = alt.Chart(alt.Data(values=rows)).encode(
        y=alt.Y("Schritt:N", sort=names, title=None, axis=alt.Axis(labelLimit=420, labelFontSize=13, labelColor=INK)),
        x=alt.X("ms:Q", title="ms", axis=alt.Axis(gridColor=HAIRLINE)))
    chart = (bars.mark_bar(size=18).encode(color=alt.Color("Schritt:N", legend=None, sort=names,
                                                         scale=alt.Scale(domain=names, range=[r["Farbe"] for r in rows])),
                                           tooltip=["Schritt:N", "ms:Q"])
             + bars.mark_text(align="left", dx=4, fontSize=12, color=INK).encode(text=alt.Text("ms:Q", format=",d")))
    return chart.properties(height=34 * len(rows) + 30).configure_view(stroke=None)


def render_tech(result: AnswerResult, expanded: bool = False) -> None:
    with st.container(key=f"tech_{result.id}"):
        with st.expander("Technische Details", expanded=expanded):
            theme.fact_grid(flow.tech_facts(result, get_settings().llm_model))
