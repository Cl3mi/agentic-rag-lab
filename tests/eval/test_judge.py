from kmu_rag.eval.judge import JUDGE_CONTEXT_CHARS, Verdict, aggregate, build_prompt, judge, parse_verdict

GOOD = '{"answerable_from_context": true, "correctness": 5, "groundedness": 4, "hallucination": false}'


def test_build_prompt_fills_fields_and_truncates_context():
    p = build_prompt("Q?", "REF", "C" * (JUDGE_CONTEXT_CHARS + 500), "ANS")
    assert "QUESTION: Q?" in p and "REFERENCE ANSWER:\nREF" in p and "ANSWER:\nANS" in p
    assert "C" * (JUDGE_CONTEXT_CHARS + 1) not in p
    assert '"correctness": <1-5>' in p


def test_parse_verdict_valid_and_embedded():
    assert parse_verdict(GOOD) == {"answerable_from_context": True, "correctness": 5, "groundedness": 4, "hallucination": False}
    assert parse_verdict("Here:\n" + GOOD + "\nthanks")["correctness"] == 5


def test_parse_verdict_rejects_invalid():
    assert parse_verdict("nonsense") is None
    assert parse_verdict('{"correctness": 9, "groundedness": 4, "hallucination": false, "answerable_from_context": true}') is None
    assert parse_verdict('{"correctness": 3}') is None


def test_parse_verdict_accepts_string_booleans_and_numbers():
    raw = '{"answerable_from_context": "false", "correctness": "2", "groundedness": 5.0, "hallucination": "true"}'
    assert parse_verdict(raw) == {"answerable_from_context": False, "correctness": 2, "groundedness": 5, "hallucination": True}


def test_aggregate_median_and_majority():
    v = aggregate([
        {"answerable_from_context": True, "correctness": 5, "groundedness": 5, "hallucination": False},
        {"answerable_from_context": True, "correctness": 2, "groundedness": 4, "hallucination": True},
        {"answerable_from_context": False, "correctness": 4, "groundedness": 3, "hallucination": False},
    ])
    assert v == Verdict(correctness=4, groundedness=4, hallucination=False, answerable_from_context=True, runs=3)
    assert aggregate([]) is None


def test_judge_retries_invalid_runs_once():
    # run 1: junk → retry GOOD; run 2: GOOD; run 3: junk → retry junk (dropped)
    responses = iter(["junk", GOOD, GOOD, "junk", "junk"])
    v = judge("Q", "R", "C", "A", runs=3, ask=lambda prompt: next(responses))
    assert v is not None and v.runs == 2 and v.correctness == 5


def test_judge_returns_none_when_all_invalid():
    assert judge("Q", "R", "C", "A", runs=2, ask=lambda p: "junk") is None
