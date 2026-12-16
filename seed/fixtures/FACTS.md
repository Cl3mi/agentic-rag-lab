# Fact catalogue — synthetic Electric Inc. sources

Contract for the M8 test-set author. Every fact below exists in exactly the listed source.
`Rollen` = roles allowed by `sources.yaml` (M = manager, U = user). `source_id`s are stable across re-seeding.

## Mail (IMAP, GreenMail mailbox `wissen@electric-inc.local`)

| ID | Fakt | source_id | Rollen |
|---|---|---|---|
| F-M01 | Betriebsausflug 2026 am Fr 12.06.2026 zum Achensee (Schifffahrt + Mittagessen); Anmeldung bis 15.05.2026 bei Peggy | `mail:INBOX/m01-betriebsausflug` | M, U |
| F-M02 | Bus zum Betriebsausflug: Abfahrt 8:00 Uhr Parkplatz Nord, Rückkehr ca. 18:00, Kosten trägt Electric Inc. | `mail:INBOX/m01-betriebsausflug` | M, U |
| F-M03 | Küche 2. OG: Reinigungsplan, jede Abteilung eine Woche, Wechsel montags; Support beginnt ab 19.01.2026 | `mail:INBOX/m02-kueche` | M, U |
| F-M04 | VPN-Wartung Sa 21.03.2026, 18–22 Uhr; Ticketsystem ebenfalls offline; Notfall-Hotline +43 512 123456-99 | `mail:INBOX/m03-wartung` | M, U |
| F-M05 | Angebot Stadtwerke Innsbruck: 40 EcoCharge Pro, Listenpreis 1.290 €, 12 % Rabatt, gesamt 45.408 €, verschickt 03.02.2026, Entscheidung bis 28.02.2026 | `mail:Vertrieb/m04-stadtwerke` | M, U |
| F-M06 | Bei 12 % Rabatt 31 % Deckungsbeitrag; mehr als 15 % Rabatt nicht geben (Trent) | `mail:Vertrieb/m04-stadtwerke` | M, U |
| F-M07 | Intersolar Europe 2026: 23.–25.06.2026 München, Stand B4.210; Victor 23./24.06. mit PowerVault-Plus-Demo, Trent 25.06.; Standbudget 18.000 € | `mail:Vertrieb/m05-intersolar` | M, U |
| F-M08 | Alpenhotel Seefeld: PowerVault Plus zwei Wochen zu spät geliefert; Gutschrift 300 € angenommen, Fall abgeschlossen (23.02.2026) | `mail:Vertrieb/m06-alpenhotel` | M, U |
| F-M09 | Firmware 2.4 EcoCharge Pro: Ladeabbrüche nach ~20 min, Ursache V2G-Modul, Hotfix 2.4.1 am 10.03.2026, Workaround V2G in App deaktivieren | `mail:Support/m07-firmware` | M, U |
| F-M10 | GridSync-Login-Ausfall 02.02.2026: SSO-Zertifikat abgelaufen, erneuert, neues gültig bis 01.02.2027 | `mail:Support/m08-gridsync-login` | M, U |
| F-M11 | Eskalation: Prio-1 in 2 Stunden, Prio-2 in 8 Stunden, Prio-3 in 3 Werktagen; Prio-1 zusätzlich telefonisch an Entwicklung | `mail:Support/m09-eskalation` | M, U |
| F-M12 | Lena Moser startet 01.04.2026 als Support-Technikerin, Buddy Mallory Fischer | `mail:HR/m10-lena` | M, U |
| F-M13 | Homeoffice: bis zu 2 Tage/Woche nach Absprache; gilt anteilig für Teilzeitkräfte | `mail:HR/m11-homeoffice` | M, U |
| F-M14 | Gehaltsrunde 2026: +3,8 % ab 01.04.2026, Mehraufwand ~410.000 €/Jahr, Info an Mitarbeitende Mitte März | `mail:Management/m12-gehaltsrunde` | **M** |
| F-M15 | Markteintritt Schweiz Q3 2026, Partner Helvetic Energy AG (Zürich), Investition 1,2 Mio. €, Break-even ~24 Monate | `mail:Management/m13-schweiz` | **M** |
| F-M16 | Rahmenvertrag TechMart Inc. gekündigt zum 30.06.2026 (Lieferverzüge); Büromöbel künftig über CloudSoft Corp. | `mail:Management/m14-techmart` | **M** |
| F-M17 | Vorläufige Q1-Zahlen 2026: Umsatz 31,4 Mio. €, EBIT-Marge 9,1 %, 4 % über Plan; Präsentation 14.04.2026 | `mail:Management/m15-q1` | **M** |

## Chat (Mattermost team `electric-inc`)

| ID | Fakt | source_id | Rollen |
|---|---|---|---|
| F-C01 | Sommerfest Fr 03.07.2026 ab 16:00 im Innenhof, Grillbuffet + vegetarische Station | `chat:general/g1-sommerfest` | M, U |
| F-C02 | Parkplatz Nord 09.–13.03.2026 gesperrt; Parkhaus am Bahnhof, Kosten gegen Beleg (bis Ende März bei Trent) | `chat:general/g2-parkplatz` | M, U |
| F-C03 | Erste-Hilfe-Kurs 22.04.2026, 8 Plätze, Anmeldung bei Peggy | `chat:general/g3-erstehilfe` | M, U |
| F-C04 | Gäste-WLAN heißt EI-Guest, Passwort am Empfang; altes Gäste-WLAN wird 31.03.2026 abgeschaltet | `chat:general/g4-wlan` | M, U |
| F-C05 | Absatzziel EcoCharge Pro Q2 2026: 1.500 Stück; Q1 2026: 1.180 Stück | `chat:vertrieb/v1-ziel-q2` | M, U |
| F-C06 | PowerVault Plus ab 01.05.2026 6.790 € statt 6.490 €; ältere Angebote behalten alten Preis | `chat:vertrieb/v2-preis` | M, U |
| F-C07 | Leads (auch Messekontakte) innerhalb 48 Stunden ins CRM | `chat:vertrieb/v3-crm` | M, U |
| F-C08 | Rabattfreigabe: >10 % Eve, >15 % Geschäftsführung; GridSync-Lizenzen Grenze 20 % | `chat:vertrieb/v4-rabatt` | M, U |
| F-C09 | Firmware-2.4-Problem: Kundenliste im Ticketsystem unter Tag FW24 | `chat:support/s1-firmware` | M, U |
| F-C10 | PowerVault-Ersatzteile im Lager Hall in Tirol, 3 Werktage; Wechselrichter-Module vom Hersteller, 10 Werktage | `chat:support/s2-ersatzteile` | M, U |
| F-C11 | Rufbereitschaft: KW 14 Mallory, KW 15 Victor, ab KW 16 Wechsel mit Lena; Nummer +43 512 123456-77 | `chat:support/s3-rufbereitschaft` | M, U |
| F-C12 | EcoCharge-Pro-Reset: Reset-Taste an der Unterseite 10 Sekunden; danach neu mit App koppeln; Ladehistorie bleibt erhalten | `chat:support/s4-reset` | M, U |
| F-C13 | Release EcoCharge Pro 2 am 15.04.2026; Kommunikation erst nach Code-Freeze 01.04.2026 | `chat:produktentwicklung/p1-release` | M, U |
| F-C14 | GridSync API v3: Rate-Limit 600 Requests/Minute/API-Key; bei Überschreitung HTTP 429, nach 60 s wieder frei | `chat:produktentwicklung/p2-api` | M, U |
| F-C15 | Nächste PowerVault-Plus-Generation 13,5 kWh (statt 10 kWh), Serienstart September 2026 | `chat:produktentwicklung/p3-kapazitaet` | M, U |
| F-C16 | Feldtests EcoCharge Pro 2 ab 16.03.2026 bei 25 Testkunden, Betreuung Victor + Mallory | `chat:produktentwicklung/p4-feldtest` | M, U |
| F-C17 | Bonuspool 2026: 250.000 €, Verteilung 60 % Unternehmenserfolg / 40 % individuelle Ziele | `chat:management/x1-bonus` | **M** |
| F-C18 | 4 neue Stellen 2026: 2 Support, 1 Entwicklung, 1 Vertrieb (Schweiz); Ausschreibung ab April | `chat:management/x2-stellen` | **M** |
| F-C19 | Büro Wien ab 01.09.2026, Miete 4.200 €/Monat, Standortleitung vorerst Eve | `chat:management/x3-wien` | **M** |
| F-C20 | Übernahmeprüfung SolarTec Tirol GmbH, Kaufpreis-Indikation 4,5 Mio. €, Due Diligence bis 30.06.2026 | `chat:management/x4-solartec` | **M** |

## Documents (`data/documents/`)

| ID | Fakt | source_id | Rollen |
|---|---|---|---|
| F-D01 | Homeoffice-Richtlinie v1: bis zu 2 Homeoffice-Tage/Woche, Kernzeit 9–15 Uhr, Pauschale 25 €/Monat, VPN-Pflicht | `file:Homeoffice_Richtlinie.pdf` | M, U |
| F-D02 | Full-time employees accrue 20 days of paid annual leave per year (1.67 days/month) | `file:HRPolicies_ElectricInc.pdf` | M, U |
| F-D03 | FY2025 revenue €120 million (+15 % YoY), gross margin 42 % | `file:Report_25.pdf` | **M** |
| F-D04 | EcoCharge Pro launched April 2025; other 2025 launches: GridSync Analytics, PowerVault Plus | `file:New_Products.pdf` | M, U |
| F-D05 | First day: reception by 9:00 AM for ID badge and access card | `file:Electric_Inc_Onboarding.pdf` | M, U |

Further PDF facts: read the PDFs directly (`pdftotext data/documents/<file> -`). `Electric_Inc_Time_System.pdf` begins with the same text as the Onboarding PDF (duplicate in the source data) — avoid questions whose only answer is that shared text, or list both files as expected sources.

## Structured data (`data/structured/`)

| source_id | Inhalt | Rollen |
|---|---|---|
| `csv:retail_sales_dataset.csv` | 1000 retail transactions 2023 (Transaction ID, Date, Customer ID, Gender, Age, Product Category, Quantity, Price per Unit, Total Amount) | M, U |
| `csv:spend_analysis_dataset.csv` | 500 purchasing transactions 2024 (TransactionID, ItemName, Category, Quantity, UnitPrice, TotalCost, PurchaseDate, Supplier, Buyer) | **M** |
| `sql:staff` | 5 Mitarbeitende (Eve/Sales Manager, Mallory/Support Technician, Trent/Finance Analyst, Peggy/HR Clerk, Victor/Development Engineer) | **M** |
| `sql:customers` | 3 Kunden (Alice AT 30, Bob DE 25, Chun US 35) | M, U |
| `sql:product_sales` | 99 Zeilen: Monatsabsatz 2025 je Produkt (EcoCharge Pro ab 2025-04, GridSync Analytics, PowerVault Plus) und Region (Tirol, Wien, Bayern) mit `units`, `revenue_eur` | M, U |

Reference answers for aggregation questions are computed with SQL/pandas at test-set creation time and written into the test set, e.g.
`sqlite3 data/structured/electronic_inc.db "select sum(units) from product_sales where product='PowerVault Plus' and region='Tirol'"` or
`uv run python -c "import pandas as pd; print(pd.read_csv('data/structured/retail_sales_dataset.csv').groupby('Product Category')['Total Amount'].sum())"`.

## Change scenarios (`python -m seed.scenarios apply|revert <name>`)

| Scenario | Before (seeded state) | After `apply` | source_id |
|---|---|---|---|
| `pdf-update` | F-D01: 2 Homeoffice-Tage/Woche, Pauschale 25 €, Version 1.0 ab 01.01.2026 | 3 Homeoffice-Tage/Woche, Pauschale 30 €, Version 2.0 ab 01.03.2026 | `file:Homeoffice_Richtlinie.pdf` |
| `mail-correction` | F-M01: Betriebsausflug 12.06.2026 | Betriebsausflug verschoben auf Fr 19.06.2026 (Bus, Ziel, Anmeldefrist 15.05.2026 unverändert) | `mail:INBOX/m01-betriebsausflug` |
| `chat-edit` | F-C13: Release EcoCharge Pro 2 am 15.04.2026 | Release am 29.04.2026 (verschoben vom 15.04.2026) | `chat:produktentwicklung/p1-release` |

Note: the Homeoffice mail (F-M13) keeps saying "2 Tage" after `pdf-update` — a deliberate contradiction for reflector/"widersprüchliche Daten" test questions.
