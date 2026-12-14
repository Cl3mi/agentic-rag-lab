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


def test_refusal_question_pins_s2_and_others_use_default():
    by_key = {d.key: d for d in demo.DEMO_QUESTIONS}
    assert by_key["refusal"].preset == "S2"
    assert all(d.preset is None for k, d in by_key.items() if k != "refusal")


def test_queue_question_with_preset_enables_expert_mode_and_sets_preset():
    state = {}
    demo.queue_question(state, next(d for d in demo.DEMO_QUESTIONS if d.key == "refusal"), default_preset="S1")
    assert state["expert_mode"] is True and state["preset"] == "S2"


def test_queue_question_without_preset_returns_to_default():
    state = {"expert_mode": True, "preset": "S2"}
    demo.queue_question(state, next(d for d in demo.DEMO_QUESTIONS if d.key == "pdf"), default_preset="S1")
    assert state["expert_mode"] is False and state["preset"] == "S1"


def test_queue_question_with_preset_equal_to_default_keeps_expert_mode_off():
    state = {}
    demo.queue_question(state, next(d for d in demo.DEMO_QUESTIONS if d.key == "refusal"), default_preset="S2")
    assert state["expert_mode"] is False and state["preset"] == "S2"
