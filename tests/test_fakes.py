from tests.fakes import FakeChat, FakeEmbeddings


def test_fake_embeddings_deterministic_and_normalized():
    e = FakeEmbeddings()
    a = e.embed_query("Urlaub Regelung")
    assert a == e.embed_query("Urlaub Regelung")
    assert abs(sum(x * x for x in a) - 1.0) < 1e-9
    assert len(a) == 32


def test_fake_chat_returns_queue_in_order():
    chat = FakeChat(["eins", {"x": 1}])
    assert chat.invoke(["p1"]).content == "eins"
    assert chat.invoke(["p2"]).content == '{"x": 1}'
    assert len(chat.calls) == 2
