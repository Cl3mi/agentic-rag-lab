"""Rendering of the guided screenshot tour: halt banner (top of the main area), sidebar/chat entry points.

Selector contract (used by scripts/verify_tour.py): ``st-key-tour_banner`` (whole banner), ``tour_progress``,
``tour_status`` (text "Antwort wird erzeugt …" / "Bereit für Screenshot" / "Fehler bei der Antwort"),
buttons ``tour_next`` ``tour_prev`` ``tour_rerun`` ``tour_stop``, toggle ``tour_focus``, ``tour_start`` (sidebar),
``tour_start_card`` (empty chat page), ``tour_download`` (final step). All markup comes from ``theme``.
"""
from __future__ import annotations

import streamlit as st

from kmu_rag.ui import theme, tour

STATUS_TEXT = {"busy": ("Antwort wird erzeugt …", "warn"), "ready": ("Bereit für Screenshot", "ok"),
               "error": ("Fehler bei der Antwort", "err")}
DOWNLOAD_NAME = "abbildungsverzeichnis.txt"


def render_sidebar_entry() -> None:
    active = tour.is_active(st.session_state)
    st.button("🎬 Screenshot-Tour starten", key="tour_start", type="primary", width="stretch",
              on_click=tour.start, args=(st.session_state,), disabled=active,
              help="Führt in 14 Haltepunkten durch alle Funktionen – mit Bildunterschriften für den Bericht.")


def render_start_card() -> None:
    """Prominent entry on the empty chat page (hidden while a tour runs)."""
    if tour.is_active(st.session_state):
        return
    with st.container(key="tour_card"):
        theme.section_title("Geführte Screenshot-Tour")
        st.markdown("In **14 Haltepunkten** führt die Tour durch Architektur, Wissensbasis, alle Agentenrouten, "
                    "Zugriffsschutz und Evaluation. Zu jedem Haltepunkt gibt es eine Checkliste und eine "
                    "fertige Bildunterschrift für den Bericht.")
        st.button("🎬 Screenshot-Tour starten", key="tour_start_card", type="primary",
                  on_click=tour.start, args=(st.session_state,))


def _final_block() -> None:
    theme.tour_caption_label("Abbildungsverzeichnis (zum Kopieren)")
    st.code(tour.figure_list(), language=None)
    names = "\n".join(f"{tour.file_name(i)}  ←  Abbildung {i + 1}" for i in range(tour.TOTAL))
    st.caption(tour.FIGURE_FOLDER_HINT)
    st.code(names, language=None)
    st.download_button("⬇ Abbildungsverzeichnis herunterladen (.txt)", data=tour.figure_list(),
                       file_name=DOWNLOAD_NAME, mime="text/plain", key="tour_download")


def render_banner() -> str | None:
    """Draw the halt banner for the current step; returns the status ("busy"/"ready"/"error") or None."""
    state = st.session_state
    step = tour.current(state)
    if step is None:
        return None
    number, total = tour.progress(state)
    status = tour.status(state)
    focus = bool(state.get("tour_focus"))
    if focus:
        theme.focus_mode()
    ran = state["tour"]["ran"]
    done = [i for i, s in enumerate(tour.STEPS) if s.key in ran and i != number - 1]
    with st.container(key="tour_banner"):
        theme.tour_head(f"HALTEPUNKT {number} / {total}", step.title, step.eyebrow)
        with st.container(key="tour_progress"):
            theme.progress_rail(number - 1, total, done)
        if not focus:
            theme.tour_goal(step.goal, step.shot_checklist)
            theme.tour_caption_label("Bildunterschrift (zum Kopieren)")
            st.code(step.caption, language=None, wrap_lines=True)
            if step.key == "summary":
                _final_block()
        cols = st.columns([1, 1, 1.3, 1, 1.3, 2])
        cols[0].button("← Zurück", key="tour_prev", on_click=tour.prev, args=(state,), disabled=number <= 1,
                       width="stretch")
        cols[1].button("Weiter →", key="tour_next", type="primary", on_click=tour.next, args=(state,),
                       disabled=number >= total, width="stretch")
        if step.kind == "ask":
            cols[2].button("Frage erneut stellen", key="tour_rerun", on_click=tour.rerun, args=(state,),
                           width="stretch")
        elif step.auto_live_eval:
            cols[2].button("Testlauf erneut starten", key="tour_rerun", on_click=tour.rerun, args=(state,),
                           width="stretch")
        cols[3].button("Tour beenden", key="tour_stop", on_click=tour.stop, args=(state,), width="stretch")
        cols[4].toggle("Fokus-Modus", key="tour_focus",
                       help="Blendet Seitenleiste und Streamlit-Leiste aus, damit der Inhalt sauber "
                            "fotografiert werden kann.")
        with cols[5]:
            with st.container(key="tour_status"):
                text, kind = STATUS_TEXT[status]
                theme.status_pill(text, kind)
    return status


def settle(was_status: str | None) -> None:
    """After the page ran: if the banner was drawn while content was still being produced and it is done now
    (e.g. the live evaluation run), rerun once so the status pill flips to "Bereit für Screenshot"."""
    if was_status == "busy" and tour.status(st.session_state) != "busy":
        st.rerun()
