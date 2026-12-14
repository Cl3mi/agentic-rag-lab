"""Generate synthetic question↔chunk pairs with the local LLM.

Usage: PYTHONPATH=app uv run python -m kmu_rag.finetune.generate_pairs [--index structure-base] [--limit N]
Resumable: chunks that already have pairs in var/finetune/pairs.jsonl are skipped.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from pathlib import Path

from langchain_core.documents import Document
from langchain_core.messages import HumanMessage, SystemMessage

from kmu_rag.finetune.pairs import Pair, append_jsonl, parse_questions, read_jsonl, split_by_document, write_jsonl
from kmu_rag.ingestion.store import get_store
from kmu_rag.llm import get_chat
from kmu_rag.settings import get_settings

MIN_CHARS = 120
SKIP_TYPES = {"csv", "sql"}  # tabular chunks make poor retrieval questions

SYSTEM = (
    "You write search questions for an internal company knowledge base. "
    "Given a PASSAGE, write exactly 3 questions an employee might type to find this passage: "
    "2 questions in German and 1 question in English. Each question must be answerable from the passage alone, "
    "must not quote it verbatim and must not mention 'the passage' or 'the text'. "
    'Respond only with JSON: {"questions": ["...", "...", "..."]}'
)


def eligible_docs(docs: list[Document]) -> list[Document]:
    return [
        d for d in docs
        if len(d.page_content) >= MIN_CHARS and d.metadata.get("source_type") not in SKIP_TYPES
    ]


def generate_for_docs(docs: list[Document], ask: Callable[[str], str], out_path: Path) -> int:
    """Ask the LLM for questions for every doc not yet in out_path. Returns number of new pairs."""
    done = {p.chunk_id for p in read_jsonl(out_path)}
    added = 0
    todo = [d for d in docs if d.metadata["chunk_id"] not in done]
    for i, doc in enumerate(todo, start=1):
        questions = parse_questions(ask(f"PASSAGE:\n{doc.page_content}"))
        pairs = [
            Pair(question=q, passage=doc.page_content, chunk_id=doc.metadata["chunk_id"], source_id=doc.metadata["source_id"])
            for q in questions
        ]
        append_jsonl(out_path, pairs)
        added += len(pairs)
        print(f"[{i}/{len(todo)}] {doc.metadata['chunk_id']}: {len(pairs)} questions")
    return added


def _ollama_ask() -> Callable[[str], str]:
    chat = get_chat(json_mode=True, temperature=0.7)

    def ask(prompt: str) -> str:
        try:
            return chat.invoke([SystemMessage(content=SYSTEM), HumanMessage(content=prompt)]).content
        except Exception as exc:  # network hiccup: skip this chunk, a re-run retries it
            print(f"  LLM error: {exc}")
            return ""

    return ask


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--index", default="structure-base")
    parser.add_argument("--limit", type=int, default=None, help="only the first N eligible chunks (smoke test)")
    parser.add_argument("--test-ratio", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    out_dir = get_settings().var_dir / "finetune"
    pairs_path = out_dir / "pairs.jsonl"
    store = get_store(args.index)
    if store.is_empty():
        raise SystemExit(f"Index {args.index} is empty — run: PYTHONPATH=app uv run python -m kmu_rag.ingestion.sync --index {args.index}")

    docs = eligible_docs(store.all_docs())
    if args.limit:
        docs = docs[: args.limit]
    added = generate_for_docs(docs, _ollama_ask(), pairs_path)

    pairs = read_jsonl(pairs_path)
    train, test = split_by_document(pairs, test_ratio=args.test_ratio, seed=args.seed)
    write_jsonl(out_dir / "train.jsonl", train)
    write_jsonl(out_dir / "test.jsonl", test)
    print(
        f"new pairs: {added}; total: {len(pairs)}; train: {len(train)} "
        f"({len({p.source_id for p in train})} docs); test: {len(test)} ({len({p.source_id for p in test})} docs)"
    )


if __name__ == "__main__":
    main()
