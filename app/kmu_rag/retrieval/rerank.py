"""Cross-encoder re-ranking (implemented in M4 Task 5)."""
_reranker = None


def set_reranker(reranker) -> None:
    global _reranker
    _reranker = reranker
