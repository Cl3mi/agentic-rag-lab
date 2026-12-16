import fitz

from kmu_rag.settings import get_settings
from seed.scenarios import load_scenarios, run


def _text(path):
    return " ".join("".join(p.get_text() for p in fitz.open(path)).split())  # textbox wraps lines


def test_pdf_scenario_apply_and_revert():
    s = get_settings()
    target = s.data_dir / "documents" / "Homeoffice_Richtlinie.pdf"
    run("revert", "pdf-update")
    assert "bis zu 2 Homeoffice-Tage" in _text(target)
    run("apply", "pdf-update")
    assert "bis zu 3 Homeoffice-Tage" in _text(target)
    run("revert", "pdf-update")
    assert "bis zu 2 Homeoffice-Tage" in _text(target)


def test_scenario_names():
    assert [s["name"] for s in load_scenarios()] == ["pdf-update", "mail-correction", "chat-edit"]
