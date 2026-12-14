"""Static architecture page. Constant strings only; nothing from documents, LLM or web reaches it."""
from __future__ import annotations

import streamlit as st

from kmu_rag.ui import theme
from kmu_rag.ui.palette import FONT

ARCHITECTURE_DOT = f"""digraph architecture {{
  rankdir=LR; bgcolor="transparent"; nodesep=0.3; ranksep=0.5;
  node [shape=box, style="rounded,filled", fontname="{FONT}", fontsize=11, fillcolor="#FFFFFF", color="#C9C1B2", fontcolor="#14213D", margin="0.16,0.08"];
  edge [fontname="{FONT}", fontsize=9, color="#5C6B80", fontcolor="#5C6B80"];
  ui [label="Streamlit-UI", fillcolor="#FCE8D5", color="#E85D04", penwidth=2];
  manager [label="Manager-Agent\\n(Router)", fillcolor="#DDE7F3", color="#1D4E89"];
  retrieval [label="Internal-Retrieval\\n(Hybrid + Rerank)", fillcolor="#DDE7F3", color="#1D4E89"];
  data [label="Data-Analysis\\n(pandas, Sandbox)", fillcolor="#EBDFF2", color="#7A3E9D"];
  web [label="Web-Search", fillcolor="#F8E3D6", color="#C2410C"];
  generator [label="Generator (LLM)", fillcolor="#E7EBF2", color="#14213D"];
  reflector [label="Reflektor\\n(max. 3 Läufe)", fillcolor="#FCE8D5", color="#E85D04"];
  docs [label="PDFs / Texte", shape=cylinder];
  tables [label="CSV / SQL", shape=cylinder];
  mail [label="GreenMail\\n(E-Mail)", shape=cylinder];
  chat [label="Mattermost\\n(Chat)", shape=cylinder];
  searx [label="SearXNG", shape=cylinder];
  ollama [label="Ollama (LLM)", fillcolor="#F2EDE4"];
  phoenix [label="Phoenix\\n(Tracing)", fillcolor="#F2EDE4"];
  ui -> manager;
  manager -> retrieval; manager -> data; manager -> web;
  retrieval -> docs; retrieval -> mail; retrieval -> chat;
  data -> tables;
  web -> searx;
  retrieval -> generator; data -> generator; web -> generator;
  generator -> reflector;
  reflector -> retrieval [label="Umformulierung", style=dashed, color="#E85D04"];
  reflector -> ui [label="Antwort", color="#E85D04", penwidth=2];
  generator -> ollama [style=dotted];
  manager -> phoenix [style=dotted];
}}"""

# Layered overview: (layer, [(component, technology)]). Constant strings only.
LAYERS = [
    ("Datenquellen", [("PDF / Text", "Dokumente"), ("CSV / SQL", "Tabellen"), ("E-Mail", "GreenMail"),
                      ("Chat", "Mattermost"), ("Web", "SearXNG")]),
    ("Konnektoren", [("Loader & Sync", "Hash-Diff"), ("Upload", "Rollenwahl"), ("Entitäten", "NER-Tags")]),
    ("Index", [("Chunking", "fixed | structure"), ("Embedding", "e5 base | finetuned"), ("Vektorindex", "FAISS + BM25")]),
    ("Retrieval", [("Hybrid-Suche", "dense + BM25"), ("Reranker", "bge-reranker"), ("RBAC-Filter", "Rolle je Quelle")]),
    ("Agenten", [("Manager", "Router"), ("Retrieval + Grader", ""), ("Data-Analysis", "Sandbox"), ("Web-Search", ""),
                 ("Generator", ""), ("Reflektor", "max. 3 Läufe")]),
    ("Oberfläche", [("Streamlit", "Chat · Wissensbasis · Evaluation"), ("Entscheidungsweg", "Flow + Zeitleiste")]),
]
SIDE_RAIL = [("Ollama", "LLM"), ("Phoenix", "Tracing"), ("RBAC", "sources.yaml")]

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
    theme.hero("Systemarchitektur", "Von der Quelle zur belegten Antwort",
               "Alle Komponenten laufen lokal; es werden keine Daten an externe Dienste gesendet "
               "(außer der Websuche über die eigene SearXNG-Instanz).",
               chips=[("Agenten", len(AGENTS)), ("Pipelines", "R0–R4 · S0–S2"), ("Betrieb", "lokal")])
    main_col, rail_col = st.columns([3, 1.4], gap="large")
    with main_col:
        theme.section_title("Schichten")
        theme.layers(LAYERS)
    with rail_col:
        theme.section_title("Begleitdienste")
        theme.layers([("Querschnitt", SIDE_RAIL)], compact=True)
    theme.section_title("Datenfluss der Agenten")
    st.graphviz_chart(ARCHITECTURE_DOT, width="stretch")
    theme.section_title("Agenten")
    lines = ["| Agent | Aufgabe | Technik |", "|---|---|---|"]
    lines += [f"| {a} | {b} | {c} |" for a, b, c in AGENTS]
    st.markdown("\n".join(lines))
