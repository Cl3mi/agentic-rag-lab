import json

from kmu_rag.access import AccessPolicy
from kmu_rag.settings import get_settings


def test_rules_first_match_and_default():
    p = AccessPolicy(
        default=["manager", "user"],
        rules=[("mail:Management/*", ["manager"]), ("mail:*", ["manager", "user"])],
    )
    assert p.roles_for("mail:Management/t1") == ["manager"]
    assert p.roles_for("mail:INBOX/t2") == ["manager", "user"]
    assert p.roles_for("file:x.pdf") == ["manager", "user"]
    assert p.allows("manager", "mail:Management/t1")
    assert not p.allows("user", "mail:Management/t1")


def test_overrides_win():
    p = AccessPolicy(rules=[("file:*", ["user"])], overrides={"file:geheim.pdf": ["manager"]})
    assert p.roles_for("file:geheim.pdf") == ["manager"]


def test_load_from_yaml_and_uploads(tmp_path):
    s = get_settings()
    s.sources_yaml.write_text(
        "default: [manager, user]\nrules:\n  - match: \"file:Report_25.pdf\"\n    roles: [manager]\n"
    )
    (s.var_dir / "uploads.json").write_text(json.dumps({"file:neu.pdf": ["manager"]}))
    p = AccessPolicy.load()
    assert p.roles_for("file:Report_25.pdf") == ["manager"]
    assert p.roles_for("file:neu.pdf") == ["manager"]
    assert p.roles_for("file:other.pdf") == ["manager", "user"]


def test_missing_yaml_means_everyone():
    p = AccessPolicy.load()
    assert p.roles_for("anything") == ["manager", "user"]


def test_empty_default_means_nobody():
    s = get_settings()
    s.sources_yaml.write_text("default: []\n")
    p = AccessPolicy.load()
    assert p.roles_for("file:x.pdf") == []
    assert not p.allows("manager", "file:x.pdf")


def test_string_roles_are_one_element_lists():
    s = get_settings()
    s.sources_yaml.write_text(
        "default: user\nrules:\n  - match: \"file:a.pdf\"\n    roles: manager\n"
    )
    p = AccessPolicy.load()
    assert p.roles_for("file:a.pdf") == ["manager"]
    assert p.roles_for("file:other.pdf") == ["user"]


def test_missing_yaml_warns(caplog):
    import logging

    with caplog.at_level(logging.WARNING):
        p = AccessPolicy.load()
    assert p.roles_for("x") == ["manager", "user"]
    assert any("sources" in r.message.lower() for r in caplog.records)
