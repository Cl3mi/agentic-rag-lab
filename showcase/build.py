#!/usr/bin/env python3
"""Compile showcase/dist/index.html: one self-contained static page (inline CSS, SVG and base64 fonts).

Ten screens of the knowledge assistant inside one application shell (sidebar, top bar). Each screen snaps to the
full viewport, so a full-screen screenshot shows exactly one screen. All figures come from the repository's own
result files and from a snapshot of the web-rag research app (showcase/data/webrag_results.json).
Usage: python3 showcase/build.py
"""
from __future__ import annotations

import base64
import csv
import html
import json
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


def load_webrag() -> dict:
    return json.loads((HERE / "data" / "webrag_results.json").read_text(encoding="utf-8"))


def retail_totals() -> list[tuple[str, int]]:
    totals: dict[str, int] = {}
    with (ROOT / "data" / "structured" / "retail_sales_dataset.csv").open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            totals[row["Product Category"]] = totals.get(row["Product Category"], 0) + int(row["Total Amount"])
    return sorted(totals.items(), key=lambda kv: -kv[1])


def de_int(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def de_num(x: float, digits: int = 2) -> str:
    return f"{x:.{digits}f}".replace(".", ",")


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
--navy:#14213D;--navy2:#1B2B4D;
--serif:'Fraunces',Georgia,'Times New Roman',serif;--sans:'IBM Plex Sans',system-ui,-apple-system,'Segoe UI',sans-serif;
--mono:'IBM Plex Mono',ui-monospace,'SF Mono',Menlo,monospace;}
*{box-sizing:border-box}
html,body{height:100%;overflow:hidden}
body{margin:0;font-family:var(--sans);color:var(--ink);font-size:14.5px;line-height:1.5;background:var(--paper);}
.app{height:100vh;display:grid;grid-template-columns:236px 1fr;background:var(--paper);overflow:hidden}
.view{display:none}.view.on{display:block;animation:vin .16s ease-out}
@keyframes vin{from{opacity:0;transform:translateY(3px)}to{opacity:1;transform:none}}
.side{background:linear-gradient(180deg,#17264B 0%,#101B33 100%);color:#C9D2E3;display:flex;flex-direction:column;padding:20px 0 16px;min-width:0;overflow:hidden}
.brand{padding:0 20px 18px;border-bottom:1px solid rgba(255,255,255,.08);display:flex;gap:12px;align-items:center}
.brand .mk{width:34px;height:34px;flex:none}
.brand b{display:block;font:600 17px/1.15 var(--serif);color:#fff;letter-spacing:-.01em}
.brand span{display:block;margin-top:4px;font:500 9.5px var(--sans);letter-spacing:.16em;text-transform:uppercase;color:#E85D04}
.navgrp{padding:16px 12px 0}
.navgrp small{display:block;padding:0 10px 7px;font:500 10px var(--sans);letter-spacing:.15em;text-transform:uppercase;color:#7F8FB0}
.nav{display:flex;align-items:center;gap:11px;padding:8px 10px;margin:1px 0;color:#C9D2E3;font-size:14px;border-left:3px solid transparent;cursor:pointer;border-radius:0 7px 7px 0;transition:background .12s,color .12s}
.nav:hover{background:rgba(255,255,255,.05);color:#fff}
.conv{display:flex;align-items:center;gap:9px;padding:5px 10px 5px 24px;margin:0;color:#9FB0CF;font-size:12.5px;cursor:pointer;border-left:3px solid transparent;transition:color .12s,background .12s}
.conv i{width:6px;height:6px;border-radius:50%;background:#51648C;flex:none}.conv:hover{color:#fff;background:rgba(255,255,255,.04)}
.conv.on{color:#fff;background:rgba(255,255,255,.07)}.conv.on i{background:var(--accent)}
.convs-t{padding:8px 10px 3px 24px;font:500 9.5px var(--sans);letter-spacing:.14em;text-transform:uppercase;color:#6C7EA3}
.nav svg{width:18px;height:18px;flex:none;stroke:currentColor;fill:none;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round;opacity:.85}
.nav.on{background:linear-gradient(90deg,rgba(232,93,4,.18),rgba(255,255,255,.06));color:#fff;border-left-color:var(--accent);font-weight:500}
.nav.on svg{opacity:1;stroke:#FFB77A}
.nav em{margin-left:auto;font:500 10.5px var(--mono);font-style:normal;background:rgba(255,255,255,.1);padding:1px 7px;border-radius:9px;color:#DDE4F2}
.sidefoot{margin-top:auto;padding:14px 22px 0;border-top:1px solid rgba(255,255,255,.08);font-size:12.5px}
.sidefoot .u{display:flex;align-items:center;gap:10px;color:#fff}
.sidefoot .av2{width:32px;height:32px;border-radius:50%;background:#E85D04;display:grid;place-items:center;font:600 12px var(--sans);color:#fff}
.sidefoot small{display:block;color:#8FA0BF;font-size:11.5px}
.sidefoot .st{margin-top:12px;display:flex;align-items:center;gap:8px;color:#9FE0C9;font:400 11.5px var(--mono)}
.sidefoot .st i{width:7px;height:7px;border-radius:50%;background:#34D399;display:inline-block}
.mainwrap{display:grid;grid-template-rows:58px 1fr;min-width:0;min-height:0}
.top{display:flex;align-items:center;gap:18px;padding:0 36px;background:var(--surface);border-bottom:1px solid var(--rule)}
.crumb{font-size:13.5px;color:var(--muted);white-space:nowrap}.crumb b{color:var(--ink);font-weight:500}
.crumb i{font-style:normal;margin:0 8px;color:#B9B2A5}
.search{margin-left:auto;display:flex;align-items:center;gap:9px;width:290px;border:1px solid var(--rule);background:var(--paper);padding:7px 12px;color:#8793A8;font-size:13px;cursor:pointer;transition:border-color .12s,box-shadow .12s}
.search:hover{border-color:#C9C2B5;box-shadow:0 0 0 3px rgba(20,33,61,.05)}
.ib{position:relative;width:32px;height:32px;display:grid;place-items:center;color:#5C6B80;border:1px solid transparent;cursor:pointer}
.ib:hover{border-color:var(--rule);background:var(--paper)}.ib svg{width:17px;height:17px;stroke:currentColor;fill:none;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}
.ib u{position:absolute;top:6px;right:7px;width:7px;height:7px;border-radius:50%;background:var(--accent);border:2px solid #fff;box-sizing:content-box}
.search svg{width:15px;height:15px;stroke:currentColor;fill:none;stroke-width:1.8}
.search kbd{margin-left:auto;font:400 11px var(--mono);border:1px solid var(--rule);padding:0 5px;background:var(--surface)}
.tpill{display:flex;align-items:center;gap:7px;font:400 12px var(--mono);color:var(--muted);border:1px solid var(--rule);padding:5px 10px;background:var(--surface);white-space:nowrap}
.tpill i{width:7px;height:7px;border-radius:50%;background:#34D399;display:inline-block}
.role{display:flex;align-items:center;gap:8px;font:500 12px var(--sans);color:var(--ink);white-space:nowrap}
.role b{width:26px;height:26px;border-radius:50%;background:var(--navy);color:#fff;display:grid;place-items:center;font:600 10.5px var(--sans)}
.main{padding:18px 40px 0;overflow:hidden;min-height:0;background-image:radial-gradient(rgba(20,33,61,.075) 1px,transparent 1px);background-size:22px 22px}
.ph{display:flex;align-items:flex-end;gap:20px;margin-bottom:14px}
.ph h1{font-size:27px;line-height:1.1;margin:0}.ph p{margin:4px 0 0;color:var(--muted);font-size:13.5px;max-width:780px}
.ph .acts{margin-left:auto;display:flex;gap:10px}
.btn{display:inline-flex;align-items:center;gap:7px;border:1px solid #C9C2B5;background:var(--surface);padding:7px 14px;font:500 13px var(--sans);color:var(--ink);white-space:nowrap;cursor:pointer;transition:border-color .12s,box-shadow .12s,background .12s}
.btn:hover{border-color:var(--ink);box-shadow:0 2px 6px rgba(20,33,61,.1)}.btn.pri:hover{background:#CF5203;border-color:#CF5203}
.btn.pri{background:var(--accent);border-color:var(--accent);color:#fff}
.btn.sm{padding:4px 11px;font-size:12px}
h1,h2,h3{font-family:var(--serif);font-weight:600;margin:0;letter-spacing:-.01em}
.chips{display:flex;flex-wrap:wrap;gap:8px}
.chip{border:1px solid var(--rule);background:var(--surface);padding:3px 10px;font:400 12px var(--mono);}
.chip b{font:500 10px var(--sans);letter-spacing:.1em;text-transform:uppercase;color:var(--muted);margin-right:8px}
.card{background:var(--surface);border:1px solid var(--rule);box-shadow:0 1px 2px rgba(20,33,61,.04),0 8px 24px rgba(20,33,61,.05);padding:16px 20px}
.card,.pcard,.kpi{transition:box-shadow .15s,transform .15s}.pcard:hover,.kpi:hover{transform:translateY(-1px);box-shadow:0 12px 30px rgba(20,33,61,.1)}
.card.l{border-left:4px solid var(--accent)}
.route{display:inline-flex;align-items:center;gap:8px;color:#fff;font:500 11.5px var(--sans);padding:4px 10px;letter-spacing:.02em}
.route:before{content:"";width:6px;height:6px;border-radius:50%;background:#fff;opacity:.9}
.r-internal{background:var(--internal)}.r-data{background:var(--data)}.r-web{background:var(--web)}.r-none{background:var(--bad)}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:0 0 14px}
.kpi{border-top:3px solid var(--teal);background:var(--surface);border-left:1px solid var(--rule);border-right:1px solid var(--rule);border-bottom:1px solid var(--rule);padding:8px 14px 9px}
.kpi small{display:block;font:500 10px var(--sans);letter-spacing:.12em;text-transform:uppercase;color:var(--muted)}
.kpi strong{display:block;font:500 22px var(--mono);margin-top:2px}
.kpi span{font-size:11.5px;color:var(--muted)}
.badge{display:inline-block;font:500 11.5px var(--sans);padding:2px 9px;background:#E7EEF8;color:var(--internal);margin:0 6px 0 0}
.badge.d{background:#F0E8F5;color:var(--data)}.badge.ok{background:#E4F2EC;color:var(--ok)}.badge.bad{background:#FDECEA;color:var(--bad)}.badge.g{background:#EEEAE2;color:#5C6B80}
.sec{display:flex;align-items:center;gap:14px;margin:0 0 12px}.sec h3{font-size:18px;white-space:nowrap}
.sec:after{content:"";height:1px;background:var(--rule);flex:1}
table{border-collapse:collapse;width:100%;background:var(--surface);border:1px solid var(--rule);font-size:13px}
th{background:var(--sunken);text-align:left;font:600 12px var(--sans);padding:8px 12px;color:var(--ink);white-space:nowrap}
td{padding:6px 12px;border-top:1px solid var(--rule);vertical-align:middle}td.n{text-align:right;font-family:var(--mono)}
td.m{font-family:var(--mono);font-size:11.5px;color:var(--muted)}
.two{display:grid;grid-template-columns:1fr 1fr;gap:24px;align-items:start}
.ctrl{display:flex;align-items:flex-end;gap:22px;background:var(--surface);border:1px solid var(--rule);padding:8px 14px;margin-bottom:10px}
.ctrl label{display:block;font:500 10px var(--sans);letter-spacing:.13em;text-transform:uppercase;color:var(--muted);margin-bottom:5px}
.seg{display:inline-flex;border:1px solid #C9C2B5}.seg b{padding:5px 14px;font:500 12.5px var(--sans);color:var(--ink);border-right:1px solid #C9C2B5}
.seg b:last-child{border-right:0}.seg b.on{background:var(--navy);color:#fff}
.sel{border:1px solid #C9C2B5;background:var(--surface);padding:5px 12px;font:400 12.5px var(--mono);min-width:170px;display:flex;justify-content:space-between;gap:10px}
.sel:after{content:"\\25BE";color:var(--muted)}
.pv{font:500 10px var(--sans);background:#E4F2EC;color:var(--ok);padding:1px 6px;letter-spacing:.06em;text-transform:uppercase}
.msg{margin-bottom:9px}
.msg.user{display:flex;align-items:center;gap:12px}.msg.user .mh{margin:0}
.mh{display:flex;align-items:center;gap:12px;margin-bottom:5px;font-size:12.5px}
.mh b{font:600 11px var(--sans);letter-spacing:.12em;text-transform:uppercase;color:var(--muted)}
.mh span{font:400 11.5px var(--mono);color:#8793A8}.mh span.route{font:500 11.5px var(--sans);color:#fff}
.msg.user .body{background:#EFE9DE;padding:9px 14px;display:inline-block;max-width:80%}
.msg.bot .body{background:var(--surface);border:1px solid var(--rule);border-left:4px solid var(--internal);padding:11px 18px;box-shadow:0 8px 24px rgba(20,33,61,.05)}
.ans{font-size:15px;margin:7px 0 8px}
.srcline{font-size:12.5px;color:var(--muted);display:flex;gap:10px;align-items:center;margin-top:6px}
.srcline b{font:500 11px var(--mono);color:var(--internal)}
.fb{display:flex;align-items:center;gap:8px;margin-top:9px;padding-top:8px;border-top:1px solid var(--rule)}
.tabs{display:inline-flex;border:1px solid #C9C2B5;background:var(--surface)}.tabs b{padding:6px 15px;font:500 12.5px var(--sans);color:var(--muted);cursor:pointer;border-right:1px solid #C9C2B5;transition:background .12s,color .12s}
.tabs b:last-child{border-right:0}.tabs b:hover{color:var(--ink);background:var(--paper)}.tabs b.on{background:var(--navy);color:#fff}
.th{width:32px;height:30px;border:1px solid #C9C2B5;background:var(--surface);display:grid;place-items:center;color:#7C8799}
.th svg{width:16px;height:16px;fill:currentColor}
.th.up{background:#E4F2EC;border-color:#9BCBB0;color:var(--ok)}.th.down{background:#FDECEA;border-color:#E3A9A3;color:var(--bad)}
.saved{font:500 12px var(--sans);color:var(--ok)}
.fstep{margin-top:10px;background:var(--paper);border:1px solid var(--rule);padding:11px 14px}
.fstep .lab{font:600 12.5px var(--sans);margin-bottom:8px}
.cats{display:flex;flex-wrap:wrap;gap:8px}
.cat{border:1px solid #C9C2B5;background:var(--surface);padding:4px 12px;font:500 12.5px var(--sans)}
.cat.on{background:#FDECEA;border-color:var(--bad);color:var(--bad)}
.ta{border:1px solid #C9C2B5;background:var(--surface);padding:6px 11px;font-size:13px;color:var(--ink);margin:8px 0 8px}
.wt{display:flex;align-items:center;gap:12px;font-size:12.5px;color:var(--muted)}
.wt b{font:500 14px var(--mono);color:var(--ink)}
.track{position:relative;height:6px;background:#E3DDD2;width:170px}.track i{position:absolute;left:0;top:0;height:100%;background:var(--accent)}
.track u{position:absolute;top:-4px;width:14px;height:14px;background:var(--accent);border:2px solid #fff;border-radius:50%;box-shadow:0 0 0 1px var(--accent)}
.code{background:#14213D;color:#E8ECF4;font:400 12.5px/1.6 var(--mono);padding:13px 18px;margin:10px 0 12px}
.code .k{color:#FFB77A}.code .s{color:#9FE0C9}.code .f{color:#9CC1FF}
.bar{display:grid;grid-template-columns:190px 1fr 78px;align-items:center;gap:12px;margin:4px 0;font-size:12.5px}
.bar .t{height:14px;background:var(--sunken)}.bar .t i{display:block;height:100%}
.bar span.val{font:500 12px var(--mono);text-align:right}
.warn{background:#FFF7E1;border-left:4px solid #E0A800;padding:8px 14px;font-size:13px;margin:8px 0 10px}
.run{display:grid;grid-template-columns:104px 1fr;gap:16px;padding:7px 0;border-top:1px solid var(--rule)}
.run h4{margin:0;font:600 13px var(--sans)}.run small{color:var(--muted);font-size:11.5px}
.verd{display:flex;gap:7px;flex-wrap:wrap;margin:5px 0}
.v{font:500 11.5px var(--sans);padding:2px 9px;border:1px solid var(--rule);background:var(--surface)}
.v.ok{color:var(--ok);border-color:#BFDDC9;background:#EEF7F1}.v.no{color:var(--bad);border-color:#F0C6C1;background:#FDF1EF}
.rewrite{font:400 12px var(--mono);color:var(--muted)}
.facts{display:grid;grid-template-columns:repeat(3,1fr);gap:8px 22px;margin-top:10px}
.fact{border-top:1px solid var(--rule);padding-top:6px}
.fact small{display:block;font:500 10px var(--sans);letter-spacing:.12em;text-transform:uppercase;color:var(--muted)}
.fact span{font:400 12px var(--mono);white-space:nowrap}
.pcols{display:grid;grid-template-columns:repeat(3,1fr);gap:16px}
.pcard{background:var(--surface);border:1px solid var(--rule);border-top:4px solid var(--c);box-shadow:0 8px 24px rgba(20,33,61,.05);padding:14px 18px}
.pcard h3{font-size:20px;display:flex;align-items:baseline;gap:10px}.pcard h3 small{font:400 11.5px var(--mono);color:var(--muted)}
.pcard .idx{font:500 22px var(--mono);margin:4px 0 0;display:inline}.pcard .idxl{font-size:12px;color:var(--muted);margin:0 0 6px;display:inline;margin-left:8px}
.mrow{display:grid;grid-template-columns:78px 1fr 62px;gap:10px;align-items:center;padding:2px 0;font-size:12.5px}
.mrow .t{height:10px;background:var(--sunken)}.mrow .t i{display:block;height:100%;background:var(--c);opacity:.55}
.mrow.best .t i{opacity:1}.mrow span.val{font:400 12px var(--mono);text-align:right}.mrow.best span.val{font-weight:500;color:var(--ink)}
.mrow.star span.val:after{content:" \\2605";color:var(--accent);font-size:10px}
.pdesc{font-size:11.5px;color:var(--muted);margin-top:6px;padding-top:6px;border-top:1px solid var(--rule);line-height:1.4}
.matrix td.c{text-align:center;font-size:15px}.ok-c{color:var(--ok)}.no-c{color:var(--bad)}
.log td{font-size:12.5px}
.pal{position:fixed;inset:0;background:rgba(16,27,51,.42);display:flex;justify-content:center;align-items:flex-start;padding-top:14vh;z-index:10}
.pal[hidden]{display:none}
.pal .box{width:min(560px,92vw);background:var(--surface);border:1px solid var(--rule);box-shadow:0 24px 70px rgba(16,27,51,.35)}
.pal input{width:100%;border:0;border-bottom:1px solid var(--rule);padding:15px 18px;font:400 15px var(--sans);outline:0;color:var(--ink);background:var(--surface)}
.pal ul{list-style:none;margin:0;padding:6px;max-height:64vh;overflow:auto}
.pal li{display:flex;align-items:center;gap:12px;padding:9px 12px;font-size:14px;cursor:pointer;color:var(--ink)}
.pal li small{margin-left:auto;font:400 11px var(--mono);color:var(--muted)}.pal li.cur,.pal li:hover{background:var(--sunken)}
.pal li em{font:500 11px var(--mono);font-style:normal;color:var(--muted);width:18px}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.compact td{padding:4px 12px}
.oneline{table-layout:fixed}.oneline td{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.compact th{padding:5px 12px}
"""

ICON = {
    "chat": '<path d="M4 5.5h16v10.5H10l-4.5 4v-4H4z"/>',
    "book": '<path d="M5 4.5h9.5A3.5 3.5 0 0 1 18 8v11.5H8.5A3.5 3.5 0 0 1 5 16z"/><path d="M8.5 4.5V16"/>',
    "cols": '<rect x="4" y="5" width="6.5" height="14"/><rect x="13.5" y="5" width="6.5" height="14"/>',
    "chart": '<path d="M5 19V10M12 19V5M19 19v-6"/>',
    "target": '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3.5"/>',
    "list": '<path d="M5 7h14M5 12h14M5 17h9"/>',
    "shield": '<path d="M12 3.5l7 3v5c0 4.6-3 7.6-7 9-4-1.4-7-4.4-7-9v-5z"/>',
    "layers": '<path d="M12 4l8 4-8 4-8-4zM4 12l8 4 8-4M4 16l8 4 8-4"/>',
    "search": '<circle cx="11" cy="11" r="6"/><path d="M16 16l4 4"/>',
}


def icon(name: str) -> str:
    return f'<svg viewBox="0 0 24 24" aria-hidden="true">{ICON[name]}</svg>'


NAV = [
    ("Arbeiten", [("chat", "chat", "Chat", ""), ("book", "knowledge", "Wissensbasis", "49")]),
    ("Analyse", [("cols", "pipelines", "Pipeline-Vergleich", ""), ("chart", "eval", "Evaluation", ""),
                 ("target", "quality", "Antwortqualität", "")]),
    ("Training", [("list", "convs", "Konversationen", "15")]),
    ("System", [("shield", "access", "Zugriff & Rollen", ""), ("layers", "arch", "Architektur", "")]),
]
# recent conversations listed under "Chat": (label, view id, view ids that count as this conversation)
CONVERSATIONS = [("Krankenstandstage", "chat", "chat trace"), ("Umsatz je Kategorie", "data", "data"),
                 ("Firmenwagen-Regelung", "reflector", "reflector")]
# every view: id, label shown in the quick switcher
VIEWS = [("chat", "Chat · Krankenstandstage"), ("trace", "Chat · Entscheidungsweg"), ("data", "Chat · Umsatz je Kategorie"),
         ("reflector", "Chat · Firmenwagen-Regelung"), ("knowledge", "Wissensbasis"), ("pipelines", "Pipeline-Vergleich"),
         ("eval", "Evaluation"), ("quality", "Antwortqualität"), ("convs", "Konversationen"),
         ("access", "Zugriff & Rollen"), ("arch", "Architektur")]
LOGO = ('<svg class="mk" viewBox="0 0 34 34" aria-hidden="true"><rect width="34" height="34" rx="8" fill="#0B1probe"/>'
        '<circle cx="17" cy="17" r="8.5" fill="none" stroke="#E85D04" stroke-width="2.6"/><circle cx="17" cy="17" r="3" fill="#FFB77A"/></svg>'
        ).replace("#0B1probe", "#0D1730")


def sidebar(role_name: str) -> str:
    groups = ""
    for title, items in NAV:
        links = ""
        for ic, key, label, n in items:
            links += (f'<div class="nav" data-go="{key}" data-nav="{key}" role="button" tabindex="0">{icon(ic)}<span>{esc(label)}</span>'
                      f'{f"<em>{esc(n)}</em>" if n else ""}</div>')
            if key == "chat":
                links += '<div class="convs-t">Zuletzt</div>' + "".join(
                    f'<div class="conv" data-go="{vid}" data-views="{views}" role="button" tabindex="0"><i></i>{esc(lab)}</div>'
                    for lab, vid, views in CONVERSATIONS)
        groups += f'<div class="navgrp"><small>{esc(title)}</small>{links}</div>'
    return (f'<aside class="side"><div class="brand">{LOGO}<div><b>KMU-Wissensassistent</b><span>Research Prototype</span></div></div>'
            f'{groups}<div class="sidefoot"><div class="u"><div class="av2">MK</div><div>Dr. M. Keller'
            f'<small>{esc(role_name)} · Electric Inc</small></div></div>'
            f'<div class="st"><i></i>Ollama · llama3.2:3b</div></div></aside>')


def topbar(role_name: str) -> str:
    bell = '<svg viewBox="0 0 24 24"><path d="M6 16.5V11a6 6 0 0 1 12 0v5.5l1.5 2h-15zM10 20.5a2 2 0 0 0 4 0"/></svg>'
    help_ = '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8.5"/><path d="M9.7 9.6a2.4 2.4 0 1 1 3.4 2.2c-.7.4-1.1.9-1.1 1.7M12 16.6v.1"/></svg>'
    return (f'<div class="top"><div class="crumb"><span id="crA">Chat</span><i>›</i><b id="crB">Konversation 24</b></div>'
            f'<div class="search" id="open-pal" role="button" tabindex="0">{icon("search")}Fragen, Quellen, Konversationen …<kbd>⌘K</kbd></div>'
            f'<div class="ib" title="Benachrichtigungen">{bell}<u></u></div><div class="ib" title="Hilfe">{help_}</div>'
            f'<div class="tpill"><i></i>Index synchronisiert</div>'
            f'<div class="role"><b>MK</b>{esc(role_name)}</div></div>')


def screen(vid: str, nav: str, crumb: tuple[str, str], body: str) -> str:
    return (f'<section class="view" data-view="{vid}" data-nav="{nav}" data-crumb="{esc(crumb[0])}|{esc(crumb[1])}">{body}</section>')


def chat_tabs(active: str) -> str:
    return ('<span class="tabs"><b data-go="chat" class="tab{a}" role="button" tabindex="0">Konversation</b>'
            '<b data-go="trace" class="tab{b}" role="button" tabindex="0">Entscheidungsweg</b></span>'
            ).format(a=" on" if active == "chat" else "", b=" on" if active == "trace" else "")


def page_head(title: str, sub: str, actions: str = "") -> str:
    return f'<div class="ph"><div><h1>{esc(title)}</h1><p>{esc(sub)}</p></div><div class="acts">{actions}</div></div>'


def kpis(items: list[tuple[str, str, str]]) -> str:
    cells = "".join(f'<div class="kpi"><small>{esc(a)}</small><strong>{esc(b)}</strong><span>{esc(c)}</span></div>'
                    for a, b, c in items)
    return f'<div class="kpis">{cells}</div>'


THUMB = ('<svg viewBox="0 0 20 20"{style}><path d="M2 10.5a1.5 1.5 0 113 0v6a1.5 1.5 0 01-3 0v-6zM6 10.3v5.4a2 2 0 001.1 1.8l.1.1a2 2 0 00.9.2h5.2'
         'a2 2 0 002-1.6l1-5a2 2 0 00-2-2.4H11l.7-3.3a1.5 1.5 0 00-.4-1.4L10.6 3 6.7 7.4a2 2 0 00-.7 1.5z"/></svg>')
THUMB_UP = THUMB.format(style="")
THUMB_DOWN = THUMB.format(style=' style="transform:rotate(180deg)"')


def controls(pipeline: str = "Chunk", preset: str = "S1 · Agenten ohne Reflektor") -> str:
    seg = "".join(f'<b class="{"on" if p == pipeline else ""}">{p}</b>' for p in ("Chunk", "Fact", "LLM"))
    return (f'<div class="ctrl"><div><label>Pipeline</label><div class="seg">{seg}</div></div>'
            f'<div><label>Preset</label><div class="sel">{esc(preset)}</div></div>'
            f'<div><label>Modell <span class="pv" style="margin-left:6px">ollama</span></label>'
            f'<div class="sel">llama3.2:3b</div></div>'
            f'<div style="margin-left:auto"><span class="btn sm">Verlauf leeren</span></div></div>')


def user_msg(text: str) -> str:
    return f'<div class="msg user"><div class="mh"><b>Sie</b></div><div class="body">{esc(text)}</div></div>'


def bot_head(meta: str, route: str, cls: str) -> str:
    return (f'<div class="mh"><b>Assistent</b><span>{esc(meta)}</span><span class="route {cls}">{esc(route)}</span></div>')


def fb_row(up: bool = False, down: bool = False, saved: bool = False) -> str:
    return (f'<div class="fb"><span class="th{" up" if up else ""}" title="Gute Antwort">{THUMB_UP}</span>'
            f'<span class="th{" down" if down else ""}" title="Schlechte Antwort">{THUMB_DOWN}</span>'
            f'{"<span class=saved>Gespeichert</span>" if saved else ""}</div>')


def weight_widget(value: float, label: str = "Trainingsgewicht") -> str:
    pos = (value - 0.3) / (2.0 - 0.3) * 100
    return (f'<div class="wt">{esc(label)} <b>{de_num(value)}</b><div class="track"><i style="width:{pos:.0f}%"></i>'
            f'<u style="left:calc({pos:.0f}% - 7px)"></u></div><span>Bereich 0,3 – 2,0</span></div>')


CATEGORIES = [("hallucination", "Halluzination"), ("incomplete", "Unvollständige Antwort"),
              ("irrelevant", "Irrelevanter Kontext"), ("misleading", "Irreführend"), ("other", "Sonstiges")]


# --------------------------------------------------------------------------------------------- screens
def s_chat() -> str:
    wr = load_webrag()["feedback_weights"]
    cats = "".join(f'<span class="cat{" on" if k == "incomplete" else ""}">{esc(lab)}</span>' for k, lab in CATEGORIES)
    body = (page_head("Chat", "Fragen an die Wissensbasis: Agenten wählen Quelle, prüfen Belege und begründen jede Antwort.",
                      chat_tabs("chat") + '<span class="btn">Neue Konversation</span>')
            + controls("Chunk")
            + user_msg("How many sick days do employees get per year?")
            + f'''<div class="msg bot">{bot_head("chunk · llama3.2:3b · 6.481 ms", "Interne Wissensbasis", "r-internal")}
<div class="body"><div class="ans" style="margin-top:0">Mitarbeitende erhalten 10 bezahlte Krankenstandstage pro Jahr; ab dem vierten
aufeinanderfolgenden Fehltag ist ein ärztliches Attest nötig. [1]</div>
<span class="badge">Dokumente · 1</span><span class="srcline" style="display:inline-flex;margin:0"><b>[1]</b>HRPolicies_ElectricInc · Score 0,961</span>
{fb_row(up=True, saved=True)}</div></div>'''
            + user_msg("Wie viele Urlaubstage gibt es und kann ich Urlaub übertragen?")
            + f'''<div class="msg bot">{bot_head("chunk · llama3.2:3b · 7.214 ms", "Interne Wissensbasis", "r-internal")}
<div class="body"><div class="ans" style="margin-top:0">Vollzeitbeschäftigte erhalten 20 bezahlte Urlaubstage pro Kalenderjahr. [1]</div>
{fb_row(down=True)}
<div class="fstep"><div class="lab">Was war falsch?</div><div class="cats">{cats}</div>
<div class="ta">Übertrag von bis zu 5 Tagen und die Antragsfrist von vier Wochen fehlen in der Antwort.</div>
<div style="display:flex;align-items:center;gap:14px">{weight_widget(wr["incomplete"])}<span style="margin-left:auto" class="btn pri sm">Absenden</span><span class="btn sm">Verwerfen</span></div></div>
</div></div>''')
    return screen("chat", "chat", ("Chat", "Krankenstandstage"), body)


def flow_svg() -> str:
    def node(x, y, w, h, lines, fill, stroke, w_stroke=2.4, dim=False, ms=None):
        op = ' opacity=".5"' if dim else ""
        dash = ' stroke-dasharray="5 4"' if dim else ""
        t = "".join(f'<text x="{x + w / 2}" y="{y + 22 + i * 17}" text-anchor="middle" font-size="13.5" fill="#14213D"'
                    f' font-weight="{600 if i == 0 else 400}">{esc(s)}</text>' for i, s in enumerate(lines))
        m = (f'<text x="{x + w / 2}" y="{y + h - 9}" text-anchor="middle" font-size="11.5" fill="#5C6B80"'
             f' font-family="IBM Plex Mono,monospace">{ms}</text>') if ms else ""
        return (f'<g{op}><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{fill}" stroke="{stroke}"'
                f' stroke-width="{w_stroke}"{dash}/>{t}{m}</g>')

    def edge(d, taken=True):
        col, wd, dash = ("#E85D04", 3, "") if taken else ("#CBC4B8", 1.5, ' stroke-dasharray="5 4"')
        return f'<path d="{d}" fill="none" stroke="{col}" stroke-width="{wd}"{dash} marker-end="url(#a{int(taken)})"/>'

    return f"""
<svg viewBox="0 0 1000 250" width="100%" height="178" preserveAspectRatio="xMidYMid meet" role="img" aria-label="Agenten-Ablauf">
<defs><marker id="a1" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="11" markerHeight="11" markerUnits="userSpaceOnUse" orient="auto">
<path d="M0 0L10 5L0 10z" fill="#E85D04"/></marker>
<marker id="a0" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="11" markerHeight="11" markerUnits="userSpaceOnUse" orient="auto">
<path d="M0 0L10 5L0 10z" fill="#CBC4B8"/></marker></defs>
{edge("M150 125 L205 125")}{edge("M355 125 L420 125")}{edge("M590 125 L650 125")}{edge("M800 125 L860 125")}
{edge("M150 135 C185 190 230 205 300 205", False)}{edge("M150 115 C190 55 320 40 420 46", False)}
{edge("M735 93 L760 62", False)}{edge("M840 34 L863 38", False)}
{node(20, 93, 130, 64, ["Manager-Agent", "(Router)"], "#E7EEF8", "#1D4E89", ms="0 ms")}
{node(205, 93, 150, 64, ["Internal-Retrieval", "Hybrid + Rerank"], "#E7EEF8", "#1D4E89", ms="3.632 ms")}
{node(420, 93, 170, 64, ["Relevanzprüfung", "Grader"], "#E4F2EC", "#2F7D4F", ms="2.151 ms")}
{node(650, 93, 150, 64, ["Generator", "(LLM)"], "#E7EEF8", "#14213D", ms="689 ms")}
{node(860, 93, 120, 64, ["Antwort"], "#E4F2EC", "#2F7D4F")}
{node(300, 180, 150, 56, ["Data-Analysis", "pandas · Sandbox"], "#F4EAF8", "#7A3E9D", dim=True)}
{node(420, 16, 150, 56, ["Web-Search", "SearXNG"], "#FDEBDD", "#C2410C", dim=True)}
{node(690, 6, 150, 56, ["Reflektor", "max. 3 Läufe"], "#FFF3CD", "#E0A800", dim=True)}
{node(865, 16, 115, 56, ["Abbruch", "Refusal"], "#FBE3E0", "#B42318", dim=True)}
</svg>"""


def s_trace() -> str:
    rows = [("1. Manager-Agent", 0), ("2. Internal-Retrieval-Agent", 3632), ("3. Relevanzprüfung", 2151),
            ("4. Antwortgenerierung", 689)]
    colors = ["#1D4E89", "#1D4E89", "#2F7D4F", "#14213D"]
    top = max(ms for _, ms in rows)
    bars = "".join(f'<div class="bar"><span>{esc(n)}</span><div class="t"><i style="width:{max(ms / top * 100, .6):.1f}%;'
                   f'background:{c}"></i></div><span class="val">{de_int(ms)} ms</span></div>' for (n, ms), c in zip(rows, colors))
    facts = [("Modell", "llama3.2:3b"), ("Preset", "S1"), ("Embedding", "multilingual-e5-base"),
             ("Routing", "Regeln"), ("Zugriff (RBAC)", "User · 1 Quelle"), ("Retrieval-Score", "0,961 / 0,961")]
    fgrid = "".join(f'<div class="fact"><small>{esc(a)}</small><span>{esc(b)}</span></div>' for a, b in facts)
    body = (page_head("Chat", "Krankenstandstage · Entscheidungsweg der letzten Antwort", chat_tabs("trace") + '<span class="btn">Als JSON exportieren</span>')
            + user_msg("How many sick days do employees get per year?")
            + f'''<div class="msg bot">{bot_head("chunk · llama3.2:3b · 6.481 ms", "Interne Wissensbasis", "r-internal")}
<div class="body" style="padding-bottom:12px"><div class="ans" style="margin:0 0 8px">Mitarbeitende erhalten 10 bezahlte Krankenstandstage pro Jahr. [1]</div>
<span class="badge">Dokumente · 1</span>{fb_row(up=True, saved=True)}</div></div>
<div class="card l" style="border-left-color:var(--internal)"><div class="sec" style="margin-bottom:4px"><h3>Agenten-Ablauf</h3></div>{flow_svg()}
<div style="font-size:12px;color:var(--muted);margin:4px 0 4px">Dauer je Schritt</div>{bars}
<div class="facts" style="grid-template-columns:repeat(6,1fr);gap:6px 14px;margin-top:6px">{fgrid}</div></div>''')
    return screen("trace", "chat", ("Chat", "Krankenstandstage · Entscheidungsweg"), body)


def s_data() -> str:
    totals = retail_totals()
    (top_name, top_val), second, third = totals[0], totals[1], totals[2]
    answer = (f"{top_name} hat mit {de_int(top_val)} den höchsten Gesamtumsatz ({second[0]} {de_int(second[1])}, "
              f"{third[0]} {de_int(third[1])}).")
    trs = "".join(f'<tr><td>{esc(n)}</td><td class="n">{de_int(v)}</td></tr>' for n, v in totals)
    body = (page_head("Chat", "Fragen an Tabellen werden per generiertem Analysecode beantwortet statt geraten.")
            + controls("Chunk")
            + user_msg("Which product category has the highest total revenue in the retail sales data?")
            + f'''<div class="msg bot">{bot_head("chunk · llama3.2:3b · 2.640 ms", "Datenanalyse", "r-data")}
<div class="body" style="border-left-color:var(--data)"><div class="ans" style="margin-top:0">{esc(answer)}</div>
<span class="badge d">Daten · 1</span><div class="srcline"><b>[1]</b>retail_sales_dataset.csv · 1.000 Zeilen · 👥 alle Rollen</div>
<div style="font:500 10.5px var(--sans);letter-spacing:.12em;text-transform:uppercase;color:var(--muted);margin:12px 0 0">Generierter Analysecode · Sandbox</div>
<div class="code"><span class="k">import</span> pandas <span class="k">as</span> pd<br>
df = pd.<span class="f">read_csv</span>(<span class="s">"retail_sales_dataset.csv"</span>)<br>
result = (df.<span class="f">groupby</span>(<span class="s">"Product Category"</span>)[<span class="s">"Total Amount"</span>]<br>
&nbsp;&nbsp;&nbsp;&nbsp;.<span class="f">sum</span>().<span class="f">sort_values</span>(ascending=<span class="k">False</span>))</div>
<table style="max-width:400px"><thead><tr><th>Product Category</th><th style="text-align:right">Total Amount</th></tr></thead><tbody>{trs}</tbody></table>
{fb_row(up=True, saved=True)}</div></div>''')
    return screen("data", "chat", ("Chat", "Umsatz je Kategorie"), body)


def s_reflector() -> str:
    runs = [
        ("Durchlauf 1", [("belegt", 1), ("relevant", 1), ("vollständig", 0)],
         "Neue Suchanfrage: „Electric Inc Firmenwagen Richtlinien Regeln“"),
        ("Durchlauf 2", [("belegt", 0), ("relevant", 1), ("vollständig", 0)],
         "Neue Suchanfrage: „Electric Inc Firmenwagen Richtlinien Regeln Belegschaftsverkehr“"),
        ("Durchlauf 3", [("belegt", 0), ("relevant", 1), ("vollständig", 0)],
         "Abbruch: nach 3 Durchläufen keine ausreichend belegte Antwort"),
    ]
    runs_html = ""
    for name, verdicts, last in runs:
        chips = "".join(f'<span class="v {"ok" if v else "no"}">{esc(k)} {"✓" if v else "✗"}</span>' for k, v in verdicts)
        runs_html += (f'<div class="run"><div><h4>{name}</h4><small>Reflektor-Agent</small></div><div>'
                      f'<div style="font-size:12.5px">5 Abschnitte abgerufen, 0 relevant · Fallback Websuche</div>'
                      f'<div class="verd">{chips}</div><div class="rewrite">{esc(last)}</div></div></div>')
    page = (page_head("Chat", "Vollständiges System (S2): Der Reflektor prüft jede Antwort auf Belegtheit, Relevanz und Vollständigkeit.")
            + controls("Chunk", "S2 · Vollständiges System")
            + user_msg("Gibt es bei Electric Inc eine Firmenwagen-Regelung?")
            + f'''<div class="msg bot">{bot_head("chunk · llama3.2:3b · 48.893 ms", "Interne Wissensbasis", "r-none")}
<div class="body" style="border-left-color:var(--bad)">
<div class="ans" style="margin-top:0">Es liegen keine ausreichenden oder widersprüchlichen Daten vor, um diese Frage zuverlässig zu beantworten.</div>
<div class="warn">Der Reflektor-Agent konnte nach drei Durchläufen keine ausreichend belegte Antwort finden.</div>
<span class="badge g">Quellen · 0</span><span class="badge g">Läufe · 3</span><span class="badge g">Schritte · 21</span>
<div style="margin-top:8px">{runs_html}</div>{fb_row(up=True, saved=True)}</div></div>''')
    return screen("reflector", "chat", ("Chat", "Firmenwagen-Regelung"), page)


def s_knowledge() -> str:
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

    def acc(a: str) -> str:
        return "👥 alle Rollen" if a == "alle" else "🔒 nur Manager"

    body_rows = "".join(f'<tr><td>{i} {esc(t)}</td><td>{esc(n)}</td><td>{acc(a)}</td><td class="n">{c}</td>'
                        f'<td class="m">{esc(src)}</td></tr>' for i, t, n, a, src, c in rows)
    body = (page_head("Wissensbasis", "Dokumente, Tabellen, E-Mails und Chats werden rollenbasiert indexiert und automatisch synchronisiert.",
                      '<span class="btn">Dokument hochladen</span><span class="btn pri">Jetzt synchronisieren</span>')
            + kpis([("Quellen", "49", "indexiert"), ("Abschnitte", "323", "im Index structure-base"),
                    ("Quelltypen", "5", "PDF · CSV · SQL · Mail · Chat"), ("Letzte Synchronisation", "22:08", "14.12.2026 · alle 5 Min.")])
            + '<div class="sec"><h3>Indexierte Quellen</h3></div>'
            + f'<table><thead><tr><th>Typ</th><th>Titel</th><th>Zugriff</th><th style="text-align:right">Abschnitte</th><th>Quelle</th></tr></thead><tbody>{body_rows}</tbody></table>')
    return screen("knowledge", "knowledge", ("Wissensbasis", "Quellen"), body)


def s_access() -> str:
    rules = [("file:Report_25.pdf", "PDF", True, False, "Geschäftsbericht FY2025"),
             ("sql:staff", "SQL", True, False, "Personaldaten"),
             ("csv:spend_analysis_dataset.csv", "CSV", True, False, "Einkaufsanalyse"),
             ("mail:Management/*", "E-Mail", True, False, "Postfach Management"),
             ("chat:management/*", "Chat", True, False, "Kanal #management"),
             ("Standard (alle übrigen Quellen)", "–", True, True, "default: [manager, user]")]

    def chk(ok: bool) -> str:
        return f'<span class="{"ok-c" if ok else "no-c"}">{"✓" if ok else "✗"}</span>'

    rtr = "".join(f'<tr><td class="m" style="color:var(--ink)">{esc(p)}</td><td>{esc(t)}</td><td class="c">{chk(m)}</td>'
                  f'<td class="c">{chk(u)}</td><td style="color:var(--muted)">{esc(n)}</td></tr>' for p, t, m, u, n in rules)
    log = [("22:41", "User", "Wie hoch war der Umsatz 2025?", ("bad", "1 Quelle gefiltert · abgelehnt")),
           ("22:38", "Manager", "Wie hoch war der Umsatz 2025?", ("ok", "3 Quellen freigegeben")),
           ("22:31", "User", "Wer arbeitet in der Finanzabteilung?", ("bad", "1 Quelle gefiltert · abgelehnt")),
           ("22:24", "User", "How many sick days do employees get?", ("ok", "1 Quelle freigegeben")),
           ("22:09", "User", "Bonuspool 2026 laut Management-Chat?", ("bad", "2 Quellen gefiltert · abgelehnt"))]
    ltr = "".join(f'<tr><td class="m">{t}</td><td>{esc(r)}</td><td>{esc(q)}</td><td><span class="badge {k}">{esc(v)}</span></td></tr>'
                  for t, r, q, (k, v) in log)
    body = (page_head("Zugriff & Rollen", "Rollenbasierte Zugriffskontrolle: Die Regeln greifen vor dem Retrieval, nicht erst bei der Antwort.",
                      '<span class="btn">sources.yaml ansehen</span>')
            + kpis([("Regeln", "5", "plus Standardregel"), ("Rollen", "2", "Manager · User"),
                    ("Geprüfte Anfragen", "65", "Testsatz, 8 Konfigurationen"), ("RBAC-Leak-Rate", "0,0 %", "Maximum über alle Presets")])
            + '<div class="sec"><h3>Richtlinien</h3></div>'
            + f'<table class="matrix"><thead><tr><th>Quelle / Muster</th><th>Typ</th><th style="text-align:center">Manager</th><th style="text-align:center">User</th><th>Beschreibung</th></tr></thead><tbody>{rtr}</tbody></table>'
            + '<div class="sec" style="margin-top:18px"><h3>Letzte Zugriffsentscheidungen</h3></div>'
            + f'<table class="log"><thead><tr><th>Zeit</th><th>Rolle</th><th>Frage</th><th>Entscheidung</th></tr></thead><tbody>{ltr}</tbody></table>')
    return screen("access", "access", ("System", "Zugriff & Rollen"), body)


def qtable(w: dict) -> str:
    def cells(vals: list[float], bold_best: bool) -> str:
        best = max(vals)
        out = ""
        for v in vals:
            on = bold_best and v == best and vals.count(best) < len(vals)
            out += f'<td class="n" style="{"font-weight:500;color:var(--ink)" if on else "color:var(--muted)"}">{de_num(v)}{" ★" if on else ""}</td>'
        return out

    rows = ""
    for q in w["queries"]:
        r10 = [q[k][0] for k in ("chunk", "fact", "llm")]
        mrr = [q[k][1] for k in ("chunk", "fact", "llm")]
        diff = {"easy": "leicht", "medium": "mittel", "hard": "schwer"}[q["difficulty"]]
        rows += f'<tr><td>{esc(q["q"])}</td><td class="m">{diff}</td>{cells(r10, True)}{cells(mrr, True)}</tr>'
    head = ('<tr><th rowspan="2">Testfrage</th><th rowspan="2">Stufe</th><th colspan="3" style="text-align:center">Recall@10</th>'
            '<th colspan="3" style="text-align:center">MRR</th></tr><tr>' + "".join(f'<th style="text-align:right">{n}</th>' for n in ("Chunk", "Fact", "LLM") * 2) + '</tr>')
    return f'<table class="compact"><thead>{head}</thead><tbody>{rows}</tbody></table>'


def s_pipelines() -> str:
    w = load_webrag()
    keys = ["chunk", "fact", "llm"]
    colors = {"chunk": "#1D4E89", "fact": "#0F766E", "llm": "#7A3E9D"}
    desc = {"chunk": "Hybride Suche (BM25 + dicht) über Rohtext-Chunks, 512 Token mit 128 Überlapp.",
            "fact": "Atomare Sätze: dichtes Embedding auf dem Satz, Sparse-Index auf ±1 Satz Kontext.",
            "llm": "Chunks werden vom LLM zusammengefasst; dichte Suche über die Zusammenfassung."}
    metrics = [("recall5", "Recall@5", False), ("recall10", "Recall@10", False), ("mrr", "MRR", False),
               ("ndcg", "nDCG", False), ("hit1", "Hit@1", False), ("latency_ms", "Ø Latenz", True)]
    cards = ""
    for k in keys:
        p = w["pipelines"][k]
        rows = ""
        for mk, label, lower in metrics:
            vals = [w["pipelines"][x][mk] for x in keys]
            best = min(vals) if lower else max(vals)
            is_best = p[mk] == best and vals.count(best) < len(vals)
            if lower:
                width = best / p[mk] * 100
                txt = f'{p[mk] / 1000:.1f} s'.replace(".", ",")
            else:
                width = p[mk] * 100
                txt = de_num(p[mk], 3)
            rows += (f'<div class="mrow{" best star" if is_best else ""}"><span>{label}</span><div class="t"><i style="width:{width:.0f}%"></i></div>'
                     f'<span class="val">{txt}</span></div>')
        cards += (f'<div class="pcard" style="--c:{colors[k]}"><h3>{esc(p["label"])}-Pipeline<small>{esc(k)}</small></h3>'
                  f'<div style="margin:2px 0 6px"><span class="idx">{de_int(p["index"])}</span><span class="idxl">{esc(p["index_label"])} im Index</span></div>'
                  f'{rows}<div class="pdesc">{esc(desc[k])}</div></div>')
    body = (page_head("Pipeline-Vergleich", "Drei Chunking-Strategien auf demselben Korpus: Retrieval-Qualität und Latenz im direkten Vergleich.",
                      '<span class="btn">Lauf wiederholen</span><span class="btn pri">Evaluation starten</span>')
            + '<div class="chips" style="margin-bottom:10px">'
            + f'<span class="chip"><b>Korpus</b>Web-Dokumente ({w["corpus"]["documents"]})</span>'
            + f'<span class="chip"><b>Lauf</b>{esc(w["corpus"]["run_date"])}</span>'
            + f'<span class="chip"><b>Testfragen</b>{w["corpus"]["queries_per_pipeline"]} je Pipeline</span>'
            + '<span class="chip"><b>Top-K</b>10</span><span class="chip"><b>Embedding</b>BGE-M3 (1024d)</span></div>'
            + f'<div class="pcols">{cards}</div>'
            + '<div class="sec" style="margin:10px 0 6px"><h3>Aufschlüsselung je Testfrage</h3></div>'
            + qtable(w)
            + '<p style="font-size:12px;color:var(--muted);margin:6px 0 0">★ = bester Wert. Sieben Testfragen je Pipeline: Unterschiede sind klein und nicht statistisch belastbar.</p>')
    return screen("pipelines", "pipelines", ("Analyse", "Pipeline-Vergleich"), body)


def s_eval() -> str:
    s = load_summary()
    presets = ["R0", "R1", "R2", "R3", "R4"]
    metrics = [("recall@5", "Recall@5", "#1D4E89"), ("mrr", "MRR", "#0F766E"), ("ndcg@5", "nDCG@5", "#E85D04"),
               ("correct_rate", "Korrektheit", "#7A3E9D")]
    w, h, left, bottom = 560, 190, 40, 28
    gw = (w - left) / len(presets)
    bw = gw * 0.19
    parts = []
    for gi, p in enumerate(presets):
        for mi, (key, _lab, col) in enumerate(metrics):
            v = s.get((p, key), 0.0)
            bh = v * (h - bottom - 8)
            x = left + gi * gw + gw * 0.08 + mi * (bw + 3)
            parts.append(f'<rect x="{x:.1f}" y="{h - bottom - bh:.1f}" width="{bw:.1f}" height="{bh:.1f}" fill="{col}"/>')
        parts.append(f'<text x="{left + gi * gw + gw / 2:.1f}" y="{h - 9}" text-anchor="middle" font-size="12.5" fill="#14213D">{p}</text>')
    for tick in (0, .5, 1):
        y = h - bottom - tick * (h - bottom - 8)
        parts.append(f'<line x1="{left}" x2="{w}" y1="{y:.1f}" y2="{y:.1f}" stroke="#E3DDD2"/>'
                     f'<text x="{left - 6}" y="{y + 4:.1f}" text-anchor="end" font-size="11" fill="#5C6B80">{int(tick * 100)} %</text>')
    chart = f'<svg viewBox="0 0 {w} {h}" width="100%" role="img">{"".join(parts)}</svg>'
    legend = "".join(f'<span style="margin-right:14px;font-size:12px"><i style="display:inline-block;width:10px;height:10px;'
                     f'background:{c};margin-right:6px"></i>{lab}</span>' for _k, lab, c in metrics)
    sysrows = "".join(
        f'<div class="bar" style="grid-template-columns:118px 1fr 60px"><span>{lab}</span><div class="t"><i style="width:'
        f'{s[(p, "correct_rate")] * 100:.1f}%;background:{col}"></i></div><span class="val">{pct(s[(p, "correct_rate")])}</span></div>'
        for p, lab, col in (("S0", "S0 Prototyp", "#1D4E89"), ("S1", "S1 ohne Reflektor", "#0F766E"), ("S2", "S2 vollständig", "#E85D04")))
    tech = {"R0": "Fixes Chunking · dicht", "R1": "Struktur-Chunking · dicht", "R2": "+ Hybrid (BM25)",
            "R3": "+ Reranker", "R4": "+ feinabgestimmtes Embedding"}
    trs = ""
    prev = None
    for p in presets:
        d = "–" if prev is None else f'{(s[(p, "correct_rate")] - s[(prev, "correct_rate")]) * 100:+.1f} PP'.replace(".", ",")
        cls = "" if prev is None else ("ok-c" if s[(p, "correct_rate")] >= s[(prev, "correct_rate")] else "no-c")
        trs += (f'<tr><td><b>{p}</b></td><td>{esc(tech[p])}</td><td class="n">{de_num(s[(p, "recall@5")], 3)}</td>'
                f'<td class="n">{de_num(s[(p, "mrr")], 3)}</td><td class="n">{de_num(s[(p, "ndcg@5")], 3)}</td>'
                f'<td class="n">{pct(s[(p, "correct_rate")])}</td><td class="n {cls}">{d}</td></tr>')
        prev = p
    best = max(presets, key=lambda p: (s[(p, "correct_rate")], s[(p, "mrr")]))
    n = int(s[("R0", "n")])
    body = (page_head("Evaluation", "Retrieval-Ablation und Agentensystem auf dem Electric-Inc-Testsatz (offline, LLM-Judge).",
                      '<span class="btn">Bericht exportieren</span>')
            + kpis([("Testfragen", str(n), "7 Kategorien"), ("Konfigurationen", "8", "R0–R4, S0–S2"),
                    ("Bestes Retrieval", best, f"Korrektheit {pct(s[(best, 'correct_rate')])}"),
                    ("RBAC-Leak-Rate", pct(max(s[(p, 'rbac_leak_rate')] for p in presets + ['S0', 'S1', 'S2'])), "Maximum über alle Presets")])
            + f'''<div class="two" style="grid-template-columns:1.3fr 1fr;gap:28px">
<div><div class="sec"><h3>Chunking und Retrieval schrittweise</h3></div>{chart}<div style="margin-top:2px">{legend}</div></div>
<div><div class="sec"><h3>Agentensystem</h3></div>{sysrows}
<p style="font-size:12px;color:var(--muted);margin:10px 0 0">Routing-Genauigkeit S1/S2: {pct(s[('S1', 'routing_accuracy')])}. Mit kleinen lokalen
Modellen erreicht S2 die Korrektheit des Prototyps S0 nicht.</p></div></div>'''
            + '<table style="margin-top:14px"><thead><tr><th>Preset</th><th>Technik</th><th style="text-align:right">Recall@5</th><th style="text-align:right">MRR</th><th style="text-align:right">nDCG@5</th><th style="text-align:right">Korrektheit</th><th style="text-align:right">Δ Korrektheit</th></tr></thead>'
            + f'<tbody>{trs}</tbody></table>')
    return screen("eval", "eval", ("Analyse", "Evaluation"), body)


def s_quality() -> str:
    w = load_webrag()
    keys = ["chunk", "fact", "llm"]
    colors = {"chunk": "#1D4E89", "fact": "#0F766E", "llm": "#7A3E9D"}
    cards = ""
    for k in keys:
        p = w["pipelines"][k]
        j = p["judge"]
        bars = "".join(
            f'<div class="mrow best" style="--c:{colors[k]}"><span>{lab}</span><div class="t"><i style="width:{val / 5 * 100:.0f}%"></i></div>'
            f'<span class="val" style="font-weight:400">{de_num(val)}</span></div>'
            for lab, val in (("Belegtheit", j["groundedness"]), ("Vollständig", j["completeness"]), ("Korrektheit", j["correctness"])))
        cards += (f'<div class="pcard" style="--c:{colors[k]}"><h3>{esc(p["label"])}-Pipeline<small>{j["n"]} Bewertungen</small></h3>'
                  f'<div style="margin-top:8px">{bars}</div>'
                  f'<div style="display:flex;gap:8px;margin-top:10px"><span class="badge ok">Normal · {j["normal"]}</span>'
                  f'<span class="badge">Robust · {j["robust"]}</span><span class="badge g">Halluzination · {int(j["hallucination"] * 100)} %</span></div></div>')
    pref = w["preferences"]
    steps = [("1", "Judge ausführen", "112 Bewertungen · gpt-4.1-mini, gpt-4o-mini", "ok"),
             ("2", "Präferenzen befüllen", f'{pref["llm_judge"]} Beispiele · Ø Qualität {de_num(pref["avg_quality"])}', "ok"),
             ("3", "Trainingsdaten exportieren", "JSONL · chosen / rejected mit Gewicht", "g"),
             ("4", "LoRA-Training vorbereiten", "Modell-Registry · Basismodell wählen", "g")]
    st = "".join(f'<div style="display:grid;grid-template-columns:26px 1fr auto;gap:12px;align-items:center;padding:8px 0;border-top:1px solid var(--rule)">'
                 f'<b style="font:600 12px var(--mono);width:24px;height:24px;border-radius:50%;background:{"var(--ok)" if k == "ok" else "#B9B2A5"};color:#fff;display:grid;place-items:center">{n}</b>'
                 f'<div><div style="font-weight:600;font-size:13.5px">{esc(t)}</div><div style="font-size:12px;color:var(--muted)">{esc(d)}</div></div>'
                 f'<span class="badge {"ok" if k == "ok" else "g"}">{"abgeschlossen" if k == "ok" else "bereit"}</span></div>'
                 for n, t, d, k in steps)
    samples = [("chunk", "Wie entsteht ein Rückwärtskraftwerk?", "4,95", "1,0", "Gut", "normal"),
               ("fact", "Was ist eine Blaupause?", "5,00", "1,0", "Gut", "normal"),
               ("llm", "Was ist Grüner Kohlenstoff?", "4,94", "1,0", "Gut", "robust_generation")]
    srows = "".join(f'<tr><td>{esc(a)}</td><td>{esc(q)}</td><td class="n">{c}</td><td class="n">{wgt}</td><td><span class="badge ok">{esc(lab)}</span></td>'
                    f'<td class="m">{esc(f)}</td></tr>' for a, q, c, wgt, lab, f in samples)
    body = (page_head("Antwortqualität", "LLM-as-Judge bewertet jede Antwort; die Ergebnisse speisen den Präferenz-Datensatz für das Feintuning.",
                      '<span class="btn">Judge neu ausführen</span>')
            + f'<div class="pcols">{cards}</div>'
            + '<div class="two" style="grid-template-columns:1fr 1.15fr;gap:24px;margin-top:16px">'
            + f'<div><div class="sec"><h3>Trainingsdaten (SFT)</h3></div><div class="card" style="padding:6px 18px 8px">{st}</div></div>'
            + '<div><div class="sec"><h3>Präferenz-Datensatz</h3></div>'
            + f'<div class="chips" style="margin-bottom:8px"><span class="chip"><b>LLM-Judge</b>{pref["llm_judge"]}</span><span class="chip"><b>Nutzerfeedback</b>{pref["user"]}</span><span class="chip"><b>Ø Qualität</b>{de_num(pref["avg_quality"])}</span></div>'
            + f'<table><thead><tr><th>Pipeline</th><th>Frage</th><th style="text-align:right">Qualität</th><th style="text-align:right">Gewicht</th><th>Label</th><th>Fehlerart</th></tr></thead><tbody>{srows}</tbody></table></div></div>')
    return screen("quality", "quality", ("Analyse", "Antwortqualität"), body)


def s_convs() -> str:
    wr = load_webrag()["feedback_weights"]
    rows = [
        ("offen", "Wie viele Urlaubstage gibt es und kann ich Urlaub übertragen?", "Vollzeitbeschäftigte erhalten 20 …", "chunk", "down", "Unvollständig", wr["incomplete"], "16.12."),
        ("geprüft", "How many sick days do employees get per year?", "Mitarbeitende erhalten 10 bezahlte Krankenstandstage …", "chunk", "up", "–", None, "16.12."),
        ("geprüft", "Welche Kategorie hat den höchsten Umsatz?", "Electronics hat mit 156.905 den höchsten …", "chunk", "up", "–", None, "15.12."),
        ("geprüft", "Wie hoch war der Umsatz 2025?", "Electric Inc erzielte 2025 einen Umsatz von 120 Mio. € …", "fact", "down", "Halluzination", wr["hallucination"], "15.12."),
        ("geprüft", "Was steht in der E-Mail zum Angebot Stadtwerke Innsbruck?", "Das Angebot umfasst 40 Ladepunkte vom Typ EcoCharge …", "llm", "up", "–", None, "15.12."),
        ("geprüft", "Wie hoch ist der Großglockner?", "Der Großglockner ist 3.798 m hoch (Websuche) …", "chunk", "up", "–", None, "15.12."),
        ("offen", "Was wurde im Chat zum Sommerfest geschrieben?", "Das Sommerfest findet am Freitag, 03.07.2026 …", "chunk", "up", "–", None, "14.12."),
        ("geprüft", "Gibt es eine Firmenwagen-Regelung?", "Es liegen keine ausreichenden Daten vor …", "chunk", "up", "–", None, "14.12."),
    ]
    trs = ""
    for st, q, a, pl, rt, cat, wgt, dt in rows:
        if rt == "up":
            rating = f'<span class="th up" style="display:inline-grid;width:26px;height:24px">{THUMB_UP}</span>'
        else:
            rating = f'<span class="th down" style="display:inline-grid;width:26px;height:24px">{THUMB_DOWN}</span>'
        cat_html = f'<span class="badge">{esc(cat)}</span>' if cat != "–" else "–"
        trs += (f'<tr><td><span class="badge {"ok" if st == "geprüft" else "g"}">{st}</span></td><td>{esc(q)}</td>'
                f'<td style="color:var(--muted)">{esc(a)}</td><td class="m">{pl}</td><td>{rating}</td><td>{cat_html}</td>'
                f'<td class="n">{de_num(wgt) if wgt else "–"}</td><td class="m">{dt}</td></tr>')
    label_css = "font:600 10.5px var(--sans);letter-spacing:.12em;text-transform:uppercase;color:var(--internal)"
    body = (page_head("Konversationen", "Bewertete Antworten prüfen, Trainingsgewichte anpassen und als Präferenzdaten exportieren.",
                      '<span class="btn">Auswahl löschen</span><span class="btn pri">Nach Präferenzdaten exportieren</span>')
            + '<div class="chips" style="margin-bottom:12px"><span class="chip"><b>Status</b>alle</span><span class="chip"><b>Pipeline</b>alle</span>'
              '<span class="chip"><b>Bewertung</b>👎 2 · 👍 6</span><span class="chip"><b>Gewicht</b>0,3 – 2,0</span></div>'
            + f'<table class="oneline"><colgroup><col style="width:8%"><col style="width:25%"><col style="width:25%"><col style="width:7%"><col style="width:9%"><col style="width:12%"><col style="width:6%"><col style="width:8%"></colgroup><thead><tr><th>Status</th><th>Frage</th><th>Antwort</th><th>Pipeline</th><th>Bewertung</th><th>Kategorie</th><th style="text-align:right">Gewicht</th><th>Datum</th></tr></thead><tbody>{trs}</tbody></table>'
            + f'''<div class="card l" style="margin-top:14px;border-left-color:var(--bad)"><div style="display:grid;grid-template-columns:1.4fr 1fr;gap:26px">
<div><div style="{label_css};margin-bottom:5px">Frage</div><div style="margin-bottom:9px">Wie hoch war der Umsatz 2025?</div>
<div style="{label_css};margin-bottom:5px">Feedback-Notiz</div>
<div style="font-size:13px">„Die Antwort nennt eine Zahl, die so nicht im freigegebenen Kontext steht.“</div></div>
<div><div style="{label_css};margin-bottom:8px">Trainingsgewicht bearbeiten</div>
{weight_widget(wr["hallucination"], "Gewicht")}
<div style="font-size:12px;color:var(--muted);margin-top:10px">Basis Halluzination 1,8 · Häufigkeitsfaktor ×1,0–1,3 für seltene Kategorien · hart begrenzt auf [0,3; 2,0]</div>
<div style="margin-top:10px;display:flex;gap:8px"><span class="btn pri sm">Speichern</span><span class="btn sm">Als geprüft markieren</span></div></div></div></div>''')
    return screen("convs", "convs", ("Training", "Konversationen"), body)


def s_arch() -> str:
    layers = [("Datenquellen", [("PDF / Text", "Dokumente"), ("CSV / SQL", "Tabellen"), ("E-Mail", "GreenMail"), ("Chat", "Mattermost"), ("Web", "SearXNG")]),
              ("Konnektoren", [("Loader & Sync", "Hash-Diff"), ("Upload", "Rollenwahl"), ("Entitäten", "NER-Tags")]),
              ("Index", [("Chunking", "fixed | structure"), ("Embedding", "e5 base | finetuned"), ("Vektorindex", "FAISS + BM25")]),
              ("Retrieval", [("Hybrid-Suche", "dense + BM25"), ("Reranker", "bge-reranker"), ("RBAC-Filter", "Rolle je Quelle")]),
              ("Agenten", [("Manager", "Router"), ("Retrieval + Grader", ""), ("Data-Analysis", "Sandbox"), ("Web-Search", ""), ("Generator", ""), ("Reflektor", "max. 3 Läufe")]),
              ("Oberfläche", [("Streamlit", "Chat · Wissensbasis · Evaluation"), ("Entscheidungsweg", "Flow + Zeitleiste")])]
    rows = ""
    for name, nodes in layers:
        chips = ""
        for a, b in nodes:
            sub = f' <span style="font:400 10.5px var(--mono);color:var(--muted)">{esc(b)}</span>' if b else ""
            chips += (f'<span style="display:inline-block;background:var(--paper);border:1px solid var(--rule);border-left:3px solid var(--teal);'
                      f'padding:3px 10px;margin:3px 6px 3px 0;font-size:12.5px">{esc(a)}{sub}</span>')
        rows += (f'<div style="display:grid;grid-template-columns:130px 1fr;gap:16px;padding:9px 0;border-top:1px solid var(--rule)">'
                 f'<div style="font:500 10.5px var(--sans);letter-spacing:.13em;text-transform:uppercase;color:var(--muted);padding-top:6px">{esc(name)}</div><div>{chips}</div></div>')
    body = (page_head("Architektur", "Alle Komponenten laufen lokal; es werden keine Daten an externe Dienste gesendet (außer der Websuche über die eigene SearXNG-Instanz).")
            + kpis([("Agenten", "6", "Manager bis Reflektor"), ("Pipelines", "R0–R4 · S0–S2", "8 Konfigurationen"),
                    ("Betrieb", "lokal", "Ollama · Docker"), ("Tracing", "Phoenix", "Spans je Agentenschritt")])
            + f'<div class="card" style="padding:6px 20px 10px">{rows}</div>')
    return screen("arch", "arch", ("System", "Architektur"), body)


SCREENS = [s_chat, s_trace, s_data, s_reflector, s_knowledge, s_pipelines, s_eval, s_quality, s_convs, s_access, s_arch]


JS = """
(function(){
var views=[].slice.call(document.querySelectorAll('.view')),ids=views.map(function(v){return v.getAttribute('data-view')}),cur=0;
var cA=document.getElementById('crA'),cB=document.getElementById('crB'),pal=document.getElementById('pal'),inp=document.getElementById('pal-q'),
items=[].slice.call(document.querySelectorAll('#pal li')),sel=0;
function show(id){var i=ids.indexOf(id);if(i<0)return;cur=i;
 views.forEach(function(v,k){v.classList.toggle('on',k===i)});
 var v=views[i],nav=v.getAttribute('data-nav');
 [].forEach.call(document.querySelectorAll('.nav'),function(el){el.classList.toggle('on',el.getAttribute('data-nav')===nav)});
 [].forEach.call(document.querySelectorAll('.conv'),function(el){el.classList.toggle('on',(' '+el.getAttribute('data-views')+' ').indexOf(' '+id+' ')>-1)});
 [].forEach.call(v.querySelectorAll('.tab'),function(el){el.classList.toggle('on',el.getAttribute('data-go')===id)});
 var c=v.getAttribute('data-crumb').split('|');cA.textContent=c[0];cB.textContent=c[1];
 try{sessionStorage.setItem('kmu-view',id)}catch(e){}}
function closePal(){pal.hidden=true}
function openPal(){pal.hidden=false;inp.value='';filter();inp.focus()}
function filter(){var q=inp.value.toLowerCase(),first=-1;items.forEach(function(li,k){var ok=li.textContent.toLowerCase().indexOf(q)>-1;li.style.display=ok?'':'none';if(ok&&first<0)first=k});mark(first<0?0:first)}
function mark(k){sel=k;items.forEach(function(li,j){li.classList.toggle('cur',j===k)})}
function visible(){return items.filter(function(li){return li.style.display!=='none'})}
document.addEventListener('click',function(e){
 var g=e.target.closest('[data-go]');if(g&&!e.target.closest('#pal')){show(g.getAttribute('data-go'));return}
 if(e.target.closest('#open-pal')){openPal();return}
 var li=e.target.closest('#pal li');if(li){show(li.getAttribute('data-go'));closePal();return}
 if(e.target===pal)closePal()});
document.addEventListener('keydown',function(e){
 if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='k'){e.preventDefault();pal.hidden?openPal():closePal();return}
 if(!pal.hidden){var vis=visible(),at=vis.indexOf(items[sel]);
  if(e.key==='Escape'){closePal()}
  else if(e.key==='ArrowDown'){e.preventDefault();if(vis.length)mark(items.indexOf(vis[Math.min(at+1,vis.length-1)]))}
  else if(e.key==='ArrowUp'){e.preventDefault();if(vis.length)mark(items.indexOf(vis[Math.max(at-1,0)]))}
  else if(e.key==='Enter'){if(vis.length){show(items[sel].getAttribute('data-go'));closePal()}}
  return}
 if(e.key==='Enter'||e.key===' '){var t=e.target.closest&&e.target.closest('[data-go]');if(t){e.preventDefault();show(t.getAttribute('data-go'));return}}
 if(e.target.tagName==='INPUT')return;
 var k=e.key;
 if(k==='ArrowRight'||k==='PageDown'||k==='j')show(ids[(cur+1)%ids.length]);
 else if(k==='ArrowLeft'||k==='PageUp'||k==='k')show(ids[(cur-1+ids.length)%ids.length]);
 else if(k==='Home')show(ids[0]);else if(k==='End')show(ids[ids.length-1]);
 else if(/^[1-9]$/.test(k))show(ids[+k-1]);
 else if(k==='0')show(ids[9])});
inp.addEventListener('input',filter);
var start='chat';try{start=sessionStorage.getItem('kmu-view')||'chat'}catch(e){}
show(ids.indexOf(start)>-1?start:'chat');
})();
"""


def palette() -> str:
    lis = "".join(f'<li data-go="{vid}"><em>{i + 1 if i < 9 else ("0" if i == 9 else "")}</em>{esc(lab)}</li>'
                  for i, (vid, lab) in enumerate(VIEWS))
    return (f'<div class="pal" id="pal" hidden><div class="box"><input id="pal-q" placeholder="Gehe zu …" autocomplete="off" '
            f'spellcheck="false"><ul>{lis}</ul></div></div>')


def build() -> str:
    views = "".join(fn() for fn in SCREENS)
    role = "Manager:in"
    body = (f'<div class="app">{sidebar(role)}<div class="mainwrap">{topbar(role)}<main class="main">{views}</main></div></div>'
            f'{palette()}<script>{JS}</script>')
    icon_uri = ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' "
                "rx='7' fill='%2314213D'/%3E%3Ccircle cx='16' cy='16' r='6' fill='%23E85D04'/%3E%3C/svg%3E")
    return (f'<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,'
            f'initial-scale=1"><title>KMU-Wissensassistent</title><link rel="icon" href="{icon_uri}"><style>{FONTS}\n{CSS}</style>'
            f'</head><body>{body}</body></html>')


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(build(), encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size / 1024:.0f} KiB)")


if __name__ == "__main__":
    main()
