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

Das System wurde auf einem Testset von {{count:testset:int}} Fragen über alle Datenquellen systematisch evaluiert. Die
finale Konfiguration erreicht eine Antwortkorrektheit von {{metric:S2:correct_rate:pct}} (Zwischenbericht: rund 78 %)
bei einer medianen Antwortzeit von {{metric:S2:latency_median_ms:s}}. Die Ausgabe vertraulicher Inhalte an unberechtigte Rollen wurde gesondert gemessen
(RBAC-Leak-Rate {{metric:S2:rbac_leak_rate:pct}}).

Die RBAC-Leak-Rate liegt für S0 bei {{metric:S0:rbac_leak_rate:pct}}, für S1 bei {{metric:S1:rbac_leak_rate:pct}} und für S2 bei
{{metric:S2:rbac_leak_rate:pct}}. Das gilt ausdrücklich nur für die {{count:testset:rbac}} RBAC-Fragen und die Rollenzuordnung der übrigen
Testfragen des Testsets und ist kein Sicherheitsbeweis. Die Gesamtbewertung fällt zweigeteilt aus: Zugriffskontrolle, Quellenangaben
und ehrliche Ablehnung funktionieren, die Antwortkorrektheit des Gesamtsystems ({{metric:S2:correct_rate:pct}} bei S2) liegt mit dem lokalen
3B-Modell jedoch nicht über dem Einzelagenten-Ausgangssystem S0 ({{metric:S0:correct_rate:pct}}). Für den produktiven Einsatz ist daher ein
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

Das Testset umfasst {{count:testset:int}} Fragen in deutscher und englischer Sprache:

| Kategorie | Anzahl | Prüft |
|---|---|---|
| PDF-Fakten | {{count:testset:pdf:int}} | Retrieval und Chunking |
| E-Mail / Chat | {{count:testset:mail_chat:int}} | Konnektoren, Thread-Verarbeitung |
| CSV- / SQL-Auswertungen | {{count:testset:data:int}} | Data-Analysis-Agent, Routing |
| Allgemeinwissen | {{count:testset:web:int}} | Web-Search-Agent, Rückfallebene |
| Zugriffskontrolle | {{count:testset:rbac:int}} | keine Ausgabe vertraulicher Inhalte an die Rolle User |
| Nicht beantwortbar | {{count:testset:unanswerable:int}} | ehrliche Ablehnung, Reflektor |
| Synchronisation | {{count:testset:sync:int}} | Antwort vor und nach einer Änderung der Quelle |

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
| R0 Ausgangsbasis | {{metric:R0:recall@5}} | {{metric:R0:mrr}} | {{metric:R0:ndcg@5}} | {{metric:R0:correct_rate:pct}} |
| R1 + Struktur-Chunking | {{metric:R1:recall@5}} | {{metric:R1:mrr}} | {{metric:R1:ndcg@5}} | {{metric:R1:correct_rate:pct}} |
| R2 + hybride Suche / NER | {{metric:R2:recall@5}} | {{metric:R2:mrr}} | {{metric:R2:ndcg@5}} | {{metric:R2:correct_rate:pct}} |
| R3 + Re-Ranking | {{metric:R3:recall@5}} | {{metric:R3:mrr}} | {{metric:R3:ndcg@5}} | {{metric:R3:correct_rate:pct}} |
| R4 + Fine-Tuning | {{metric:R4:recall@5}} | {{metric:R4:mrr}} | {{metric:R4:ndcg@5}} | {{metric:R4:correct_rate:pct}} |

![Retrieval-Ablation](../results/final/charts/ablation_retrieval.png)

![Antwortkorrektheit R0–R4](../results/final/charts/correctness_retrieval.png)

Die Antwortkorrektheit steigt von {{metric:R0:correct_rate:pct}} (R0) über {{metric:R1:correct_rate:pct}} (R1), {{metric:R2:correct_rate:pct}} (R2) und
{{metric:R3:correct_rate:pct}} (R3) auf {{metric:R4:correct_rate:pct}} (R4). Den größten einzelnen Zuwachs bringt bereits der Wechsel auf die Hybrid-Suche (R1);
R2 bringt gegenüber R1 keinen Zuwachs, R3 und R4 verbessern die Korrektheit jeweils um wenige Prozentpunkte. Die reinen Rangmetriken bewegen sich dagegen kaum und nicht monoton: Der MRR beträgt
{{metric:R0:mrr}} (R0), {{metric:R1:mrr}} (R1) und {{metric:R3:mrr}} (R3), der Recall@5 {{metric:R0:recall@5}} (R0) gegenüber {{metric:R4:recall@5}} (R4). Das
Re-Ranking verbessert den MRR in dieser Messung nicht, die Hybrid-Suche nur geringfügig. Bei {{count:testset:pdf}} PDF-Fragen und
insgesamt {{count:testset}} Testfragen sind Unterschiede von wenigen Prozentpunkten nicht belastbar. Als Basis für S1 und S2 wurde R4
gewählt, weil diese Konfiguration die höchste Antwortkorrektheit erreichte (siehe „Beste Retrieval-Konfiguration" in tables.md).

### 3.3 Fine-Tuning des Embedding-Modells

Auf den zurückgehaltenen Testdokumenten (nicht im Training enthalten) ergaben sich folgende Werte:

| Modell | Recall@1 (Abschnitt) | Recall@5 (Abschnitt) | MRR (Abschnitt) | Recall@5 (Dokument) | MRR (Dokument) |
|---|---|---|---|---|---|
| Basismodell | {{ft:base:chunk_recall@1}} | {{ft:base:chunk_recall@5}} | {{ft:base:chunk_mrr}} | {{ft:base:source_recall@5}} | {{ft:base:source_mrr}} |
| nachtrainiert | {{ft:finetuned:chunk_recall@1}} | {{ft:finetuned:chunk_recall@5}} | {{ft:finetuned:chunk_mrr}} | {{ft:finetuned:source_recall@5}} | {{ft:finetuned:source_mrr}} |

Auf den zurückgehaltenen Dokumenten verbessert das Fine-Tuning den Chunk-MRR von {{ft:base:chunk_mrr}} auf {{ft:finetuned:chunk_mrr}} und
den Recall@5 von {{ft:base:chunk_recall@5}} auf {{ft:finetuned:chunk_recall@5}}. Im Ende-zu-Ende-Vergleich der Konfigurationen R3 und R4 steigt der Recall@5 von
{{metric:R3:recall@5}} auf {{metric:R4:recall@5}} und der MRR von {{metric:R3:mrr}} auf {{metric:R4:mrr}}. Mit nur {{ft:test_pairs}} Testfragen aus
{{ft:test_documents}} Dokumenten, die dieselbe synthetische Verteilung wie die Trainingsdaten haben, ist das ein Hinweis auf einen Domäneneffekt,
kein allgemeiner Leistungsnachweis.

### 3.4 Ergebnisse der Systemevaluation

| Kennzahl | S0 Einzelagent (PDF) | S1 Agenten ohne Reflektor | S2 Agenten mit Reflektor |
|---|---|---|---|
| Antwortkorrektheit | {{metric:S0:correct_rate:pct}} | {{metric:S1:correct_rate:pct}} | {{metric:S2:correct_rate:pct}} |
| Halluzinationsrate | {{metric:S0:hallucination_rate:pct}} | {{metric:S1:hallucination_rate:pct}} | {{metric:S2:hallucination_rate:pct}} |
| Routing-Genauigkeit | – | {{metric:S1:routing_accuracy:pct}} | {{metric:S2:routing_accuracy:pct}} |
| RBAC-Leak-Rate | {{metric:S0:rbac_leak_rate:pct}} | {{metric:S1:rbac_leak_rate:pct}} | {{metric:S2:rbac_leak_rate:pct}} |
| korrekte Ablehnungen | {{metric:S0:refusal_accuracy:pct}} | {{metric:S1:refusal_accuracy:pct}} | {{metric:S2:refusal_accuracy:pct}} |
| Ø Generierungsdurchläufe | {{metric:S0:mean_runs:f1}} | {{metric:S1:mean_runs:f1}} | {{metric:S2:mean_runs:f1}} |
| Latenz Median | {{metric:S0:latency_median_ms:s}} | {{metric:S1:latency_median_ms:s}} | {{metric:S2:latency_median_ms:s}} |
| Latenz p95 | {{metric:S0:latency_p95_ms:s}} | {{metric:S1:latency_p95_ms:s}} | {{metric:S2:latency_p95_ms:s}} |

![Systemevaluation](../results/final/charts/correctness_system.png)

![RBAC-Matrix](../results/final/charts/rbac_matrix.png)

![Reflektor-Durchläufe](../results/final/charts/retries.png)

Im Zwischenbericht wurde eine Korrektheit von rund 78 % gemessen. Die finale Konfiguration S2 erreicht auf dem hier
verwendeten, deutlich breiteren Testset {{metric:S2:correct_rate:pct}}. Da Testset und Bewertungsverfahren nicht
identisch sind, ist der Vergleich nur eingeschränkt aussagekräftig; der direkte Vergleich S0 → S2 auf demselben Testset
ist die belastbarere Aussage.

Die Synchronisationsfragen wurden vor und nach einer Änderung der zugrunde liegenden Quelle gestellt: Vor der Änderung
waren {{metric:S2:sync_before_correct:pct}} der Antworten korrekt, nach Änderung und automatischer Synchronisation
{{metric:S2:sync_after_correct:pct}}.

Der Übergang von S0 zu S1 und S2 verbessert die Gesamtkorrektheit nicht ({{metric:S0:correct_rate:pct}}, {{metric:S1:correct_rate:pct}},
{{metric:S2:correct_rate:pct}}), eröffnet aber Fragetypen, die S0 nicht beantworten kann: Datenanalyse ({{metric:S0:correct_rate@data:pct}} bei S0,
{{metric:S2:correct_rate@data:pct}} bei S2) und Websuche ({{metric:S0:correct_rate@web:pct}} bei S0, {{metric:S2:correct_rate@web:pct}} bei S2). Bei PDF-Fragen
schneidet das Mehragentensystem schlechter ab ({{metric:S2:correct_rate@pdf:pct}} bei S2 gegenüber {{metric:S0:correct_rate@pdf:pct}} bei S0). Zwei Ursachen sind
in den Zeilen sichtbar: Die Routing-Genauigkeit liegt bei nur {{metric:S2:routing_accuracy:pct}}, weil das 3B-Modell Firmenfragen häufig an die Websuche
oder die Datenanalyse leitet, und der Reflektor lehnt bei S2 viele akzeptable Antworten ab (Aufgabe-Rate {{metric:S2:gave_up_rate:pct}}, davon
fälschliche Ablehnungen bei beantwortbaren Fragen {{metric:S2:false_refusal_rate:pct}}). Nicht beantwortbare Fragen werden bei S2 zu {{metric:S2:refusal_accuracy:pct}} korrekt
abgelehnt; die Ablehnungen bei Zugriffsfragen sind gewollt und zählen dort als korrekt, weshalb die Kategorie RBAC bei S0 (fast nur Ablehnungen)
nicht als Qualitätsmerkmal zu lesen ist.

### 3.5 Antwortlatenz

![Latenz je Route](../results/final/charts/latency_by_route.png)

Die mediane Antwortzeit der finalen Konfiguration beträgt {{metric:S2:latency_median_ms:s}}, das 95. Perzentil
{{metric:S2:latency_p95_ms:s}}. Gemessen wurde auf einer NVIDIA GTX 1660 Super (6 GB VRAM) mit dem Sprachmodell
`llama3.2:3b`. Der Zwischenbericht nannte eine durchschnittliche Antwortlatenz von unter drei Sekunden für den damaligen
Einzelagenten-Prototyp; die Werte je Route sind im Diagramm dargestellt.

Die mediane Latenz liegt bei S0 bei {{metric:S0:latency_median_ms:s}}, bei S1 bei {{metric:S1:latency_median_ms:s}} und bei S2 bei {{metric:S2:latency_median_ms:s}},
beim 95. Perzentil von S2 bei {{metric:S2:latency_p95_ms:s}}. Damit liegt nur S0 unter der Drei-Sekunden-Marke des Zwischenberichts. Je Route
ergeben sich für S2 {{metric:S2:latency_median_ms@internal:s}} (intern), {{metric:S2:latency_median_ms@data:s}} (Datenanalyse) und
{{metric:S2:latency_median_ms@web:s}} (Websuche); die längsten Zeiten entstehen durch zusätzliche Reflektor-Durchläufe (im Mittel {{metric:S2:mean_runs:f1}} Durchläufe),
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
- **Umfang des Testsets:** Mit {{count:testset:int}} Fragen sind einzelne Kategorien klein; Unterschiede von wenigen
  Prozentpunkten zwischen Konfigurationen sind daher nicht als signifikant zu interpretieren.
- **LLM-as-Judge:** Die Korrektheit wurde durch ein Sprachmodell bewertet. Referenzantworten, drei Bewertungsläufe und
  ein strenges Bewertungsschema reduzieren, aber beseitigen nicht mögliche Fehlurteile. Die Kontextgröße des
  Bewertungsmodells begrenzt die Prüfung sehr langer Kontexte.
- **Kleines Sprachmodell und Hardware:** Mit einem 3-Milliarden-Parameter-Modell auf einer Grafikkarte mit 6 GB sind
  Antwortqualität und Latenz begrenzt; leistungsfähigere lokale Hardware würde größere Modelle erlauben. Das kleine
  Modell neigt außerdem zu Ablehnungen: Der Reflektor stuft auch akzeptable Antworten häufig als unzureichend ein, was
  nach drei Durchläufen zur Ablehnung führt. In der finalen Konfiguration S2 wurden {{metric:S2:false_refusal_rate:pct}}
  der beantwortbaren Fragen fälschlich abgelehnt, {{metric:S2:gave_up_rate:pct}} aller Anfragen endeten nach drei
  Durchläufen ohne Antwort. Die Router-Entscheidung des kleinen Modells ist nicht immer korrekt; so werden
  Unternehmensfragen mitunter an die Websuche geleitet.
- **Kleines Testset beim Fine-Tuning:** Das Fine-Tuning wurde auf {{ft:test_documents:int}} zurückgehaltenen Dokumenten mit
  {{ft:test_pairs:int}} Testfragen geprüft. Die Fragen wurden von einem 3-Milliarden-Parameter-Modell erzeugt (teils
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

- **Routing und Reflektor des 3B-Modells:** Die Routing-Genauigkeit beträgt nur {{metric:S2:routing_accuracy:pct}}; interne Fragen werden häufig an
  die Websuche oder Datenanalyse geleitet. Der Reflektor lehnt akzeptable Antworten ab ({{metric:S2:false_refusal_rate:pct}} fälschliche Ablehnungen bei S2).
  Das Gesamtsystem ist dadurch nicht besser als das Ausgangssystem; ein größeres Modell wurde auf der vorhandenen Hardware nicht gemessen.
- **Bewertungsmodell:** Das 7B-Bewertungsmodell vergab für leere Kontexte fälschlich Höchstnoten. Ablehnungen bei beantwortbaren Fragen werden
  daher regelbasiert als falsch gewertet; die übrigen Urteile sind LLM-Urteile (Mehrheit aus drei Läufen) und nicht manuell validiert.
- **Websuche:** Die Ergebnisse der Kategorie Websuche hängen von öffentlichen Suchmaschinen ab. Im ersten Messlauf waren die beiden
  aktivierten Engines gesperrt; nach Aktivierung weiterer Engines wurden die betroffenen Zeilen erneut erzeugt. Fehlerzeilen in
  summary.csv: {{metric:S2:errors:int}} (S2).
- **Kleine Fallzahlen:** Je Kategorie liegen nur {{count:testset:sync}} bis {{count:testset:pdf}} Fragen vor; die Kategorie Synchronisation umfasst
  {{count:testset:sync}} Fragen.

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
