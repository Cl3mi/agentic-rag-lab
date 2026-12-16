from seed.chat import load_channels, missing_posts


def test_missing_posts_skips_already_seeded():
    channels = {c["name"]: c for c in load_channels()}
    pe = channels["produktentwicklung"]
    existing = {("p1-release", 0), ("p1-release", 1)}
    todo = missing_posts(pe, existing)
    assert ("p1-release", 0) not in [(k, i) for k, i, _ in todo]
    assert ("p1-release", 2) in [(k, i) for k, i, _ in todo]
    assert len(todo) == 16 - 2


def test_all_channels_loaded():
    assert {c["name"] for c in load_channels()} == {
        "general", "vertrieb", "support", "produktentwicklung", "management"}
