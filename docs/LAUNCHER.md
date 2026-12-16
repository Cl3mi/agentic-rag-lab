> Dieses Dokument beschreibt den Ein-Befehl-Launcher (`./start.sh`), die geführte Screenshot-Tour und die statische
> Bildseite (`./showcase.sh`). Die Hauptdokumentation steht in der [README](../README.md).

# Launcher, Screenshot-Tour und statische Bildseite

Ein lokaler, agentenbasierter RAG-Assistent über das Wissen einer synthetischen Firma ("Electric Inc"):
PDFs und Texte, CSV/SQL-Tabellen, E-Mails (GreenMail/Roundcube), Chat (Mattermost) und Websuche (SearXNG).
Ein Manager-Agent wählt die Route, ein Retrieval-Agent beachtet Rollen (RBAC: User/Manager), ein Reflektor prüft
die Antwort. Alles läuft lokal in Docker, das Sprachmodell läuft über Ollama. Die Daten sind rein synthetisch.

## Quickstart

```bash
git clone https://github.com/Cl3mi/agentic-rag-lab.git && cd agentic-rag-lab
./start.sh
# danach im Browser: http://localhost:8501
```

Der erste Start dauert 10-30 Minuten (siehe unten), `./start.sh` öffnet den Browser selbst (`--no-open` verhindert das).

## Voraussetzungen

| Was | Anforderung |
|---|---|
| System | macOS (Apple Silicon, siehe "Bekannte Grenzen") oder Linux |
| Docker | Docker Desktop >= 4.30 mit Compose >= 2.24 (die Mac-Override-Datei nutzt `!reset`) |
| Arbeitsspeicher | **>= 12 GB für Docker** freigeben (Docker Desktop > Settings > Resources) |
| Festplatte | ca. 15 GB frei |
| Netz | Internet beim ersten Start (Images, Modelle) und für die Websuche |

`./start.sh` prüft diese Punkte (Docker erreichbar, 12 GB RAM, 15 GB Platz, freie Ports) und nennt bei einem
Fehler Ursache und Abhilfe.

**GPU oder CPU:** `./start.sh` erkennt automatisch, ob eine NVIDIA-GPU samt Docker-NVIDIA-Runtime
(nvidia-container-toolkit) nutzbar ist, und startet dann im GPU-Modus, sonst auf der CPU. Erzwingen:
`./start.sh --gpu` (bricht mit Hinweis ab, wenn keine nutzbare NVIDIA-Runtime da ist) oder `./start.sh --cpu`; beide
zusammen sind nicht erlaubt. Das Standardmodell hängt vom Modus ab: CPU und GPU ab 8 GB VRAM `qwen2.5:7b`, GPU mit
weniger VRAM `llama3.2:3b`. Ein `--model` oder ein vorhandenes `LLM_MODEL` in `.env` hat immer Vorrang. Die
Ressourcen-Limits (`docker-compose.limits.yml`) gelten in beiden Modi; nur im CPU-Modus kommt
`docker-compose.mac.yml` dazu (Ollama-CPU-Limit, Mattermost als amd64). `./stop.sh` funktioniert in beiden Modi.

**Ressourcen:** `./start.sh` begrenzt den Stack, damit der Rechner bedienbar bleibt: Ollama bekommt die Hälfte der
CPU-Kerne der Docker-VM (mindestens 2, nur im CPU-Modus) und je nach Modell 4 GB (3B) oder 8 GB (7B) RAM, die App 2 CPUs / 4 GB,
Mattermost 3 GB; Ollama bearbeitet immer nur eine Anfrage und hält nur ein Modell geladen. Anpassbar über
`OLLAMA_CPUS`, `OLLAMA_MEM_LIMIT`, `APP_CPUS`, `APP_MEM_LIMIT`, `MATTERMOST_MEM_LIMIT`. Der erste Index-Lauf ist
trotzdem CPU-intensiv; Docker Desktop sollte nicht mehr als etwa 3/4 des Macs zugewiesen bekommen.

## Was beim ersten Start passiert

1. `.env` wird aus `example.env` erzeugt (nur wenn sie fehlt, nie überschrieben).
2. Docker-Images werden gebaut/geladen, Ollama lädt das Chat-Modell `qwen2.5:7b` (ca. 4,7 GB).
3. Mattermost wird gestartet (auf Apple Silicon emuliert, der erste Start kann mehrere Minuten dauern), danach
   werden E-Mails, Chat-Nachrichten und Dokumente geladen (Seed).
4. Die Wissensbasis wird indexiert; dabei werden die Embedding- und Reranker-Modelle von Hugging Face geladen.

Zeitbedarf beim ersten Start: ca. 10-30 Minuten bei guter Verbindung. Spätere Starts: Sekunden, alles ist
zwischengespeichert; der Seed wird nicht wiederholt.

## Die Demo benutzen

**Demo-Fragen:** In der Seitenleiste stehen sieben Buttons. Ein Klick wechselt die Rolle und stellt die Frage:

| Button | Rolle | Erwartete Route |
|---|---|---|
| 📄 Dokument (PDF) | User | intern |
| ✉️ E-Mail-Thread | User | intern |
| 💬 Mattermost-Chat | User | intern |
| 📊 Datenanalyse (CSV) | User | Datenanalyse |
| 🔒 Manager-Daten (Spend) | Manager | Datenanalyse |
| 🌐 Websuche | User | Web |
| 🚫 Nicht beantwortbar | Manager | keine (Ablehnung) |

**Unter jeder Antwort:**

- **Quellen-Badges:** je Datenquelle ein Chip mit Anzahl (Dokumente, Daten, E-Mail, Chat, Web).
- **Agenten-Ablauf** (aufgeklappt): Diagramm Manager -> Retrieval/Relevanzprüfung bzw. Data-Analysis bzw.
  Web-Search -> Generator -> Reflektor -> Antwort oder Abbruch. Besuchte Knoten sind farbig, dazu die Dauer je Schritt.
- **Technische Details** (zugeklappt): Modell, Preset, Embedding, Routing-Methode (Regeln oder LLM), Zugriff (RBAC)
  mit Zahl der Manager-only-Quellen, Reflektor-Durchläufe, Gesamtlatenz, Retrieval-Score (min/max).

**Weiteres:** Rolle wechseln (Mitarbeiter:in / Manager:in) in der Seitenleiste; die Seite **Architektur**
zeigt das Gesamtdiagramm und die Agenten. **Expertenmodus** (Schalter) erlaubt die Wahl eines Presets: R0-R3
(Retrieval-Ablation), S0 (Prototyp), S1 (Agenten ohne Reflektor, **Standard der Demo**, gesetzt über `DEFAULT_PRESET=S1` in `.env`), S2 (vollständiges System
mit Reflektor). R4 braucht
das feinabgestimmte Embedding-Modell `models/e5-electric-ft`, das nicht mitgeliefert wird; Presets, die es
brauchen, werden dann ausgeblendet. S1/S2 laufen ohne dieses Modell mit dem Basis-Embedding
(`multilingual-e5-base`).

**Weitere Dienste** (nur auf `127.0.0.1`):

| Dienst | URL | Zugang |
|---|---|---|
| Roundcube (Webmail) | http://localhost:8082 | `wissen@electric-inc.local` / `wissen` |
| Mattermost | http://localhost:8065 | `admin` / `Admin-Passw0rd!`; Seed-Nutzer (z. B. `walter`) / `Electric-Inc-2026!` |
| Phoenix (Traces) | http://localhost:6006 | ohne Login |

## Screenshot-Tour (für den Bericht)

Der Knopf **🎬 Screenshot-Tour starten** in der Seitenleiste führt in **14 Haltepunkten** durch alle Kernfunktionen. An
jedem Haltepunkt bereitet die App die Ansicht vor (Seite, Rolle, Preset, Frage), wartet, bis die Antwort fertig ist
(Status „Bereit für Screenshot“) und zeigt oben ein Banner mit Titel, Fortschrittsleiste, **Screenshot-Checkliste** und
einer **fertigen Bildunterschrift** zum Kopieren. Dann den Screenshot aufnehmen und mit **Weiter →** fortfahren.

| # | Haltepunkt | Zeigt |
|---|---|---|
| 1 | Systemarchitektur | Schichten von den Datenquellen bis zur Oberfläche, Agenten-Datenfluss, Agententabelle |
| 2 | Wissensbasis (Manager) | heterogene Quellen (PDF, CSV, SQL, Mail, Chat) mit Zugriffsabzeichen |
| 3-5 | Interne Route: PDF, E-Mail, Chat | hybrides Retrieval + Reranking, Relevanzprüfung, Quellenkarten, Agenten-Ablauf, Zeitleiste |
| 6-7 | Datenanalyse, Manager-Daten | generierter pandas-Code in der Sandbox, rollenabhängige Tabellen |
| 8 | Zugriffsschutz (RBAC) | dieselbe Frage als User: keine Informationen für Unbefugte |
| 9 | Websuche | Route Web über die lokale SearXNG-Instanz |
| 10 | Reflektor-Schleife (S2) | bis zu drei Durchläufe, kontrollierter Abbruch statt Halluzination |
| 11-12 | Evaluation | Retrieval-Ablation R0-R4, Agentensystem S0-S2 mit ehrlicher Einordnung |
| 13 | Live-Testlauf | automatischer Lauf über den Testsatz: Routing, Recall@5, Ablehnung, RBAC-Leaks, Latenz |
| 14 | Abbildungsverzeichnis | alle Bildunterschriften als Textblock oder Datei |

**Fokus-Modus** (Schalter im Banner) blendet Seitenleiste und Kopfzeile aus, damit der Inhalt bildfüllend aufgenommen
werden kann. Die Seite **Evaluation** zeigt die Ergebnisse der Offline-Evaluation (`results/final`) und enthält einen
**Live-Testlauf** gegen das laufende System (ohne LLM-Judge: Routing, Quellen-Retrieval, Ablehnung, RBAC, Latenz).
Fertige Beispielbilder aus einem Lauf auf einer NVIDIA-GPU liegen in [`results/tour-gallery/`](../results/tour-gallery/), der
Nachweis in [`docs/TOUR_VERIFICATION.md`](TOUR_VERIFICATION.md).

## Statische Bildseite (ohne Backend)

Für ruhige, reproduzierbare Screenshots gibt es eine rein statische Seite im Look der echten Anwendung (Seitenleiste mit
Navigation, Kopfzeile, Seitentitel) mit elf Bildschirmen: Chat mit Feedback-Bewertung für das Feintuning, Entscheidungsweg,
Datenanalyse, Reflektor-Schleife, Wissensbasis, Zugriff & Rollen, Pipeline-Vergleich (Chunk, Fact, LLM), Evaluation,
Antwortqualität und Trainingsdaten, Konversationen mit Trainingsgewichten, Architektur. Sie braucht weder LLM noch Stack,
nur Docker (ein BusyBox-Container, 4 MB, unter 1 MB RAM):

**Ein Befehl für Kolleg:innen** (Docker Desktop muss laufen; klont, startet, öffnet den Browser):

```bash
git clone --depth 1 -b feat/public-demo-launcher https://github.com/Cl3mi/agentic-rag-lab.git && cd agentic-rag-lab && ./showcase.sh
```

Der Befehl bleibt im Terminal stehen und zeigt `http://localhost:8088`. **Mit Strg+C wird der Container gestoppt und
gelöscht**; es bleibt nichts zurück (außer dem 4-MB-Image `busybox`, entfernbar mit `./showcase.sh stop --purge`).

```bash
./showcase.sh                 # im Vordergrund: starten, Browser öffnen, Strg+C stoppt und löscht den Container
./showcase.sh start           # im Hintergrund (der Container löscht sich beim Stoppen selbst)
./showcase.sh stop            # Container stoppen und löschen
./showcase.sh --port 8099     # anderer Port
```

Die Seite verhält sich wie eine Ein-Seiten-Anwendung: Seitenleiste und Kopfzeile bleiben stehen, ein Klick auf einen Eintrag
(oder auf eine Konversation unter „Chat“) tauscht den Inhalt. Per Tastatur: Pfeiltasten links/rechts oder `j`/`k` blättern,
`1`–`9` und `0` springen direkt, `⌘K` (bzw. `Strg+K`) öffnet die Schnellsuche. Die Adresszeile bleibt bei
`localhost:8088`, ein Neuladen springt zur zuletzt gezeigten Ansicht zurück. Das Browserfenster sollte mindestens etwa
780 px hoch sein. Die Zahlen stammen aus
`results/final`, `data/` und einem Schnappschuss der web-rag-Datenbank (`showcase/data/webrag_results.json`); neu erzeugen mit
`python3 showcase/build.py`. `showcase/dist/index.html` ist eine einzelne, vollständig eigenständige Datei (Schriften
eingebettet). Die Konversationszeilen und Zugriffsprotokolle sind beispielhaft, die Gewichte folgen den echten Regeln.

## Tipps für Screenshots

- Browserfenster breit (ca. 1400 px oder mehr), die Seite nutzt `layout="wide"`.
- Nach der Antwort **Agenten-Ablauf** offen lassen (ist Standard) und bei Bedarf **Technische Details** aufklappen.
- Seite **Architektur** für das Gesamtbild.
- Gute Motive: "Dokument (PDF)" (einfache interne Route), "Datenanalyse (CSV)" (Route Datenanalyse, Code im
  Entscheidungsweg), "Websuche" (Route Web), "Nicht beantwortbar" (läuft automatisch auf S2: der Reflektor prüft bis zu dreimal und bricht dann mit einer Ablehnung ab, das dauert auf der CPU einige Minuten),
  "Manager-Daten" (Rolle Manager).
- Phoenix (Port 6006) zeigt die Spans je Agentenschritt.

## Erwartete Geschwindigkeit

Ohne GPU läuft das 7B-Modell auf der CPU. Pro Frage sind mehrere LLM-Aufrufe nötig (Routing, Generierung,
Reflektor), daher dauert eine Antwort zehn bis einige zehn Sekunden bis mehrere Minuten; die erste Frage nach dem
Start ist am langsamsten. Schneller, aber mit schwächerem Routing: `./start.sh --model llama3.2:3b`.
Diese Zeiten sind eine Erwartung, auf Apple Silicon vom Autor nicht gemessen.

## Befehle

```bash
./start.sh --help          # alle Optionen: --gpu, --cpu, --model NAME, --reset, --yes, --no-open, --dry-run
./stop.sh                  # stoppt den Stack, Daten bleiben
./start.sh --reset         # löscht Container-Daten und var/, beginnt neu (fragt nach; --yes überspringt)
docker compose -f docker-compose.yml logs -f app
```

## Fehlerbehebung

| Problem | Abhilfe |
|---|---|
| "Docker nicht erreichbar" | Docker Desktop starten und warten, bis es läuft |
| Zu wenig RAM | Docker Desktop > Settings > Resources > Memory auf mindestens 12 GB |
| Port belegt | Anderen Port wählen, z. B. `APP_PORT=8601 ./start.sh`. Variablen: `APP_PORT`, `MATTERMOST_PORT`, `SEARXNG_PORT`, `PHOENIX_PORT`, `ROUNDCUBE_PORT`, `OLLAMA_PORT`, `GREENMAIL_SMTP_PORT`, `GREENMAIL_IMAP_PORT` |
| Mattermost startet langsam | Auf Apple Silicon wird es emuliert; der erste Start kann mehrere Minuten dauern, einfach warten |
| Modell-Download abgebrochen | `./start.sh` erneut ausführen |
| Mail-/Chat-Fragen ohne Treffer | `./start.sh` erneut ausführen (Seed ist idempotent, danach wird neu synchronisiert) |

Details zum Betrieb (Evaluation, Szenarien, Entwicklung): [docs/RUNBOOK.md](RUNBOOK.md). Das RUNBOOK
beschreibt den Entwicklungsrechner (Linux mit NVIDIA-GPU, `make`-Ziele), nicht den Demo-Start.

## Bekannte Grenzen

- **Nur eine Demo.** Die UI hat keine Authentifizierung; die Rolle (User/Manager) wird einfach in der
  Seitenleiste gewählt.
- Die Demo-Passwörter stehen in `example.env` und sind öffentlich. Phoenix hat keine Authentifizierung.
  Dienste sind nur an `127.0.0.1` gebunden; setze den Stack nicht ungeschützt ins Netz.
- Die Code-Sandbox der Datenanalyse ist Prototyp-Niveau, kein gehärteter Sicherheitsrahmen.
- **Demo-Preset S1:** Mit `llama3.2:3b` lehnte der Reflektor von S2 in der Browser-Prüfung (`DEMO_VERIFICATION.md`) korrekte Antworten auf die PDF-, Mail- und Web-Demofragen dreimal in Folge ab; S1 beantwortete sie. Deshalb ist S1 der Demo-Standard. S2 bleibt im Expertenmodus wählbar.
- **Genauigkeit:** Mit kleinen lokalen Modellen (3B-7B) ist das Agentensystem nicht genauer als die Baseline.
  In `results/final/summary.csv` (65 Fragen): Prototyp S0 `correct_rate` 0,410, volles System S2 0,361;
  die reine Retrieval-Pipeline R4 erreicht 0,656. Diese Zahlen wurden mit dem feinabgestimmten Embedding-Modell
  auf dem Entwicklungsrechner gemessen, das ein frischer Klon nicht enthält. Einordnung in
  [docs/Endbericht_Entwurf.md](Endbericht_Entwurf.md) (Kapitel 3 Evaluation, Kapitel 5 Diskussion).
- **Apple Silicon ist nicht getestet.** Der Pfad (emuliertes Mattermost, Docker-Desktop-Speicherprüfung,
  CPU-Geschwindigkeit) wurde vom Autor nicht auf echter Apple-Hardware ausgeführt; entwickelt und getestet wurde
  auf Linux mit NVIDIA-GPU.
- Auf der CPU ist das 7B-Modell langsam (siehe oben).

## Projektstruktur, Tests, Lizenz

- `app/kmu_rag/`: Agenten, Retrieval, Ingestion, Sandbox, Evaluation und Streamlit-UI (`ui/`)
- `seed/`: synthetische Daten und Seed-Skripte (Mail, Chat, Dokumente, CSV)
- `scripts/`: Launcher-Bibliothek (`launcher/`), Screenshot- und UI-Prüfskripte
- `results/final/`: Evaluationsergebnisse; `docs/`: Runbook und Endbericht-Entwurf
- `docker-compose.yml` (Basis), `docker-compose.limits.yml` (Ressourcen-Limits, beide Modi) und `docker-compose.mac.yml` (CPU-Override ohne NVIDIA-Reservierung)

Tests (ohne Docker und Ollama):

```bash
LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false PYTHONPATH=app:. uv run pytest -q
```

Lizenz: [MIT](LICENSE).
