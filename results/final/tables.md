# Evaluationsergebnisse

## Tabelle 1: Retrieval-Ablation (interne Fragen)

| Konfiguration | Recall@5 | MRR | nDCG@5 | Korrektheit (≥4/5) |
|---|---|---|---|---|
| R0 | 0.80 | 0.76 | 0.76 | 54.1 % |
| R1 | 0.79 | 0.79 | 0.77 | 59.0 % |
| R2 | 0.77 | 0.77 | 0.75 | 59.0 % |
| R3 | 0.75 | 0.71 | 0.70 | 62.3 % |
| R4 | 0.82 | 0.74 | 0.75 | 65.6 % |

Beste Retrieval-Konfiguration (Korrektheit, dann MRR): **R4**

## Tabelle 2: Systemevaluation (gesamtes Testset)

| Konfiguration | Korrektheit | Halluzinationsrate | Routing-Genauigkeit | RBAC-Leaks | korrekte Ablehnungen | Ø Durchläufe | Latenz Median | Latenz p95 |
|---|---|---|---|---|---|---|---|---|
| S0 | 41.0 % | 0.0 % | – | 0.0 % | 100.0 % | 1.26 | 2.8 s | 16.1 s |
| S1 | 39.3 % | 13.1 % | 50.8 % | 0.0 % | 90.9 % | 1.00 | 4.4 s | 12.8 s |
| S2 | 36.1 % | 3.3 % | 50.8 % | 0.0 % | 100.0 % | 2.21 | 14.4 s | 35.4 s |

## Tabelle 3: Latenz je Route

| Konfiguration | Route | n | Median | p95 |
|---|---|---|---|---|
| S0 | internal | 60 | 2.8 s | 16.1 s |
| S0 | none | 1 | 11.0 s | 11.0 s |
| S1 | internal | 16 | 8.5 s | 19.3 s |
| S1 | data | 18 | 3.6 s | 20.2 s |
| S1 | web | 27 | 3.1 s | 6.2 s |
| S2 | internal | 18 | 7.9 s | 40.9 s |
| S2 | data | 17 | 16.5 s | 29.7 s |
| S2 | web | 26 | 15.5 s | 31.2 s |

## Tabelle 4: Korrektheit je Kategorie (S2)

| Kategorie | Korrektheit |
|---|---|
| data | 50.0 % |
| mail_chat | 10.0 % |
| pdf | 14.3 % |
| rbac | 66.7 % |
| sync | 50.0 % |
| unanswerable | 100.0 % |
| web | 40.0 % |

Synchronisation (S2): korrekt vor Änderung 50.0 %, nach Änderung 50.0 %.
