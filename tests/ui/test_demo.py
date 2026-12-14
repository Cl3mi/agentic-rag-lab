from kmu_rag.ui import demo


def test_catalogue_is_complete_and_wellformed():
    keys = [d.key for d in demo.DEMO_QUESTIONS]
    assert keys == ["pdf", "mail", "chat", "data", "manager-data", "web", "refusal"]
    for d in demo.DEMO_QUESTIONS:
        assert d.role in ("user", "manager") and d.question.strip() and d.label.strip()
        assert d.expected_route in ("internal", "data", "web", "none")


def test_queue_sets_role_and_question():
    state = {}
    demo.queue_question(state, demo.DEMO_QUESTIONS[4])
    assert state["role"] == "manager"
    assert state["queued_question"] == demo.DEMO_QUESTIONS[4].question


def test_take_queued_question_pops_once():
    state = {"queued_question": "x"}
    assert demo.take_queued_question(state) == "x"
    assert demo.take_queued_question(state) is None
