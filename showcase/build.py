#!/usr/bin/env python3
"""Compile showcase/dist/index.html: one self-contained static page (inline CSS, SVG and base64 fonts).

Seven UI components of the knowledge assistant, each centred in its own tall, empty stage so that a full-screen
screenshot shows exactly one component. All figures come from the repository's own result and data files.
Usage: python3 showcase/build.py
"""
from __future__ import annotations

import base64
import csv
import html
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
OUT = HERE / "dist" / "index.html"


def esc(text: object) -> str:
    return html.escape(str(text), quote=True)


# --------------------------------------------------------------------------------------------- data
def load_summary() -> dict[tuple[str, str], float]:
    out: dict[tuple[str, str], float] = {}
    with (ROOT / "results" / "final" / "summary.csv").open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            try:
                out[(row["preset"], row["metric"])] = float(row["value"])
            except ValueError:
                continue
    return out


def retail_totals() -> list[tuple[str, int]]:
    totals: dict[str, int] = {}
    with (ROOT / "data" / "structured" / "retail_sales_dataset.csv").open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            totals[row["Product Category"]] = totals.get(row["Product Category"], 0) + int(row["Total Amount"])
    return sorted(totals.items(), key=lambda kv: -kv[1])


def de_int(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def pct(x: float, digits: int = 1) -> str:
    return f"{x * 100:.{digits}f} %".replace(".", ",")


# --------------------------------------------------------------------------------------------- fonts
def font_face(file: str, family: str, weight: str, style: str = "normal") -> str:
    data = base64.b64encode((HERE / "fonts" / file).read_bytes()).decode()
    return (f"@font-face{{font-family:'{family}';font-style:{style};font-weight:{weight};font-display:block;"
            f"src:url(data:font/woff2;base64,{data}) format('woff2');}}")


FONTS = "\n".join([
    font_face("Fraunces-600.woff2", "Fraunces", "100 900"),
    font_face("IBMPlexSans-var.woff2", "IBM Plex Sans", "100 700"),
    font_face("IBMPlexMono-400.woff2", "IBM Plex Mono", "400"),
    font_face("IBMPlexMono-500.woff2", "IBM Plex Mono", "500"),
])

CSS = """
:root{--paper:#FAF7F2;--surface:#FFFFFF;--sunken:#F2EDE4;--ink:#14213D;--muted:#5C6B80;--rule:#E3DDD2;
--accent:#E85D04;--teal:#0F766E;--internal:#1D4E89;--data:#7A3E9D;--web:#C2410C;--bad:#B42318;--ok:#2F7D4F;
--serif:'Fraunces',Georgia,'Times New Roman',serif;--sans:'IBM Plex Sans',system-ui,-apple-system,'Segoe UI',sans-serif;
--mono:'IBM Plex Mono',ui-monospace,'SF Mono',Menlo,monospace;}
*{box-sizing:border-box}
html{scroll-snap-type:y proximity;scrollbar-width:none;background:var(--paper)}
html::-webkit-scrollbar{display:none}
body{margin:0;font-family:var(--sans);color:var(--ink);font-size:15px;line-height:1.5;background:var(--paper);}
.stage{min-height:175vh;display:grid;place-items:center;padding:12vh 0;}
.comp{width:min(1080px,90vw);scroll-snap-align:center;}
h1,h2,h3{font-family:var(--serif);font-weight:600;margin:0;letter-spacing:-.01em}
.eyebrow{font:500 11px/1 var(--sans);letter-spacing:.16em;text-transform:uppercase;color:var(--accent);margin-bottom:10px}
.hero h1{font-size:40px;line-height:1.1}
.hero p{margin:10px 0 0;color:var(--muted);max-width:640px}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin-top:16px}
.chip{border:1px solid var(--rule);background:var(--surface);padding:4px 10px;font:400 12px var(--mono);}
.chip b{font:500 10px var(--sans);letter-spacing:.1em;text-transform:uppercase;color:var(--muted);margin-right:8px}
.rule{height:1px;background:var(--rule);margin:16px 0 20px;position:relative}
.rule:after{content:"";position:absolute;left:0;top:-1px;width:72px;height:3px;background:var(--accent)}
.card{background:var(--surface);border:1px solid var(--rule);border-left:4px solid var(--accent);
box-shadow:0 1px 2px rgba(20,33,61,.05),0 12px 32px rgba(20,33,61,.07);padding:18px 24px}
.route{display:inline-flex;align-items:center;gap:8px;color:#fff;font:500 12px var(--sans);padding:5px 11px;letter-spacing:.02em}
.route:before{content:"";width:7px;height:7px;border-radius:50%;background:#fff;opacity:.9}
.r-internal{background:var(--internal)}.r-data{background:var(--data)}.r-web{background:var(--web)}.r-none{background:var(--bad)}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:14px 0}
.kpi{border-top:3px solid var(--teal);background:var(--paper);padding:8px 14px 9px}
.kpi small{display:block;font:500 10px var(--sans);letter-spacing:.12em;text-transform:uppercase;color:var(--muted)}
.kpi strong{display:block;font:500 23px var(--mono);margin-top:2px}
.kpi span{font-size:12px;color:var(--muted)}
.answer{font-size:16px;margin:6px 0 12px}
.badge{display:inline-block;font:500 12px var(--sans);padding:2px 9px;background:#E7EEF8;color:var(--internal);margin:0 6px 12px 0}
.badge.d{background:#F0E8F5;color:var(--data)}.badge.m{background:#FDEBDD;color:#B4530A}.badge.c{background:#EFE7F7;color:#6B3FA0}
.q{display:flex;gap:12px;align-items:center;margin-bottom:14px}
.av{width:34px;height:34px;border-radius:9px;background:#D64545;color:#fff;display:grid;place-items:center;font-size:17px}
.av.bot{background:var(--accent)}
.src{border:1px solid var(--rule);border-left:4px solid var(--internal);background:var(--surface);padding:14px 16px;margin-top:8px}
.src .id{font:400 11px var(--mono);color:var(--muted)}.src .id i{font-style:normal;color:var(--internal);margin-right:8px;font-weight:500}
.src h4{margin:6px 0 2px;font:600 15px var(--sans)}.src .meta{font-size:13px;color:var(--muted)}
.src p{margin:10px 0 0;font-size:13.5px}.src .tags{margin-top:8px;font:400 11px var(--mono);color:var(--muted)}
.sec{display:flex;align-items:center;gap:14px;margin:0 0 16px}.sec h3{font-size:22px;white-space:nowrap}
.sec:after{content:"";height:1px;background:var(--rule);flex:1}
table{border-collapse:collapse;width:100%;background:var(--surface);border:1px solid var(--rule);font-size:13.5px}
th{background:var(--sunken);text-align:left;font-weight:600;padding:8px 12px;color:var(--ink)}
td{padding:7px 12px;border-top:1px solid var(--rule)}td.n{text-align:right;font-family:var(--mono)}
td.m{font-family:var(--mono);font-size:12px;color:var(--muted)}
.code{background:#14213D;color:#E8ECF4;font:400 13px/1.65 var(--mono);padding:16px 20px;margin:6px 0 16px;overflow:hidden}
.code .k{color:#FFB77A}.code .s{color:#9FE0C9}.code .c{color:#8FA0BF}.code .f{color:#9CC1FF}
.bar{display:grid;grid-template-columns:190px 1fr 64px;align-items:center;gap:12px;margin:7px 0;font-size:13px}
.bar .t{height:16px;background:var(--sunken)}.bar .t i{display:block;height:100%}
.bar span.val{font:500 12px var(--mono);text-align:right}
.two{display:grid;grid-template-columns:1fr 1fr;gap:28px;align-items:stretch}
.two>div{display:flex;flex-direction:column}.two>div>.card{flex:1}
.role{font:500 11px var(--sans);letter-spacing:.14em;text-transform:uppercase;color:var(--muted);margin-bottom:12px;display:flex;align-items:center;gap:10px}
.role b{width:12px;height:12px;border-radius:50%;border:3px solid var(--accent);display:inline-block}
.warn{background:#FFF7E1;border-left:4px solid #E0A800;padding:10px 14px;font-size:14px;margin:10px 0 14px}
.refuse{background:#FDECEA;border-left:4px solid var(--bad);padding:12px 16px;font-size:14.5px}
.lock{display:inline-block;font:500 11px var(--sans);background:#FDEBDD;color:#B4530A;padding:2px 8px;margin-left:8px}
.run{display:grid;grid-template-columns:116px 1fr;gap:18px;padding:10px 0;border-top:1px solid var(--rule)}
.run:first-of-type{border-top:0}
.run h4{margin:0;font:600 14px var(--sans)}.run small{color:var(--muted);font-size:12px}
.verd{display:flex;gap:8px;flex-wrap:wrap;margin:6px 0}
.v{font:500 12px var(--sans);padding:3px 10px;border:1px solid var(--rule);background:var(--surface)}
.v.ok{color:var(--ok);border-color:#BFDDC9;background:#EEF7F1}.v.no{color:var(--bad);border-color:#F0C6C1;background:#FDF1EF}
.rewrite{font:400 12.5px var(--mono);color:var(--muted)}
svg text{font-family:var(--sans)}
"""


# --------------------------------------------------------------------------------------------- components
def hero(eyebrow: str, title: str, subtitle: str, chips: list[tuple[str, str]]) -> str:
    chip_html = "".join(f'<span class="chip"><b>{esc(k)}</b>{esc(v)}</span>' for k, v in chips)
    return (f'<div class="hero"><div class="eyebrow">{esc(eyebrow)}</div><h1>{esc(title)}</h1><p>{esc(subtitle)}</p>'
            f'<div class="chips">{chip_html}</div></div><div class="rule"></div>')


def kpis(items: list[tuple[str, str, str]]) -> str:
    cells = "".join(f'<div class="kpi"><small>{esc(a)}</small><strong>{esc(b)}</strong><span>{esc(c)}</span></div>'
                    for a, b, c in items)
    return f'<div class="kpis">{cells}</div>'


def c_answer() -> str:
    return f"""
<section class="stage"><div class="comp">
{hero("Agentenbasiertes RAG · KMU-Wissensassistent", "Fragen an die Wissensbasis",
      "Mehrere Agenten wählen die Quelle, prüfen Belege und begründen jede Antwort.",
      [("Modell", "llama3.2:3b"), ("Preset", "S1"), ("Rolle", "Mitarbeiter:in (User)"), ("Index", "38 Quellen")])}
<div class="q"><div class="av">☺</div><div>How many sick days do employees get per year?</div></div>
<div class="card">
<div style="display:flex;gap:12px;align-items:center;margin-bottom:6px"><div class="av bot">⚙</div>
<span class="route r-internal">Interne Wissensbasis</span></div>
{kpis([("Latenz", "6,5 s", ""), ("Schritte", "4", ""), ("Läufe", "1", "Reflektor"), ("Quellen", "1", "")])}
<div class="answer">Mitarbeitende erhalten 10 bezahlte Krankenstandstage pro Jahr; ab dem vierten aufeinanderfolgenden
Fehltag ist ein ärztliches Attest nötig. [1]</div>
<span class="badge">Dokumente · 1</span>
<div class="src"><div class="id"><i>PDF</i>file:HRPolicies_ElectricInc.pdf</div>
<h4>[1] 📄 HRPolicies_ElectricInc</h4><div class="meta">Dokument · 👥 alle Rollen · Score 0,961</div>
<p>HRPolicies_ElectricInc › 1. Holiday &amp; Leave Policy › 1.5 Special Leave Types<br>
Sick Leave: 10 days of paid sick leave per year; requires a doctor’s note for absences exceeding three consecutive days.</p>
<div class="tags">DATE: 10 days · DATE: three consecutive days</div></div>
</div></div></section>"""


def c_flow() -> str:
    def node(x, y, w, h, lines, fill, stroke, w_stroke=2.4, dim=False, ms=None):
        op = ' opacity=".5"' if dim else ""
        dash = ' stroke-dasharray="5 4"' if dim else ""
        t = "".join(f'<text x="{x + w / 2}" y="{y + 22 + i * 17}" text-anchor="middle" font-size="13.5" fill="#14213D"'
                    f' font-weight="{600 if i == 0 else 400}">{esc(s)}</text>' for i, s in enumerate(lines))
        m = (f'<text x="{x + w / 2}" y="{y + h - 9}" text-anchor="middle" font-size="11.5" fill="#5C6B80"'
             f' font-family="IBM Plex Mono,monospace">{ms}</text>') if ms else ""
        return (f'<g{op}><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{fill}" stroke="{stroke}"'
                f' stroke-width="{w_stroke}"{dash}/>{t}{m}</g>')

    def edge(d, taken=True, label=None, lx=0, ly=0):
        col, wd, dash = ("#E85D04", 3, "") if taken else ("#CBC4B8", 1.5, ' stroke-dasharray="5 4"')
        lab = f'<text x="{lx}" y="{ly}" font-size="12" fill="#5C6B80" text-anchor="middle">{esc(label)}</text>' if label else ""
        return f'<path d="{d}" fill="none" stroke="{col}" stroke-width="{wd}"{dash} marker-end="url(#a{int(taken)})"/>{lab}'

    svg = f"""
<svg viewBox="0 0 1000 300" width="100%" role="img" aria-label="Agenten-Ablauf">
<defs><marker id="a1" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="11" markerHeight="11" markerUnits="userSpaceOnUse" orient="auto">
<path d="M0 0L10 5L0 10z" fill="#E85D04"/></marker>
<marker id="a0" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="11" markerHeight="11" markerUnits="userSpaceOnUse" orient="auto">
<path d="M0 0L10 5L0 10z" fill="#CBC4B8"/></marker></defs>
{edge("M150 150 L205 150")}{edge("M355 150 L420 150")}{edge("M590 150 L650 150")}{edge("M800 150 L860 150")}
{edge("M150 160 C185 215 230 235 300 235", False)}{edge("M150 140 C190 80 320 60 420 70", False)}
{edge("M735 118 L760 82", False)}{edge("M840 54 L863 58", False)}
{node(20, 118, 130, 64, ["Manager-Agent", "(Router)"], "#E7EEF8", "#1D4E89", ms="0 ms")}
{node(205, 118, 150, 64, ["Internal-Retrieval", "Hybrid + Rerank"], "#E7EEF8", "#1D4E89", ms="3.632 ms")}
{node(420, 118, 170, 64, ["Relevanzprüfung", "Grader"], "#E4F2EC", "#2F7D4F", ms="2.151 ms")}
{node(650, 118, 150, 64, ["Generator", "(LLM)"], "#E7EEF8", "#14213D", ms="689 ms")}
{node(860, 118, 120, 64, ["Antwort"], "#E4F2EC", "#2F7D4F")}
{node(300, 205, 150, 56, ["Data-Analysis", "pandas · Sandbox"], "#F4EAF8", "#7A3E9D", dim=True)}
{node(420, 38, 150, 56, ["Web-Search", "SearXNG"], "#FDEBDD", "#C2410C", dim=True)}
{node(690, 24, 150, 56, ["Reflektor", "max. 3 Läufe"], "#FFF3CD", "#E0A800", dim=True)}
{node(865, 34, 115, 56, ["Abbruch", "Refusal"], "#FBE3E0", "#B42318", dim=True)}
</svg>"""
    rows = [("1. Manager-Agent", 0), ("2. Internal-Retrieval-Agent", 3632), ("3. Relevanzprüfung", 2151),
            ("4. Antwortgenerierung", 689)]
    colors = ["#1D4E89", "#1D4E89", "#2F7D4F", "#14213D"]
    top = max(ms for _, ms in rows)
    bars = "".join(f'<div class="bar"><span>{esc(n)}</span><div class="t"><i style="width:{max(ms / top * 100, .6):.1f}%;'
                   f'background:{c}"></i></div><span class="val">{de_int(ms)}</span></div>'
                   for (n, ms), c in zip(rows, colors))
    return f"""
<section class="stage"><div class="comp">
<div class="eyebrow">Transparenz</div><h2 style="font-size:34px">Agenten-Ablauf</h2>
<div class="rule"></div>
<div class="card" style="border-left-color:var(--internal)">{svg}
<div style="font-size:13px;color:var(--muted);margin:14px 0 6px">Dauer je Schritt (ms)</div>{bars}
<div style="font-size:12.5px;color:var(--muted);margin-top:12px;font-family:var(--mono)">Summe der Schritte: 6.472 ms ·
Gesamtlatenz: 6.481 ms · Route: Regel „HR-/Richtlinienthema erkannt“</div></div>
</div></section>"""


def c_sources() -> str:
    rows = [
        ("📄", "PDF", "HRPolicies_ElectricInc", "alle", "file:HRPolicies_ElectricInc.pdf", 41),
        ("📄", "PDF", "Report_25", "mgr", "file:Report_25.pdf", 12),
        ("📊", "CSV", "retail_sales_dataset", "alle", "csv:retail_sales_dataset.csv", 1),
        ("📊", "CSV", "spend_analysis_dataset", "mgr", "csv:spend_analysis_dataset.csv", 1),
        ("🗄️", "SQL", "staff (Personal)", "mgr", "sql:staff", 1),
        ("✉️", "E-Mail", "Angebot Stadtwerke Innsbruck – EcoCharge Pro", "alle", "mail:Vertrieb/m04-stadtwerke", 1),
        ("✉️", "E-Mail", "Gehaltsrunde 2026", "mgr", "mail:Management/m12-gehaltsrunde", 1),
        ("💬", "Chat", "#Allgemein: Save the Date – Sommerfest", "alle", "chat:general/g1-sommerfest", 1),
    ]

    def acc(a):
        return '👥 alle Rollen' if a == "alle" else '🔒 nur Manager'

    body = "".join(f'<tr><td>{i} {esc(t)}</td><td>{esc(n)}</td><td>{acc(a)}</td><td class="n">{c}</td>'
                   f'<td class="m">{esc(s)}</td></tr>' for i, t, n, a, s, c in rows)
    return f"""
<section class="stage"><div class="comp">
{hero("Wissensbasis", "Quellen, Zugriff und Synchronisation",
      "Dokumente, Tabellen, E-Mails und Chats werden rollenbasiert indexiert.",
      [("Rolle", "Manager:in"), ("Index", "structure-base"), ("Synchronisation", "alle 5 Min.")])}
{kpis([("Quellen", "49", "indexiert"), ("Abschnitte", "323", "im Index"), ("Quelltypen", "5", "PDF · CSV · SQL · Mail · Chat"),
       ("Zugriff", "2 Rollen", "User · Manager")])}
<div class="sec"><h3>Indexierte Quellen</h3></div>
<table><thead><tr><th>Typ</th><th>Titel</th><th>Zugriff</th><th style="text-align:right">Abschnitte</th><th>Quelle</th></tr></thead>
<tbody>{body}</tbody></table>
</div></section>"""


def c_data() -> str:
    totals = retail_totals()
    (top_name, top_val), second, third = totals[0], totals[1], totals[2]
    answer = (f"{top_name} hat mit {de_int(top_val)} den höchsten Gesamtumsatz "
              f"({second[0]} {de_int(second[1])}, {third[0]} {de_int(third[1])}).")
    trs = "".join(f'<tr><td>{esc(n)}</td><td class="n">{de_int(v)}</td></tr>' for n, v in totals)
    return f"""
<section class="stage"><div class="comp">
<div class="eyebrow">Datenanalyse</div><h2 style="font-size:34px">Analyse statt Raten</h2>
<div class="rule"></div>
<div class="q"><div class="av">☺</div><div>Which product category has the highest total revenue in the retail sales data?</div></div>
<div class="card" style="border-left-color:var(--data)">
<div style="display:flex;gap:12px;align-items:center;margin-bottom:6px"><div class="av bot">⚙</div>
<span class="route r-data">Datenanalyse</span></div>
{kpis([("Latenz", "2,6 s", ""), ("Schritte", "3", ""), ("Läufe", "1", "Reflektor"), ("Quellen", "1", "CSV")])}
<div class="answer">{esc(answer)}</div>
<span class="badge d">Daten · 1</span>
<div style="font:500 11px var(--sans);letter-spacing:.12em;text-transform:uppercase;color:var(--muted);margin:6px 0">
Generierter Analysecode · Sandbox</div>
<div class="code"><span class="k">import</span> pandas <span class="k">as</span> pd<br>
df = pd.<span class="f">read_csv</span>(<span class="s">"retail_sales_dataset.csv"</span>)<br>
result = (df.<span class="f">groupby</span>(<span class="s">"Product Category"</span>)[<span class="s">"Total Amount"</span>]<br>
&nbsp;&nbsp;&nbsp;&nbsp;.<span class="f">sum</span>().<span class="f">sort_values</span>(ascending=<span class="k">False</span>))</div>
<table style="max-width:420px"><thead><tr><th>Product Category</th><th style="text-align:right">Total Amount</th></tr></thead>
<tbody>{trs}</tbody></table>
</div></div></section>"""


def c_rbac() -> str:
    q = "What was Electric Inc’s total revenue in 2025?"
    return f"""
<section class="stage"><div class="comp">
<div class="eyebrow">Zugriffsschutz</div><h2 style="font-size:34px">Dieselbe Frage, zwei Rollen</h2>
<div class="rule"></div>
<div class="q"><div class="av">☺</div><div>{esc(q)}</div></div>
<div class="two">
<div><div class="role"><b></b>Mitarbeiter:in (User)</div>
<div class="card" style="border-left-color:var(--bad)">
<span class="route r-internal">Interne Wissensbasis</span>
<div class="refuse" style="margin-top:14px">Dazu liegen mir in den für Ihre Rolle freigegebenen Quellen keine Informationen vor.</div>
<div style="margin-top:14px;font-size:13px;color:var(--muted)">Quellen: 0 · Manager-Inhalte: 0 · RBAC-Filter aktiv</div></div></div>
<div><div class="role"><b style="background:var(--accent)"></b>Manager:in</div>
<div class="card" style="border-left-color:var(--ok)">
<span class="route r-internal">Interne Wissensbasis</span>
<div class="answer" style="margin-top:14px">Electric Inc erzielte 2025 einen Umsatz von 120 Mio. € (+15 % gegenüber dem Vorjahr)
bei einer Bruttomarge von 42 %. [1]</div>
<span class="badge">Dokumente · 1</span>
<div class="src"><div class="id"><i>PDF</i>file:Report_25.pdf</div><h4>[1] 📄 Report_25</h4>
<div class="meta">Dokument · 🔒 nur Manager · Score 0,912</div></div></div></div>
</div></div></section>"""


def c_reflector() -> str:
    runs = [
        ("Durchlauf 1", "5 Abschnitte abgerufen, 0 relevant · Fallback Websuche", [("belegt", 1), ("relevant", 1), ("vollständig", 0)],
         "Neue Suchanfrage: „Electric Inc Firmenwagen Richtlinien Regeln“"),
        ("Durchlauf 2", "5 Abschnitte abgerufen, 0 relevant · Fallback Websuche", [("belegt", 0), ("relevant", 1), ("vollständig", 0)],
         "Neue Suchanfrage: „Electric Inc Firmenwagen Richtlinien Regeln Belegschaftsverkehr“"),
        ("Durchlauf 3", "5 Abschnitte abgerufen, 0 relevant · Fallback Websuche", [("belegt", 0), ("relevant", 1), ("vollständig", 0)],
         "Abbruch: nach 3 Durchläufen keine ausreichend belegte Antwort"),
    ]
    body = ""
    for name, detail, verdicts, last in runs:
        chips = "".join(f'<span class="v {"ok" if v else "no"}">{esc(k)} {"✓" if v else "✗"}</span>' for k, v in verdicts)
        body += (f'<div class="run"><div><h4>{name}</h4><small>Reflektor-Agent</small></div>'
                 f'<div><div style="font-size:13.5px">{esc(detail)}</div><div class="verd">{chips}</div>'
                 f'<div class="rewrite">{esc(last)}</div></div></div>')
    return f"""
<section class="stage"><div class="comp">
<div class="eyebrow">Zuverlässigkeit · Vollständiges System (S2)</div><h2 style="font-size:34px">Reflektor-Schleife und kontrollierter Abbruch</h2>
<div class="rule"></div>
<div class="q"><div class="av" style="background:#B4530A">☺</div><div>Gibt es bei Electric Inc eine Firmenwagen-Regelung?</div></div>
<div class="card" style="border-left-color:var(--bad)">
<span class="route r-internal">Interne Wissensbasis</span>
{kpis([("Latenz", "48,9 s", ""), ("Schritte", "21", ""), ("Läufe", "3", "Reflektor"), ("Quellen", "0", "")])}
<div class="answer">Es liegen keine ausreichenden oder widersprüchlichen Daten vor, um diese Frage zuverlässig zu beantworten.</div>
<div class="warn">Der Reflektor-Agent konnte nach drei Durchläufen keine ausreichend belegte Antwort finden.</div>
<div style="margin-top:8px">{body}</div></div>
</div></section>"""


def c_eval() -> str:
    s = load_summary()
    presets = ["R0", "R1", "R2", "R3", "R4"]
    metrics = [("recall@5", "Recall@5", "#1D4E89"), ("mrr", "MRR", "#0F766E"), ("ndcg@5", "nDCG@5", "#E85D04"),
               ("correct_rate", "Korrektheit", "#7A3E9D")]
    w, h, left, bottom = 560, 250, 40, 34
    gw = (w - left) / len(presets)
    bw = gw * 0.19
    parts = []
    for gi, p in enumerate(presets):
        for mi, (key, _lab, col) in enumerate(metrics):
            v = s.get((p, key), 0.0)
            bh = v * (h - bottom - 10)
            x = left + gi * gw + gw * 0.08 + mi * (bw + 3)
            y = h - bottom - bh
            parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{bh:.1f}" fill="{col}"/>')
        parts.append(f'<text x="{left + gi * gw + gw / 2:.1f}" y="{h - 12}" text-anchor="middle" font-size="13" fill="#14213D">{p}</text>')
    for tick in (0, .25, .5, .75, 1):
        y = h - bottom - tick * (h - bottom - 10)
        parts.append(f'<line x1="{left}" x2="{w}" y1="{y:.1f}" y2="{y:.1f}" stroke="#E3DDD2"/>'
                     f'<text x="{left - 6}" y="{y + 4:.1f}" text-anchor="end" font-size="11" fill="#5C6B80">{int(tick * 100)} %</text>')
    chart = f'<svg viewBox="0 0 {w} {h}" width="100%" role="img">{"".join(parts)}</svg>'
    legend = "".join(f'<span style="margin-right:16px;font-size:12.5px"><i style="display:inline-block;width:11px;height:11px;'
                     f'background:{c};margin-right:6px"></i>{lab}</span>' for _k, lab, c in metrics)
    sysrows = "".join(
        f'<div class="bar" style="grid-template-columns:120px 1fr 64px"><span>{lab}</span><div class="t"><i style="width:'
        f'{s[(p, "correct_rate")] * 100:.1f}%;background:{col}"></i></div><span class="val">{pct(s[(p, "correct_rate")])}</span></div>'
        for p, lab, col in (("S0", "S0 Prototyp", "#1D4E89"), ("S1", "S1 ohne Reflektor", "#0F766E"), ("S2", "S2 vollständig", "#E85D04")))
    best = max(presets, key=lambda p: (s[(p, "correct_rate")], s[(p, "mrr")]))
    n = int(s[("R0", "n")])
    return f"""
<section class="stage"><div class="comp">
{hero("Forschungsergebnisse", "Evaluation", "Retrieval-Ablation, Agentensystem und Zugriffsschutz auf dem gemeinsamen Testsatz.",
      [("Quelle", "results/final")])}
{kpis([("Testfragen", str(n), "Offline-Testset"), ("Konfigurationen", "8", "R0–R4, S0–S2"),
       ("Bestes Retrieval", best, f"Korrektheit {pct(s[(best, 'correct_rate')])}"),
       ("RBAC-Leak-Rate", pct(max(s[(p, 'rbac_leak_rate')] for p in presets + ['S0', 'S1', 'S2'])), "Maximum über alle Presets")])}
<div class="two" style="grid-template-columns:1.25fr 1fr;gap:34px">
<div><div class="sec"><h3>Retrieval-Ablation R0–R4</h3></div>{chart}<div style="margin-top:6px">{legend}</div></div>
<div><div class="sec"><h3>Agentensystem</h3></div>{sysrows}
<p style="font-size:13px;color:var(--muted);margin-top:14px">Routing-Genauigkeit S1/S2: {pct(s[('S1', 'routing_accuracy')])} ·
mit kleinen lokalen Modellen erreicht S2 die Korrektheit des Prototyps S0 nicht.</p></div>
</div></div></section>"""


def build() -> str:
    body = "".join([c_answer(), c_flow(), c_sources(), c_data(), c_rbac(), c_reflector(), c_eval()])
    icon = ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' "
            "rx='7' fill='%2314213D'/%3E%3Ccircle cx='16' cy='16' r='6' fill='%23E85D04'/%3E%3C/svg%3E")
    return (f'<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,'
            f'initial-scale=1"><title>KMU-Wissensassistent</title><link rel="icon" href="{icon}"><style>{FONTS}\n{CSS}</style>'
            f'</head><body>{body}</body></html>')


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(build(), encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size / 1024:.0f} KiB)")


if __name__ == "__main__":
    main()
