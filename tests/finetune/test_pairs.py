from kmu_rag.finetune.pairs import Pair, parse_questions, read_jsonl, split_by_document, write_jsonl


def _pairs(n_docs: int, per_doc: int = 3) -> list[Pair]:
    return [
        Pair(question=f"q{d}-{i}?", passage=f"passage {d}", chunk_id=f"file:d{d}.pdf#{i}", source_id=f"file:d{d}.pdf")
        for d in range(n_docs)
        for i in range(per_doc)
    ]


def test_parse_questions_dict_form():
    raw = '{"questions": ["Wie viele Urlaubstage gibt es?", "How many sick days are granted?"]}'
    assert parse_questions(raw) == ["Wie viele Urlaubstage gibt es?", "How many sick days are granted?"]


def test_parse_questions_list_form_and_limit():
    raw = '["Frage eins ist hier?", "Frage zwei ist hier?", "Frage drei ist hier?", "Frage vier ist hier?"]'
    assert len(parse_questions(raw)) == 3


def test_parse_questions_json_embedded_in_prose():
    raw = 'Sure! Here you go:\n{"questions": ["Was ist die Mission von Electric Inc?"]}\nHope this helps.'
    assert parse_questions(raw) == ["Was ist die Mission von Electric Inc?"]


def test_parse_questions_falls_back_to_question_lines():
    raw = "1. Wer ist für IT-Support zuständig?\n2) What is the helpdesk extension?\nnot a question"
    assert parse_questions(raw) == ["Wer ist für IT-Support zuständig?", "What is the helpdesk extension?"]


def test_parse_questions_garbage_returns_empty():
    assert parse_questions("") == []
    assert parse_questions("{not json at all") == []
    assert parse_questions('{"questions": [1, null, "x?"]}') == []  # too short / not strings


def test_parse_questions_dedupes():
    raw = '{"questions": ["Wie lange gilt das NDA?", "wie lange gilt das NDA?"]}'
    assert parse_questions(raw) == ["Wie lange gilt das NDA?"]


def test_split_never_leaks_a_document():
    pairs = _pairs(10)
    train, test = split_by_document(pairs, test_ratio=0.2, seed=42)
    train_docs = {p.source_id for p in train}
    test_docs = {p.source_id for p in test}
    assert train_docs.isdisjoint(test_docs)
    assert len(train) + len(test) == len(pairs)
    assert len(test_docs) == 2


def test_split_is_deterministic_and_keeps_one_test_doc():
    pairs = _pairs(3)
    a = split_by_document(pairs, test_ratio=0.2, seed=7)
    b = split_by_document(list(reversed(pairs)), test_ratio=0.2, seed=7)
    assert {p.source_id for p in a[1]} == {p.source_id for p in b[1]}
    assert len({p.source_id for p in a[1]}) == 1


def test_jsonl_roundtrip(tmp_path):
    path = tmp_path / "p.jsonl"
    pairs = _pairs(2, 1)
    write_jsonl(path, pairs)
    assert read_jsonl(path) == pairs
    assert read_jsonl(tmp_path / "missing.jsonl") == []
