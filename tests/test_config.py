import pytest

from kmu_rag import config as cfgmod
from kmu_rag.config import PRESETS, PipelineConfig, get_preset
from kmu_rag.settings import get_settings


@pytest.fixture
def no_finetuned_model(monkeypatch, tmp_path):
    monkeypatch.setenv("EMBED_MODEL_FINETUNED", str(tmp_path / "does-not-exist"))
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def finetuned_model(monkeypatch, tmp_path):
    model_dir = tmp_path / "e5-ft"
    model_dir.mkdir()
    monkeypatch.setenv("EMBED_MODEL_FINETUNED", str(model_dir))
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_retrieval_ablation_presets_add_one_measure_each():
    r0, r1, r2, r3, r4 = (PRESETS[n] for n in ("R0", "R1", "R2", "R3", "R4"))
    assert (r0.chunking, r0.retrieval, r0.rerank, r0.embedding) == ("fixed", "dense", False, "base")
    assert (r1.chunking, r1.retrieval, r1.rerank, r1.embedding) == ("structure", "dense", False, "base")
    assert (r2.chunking, r2.retrieval, r2.rerank, r2.embedding) == ("structure", "hybrid", False, "base")
    assert (r3.chunking, r3.retrieval, r3.rerank, r3.embedding) == ("structure", "hybrid", True, "base")
    assert (r4.chunking, r4.retrieval, r4.rerank, r4.embedding) == ("structure", "hybrid", True, "finetuned")
    for r in (r0, r1, r2, r3, r4):
        assert (r.agents, r.reflector, r.web_search, r.legacy_grader) == (False, False, False, False)


def test_s0_is_head_behaviour():
    s0 = PRESETS["S0"]
    assert (s0.chunking, s0.retrieval, s0.rerank, s0.embedding) == ("fixed", "dense", False, "base")
    assert (s0.agents, s0.reflector, s0.web_search) == (False, False, False)
    assert s0.source_types == ("pdf",)
    assert s0.legacy_grader is True
    assert s0.max_runs == 3


def test_system_presets_use_best_retrieval_flags():
    best = PRESETS[cfgmod.BEST_RETRIEVAL]
    for name, reflector in (("S1", False), ("S2", True)):
        s = PRESETS[name]
        assert s.name == name
        assert (s.chunking, s.retrieval, s.rerank, s.embedding) == (
            best.chunking, best.retrieval, best.rerank, best.embedding)
        assert (s.agents, s.reflector, s.web_search, s.legacy_grader) == (True, reflector, True, False)


def test_index_key():
    assert PipelineConfig(chunking="fixed", embedding="base").index_key() == "fixed-base"


def test_unknown_preset_raises():
    with pytest.raises(ValueError, match="Unknown preset"):
        get_preset("nope")


def test_system_preset_falls_back_to_base_without_finetuned_model(no_finetuned_model):
    s2 = get_preset("S2")
    assert s2.name == "S2"
    assert s2.embedding == "base"
    assert s2.index_key() == "structure-base"


def test_r4_never_falls_back(no_finetuned_model):
    assert get_preset("R4").embedding == "finetuned"


def test_system_preset_uses_finetuned_when_model_exists(finetuned_model):
    assert get_preset("S2").embedding == "finetuned"


def test_fallback_is_recorded_on_the_config(no_finetuned_model):
    s2 = get_preset("S2")
    assert (s2.embedding, s2.fallback_from) == ("base", "finetuned")
    hash(s2)  # still frozen / hashable
    assert get_preset("S0").fallback_from is None
    assert get_preset("R3").fallback_from is None
    assert get_preset("R4").fallback_from is None


def test_no_fallback_marker_when_model_exists(finetuned_model):
    assert get_preset("S2").fallback_from is None


def test_fallback_warning_logged_once_per_preset(no_finetuned_model, monkeypatch, caplog):
    monkeypatch.setattr(cfgmod, "_FALLBACK_WARNED", set())
    with caplog.at_level("WARNING", logger="kmu_rag.config"):
        for _ in range(3):
            get_preset("S2")
        get_preset("S1")
    msgs = [r.getMessage() for r in caplog.records if "Fine-tuned" in r.getMessage()]
    assert len(msgs) == 2  # one for S2, one for S1


def test_ensure_embedding_available_raises_for_missing_finetuned(no_finetuned_model):
    from kmu_rag.ingestion import embeddings
    embeddings.set_embedder_factory(None)
    with pytest.raises(cfgmod.FinetunedModelMissing, match="make finetune") as exc:
        cfgmod.ensure_embedding_available(get_preset("R4"))
    assert isinstance(exc.value, RuntimeError)
    assert "R4" in str(exc.value) and "Fine-tun" in str(exc.value)
    cfgmod.ensure_embedding_available(get_preset("R3"))  # base needs no model
    cfgmod.ensure_embedding_available(get_preset("S2"))  # already fell back to base


def test_ensure_embedding_available_ok_when_model_exists(finetuned_model):
    from kmu_rag.ingestion import embeddings
    embeddings.set_embedder_factory(None)
    cfgmod.ensure_embedding_available(get_preset("R4"))


def test_default_preset_from_env_value():
    from kmu_rag.config import _default_preset

    assert _default_preset(None) == "S2"
    assert _default_preset("") == "S2"
    assert _default_preset("S1") == "S1"
    assert _default_preset(" R3 ") == "R3"
    assert _default_preset("nope") == "S2"
