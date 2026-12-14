# Verifikation: Public-Demo-Launcher (`./start.sh`)

Stand: 2026-12-14, Branch `feat/public-demo-launcher`. Geprüft auf dem **Linux-Entwicklungsrechner (x86, 6 Kerne,
16 GB RAM)**, nicht auf einem Mac. Rohdaten: `results/demo-verification/` (Reports und Screenshots),
Logs: `results/demo-logs/` (lokal, nicht eingecheckt).

## Was geprüft wurde

1. **Sauberer Klon** (`git clone` in ein leeres Verzeichnis ohne `.env`, `var/`, `models/`) und `./start.sh` mit
   Compose-Projekt `kmu-demo` und verschobenen Ports, parallel zum Entwicklungs-Stack.
   Ergebnis: Exit 0, alle sechs Schritte, 39 Mails und 80 Chat-Beiträge geladen, nur die Basis-Indizes
   (`fixed-base`, `structure-base`) gebaut (kein feinabgestimmtes Modell nötig), App `healthy`.
2. **Idempotenz:** zweiter `./start.sh` in 33 s, "0 message(s) appended", "0 post(s) created", keine neuen Downloads.
3. **Browser-Prüfung aller sieben Demo-Fragen** (`scripts/verify_demo.py`, Playwright): Flow-Graph vorhanden,
   passendes Quellen-Badge, Technische Details mit Modell und Preset, Route-Zeile, Rolle, keine "nur Manager"-Karten
   für User; dazu: Klick auf eine Demo-Frage von der Wissensbasis-Seite wechselt in den Chat, Architektur-Seite
   rendert ohne Fehler.
4. **Ressourcenbegrenzung** (nach einem Rechnerabsturz, siehe unten) mit Watchdog.

## Ergebnisse (Modell `llama3.2:3b`, CPU im Docker)

| Lauf | Preset | Ergebnis |
|---|---|---|
| Erster Lauf | S2 | 4/7: pdf, mail, web scheitern (3 von 3 Versuchen, Reflektor lehnt korrekte Antworten ab); chat, data, manager-data, refusal bestehen |
| Gleiche Fragen | S1 | pdf (Router sendet die deutsche Frage an Datenanalyse), mail, web: mail und web bestehen; pdf nach Umformulierung ebenfalls |
| **Ausgelieferter Pfad** (`.env` frisch aus `example.env`, Standard S1) | S1 | **6/7**: pdf, mail, chat, data, manager-data, web bestehen im ersten Versuch (13-41 s je Antwort); refusal scheitert, weil S1 ohne Reflektor die unbeantwortbare Frage per Websuche "beantwortet" |
| Danach: Refusal-Frage fest auf S2 | S2 (nur diese Frage) | besteht (2. Versuch, 118,8 s): Reflektor-Durchläufe bis zur Ablehnung |
| Mit den Standard-Ressourcenlimits | S1 | data und pdf bestehen (94,8 s / 116,3 s, CPU auf 3 Kerne begrenzt) |
| Zusatzchecks | – | Wissensbasis-Klick wechselt in den Chat: bestanden; Architektur-Seite: bestanden |

Daraus folgen zwei Produktentscheidungen, die im Code stehen: `DEFAULT_PRESET=S1` in `example.env` (S2 lehnt mit
kleinen Modellen zu oft ab) und die Refusal-Demofrage setzt selbst S2 (`DemoQuestion.preset`). Die pdf-Demofrage
verwendet die englische Formulierung, die der lokale Router zuverlässig der Dokumentroute zuordnet.

## Zwischenfall: Rechnerabsturz und Gegenmaßnahmen

Ein 7B-Lauf (`qwen2.5:7b`, CPU) neben dem laufenden Entwicklungs-Stack hat 100 % CPU und den gesamten RAM
beansprucht, der Rechner ist abgestürzt. **Der 7B-Lauf wurde deshalb auf diesem Rechner nicht abgeschlossen: es gibt
keine 7B-Messwerte.** Danach:

- `docker-compose.mac.yml` begrenzt jetzt CPU und RAM (Ollama: halbe Kerne der Docker-VM, mind. 2, und 4 GB bei
  3B / 8 GB bei 7B; App 2 CPU / 4 GB; Mattermost 3 GB), Ollama bearbeitet eine Anfrage und hält ein Modell.
- Die Thread-Zahl von torch/BLAS wird auf das CPU-Limit gesetzt (sonst reihen sich Threads in der Quota ein).
- `LLM_TIMEOUT_S` (jetzt konfigurierbar, im Demo-Stack 600 s): mit nur 2 CPUs lief die Datenfrage in einen
  `ReadTimeout` bei 120 s.
- Alle Demo-Dienste starten nie von selbst neu (`restart: "no"`): nach dem Absturz waren sie sonst automatisch
  wieder hochgefahren.
- Die erneute Prüfung lief unter Aufsicht eines Watchdogs, der den Test-Stack bei weniger als 1,8 GB freiem RAM oder
  CPU-Auslastung über 92 % gestoppt hätte. Er hat nicht ausgelöst: freier RAM mindestens 4,4 GB, Host-CPU höchstens
  67 %. (Ein erster Watchdog auf Basis der Load-Average hat ausgelöst; die Load-Average war irreführend, weil
  Threads in der CPU-Quota warten. Das war die Ursache für die Thread-Begrenzung.)

## Nicht verifiziert

- **Apple Silicon / MacBook M4:** Emulation von `mattermost-preview` (amd64), Docker-Desktop-Speicherprüfung,
  `bash` 3.2, `!reset` mit Compose 2.24-2.29 (hier Compose 5.8) und reale CPU-Antwortzeiten sind nicht gemessen.
- **`qwen2.5:7b` (Standardmodell des Launchers):** nicht erfolgreich durchgelaufen, s. o. Auf dem Mac könnten
  Antwortzeiten und die Router-/Reflektor-Qualität von den 3B-Werten abweichen; `--model llama3.2:3b` ist der Rückfall.
- Antwortqualität im Sinne von Korrektheit wurde nicht bewertet, nur Route, Badges und das Rendering der Visualisierung.
  Die Modellnichtdeterminismus-Wiederholungen (bis 3 Versuche je Frage) sind im Report je Frage ausgewiesen.
- Die Daten- und Websuche-Demofrage hängen von SearXNG-Suchmaschinen im Internet ab und können sich ändern.
