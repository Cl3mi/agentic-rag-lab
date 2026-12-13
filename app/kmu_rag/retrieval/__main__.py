"""Debug CLI: uv run python -m kmu_rag.retrieval "<frage>" --preset R3 --role user"""
from __future__ import annotations

import argparse

from kmu_rag.config import FinetunedModelMissing, get_preset
from kmu_rag.retrieval import retrieve
from kmu_rag.types import ROLES


def main() -> None:
    parser = argparse.ArgumentParser(description="Show top-k retrieval results for a question")
    parser.add_argument("question")
    parser.add_argument("--preset", default="R3")
    parser.add_argument("--role", default="user", choices=ROLES)
    args = parser.parse_args()

    try:
        config = get_preset(args.preset)
        docs = retrieve(args.question, args.role, config)
    except (ValueError, FinetunedModelMissing) as exc:  # unknown preset / missing fine-tuned model
        parser.error(str(exc))
    print(f"Preset {config.name} ({config.index_key()}, {config.retrieval}, "
          f"rerank={config.rerank}) role={args.role}: {len(docs)} results")
    for i, doc in enumerate(docs, start=1):
        md = doc.metadata
        snippet = " ".join(doc.page_content.split())[:160]
        print(f"[{i}] {md.get('score', 0):.4f} {md['chunk_id']} roles={md['access_roles']}")
        print(f"    {snippet}")


if __name__ == "__main__":
    main()
