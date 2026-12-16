"""Real spaCy models. Run: uv run pytest -m integration tests/ingestion/test_ner_integration.py -q

Skips cleanly when spaCy or the de/en models are not installed.
"""
import pytest

from kmu_rag.ingestion import ner

pytestmark = pytest.mark.integration

spacy = pytest.importorskip("spacy")
for _model in ner.MODELS.values():
    if not spacy.util.is_package(_model):
        pytest.skip(f"spaCy model {_model} not installed", allow_module_level=True)


def test_real_models():
    ner.set_nlp_loader(None)
    de = ner.extract("Peggy Brunner lädt alle Mitarbeitenden von Electric Inc. zum Ausflug an den Achensee ein.")
    assert "Peggy Brunner" in de.get("PER", [])
    en = ner.extract("Electric Inc. delivered €120 million in revenue in 2025, said the CEO in Vienna.")
    assert any("Electric" in o for o in en.get("ORG", []))
