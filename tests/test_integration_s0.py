"""Real Ollama + real e5 model. Run: uv run pytest -m integration tests/test_integration_s0.py -q -s"""
import shutil
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration


def test_s0_end_to_end(monkeypatch, isolated_env):
    from kmu_rag.ingestion import embeddings, store
    from kmu_rag.settings import get_settings

    embeddings.set_embedder_factory(None)
    store.clear_stores()
    repo = Path(__file__).resolve().parents[1]
    docs = get_settings().data_dir / "documents"
    for pdf in (repo / "data" / "documents").glob("*.pdf"):
        shutil.copy(pdf, docs / pdf.name)

    from kmu_rag.answer import answer
    from kmu_rag.ingestion.sync import sync_index

    report = sync_index("fixed-base")
    assert len(report.added) == 8 and report.chunks > 50
    result = answer("How many days of paid annual leave do full-time employees get?", "user", "S0")
    print(result.answer, result.latency_ms)
    assert "20" in result.answer
    assert any(s.source_id == "file:HRPolicies_ElectricInc.pdf" for s in result.sources)
