"""Held-out retrieval metrics: base vs fine-tuned embedding model.

Queries: var/finetune/test.jsonl (documents never seen in training).
Corpus: all chunks of the structure index (embedded once per model).
Usage: PYTHONPATH=app uv run python -m kmu_rag.finetune.evaluate
Writes results/finetune/metrics.json.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from kmu_rag.eval.metrics import dedupe, recall_at_k, reciprocal_rank
from kmu_rag.finetune.pairs import read_jsonl
from kmu_rag.ingestion.embeddings import get_embedder
from kmu_rag.ingestion.store import get_store
from kmu_rag.settings import get_settings


def _source(chunk_id: str) -> str:
    return chunk_id.rsplit("#", 1)[0]


def rank_corpus(queries: np.ndarray, corpus: np.ndarray, corpus_ids: list[str], top_k: int = 20) -> list[list[str]]:
    q = queries / np.linalg.norm(queries, axis=1, keepdims=True)
    c = corpus / np.linalg.norm(corpus, axis=1, keepdims=True)
    sims = q @ c.T
    order = np.argsort(-sims, axis=1)[:, :top_k]
    return [[corpus_ids[j] for j in row] for row in order]


def score_rankings(ranked: list[list[str]], gold_chunks: list[str]) -> dict[str, float]:
    n = len(ranked)
    m: dict[str, float] = {"n": n}
    for level in ("chunk", "source"):
        r1 = r5 = mrr = 0.0
        for ids, gold in zip(ranked, gold_chunks, strict=True):
            if level == "source":
                ids, gold = dedupe(_source(i) for i in ids), _source(gold)
            rel = {gold}
            r1 += recall_at_k(ids, rel, 1)
            r5 += recall_at_k(ids, rel, 5)
            mrr += reciprocal_rank(ids, rel)
        m[f"{level}_recall@1"] = round(r1 / n, 4) if n else 0.0
        m[f"{level}_recall@5"] = round(r5 / n, 4) if n else 0.0
        m[f"{level}_mrr"] = round(mrr / n, 4) if n else 0.0
    return m


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--index", default="structure-base", help="chunk corpus to search")
    parser.add_argument("--out", default="results/finetune/metrics.json")
    args = parser.parse_args()

    settings = get_settings()
    test = read_jsonl(settings.var_dir / "finetune" / "test.jsonl")
    if not test:
        raise SystemExit("No test pairs — run kmu_rag.finetune.generate_pairs first")
    if not Path(settings.embed_model_finetuned).exists():
        raise SystemExit(f"{settings.embed_model_finetuned} missing — run kmu_rag.finetune.train first")

    docs = get_store(args.index).all_docs()
    corpus_ids = [d.metadata["chunk_id"] for d in docs]
    texts = [d.page_content for d in docs]
    results: dict[str, dict] = {}
    for kind in ("base", "finetuned"):
        emb = get_embedder(kind)
        corpus = np.array(emb.embed_documents(texts))
        queries = np.array([emb.embed_query(p.question) for p in test])
        results[kind] = score_rankings(rank_corpus(queries, corpus, corpus_ids), [p.chunk_id for p in test])
        print(kind, results[kind])

    payload = {
        "test_pairs": len(test),
        "test_documents": sorted({p.source_id for p in test}),
        "corpus_chunks": len(docs),
        "models": {"base": settings.embed_model_base, "finetuned": settings.embed_model_finetuned},
        "metrics": results,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
