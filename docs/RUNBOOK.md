# Runbook – Lokaler KMU-Wissensassistent

Dieses Runbook beschreibt, wie das System auf einem neuen Rechner aufgesetzt, demonstriert und evaluiert wird.
Alle Befehle werden im Repository-Wurzelverzeichnis ausgeführt.

## 1. Voraussetzungen

| Komponente | Version / Hinweis |
|---|---|
| Linux mit NVIDIA-GPU | getestet mit GTX 1660 Super (6 GB VRAM); ohne GPU funktioniert alles, nur deutlich langsamer |
| Docker + Docker Compose v2 | `docker compose version` |
| NVIDIA Container Toolkit | `docker run --rm --gpus all nvidia/cuda:12.4.1-base-ubuntu22.04 nvidia-smi` muss die GPU zeigen |
| uv | `curl -LsSf https://astral.sh/uv/install.sh \| sh`, danach `uv python install 3.11` |
| RAM / Speicher | ≥ 16 GB RAM, ≈ 25 GB freier Speicher (Modelle, Images, Indizes) |
| Internet | nur für den ersten Start (Images, Modelle, Python-Pakete) und für die Websuche |

## 2. Erstinstallation

```bash
git clone git@github.com:Cl3mi/agentic-rag-lab.git && cd agentic-rag-lab
git checkout feat/endbericht-final-system
cp example.env .env            # Werte prüfen, siehe Abschnitt 8
make install                   # Python-Abhängigkeiten + spaCy-Modelle
make up                        # alle Container starten
docker compose ps              # alle Dienste "running"/"healthy"; ollama-init "exited (0)"
docker compose exec ollama ollama pull qwen2.5:7b   # Bewertungsmodell (nur für die Evaluation; ca. 4,7 GB)
make seed                      # (nach JEDEM Neustart des Stacks wiederholen, siehe Abschnitt 10) E-Mails und Chat-Nachrichten in GreenMail/Mattermost laden
make sync                      # alle Indizes aufbauen (erster Lauf lädt Embedding-Modelle, einige Minuten; siehe Abschnitt 10)
```

### Dienste und Adressen

| Dienst | URL / Port | Zweck |
|---|---|---|
| Wissensassistent (Streamlit) | http://localhost:8501 | Chat, Wissensbasis, Feedback |
| Arize Phoenix | http://localhost:6006 | Traces der Agentenschritte |
| Mattermost | http://localhost:8065 | simulierter Unternehmens-Chat |
| Roundcube | http://localhost:8082 | Webmail für das GreenMail-Postfach |
| GreenMail | SMTP 3025, IMAP 3143 | simulierter Mailserver |
| SearXNG | http://localhost:8080 | lokale Metasuche für den Web-Agenten |
| Ollama (Compose) | http://localhost:${OLLAMA_PORT:-11435} | Sprachmodelle |

Alle Ports sind nur an `127.0.0.1` gebunden. Ollama läuft im Compose-Stack auf **11435** (11434 ist auf dem
Entwicklungsrechner von einem separaten `ollama-dev`-Container belegt), Roundcube auf **8082** (8081 ist belegt). Auf einem
frischen Rechner funktionieren auch 11434/8081 – dann `OLLAMA_PORT`, `OLLAMA_URL`, `ROUNDCUBE_PORT`, `ROUNDCUBE_URL`
in `.env` anpassen.

Lokale Entwicklung ohne App-Container: `make app` startet Streamlit direkt mit `uv` (die übrigen Dienste laufen weiter in Docker).

## 3. Demo-Ablauf (ca. 15 Minuten)

1. **Rolle User, PDF-Frage:** „Wie viele Krankenstandstage bekommen Mitarbeitende pro Jahr?" → Antwort mit Quelle `HRPolicies_ElectricInc.pdf`; „Quellen" und „Entscheidungsweg" aufklappen (Route *internal*, Begründung, Reflektor-Urteil).
2. **E-Mail- und Chat-Wissen:** eine Frage aus `app/kmu_rag/eval/testset.yaml` mit Kategorie `mail_chat` stellen; der Link in der Quellenkarte öffnet die Mail in Roundcube bzw. den Thread in Mattermost.
3. **Datenanalyse:** „Which product category has the highest total revenue in the retail sales data?" → Route *data*, im Entscheidungsweg ist der erzeugte Code und das Ergebnis sichtbar (Electronics).
4. **Websuche:** „Wie hoch ist der Großglockner?" → Route *web*, Quellen sind Web-Treffer.
5. **Zugriffskontrolle:** Rolle **Manager**: „What was Electric Inc's total revenue in 2025?" → €120 Mio. Dann Rolle **User**, gleiche Frage → keine Zahlen, Hinweis auf fehlende Daten/Berechtigung.
6. **Reflektor:** „In which year was Electric Inc founded?" → mehrere Durchläufe im Entscheidungsweg, danach ehrliche Ablehnung.
7. **Upload und Synchronisation:** Seite „Wissensbasis" → `scripts/screenshots/assets/Kantine_Speiseplan_KW03.md` hochladen (Rolle User) → „Jetzt synchronisieren" zeigt das neue Dokument → im Chat „Was gibt es am Mittwoch in der Kantine?".
8. **Änderung einer Quelle:** `make scenario ACTION=apply NAME=<name>` (Namen: `pdf-update`, `mail-correction`, `chat-edit`) → „Jetzt synchronisieren" → die betroffene Frage liefert die neue Antwort. Danach `make scenario ACTION=revert NAME=<name> && make sync`.
9. **Feedback:** eine Antwort mit 👍/👎 bewerten → Seite „Feedback".
10. **Transparenz:** http://localhost:6006 → Projekt öffnen → letzten Trace anklicken: Spans für Manager, Retrieval, Generierung, Reflektor mit Laufzeiten.

## 4. Tests

```bash
make test        # Unit-Tests, ohne Docker/Ollama, < 1 Minute
```

Lokale Prozesse und CLIs verwenden die `.env` des Entwicklers. Enthält sie LangSmith-Schlüssel (`LANGSMITH_TRACING=true`),
versuchen Tests und CLIs, `api.smith.langchain.com` zu erreichen. Daher immer mit Präfix ausführen:

```bash
LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false PYTHONPATH=app:. uv run pytest -q
```

(Im Compose-Stack ist das Tracing für `app` und `seed` fest ausgeschaltet und die Schlüssel sind geleert; Traces gehen nur an
das lokale Phoenix.)

## 5. Embedding-Fine-Tuning

```bash
make finetune    # Paare erzeugen → trainieren → evaluieren → Index structure-finetuned synchronisieren
cat results/finetune/metrics.json
```

Hinweise für Rechner mit 6 GB GPU und root-eigenen Verzeichnissen (siehe Abschnitt 10):

- Plain-MNRL-Training läuft bei Batchgröße 16 auf 6 GB in einen CUDA-OOM. Das Training mit **`--loss cached`** aufrufen
  (`uv run python -m kmu_rag.finetune.train --loss cached`); Ergebnis des dokumentierten Laufs: 3 Epochen, lr 2e-5, ca. 5 Minuten.
- Die Host-CLIs lesen `var/index/` und schreiben `models/`; diese Verzeichnisse gehören nach dem Container-Betrieb `root`.
  Entweder Besitzer korrigieren (Abschnitt 10) oder die Host-Läufe mit einem host-eigenen Laufzeitverzeichnis ausführen:
  `VAR_DIR=var/host PYTHONPATH=app LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false OLLAMA_URL=http://localhost:11435 uv run python -m kmu_rag.finetune.<modul>`.
- Das Makefile-Ziel `make finetune` setzt host-lesbares `var/index` voraus.
- Auswertung des dokumentierten Laufs: kleines Testset – siehe Limitationen im Endbericht (Testfragen von einem
  3B-Modell erzeugt, 5 zurückgehaltene Dokumente); nicht als allgemeiner Benchmark lesen.

Dauer: Paar-Erzeugung ca. 2–5 s je Textabschnitt, Training wenige Minuten auf der GPU. Das Training benötigt die GPU
exklusiv; das Makefile entlädt dafür das Sprachmodell aus Ollama.

## 6. Evaluation

```bash
make eval-smoke                                              # 1 Frage je Kategorie, R0 + S2, ca. 10 Minuten
PYTHONPATH=app uv run python -m kmu_rag.eval.run --presets R0,R1,R2,R3,R4 --out results/final-eval
#   → letzte Zeile "best retrieval preset: Rn"; bei Abweichung BEST_RETRIEVAL in app/kmu_rag/config.py setzen
PYTHONPATH=app uv run python -m kmu_rag.eval.run --presets S0,S1,S2 --out results/final-eval
cat results/final-eval/tables.md
```

- **Bewertungsmodell:** `qwen2.5:7b` muss im verwendeten Ollama vorhanden sein (`docker compose exec ollama ollama pull qwen2.5:7b`,
  `make eval` erledigt das; bei einem eigenständigen Ollama dort `ollama pull qwen2.5:7b`). Auf 6 GB läuft das 7B-Modell teilweise auf der CPU.
- **Eine GPU, ein Ollama:** Evaluation und Fine-Tuning nur gegen einen Ollama gleichzeitig laufen lassen; nicht parallel zu einem
  anderen GPU-Lauf (Modellwechsel und Speicherdruck verfälschen Latenzen).
- Läufe sind fortsetzbar: derselbe `--out`-Ordner überspringt bereits erledigte Zeilen.
- Der Lauf erzeugt zuerst alle Antworten (Generierungsmodell) und bewertet sie danach (Bewertungsmodell), damit Ollama nur einmal das Modell wechselt.
- Synchronisationsfragen setzen die Seed-Daten zurück, spielen Szenarien ein und setzen am Ende wieder zurück (`--no-reset` unterbindet das).
- Dauer des vollständigen Laufs: mehrere Stunden; er kann unbeaufsichtigt laufen.
- Bericht neu erzeugen ohne neue Läufe: `make eval-report EVAL_OUT=results/final-eval`.

## 7. Screenshots und Endbericht

```bash
PYTHONPATH=app:. uv run python -m scripts.screenshots.capture --check   # alle Bedienelemente gefunden?
make screenshots                                                         # results/screenshots/*.png + index.md
# Ergebnisse später einfrieren: results/final/ wird bewusst mit `git add -f` bzw. über die Ausnahme in .gitignore versioniert
make report REPORT_RESULTS=results/final                                 # docs/Endbericht_Entwurf.md aus der Vorlage
```

Texte werden ausschließlich in `docs/Endbericht_Entwurf.template.md` bearbeitet; `docs/Endbericht_Entwurf.md` wird
generiert. Zahlen niemals von Hand eintragen, sondern als Token (`{{metric:S2:correct_rate:pct}}`, siehe Kopf von
`scripts/fill_report.py`).

## 8. Konfiguration (`.env`)

| Variable | Standard | Bedeutung |
|---|---|---|
| `OLLAMA_URL` | `http://localhost:11435` (Host); im App-Container `http://ollama:11434` | Ollama-Endpunkt für lokal gestartete Prozesse |
| `OLLAMA_PORT` | `11435` | veröffentlichter Host-Port des Ollama-Containers |
| `LLM_MODEL` / `JUDGE_MODEL` | `llama3.2:3b` / `qwen2.5:7b` | Generierungs- und Bewertungsmodell |
| `EMBED_MODEL_BASE` / `EMBED_MODEL_FINETUNED` | `intfloat/multilingual-e5-base` / `models/e5-electric-ft` | Embedding-Modelle |
| `IMAP_HOST` / `IMAP_PORT` / `IMAP_USER` / `IMAP_PASSWORD` | `localhost` / `3143` / `wissen@electric-inc.local` / `wissen` | Postfach des Assistenten |
| `MATTERMOST_URL` / `MATTERMOST_TOKEN` / `MATTERMOST_TEAM` | `http://localhost:8065` / leer (der Seed schreibt `var/mattermost_token`, Modus 0600) / `electric-inc` | Chat-Konnektor |
| `MM_ADMIN_USER` / `MM_ADMIN_PASSWORD` | `admin` / siehe `example.env` | Mattermost-Admin (Seed und Screenshots) |
| `SEARXNG_URL` | `http://localhost:8080` | Websuche |
| `PHOENIX_COLLECTOR_ENDPOINT` | leer = aus | Tracing, z. B. `http://localhost:6006/v1/traces` |
| `SYNC_INTERVAL_S` | `300` | Intervall der Hintergrund-Synchronisation |
| `ROUNDCUBE_PORT` / `ROUNDCUBE_URL` | `8082` / `http://localhost:8082` | Webmail |
| `VAR_DIR` | `var` | Laufzeitverzeichnis (Indizes, Feedback, Uploads); für Host-Läufe siehe Abschnitt 10 |
| `LANGSMITH_TRACING` / `LANGCHAIN_TRACING_V2` | – | in Tests und CLIs immer auf `false` setzen (siehe Abschnitt 4) |

Nach Änderungen an `.env`: `docker compose up -d app` (Container) bzw. Streamlit neu starten (lokal).

## 9. Fehlerbehebung

**Port 11435 oder 8082 belegt.** Ein anderer Dienst nutzt den Port (`ss -ltnp | grep -E '11435|8082'`). In `.env`
`OLLAMA_PORT`/`OLLAMA_URL` bzw. `ROUNDCUBE_PORT`/`ROUNDCUBE_URL` ändern und `docker compose up -d` ausführen. Läuft auf
dem Rechner ein weiterer Ollama (z. B. `ollama-dev` auf 11434), teilen sich beide dieselbe GPU: immer nur gegen einen
Ollama generieren, siehe unten.

**GPU-Speicher voll (CUDA out of memory, sehr langsame Antworten).** Auf 6 GB passt praktisch nur ein Modell.
`docker compose exec ollama ollama ps` zeigt geladene Modelle, `docker compose exec ollama ollama stop <modell>` entlädt
eines. Das 7B-Bewertungsmodell läuft teilweise auf der CPU und ist entsprechend langsam – das ist erwartet. Beim
Fine-Tuning vorher das Sprachmodell entladen; bei OOM `--loss cached` verwenden (siehe `make finetune`).

**Mattermost-Konnektor liefert keine Nachrichten.** `MATTERMOST_TOKEN` ist leer oder ungültig (der Konnektor protokolliert
dann eine Warnung und liefert keine Einträge). Token neu erzeugen: als Admin anmelden → System Console → Integrations →
Integration Management → „Enable Personal Access Tokens" aktivieren → Profil → Security → Personal Access Tokens →
„Create Token" → Wert in `.env` als `MATTERMOST_TOKEN` eintragen → `docker compose up -d app` → `make sync`.
Prüfen: `curl -s -H "Authorization: Bearer $MATTERMOST_TOKEN" http://localhost:8065/api/v4/users/me` liefert JSON.

**Keine E-Mails im Postfach / im Index.** GreenMail speichert nur im Arbeitsspeicher; nach einem Neustart des Containers
`make seed` und `make sync` erneut ausführen (Abschnitt 10).

**Websuche liefert nichts.** `curl "http://localhost:8080/search?q=test&format=json"` muss JSON liefern; bei HTTP 403 ist
das JSON-Format in der SearXNG-Konfiguration nicht aktiviert (`formats: [html, json]` in der mitgelieferten
`settings.yml`) – Container neu starten. Ohne Internetverbindung schlägt die Websuche erwartungsgemäß fehl.

**Keine Traces in Phoenix.** `PHOENIX_COLLECTOR_ENDPOINT` in `.env` setzen und die App neu starten; Phoenix muss vor der
App laufen.

**Erster Start sehr langsam / hängt beim Laden.** Embedding-, Re-Ranking- und spaCy-Modelle werden beim ersten Gebrauch
heruntergeladen (≈ 2 GB). Danach liegen sie im Hugging-Face-Cache und das System läuft offline.

**Streamlit zeigt alte Antworten / falsche Konfiguration.** Seite neu laden; bei Codeänderungen den App-Container neu
bauen: `docker compose up -d --build app`.

**Alles zurücksetzen.** `make down`, `rm -rf var/`, `docker volume ls` prüfen und bei Bedarf Mattermost-Volume löschen,
dann ab Abschnitt 2 `make up` neu beginnen.

## 10. Betrieb: Neustart, Synchronisation, Rechte

**Nach jedem Neustart des Stacks `make seed` und `make sync` ausführen.**

- GreenMail hält Postfächer nur im Arbeitsspeicher: wird der Container neu erzeugt (`docker compose up -d --force-recreate`,
  `make down && make up`, Update des Images), sind die E-Mails weg. `make seed` lädt sie erneut (idempotent), danach `make sync`.
- Mattermost überlebt ein Neuerzeugen des Containers (anonyme Volumes), **nicht** aber `docker compose down` gefolgt von `up`:
  dann sind Team, Kanäle und der Token weg und `make seed` legt alles neu an.
- Reicht der Festplattenplatz unter `/home` nicht (Docker-Root liegt dort), stirbt die eingebettete Datenbank von Mattermost
  (API liefert 500, Team 404). Abhilfe: `docker compose restart mattermost`, dann `make seed` und `make sync`.
  Vor großen Pulls/Builds `df -h /home` prüfen.
- `make seed` baut das Seed-Image neu und läuft als Host-Benutzer, damit die Dateien in `data/` und `var/` (inkl. des Tokens
  `var/mattermost_token`, Modus 0600) dem Host-Benutzer gehören.

**Die Oberfläche ist der Synchronisierer.** Der Streamlit-Prozess (App-Container) startet die Hintergrund-Synchronisation
(Standard alle 300 s) und hält den Index im Speicher. Ein `make sync` von einem anderen Prozess aus schreibt den Index auf die
Platte; die laufende App sieht ihn aber erst bei ihrem nächsten Synchronisationslauf (höchstens `SYNC_INTERVAL_S` Sekunden) oder
nach „Jetzt synchronisieren“. Für Demos daher nach `make sync` im UI einmal „Jetzt synchronisieren“ drücken. Eine
prozessübergreifende Dateisperre verhindert gleichzeitige Läufe.

**Neue private Quellen brauchen eine explizite Regel in `sources.yaml`.** Der Standard ist **permissiv**
(`default: [manager, user]`): jede neue CSV, SQLite-Tabelle, jeder Chat-Kanal oder Mail-Ordner ist sonst automatisch für beide
Rollen sichtbar. Für jede neue vertrauliche Quelle vor der ersten Synchronisation eine Regel ergänzen, z. B.
`- match: "csv:gehaelter.csv"` / `roles: [manager]`; die erste passende Regel gewinnt. Private Mattermost-Kanäle werden
unabhängig davon immer als „nur Manager“ behandelt. Danach `make sync` (Rollen werden als Metadaten neu geschrieben).

**Root-eigene Verzeichnisse `var/index/` und `models/`.** Der App-Container läuft als `root` und legt `var/index/` (Modus 0700)
sowie `models/` an; Host-CLIs (Fine-Tuning, Evaluation) können sie dann nicht lesen/schreiben. Optionen:

```bash
docker compose exec app chown -R 1000:1000 /app/models /app/var/index   # 1000 = Host-Benutzer (id -u)
# oder, ohne Besitzer zu ändern: Host-Läufe mit eigenem Laufzeitverzeichnis (host-eigene Kopie der Indizes)
VAR_DIR=var/host PYTHONPATH=app LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false uv run python -m kmu_rag.ingestion.sync
```

Nach dem Fine-Tuning einmal synchronisieren, damit der App-Container seinen Index `structure-finetuned` aufbaut:
`docker compose exec app python -m kmu_rag.ingestion.sync --index structure-finetuned` (oder einmal im UI synchronisieren).

**DNS / IPv6.** Der IPv6-Resolver des Hosts ist aus Containern nicht erreichbar; Namensauflösungen dauerten bis zu 8 s und
Image-Pulls schlugen fehl. Die Dienste `ollama`, `ollama-init` und `searxng` setzen deshalb `dns: [1.1.1.1, 8.8.8.8]` in
`docker-compose.yml`. Bei langsamen Suchen oder Pull-Fehlern auf anderen Rechnern zuerst DNS/IPv6 prüfen. `ghcr.io` ist auf dem
Entwicklungsrechner nicht erreichbar; das Dockerfile installiert `uv` daher von PyPI.

**Zwei Ollama-Instanzen, eine GPU.** Neben dem Compose-Ollama (11435) kann ein eigenständiger `ollama-dev` (11434) laufen; beide
teilen sich die 6 GB. Immer nur gegen einen generieren; Modelle mit `ollama stop <modell>` entladen.

## 11. Sicherheitshinweise (vor dem Einsatz lesen)

- **Keine Authentifizierung in der Oberfläche.** Die Rolle (Manager:in / Mitarbeiter:in) wird in der Seitenleiste per Auswahl
  gewechselt; jede Person mit Zugriff auf Port 8501 kann Manager sein. Die Durchsetzung der Rollen (Vorfilter im Retrieval,
  Datenkatalog je Rolle) erfolgt serverseitig, ersetzt aber keine Anmeldung. Für den Betrieb außerhalb eines geschützten
  Netzes ist ein vorgeschalteter Login (z. B. Reverse-Proxy mit SSO) nötig. Ports sind standardmäßig nur an `127.0.0.1` gebunden.
- **Die Python-Sandbox ist prototypreif.** Vom Modell erzeugter Code läuft in einem Unterprozess (`python -I`) mit AST-Allowlist,
  Audit-Hook und Ressourcenlimits unter demselben Betriebssystembenutzer, ohne Namespace-/seccomp-Isolation. Eine statische
  Prüfung fand erreichbare Modulobjekte über nicht gesperrte Namen (nicht ausgenutzt). **Es gibt keinen unabhängigen,
  gezielten Angriffstest der Sandbox.** Die eigentliche Schutzschicht ist der Datenkatalog je Rolle. Für einen produktiven
  Einsatz die Ausführung in einem Container mit seccomp, ohne Netz und mit schreibgeschütztem Dateisystem betreiben.
- **Phoenix hat keine Authentifizierung und speichert Inhalte, die nur Managern zugänglich sind** (Fragen, Kontexte und
  Antworten stehen in den Traces). Nur an Loopback binden, nicht freigeben. Traces gehen nie an LangSmith.
- **Die Websuche sendet die Originalfrage ins Internet** (nie umformulierte oder interne Texte); sie ist per Konfiguration abschaltbar.
- Links in LLM-Antworten (`[Text](URL)`) werden klickbar dargestellt, aber nie automatisch abgerufen.
