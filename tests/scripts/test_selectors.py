import ast
from pathlib import Path

from scripts.screenshots.selectors import SELECTORS

ROOT = Path(__file__).parents[2]


def _used_keys() -> set[str]:
    tree = ast.parse((ROOT / "scripts" / "screenshots" / "capture.py").read_text(encoding="utf-8"))
    keys: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id == "S":
            if isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
                keys.add(node.slice.value)
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.endswith(("_expander",)):
            keys.add(node.value)
    return keys


def test_all_selectors_non_empty():
    assert SELECTORS and all(isinstance(v, str) and v.strip() for v in SELECTORS.values())


def test_capture_uses_only_defined_keys():
    assert _used_keys() <= set(SELECTORS)


def test_selectors_match_ui_labels():
    ui = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "app/kmu_rag/ui").rglob("*.py"))
    for key in ("sidebar_role_label", "expert_label", "upload_label", "sync_label", "upload_submit_label"):
        assert SELECTORS[key] in ui, key


def test_shots_build_from_testset():
    from scripts.screenshots import capture

    shots = capture.shots()
    assert [s.nn for s in shots] == [f"{i:02d}" for i in range(1, 20)]
    assert all(s.caption and callable(s.run) for s in shots)
    assert capture.ASSET.exists()
