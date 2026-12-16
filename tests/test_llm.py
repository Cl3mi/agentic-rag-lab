from kmu_rag import llm
from tests.fakes import FakeChat


def test_invoke_json_parses_plain_json():
    chat = FakeChat(['{"relevant": "yes"}'])
    assert llm.invoke_json(chat, "sys", "user", {"relevant": "no"}) == {"relevant": "yes"}


def test_invoke_json_extracts_embedded_object():
    chat = FakeChat(['Sure! {"binary_score": "no", "explanation": "x"} done'])
    assert llm.invoke_json(chat, "s", "u", {})["binary_score"] == "no"


def test_invoke_json_falls_back_to_default():
    chat = FakeChat(["not json at all"])
    assert llm.invoke_json(chat, "s", "u", {"answered": "no"}) == {"answered": "no"}


def test_chat_factory_hook():
    fake = FakeChat([])
    llm.set_chat_factory(lambda **kw: fake)
    try:
        assert llm.get_chat(json_mode=True) is fake
    finally:
        llm.set_chat_factory(None)


def test_ollama_chat_has_request_timeout():
    chat = llm.get_chat()
    assert llm.LLM_TIMEOUT_S == 120
    assert chat.client_kwargs == {"timeout": llm.LLM_TIMEOUT_S}


def test_ollama_chat_caps_generated_tokens():
    # a runaway small model must not hold a call open for minutes (httpx timeout is per read only)
    assert llm.get_chat().num_predict == llm.NUM_PREDICT_TEXT
    assert llm.get_chat(json_mode=True).num_predict == llm.NUM_PREDICT_JSON


def test_timeout_from_env_value():
    assert llm._timeout_from_env(None) == 120
    assert llm._timeout_from_env("") == 120
    assert llm._timeout_from_env("600") == 600
    assert llm._timeout_from_env("abc") == 120
    assert llm._timeout_from_env("-5") == 120
    assert llm._timeout_from_env("0") == 120
