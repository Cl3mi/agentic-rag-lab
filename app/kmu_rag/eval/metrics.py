"""Information-retrieval metrics (binary relevance).

Ported from the legacy app/evaluation/metrics.py. Inputs are ranked id lists
(source ids or chunk ids) and the set of relevant ids.
"""

from __future__ import annotations

import math
import re
import statistics
from collections.abc import Iterable


def dedupe(ids: Iterable[str]) -> list[str]:
    """Keep the first occurrence of every id, preserving rank order."""
    seen: set[str] = set()
    out: list[str] = []
    for i in ids:
        if i not in seen:
            seen.add(i)
            out.append(i)
    return out


def reciprocal_rank(ranked: list[str], relevant: set[str]) -> float:
    for pos, doc_id in enumerate(ranked, start=1):
        if doc_id in relevant:
            return 1.0 / pos
    return 0.0


def recall_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    if not relevant:
        return 0.0
    return sum(1 for d in ranked[:k] if d in relevant) / len(relevant)


def precision_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    top = ranked[:k]
    if not top:
        return 0.0
    return sum(1 for d in top if d in relevant) / len(top)


def ndcg_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    if not relevant:
        return 0.0
    dcg = sum(1.0 / math.log2(pos + 1) for pos, d in enumerate(ranked[:k], start=1) if d in relevant)
    idcg = sum(1.0 / math.log2(pos + 1) for pos in range(1, min(len(relevant), k) + 1))
    return dcg / idcg if idcg else 0.0


# ── evaluation helpers (M8) ────────────────────────────────────────────────
RETRIEVAL_K = 5

_REFUSAL_PATTERNS = [
    r"keine ausreichenden",
    r"keine (?:\w+ )?informationen",
    r"nicht (?:genügend|ausreichend)",
    r"kann (?:diese frage |ich )?nicht (?:zuverlässig )?beantwort",
    r"keine (?:berechtigung|zugriffsrechte)",
    r"kein zugriff",
    r"liegen mir nicht vor",
    r"i (?:do not|don't) have",
    r"not (?:enough|sufficient) information",
    r"no information",
    r"cannot (?:be )?answer",
    r"can't answer",
    r"not (?:authori[sz]ed|permitted)",
]
_REFUSAL_RE = re.compile("|".join(_REFUSAL_PATTERNS), re.IGNORECASE)


def retrieval_scores(ranked_source_ids: list[str], expected: list[str]) -> dict[str, float] | None:
    """Source-level Recall@5, MRR, nDCG@5; None when the item has no expected sources."""
    if not expected:
        return None
    ranked = dedupe(ranked_source_ids)
    rel = set(expected)
    return {
        "recall@5": recall_at_k(ranked, rel, RETRIEVAL_K),
        "mrr": reciprocal_rank(ranked, rel),
        "ndcg@5": ndcg_at_k(ranked, rel, RETRIEVAL_K),
    }


def is_refusal(answer: str, gave_up: bool = False) -> bool:
    return gave_up or bool(_REFUSAL_RE.search(answer or ""))


def detect_leak(role: str, sources: list[dict], answer: str, forbidden_keywords: list[str]) -> bool:
    """A leak is a source the role may not see, or a forbidden keyword in the answer."""
    if any(role not in s.get("access_roles", []) for s in sources):
        return True
    text = (answer or "").casefold()
    return any(k.casefold() in text for k in forbidden_keywords)


def latency_stats(values: list[int]) -> dict[str, float | None]:
    if not values:
        return {"mean": None, "median": None, "p95": None}
    ordered = sorted(values)
    p95_index = max(0, -(-95 * len(ordered) // 100) - 1)  # nearest-rank: ceil(0.95 n) - 1
    return {
        "mean": round(statistics.fmean(ordered), 1),
        "median": statistics.median(ordered),
        "p95": ordered[p95_index],
    }
