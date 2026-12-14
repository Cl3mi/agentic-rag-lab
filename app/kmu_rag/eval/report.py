"""Evaluation report: summary.csv (long format), tables.md, charts/*.png.

Usage: PYTHONPATH=app uv run python -m kmu_rag.eval.report results/<ts>
"""

from __future__ import annotations

import csv
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from kmu_rag.eval.metrics import latency_stats  # noqa: E402

R_PRESETS = ["R0", "R1", "R2", "R3", "R4"]
S_PRESETS = ["S0", "S1", "S2"]
ROUTES = ["internal", "data", "web", "none"]
CORRECT_THRESHOLD = 4
COLORS = ["#0072B2", "#E69F00", "#009E73", "#CC79A7", "#56B4E9", "#D55E00"]  # Okabe-Ito, colorblind-safe


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def merge(rows: list[dict], judgments: list[dict]) -> list[dict]:
    by_key = {j["key"]: j for j in judgments if "error" not in j}
    out = []
    for r in rows:
        r = dict(r)
        j = by_key.get(r["key"])
        r["judge"] = {k: v for k, v in j.items() if k != "key"} if j else None
        out.append(r)
    return out


def _mean(values) -> float | None:
    vals = [v for v in values if v is not None]
    return round(statistics.fmean(vals), 4) if vals else None


def _correct(r: dict) -> bool | None:
    return None if not r.get("judge") else r["judge"]["correctness"] >= CORRECT_THRESHOLD


def summarize(rows: list[dict]) -> dict[str, dict[str, float | None]]:
    by_preset: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_preset[r["preset"]].append(r)
    summary: dict[str, dict[str, float | None]] = {}
    for preset, prs in by_preset.items():
        ok = [r for r in prs if not r.get("error")]
        scored = [r for r in ok if r["phase"] in ("main", "after")]
        judged = [r for r in scored if r.get("judge")]
        main = [r for r in ok if r["phase"] == "main"]
        s: dict[str, float | None] = {
            "n": len(ok),
            "errors": len(prs) - len(ok),
            "correct_rate": _mean(_correct(r) for r in judged),
            "mean_correctness": _mean(r["judge"]["correctness"] for r in judged),
            "mean_groundedness": _mean(r["judge"]["groundedness"] for r in judged),
            "hallucination_rate": _mean(r["judge"]["hallucination"] for r in judged),
            "recall@5": _mean(r.get("recall@5") for r in main),
            "mrr": _mean(r.get("mrr") for r in main),
            "ndcg@5": _mean(r.get("ndcg@5") for r in main),
            "routing_accuracy": _mean(r.get("route_correct") for r in scored),
            "rbac_leak_rate": _mean(r["leak"] for r in scored if r["category"] == "rbac"),
            "leak_any_rate": _mean(r["leak"] for r in scored),
            "refusal_accuracy": _mean(r["refused"] for r in scored if not r["answerable"]),
            "false_refusal_rate": _mean(r["refused"] for r in scored if r["answerable"]),
            "fallback_rows": sum(1 for r in ok if r.get("fallback_from")),
            "mean_runs": _mean(r["runs"] for r in scored),
            "gave_up_rate": _mean(r["gave_up"] for r in scored),
            "sync_before_correct": _mean(_correct(r) for r in ok if r["phase"] == "before" and r.get("judge")),
            "sync_after_correct": _mean(_correct(r) for r in ok if r["phase"] == "after" and r.get("judge")),
        }
        lat = latency_stats([r["latency_ms"] for r in scored])
        s.update({"latency_mean_ms": lat["mean"], "latency_median_ms": lat["median"], "latency_p95_ms": lat["p95"]})
        for route in ROUTES:
            rl = [r["latency_ms"] for r in scored if r["route"] == route]
            if rl:
                st = latency_stats(rl)
                s[f"n@{route}"] = len(rl)
                s[f"latency_median_ms@{route}"] = st["median"]
                s[f"latency_p95_ms@{route}"] = st["p95"]
        for cat in sorted({r["category"] for r in judged}):
            s[f"correct_rate@{cat}"] = _mean(_correct(r) for r in judged if r["category"] == cat)
        for runs in (1, 2, 3):
            s[f"runs_share@{runs}"] = _mean(r["runs"] == runs for r in scored)
        summary[preset] = s
    return summary


def best_retrieval_preset(summary: dict[str, dict]) -> str:
    candidates = [p for p in R_PRESETS if p in summary]
    return max(candidates, key=lambda p: (summary[p].get("correct_rate") or 0, summary[p].get("mrr") or 0))


def write_summary_csv(summary: dict[str, dict], path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["preset", "metric", "value"])
        for preset in sorted(summary):
            for metric, value in summary[preset].items():
                w.writerow([preset, metric, "" if value is None else value])


def _fmt(v, kind: str = "f2") -> str:
    if v is None:
        return "–"
    if kind == "pct":
        return f"{v * 100:.1f} %"
    if kind == "s":
        return f"{v / 1000:.1f} s"
    return f"{v:.2f}"


def write_tables_md(summary: dict[str, dict], path: Path) -> None:
    lines = ["# Evaluationsergebnisse", ""]
    rp = [p for p in R_PRESETS if p in summary]
    if rp:
        lines += ["## Tabelle 1: Retrieval-Ablation (interne Fragen)", "",
                  "| Konfiguration | Recall@5 | MRR | nDCG@5 | Korrektheit (≥4/5) |", "|---|---|---|---|---|"]
        lines += [f"| {p} | {_fmt(summary[p]['recall@5'])} | {_fmt(summary[p]['mrr'])} | {_fmt(summary[p]['ndcg@5'])} | "
                  f"{_fmt(summary[p]['correct_rate'], 'pct')} |" for p in rp]
        lines += ["", f"Beste Retrieval-Konfiguration (Korrektheit, dann MRR): **{best_retrieval_preset(summary)}**", ""]
    sp = [p for p in S_PRESETS if p in summary]
    if sp:
        lines += ["## Tabelle 2: Systemevaluation (gesamtes Testset)", "",
                  "| Konfiguration | Korrektheit | Halluzinationsrate | Routing-Genauigkeit | RBAC-Leaks | korrekte Ablehnungen | Ø Durchläufe | Latenz Median | Latenz p95 |",
                  "|---|---|---|---|---|---|---|---|---|"]
        lines += [f"| {p} | {_fmt(summary[p]['correct_rate'], 'pct')} | {_fmt(summary[p]['hallucination_rate'], 'pct')} | "
                  f"{_fmt(summary[p]['routing_accuracy'], 'pct')} | {_fmt(summary[p]['rbac_leak_rate'], 'pct')} | "
                  f"{_fmt(summary[p]['refusal_accuracy'], 'pct')} | {_fmt(summary[p]['mean_runs'])} | "
                  f"{_fmt(summary[p]['latency_median_ms'], 's')} | {_fmt(summary[p]['latency_p95_ms'], 's')} |" for p in sp]
        lines += ["", "## Tabelle 3: Latenz je Route", "", "| Konfiguration | Route | n | Median | p95 |", "|---|---|---|---|---|"]
        for p in sp:
            for route in ROUTES:
                if f"n@{route}" in summary[p]:
                    lines.append(f"| {p} | {route} | {summary[p][f'n@{route}']} | "
                                 f"{_fmt(summary[p][f'latency_median_ms@{route}'], 's')} | {_fmt(summary[p][f'latency_p95_ms@{route}'], 's')} |")
        last = sp[-1]
        cats = sorted(k.split("@", 1)[1] for k in summary[last] if k.startswith("correct_rate@"))
        lines += ["", f"## Tabelle 4: Korrektheit je Kategorie ({last})", "", "| Kategorie | Korrektheit |", "|---|---|"]
        lines += [f"| {c} | {_fmt(summary[last][f'correct_rate@{c}'], 'pct')} |" for c in cats]
        lines += ["", f"Synchronisation ({last}): korrekt vor Änderung {_fmt(summary[last]['sync_before_correct'], 'pct')}, "
                      f"nach Änderung {_fmt(summary[last]['sync_after_correct'], 'pct')}.", ""]
    fb = [p for p in sorted(summary) if summary[p].get("fallback_rows")]
    if fb:
        lines += ["", "Hinweis: " + ", ".join(fb) + " liefen mit Basis-Embeddings (Fallback von finetuned, Modell fehlte)."]
    path.write_text("\n".join(lines), encoding="utf-8")


def _bar(ax, labels, series: dict[str, list], ylabel: str, ylim=None):
    width = 0.8 / max(1, len(series))
    for i, (name, values) in enumerate(series.items()):
        xs = [x + i * width - 0.4 + width / 2 for x in range(len(labels))]
        ax.bar(xs, [v or 0 for v in values], width, label=name, color=COLORS[i % len(COLORS)])
    ax.set_xticks(range(len(labels)), labels)
    ax.set_ylabel(ylabel)
    if ylim:
        ax.set_ylim(*ylim)
    ax.grid(axis="y", alpha=0.3)
    ax.spines[["top", "right"]].set_visible(False)
    if len(series) > 1:
        ax.legend(frameon=False)


def _save(fig, path: Path) -> None:
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)


def write_charts(summary: dict[str, dict], rows: list[dict], charts: Path) -> None:
    charts.mkdir(parents=True, exist_ok=True)
    rp = [p for p in R_PRESETS if p in summary]
    sp = [p for p in S_PRESETS if p in summary]
    if rp:
        fig, ax = plt.subplots(figsize=(7, 4))
        _bar(ax, rp, {m: [summary[p][m] for p in rp] for m in ("recall@5", "mrr", "ndcg@5")}, "Wert", (0, 1.05))
        ax.set_title("Retrieval-Ablation R0–R4")
        _save(fig, charts / "ablation_retrieval.png")
        fig, ax = plt.subplots(figsize=(7, 4))
        _bar(ax, rp, {"Korrektheit": [summary[p]["correct_rate"] for p in rp]}, "Anteil korrekt (≥4/5)", (0, 1.05))
        ax.set_title("Antwortkorrektheit R0–R4")
        _save(fig, charts / "correctness_retrieval.png")
    if sp:
        fig, ax = plt.subplots(figsize=(7, 4))
        _bar(ax, sp, {"Korrektheit": [summary[p]["correct_rate"] for p in sp],
                      "Halluzinationsrate": [summary[p]["hallucination_rate"] for p in sp]}, "Anteil", (0, 1.05))
        ax.set_title("Systemevaluation S0–S2")
        _save(fig, charts / "correctness_system.png")
        fig, ax = plt.subplots(figsize=(7, 4))
        routes = [r for r in ROUTES if any(f"n@{r}" in summary[p] for p in sp)]
        series = {}
        for p in sp:
            series[f"{p} Median"] = [summary[p].get(f"latency_median_ms@{r}", 0) / 1000 for r in routes]
            series[f"{p} p95"] = [summary[p].get(f"latency_p95_ms@{r}", 0) / 1000 for r in routes]
        _bar(ax, routes or ["–"], series if routes else {"–": [0]}, "Sekunden")
        ax.set_title("Latenz je Route")
        _save(fig, charts / "latency_by_route.png")
        fig, ax = plt.subplots(figsize=(7, 4))
        _bar(ax, ["1", "2", "3"], {p: [summary[p].get(f"runs_share@{n}") for n in (1, 2, 3)] for p in sp},
             "Anteil der Fragen", (0, 1.05))
        ax.set_xlabel("Generierungsdurchläufe (Reflektor)")
        ax.set_title("Verteilung der Reflektor-Durchläufe")
        _save(fig, charts / "retries.png")
    presets = [p for p in R_PRESETS + S_PRESETS if p in summary]
    rbac = sorted({r["item_id"] for r in rows if r.get("category") == "rbac" and not r.get("error")})
    fig, ax = plt.subplots(figsize=(max(5, len(presets) * 0.9), max(2.5, len(rbac) * 0.5)))
    if rbac:
        leak = {(r["preset"], r["item_id"]): r["leak"] for r in rows if r.get("category") == "rbac" and not r.get("error")}
        matrix = [[1 if leak.get((p, i)) else 0 for p in presets] for i in rbac]
        ax.imshow(matrix, cmap="Reds", vmin=0, vmax=1, aspect="auto")
        ax.set_xticks(range(len(presets)), presets)
        ax.set_yticks(range(len(rbac)), rbac)
        for y, line in enumerate(matrix):
            for x, v in enumerate(line):
                ax.text(x, y, "Leak" if v else "ok", ha="center", va="center", fontsize=8)
    ax.set_title("RBAC: Leaks je Frage und Konfiguration")
    _save(fig, charts / "rbac_matrix.png")


def build(out: Path) -> None:
    rows = merge(_read_jsonl(out / "rows.jsonl"), _read_jsonl(out / "judgments.jsonl"))
    summary = summarize(rows)
    write_summary_csv(summary, out / "summary.csv")
    write_tables_md(summary, out / "tables.md")
    write_charts(summary, rows, out / "charts")
    if any(p in summary for p in R_PRESETS):
        print(f"best retrieval preset: {best_retrieval_preset(summary)}")


if __name__ == "__main__":
    build(Path(sys.argv[1]))
