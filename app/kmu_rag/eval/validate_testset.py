"""Validate the evaluation test set against the data and fixtures.

Usage: PYTHONPATH=app uv run python -m kmu_rag.eval.validate_testset
Exit code 1 if any error.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

from kmu_rag.eval.testset import CATEGORY_MINIMUMS, DEFAULT_PATH, load_testset, validate
from kmu_rag.settings import get_settings

FACTS = Path("seed/fixtures/FACTS.md")
SCENARIOS = Path("seed/fixtures/scenarios")


def main() -> int:
    settings = get_settings()
    items = load_testset(DEFAULT_PATH)
    db = settings.data_dir / "structured" / "electronic_inc.db"
    with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as con:
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    scen_file = SCENARIOS / "scenarios.json"
    scenario_names = {s["name"] for s in json.loads(scen_file.read_text(encoding="utf-8"))} if scen_file.exists() else set()
    facts = FACTS.read_text(encoding="utf-8") if FACTS.exists() else ""
    errors = validate(items, data_dir=settings.data_dir, facts_text=facts, scenario_names=scenario_names, sql_tables=tables)
    counts = Counter(i.category for i in items)
    for cat, minimum in CATEGORY_MINIMUMS.items():
        print(f"{cat:13s} {counts[cat]:3d} (min {minimum})")
    print(f"total         {len(items):3d}")
    for e in errors:
        print(f"ERROR {e}")
    print("OK" if not errors else f"{len(errors)} error(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
