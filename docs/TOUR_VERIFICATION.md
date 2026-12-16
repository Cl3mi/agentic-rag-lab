# Verifikation: Screenshot-Tour, Design und GPU-Betrieb

Stand: 2026-12-14, Branch `feat/public-demo-launcher`. Geprüft auf dem Linux-Entwicklungsrechner (x86, 6 Kerne, 16 GB RAM,
NVIDIA GTX 1660 SUPER mit 6 GB VRAM), **nicht auf einem Mac**. Rohdaten: `results/tour-gallery/` (Screenshots und
`report.json`), Logs lokal in `results/demo-logs/` (nicht eingecheckt).

## Aufbau der Prüfung
1. Frischer Klon **von GitHub** (`git clone -b feat/public-demo-launcher`), kein `.env`, `var/`, `models/`.
2. `./start.sh` ohne Argumente: automatische Moduswahl, Ergebnis `Modus: GPU (NVIDIA, 6144 MB)`, Modell `llama3.2:3b`
   (Standard für GPUs unter 8 GB), Compose-Projekt `kmu-demo` mit verschobenen Ports neben dem Entwicklungs-Stack.
3. Ein Watchdog stoppte nur den Test-Stack bei weniger als 1,8 GB freiem RAM, CPU über 92 % für etwa 12 s oder VRAM über
   5800 MB. **Er hat nie ausgelöst** (816 Messpunkte): freier RAM mindestens 3,6 GB, Host-CPU höchstens 85 %,
   VRAM höchstens 2,7 GB.
4. Playwright-Lauf `scripts/verify_tour.py` über alle 14 Haltepunkte: Zähler und Titel des Banners, Status „Bereit für
   Screenshot“, keine Streamlit-Exception, bei Frage-Schritten Route, Rolle, Ablehnung und „keine Manager-Quelle für User“;
   bei Schritt 13 eine ausgefüllte Live-Ergebnistabelle. **14/14 Schritte bestanden, jeweils im ersten Versuch.**

## Ergebnis des Live-Testlaufs (Schritt 13, Preset S1, 6 Fragen, eine je Kategorie)
Routing 66,7 %, Recall@5 50 % (nur Fragen mit Quellen), korrekte Ablehnung 66,7 %, RBAC-Leaks 0 %, Latenz p50 3,4 s
(die erste Frage lädt das Modell: p95 29 s). Zwei Fragen schlugen fehl und stehen so in der Tabelle: `rbac-001` wurde an
die Datenanalyse statt an die interne Wissensbasis geroutet, `mc-001` an die Websuche. Das ist die bekannte
Routing-Schwäche des 3B-Modells (Routing-Genauigkeit der Offline-Evaluation: 50,8 %), kein Darstellungsfehler. Die
Stichprobe ist klein und deterministisch (erste Frage je Kategorie); sie ersetzt nicht die Offline-Evaluation
(`results/final`, 65 Fragen, LLM-Judge).

## Gefundene und behobene Fehler (aus dem echten Browser-Lauf, nicht aus Unit-Tests)
| Fehler | Ursache | Behebung |
|---|---|---|
| `--gpu` verweigert, Auto-Modus wählt CPU, obwohl die GPU nutzbar ist | Erkennung suchte nur eine Docker-Runtime `nvidia`; moderne Setups geben die GPU als CDI-Gerät `nvidia.com/gpu` frei | `detect_gpu` akzeptiert beides, Test mit CDI-Ausgabe |
| Design nur beim ersten Seitenaufruf sichtbar | „einmal pro Sitzung“-Schutz in `inject_theme`: Streamlit entfernt Elemente, die ein Lauf nicht erneut ausgibt | Stylesheet in jedem Lauf ausgeben, Regressionstest |
| Design fehlte komplett nach einer CSS-Änderung | Ein CSS-**Kommentar** mit HTML-Tags (`<div ...>`) lässt DOMPurify (`st.html`) das ganze `<style>` verwerfen | Kommentar bereinigt, Test: kein `<` in irgendeinem Stylesheet |
| Theme der App (`config.toml`) wirkungslos im Container | `Dockerfile` kopierte `.streamlit/` nicht | `COPY .streamlit ./.streamlit` |
| Screenshots zeigten nur den Viewport bzw. den Seitenfuß | Streamlit scrollt in einem inneren Container; `full_page` greift nicht | Capture misst den höchsten scrollbaren Container, scrollt nach oben, vergrößert den Viewport |
| Banner-Knöpfe „Zurück/Tour beenden“ leer | Selektoren der älteren Streamlit-Struktur, weiße Schrift auf weißem Grund | Selektoren für Streamlit 1.68, Text und Nachfahren hell |
| Rechte Leiste der Architekturseite abgeschnitten | Spaltenverhältnis und fehlendes `min-width:0` | Spalten 3:1,4, Umbruch, kompakter Rail-Modus |
| Live-Tabelle zeigte `None` | `st.dataframe` ignoriert `na_rep` des Stylers | Anzeigekopie mit „–“, Test |
| Flow-Graph-Schrift winzig, Zeitleiste alphabetisch und in Standardblau | zu kleine Schriftgrade, Standard-Balkendiagramm | größere Schrift, Altair-Zeitleiste in Ausführungsreihenfolge mit Palettenfarben |

## Nicht verifiziert
- **Apple Silicon / MacBook M4** und der CPU-Pfad mit `qwen2.5:7b` (siehe `docs/DEMO_VERIFICATION.md`). Der GPU-Lauf hier
  nutzte `llama3.2:3b`; das Standardmodell auf GPUs ab 8 GB (`qwen2.5:7b`) wurde nicht ausgeführt.
- Das Aussehen auf anderen Bildschirmgrößen als 1500 px Breite, im Dunkelmodus (nicht vorgesehen) und im Ausdruck.
- Schriftgrößen im Agenten-Graphen sind besser, aber bei Spaltenbreite noch klein (der Graph ist breit und flach).
- Google Fonts werden per `@import` geladen; ohne Internet greifen die Systemschriften (Georgia, Systemsans, Monospace).
- Die Antwortqualität wurde nicht bewertet, nur Darstellung, Route und Zugriffsschutz. Kleine lokale Modelle routen und
  reflektieren oft falsch (Offline-Evaluation: S2 erreicht S0 nicht, siehe Seite „Evaluation“).
- Der Fokus-Modus wurde im Browser einmal bestätigt (Seitenleiste und Kopfzeile verschwinden, Inhalt bildfüllend), nicht
  über alle 14 Schritte.
