"""Information-retrieval metrics (binary relevance).

Ported from the legacy app/evaluation/metrics.py. Inputs are ranked id lists
(source ids or chunk ids) and the set of relevant ids.
"""

from __future__ import annotations

import math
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
