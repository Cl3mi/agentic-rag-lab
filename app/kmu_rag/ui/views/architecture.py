"""Static architecture page. Constant strings only; nothing from documents, LLM or web reaches it."""
from __future__ import annotations

import streamlit as st

ARCHITECTURE_DOT = """digraph architecture {
  rankdir=LR; bgcolor="transparent";
  node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=11, fillcolor="#f8f9fa"];
  ui [label="Streamlit-UI", fillcolor="#cfe2ff"];
  manager [label="Manager-Agent\\n(Router)", fillcolor="#cfe2ff"];
  retrieval [label="Internal-Retrieval\\n(Hybrid + Rerank)", fillcolor="#d1e7dd"];
  data [label="Data-Analysis\\n(pandas, Sandbox)", fillcolor="#e2d9f3"];
  web [label="Web-Search", fillcolor="#ffe5d0"];
  generator [label="Generator (LLM)", fillcolor="#cfe2ff"];
  reflector [label="Reflektor\\n(max. 3 Läufe)", fillcolor="#fff3cd"];
  docs [label="PDFs / Texte", shape=cylinder];
  tables [label="CSV / SQL", shape=cylinder];
  mail [label="GreenMail\\n(E-Mail)", shape=cylinder];
  chat [label="Mattermost\\n(Chat)", shape=cylinder];
  searx [label="SearXNG", shape=cylinder];
  ollama [label="Ollama (LLM)", fillcolor="#e9ecef"];
  phoenix [label="Phoenix\\n(Tracing)", fillcolor="#e9ecef"];
  ui -> manager;
  manager -> retrieval; manager -> data; manager -> web;
  retrieval -> docs; retrieval -> mail; retrieval -> chat;
  data -> tables;
  web -> searx;
  retrieval -> generator; data -> generator; web -> generator;
  generator -> reflector;
  reflector -> retrieval [label="Umformulierung", style=dashed];
  reflector -> ui [label="Antwort"];
  generator -> ollama [style=dotted];
  manager -> phoenix [style=dotted];
}"""

AGENTS = [
    ("Manager-Agent", "Wählt die Route: interne Wissensbasis, Datenanalyse oder Websuche",
     "Regeln, LLM als Rückfall"),
    ("Internal-Retrieval-Agent", "Sucht in PDFs, Texten, E-Mails und Chats unter Beachtung der Rolle",
     "Hybrid-Suche (Embedding + BM25), Reranker"),
    ("Data-Analysis-Agent", "Beantwortet Fragen zu Tabellen durch generierten Analysecode",
     "pandas in Sandbox"),
    ("Web-Search-Agent", "Holt öffentliche Informationen, wenn intern nichts passt", "SearXNG"),
    ("Generator", "Formuliert die Antwort mit Quellenverweisen", "Ollama"),
    ("Reflektor-Agent", "Prüft Belegtheit, Relevanz und Vollständigkeit; formuliert ggf. um",
     "LLM-Prüfung, max. 3 Läufe"),
]


def render() -> None:
    st.title("🧭 Architektur")
    st.caption("Alle Komponenten laufen lokal; es werden keine Daten an externe Dienste gesendet "
               "(außer der Websuche über die eigene SearXNG-Instanz).")
    st.graphviz_chart(ARCHITECTURE_DOT, width="stretch")
    lines = ["| Agent | Aufgabe | Technik |", "|---|---|---|"]
    lines += [f"| {a} | {b} | {c} |" for a, b, c in AGENTS]
    st.markdown("\n".join(lines))
