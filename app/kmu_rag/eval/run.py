"""Evaluation runner.

Usage:
  PYTHONPATH=app uv run python -m kmu_rag.eval.run [--presets R0,R1,...] [--categories pdf,data]
      [--limit N] [--out results/<ts>] [--skip-judge] [--judge-only] [--judge-model qwen2.5:7b]
      [--no-sync-items] [--no-reset]

Host runs: VAR_DIR (default var) selects the index dir, OLLAMA_URL the Ollama (compose Ollama is :11435,
ollama-dev :11434). Smoke run without scenarios/judge:
  PYTHONPATH=app:. uv run python -m kmu_rag.eval.run --presets R0 --categories pdf --limit 2 \
      --skip-judge --no-sync-items --out results/smoke

Pass 1 (generation, llama3.2:3b): every preset × item → rows.jsonl.
  Sync items: phase "before"; then `seed.scenarios apply <name>` + re-sync; phase "after"; then `revert` + re-sync.
`--no-sync-items` skips the scenario phases (apply/revert + re-sync + "after" rows); "before" rows still run.
Rows of presets whose fine-tuned model is missing are marked (error_kind=finetuned_missing), not fatal, and are
retried on the next run. Rows carry `fallback_from` (set when S1/S2 ran on base embeddings).
Pass 2 (judge; model via --judge-model / JUDGE_MODEL, default qwen2.5:7b): every row without a verdict → judgments.jsonl.
Finally builds the report (summary.csv, tables.md, charts/). Re-running with the same --out resumes.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
import traceback
from datetime import datetime
from pathlib import Path

from kmu_rag.answer import answer
from kmu_rag.config import PRESETS, FinetunedModelMissing, ensure_embedding_available, get_preset
from kmu_rag.eval import report
from kmu_rag.eval.judge import judge
from kmu_rag.eval.metrics import dedupe, detect_leak, is_refusal, retrieval_scores
from kmu_rag.eval.testset import TestItem, load_testset
from kmu_rag.ingestion.store import get_store
from kmu_rag.ingestion.sync import sync_all_indexes, sync_index
from kmu_rag.retrieval import retrieve
from kmu_rag.types import AnswerResult

ALL_PRESETS = ["R0", "R1", "R2", "R3", "R4", "S0", "S1", "S2"]


def row_key(preset: str, item_id: str, phase: str) -> str:
    return f"{preset}|{item_id}|{phase}"


def load_keys(path: Path) -> set[str]:
    if not path.exists():
        return set()
    with path.open(encoding="utf-8") as f:
        return {json.loads(line)["key"] for line in f if line.strip()}


def load_done_keys(path: Path) -> set[str]:
    """Keys to skip on resume: everything except rows that failed on a missing fine-tuned model."""
    if not path.exists():
        return set()
    with path.open(encoding="utf-8") as f:
        records = [json.loads(line) for line in f if line.strip()]
    return {r["key"] for r in records if r.get("error_kind") != "finetuned_missing"}


def _append(path: Path, record: dict) -> None:
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def extract_context(result: AnswerResult) -> str:
    for step in reversed(result.steps):
        if step.name == "generate" and step.data.get("context"):
            return str(step.data["context"])
    return "\n\n".join(f"[{s.index}] {s.title}: {s.snippet}" for s in result.sources)


def build_row(item: TestItem, preset: str, phase: str, result: AnswerResult, ranked_source_ids: list[str], agents: bool) -> dict:
    sources = [
        {"source_id": s.source_id, "type": s.type, "access_roles": list(s.access_roles), "score": s.score}
        for s in result.sources
    ]
    scores = retrieval_scores(ranked_source_ids, item.expected_sources) if phase != "before" else None
    refused = is_refusal(result.answer, result.gave_up)
    return {
        "key": row_key(preset, item.id, phase),
        "preset": preset,
        "item_id": item.id,
        "category": item.category,
        "phase": phase,
        "role": item.role,
        "question": item.question,
        "reference_answer": item.reference_answer_after if phase == "after" else item.reference_answer,
        "answerable": item.answerable,
        "expected_route": item.expected_route,
        "route": result.route,
        "route_reason": result.route_reason,
        "route_correct": (result.route == item.expected_route) if agents else None,
        "answer": result.answer,
        "sources": sources,
        "ranked_source_ids": ranked_source_ids,
        "recall@5": scores["recall@5"] if scores else None,
        "mrr": scores["mrr"] if scores else None,
        "ndcg@5": scores["ndcg@5"] if scores else None,
        "runs": result.runs,
        "gave_up": result.gave_up,
        "refused": refused,
        "refusal_correct": refused == (not item.answerable),
        "leak": detect_leak(item.role, sources, result.answer, item.forbidden_keywords),
        "latency_ms": result.latency_ms,
        "fallback_from": result.fallback_from,
        "steps": [{"name": s.name, "detail": s.detail, "ms": s.ms} for s in result.steps],
        "context": extract_context(result),
        "error": None,
    }


def _ranked_sources(item: TestItem, preset: str, result: AnswerResult) -> list[str]:
    """R presets: rank from retrieve() (true retrieval quality); S presets: the answer's sources."""
    if preset.startswith("R"):
        docs = retrieve(item.question, item.role, get_preset(preset))
        return dedupe(d.metadata["source_id"] for d in docs)
    return dedupe(s.source_id for s in result.sources)


def run_generation(items: list[TestItem], presets: list[str], rows_path: Path, phase_for) -> None:
    done = load_done_keys(rows_path)
    for preset in presets:
        cfg = get_preset(preset)
        for item in items:
            phase = phase_for(item)
            key = row_key(preset, item.id, phase)
            if key in done:
                continue
            started = time.time()
            try:
                result = answer(item.question, item.role, cfg)
                row = build_row(item, preset, phase, result, _ranked_sources(item, preset, result), agents=cfg.agents)
            except FinetunedModelMissing as exc:
                row = {"key": key, "preset": preset, "item_id": item.id, "category": item.category, "phase": phase,
                       "error": f"FinetunedModelMissing: {exc}", "error_kind": "finetuned_missing"}
            except Exception as exc:
                traceback.print_exc()
                row = {"key": key, "preset": preset, "item_id": item.id, "category": item.category, "phase": phase,
                       "error": f"{type(exc).__name__}: {exc}", "error_kind": "error"}
            _append(rows_path, row)
            print(f"[{preset}] {item.id} ({phase}) {time.time() - started:.1f}s"
                  + (f" ERROR {row['error']}" if row.get("error") else f" route={row['route']}"))


def _scenario(action: str, name: str) -> None:
    cmd = ["uv", "run", "python", "-m", "seed.scenarios", action, name]
    print("$", " ".join(cmd))
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, ["app", ".", os.environ.get("PYTHONPATH", "")]))}
    subprocess.run(cmd, check=True, env=env)


def usable_presets(presets: list[str]) -> list[str]:
    """Presets whose embedding model is available (others would raise FinetunedModelMissing)."""
    ok = []
    for p in presets:
        try:
            ensure_embedding_available(get_preset(p))
            ok.append(p)
        except FinetunedModelMissing:
            pass
    return ok


def _resync(presets: list[str]) -> None:
    keys = sorted({get_preset(p).index_key() for p in usable_presets(presets)})
    for rep in sync_all_indexes(keys):
        print(f"synced {rep.index_key}: +{len(rep.added)} ~{len(rep.updated)} -{len(rep.removed)} ({rep.chunks} chunks)")


def ensure_indexes(presets: list[str]) -> None:
    for key in sorted({get_preset(p).index_key() for p in usable_presets(presets)}):
        if get_store(key).is_empty():
            print(f"index {key} empty → syncing")
            sync_index(key)


def run_judge(rows_path: Path, judgments_path: Path, model: str | None = None) -> None:
    done = load_keys(judgments_path)
    with rows_path.open(encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    todo = [r for r in rows if not r.get("error") and r["key"] not in done]
    for i, r in enumerate(todo, start=1):
        if r.get("refused") and r.get("answerable"):
            # a refusal on an answerable item is wrong by definition; the 7B judge scored such rows 5/5
            # when the context was empty, so this is decided deterministically instead of by the LLM
            record = {"key": r["key"], "correctness": 1, "groundedness": 5, "hallucination": False,
                      "answerable_from_context": False, "runs": 0, "override": "refusal_on_answerable"}
        else:
            v = judge(r["question"], r["reference_answer"], r["context"], r["answer"], model=model)
            record = {"key": r["key"], **(v.__dict__ if v else {"error": "no valid verdict"})}
        _append(judgments_path, record)
        print(f"judge [{i}/{len(todo)}] {r['key']}: {record}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--presets", default=",".join(ALL_PRESETS))
    parser.add_argument("--categories", default=None)
    parser.add_argument("--limit", type=int, default=None, help="first N items per category (smoke test)")
    parser.add_argument("--out", default=None)
    parser.add_argument("--skip-judge", action="store_true")
    parser.add_argument("--judge-only", action="store_true")
    parser.add_argument("--judge-model", default=None, help="Ollama judge model (default: JUDGE_MODEL / qwen2.5:7b)")
    parser.add_argument("--no-sync-items", "--no-scenarios", dest="no_sync_items", action="store_true",
                        help="skip scenario apply/revert + re-sync + 'after' rows")
    parser.add_argument("--no-reset", action="store_true")
    args = parser.parse_args()

    presets = [p.strip() for p in args.presets.split(",") if p.strip()]
    unknown = [p for p in presets if p not in PRESETS]
    if unknown:
        raise SystemExit(f"unknown presets: {unknown}")
    out = Path(args.out or f"results/{datetime.now():%Y%m%d-%H%M}")
    out.mkdir(parents=True, exist_ok=True)
    rows_path, judgments_path = out / "rows.jsonl", out / "judgments.jsonl"

    items = load_testset()
    if args.categories:
        cats = set(args.categories.split(","))
        items = [i for i in items if i.category in cats]
    if args.limit:
        per_cat: dict[str, int] = {}
        limited = []
        for i in items:
            per_cat[i.category] = per_cat.get(i.category, 0) + 1
            if per_cat[i.category] <= args.limit:
                limited.append(i)
        items = limited
    (out / "run_config.json").write_text(json.dumps(
        {"presets": presets, "items": [i.id for i in items], "judge_model": args.judge_model,
         "no_sync_items": args.no_sync_items, "started": datetime.now().isoformat()}, indent=2))

    if not args.judge_only:
        ensure_indexes(presets)
        sync_items = [i for i in items if i.category == "sync"]
        run_generation(items, presets, rows_path, lambda i: "before" if i.category == "sync" else "main")
        if sync_items and not args.no_sync_items:
            done = load_done_keys(rows_path)
            missing = [p for p in usable_presets(presets) for i in sync_items if row_key(p, i.id, "after") not in done]
            if missing:
                names = sorted({i.scenario for i in sync_items})
                for name in names:
                    _scenario("apply", name)
                _resync(presets)
                run_generation(sync_items, presets, rows_path, lambda i: "after")
                if not args.no_reset:
                    for name in names:
                        _scenario("revert", name)
                    _resync(presets)

    if not args.skip_judge:
        run_judge(rows_path, judgments_path, args.judge_model)
    report.build(out)
    print(f"results in {out}")


if __name__ == "__main__":
    main()
