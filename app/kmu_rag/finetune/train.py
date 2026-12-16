"""Fine-tune the e5 embedding model with MultipleNegativesRankingLoss.

Usage: PYTHONPATH=app uv run python -m kmu_rag.finetune.train [--epochs 3] [--batch-size 16] [--loss mnrl|cached]
Free the GPU first: docker compose exec ollama ollama stop llama3.2:3b
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import torch
from datasets import Dataset
from sentence_transformers import SentenceTransformer, SentenceTransformerTrainer, SentenceTransformerTrainingArguments
from sentence_transformers.losses import CachedMultipleNegativesRankingLoss, MultipleNegativesRankingLoss
from sentence_transformers.training_args import BatchSamplers

from kmu_rag.finetune.pairs import read_jsonl
from kmu_rag.settings import get_settings


def build_dataset(train_path: Path) -> Dataset:
    pairs = read_jsonl(train_path)
    if not pairs:
        raise SystemExit(f"No training pairs in {train_path} — run kmu_rag.finetune.generate_pairs first")
    return Dataset.from_dict({
        "anchor": [f"query: {p.question}" for p in pairs],
        "positive": [f"passage: {p.passage}" for p in pairs],
    })


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--lr", type=float, default=2e-5)
    parser.add_argument("--max-seq-length", type=int, default=256)
    parser.add_argument("--loss", choices=["mnrl", "cached"], default="mnrl",
                        help="cached = CachedMNRL (same effective batch, far less VRAM) — use on CUDA OOM")
    args = parser.parse_args()

    settings = get_settings()
    out_dir = Path(settings.embed_model_finetuned)
    work_dir = settings.var_dir / "finetune"
    dataset = build_dataset(work_dir / "train.jsonl")

    cuda = torch.cuda.is_available()
    print(f"pairs: {len(dataset)}; device: {'cuda' if cuda else 'cpu'}; base: {settings.embed_model_base}")
    model = SentenceTransformer(settings.embed_model_base, device="cuda" if cuda else "cpu")
    model.max_seq_length = args.max_seq_length

    loss = (
        CachedMultipleNegativesRankingLoss(model, mini_batch_size=4)
        if args.loss == "cached"
        else MultipleNegativesRankingLoss(model)
    )
    training_args = SentenceTransformerTrainingArguments(
        output_dir=str(work_dir / "checkpoints"),
        num_train_epochs=args.epochs,
        per_device_train_batch_size=args.batch_size,
        learning_rate=args.lr,
        warmup_ratio=0.1,
        fp16=cuda,
        batch_sampler=BatchSamplers.NO_DUPLICATES,  # duplicate passages in a batch would be false negatives
        save_strategy="no",
        logging_steps=10,
        report_to="none",
        seed=42,
    )
    started = time.time()
    SentenceTransformerTrainer(model=model, args=training_args, train_dataset=dataset, loss=loss).train()
    out_dir.mkdir(parents=True, exist_ok=True)
    model.save(str(out_dir))
    info = {
        "base_model": settings.embed_model_base,
        "pairs": len(dataset),
        "epochs": args.epochs,
        "batch_size": args.batch_size,
        "loss": args.loss,
        "lr": args.lr,
        "max_seq_length": args.max_seq_length,
        "device": "cuda" if cuda else "cpu",
        "train_seconds": round(time.time() - started, 1),
    }
    (out_dir / "training_info.json").write_text(json.dumps(info, indent=2))
    print(f"saved fine-tuned model to {out_dir}: {info}")


if __name__ == "__main__":
    main()
