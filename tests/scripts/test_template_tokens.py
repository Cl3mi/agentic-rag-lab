"""The German Endbericht template may only reference numbers that the pipeline can produce."""
import re
from pathlib import Path

from tests.scripts.test_fill_report import fr

ROOT = Path(__file__).parents[2]
TEMPLATE = (ROOT / "docs" / "Endbericht_Entwurf.template.md").read_text(encoding="utf-8")
REPORT_SRC = (ROOT / "app" / "kmu_rag" / "eval" / "report.py").read_text(encoding="utf-8")
FT_KEYS = {"chunk_recall@1", "chunk_recall@5", "chunk_mrr", "source_recall@1", "source_recall@5", "source_mrr", "n",
           "test_pairs", "test_documents", "corpus_chunks"}


def _tokens() -> list[str]:
    return [fr._split(m)[0] for m in fr.TOKEN.findall(TEMPLATE)]


def test_every_token_is_well_formed_and_known():
    assert _tokens()
    for key in _tokens():
        kind, *rest = key.split(":")
        if kind == "metric":
            preset, metric = rest
            assert preset in {"R0", "R1", "R2", "R3", "R4", "S0", "S1", "S2"}, key
            base, _, category = metric.partition("@")  # per-category metrics are built as f"{name}@{category}"
            per_category = category in {"pdf", "mail_chat", "data", "web", "rbac", "unanswerable", "sync", "internal"}
            assert (f'"{metric}"' in REPORT_SRC or metric.startswith("latency_")
                    or (per_category and (f'"{base}"' in REPORT_SRC or base.startswith("latency_")))), key
        elif kind == "ft":
            assert rest[-1] in FT_KEYS, key
        else:
            assert kind == "count", key


def test_template_has_honest_limitations_and_no_hardcoded_result_numbers():
    for needle in ("keine Authentifizierung", "Phoenix besitzt keine Authentifizierung", "prototypreif",
                   "unabhängiger, gezielter Angriffstest", "Ablehnungen", "Kleines Testset beim Fine-Tuning"):
        assert needle in TEMPLATE, needle
    # result percentages must be tokens: the only literal percentage allowed is the Zwischenbericht reference (78 %)
    literals = set(re.findall(r"(?<![\d,.])\d{1,3}(?:,\d)? ?%", TEMPLATE))
    assert literals <= {"78 %"}, literals
