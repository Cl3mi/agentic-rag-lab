"""Demo catalogue: one-click questions that show each route; sidebar renderer."""
from __future__ import annotations

from dataclasses import dataclass
from typing import MutableMapping

import streamlit as st


@dataclass(frozen=True)
class DemoQuestion:
    key: str
    label: str
    role: str
    question: str
    expected_route: str


DEMO_QUESTIONS = [
    DemoQuestion("pdf", "📄 Dokument (PDF)", "user",
                 "Wie viele Krankenstandstage bekommen Mitarbeitende pro Jahr?", "internal"),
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
                 "Gibt es bei Electric Inc eine Firmenwagen-Regelung?", "none"),
]


def queue_question(state: MutableMapping, item: DemoQuestion) -> None:
    """Button callback: switch role and queue the question for the chat page's next run."""
    state["role"] = item.role
    state["queued_question"] = item.question


def take_queued_question(state: MutableMapping) -> str | None:
    return state.pop("queued_question", None)


def render_sidebar() -> None:
    with st.sidebar:
        st.divider()
        st.subheader("Demo-Fragen")
        st.caption("Ein Klick stellt die Frage – mit passender Rolle.")
        for item in DEMO_QUESTIONS:
            st.button(item.label, key=f"demo_{item.key}", width="stretch",
                      on_click=queue_question, args=(st.session_state, item), help=item.question)
