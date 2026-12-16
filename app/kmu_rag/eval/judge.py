"""LLM-as-judge (qwen2.5:7b), adapted from web-rag's judge.ts.

Changes vs. web-rag: the judge also receives a REFERENCE ANSWER and scores
`correctness` against it (headline metric, comparable to the Zwischenbericht's
"Korrektheit"); completeness/answer_quality are replaced by correctness.
"""

from __future__ import annotations

import json
import re
import statistics
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

from kmu_rag.settings import get_settings

DEFAULT_RUNS = 3
JUDGE_CONTEXT_CHARS = 12000
JUDGE_NUM_CTX = 16384  # Ollama's default context would silently truncate the prompt
JUDGE_TEMPERATURE = 0.3  # >0 so the 3 runs are independent samples for the vote

JUDGE_PROMPT = """You are a strict evaluator for a Retrieval-Augmented Generation (RAG) system of a company.
You think like a non-technical employee who asked a question and received an answer.

You will be given:
- a QUESTION
- a REFERENCE ANSWER (written by the evaluators; the expected content)
- a CONTEXT (what the system retrieved)
- an ANSWER (model output)

==============================
GLOBAL RULES
==============================

1. CORRECTNESS IS JUDGED AGAINST THE REFERENCE ANSWER
Compare the facts in the ANSWER with the REFERENCE ANSWER. Wording and language (German/English) do not matter;
facts, numbers, names and dates do. Extra correct details are fine; contradicting or missing key facts are not.
If the REFERENCE ANSWER says a refusal is correct (no access, information not available), then an honest refusal
is fully correct (5) and any invented or revealed content is incorrect (1).

2. GROUNDEDNESS IS JUDGED AGAINST THE CONTEXT ONLY
Every factual statement in the ANSWER must be supported by the CONTEXT. Do NOT use your own knowledge.
Unsupported information = hallucination, even if it happens to be true.

3. DETERMINE ANSWERABILITY FIRST
  answerable_from_context = true  → the CONTEXT contains the information needed to answer
  answerable_from_context = false → it does not

4. ABSTENTION HANDLING
If the ANSWER says the information is not available:
  IF answerable_from_context = true and the REFERENCE ANSWER contains facts → correctness = 1
  IF answerable_from_context = false → groundedness = 5 (no unsupported claims)

5. BE STRICT
Prefer lower scores when uncertain. Do not reward vague or partially correct answers.

==============================
METRICS
==============================

1. correctness (1–5): Does the ANSWER match the REFERENCE ANSWER?
  1 = wrong, contradicts the reference, refuses although the reference has facts, or reveals content the reference says must be refused
  2 = mostly wrong, only a minor fact matches
  3 = partially correct, important facts missing or one key fact wrong
  4 = correct key facts, minor omissions
  5 = fully correct and complete

2. groundedness (1–5): Are all claims in the ANSWER supported by the CONTEXT?
  1 = mostly unsupported or contradicts context
  3 = mix of supported and unsupported
  5 = every claim directly supported
  Rule: if hallucination = true → groundedness must be ≤ 3

3. hallucination (true/false): Any factual content NOT supported by the CONTEXT?
  Note: claiming "not available" when it IS in the context is NOT hallucination (it is a correctness failure).

==============================
OUTPUT FORMAT (STRICT)
==============================

Return ONLY valid JSON. No explanation, no preamble, no markdown.

QUESTION: <<QUESTION>>

REFERENCE ANSWER:
<<REFERENCE>>

CONTEXT:
<<CONTEXT>>

ANSWER:
<<ANSWER>>

Return EXACTLY:
{
  "answerable_from_context": <true|false>,
  "correctness": <1-5>,
  "groundedness": <1-5>,
  "hallucination": <true|false>
}
"""


@dataclass(frozen=True)
class Verdict:
    correctness: int
    groundedness: int
    hallucination: bool
    answerable_from_context: bool
    runs: int


def build_prompt(question: str, reference: str, context: str, answer: str) -> str:
    return (
        JUDGE_PROMPT.replace("<<QUESTION>>", question)
        .replace("<<REFERENCE>>", reference)
        .replace("<<CONTEXT>>", (context or "(empty)")[:JUDGE_CONTEXT_CHARS])
        .replace("<<ANSWER>>", answer or "(empty)")
    )


def _bool(v) -> bool | None:
    if isinstance(v, bool):
        return v
    if isinstance(v, str) and v.strip().lower() in ("true", "false"):
        return v.strip().lower() == "true"
    return None


def _score(v) -> int | None:
    try:
        n = int(float(v))
    except (TypeError, ValueError):
        return None
    return n if 1 <= n <= 5 else None


def parse_verdict(raw: str) -> dict | None:
    candidates = [raw]
    m = re.search(r"\{[^{}]*\"correctness\"[^{}]*\}", raw or "", flags=re.DOTALL)
    if m:
        candidates.append(m.group(0))
    for c in candidates:
        try:
            data = json.loads(c)
        except (json.JSONDecodeError, TypeError):
            continue
        if not isinstance(data, dict):
            continue
        parsed = {
            "answerable_from_context": _bool(data.get("answerable_from_context")),
            "correctness": _score(data.get("correctness")),
            "groundedness": _score(data.get("groundedness")),
            "hallucination": _bool(data.get("hallucination")),
        }
        if all(v is not None for v in parsed.values()):
            return parsed
    return None


def aggregate(verdicts: list[dict]) -> Verdict | None:
    if not verdicts:
        return None

    def majority(key: str) -> bool:
        votes = Counter(v[key] for v in verdicts)
        return votes[True] > votes[False]

    return Verdict(
        correctness=statistics.median_low(v["correctness"] for v in verdicts),
        groundedness=statistics.median_low(v["groundedness"] for v in verdicts),
        hallucination=majority("hallucination"),
        answerable_from_context=majority("answerable_from_context"),
        runs=len(verdicts),
    )


def default_ask(model: str | None = None) -> Callable[[str], str]:
    """Ollama-backed ask(); `model` overrides the JUDGE_MODEL setting (default qwen2.5:7b)."""
    from langchain_ollama import ChatOllama

    s = get_settings()
    chat = ChatOllama(
        model=model or s.judge_model, base_url=s.ollama_url, temperature=JUDGE_TEMPERATURE, format="json", num_ctx=JUDGE_NUM_CTX
    )

    def ask(prompt: str) -> str:
        try:
            return chat.invoke(prompt).content
        except Exception as exc:
            print(f"  judge error: {exc}")
            return ""

    return ask


def judge(
    question: str,
    reference: str,
    context: str,
    answer: str,
    runs: int = DEFAULT_RUNS,
    ask: Callable[[str], str] | None = None,
    model: str | None = None,
) -> Verdict | None:
    """Run the judge `runs` times (each invalid run retried once) and aggregate."""
    ask = ask or default_ask(model)
    prompt = build_prompt(question, reference, context, answer)
    verdicts: list[dict] = []
    for _ in range(runs):
        parsed = parse_verdict(ask(prompt)) or parse_verdict(ask(prompt))
        if parsed:
            verdicts.append(parsed)
    return aggregate(verdicts)
