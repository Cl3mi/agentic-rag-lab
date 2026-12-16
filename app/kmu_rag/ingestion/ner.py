"""NLP information extraction: spaCy NER + regexes for dates, amounts and product names."""
from __future__ import annotations

import logging
import re
from typing import Any, Callable, Literal

from langchain_core.documents import Document

log = logging.getLogger(__name__)

MODELS = {"de": "de_core_news_md", "en": "en_core_web_md"}
LABELS = {"PER": "PER", "PERSON": "PER", "ORG": "ORG", "LOC": "LOC", "GPE": "LOC",
          "DATE": "DATE", "MONEY": "MONEY", "PRODUCT": "PRODUCT"}
REGEX_ONLY_TYPES = {"csv", "sql"}
MAX_PER_LABEL = 20

_DE = {"der", "die", "das", "und", "ist", "nicht", "mit", "für", "wir", "bitte", "eine", "auf", "von", "den", "dem", "ich", "es"}
_EN = {"the", "and", "is", "of", "to", "for", "with", "are", "our", "will", "be", "in", "on", "this", "that"}
_MONTHS = ("Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember|"
           "January|February|March|May|June|July|October|December")
_DATE_NUM = r"(?<![\d.])(?:0?[1-9]|[12]\d|3[01])\.(?:0?[1-9]|1[0-2])\.(?:\d{4})?(?![\d]|\.\d)"
_DATE_RE = re.compile(rf"{_DATE_NUM}|\b\d{{4}}-\d{{2}}-\d{{2}}\b|\b(?:{_MONTHS})\s+\d{{4}}\b")
_NUM = r"\d(?:[\d.,]{0,15}\d)?"  # bounded, ends on a digit (no trailing '.' or ',')
_MONEY_RE = re.compile(
    rf"€\s?{_NUM}(?:\s?(?:Mio\.|Millionen|million))?"
    rf"|(?<![\d.,]){_NUM}(?:\s?(?:Mio\.|Millionen|million))?\s?(?:€|Euro\b|EUR\b)"
)
_PRODUCT_RE = re.compile(r"\b[A-Z][a-z]+[A-Z][a-z]+\w*(?:\s(?:Pro|Plus|Analytics|Max|\d+)\b)?(?:™)?")

_loader: Callable[[str], Any] | None = None
_models: dict[str, Any] = {}


def set_nlp_loader(loader: Callable[[str], Any] | None) -> None:
    global _loader
    _loader = loader
    _models.clear()


def _load(name: str):
    if _loader is not None:
        return _loader(name)
    import spacy

    return spacy.load(name, disable=["parser", "lemmatizer"])


def _nlp(lang: str):
    if lang not in _models:
        try:
            _models[lang] = _load(MODELS[lang])
        except (ImportError, OSError) as exc:
            log.warning("spaCy model %s unavailable (%s) - regex entities only", MODELS[lang], exc)
            _models[lang] = None
    return _models[lang]


def model_status() -> str:
    """Which spaCy models can be loaded right now: "spacy", "spacy-de", "spacy-en" or "regex".

    Unlike _nlp() a failed load is NOT cached, so installing a model later is noticed; successful
    loads are cached in _models. Used to version the index (changing NER capability => re-index).
    """
    available = []
    for lang in MODELS:
        if _models.get(lang) is None:
            try:
                _models[lang] = _load(MODELS[lang])
            except (ImportError, OSError):
                _models.pop(lang, None)
                continue
        available.append(lang)
    if len(available) == len(MODELS):
        return "spacy"
    return f"spacy-{available[0]}" if available else "regex"


def detect_language(text: str) -> Literal["de", "en"]:
    words = re.findall(r"[a-zäöüß]+", text.lower())
    de = sum(w in _DE for w in words)
    en = sum(w in _EN for w in words)
    return "de" if de >= en else "en"


def _add(result: dict[str, list[str]], label: str, value: str) -> None:
    value = value.strip().rstrip(",;:")
    if not value:
        return
    bucket = result.setdefault(label, [])
    if value not in bucket and len(bucket) < MAX_PER_LABEL:
        bucket.append(value)


def extract(text: str, use_model: bool = True) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    for m in _DATE_RE.finditer(text):
        _add(result, "DATE", m.group(0))
    for m in _MONEY_RE.finditer(text):
        _add(result, "MONEY", m.group(0))
    for m in _PRODUCT_RE.finditer(text):
        _add(result, "PRODUCT", m.group(0).replace("™", ""))
    if use_model:
        nlp = _nlp(detect_language(text))
        if nlp is not None:
            for ent in nlp(text[:20000]).ents:
                label = LABELS.get(ent.label_)
                if label:
                    _add(result, label, ent.text)
    return result


def enrich(docs: list[Document]) -> None:
    for doc in docs:
        try:
            use_model = doc.metadata.get("source_type") not in REGEX_ONLY_TYPES
            doc.metadata["entities"] = extract(doc.page_content, use_model=use_model)
        except Exception as exc:  # NER must never break ingestion
            log.warning("NER failed for %s: %s", doc.metadata.get("chunk_id"), exc)
            doc.metadata.setdefault("entities", {})


def entity_text(doc: Document) -> str:
    return " ".join(v for values in doc.metadata.get("entities", {}).values() for v in values)
