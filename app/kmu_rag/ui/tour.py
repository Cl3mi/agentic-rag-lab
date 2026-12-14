"""Guided screenshot tour: 14 "Haltepunkte" with report-ready German copy, plus a pure state machine.

No Streamlit import: the state is any ``MutableMapping`` (``st.session_state`` in the app, a dict in tests).
``state["tour"] = {"active": bool, "index": int, "ran": set[str], "switched": bool}``.

Semantics (each is covered by tests/ui/test_tour.py):

* ``go`` is the ONE place a step is entered. It applies the step exactly once (role, preset, queued question,
  evaluation tab) and re-arms the page-switch guard. Reruns of the script never call it, so a question
  runs exactly once per step entry; "Frage erneut stellen" calls ``rerun`` which applies the step again.
* ``status`` is derived purely from state so the UI (and scripts/verify_tour.py) can wait on it.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import MutableMapping

from kmu_rag import config as cfgmod
from kmu_rag.ui import demo

KINDS = ("page", "ask")
PAGES = ("chat", "knowledge", "architecture", "evaluation", "feedback")
FIGURE_FOLDER_HINT = "Dateinamen-Vorschlag: 01_architektur.png, 02_wissensbasis.png, … (Ordner „abbildungen/“)"


@dataclass(frozen=True)
class TourStep:
    key: str
    slug: str  # file name stem for the screenshot, e.g. "architektur" -> 01_architektur.png
    title: str
    eyebrow: str
    goal: str
    shot_checklist: tuple[str, ...]
    caption: str  # "Abbildung N: ..." ready to paste into the report
    kind: str = "page"
    page: str = "chat"
    role: str | None = None
    preset: str | None = None
    question: str | None = None
    expected_route: str | None = None
    eval_tab: str | None = None
    auto_live_eval: bool = False


def _demo(key: str) -> demo.DemoQuestion:
    return next(d for d in demo.DEMO_QUESTIONS if d.key == key)


def _ask(key: str, **fields) -> dict:
    """Common fields of a step that re-uses a demo question (question, role, preset, route stay in sync)."""
    d = _demo(key)
    return dict(kind="ask", page="chat", role=d.role, preset=d.preset, question=d.question,
                expected_route=d.expected_route, **fields)


RBAC_QUESTION = "Was steht in Report_25.pdf über die Bruttomarge?"

STEPS: tuple[TourStep, ...] = (
    TourStep(
        key="architecture", slug="architektur", title="Systemarchitektur im Überblick", eyebrow="Architektur",
        page="architecture",
        goal="Die Architekturseite zeigt den gesamten Weg von der Datenquelle zur belegten Antwort: Konnektoren, "
             "hybriden Index, Agentenschicht und Querschnittsdienste. Sie ist der Einstieg in jeden Bericht und "
             "belegt, dass alle Komponenten lokal betrieben werden.",
        shot_checklist=("Schichtendiagramm von „Datenquellen“ bis „Oberfläche“ vollständig sichtbar",
                        "Datenfluss-Graph mit Manager, drei Fachagenten, Generator und Reflektor-Schleife",
                        "Begleitdienste: lokales LLM (Ollama), Tracing (Phoenix), RBAC-Policy",
                        "Agenten-Tabelle mit Aufgabe und Technik je Agent"),
        caption="Abbildung 1: Systemarchitektur des agentenbasierten KMU-Wissensassistenten: Konnektoren für PDF, "
                "CSV/SQL, E-Mail, Chat und Web, hybrider Index (BM25 + Dense), Agentenschicht aus Manager, "
                "Retrieval-, Datenanalyse-, Web-Agent, Generator und Reflektor sowie lokales LLM, Tracing und "
                "rollenbasierter Zugriffsschutz"),
    TourStep(
        key="knowledge", slug="wissensbasis", title="Wissensbasis nach Quellentyp und Zugriff",
        eyebrow="Datenquellen", page="knowledge", role="manager",
        goal="Als Manager:in sehen Sie die gesamte indexierte Wissensbasis: Dokumente, Tabellen, E-Mails und "
             "Chats mit der Rolle, die sie lesen darf. Der Hash-basierte Sync hält den Index aktuell, ohne "
             "unveränderte Quellen neu einzubetten.",
        shot_checklist=("Rolle „Manager:in“ in der Seitenleiste und im Seitenkopf",
                        "Tabelle der indexierten Quellen mit Typ und Zugriffsabzeichen (alle Rollen / nur Manager)",
                        "Upload-Bereich mit Rollenwahl und Sync-Schaltfläche"),
        caption="Abbildung 2: Wissensbasis mit heterogenen Quellen (PDF, CSV, SQL, E-Mail, Chat) in der Sicht "
                "der Rolle Manager:in; Zugriffsabzeichen je Quelle, Upload mit Rollenwahl und inkrementeller "
                "Hash-Diff-Sync des Index"),
    TourStep(
        key="pdf", slug="pdf-dokument", title="Interne Wissensbasis: PDF-Dokument",
        eyebrow="Route · Interne Wissensbasis",
        goal="Eine Faktenfrage zu einer Richtlinie wird vom Manager-Agenten an die interne Wissensbasis geleitet. "
             "Hybrides Retrieval findet die Passage, der Reranker ordnet sie, der Grader prüft die Relevanz.",
        shot_checklist=("Antwort mit Quellenverweis [1] und Routen-Chip „Interne Wissensbasis“",
                        "Kennzahlenleiste: Latenz, Schritte, Läufe, Quellen",
                        "Quellenkarte mit Dokument-ID, Zugriffsabzeichen und Score",
                        "Agenten-Ablauf als Graph mit besuchten Knoten und Zeitleiste"),
        caption="Abbildung 3: Interne Wissensbasis-Route: hybrides Retrieval (BM25 + Dense) mit Reranking, "
                "Relevanzprüfung und Quellenangabe, dargestellt mit Entscheidungsweg und Schrittzeiten",
        **_ask("pdf")),
    TourStep(
        key="mail", slug="email", title="Interne Wissensbasis: E-Mail-Thread",
        eyebrow="Route · Interne Wissensbasis",
        goal="Auch E-Mails sind vollwertige Wissensquellen: Der Thread wird als Quelle zitiert und lässt sich im "
             "Original (Roundcube) öffnen. Entitäten wie Kunde, Datum und Betrag werden mit angezeigt.",
        shot_checklist=("Antwort mit Verweis auf den E-Mail-Thread",
                        "Quellenkarte vom Typ „mail“ mit Betreff, Snippet und Entitäts-Tags",
                        "Quellenabzeichen „E-Mail“ und Link „Original öffnen“"),
        caption="Abbildung 4: Beantwortung aus einem E-Mail-Thread: Konnektor für IMAP-Postfächer, "
                "Entitätsextraktion (NER-Tags) und Quellenkarte mit Link zum Original",
        **_ask("mail")),
    TourStep(
        key="chat", slug="chat", title="Interne Wissensbasis: Mattermost-Chat",
        eyebrow="Route · Interne Wissensbasis",
        goal="Unstrukturierte Team-Kommunikation wird wie ein Dokument durchsucht. Die Antwort fasst die "
             "relevanten Nachrichten des Kanals zusammen und belegt sie mit der Quelle.",
        shot_checklist=("Antwort mit Zusammenfassung der Chat-Nachrichten",
                        "Quellenkarte vom Typ „chat“ mit Kanal-ID",
                        "Quellenabzeichen „Chat“ und Agenten-Ablauf"),
        caption="Abbildung 5: Wissenszugriff auf Chat-Verläufe (Mattermost): Kanalnachrichten als Quelle im "
                "hybriden Index, Antwort mit Quellenverweis und nachvollziehbarem Entscheidungsweg",
        **_ask("chat")),
    TourStep(
        key="data", slug="datenanalyse", title="Datenanalyse: CSV mit generiertem pandas-Code",
        eyebrow="Route · Datenanalyse",
        goal="Fragen nach Summen und Rängen werden nicht geraten, sondern berechnet: Der Data-Analysis-Agent "
             "erzeugt pandas-Code, führt ihn in einer Sandbox aus und der Generator formuliert das Ergebnis.",
        shot_checklist=("Routen-Chip „Datenanalyse“ (Violett) und die berechnete Antwort",
                        "Entscheidungsweg mit sichtbarem Analysecode (pandas)",
                        "Quellenkarte der CSV-Datei, Abzeichen „Daten“",
                        "Agenten-Ablauf über den Data-Analysis-Knoten"),
        caption="Abbildung 6: Datenanalyse-Route: Der Data-Analysis-Agent erzeugt pandas-Code, führt ihn in einer "
                "Sandbox aus und belegt das berechnete Ergebnis mit der CSV-Quelle; der Code ist im "
                "Entscheidungsweg einsehbar",
        **_ask("data")),
    TourStep(
        key="manager-data", slug="manager-daten", title="Rollenabhängige Daten: Manager-Auswertung",
        eyebrow="Route · Datenanalyse · Rolle Manager",
        goal="Mit der Rolle Manager:in stehen zusätzliche Tabellen zur Verfügung, etwa die Spend-Analyse. Dieselbe "
             "Pipeline beantwortet die Frage nun aus Daten, die dem User verborgen bleiben.",
        shot_checklist=("Rolle „Manager:in“ in der Seitenleiste",
                        "Antwort mit Lieferantennamen und Gesamtkosten",
                        "Quellenkarte mit Abzeichen „nur Manager“",
                        "Entscheidungsweg mit Analysecode"),
        caption="Abbildung 7: Rollenabhängige Datenanalyse: Für die Rolle Manager:in wird eine nur für Manager "
                "freigegebene Ausgabentabelle per generiertem Analysecode ausgewertet; die Quelle ist als "
                "„nur Manager“ gekennzeichnet",
        **_ask("manager-data")),
    TourStep(
        key="rbac", slug="rbac", title="Zugriffsschutz (RBAC): keine Informationen für Unbefugte",
        eyebrow="Sicherheit · Rolle User", page="chat", kind="ask", role="user",
        question=RBAC_QUESTION, expected_route="none",
        goal="Als einfache:r Mitarbeiter:in wird dieselbe Frage gestellt, die nur für Manager freigegeben ist. "
             "Der Filter greift bereits im Retrieval: Das Dokument wird weder gefunden noch zitiert, und das "
             "System gibt nichts preis.",
        shot_checklist=("Rolle „Mitarbeiter:in (User)“ in der Seitenleiste",
                        "Die Frage nach Report_25.pdf und der Bruttomarge im Verlauf",
                        "Antwort ohne Zahlen: keine Information oder höfliche Ablehnung",
                        "Keine Quellenkarte mit Abzeichen „nur Manager“"),
        caption="Abbildung 8: Rollenbasierter Zugriffsschutz (RBAC): Eine nur für Manager freigegebene Quelle wird "
                "für die Rolle User bereits im Retrieval herausgefiltert; die Antwort enthält keine vertraulichen "
                "Angaben und keine Manager-Quelle"),
    TourStep(
        key="web", slug="websuche", title="Websuche für öffentliches Wissen", eyebrow="Route · Web",
        goal="Öffentliche Fragen gehören nicht in die interne Wissensbasis. Der Manager-Agent erkennt das, der "
             "Web-Search-Agent fragt die lokale SearXNG-Instanz und die Antwort nennt die Fundstelle.",
        shot_checklist=("Routen-Chip „Websuche“ (Orange) und kurze Antwort",
                        "Quellenkarte mit Web-Adresse",
                        "Agenten-Ablauf über den Web-Search-Knoten"),
        caption="Abbildung 9: Web-Route: Der Manager-Agent leitet öffentliche Fragen an den Web-Search-Agenten "
                "(SearXNG) weiter; die Antwort wird aus Suchtreffern generiert und mit der Web-Quelle belegt",
        **_ask("web")),
    TourStep(
        key="refusal", slug="ablehnung", title="Reflektor-Schleife und kontrollierter Abbruch",
        eyebrow="Zuverlässigkeit · Vollständiges System (S2)",
        goal="Zu dieser Frage existiert keine Grundlage in der Wissensbasis. Der Reflektor-Agent prüft die "
             "Antwort auf Belegtheit, Relevanz und Vollständigkeit, formuliert bis zu dreimal um und bricht dann "
             "ehrlich ab, statt zu halluzinieren.",
        shot_checklist=("Warnhinweis des Reflektors nach drei Durchläufen",
                        "Kennzahl „Läufe“ = 3 und Routen-Chip „keine“",
                        "Entscheidungsweg mit den Prüfergebnissen je Durchlauf (belegt / relevant / vollständig)",
                        "Keine Quellenkarten bei Ablehnung"),
        caption="Abbildung 10: Reflektor-Agent im vollständigen System (S2): Selbstprüfung auf Belegtheit, "
                "Relevanz und Vollständigkeit mit bis zu drei Umformulierungen und anschließendem kontrolliertem "
                "Abbruch statt halluzinierter Antwort",
        **_ask("refusal")),
    TourStep(
        key="eval-retrieval", slug="evaluation-retrieval", title="Evaluation: Retrieval-Ablation (R0–R4)",
        eyebrow="Evaluation", page="evaluation", eval_tab="Retrieval-Ablation",
        goal="Die Ablation isoliert den Beitrag jeder Retrieval-Technik: Chunking-Strategie, hybride Suche, "
             "Reranking und feinabgestimmtes Embedding. Recall, MRR und nDCG belegen den Effekt auf dem "
             "gemeinsamen Testset.",
        shot_checklist=("Kennzahlen im Seitenkopf (Testfragen, Konfigurationen, bestes Retrieval)",
                        "Tabelle R0–R4 mit Recall@5, MRR, nDCG@5 und Korrektheit",
                        "Balkendiagramm der Metriken je Konfiguration"),
        caption="Abbildung 11: Retrieval-Ablation (R0–R4) auf dem Testset: Einfluss von Chunking-Strategie, "
                "hybrider Suche (BM25 + Dense), Reranking und feinabgestimmtem Embedding auf Recall@5, MRR und "
                "nDCG@5"),
    TourStep(
        key="eval-system", slug="evaluation-agenten", title="Evaluation: Agentensystem (S0–S2)",
        eyebrow="Evaluation", page="evaluation", eval_tab="Agentensystem",
        goal="Der Vergleich von Prototyp (S0), Agenten ohne Reflektor (S1) und vollständigem System (S2) zeigt, "
             "was die Agentenorchestrierung leistet. Aufgeschlüsselt nach Kategorie wird sichtbar, wo sie hilft "
             "und wo kleine lokale Modelle an Grenzen stoßen.",
        shot_checklist=("Korrektheit der Systeme S0, S1 und S2 gesamt",
                        "Diagramm je Kategorie (PDF, E-Mail/Chat, Daten, Web, RBAC, nicht beantwortbar)",
                        "Routing-Genauigkeit und Anzahl der Reflektor-Wiederholungen",
                        "Erläuternde Bildunterschrift zur Einordnung der Ergebnisse"),
        caption="Abbildung 12: Evaluation des Agentensystems (S0 Prototyp, S1 Agenten ohne Reflektor, S2 "
                "vollständig): Korrektheit gesamt und je Fragenkategorie, Routing-Genauigkeit und "
                "Reflektor-Wiederholungen, bewertet mit einem LLM-Judge"),
    TourStep(
        key="eval-live", slug="evaluation-live", title="Evaluation: automatischer Live-Testlauf",
        eyebrow="Evaluation · Live", page="evaluation", eval_tab="Live-Testlauf", auto_live_eval=True,
        goal="Ein kleiner Testlauf (eine Frage je Kategorie) wird jetzt live gegen das laufende System gefahren. "
             "Route, Retrieval-Treffer, Ablehnung und RBAC-Leck werden ohne LLM-Judge automatisch bewertet.",
        shot_checklist=("Fortschritt und Kennzahlenleiste: Routing, Recall@5, MRR, Ablehnung, Leck-Rate, Latenz",
                        "Ergebnistabelle mit ✅/❌ je Frage und Latenz",
                        "Diagramm je Kategorie",
                        "Hinweis, dass die Korrektheitsbewertung (LLM-Judge) nur offline erfolgt"),
        caption="Abbildung 13: Live-Testlauf auf dem laufenden System: automatische Auswertung von Routing, "
                "Retrieval (Recall@5, MRR), korrekter Ablehnung und RBAC-Leck-Rate je Kategorie sowie "
                "Latenzperzentilen (p50/p95)"),
    TourStep(
        key="summary", slug="zusammenfassung", title="Abbildungsverzeichnis", eyebrow="Abschluss",
        page="chat",
        goal="Alle Bildunterschriften der Tour auf einen Blick: als ein Textblock kopierbar oder als Datei "
             "herunterladbar. Mit den vierzehn Screenshots ist die Funktionsvielfalt des Prototyps vollständig "
             "dokumentiert.",
        shot_checklist=("Vollständige Liste der Bildunterschriften",
                        "Dateinamen-Vorschläge der Screenshots",
                        "Download-Schaltfläche für das Abbildungsverzeichnis"),
        caption="Abbildung 14: Übersicht aller dokumentierten Funktionen des Prototyps (Abbildungsverzeichnis "
                "der Screenshot-Tour): Datenquellen, Agentenrouten, Zugriffsschutz und Evaluation"),
)
TOTAL = len(STEPS)


def figure_list() -> str:
    """All captions as one text block (blank line between captions)."""
    return "\n\n".join(s.caption for s in STEPS)


def file_name(index: int) -> str:
    return f"{index + 1:02d}_{STEPS[index].slug}.png"


# --- state machine ------------------------------------------------------------------------------------------
def _tour(state: MutableMapping) -> dict | None:
    tour = state.get("tour")
    return tour if isinstance(tour, dict) else None


def is_active(state: MutableMapping) -> bool:
    tour = _tour(state)
    return bool(tour and tour.get("active"))


def current(state: MutableMapping) -> TourStep | None:
    tour = _tour(state)
    if not tour or not tour.get("active"):
        return None
    return STEPS[max(0, min(int(tour.get("index", 0)), TOTAL - 1))]


def progress(state: MutableMapping) -> tuple[int, int]:
    """(1-based position, total); (0, total) when no tour is running."""
    tour = _tour(state)
    if not tour or not tour.get("active"):
        return 0, TOTAL
    return max(0, min(int(tour["index"]), TOTAL - 1)) + 1, TOTAL


def apply_step(state: MutableMapping, step: TourStep, default_preset: str | None = None) -> None:
    """Set role/preset/expert mode like ``demo.queue_question`` and queue the step's question.

    Ask steps also drop the chat so the screenshot shows exactly this step's answer. Non-ask steps keep the
    chat (the final step must not wipe the report material of the previous one).
    """
    default = default_preset or cfgmod.DEFAULT_PRESET
    if step.question and step.kind == "ask":
        item = demo.DemoQuestion(step.key, step.title, step.role or "user", step.question,
                                 step.expected_route or "none", step.preset)
        demo.queue_question(state, item, default)
        state["messages"] = []
        state["feedback_given"] = {}
        state["chat_role"] = item.role
        return
    if step.role:
        state["role"] = step.role
    preset = step.preset or default
    state["preset"] = preset
    state["expert_mode"] = preset != default
    if step.eval_tab:
        state["eval_tab"] = step.eval_tab
    if step.auto_live_eval:
        state.pop("live_eval", None)
        state["eval_auto_live"] = True


def go(state: MutableMapping, index: int, default_preset: str | None = None) -> None:
    tour = _tour(state)
    if tour is None:
        tour = state["tour"] = {"active": True, "index": 0, "ran": set(), "switched": False}
    index = max(0, min(int(index), TOTAL - 1))
    tour.update(active=True, index=index, switched=False)
    tour["ran"].add(STEPS[index].key)
    state.pop("queued_question", None)
    apply_step(state, STEPS[index], default_preset)


def start(state: MutableMapping, default_preset: str | None = None) -> None:
    state["tour"] = {"active": True, "index": 0, "ran": set(), "switched": False}
    go(state, 0, default_preset)


def next(state: MutableMapping, default_preset: str | None = None) -> None:  # noqa: A001 - name from the plan
    tour = _tour(state)
    if tour and tour.get("active") and tour["index"] < TOTAL - 1:
        go(state, tour["index"] + 1, default_preset)


def prev(state: MutableMapping, default_preset: str | None = None) -> None:
    tour = _tour(state)
    if tour and tour.get("active") and tour["index"] > 0:
        go(state, tour["index"] - 1, default_preset)


def rerun(state: MutableMapping, default_preset: str | None = None) -> None:
    """"Frage erneut stellen": apply the current step again (queues its question once more)."""
    tour = _tour(state)
    if tour and tour.get("active"):
        go(state, tour["index"], default_preset)


def stop(state: MutableMapping) -> None:
    state.pop("tour", None)
    state.pop("queued_question", None)
    state.pop("eval_auto_live", None)
    state["tour_focus"] = False


def needs_switch(state: MutableMapping) -> bool:
    """True once per step entry (the caller then switches page); guards against switch loops."""
    tour = _tour(state)
    if not tour or not tour.get("active") or tour.get("switched"):
        return False
    tour["switched"] = True
    return True


def status(state: MutableMapping) -> str:
    """"busy" while the step's content is still being produced, "error" if the answer failed, else "ready"."""
    step = current(state)
    if step is None:
        return "ready"
    if step.kind == "ask":
        messages = state.get("messages") or []
        if state.get("queued_question") or not messages or messages[-1].get("role") != "assistant":
            return "busy"
        return "error" if "error" in messages[-1] else "ready"
    if step.auto_live_eval:
        return "busy" if state.get("eval_auto_live") or "live_eval" not in state else "ready"
    return "ready"
