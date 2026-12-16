import stat

import pytest

from seed import chat


class _Resp:
    ok = True

    def raise_for_status(self):
        pass

    def json(self):
        return {"token": "tok123"}


class _Admin:
    user = {"id": "admin"}

    def post(self, *a, **k):
        return _Resp()


class _MM:
    base = "http://mm/api/v4"

    def __init__(self, url):
        pass

    def wait(self):
        pass

    def login(self, user, password):
        return None


def test_ensure_token_file_mode_0600(tmp_path):
    chat.ensure_token(_MM("x"), _Admin(), tmp_path / "var")
    path = tmp_path / "var" / "mattermost_token"
    assert path.read_text() == "tok123"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def _patch_seed(monkeypatch, mm_cls, posts):
    monkeypatch.setattr(chat, "MM", mm_cls)
    monkeypatch.setattr(chat, "bootstrap", lambda mm: (_Admin(), {}, {}, {"c": {"id": "cid"}}))
    monkeypatch.setattr(chat, "ensure_token", lambda *a: "t")
    monkeypatch.setattr(chat, "load_channels", lambda: [{"name": "c"}])
    monkeypatch.setattr(chat, "seeded_posts", lambda *a: {})
    monkeypatch.setattr(chat, "missing_posts", lambda c, existing: posts)


def test_seed_chat_login_failure_names_user(monkeypatch):
    _patch_seed(monkeypatch, _MM, [("k", 0, {"user": "eve", "message": "hi"})])
    from kmu_rag.settings import get_settings

    with pytest.raises(RuntimeError, match=r"eve.*MM_USER_PASSWORD"):
        chat.seed_chat(get_settings())


def test_seed_chat_reply_without_root_raises_clear_error(monkeypatch):
    class _Session:
        def post(self, *a, **k):
            raise AssertionError("must not post")

    class MM(_MM):
        def login(self, user, password):
            return _Session()

    _patch_seed(monkeypatch, MM, [("k", 1, {"user": "eve", "message": "reply"})])
    from kmu_rag.settings import get_settings

    with pytest.raises(RuntimeError, match="thread root"):
        chat.seed_chat(get_settings())
