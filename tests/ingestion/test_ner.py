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


def _regex_only(text):
    ner.set_nlp_loader(lambda name: (_ for _ in ()).throw(OSError("model missing")))
    return ner.extract(text, use_model=False)


def test_versions_ips_and_section_refs_are_not_dates():
    e = _regex_only("Version 3.2.1 und 10.0.0.1 am 1.1. siehe Abschnitt 4.2.3 und 13.13.2026")
    assert e.get("DATE") == ["1.1."]


def test_date_ranges_are_validated():
    e = _regex_only("am 31.12.2025, 27.01.2026 und 15.3. aber nicht 32.01.2025 oder 12.13.2025")
    assert e["DATE"] == ["31.12.2025", "27.01.2026", "15.3."]


def test_money_has_no_trailing_period():
    e = _regex_only("Das kostet €100. Danach 45.408 € und €1.500,50.")
    assert e["MONEY"] == ["€100", "45.408 €", "€1.500,50"]


def test_product_camelcase_not_truncated():
    e = _regex_only("Wir nutzen SomeClassName und EcoCharge Pro sowie FooBar.")
    assert "SomeClassName" in e["PRODUCT"] and "EcoCharge Pro" in e["PRODUCT"] and "FooBar" in e["PRODUCT"]


def test_pathological_inputs_are_fast():
    import time
    for text in ("1," * 8000, "1.1." * 4000, "1" * 20000, "€" + "1." * 8000, "1 " * 8000 + "€"):
        t = time.perf_counter()
        _regex_only(text)
        assert time.perf_counter() - t < 0.5


def test_model_status_regex_when_models_missing():
    assert ner.model_status() == "regex"  # conftest loader raises OSError


def test_model_status_does_not_cache_failure():
    assert ner.model_status() == "regex"
    ner.set_nlp_loader(lambda name: FakeNlp([]))
    assert ner.model_status() == "spacy"
    ner.set_nlp_loader(lambda name: FakeNlp([]) if name == ner.MODELS["de"] else (_ for _ in ()).throw(OSError("x")))
    assert ner.model_status() == "spacy-de"
