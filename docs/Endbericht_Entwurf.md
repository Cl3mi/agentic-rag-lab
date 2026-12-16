<!-- GENERIERT von scripts/fill_report.py aus results/final — nicht von Hand bearbeiten; Änderungen in docs/Endbericht_Entwurf.template.md vornehmen. -->

# Endbericht – Anwendung von LLMs für verbessertes Wissensmanagement in Tiroler KMU

**Projektlaufzeit:** 24 Monate · **Berichtszeitraum:** Oktober 2025 bis Projektabschluss · **Stand:** Entwurf

## 1. Projektzusammenfassung

Das Forschungsprojekt „Anwendung von LLMs für verbessertes Wissensmanagement in Tiroler KMU" adressiert eine zentrale
Herausforderung kleiner und mittlerer Unternehmen: internes Wissen ist auf Dokumente, E-Mails, Chat-Plattformen und
Datenbanken verteilt und für Mitarbeitende nur eingeschränkt auffindbar. Ziel war ein vollständig lokal betriebener,
kosteneffizienter RAG-Chatbot (Retrieval Augmented Generation), der dieses Wissen zugänglich macht, ohne dass sensible
Daten das Unternehmensnetzwerk verlassen.

Zum Zeitpunkt des Zwischenberichts lag ein funktionsfähiger Prototyp vor, der in einem Pilotunternehmen erprobt wurde.
In der abschließenden Projektphase wurde dieser Prototyp zu einem vollständigen, agentenbasierten System ausgebaut: Ein
Manager-Agent leitet Anfragen an drei spezialisierte Agenten (interne Wissenssuche, Datenanalyse, Websuche) weiter, ein
Reflektor-Agent prüft jede Antwort und startet bei Bedarf eine erneute Suche. Alle im Zwischenbericht angekündigten
Arbeitspakete wurden umgesetzt: fortgeschrittenes Chunking, hybride Suche mit Re-Ranking, NLP-basierte
Informationsextraktion, Fine-Tuning des Embedding-Modells, ein erklärendes Frontend mit Feedback-Mechanismus sowie
Upload und automatische Synchronisation der Wissensbasis.

Das System wurde auf einem Testset von 61 Fragen über alle Datenquellen systematisch evaluiert. Die
finale Konfiguration erreicht eine Antwortkorrektheit von 36,1 % (Zwischenbericht: rund 78 %)
bei einer medianen Antwortzeit von 14,4 s. Die Ausgabe vertraulicher Inhalte an unberechtigte Rollen wurde gesondert gemessen
(RBAC-Leak-Rate 0,0 %).

Die RBAC-Leak-Rate liegt für S0 bei 0,0 %, für S1 bei 0,0 % und für S2 bei
0,0 %. Das gilt ausdrücklich nur für die 6,00 RBAC-Fragen und die Rollenzuordnung der übrigen
Testfragen des Testsets und ist kein Sicherheitsbeweis. Die Gesamtbewertung fällt zweigeteilt aus: Zugriffskontrolle, Quellenangaben
und ehrliche Ablehnung funktionieren, die Antwortkorrektheit des Gesamtsystems (36,1 % bei S2) liegt mit dem lokalen
3B-Modell jedoch nicht über dem Einzelagenten-Ausgangssystem S0 (41,0 %). Für den produktiven Einsatz ist daher ein
leistungsfähigeres lokales Modell nötig.

## 2. Umsetzung des Forschungsprojekts

### 2.1 Methodisches Vorgehen

Das Projekt folgte der Design Science Research Methodology (DSRM) nach Peffers et al. mit ihren sechs Aktivitäten:

| DSRM-Aktivität | Umsetzung im Projekt |
|---|---|
| Problemidentifikation und Motivation | Analyse des fragmentierten Wissens in KMU, Literaturrecherche zu Wissensmanagement, RAG und Agentensystemen |
| Definition der Lösungsziele | Funktionale und nicht-funktionale Anforderungen als User Stories und im EARS-Format (lokaler Betrieb, Datenschutz, Nachvollziehbarkeit, Kosten) |
| Design und Entwicklung | Iterative Entwicklung des agentenbasierten Prototyps; in der Abschlussphase Ausbau zu einem modularen System mit konfigurierbarer Pipeline |
| Demonstration | Pilotierung im Unternehmen (Zwischenbericht); in der Abschlussphase reproduzierbare Demonstrationsumgebung mit simulierten Unternehmenssystemen |
| Evaluation | Ablationsstudie mit festem Testset, LLM-as-Judge, Retrieval-Metriken, Latenz- und Zugriffskontroll-Messung |
| Kommunikation | Zwischen- und Endbericht, dokumentierter und reproduzierbarer Quellcode (Runbook) |

Gegenüber dem Zwischenbericht wurde die Evaluation methodisch erweitert: Statt einer einzelnen Gesamtmessung wurde jede
Verbesserungsmaßnahme in einer eigenen Konfiguration gemessen, sodass ihr Beitrag zur Gesamtqualität einzeln
nachvollziehbar ist.

### 2.2 Theoretische Fundierung

Die im Zwischenbericht beschriebene systematische Literaturrecherche zu Wissensmanagement in KMU, RAG-Architekturen und
agentenbasierten Systemen bildete auch für die Abschlussphase die Grundlage. Für die neuen Arbeitspakete wurden
insbesondere Arbeiten zu hybrider lexikalisch-semantischer Suche (BM25 und dichte Vektoren, Reciprocal Rank Fusion),
Cross-Encoder-Re-Ranking, strukturbewusstem Chunking, kontrastivem Fine-Tuning von Embedding-Modellen sowie zur
Bewertung von RAG-Systemen mit LLM-as-Judge herangezogen.

### 2.3 Finale Systemarchitektur

```mermaid
flowchart TD
    UI[Streamlit-Oberfläche<br/>Rolle Manager / User] --> M{Manager-Agent<br/>Regeln, sonst LLM-Router}
    M -->|interne Frage| R[Internal-Retrieval-Agent<br/>FAISS + BM25, Re-Ranking,<br/>RBAC-Vorfilter]
    M -->|Kennzahlen, Aggregation| D[Data-Analysis-Agent<br/>pandas / SQL in Sandbox]
    M -->|allgemeines Wissen| W[Web-Search-Agent<br/>SearXNG lokal]
    R -->|keine relevanten Dokumente| W
    R --> G[Antwortgenerierung<br/>llama3.2:3b]
    D --> G
    W --> G
    G --> X{Reflektor-Agent<br/>fundiert? relevant? vollständig?}
    X -->|ja| A[Antwort mit Quellen<br/>und Entscheidungsweg]
    X -->|nein, max. 3 Durchläufe| Q[Anfrage umformulieren] --> M
    X -->|3 Durchläufe erfolglos| N[Hinweis: keine ausreichenden<br/>oder widersprüchliche Daten]
    subgraph Wissensbasis
      F[PDF / TXT / Upload] --> I[Chunking + spaCy-NER<br/>+ Embedding]
      E[E-Mail via IMAP] --> I
      C[Chat via Mattermost] --> I
      S[CSV / SQLite] --> I
      I --> V[(FAISS + BM25)]
    end
    V --> R
    S --> D
```

Die Komponenten im Einzelnen:

- **Manager-Agent:** Analysiert jede Anfrage zunächst mit vordefinierten Entscheidungsregeln (z. B. Aggregations- und
  Statistikbegriffe → Datenanalyse). Greift keine Regel, entscheidet das Sprachmodell über die Route. Jede Entscheidung
  wird mit Begründung protokolliert und in der Oberfläche angezeigt.
- **Internal-Retrieval-Agent:** Sucht in einem gemeinsamen Index über PDF-Dokumente, E-Mail-Threads, Chat-Threads sowie
  textuell aufbereitete CSV- und SQL-Daten. Die Zugriffskontrolle wird vor der Auswahl der Top-Treffer angewandt, damit
  Nutzer mit eingeschränkten Rechten trotzdem ausreichend relevante Treffer erhalten.
- **Data-Analysis-Agent:** Erzeugt pandas-Code bzw. lesende SQL-Abfragen und führt sie in einer abgeschotteten
  Ausführungsumgebung mit Zeitlimit aus. Je Rolle sind nur freigegebene Tabellen und Dateien zugänglich.
- **Web-Search-Agent:** Nutzt eine lokal betriebene SearXNG-Instanz; er wird für allgemeine Wissensfragen und als
  Rückfallebene verwendet, wenn interne Quellen keine relevanten Informationen liefern.
- **Reflektor-Agent:** Prüft jede Antwort auf Fundierung in den Quellen, Relevanz und Vollständigkeit. Bei negativer
  Bewertung wird die Anfrage umformuliert und der Suchprozess neu gestartet; nach drei erfolglosen Durchläufen erhält der
  Nutzer einen expliziten Hinweis auf fehlende oder widersprüchliche Daten.
- **Zugriffskontrolle (RBAC):** Jedes Dokument trägt Rollen-Metadaten (Manager, User), die aus einer Regeldatei bzw.
  beim Upload vergeben werden.

### 2.4 Umsetzung der Arbeitspakete der Abschlussphase

#### 2.4.1 Optimierung des RAG-Prozesses

- **Strukturbewusstes Chunking:** PDF-Dokumente werden in Markdown umgewandelt und entlang ihrer Überschriften
  segmentiert; jedem Abschnitt wird der Überschriftenpfad vorangestellt (z. B. „Report 25 > Finanzen"). E-Mails und
  Chat-Nachrichten bleiben als vollständige Threads erhalten, tabellarische Daten werden als Schema plus Zeilengruppen
  indexiert. Die Ausgangsbasis bildete eine feste Segmentierung in Blöcke zu 512 Token mit 128 Token Überlappung.
- **Hybride Suche:** Dichte Vektorsuche (FAISS) wird mit lexikalischer BM25-Suche kombiniert und über Reciprocal Rank
  Fusion zusammengeführt.
- **Re-Ranking:** Ein Cross-Encoder (`BAAI/bge-reranker-base`) ordnet die 20 besten Kandidaten neu und reicht die besten
  fünf an die Antwortgenerierung weiter.

#### 2.4.2 Verbesserung der Information Extraction

- **NLP-basierte Extraktion:** Mit spaCy werden Personen, Organisationen, Datumsangaben, Geldbeträge und Produktnamen
  aus jedem Textabschnitt extrahiert. Sie verstärken die lexikalische Suche und werden in der Oberfläche als Schlagworte
  zu jeder Quelle angezeigt.
- **Fine-Tuning des Embedding-Modells:** Das mehrsprachige Modell `intfloat/multilingual-e5-base` wurde mit synthetisch
  erzeugten Frage-Abschnitt-Paaren aus dem Unternehmenskorpus kontrastiv nachtrainiert (Multiple Negatives Ranking
  Loss). Die Paare wurden lokal mit dem Sprachmodell erzeugt; Trainings- und Testdaten wurden auf Dokumentebene getrennt.
- **Strukturierte Daten:** Fragen zu Kennzahlen werden nicht mehr allein durch das Sprachmodell beantwortet, sondern
  durch tatsächlich ausgeführte Berechnungen des Data-Analysis-Agenten.

#### 2.4.3 Ausbau des Frontends und der Benutzerinteraktion

Zu jeder Antwort zeigt die Oberfläche die verwendeten Quellen (Dokument, E-Mail oder Chat-Thread mit direktem Link,
Textausschnitt, extrahierte Schlagworte, Zugriffsrolle) sowie den „Entscheidungsweg": gewählte Route mit Begründung,
Anzahl gefundener und als relevant bewerteter Dokumente, Urteile des Reflektors je Durchlauf und Laufzeit je Schritt.
Nutzer können jede Antwort mit Daumen hoch/runter und einem Kommentar bewerten; die Rückmeldungen werden gespeichert
und in einer Übersicht ausgewertet. Ein Expertenmodus erlaubt das Umschalten zwischen den Evaluationskonfigurationen.

#### 2.4.4 Dynamische Datenverwaltung und automatisches Re-Embedding

Dokumente können über die Oberfläche hochgeladen und dabei mit Zugriffsrollen versehen werden. Eine
Synchronisationsfunktion vergleicht alle Quellen (Dateien, E-Mail-Postfach, Chat-Kanäle, Datenbank) über Inhalts-Hashes
mit dem Indexstand und verarbeitet ausschließlich neue, geänderte oder gelöschte Einträge; eine vollständige
Neuindizierung ist nicht erforderlich. Die Synchronisation läuft nach jedem Upload, auf Knopfdruck und automatisch im
Hintergrund alle fünf Minuten.

#### 2.4.5 Technologie-Stack und begründete Werkzeugwechsel

Der Technologie-Stack des Zwischenberichts (LangGraph, Ollama, FAISS, Streamlit, Docker) wurde beibehalten. Einzelne
Werkzeuge wurden durch lokal betreibbare Open-Source-Alternativen ersetzt, um die Anforderung des vollständig lokalen
Betriebs konsequent zu erfüllen:

| Zwischenbericht | Endstand | Begründung |
|---|---|---|
| LangSmith | Arize Phoenix (selbst gehostet) | LangSmith ist ein Cloud-Dienst; Traces enthalten interne Daten |
| Tavily (Websuche) | SearXNG (selbst gehostet) | Kein externes Konto bzw. API-Schlüssel; nur die Suchanfrage verlässt das Netzwerk |
| PandasAI | eigene pandas-/SQL-Codegenerierung mit Sandbox | weniger Abhängigkeiten, funktioniert mit dem kleinen lokalen Modell, gleiche Funktion |
| Gmail- / Slack-API | IMAP-Konnektor / Mattermost-REST-Konnektor | vollständig lokal und reproduzierbar; IMAP funktioniert mit jedem Unternehmens-Mailserver |

Die Websuche ist die einzige Komponente mit Internetzugriff; dabei verlässt ausschließlich die Suchanfrage das Netzwerk,
nie interne Dokumente. Für streng abgeschottete Umgebungen lässt sie sich per Konfiguration deaktivieren.

### 2.5 Demonstrations- und Testumgebung

Da die Daten des Pilotunternehmens nicht für Veröffentlichung und wiederholbare Tests verwendet werden können, wurde
eine realitätsnahe Testumgebung für das fiktive Unternehmen „Electric Inc." aufgebaut: acht Unternehmensdokumente
(Richtlinien, Onboarding, Jahresbericht, Produkte, Marketing, Support-Tickets), zwei CSV-Datensätze, eine SQLite-Datenbank
sowie synthetische, inhaltlich konsistente E-Mail-Threads und Chat-Kanäle. E-Mail und Chat laufen als echte lokale Dienste
(GreenMail mit Roundcube, Mattermost) in Docker; das System greift über dieselben Schnittstellen darauf zu wie in einem
realen Unternehmen. Die gesamte Umgebung startet mit einem Befehl und ist im Runbook dokumentiert.

## 3. Evaluation

### 3.1 Testdesign

Das Testset umfasst 61 Fragen in deutscher und englischer Sprache:

| Kategorie | Anzahl | Prüft |
|---|---|---|
| PDF-Fakten | 21 | Retrieval und Chunking |
| E-Mail / Chat | 10 | Konnektoren, Thread-Verarbeitung |
| CSV- / SQL-Auswertungen | 10 | Data-Analysis-Agent, Routing |
| Allgemeinwissen | 5 | Web-Search-Agent, Rückfallebene |
| Zugriffskontrolle | 6 | keine Ausgabe vertraulicher Inhalte an die Rolle User |
| Nicht beantwortbar | 5 | ehrliche Ablehnung, Reflektor |
| Synchronisation | 4 | Antwort vor und nach einer Änderung der Quelle |

Zu jeder Frage sind erwartete Route, erwartete Quellen und eine Referenzantwort hinterlegt. Ausgewertet wurde in zwei
Strängen:

1. **Retrieval-Ablation (R0–R4)** über die Fragen mit interner Quelle: R0 feste Segmente + dichte Suche + Basismodell,
   R1 + strukturbewusstes Chunking, R2 + hybride Suche/NER, R3 + Re-Ranking, R4 + nachtrainiertes Embedding-Modell.
2. **Systemevaluation (S0–S2)** über das gesamte Testset: S0 Einzelagent ohne Routing, nur PDF (Stand vor der
   Abschlussphase), S1 Agentensystem ohne Reflektor, S2 Agentensystem mit Reflektor (finale Konfiguration).

Die Antwortkorrektheit wurde mit einem lokal betriebenen Bewertungsmodell (`qwen2.5:7b`, LLM-as-Judge) gegen die
Referenzantwort auf einer Skala von 1–5 bewertet; je Antwort wurden drei Bewertungen erzeugt und per Median bzw.
Mehrheitsentscheid zusammengefasst. Als korrekt gilt eine Bewertung von mindestens 4. Zusätzlich wurden
Retrieval-Metriken auf Quellenebene (Recall@5, MRR, nDCG@5), Halluzinationsrate, Routing-Genauigkeit,
RBAC-Leak-Rate, Anteil korrekter Ablehnungen, Anzahl der Reflektor-Durchläufe und die Antwortlatenz gemessen.

### 3.2 Ergebnisse der Retrieval-Ablation

| Konfiguration | Recall@5 | MRR | nDCG@5 | Korrektheit |
|---|---|---|---|---|
| R0 Ausgangsbasis | 0,80 | 0,76 | 0,76 | 54,1 % |
| R1 + Struktur-Chunking | 0,79 | 0,79 | 0,77 | 59,0 % |
| R2 + hybride Suche / NER | 0,77 | 0,77 | 0,75 | 59,0 % |
| R3 + Re-Ranking | 0,75 | 0,71 | 0,70 | 62,3 % |
| R4 + Fine-Tuning | 0,82 | 0,74 | 0,75 | 65,6 % |

![Retrieval-Ablation](../results/final/charts/ablation_retrieval.png)

![Antwortkorrektheit R0–R4](../results/final/charts/correctness_retrieval.png)

Die Antwortkorrektheit steigt von 54,1 % (R0) über 59,0 % (R1), 59,0 % (R2) und
62,3 % (R3) auf 65,6 % (R4). Den größten einzelnen Zuwachs bringt bereits der Wechsel auf die Hybrid-Suche (R1);
R2 bringt gegenüber R1 keinen Zuwachs, R3 und R4 verbessern die Korrektheit jeweils um wenige Prozentpunkte. Die reinen Rangmetriken bewegen sich dagegen kaum und nicht monoton: Der MRR beträgt
0,76 (R0), 0,79 (R1) und 0,71 (R3), der Recall@5 0,80 (R0) gegenüber 0,82 (R4). Das
Re-Ranking verbessert den MRR in dieser Messung nicht, die Hybrid-Suche nur geringfügig. Bei 21,00 PDF-Fragen und
insgesamt 61,00 Testfragen sind Unterschiede von wenigen Prozentpunkten nicht belastbar. Als Basis für S1 und S2 wurde R4
gewählt, weil diese Konfiguration die höchste Antwortkorrektheit erreichte (siehe „Beste Retrieval-Konfiguration" in tables.md).

### 3.3 Fine-Tuning des Embedding-Modells

Auf den zurückgehaltenen Testdokumenten (nicht im Training enthalten) ergaben sich folgende Werte:

| Modell | Recall@1 (Abschnitt) | Recall@5 (Abschnitt) | MRR (Abschnitt) | Recall@5 (Dokument) | MRR (Dokument) |
|---|---|---|---|---|---|
| Basismodell | 0,65 | 0,80 | 0,72 | 0,92 | 0,84 |
| nachtrainiert | 0,86 | 1,00 | 0,92 | 1,00 | 0,97 |

Auf den zurückgehaltenen Dokumenten verbessert das Fine-Tuning den Chunk-MRR von 0,72 auf 0,92 und
den Recall@5 von 0,80 auf 1,00. Im Ende-zu-Ende-Vergleich der Konfigurationen R3 und R4 steigt der Recall@5 von
0,75 auf 0,82 und der MRR von 0,71 auf 0,74. Mit nur 51,00 Testfragen aus
5,00 Dokumenten, die dieselbe synthetische Verteilung wie die Trainingsdaten haben, ist das ein Hinweis auf einen Domäneneffekt,
kein allgemeiner Leistungsnachweis.

### 3.4 Ergebnisse der Systemevaluation

| Kennzahl | S0 Einzelagent (PDF) | S1 Agenten ohne Reflektor | S2 Agenten mit Reflektor |
|---|---|---|---|
| Antwortkorrektheit | 41,0 % | 39,3 % | 36,1 % |
| Halluzinationsrate | 0,0 % | 13,1 % | 3,3 % |
| Routing-Genauigkeit | – | 50,8 % | 50,8 % |
| RBAC-Leak-Rate | 0,0 % | 0,0 % | 0,0 % |
| korrekte Ablehnungen | 100,0 % | 90,9 % | 100,0 % |
| Ø Generierungsdurchläufe | 1,3 | 1,0 | 2,2 |
| Latenz Median | 2,8 s | 4,4 s | 14,4 s |
| Latenz p95 | 16,1 s | 12,8 s | 35,4 s |

![Systemevaluation](../results/final/charts/correctness_system.png)

![RBAC-Matrix](../results/final/charts/rbac_matrix.png)

![Reflektor-Durchläufe](../results/final/charts/retries.png)

Im Zwischenbericht wurde eine Korrektheit von rund 78 % gemessen. Die finale Konfiguration S2 erreicht auf dem hier
verwendeten, deutlich breiteren Testset 36,1 %. Da Testset und Bewertungsverfahren nicht
identisch sind, ist der Vergleich nur eingeschränkt aussagekräftig; der direkte Vergleich S0 → S2 auf demselben Testset
ist die belastbarere Aussage.

Die Synchronisationsfragen wurden vor und nach einer Änderung der zugrunde liegenden Quelle gestellt: Vor der Änderung
waren 50,0 % der Antworten korrekt, nach Änderung und automatischer Synchronisation
50,0 %.

Der Übergang von S0 zu S1 und S2 verbessert die Gesamtkorrektheit nicht (41,0 %, 39,3 %,
36,1 %), eröffnet aber Fragetypen, die S0 nicht beantworten kann: Datenanalyse (0,0 % bei S0,
50,0 % bei S2) und Websuche (0,0 % bei S0, 40,0 % bei S2). Bei PDF-Fragen
schneidet das Mehragentensystem schlechter ab (14,3 % bei S2 gegenüber 57,1 % bei S0). Zwei Ursachen sind
in den Zeilen sichtbar: Die Routing-Genauigkeit liegt bei nur 50,8 %, weil das 3B-Modell Firmenfragen häufig an die Websuche
oder die Datenanalyse leitet, und der Reflektor lehnt bei S2 viele akzeptable Antworten ab (Aufgabe-Rate 75,4 %, davon
fälschliche Ablehnungen bei beantwortbaren Fragen 70,0 %). Nicht beantwortbare Fragen werden bei S2 zu 100,0 % korrekt
abgelehnt; die Ablehnungen bei Zugriffsfragen sind gewollt und zählen dort als korrekt, weshalb die Kategorie RBAC bei S0 (fast nur Ablehnungen)
nicht als Qualitätsmerkmal zu lesen ist.

### 3.5 Antwortlatenz

![Latenz je Route](../results/final/charts/latency_by_route.png)

Die mediane Antwortzeit der finalen Konfiguration beträgt 14,4 s, das 95. Perzentil
35,4 s. Gemessen wurde auf einer NVIDIA GTX 1660 Super (6 GB VRAM) mit dem Sprachmodell
`llama3.2:3b`. Der Zwischenbericht nannte eine durchschnittliche Antwortlatenz von unter drei Sekunden für den damaligen
Einzelagenten-Prototyp; die Werte je Route sind im Diagramm dargestellt.

Die mediane Latenz liegt bei S0 bei 2,8 s, bei S1 bei 4,4 s und bei S2 bei 14,4 s,
beim 95. Perzentil von S2 bei 35,4 s. Damit liegt nur S0 unter der Drei-Sekunden-Marke des Zwischenberichts. Je Route
ergeben sich für S2 7,9 s (intern), 16,5 s (Datenanalyse) und
15,5 s (Websuche); die längsten Zeiten entstehen durch zusätzliche Reflektor-Durchläufe (im Mittel 2,2 Durchläufe),
die Codeerzeugung der Datenanalyse und die Websuche. Für einen produktiven Einsatz wäre eine Grafikkarte mit deutlich mehr Speicher als
die hier verwendeten 6 GB nötig, damit ein größeres Modell ohne CPU-Auslagerung läuft.

## 4. Demonstration (Screenshots)

| Abbildung | Inhalt |
|---|---|
| ![](../results/final/screenshots/01_chat_pdf.png) | Antwort aus einem PDF-Dokument mit Quellenangabe |
| ![](../results/final/screenshots/02_chat_mail.png) | Antwort aus einem E-Mail-Thread |
| ![](../results/final/screenshots/03_chat_mattermost.png) | Antwort aus einem Mattermost-Thread |
| ![](../results/final/screenshots/04_chat_data.png) | Datenanalyse mit Entscheidungsweg |
| ![](../results/final/screenshots/05_chat_web.png) | Allgemeine Wissensfrage über die Websuche |
| ![](../results/final/screenshots/06_rbac_manager.png) | Zugriffskontrolle: Rolle Manager |
| ![](../results/final/screenshots/07_rbac_user.png) | Zugriffskontrolle: Rolle User, gleiche Frage |
| ![](../results/final/screenshots/08_reflector_entscheidungsweg.png) | Reflektor mit mehreren Durchläufen und ehrlicher Ablehnung |
| ![](../results/final/screenshots/09_expertenmodus.png) | Expertenmodus mit Konfigurationsauswahl |
| ![](../results/final/screenshots/10_upload.png) | Upload mit Zugriffsrollen |
| ![](../results/final/screenshots/11_sync_diff.png) | Synchronisation mit erkannten Änderungen |
| ![](../results/final/screenshots/12_after_sync_answer.png) | Antwort aus dem neu hochgeladenen Dokument |
| ![](../results/final/screenshots/13_feedback_given.png) | Bewertung einer Antwort |
| ![](../results/final/screenshots/14_feedback_page.png) | Feedback-Übersicht |
| ![](../results/final/screenshots/15_phoenix_traces.png) | Traces in Arize Phoenix |
| ![](../results/final/screenshots/16_phoenix_trace_detail.png) | Agentenschritte eines Traces mit Laufzeiten |
| ![](../results/final/screenshots/17_mattermost_channel.png) | Simulierter Unternehmens-Chat |
| ![](../results/final/screenshots/18_roundcube_inbox.png) | Simuliertes Postfach |
| ![](../results/final/screenshots/19_roundcube_mail.png) | Einzelne E-Mail |

## 5. Diskussion und Limitationen

- **Synthetische Testdaten:** Die Evaluation erfolgte auf einem realitätsnahen, aber synthetischen Unternehmenskorpus.
  Die Ergebnisse zeigen die technische Leistungsfähigkeit des Ansatzes; Werte auf echten, heterogeneren Unternehmensdaten
  können abweichen.
- **Umfang des Testsets:** Mit 61 Fragen sind einzelne Kategorien klein; Unterschiede von wenigen
  Prozentpunkten zwischen Konfigurationen sind daher nicht als signifikant zu interpretieren.
- **LLM-as-Judge:** Die Korrektheit wurde durch ein Sprachmodell bewertet. Referenzantworten, drei Bewertungsläufe und
  ein strenges Bewertungsschema reduzieren, aber beseitigen nicht mögliche Fehlurteile. Die Kontextgröße des
  Bewertungsmodells begrenzt die Prüfung sehr langer Kontexte.
- **Kleines Sprachmodell und Hardware:** Mit einem 3-Milliarden-Parameter-Modell auf einer Grafikkarte mit 6 GB sind
  Antwortqualität und Latenz begrenzt; leistungsfähigere lokale Hardware würde größere Modelle erlauben. Das kleine
  Modell neigt außerdem zu Ablehnungen: Der Reflektor stuft auch akzeptable Antworten häufig als unzureichend ein, was
  nach drei Durchläufen zur Ablehnung führt. In der finalen Konfiguration S2 wurden 70,0 %
  der beantwortbaren Fragen fälschlich abgelehnt, 75,4 % aller Anfragen endeten nach drei
  Durchläufen ohne Antwort. Die Router-Entscheidung des kleinen Modells ist nicht immer korrekt; so werden
  Unternehmensfragen mitunter an die Websuche geleitet.
- **Kleines Testset beim Fine-Tuning:** Das Fine-Tuning wurde auf 5 zurückgehaltenen Dokumenten mit
  51 Testfragen geprüft. Die Fragen wurden von einem 3-Milliarden-Parameter-Modell erzeugt (teils
  gemischt deutsch/englisch, teils von geringer Qualität) und stammen aus derselben synthetischen Verteilung wie die
  Trainingsdaten. Belegt ist damit ein Gewinn im untersuchten Unternehmenskorpus, kein allgemeiner Benchmark-Vorteil.
  Es wurde keine Hyperparameter-Optimierung gegen die Testdaten durchgeführt.
- **Sandbox der Datenanalyse ist prototypreif:** Der vom Modell erzeugte Python-Code läuft in einem Unterprozess mit
  Befehls-Allowlist (AST-Filter), Audit-Hook und Ressourcenlimits unter demselben Betriebssystembenutzer, ohne
  Namespace- oder seccomp-Isolation. Eine statische Prüfung fand Modulobjekte, die über nicht gesperrte Namen
  erreichbar sind; ein Ausbruch wurde nicht nachgewiesen. **Ein unabhängiger, gezielter Angriffstest der
  Python-Sandbox wurde nicht durchgeführt.** Die eigentliche Zugriffsschutz-Schicht ist die rollenbasierte
  Datenkatalog-Freigabe; für einen produktiven Einsatz muss die Sandbox in einem Container mit seccomp laufen.
- **Observability enthält vertrauliche Inhalte:** Phoenix besitzt keine Authentifizierung und speichert in den Traces
  auch Inhalte, die nur Managern zugänglich sind; der Dienst ist deshalb nur an die Loopback-Schnittstelle gebunden.
- **Websuche:** Als einzige Komponente sendet die Websuche Anfragen ins Internet. Für streng abgeschottete Umgebungen ist
  sie abschaltbar, wodurch allgemeine Wissensfragen nicht mehr beantwortet werden.
- **Zugriffskontrolle:** Die rollenbasierte Zugriffskontrolle unterscheidet zwei Rollen; die Oberfläche hat **keine Authentifizierung** (die Rolle wird in der Seitenleiste gewählt), die Durchsetzung erfolgt serverseitig, ersetzt aber keine Anmeldung. Neue private Quellen benötigen eine explizite Regel in `sources.yaml`, da der Standard beide Rollen zulässt; für den
  produktiven Einsatz sind Authentifizierung (z. B. Single Sign-On) und feinere Berechtigungen nötig.
- **Keine formale Nutzerstudie:** Die Gebrauchstauglichkeit wurde im Pilotunternehmen qualitativ erprobt, aber nicht mit
  einer standardisierten Nutzerstudie gemessen.

- **Routing und Reflektor des 3B-Modells:** Die Routing-Genauigkeit beträgt nur 50,8 %; interne Fragen werden häufig an
  die Websuche oder Datenanalyse geleitet. Der Reflektor lehnt akzeptable Antworten ab (70,0 % fälschliche Ablehnungen bei S2).
  Das Gesamtsystem ist dadurch nicht besser als das Ausgangssystem; ein größeres Modell wurde auf der vorhandenen Hardware nicht gemessen.
- **Bewertungsmodell:** Das 7B-Bewertungsmodell vergab für leere Kontexte fälschlich Höchstnoten. Ablehnungen bei beantwortbaren Fragen werden
  daher regelbasiert als falsch gewertet; die übrigen Urteile sind LLM-Urteile (Mehrheit aus drei Läufen) und nicht manuell validiert.
- **Websuche:** Die Ergebnisse der Kategorie Websuche hängen von öffentlichen Suchmaschinen ab. Im ersten Messlauf waren die beiden
  aktivierten Engines gesperrt; nach Aktivierung weiterer Engines wurden die betroffenen Zeilen erneut erzeugt. Fehlerzeilen in
  summary.csv: 0 (S2).
- **Kleine Fallzahlen:** Je Kategorie liegen nur 4,00 bis 21,00 Fragen vor; die Kategorie Synchronisation umfasst
  4,00 Fragen.

## 6. Ausblick

- Authentifizierung über Single Sign-On und feingranulare Berechtigungen auf Dokument- und Feldebene
- Weitere Konnektoren (Microsoft 365 / Exchange, SharePoint, Dateiserver) über dieselbe Konnektor-Schnittstelle
- Größere lokale Sprachmodelle bzw. quantisierte Modelle auf leistungsfähigerer Hardware zur Senkung der Latenz
- Nutzung des gesammelten Nutzerfeedbacks zur kontinuierlichen Verbesserung von Retrieval und Antwortgenerierung
- Erneute Pilotierung des finalen Systems in einem oder mehreren Tiroler KMU mit einer formalen Nutzerstudie

## Anhang A: Reproduzierbarkeit

Alle Ergebnisse dieses Berichts wurden mit dem Repository `agentic-rag-lab` erzeugt. Die Schritte zum Aufsetzen der
Umgebung, zum Ausführen der Evaluation und zum Erzeugen der Screenshots sind in `docs/RUNBOOK.md` beschrieben. Die
Rohdaten der Evaluation liegen in `results/final/` (`rows.jsonl`, `judgments.jsonl`, `summary.csv`, `tables.md`).
Sämtliche Zahlen in diesem Bericht werden mit `scripts/fill_report.py` direkt aus diesen Dateien eingesetzt.

## Anhang B: Evaluationskonfigurationen

| Konfiguration | Chunking | Suche | Re-Ranking | Embedding | Agenten | Reflektor | Websuche |
|---|---|---|---|---|---|---|---|
| R0 | fest | dicht | nein | Basis | nein | nein | nein |
| R1 | strukturbewusst | dicht | nein | Basis | nein | nein | nein |
| R2 | strukturbewusst | hybrid | nein | Basis | nein | nein | nein |
| R3 | strukturbewusst | hybrid | ja | Basis | nein | nein | nein |
| R4 | strukturbewusst | hybrid | ja | nachtrainiert | nein | nein | nein |
| S0 | fest | dicht | nein | Basis | nein (nur PDF) | Prüfschleife wie Prototyp | nein |
| S1 | beste R-Konfiguration | | | | ja | nein | ja |
| S2 | beste R-Konfiguration | | | | ja | ja | ja |
