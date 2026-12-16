"""Demo catalogue: one-click questions that show each route; sidebar renderer."""
from __future__ import annotations

from dataclasses import dataclass
from typing import MutableMapping

import streamlit as st

from kmu_rag import config as cfgmod


@dataclass(frozen=True)
class DemoQuestion:
    key: str
    label: str
    role: str
    question: str
    expected_route: str
    preset: str | None = None  # None = the configured default preset


DEMO_QUESTIONS = [
    DemoQuestion("pdf", "📄 Dokument (PDF)", "user",
                 "How many sick days do employees get per year?", "internal"),
    DemoQuestion("mail", "✉️ E-Mail-Thread", "user",
                 "Was steht in der E-Mail zum Angebot für die Stadtwerke Innsbruck?", "internal"),
    DemoQuestion("chat", "💬 Mattermost-Chat", "user",
                 "Was wurde im Chat-Kanal #Allgemein zum Sommerfest geschrieben?", "internal"),
    DemoQuestion("data", "📊 Datenanalyse (CSV)", "user",
                 "Which product category has the highest total revenue in the retail sales data?", "data"),
    DemoQuestion("manager-data", "🔒 Manager-Daten (Spend)", "manager",
                 "Welcher Lieferant hat im Spend-Analysis-Datensatz die höchsten Gesamtkosten?", "data"),
    DemoQuestion("web", "🌐 Websuche", "user", "Wie hoch ist der Großglockner?", "web"),
    DemoQuestion("refusal", "🚫 Nicht beantwortbar", "manager",
                 "Gibt es bei Electric Inc eine Firmenwagen-Regelung?", "none", preset="S2"),
]


def queue_question(state: MutableMapping, item: DemoQuestion, default_preset: str | None = None) -> None:
    """Button callback: switch role and preset, queue the question for the chat page's next run.

    Questions without their own preset run on the default preset (expert mode off), so a preceding
    S2-only question never leaves later questions on S2.
    """
    default = default_preset or cfgmod.DEFAULT_PRESET
    preset = item.preset or default
    state["role"] = item.role
    state["preset"] = preset
    state["expert_mode"] = preset != default
    state["queued_question"] = item.question


def take_queued_question(state: MutableMapping) -> str | None:
    return state.pop("queued_question", None)


def render_sidebar(disabled: bool = False) -> None:
    with st.sidebar:
        st.divider()
        st.subheader("Demo-Fragen")
        st.caption("Während der Screenshot-Tour deaktiviert." if disabled
                   else "Ein Klick stellt die Frage – mit passender Rolle.")
        for item in DEMO_QUESTIONS:
            st.button(item.label, key=f"demo_{item.key}", width="stretch",
                      on_click=queue_question, args=(st.session_state, item), help=item.question,
                      disabled=disabled)
