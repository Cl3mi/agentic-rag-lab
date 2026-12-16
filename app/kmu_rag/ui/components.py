"""Rendering of one answer: text, source cards, Entscheidungsweg, feedback.

No ``unsafe_allow_html`` anywhere: all text from documents/LLM/web/feedback is escaped or shown via
``st.text``/``st.code``. File links only for sources of the answer being rendered.
"""
from __future__ import annotations

import logging

import streamlit as st

from kmu_rag import feedback
from kmu_rag.types import AnswerResult, Source, Step
from kmu_rag.ui import theme
from kmu_rag.ui.flow import STEP_LABELS, dedupe_detail
from kmu_rag.ui.flow_view import render_badges, render_flow, render_tech
from kmu_rag.ui.state import (md_escape, resolve_file, role_badge, safe_web_url, strip_markdown_images,
                              visible_sources)

TYPE_ICONS = {"pdf": "📄", "text": "📝", "csv": "📊", "sql": "🗄️", "mail": "✉️", "chat": "💬", "web": "🌐"}
TYPE_LABELS = {"pdf": "Dokument", "text": "Dokument", "csv": "CSV-Daten", "sql": "Datenbank",
               "mail": "E-Mail", "chat": "Chat", "web": "Web"}
ROUTE_LABELS = theme.ROUTE_LABELS
log = logging.getLogger(__name__)
CHECK = {True: "✅", False: "❌"}


def render_answer(result: AnswerResult, expanded: bool = False) -> None:
    """``expanded`` (tour mode) opens every expander so a screenshot shows all details."""
    with st.container(key=f"answer_{result.id}"):
        theme.route_chip(result.route)
        theme.kpi_row([("Latenz", f"{result.latency_ms / 1000:.1f} s", ""), ("Schritte", len(result.steps), ""),
                       ("Läufe", result.runs, "Reflektor"), ("Quellen", len(visible_sources(result)), "")])
        st.markdown(strip_markdown_images(result.answer))
        if result.gave_up:
            st.warning("Der Reflektor-Agent konnte nach drei Durchläufen keine ausreichend belegte "
                       "Antwort finden.")
        st.caption(f"Route: {ROUTE_LABELS.get(result.route, md_escape(result.route))} · "
                   f"Durchläufe: {result.runs} · Antwortzeit: {result.latency_ms / 1000:.1f} s · "
                   f"Preset: {md_escape(result.config_name)}")
        if result.fallback_from:
            st.caption("Hinweis: feinabgestimmtes Embedding nicht installiert – Basis-Embedding wird verwendet.")
        render_badges(result)
        render_sources(result)
        render_flow(result)
        render_tech(result, expanded=expanded)
        render_steps(result, expanded=expanded)
        render_feedback(result)


def _render_source_card(result: AnswerResult, source: Source) -> None:
    with st.container(border=True, key=f"source_{result.id}_{source.index}"):
        icon = TYPE_ICONS.get(source.type, "📄")
        theme.source_meta(source.source_id, source.type)
        st.markdown(f"**[{source.index}] {icon} {md_escape(source.title)}**  \n"
                    f"{TYPE_LABELS.get(source.type, md_escape(source.type))} · {role_badge(source.access_roles)}"
                    + (f" · Score {source.score:.3f}" if source.score is not None else ""))
        st.text(source.snippet)
        tags = [f"{label}: {value}" for label, values in source.entities.items() for value in values[:3]]
        if tags:
            st.caption(md_escape(" · ".join(tags[:8])))
        url = safe_web_url(source.url)
        if url:
            # Mail/chat originals open in Roundcube/Mattermost; web results show their own address.
            label = "Original öffnen ↗" if source.type in ("mail", "chat") else md_escape(url)
            st.markdown(f"[{label}]({url})")
        elif not source.url and result.role in source.access_roles:
            path = resolve_file(source.source_id)
            if path is not None:
                st.download_button("Datei herunterladen", data=path.read_bytes(), file_name=path.name,
                                   key=f"dl_{result.id}_{source.index}")


def render_sources(result: AnswerResult) -> None:
    sources = visible_sources(result)
    if not sources:
        return
    with st.container(key=f"sources_{result.id}"):
        with st.expander(f"Quellen ({len(sources)})", expanded=True):
            for source in sources:
                _render_source_card(result, source)


def _step_line(i: int, step: Step) -> str:
    label = STEP_LABELS.get(step.name, step.name)
    detail = dedupe_detail(label, step.detail)
    line = f"**{i}. {md_escape(label)}**" + (f" – {md_escape(detail)}" if detail else "") + f" _({int(step.ms)} ms)_"
    if step.name == "reflect":
        d = step.data
        line += (f"  \n  belegt {CHECK[bool(d.get('grounded'))]} · relevant {CHECK[bool(d.get('relevant'))]}"
                 f" · vollständig {CHECK[bool(d.get('complete'))]}")
    return line


def render_steps(result: AnswerResult, expanded: bool = False) -> None:
    with st.container(key=f"steps_{result.id}"):
        with st.expander("Entscheidungsweg", expanded=expanded):
            st.markdown(f"**Route:** {ROUTE_LABELS.get(result.route, md_escape(result.route))}"
                        + (f" – {md_escape(result.route_reason)}" if result.route_reason else ""))
            for i, step in enumerate(result.steps, start=1):
                st.markdown(_step_line(i, step))
                # Only the LLM-written analysis code is shown; generate.context and
                # data_analysis.technical_error are deliberately never rendered.
                if step.name == "data_analysis" and isinstance(step.data.get("code"), str) and step.data["code"]:
                    st.code(step.data["code"], language="python")
            total = sum(int(s.ms) for s in result.steps)
            st.caption(f"Summe der Schritte: {total} ms · Gesamtlatenz: {result.latency_ms} ms")


def render_feedback(result: AnswerResult) -> None:
    given = st.session_state.setdefault("feedback_given", {})
    with st.container(key=f"feedback_{result.id}"):
        if result.id in given:
            st.success(f"Danke für Ihr Feedback ({'👍' if given[result.id] == 'up' else '👎'})")
            return
        comment_col, up_col, down_col = st.columns([6, 1, 1])
        comment = comment_col.text_input("Kommentar (optional)", key=f"fb_comment_{result.id}",
                                         label_visibility="collapsed",
                                         placeholder="Kommentar zur Antwort (optional)")
        for col, rating, label in ((up_col, "up", "👍"), (down_col, "down", "👎")):
            if col.button(label, key=f"fb_{rating}_{result.id}", use_container_width=True):
                try:
                    feedback.record(result, rating, comment)
                except (OSError, ValueError):
                    log.warning("feedback could not be saved", exc_info=True)
                    st.error("Das Feedback konnte nicht gespeichert werden. Bitte später erneut versuchen.")
                    return
                given[result.id] = rating
                st.rerun()
