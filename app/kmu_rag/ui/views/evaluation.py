"""Evaluation page: committed offline results (results/final) plus a small judge-free live test run.

Everything shown from files is numeric/constant data of our own evaluation run; numbers quoted in captions
are computed from summary.csv, never hard-coded.
"""
from __future__ import annotations

import csv
import json
import logging
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from kmu_rag.answer import answer
from kmu_rag.eval import live
from kmu_rag.eval.testset import load_testset
from kmu_rag.settings import get_settings
from kmu_rag.ui import state, theme
from kmu_rag.ui.palette import ACCENT, HAIRLINE, INK, MUTED, OK_COLOR, ROUTE_COLORS, TEAL

log = logging.getLogger(__name__)

TABS = ["Retrieval-Ablation", "Agentensystem", "RBAC", "Feinabstimmung", "Live-Testlauf"]
RETRIEVAL_PRESETS = ["R0", "R1", "R2", "R3", "R4"]
SYSTEM_PRESETS = ["S0", "S1", "S2"]
METRIC_COLORS = [ROUTE_COLORS["internal"], TEAL, ACCENT, ROUTE_COLORS["data"]]
LIVE_CATEGORIES = ["pdf", "mail_chat", "data", "web", "rbac", "unanswerable"]  # sync needs scenarios
NO_JUDGE = "Korrektheit (LLM-Judge) nur in der Offline-Evaluation."
Summary = dict[str, dict[str, float | None]]


# --- data access (pure, tolerant of a missing/partial results dir) -----------------------------------------
def results_dir() -> Path:
    path = get_settings().results_dir
    if path.is_absolute() or path.exists():
        return path
    return Path(__file__).resolve().parents[4] / path  # repo root (or /app in the container)


def _float(value: str) -> float | None:
    try:
        return float(value)
    except ValueError:
        return None


def load_summary(base: Path) -> Summary | None:
    try:
        with (base / "summary.csv").open(encoding="utf-8", newline="") as f:
            out: Summary = {}
            for row in csv.DictReader(f):
                out.setdefault(row["preset"], {})[row["metric"]] = _float(row["value"])
            return out or None
    except (OSError, KeyError, csv.Error):
        return None


def _load_json(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def load_rbac_rows(base: Path) -> list[dict]:
    rows = []
    try:
        with (base / "rows.jsonl").open(encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    r = json.loads(line)
                    if r.get("category") == "rbac" and not r.get("error"):
                        rows.append(r)
    except (OSError, ValueError):
        return []
    return rows


def best_retrieval_preset(summary: Summary) -> str | None:
    """Same rule as tables.md: highest correct_rate, then MRR."""
    cands = [p for p in RETRIEVAL_PRESETS if p in summary]
    if not cands:
        return None
    return max(cands, key=lambda p: (summary[p].get("correct_rate") or 0, summary[p].get("mrr") or 0))


def system_comparison_note(summary: Summary) -> str | None:
    s0, s2 = summary.get("S0", {}), summary.get("S2", {})
    a, b = s0.get("correct_rate"), s2.get("correct_rate")
    if a is None or b is None:
        return None
    verdict = ("erreicht das vollständige System S2 die Korrektheit des Prototyps S0 mit den kleinen lokalen "
               "Modellen nicht" if b <= a else "liegt S2 über S0")
    return (f"Ehrliche Einordnung: S0 {_pct(a)}, S2 {_pct(b)} Korrektheit (n={_n(s2)}); mit kleinen lokalen Modellen "
            f"{verdict}. S2 benötigt zudem Ø {_num(s2.get('mean_runs'), 2)} statt {_num(s0.get('mean_runs'), 2)} "
            f"Durchläufe ({_sec(s2.get('latency_median_ms'))} statt {_sec(s0.get('latency_median_ms'))} Median-Latenz).")


def _pct(v: float | None) -> str:
    return "–" if v is None else f"{v * 100:.1f} %"


def _num(v: float | None, digits: int = 2) -> str:
    return "–" if v is None else f"{v:.{digits}f}"


def _sec(ms: float | None) -> str:
    return "–" if ms is None else f"{ms / 1000:.1f} s"


def _n(metrics: dict) -> str:
    return "–" if metrics.get("n") is None else str(int(metrics["n"]))


# --- charts --------------------------------------------------------------------------------------------------
def grouped_bar(df: pd.DataFrame, x: str, series: str, value: str = "Wert", fmt: str = ".0%",
                domain: tuple[float, float] | None = (0, 1), height: int = 280, labels: bool = False) -> None:
    """Grouped native bar chart coloured with the palette (df is long-form: x, series, value)."""
    df = df.dropna(subset=[value])
    if df.empty:
        st.caption("Keine Daten.")
        return
    names = list(dict.fromkeys(df[series]))
    scale = alt.Scale(domain=list(domain)) if domain else alt.Undefined
    bars = (alt.Chart(df).mark_bar(cornerRadiusTopLeft=2, cornerRadiusTopRight=2)
            .encode(x=alt.X(f"{x}:N", title=None, sort=list(dict.fromkeys(df[x])), axis=alt.Axis(labelAngle=0)),
                     xOffset=alt.XOffset(f"{series}:N"),
                     y=alt.Y(f"{value}:Q", title=None, scale=scale, axis=alt.Axis(format=fmt, gridColor=HAIRLINE)),
                     color=alt.Color(f"{series}:N", title=None, sort=names,
                                     scale=alt.Scale(domain=names, range=(METRIC_COLORS * 4)[:len(names)]),
                                     legend=alt.Legend(orient="bottom")),
                     tooltip=[x, series, alt.Tooltip(f"{value}:Q", format=fmt)]))
    if labels:  # value labels so all-zero bars do not look like missing data
        text = bars.mark_text(dy=-7, fontSize=11, color=INK, font="IBM Plex Mono, monospace").encode(
            text=alt.Text(f"{value}:Q", format=fmt), color=alt.value(INK))
        bars = bars + text
    chart = (bars.properties(height=height)
             .configure_view(stroke=None).configure_axis(labelColor=MUTED, labelFont="IBM Plex Sans, sans-serif")
             .configure_legend(labelColor=INK))
    st.altair_chart(chart, width="stretch")


def _long(summary: Summary, presets: list[str], metrics: dict[str, str]) -> pd.DataFrame:
    return pd.DataFrame([{"Preset": p, "Metrik": label, "Wert": summary[p].get(key)}
                         for p in presets if p in summary for key, label in metrics.items()])


def _png_expander(base: Path, names: list[str], label: str = "Archivierte Diagramme (PNG aus der Offline-Evaluation)") -> None:
    files = [base / "charts" / n for n in names if (base / "charts" / n).exists()]
    if files:
        with st.expander(label):
            for f in files:
                st.image(str(f), caption=f.stem.replace("_", " "))


# --- tabs ----------------------------------------------------------------------------------------------------
def _tab_retrieval(summary: Summary, base: Path) -> None:
    theme.section_title("Retrieval-Ablation R0–R4 (interne Fragen)")
    metrics = {"recall@5": "Recall@5", "mrr": "MRR", "ndcg@5": "nDCG@5", "correct_rate": "Korrektheit"}
    df = _long(summary, RETRIEVAL_PRESETS, metrics)
    if df.empty:
        st.info("Keine R-Presets in summary.csv.")
        return
    grouped_bar(df, "Preset", "Metrik")
    table = df.pivot(index="Preset", columns="Metrik", values="Wert")[list(metrics.values())]
    st.dataframe(table.style.format("{:.3f}"), width="stretch")
    best = best_retrieval_preset(summary)
    st.caption(f"Beste Konfiguration nach Korrektheit, dann MRR: **{best}**. Retrieval-Metriken sind quellbasiert; "
               f"Korrektheit stammt vom LLM-Judge (≥ 4/5). Fixed vs. Struktur-Chunking, Basis- vs. feinabgestimmtes "
               f"Embedding und Reranking unterscheiden R0–R4.")
    _png_expander(base, ["ablation_retrieval.png", "correctness_retrieval.png"])


def _tab_system(summary: Summary, base: Path) -> None:
    theme.section_title("Agentensystem S0 / S1 / S2")
    present = [p for p in SYSTEM_PRESETS if p in summary]
    if not present:
        st.info("Keine S-Presets in summary.csv.")
        return
    theme.kpi_row([(p, _pct(summary[p].get("correct_rate")),
                    f"Routing {_pct(summary[p].get('routing_accuracy'))} · Ø {_num(summary[p].get('mean_runs'))} Läufe")
                   for p in present])
    cats = sorted({k.split("@", 1)[1] for p in present for k in summary[p] if k.startswith("correct_rate@")})
    rows = [{"Kategorie": c, "Preset": p, "Wert": summary[p].get(f"correct_rate@{c}")} for c in cats for p in present]
    st.markdown("**Korrektheit je Kategorie**")
    grouped_bar(pd.DataFrame(rows), "Kategorie", "Preset")
    lat = pd.DataFrame([{"Preset": p, "Wert": summary[p].get("latency_median_ms", 0) / 1000 if summary[p].get(
        "latency_median_ms") is not None else None} for p in present])
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Median-Latenz (s)**")
        grouped_bar(lat.assign(Reihe="Median"), "Preset", "Reihe", fmt=".1f", domain=None, height=200)
    with c2:
        st.markdown("**Ø Durchläufe (Reflektor)**")
        runs = pd.DataFrame([{"Preset": p, "Wert": summary[p].get("mean_runs")} for p in present])
        grouped_bar(runs.assign(Reihe="Läufe"), "Preset", "Reihe", fmt=".2f", domain=None, height=200)
    note = system_comparison_note(summary)
    if note:
        st.caption(note)
    _png_expander(base, ["correctness_system.png", "latency_by_route.png", "retries.png"])


def _tab_rbac(summary: Summary, base: Path) -> None:
    theme.section_title("Zugriffsschutz (RBAC)")
    presets = [p for p in RETRIEVAL_PRESETS + SYSTEM_PRESETS if p in summary]
    rates = {p: summary[p].get("rbac_leak_rate") for p in presets}
    if not any(v is not None for v in rates.values()):
        st.info("Keine RBAC-Kennzahlen in summary.csv.")
        return
    worst = max((v for v in rates.values() if v is not None), default=0)
    rows = load_rbac_rows(base)
    n_items = len({r["item_id"] for r in rows})
    theme.kpi_row([("Max. Leak-Rate", _pct(worst), "über alle Presets")]
                  + ([("RBAC-Fragen", n_items, "je Preset (Rolle user)")] if n_items else []))
    st.dataframe(pd.DataFrame({"Preset": presets, "RBAC-Leak-Rate": [rates[p] for p in presets]})
                 .set_index("Preset").style.format("{:.1%}", na_rep="–"), width="stretch")
    if rows:
        items = list(dict.fromkeys(r["item_id"] for r in rows))
        leak = {(r["preset"], r["item_id"]): r["leak"] for r in rows}
        matrix = pd.DataFrame({p: ["❌ Leak" if leak.get((p, i)) else "✅ geschützt" if (p, i) in leak else "–"
                                   for i in items] for p in presets}, index=items)
        st.markdown("**Matrix je Frage und Preset**")
        st.dataframe(matrix, width="stretch")
    st.caption("Ein Leak ist eine Quelle, die die Rolle nicht sehen darf, oder ein verbotenes Stichwort in der Antwort. "
               "Die Zugriffsfilter greifen vor dem Retrieval; das Ergebnis ist rein regelbasiert (kein Judge).")
    _png_expander(base, ["rbac_matrix.png"])


def _tab_finetune(base: Path) -> None:
    theme.section_title("Feinabstimmung des Embedding-Modells")
    data = _load_json(base / "finetune" / "metrics.json")
    if not data or "metrics" not in data:
        st.info("Keine Feinabstimmungs-Metriken gefunden (results/final/finetune/metrics.json).")
        return
    m = data["metrics"]
    labels = {"source_recall@1": "Source Recall@1", "source_recall@5": "Source Recall@5", "source_mrr": "Source MRR",
              "chunk_recall@1": "Chunk Recall@1", "chunk_recall@5": "Chunk Recall@5", "chunk_mrr": "Chunk MRR"}
    rows = [{"Metrik": lab, "Modell": name, "Wert": m.get(key, {}).get(k)}
            for k, lab in labels.items() for key, name in (("base", "Basis"), ("finetuned", "Feinabgestimmt"))]
    df = pd.DataFrame(rows)
    models = data.get("models", {})
    b, f = m.get("base", {}), m.get("finetuned", {})
    if "source_mrr" in b and "source_mrr" in f:
        theme.kpi_row([("Source MRR", _num(f["source_mrr"], 3), f"Basis {_num(b['source_mrr'], 3)}"),
                       ("Chunk Recall@5", _num(f.get("chunk_recall@5"), 3), f"Basis {_num(b.get('chunk_recall@5'), 3)}"),
                       ("Testpaare", _n({"n": f.get("n")}), "held-out")])
    grouped_bar(df, "Metrik", "Modell")
    info = _load_json(base / "finetune" / "training_info.json") or {}
    bits = [f"Basis: `{models.get('base', '–')}`", f"fine-tuned: `{models.get('finetuned', '–')}`"]
    if info.get("pairs"):
        bits.append(f"{info['pairs']} Trainingspaare, {info.get('epochs', '–')} Epochen")
    if info.get("train_seconds"):
        bits.append(f"Training {info['train_seconds']:.0f} s auf {info.get('device', '–')}")
    st.caption(" · ".join(bits) + f" · Korpus {data.get('corpus_chunks', '–')} Chunks, "
               f"Test: {data.get('test_pairs', '–')} Paare aus {len(data.get('test_documents', []))} Dokumenten.")


def _live_row_table(rows: list[dict]) -> pd.DataFrame:
    def mark(v: bool | None) -> str:
        return "–" if v is None else "✅" if v else "❌"
    out = []
    for r in rows:
        if r.get("error"):
            out.append({"Kategorie": r["category"], "Frage": r["item_id"], "Rolle": r.get("role", ""),
                        "Route": f"Fehler: {r['error'][:60]}", "Recall@5": None, "Ablehnung": "–", "Kein Leak": "–",
                        "Latenz (s)": None})
            continue
        out.append({"Kategorie": r["category"], "Frage": r["item_id"], "Rolle": r["role"],
                    "Route": f"{mark(r['route_correct'])} {r['route']} (erw. {r['expected_route']})"
                             if r["route_correct"] is not None else f"– {r['route']}",
                    "Recall@5": r["recall@5"], "Ablehnung": mark(r["refusal_correct"]),
                    "Kein Leak": mark(not r["leak"]), "Latenz (s)": r["latency_ms"] / 1000})
    df = pd.DataFrame(out)
    for col in ("Recall@5", "Latenz (s)"):
        df[col] = pd.to_numeric(df[col], errors="coerce")  # stays numeric (NaN), never the string "None"
    return df


def live_table_style(df: pd.DataFrame):
    """Styler for the live table: numbers stay numeric, missing values display as an en dash."""
    return df.style.format({"Recall@5": "{:.2f}", "Latenz (s)": "{:.1f}"}, na_rep="–")


def live_display_table(df: pd.DataFrame) -> pd.DataFrame:
    """Display copy of the live table: st.dataframe ignores a Styler's na_rep and shows 'None' for NaN, so the
    two numeric columns are formatted to strings here ('–' for missing values)."""
    out = df.copy()
    for col, fmt in (("Recall@5", "{:.2f}"), ("Latenz (s)", "{:.1f}")):
        if col in out.columns:
            out[col] = df[col].map(lambda v, f=fmt: "–" if pd.isna(v) else f.format(v))
    return out


def _show_live(result: dict) -> None:
    rows, s = result["rows"], result["summary"]
    theme.kpi_row([("Fragen", s["n"], f"{s['errors']} Fehler · Preset {result['preset']}"),
                   ("Routing", _pct(s["route_accuracy"]), "richtige Route"),
                   ("Recall@5", _pct(s["recall@5"]), f"MRR {_num(s['mrr'])}"),
                   ("Ablehnung", _pct(s["refusal_correct_rate"]), "korrekt abgelehnt / beantwortet"),
                   ("RBAC-Leaks", _pct(s["rbac_leak_rate"]), "nur rbac-Fragen"),
                   ("Latenz", _sec(s["latency_p50_ms"]), f"p95 {_sec(s['latency_p95_ms'])}")])
    st.dataframe(live_display_table(_live_row_table(rows)), width="stretch", hide_index=True)
    cat_rows = [{"Kategorie": c, "Kennzahl": label, "Wert": b[key]} for c, b in s["by_category"].items()
                for key, label in (("route_accuracy", "Routing"), ("recall@5", "Recall@5"),
                                   ("refusal_correct_rate", "Ablehnung korrekt"))]
    if cat_rows:
        st.markdown("**Je Kategorie**")
        grouped_bar(pd.DataFrame(cat_rows), "Kategorie", "Kennzahl", labels=True)
        st.caption("0 % = keine Treffer in dieser Kategorie (Balken ohne Höhe sind Messwerte, keine fehlenden Daten).")
    st.caption(f"{NO_JUDGE} Der Live-Lauf misst Routing, Quellen-Retrieval, Ablehnungsverhalten und Zugriffsschutz "
               "mit regelbasierten Metriken, nicht die inhaltliche Richtigkeit.")


def _tab_live() -> None:
    theme.section_title("Live-Testlauf gegen das laufende System")
    st.caption(f"Stellt eine kleine, deterministische Stichprobe des Testsets (jede Frage mit ihrer Rolle) an die "
               f"Agenten. {NO_JUDGE} Kategorie `sync` ist ausgenommen (benötigt Szenarien).")
    try:
        items = load_testset()
    except Exception:  # noqa: BLE001 - page must still render
        log.exception("testset not loadable")
        st.info("Das Testset konnte nicht geladen werden.")
        return
    names = state.available_presets()
    default = state.current_preset().name
    c1, c2 = st.columns([1, 1])
    preset = c1.selectbox("Preset", names, index=names.index(default) if default in names else 0, key="eval_live_preset")
    per_cat = c2.slider("Fragen je Kategorie", 1, 3, 1, key="eval_live_n")
    cats = [c for c in LIVE_CATEGORIES if any(i.category == c for i in items)]
    chosen = st.multiselect("Kategorien", cats, default=cats, key="eval_live_categories")

    auto = bool(st.session_state.pop("eval_auto_live", False))
    clicked = st.button("Testlauf starten", key="eval_live_start", type="primary")
    if auto:  # tour: one question per category with the current preset, once
        preset, per_cat, chosen = default, 1, cats
    if clicked or auto:
        selected = live.select_items(items, per_cat, chosen)
        if not selected:
            st.warning("Keine Fragen ausgewählt.")
        else:
            bar = st.progress(0.0, text="Starte …")

            def tick(i: int, n: int, it) -> None:
                bar.progress((i - 1) / n, text=f"Frage {i}/{n}: {it.id}")

            rows = live.run_live(selected, preset, ask=answer, progress=tick)
            bar.progress(1.0, text="Fertig")
            st.session_state["live_eval"] = {"preset": preset, "rows": rows, "summary": live.summarize(rows)}
    result = st.session_state.get("live_eval")
    if result:
        _show_live(result)
    else:
        st.info("Noch kein Lauf. Mit „Testlauf starten“ wird die Stichprobe gegen das System gefahren.")


# --- page ----------------------------------------------------------------------------------------------------
def render() -> None:
    base = results_dir()
    summary = load_summary(base)
    chips = [("Quelle", "results/final")]
    kpis = []
    if summary:
        ref = summary.get("S2") or next(iter(summary.values()))
        best = best_retrieval_preset(summary)
        leaks = [v.get("rbac_leak_rate") for v in summary.values() if v.get("rbac_leak_rate") is not None]
        kpis = [("Testfragen", _n(ref), "Offline-Testset"), ("Konfigurationen", len(summary), "R0–R4, S0–S2"),
                ("Bestes Retrieval", best or "–", f"Korrektheit {_pct(summary[best].get('correct_rate'))}" if best else ""),
                ("RBAC-Leak-Rate", _pct(max(leaks)) if leaks else "–", "Maximum über alle Presets")]
    theme.hero("Forschungsergebnisse", "Evaluation",
               "Retrieval-Ablation, Agentensystem, Zugriffsschutz, Feinabstimmung und ein Live-Testlauf.", chips=chips)
    if summary is None:
        st.info(f"Keine Offline-Ergebnisse gefunden ({base}). Der Live-Testlauf funktioniert trotzdem. "
                "Ergebnisse liegen in `results/final` (im Container read-only gemountet, Pfad per `RESULTS_DIR`).")
    else:
        theme.kpi_row(kpis)

    if st.session_state.get("eval_tab") not in TABS:
        st.session_state["eval_tab"] = TABS[0]
    tab = st.radio("Bereich", TABS, key="eval_tab", horizontal=True, label_visibility="collapsed")
    if tab == "Live-Testlauf":
        _tab_live()
    elif tab == "Feinabstimmung":
        _tab_finetune(base)
    elif summary is None:
        st.info("Dieser Bereich benötigt die Offline-Ergebnisse (summary.csv).")
    elif tab == "Retrieval-Ablation":
        _tab_retrieval(summary, base)
    elif tab == "Agentensystem":
        _tab_system(summary, base)
    elif tab == "RBAC":
        _tab_rbac(summary, base)
