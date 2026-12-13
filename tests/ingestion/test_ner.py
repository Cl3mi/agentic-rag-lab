from dataclasses import dataclass

import pytest
from langchain_core.documents import Document

from kmu_rag.ingestion import ner


@dataclass
class Ent:
    text: str
    label_: str


class FakeNlp:
    def __init__(self, ents):
        self.ents_ = ents

    def __call__(self, text):
        return type("Doc", (), {"ents": self.ents_})()


@pytest.fixture(autouse=True)
def reset_loader():
    yield
    ner.set_nlp_loader(None)


def test_detect_language():
    assert ner.detect_language("Bitte meldet euch bis Freitag für den Ausflug an, wir fahren mit dem Bus.") == "de"
    assert ner.detect_language("Full-time employees accrue 20 days of paid leave and the policy is clear.") == "en"


def test_regex_entities_without_model():
    ner.set_nlp_loader(lambda name: (_ for _ in ()).throw(OSError("model missing")))
    e = ner.extract("Angebot über 45.408 € am 03.02.2026 für 40 EcoCharge Pro, Umsatz 31,4 Mio. €.")
    assert "03.02.2026" in e["DATE"]
    assert "45.408 €" in e["MONEY"] and "31,4 Mio. €" in e["MONEY"]
    assert "EcoCharge Pro" in e["PRODUCT"]


def test_model_entities_are_normalized_and_deduped():
    loaded = []

    def loader(name):
        loaded.append(name)
        return FakeNlp([Ent("Peggy Brunner", "PER"), Ent("Electric Inc.", "ORG"), Ent("Peggy Brunner", "PER"),
                        Ent("Innsbruck", "LOC")])

    ner.set_nlp_loader(loader)
    e = ner.extract("Peggy Brunner von Electric Inc. lädt alle nach Innsbruck ein, bitte bis Freitag melden.")
    assert loaded == ["de_core_news_md"]
    assert e["PER"] == ["Peggy Brunner"] and e["ORG"] == ["Electric Inc."] and e["LOC"] == ["Innsbruck"]


def test_english_label_mapping():
    ner.set_nlp_loader(lambda name: FakeNlp([Ent("Walter", "PERSON"), Ent("Austria", "GPE"), Ent("April 2025", "DATE")]))
    e = ner.extract("The employees of the company are located in Austria and the launch was in April 2025.")
    assert e["PER"] == ["Walter"] and e["LOC"] == ["Austria"] and "April 2025" in e["DATE"]


def test_enrich_and_entity_text_skip_model_for_tables():
    calls = []
    ner.set_nlp_loader(lambda name: calls.append(name) or FakeNlp([Ent("X", "ORG")]))
    table = Document(page_content="Tabelle: product_sales\n2025-04 | EcoCharge Pro | 1290 €",
                     metadata={"source_type": "sql", "entities": {}})
    ner.enrich([table])
    assert calls == []
    assert "EcoCharge Pro" in table.metadata["entities"]["PRODUCT"]
    assert "EcoCharge Pro" in ner.entity_text(table)


def test_enrich_never_raises():
    ner.set_nlp_loader(lambda name: (_ for _ in ()).throw(ImportError("no spacy")))
    d = Document(page_content="Nur Text ohne Entitäten und ohne Zahlen hier.", metadata={"source_type": "pdf", "entities": {}})
    ner.enrich([d])
    assert d.metadata["entities"] == {}


def test_missing_model_logs_warning_and_falls_back(caplog):
    ner.set_nlp_loader(lambda name: (_ for _ in ()).throw(OSError("model missing")))
    with caplog.at_level("WARNING", logger=ner.log.name):
        result = ner.extract("Termin am 03.02.2026")
    assert result["DATE"] == ["03.02.2026"]
    assert any("regex entities only" in r.getMessage() for r in caplog.records)
