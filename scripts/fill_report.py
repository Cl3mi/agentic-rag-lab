"""Fill {{...}} tokens in the Endbericht template from result files.

Usage:
  uv run python scripts/fill_report.py --results results/final \
      --template docs/Endbericht_Entwurf.template.md --out docs/Endbericht_Entwurf.md [--strict]
Exit 1 if any token has no value, or (with --strict) if <!-- AUSWERTUNG --> markers remain.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

import yaml

TOKEN = re.compile(r"\{\{((?:metric|ft|count):[^}]+?)\}\}")
FORMATS = {"pct", "f1", "f2", "f3", "int", "s"}
MARKER = re.compile(r"<!--\s*AUSWERTUNG:")


def format_value(value: float, fmt: str) -> str:
    if fmt not in FORMATS:
        raise ValueError(f"unknown format {fmt!r}")
    if fmt == "pct":
        out = f"{value * 100:.1f} %"
    elif fmt == "s":
        out = f"{value / 1000:.1f} s"
    elif fmt == "int":
        out = f"{round(value):d}"
    else:
        out = f"{value:.{fmt[1]}f}"
    return out.replace(".", ",")


def _split(token: str) -> tuple[str, str]:
    parts = token.split(":")
    if parts[-1] in FORMATS:
        return ":".join(parts[:-1]), parts[-1]
    return token, "f2"


def fill(template: str, values: dict[str, float]) -> tuple[str, list[str]]:
    missing: list[str] = []

    def repl(m: re.Match) -> str:
        key, fmt = _split(m.group(1))
        if key not in values:
            missing.append(key)
            return m.group(0)
        return format_value(float(values[key]), fmt)

    return TOKEN.sub(repl, template), missing


def load_values(results: Path, testset: Path) -> dict[str, float]:
    values: dict[str, float] = {}
    summary = results / "summary.csv"
    if summary.exists():
        with summary.open(encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row["value"] not in ("", None):
                    values[f"metric:{row['preset']}:{row['metric']}"] = float(row["value"])
    ft = results / "finetune" / "metrics.json"
    if ft.exists():
        data = json.loads(ft.read_text())
        for model, metrics in data["metrics"].items():
            for name, v in metrics.items():
                values[f"ft:{model}:{name}"] = float(v)
        for name in ("test_pairs", "test_documents", "corpus_chunks"):  # run-level counts: {{ft:test_pairs:int}}
            v = data.get(name)
            if isinstance(v, (list, tuple)):  # e.g. test_documents is the list of held-out documents
                v = len(v)
            if isinstance(v, (int, float)):
                values[f"ft:{name}"] = float(v)
    items = yaml.safe_load(testset.read_text(encoding="utf-8")) or []
    values["count:testset"] = len(items)
    for cat, n in Counter(i["category"] for i in items).items():
        values[f"count:testset:{cat}"] = n
    return values


def open_markers(text: str) -> int:
    return len(MARKER.findall(text))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", default="results/final")
    parser.add_argument("--template", default="docs/Endbericht_Entwurf.template.md")
    parser.add_argument("--out", default="docs/Endbericht_Entwurf.md")
    parser.add_argument("--testset", default="app/kmu_rag/eval/testset.yaml")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()

    values = load_values(Path(args.results), Path(args.testset))
    text, missing = fill(Path(args.template).read_text(encoding="utf-8"), values)
    header = (f"<!-- GENERIERT von scripts/fill_report.py aus {args.results} — nicht von Hand bearbeiten; "
              f"Änderungen in {args.template} vornehmen. -->\n\n")
    Path(args.out).write_text(header + text, encoding="utf-8")
    markers = open_markers(text)
    for key in sorted(set(missing)):
        print(f"MISSING value for token {key}")
    print(f"wrote {args.out}: {len(TOKEN.findall(Path(args.template).read_text(encoding='utf-8')))} tokens, "
          f"{len(set(missing))} missing, {markers} open AUSWERTUNG markers")
    if missing or (args.strict and markers):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
