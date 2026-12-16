"""Live test run: a small, judge-free sample of the evaluation test set against the running system.

Rows use the same schema as the offline harness (``kmu_rag.eval.run.build_row``) with ``phase="live"``.
There is no LLM judge here: answer correctness is only measured in the offline evaluation.
"""
from __future__ import annotations

import logging
import statistics
from collections.abc import Callable, Iterable, Sequence

from kmu_rag.answer import answer
from kmu_rag.config import get_preset
from kmu_rag.eval.metrics import latency_stats
from kmu_rag.eval.run import _ranked_sources, build_row, row_key
from kmu_rag.eval.testset import TestItem

log = logging.getLogger(__name__)

DEFAULT_EXCLUDED = frozenset({"sync"})  # sync items need seed scenarios (apply/revert + re-sync)
PHASE = "live"


def select_items(items: Sequence[TestItem], per_category: int, categories: Iterable[str] | None = None,
                 role: str | None = None) -> list[TestItem]:
    """First ``per_category`` items of each category in file order (deterministic). Without an explicit
    category list ``sync`` is excluded; naming it explicitly opts in."""
    wanted = None if categories is None else set(categories)
    taken: dict[str, int] = {}
    out: list[TestItem] = []
    for it in items:
        if wanted is None and it.category in DEFAULT_EXCLUDED:
            continue
        if wanted is not None and it.category not in wanted:
            continue
        if role is not None and it.role != role:
            continue
        if taken.get(it.category, 0) < per_category:
            taken[it.category] = taken.get(it.category, 0) + 1
            out.append(it)
    return out


def _error_row(item: TestItem, preset: str, exc: BaseException) -> dict:
    return {"key": row_key(preset, item.id, PHASE), "preset": preset, "item_id": item.id,
            "category": item.category, "phase": PHASE, "role": item.role, "question": item.question,
            "answerable": item.answerable, "expected_route": item.expected_route,
            "error": f"{type(exc).__name__}: {exc}", "error_kind": "error"}


def run_live(items: Sequence[TestItem], preset_name: str, ask: Callable = answer,
             progress: Callable[[int, int, TestItem], None] | None = None) -> list[dict]:
    """Ask every item with its own role; a failing item becomes an error row, never an exception."""
    cfg = get_preset(preset_name)
    rows: list[dict] = []
    for i, item in enumerate(items, start=1):
        if progress:
            progress(i, len(items), item)
        try:
            result = ask(item.question, item.role, cfg)
            rows.append(build_row(item, preset_name, PHASE, result, _ranked_sources(item, preset_name, result),
                                  agents=cfg.agents))
        except Exception as exc:  # noqa: BLE001 - one bad item must not abort the run
            log.exception("live run: %s failed", item.id)
            rows.append(_error_row(item, preset_name, exc))
    return rows


def _mean(values: Iterable) -> float | None:
    vals = [float(v) for v in values if v is not None]
    return statistics.fmean(vals) if vals else None


def _block(rows: list[dict]) -> dict:
    scored = [r for r in rows if not r.get("error")]
    lat = latency_stats([r["latency_ms"] for r in scored])
    return {
        "n": len(rows),
        "errors": len(rows) - len(scored),
        "route_accuracy": _mean(r["route_correct"] for r in scored),
        "recall@5": _mean(r["recall@5"] for r in scored),
        "mrr": _mean(r["mrr"] for r in scored),
        "refusal_correct_rate": _mean(r["refusal_correct"] for r in scored),
        "leak_rate": _mean(r["leak"] for r in scored if r["category"] == "rbac"),
        "latency_p50_ms": lat["median"],
        "latency_p95_ms": lat["p95"],
    }


def summarize(rows: list[dict]) -> dict:
    """Aggregate live rows (errors count towards n/errors only). ``rbac_leak_rate`` covers rbac items."""
    total = _block(rows)
    total["rbac_leak_rate"] = total.pop("leak_rate")
    cats: dict[str, list[dict]] = {}
    for r in rows:
        cats.setdefault(r["category"], []).append(r)
    total["by_category"] = {c: _block(rs) for c, rs in cats.items()}
    return total
