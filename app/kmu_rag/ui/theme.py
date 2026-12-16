"""Design system ("research instrument"): the ONE audited place for constant CSS/HTML.

Rules (enforced by tests/ui/test_theme.py):

* No ``unsafe_allow_html`` anywhere. Markup goes through ``st.html`` only, and only from this module.
* The stylesheet is a constant. Every dynamic value that reaches a builder is passed through
  ``esc()`` (``html.escape``); class-name suffixes come from whitelists, never from the input.
* Builders (``*_html``) are pure and return strings; the thin renderers call ``st.html``.
"""
from __future__ import annotations

import html as _html
from collections.abc import Iterable, Sequence

import streamlit as st

# ---- palette: tokens live in palette.py (Streamlit-free); re-exported here ----------------------------
from kmu_rag.ui.palette import (ACCENT, HAIRLINE, INK, MUTED, OK_COLOR, PAPER, ROUTE_COLORS, SURFACE,  # noqa: E402,F401
                                TEAL)

ROUTE_LABELS = {"internal": "Interne Wissensbasis", "data": "Datenanalyse", "web": "Websuche", "none": "keine"}
# source type -> stripe class suffix (whitelist)
TYPE_KINDS = {"pdf": "internal", "text": "internal", "mail": "internal", "chat": "internal",
              "csv": "data", "sql": "data", "web": "web"}
PILL_KINDS = ("ok", "warn", "err", "info", "muted")

_BASE_CSS = """<style>
@import url('https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,500;9..144,600&family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:wght@400;500;600&display=swap');
:root{
  --kr-paper:#FAF7F2; --kr-surface:#FFFFFF; --kr-ink:#14213D; --kr-muted:#5C6B80; --kr-hair:#E3DDD2;
  --kr-accent:#E85D04; --kr-teal:#0F766E;
  --kr-internal:#1D4E89; --kr-data:#7A3E9D; --kr-web:#C2410C; --kr-none:#B42318; --kr-ok:#2F7D4F;
  --kr-serif:'Fraunces',Georgia,'Times New Roman',serif;
  --kr-sans:'IBM Plex Sans',system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;
  --kr-mono:'IBM Plex Mono',ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
  --kr-shadow:0 1px 0 rgba(20,33,61,.04),0 6px 18px -8px rgba(20,33,61,.16);
}
.stApp{
  background-color:var(--kr-paper);
  background-image:
    url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='160' height='160'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.85' numOctaves='2' stitchTiles='stitch'/%3E%3CfeColorMatrix values='0 0 0 0 .08 0 0 0 0 .13 0 0 0 0 .24 0 0 0 .5 0'/%3E%3C/filter%3E%3Crect width='160' height='160' filter='url(%23n)' opacity='.08'/%3E%3C/svg%3E"),
    radial-gradient(1200px 500px at 85% -10%,rgba(232,93,4,.06),transparent 60%);
  color:var(--kr-ink); font-family:var(--kr-sans);
}
.stApp,.stApp p,.stApp li,.stApp label,.stApp [data-testid="stMarkdownContainer"]{font-family:var(--kr-sans);}
.block-container{padding-top:2.2rem;max-width:1180px;}
h1,h2,h3,[data-testid="stHeading"] h1{font-family:var(--kr-serif)!important;color:var(--kr-ink);letter-spacing:-.01em;font-weight:600;}
h3{font-size:1.25rem;}
hr{border-color:var(--kr-hair);}
code,pre,kbd{font-family:var(--kr-mono)!important;}
[data-testid="stSidebar"]{background:#F2EDE4;border-right:1px solid var(--kr-hair);}
[data-testid="stHeader"]{background:transparent;}
.stButton>button,.stDownloadButton>button{border-radius:3px;border:1px solid var(--kr-ink);background:var(--kr-surface);
  color:var(--kr-ink);font-weight:500;transition:background .15s,color .15s,border-color .15s;}
.stButton>button:hover,.stDownloadButton>button:hover{border-color:var(--kr-accent);color:var(--kr-accent);background:var(--kr-surface);}
[data-testid="stSidebar"] button:disabled{opacity:.55;cursor:not-allowed;}
[data-testid="stSidebar"] button:disabled,[data-testid="stSidebar"] button:disabled *{color:var(--kr-ink)!important;}
[data-testid="stMetric"]{background:var(--kr-surface);border:1px solid var(--kr-hair);border-left:3px solid var(--kr-accent);
  padding:.6rem .9rem;border-radius:3px;box-shadow:var(--kr-shadow);}
[data-testid="stMetricValue"]{font-family:var(--kr-mono);}
[data-testid="stExpander"]{background:var(--kr-surface);border:1px solid var(--kr-hair)!important;border-radius:4px;box-shadow:var(--kr-shadow);}
[data-testid="stChatMessage"]{background:transparent;}
[class*="st-key-answer_"],[class*="st-key-answer_"] *{min-width:0;}
[class*="st-key-answer_"]{width:100%;box-sizing:border-box;background:var(--kr-surface);border:1px solid var(--kr-hair);border-left:4px solid var(--kr-accent);
  border-radius:4px;padding:1.1rem 1.3rem;box-shadow:var(--kr-shadow);}
[class*="st-key-source_"]{background:var(--kr-surface);border:1px solid var(--kr-hair)!important;border-left:4px solid var(--kr-muted)!important;border-radius:3px;}
[class*="st-key-source_"]:has(.kr-t-internal){border-left-color:var(--kr-internal)!important;}
[class*="st-key-source_"]:has(.kr-t-data){border-left-color:var(--kr-data)!important;}
[class*="st-key-source_"]:has(.kr-t-web){border-left-color:var(--kr-web)!important;}
[data-testid="stDataFrame"]{border:1px solid var(--kr-hair);border-radius:3px;}

/* ---- components ---- */
.kr-hero{position:relative;padding:1.4rem 0 1.1rem;margin-bottom:1.2rem;border-bottom:1px solid var(--kr-hair);animation:kr-up .5s ease both;}
.kr-hero::after{content:"";position:absolute;left:0;bottom:-2px;width:72px;height:3px;background:var(--kr-accent);}
.kr-eyebrow{font-family:var(--kr-sans);font-variant:small-caps;letter-spacing:.14em;font-size:.82rem;font-weight:600;color:var(--kr-accent);text-transform:lowercase;}
.kr-title{font-family:var(--kr-serif);font-size:2.35rem;line-height:1.1;font-weight:600;color:var(--kr-ink);margin:.25rem 0 .35rem;letter-spacing:-.015em;}
.kr-sub{color:var(--kr-muted);font-size:1.02rem;max-width:62ch;line-height:1.5;}
.kr-chips{display:flex;flex-wrap:wrap;gap:.45rem;margin-top:.9rem;}
.kr-chip{display:inline-flex;align-items:baseline;gap:.5rem;border:1px solid var(--kr-hair);background:var(--kr-surface);padding:.2rem .65rem;border-radius:2px;font-size:.82rem;}
.kr-chip-l{font-variant:small-caps;letter-spacing:.08em;color:var(--kr-muted);}
.kr-chip-v{font-family:var(--kr-mono);color:var(--kr-ink);font-weight:500;}
.kr-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:.6rem;margin:.7rem 0 1rem;}
.kr-kpi{background:var(--kr-paper);border:1px solid var(--kr-hair);border-top:2px solid var(--kr-teal);padding:.5rem .8rem;border-radius:2px;animation:kr-up .5s ease both;}
.kr-kpi:nth-child(2){animation-delay:.06s}.kr-kpi:nth-child(3){animation-delay:.12s}.kr-kpi:nth-child(4){animation-delay:.18s}
.kr-kpi-l{font-variant:small-caps;letter-spacing:.1em;font-size:.75rem;color:var(--kr-muted);}
.kr-kpi-v{font-family:var(--kr-mono);font-size:1.45rem;font-weight:500;color:var(--kr-ink);line-height:1.25;}
.kr-kpi-h{font-size:.72rem;color:var(--kr-muted);}
.kr-route{display:inline-flex;align-items:center;gap:.45rem;padding:.18rem .7rem;border-radius:2px;color:#fff;font-size:.82rem;font-weight:600;letter-spacing:.03em;}
.kr-route::before{content:"";width:7px;height:7px;border-radius:50%;background:#fff;opacity:.85;}
.kr-route-internal{background:var(--kr-internal)}.kr-route-data{background:var(--kr-data)}
.kr-route-web{background:var(--kr-web)}.kr-route-none{background:var(--kr-none)}
.kr-pill{display:inline-block;padding:.1rem .6rem;border-radius:99px;font-size:.78rem;font-weight:600;border:1px solid currentColor;}
.kr-pill-ok{color:var(--kr-ok)}.kr-pill-warn{color:var(--kr-accent)}.kr-pill-err{color:var(--kr-none)}
.kr-pill-info{color:var(--kr-internal)}.kr-pill-muted{color:var(--kr-muted)}
.kr-section{font-family:var(--kr-serif);font-size:1.3rem;font-weight:600;color:var(--kr-ink);margin:1.6rem 0 .6rem;display:flex;align-items:center;gap:.7rem;}
.kr-section::after{content:"";flex:1;height:1px;background:var(--kr-hair);}
.kr-src{display:flex;gap:.6rem;align-items:baseline;font-size:.8rem;color:var(--kr-muted);}
.kr-src code{background:transparent;color:var(--kr-ink);font-size:.78rem;padding:0;}
.kr-t-internal,.kr-t-data,.kr-t-web,.kr-t-other{font-variant:small-caps;letter-spacing:.08em;font-weight:600;}
.kr-t-internal{color:var(--kr-internal)}.kr-t-data{color:var(--kr-data)}.kr-t-web{color:var(--kr-web)}
.kr-facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(15rem,1fr));gap:.35rem .9rem;margin:0;min-width:0;}
.kr-fact{display:flex;flex-direction:column;border-top:1px solid var(--kr-hair);padding:.3rem 0 .15rem;min-width:0;}
.kr-fact-l{font-variant:small-caps;letter-spacing:.08em;font-size:.74rem;font-weight:600;color:var(--kr-muted);}
.kr-fact-v{font-family:var(--kr-mono);font-size:.82rem;color:var(--kr-ink);overflow-wrap:anywhere;}
.kr-brand{border:1px solid var(--kr-hair);border-left:4px solid var(--kr-accent);background:var(--kr-surface);padding:.7rem .9rem;border-radius:3px;margin-bottom:.8rem;box-shadow:var(--kr-shadow);}
.kr-brand-name{font-family:var(--kr-serif);font-weight:600;font-size:1.1rem;}
.kr-brand-meta{font-family:var(--kr-mono);font-size:.74rem;color:var(--kr-muted);line-height:1.6;}
.kr-card{background:var(--kr-surface);border:1px solid var(--kr-hair);border-radius:4px;padding:.9rem 1.1rem;box-shadow:var(--kr-shadow);}
.kr-layers{display:grid;gap:.5rem;}
.kr-layers,.kr-layer,.kr-layer>*{min-width:0;}
.kr-layer{display:grid;grid-template-columns:150px minmax(0,1fr);gap:.9rem;align-items:stretch;}
.kr-layers-rail .kr-layer{grid-template-columns:minmax(0,1fr);gap:.3rem;}
.kr-layers-rail .kr-layer-name{padding-top:.4rem;}
.kr-layer-name{font-variant:small-caps;letter-spacing:.1em;font-weight:600;font-size:.82rem;color:var(--kr-muted);padding-top:.7rem;border-top:2px solid var(--kr-ink);}
.kr-layer-body{display:flex;flex-wrap:wrap;gap:.4rem;padding:.55rem .7rem;background:var(--kr-surface);border:1px solid var(--kr-hair);border-radius:3px;}
.kr-node{max-width:100%;overflow-wrap:anywhere;word-break:break-word;font-size:.82rem;border:1px solid var(--kr-hair);border-left:3px solid var(--kr-teal);padding:.15rem .55rem;background:var(--kr-paper);}
.kr-node small{display:inline-block;font-family:var(--kr-mono);color:var(--kr-muted);margin-left:.4rem;}
.kr-layer-arrow{text-align:center;color:var(--kr-accent);font-family:var(--kr-mono);line-height:.9;}
@keyframes kr-up{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
@media (prefers-reduced-motion:reduce){.kr-hero,.kr-kpi{animation:none}}
@media (max-width:720px){.kr-layer{grid-template-columns:1fr}.kr-title{font-size:1.8rem}}
@media print{
  .stApp{background:#fff!important}[data-testid="stSidebar"],[data-testid="stHeader"],[data-testid="stToolbar"]{display:none!important}
  .kr-hero,.kr-kpi{animation:none}[class*="st-key-answer_"],.kr-card,[data-testid="stExpander"]{box-shadow:none}
}
"""

_TOUR_CSS = """
/* ---- guided tour: halt banner (dark ink card, unmistakable, sits above the content to shoot) ---- */
.st-key-tour_banner{background:linear-gradient(135deg,#14213D 0%,#1B2E54 100%);border-top:5px solid var(--kr-accent);
  border-radius:6px;padding:1.1rem 1.4rem 1rem;margin:0 0 1.4rem;box-shadow:0 2px 0 rgba(20,33,61,.15),0 18px 38px -16px rgba(20,33,61,.55);
  color:#fff;animation:kr-up .4s ease both;}
.st-key-tour_banner,.st-key-tour_banner p,.st-key-tour_banner label,.st-key-tour_banner [data-testid="stMarkdownContainer"]{color:#fff;}
/* Buttons: Streamlit 1.68 wraps each button in a keyed container and a stButton block; the label sits in a nested
   markdown paragraph. Colour the button AND its descendants, otherwise the inherited white label from the banner
   lands on the default white fill. (No angle brackets in this stylesheet: DOMPurify drops a style element
   whose text looks like markup, which silently removes the whole theme.) */
.st-key-tour_banner button,.st-key-tour_prev button,.st-key-tour_stop button,.st-key-tour_rerun button,.st-key-tour_next button{
  background:transparent;color:#FAF7F2;border:1px solid rgba(250,247,242,.35);font-weight:500;}
.st-key-tour_banner button *,.st-key-tour_prev button *,.st-key-tour_stop button *,.st-key-tour_rerun button *,.st-key-tour_next button *,
.st-key-tour_banner button p,.st-key-tour_banner button div,.st-key-tour_banner button span{color:#FAF7F2!important;}
.st-key-tour_banner button:hover,.st-key-tour_prev button:hover,.st-key-tour_stop button:hover,.st-key-tour_rerun button:hover{
  background:rgba(250,247,242,.1);border-color:rgba(250,247,242,.8);color:#fff;}
.st-key-tour_banner button:focus-visible{outline:2px solid #FFB27A;outline-offset:2px;}
.st-key-tour_banner button:disabled,.st-key-tour_prev button:disabled,.st-key-tour_next button:disabled{
  background:transparent;border-color:rgba(250,247,242,.2);opacity:.5;cursor:not-allowed;}
.st-key-tour_banner button:disabled *{color:#C9D2E3!important;}
.st-key-tour_banner button[kind="primary"],.st-key-tour_banner button[data-testid="stBaseButton-primary"],.st-key-tour_next button{
  background:var(--kr-accent);border-color:var(--kr-accent);font-weight:600;}
.st-key-tour_banner button[kind="primary"] *,.st-key-tour_banner button[data-testid="stBaseButton-primary"] *,.st-key-tour_next button *{color:#fff!important;}
.st-key-tour_banner button[kind="primary"]:hover,.st-key-tour_banner button[data-testid="stBaseButton-primary"]:hover,.st-key-tour_next button:hover{
  background:#F36F1A;border-color:#FFB27A;box-shadow:0 2px 10px -2px rgba(232,93,4,.6);}
.st-key-tour_banner button[kind="primary"]:disabled,.st-key-tour_next button:disabled{background:rgba(232,93,4,.45);border-color:transparent;}
/* Fokus-Modus toggle: light label; track = light translucent (off) / orange (on); thumb stays visible on navy */
.st-key-tour_focus label,.st-key-tour_focus [data-testid="stWidgetLabel"],.st-key-tour_focus [data-testid="stWidgetLabel"] p,
.st-key-tour_focus [data-testid="stCheckbox"] p,.st-key-tour_focus [data-testid="stCheckbox"] span{color:#FAF7F2!important;}
.st-key-tour_focus [data-baseweb="checkbox"]>div:first-child,.st-key-tour_focus [data-baseweb="checkbox"]>span:first-child{
  background:rgba(250,247,242,.28)!important;border:1px solid rgba(250,247,242,.5);}
.st-key-tour_focus [data-baseweb="checkbox"]>div:first-child>div,.st-key-tour_focus [data-baseweb="checkbox"]>span:first-child>div{
  background:#FAF7F2!important;box-shadow:0 1px 3px rgba(0,0,0,.4);}
.st-key-tour_focus [data-baseweb="checkbox"]:has(input:checked)>div:first-child,
.st-key-tour_focus [data-baseweb="checkbox"]:has(input:checked)>span:first-child{background:var(--kr-accent)!important;border-color:var(--kr-accent);}
.st-key-tour_banner [data-testid="stCode"]{border-radius:3px;}
.kr-tour-eyebrow{font-family:var(--kr-mono);letter-spacing:.18em;font-size:.82rem;font-weight:500;color:#FFB27A;display:flex;align-items:center;gap:.7rem;}
.kr-tour-eyebrow::before{content:"";width:9px;height:9px;border-radius:50%;background:var(--kr-accent);box-shadow:0 0 0 4px rgba(232,93,4,.28);}
.kr-tour-eyebrow span{color:#B9C4D8;letter-spacing:.1em;}
.kr-tour-title{font-family:var(--kr-serif);font-size:1.85rem;font-weight:600;line-height:1.15;margin:.3rem 0 .7rem;color:#fff;letter-spacing:-.01em;}
.kr-rail{display:flex;gap:5px;margin:.2rem 0 .9rem;}
.kr-rail-seg{flex:1;height:22px;border-radius:2px;background:rgba(255,255,255,.14);color:#B9C4D8;font-family:var(--kr-mono);font-size:.68rem;
  display:flex;align-items:center;justify-content:center;}
.kr-rail-done{background:var(--kr-ok);color:#fff;}
.kr-rail-current{background:var(--kr-accent);color:#fff;font-weight:600;box-shadow:0 0 0 2px #fff;}
.kr-tour-goal{color:#DCE3EF;font-size:1rem;line-height:1.55;max-width:80ch;margin-bottom:.8rem;}
.kr-tour-list{background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.18);border-left:3px solid var(--kr-accent);border-radius:3px;padding:.65rem .95rem;margin-bottom:.8rem;}
.kr-tour-list-h{font-variant:small-caps;letter-spacing:.12em;font-weight:600;font-size:.82rem;color:#FFB27A;margin-bottom:.3rem;}
.kr-tour-list ul{list-style:none;margin:0;padding:0;}
.kr-tour-list li{padding:.12rem 0 .12rem 1.5rem;position:relative;font-size:.95rem;color:#fff;}
.kr-tour-list li::before{content:"";position:absolute;left:0;top:.38rem;width:.85rem;height:.85rem;border:1.5px solid #FFB27A;border-radius:2px;}
.kr-tour-cap-h{font-variant:small-caps;letter-spacing:.12em;font-weight:600;font-size:.82rem;color:#FFB27A;margin:.2rem 0 .2rem;}
.st-key-tour_status{margin:.5rem 0 0;}
.st-key-tour_status .kr-pill{background:rgba(255,255,255,.08);font-size:.85rem;padding:.2rem .8rem;}
.st-key-tour_status .kr-pill-ok{color:#7DDBA0;}.st-key-tour_status .kr-pill-warn{color:#FFB27A;}.st-key-tour_status .kr-pill-err{color:#FF9A8F;}
.st-key-tour_card{background:var(--kr-surface);border:1px solid var(--kr-hair);border-left:4px solid var(--kr-accent);border-radius:4px;padding:1rem 1.3rem;margin:.6rem 0 1.2rem;box-shadow:var(--kr-shadow);}
@media print{.st-key-tour_banner{display:none!important}}
"""

# Fokus-Modus: hides sidebar and Streamlit chrome so the content area can be screenshotted cleanly.
FOCUS_CSS = """
[data-testid="stSidebar"],[data-testid="stSidebarCollapsedControl"],[data-testid="collapsedControl"],[data-testid="stToolbar"],
[data-testid="stHeader"],[data-testid="stStatusWidget"],[data-testid="stDecoration"],footer{display:none!important;}
[data-testid="stMainBlockContainer"],.block-container{max-width:none!important;padding:2rem 3rem!important;}
"""

THEME_CSS = _BASE_CSS + _TOUR_CSS + "</style>"


def esc(value: object) -> str:
    """html.escape for any dynamic value (quotes included, so it is safe in attributes too)."""
    return _html.escape(str(value), quote=True)


def _kind(value: object, allowed: Iterable[str], default: str) -> str:
    return value if isinstance(value, str) and value in allowed else default


# --- builders (pure; every interpolated value is esc()'d or a whitelisted class suffix) ---------------
def hero_html(eyebrow: str, title: str, subtitle: str = "", chips: Sequence = ()) -> str:
    chip_parts = []
    for chip in chips:
        label, value = chip if isinstance(chip, (tuple, list)) else ("", chip)
        lab = f'<span class="kr-chip-l">{esc(label)}</span>' if label else ""
        chip_parts.append(f'<span class="kr-chip">{lab}<span class="kr-chip-v">{esc(value)}</span></span>')
    chip_row = f'<div class="kr-chips">{"".join(chip_parts)}</div>' if chip_parts else ""
    sub = f'<div class="kr-sub">{esc(subtitle)}</div>' if subtitle else ""
    return (f'<header class="kr-hero"><div class="kr-eyebrow">{esc(eyebrow)}</div>'
            f'<div class="kr-title">{esc(title)}</div>{sub}{chip_row}</header>')


def kpi_row_html(items: Sequence[tuple]) -> str:
    cells = []
    for label, value, *rest in items:
        hint = f'<div class="kr-kpi-h">{esc(rest[0])}</div>' if rest and rest[0] != "" else ""
        cells.append(f'<div class="kr-kpi"><div class="kr-kpi-l">{esc(label)}</div>'
                     f'<div class="kr-kpi-v">{esc(value)}</div>{hint}</div>')
    return f'<div class="kr-kpis">{"".join(cells)}</div>' if cells else ""


def route_chip_html(route: object) -> str:
    cls = _kind(route, ROUTE_COLORS, "none")
    label = ROUTE_LABELS.get(route, route) if isinstance(route, str) else route  # unknown route: show escaped text
    return f'<span class="kr-route kr-route-{cls}">{esc(label)}</span>'


def status_pill_html(text: object, kind: object = "muted") -> str:
    cls = _kind(kind, PILL_KINDS, "muted")
    return f'<span class="kr-pill kr-pill-{cls}">{esc(text)}</span>'


def section_title_html(text: object) -> str:
    return f'<div class="kr-section">{esc(text)}</div>'


def source_meta_html(source_id: object, source_type: object) -> str:
    cls = TYPE_KINDS.get(source_type, "other") if isinstance(source_type, str) else "other"
    kind = esc(source_type)
    return f'<div class="kr-src"><span class="kr-t-{cls}">{kind}</span><code>{esc(source_id)}</code></div>'


def fact_grid_html(pairs: Sequence[tuple[str, object]]) -> str:
    """Compact definition grid; cells are newline-separated so the page text reads 'Preset:\nS2'."""
    cells = [f'<div class="kr-fact">\n<span class="kr-fact-l">{esc(k)}:</span>\n<span class="kr-fact-v">{esc(v)}</span>\n</div>'
             for k, v in pairs]
    return f'<div class="kr-facts">\n{chr(10).join(cells)}\n</div>' if cells else ""


def brand_html(name: str, meta: Sequence[tuple[str, str]] = ()) -> str:
    rows = "".join(f"<div>{esc(k)} · {esc(v)}</div>" for k, v in meta)
    return f'<div class="kr-brand"><div class="kr-brand-name">{esc(name)}</div><div class="kr-brand-meta">{rows}</div></div>'


def layers_html(layers: Sequence[tuple[str, Sequence[tuple[str, str]]]], compact: bool = False) -> str:
    """Static layered diagram: (layer name, [(node, tech), ...]) rows joined by arrows."""
    rows = []
    for i, (name, nodes) in enumerate(layers):
        body = "".join(f'<span class="kr-node">{esc(n)}<small>{esc(t)}</small></span>' if t
                       else f'<span class="kr-node">{esc(n)}</span>' for n, t in nodes)
        rows.append(f'<div class="kr-layer"><div class="kr-layer-name">{esc(name)}</div>'
                    f'<div class="kr-layer-body">{body}</div></div>')
        if i < len(layers) - 1:
            rows.append('<div class="kr-layer-arrow">&#9660;</div>')
    cls = "kr-layers kr-layers-rail" if compact else "kr-layers"
    return f'<div class="{cls}">{"".join(rows)}</div>'


# --- renderers ----------------------------------------------------------------------------------------
def inject_theme() -> None:
    """Emit the stylesheet. Call it exactly once per script run, at the top of the entry script.

    It must be emitted on EVERY run: Streamlit drops elements a run does not emit again, so a "only once per
    session" guard would remove the stylesheet after the first interaction (page switch, button click).
    """
    st.html(THEME_CSS)


def hero(eyebrow: str, title: str, subtitle: str = "", chips: Sequence = ()) -> None:
    st.html(hero_html(eyebrow, title, subtitle, chips))


def kpi_row(items: Sequence[tuple]) -> None:
    html = kpi_row_html(items)
    if html:
        st.html(html)


def route_chip(route: object) -> None:
    st.html(route_chip_html(route))


def status_pill(text: object, kind: object = "muted") -> None:
    st.html(status_pill_html(text, kind))


def section_title(text: object) -> None:
    st.html(section_title_html(text))


def source_meta(source_id: object, source_type: object) -> None:
    st.html(source_meta_html(source_id, source_type))


def fact_grid(pairs: Sequence[tuple[str, object]]) -> None:
    html = fact_grid_html(pairs)
    if html:
        st.html(html)


def brand(name: str, meta: Sequence[tuple[str, str]] = ()) -> None:
    st.html(brand_html(name, meta))


def layers(spec: Sequence[tuple[str, Sequence[tuple[str, str]]]], compact: bool = False) -> None:
    st.html(layers_html(spec, compact))


# --- guided tour builders -------------------------------------------------------------------------------------
def tour_head_html(counter: str, title: str, eyebrow: str = "") -> str:
    ey = f" <span>{esc(eyebrow)}</span>" if eyebrow else ""
    return (f'<div class="kr-tour-eyebrow">{esc(counter)}{ey}</div><div class="kr-tour-title">{esc(title)}</div>')


def progress_rail_html(current: int, total: int, done: Iterable[int] = ()) -> str:
    """Segmented rail; ``current`` is 0-based, ``done`` a set of 0-based indices. Only ints reach the markup."""
    done_set = {int(i) for i in done}
    segs = []
    for i in range(int(total)):
        cls = "current" if i == int(current) else "done" if i in done_set else "todo"
        segs.append(f'<div class="kr-rail-seg kr-rail-{cls}">{i + 1}</div>')
    return f'<div class="kr-rail">{"".join(segs)}</div>'


def tour_goal_html(goal: str, checklist: Sequence[str] = ()) -> str:
    items = "".join(f"<li>{esc(c)}</li>" for c in checklist)
    box = (f'<div class="kr-tour-list"><div class="kr-tour-list-h">&#128248; Screenshot-Checkliste</div>'
           f"<ul>{items}</ul></div>") if items else ""
    return f'<div class="kr-tour-goal">{esc(goal)}</div>{box}'


def tour_caption_label_html(text: str) -> str:
    return f'<div class="kr-tour-cap-h">{esc(text)}</div>'


def focus_css_html() -> str:
    return f"<style>{FOCUS_CSS}</style>"


def tour_head(counter: str, title: str, eyebrow: str = "") -> None:
    st.html(tour_head_html(counter, title, eyebrow))


def progress_rail(current: int, total: int, done: Iterable[int] = ()) -> None:
    st.html(progress_rail_html(current, total, done))


def tour_goal(goal: str, checklist: Sequence[str] = ()) -> None:
    st.html(tour_goal_html(goal, checklist))


def tour_caption_label(text: str) -> None:
    st.html(tour_caption_label_html(text))


def focus_mode() -> None:
    st.html(focus_css_html())
